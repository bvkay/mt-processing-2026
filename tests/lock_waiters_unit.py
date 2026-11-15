# -*- coding: utf-8 -*-
"""
Unit test for two actions that wait for the archive lock (run headless)

The Process tab's tensor command line reads the run lists of three
archives under `State.archive_lock`. The test opens a survey of 40 sites,
P01-P40, at 1 Hz with an empty placeholder archive per site and a
basemap.json (so no fetch starts), in a `State` with an
`AvailabilityChart` and a `ProcessTab`, as tests/archive_lock_unit.py
does. A stand-in for `availability_model.read_runs` takes 0.25 s per
archive and records each read; the tab's run list read
(`process._archive_runs`) is replaced by a stand-in that records each
call and gives site Pk one run from hour k to hour k + 5. `JobRunner.add`
is wrapped to record each queued command line, and the QMessageBox
statics are replaced by recorders. The tab is set to "Telluric tensor, E
to E", station P30, remote P31, base P29 and the window from hour 31 to
hour 34, and Add to queue is pressed once the chart's first batch of 16
has read two archives.

The Metadata tab's Save starts a rebuild job of a site whose swap box
changed, once no reader holds an archive open. On the same survey, with a
raw folder per site (`State.raw_sites` is replaced) and `JobRunner.run_now`
replaced by a recorder that starts nothing, P30's "Ex and Ey swapped" box
is ticked and Save survey.yaml is pressed: while a batch is in flight,
while a stand-in foreground reader holds the lock, and with no read at
all. One case runs in a `MainWindow`, closed while the rebuild waits.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/lock_waiters_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. Add to queue pressed while the chart's batch is in flight queues its
   job later than 0.6 s after the press (one archive is 0.25 s), or only
   after a second press; or the status line does not say that the command
   waits while it waits; or the press reads a run list other than once
   for each of its three sites;
2. over that opening an archive is read by the chart other than once
   (by the stand-in read, and asked of the runs cache), or an archive is
   not read;
3. a second press of Add to queue while the first waits leads to other
   than one queued job;
4. a press whose base is changed while it waits queues a job, or the
   status line does not say the press was dropped;
5. "Add every site on this base" pressed while a batch is in flight
   queues other than the lines of clause 6, or later than 0.6 s after the
   press, or only after a second press;
6. with no read in flight, Add to queue and "Add every site on this base"
   queue other than the command lines `stacks.pair_argv` gives for the
   same sites, window and runs, or open a box, or a press reads a run
   list other than once per site;
7. a Qt slot raised, a warning box opened, or the lock is left with a
   holder, a claim or a waiter after an opening;
8. a Save pressed while the chart's batch is in flight starts its
   rebuild job later than 0.6 s after the Save, or a chart read starts
   between the release of the lock before the job and the start of the
   job, or a reader holds the lock when the job starts;
9. that Save starts other than one job, or a claim on the lock is left
   once the job has started, or afterwards an archive is read by the
   chart other than once, or not read;
10. while a foreground reader holds the lock, the Save starts a job or
    holds no claim; or, at that reader's release, a foreground reader may
    not take the lock or a background reader may; or then the job does
    not start, or the claim does not end;
11. a rebuild that waits for a running job of the queue holds a claim on
    the lock, or a background reader may not take the free lock meanwhile;
12. the claim is held on, or the rebuild is started, after another survey
    was opened while the rebuild waited for the lock, or after the window
    was closed while it waited; or no claim was held while it waited;
13. the lock is left with a holder, a claim or a waiter after a Save;
14. with no read in flight the Save starts other than one job, the
    rebuild of P30 with its command line, at once.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench import stacks  # noqa: E402
from mt_workbench.gui import availability  # noqa: E402
from mt_workbench.gui import availability_model as model  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.jobs import JobRunner  # noqa: E402
from mt_workbench.gui.tabs import metadata, process  # noqa: E402

SCRATCH = scratch_dir("lock_waiters_unit")
SITES = [f"P{i:02d}" for i in range(1, 41)]
T0 = pd.Timestamp("2024-01-10 00:00", tz="UTC")
READ_S = 0.25
PROCESSING = {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0}
STATION, REMOTE, BASE, OTHER_BASE = "P30", "P31", "P29", "P28"
START = (T0 + pd.Timedelta(hours=31)).strftime("%Y-%m-%d %H:%M:%S")
END = (T0 + pd.Timedelta(hours=34)).strftime("%Y-%m-%d %H:%M:%S")

SLOT_ERRORS: list[str] = []
READS: list[tuple[str, float, float]] = []  # (site, start, end) per archive read of the chart
ASKED: list[str] = []  # the sites the chart's batches asked the runs cache to read
RUN_LISTS: list[str] = []  # the sites whose run list the tab read
BOXES: list[tuple[str, str]] = []  # (title, text) of each message box
_lock = threading.Lock()
failures: list[str] = []
_real_read_runs = model.read_runs
_real_cache_read = model.RunsCache.read
_real_archive_runs = process._archive_runs


def check(clause: int, ok: bool, msg: str) -> None:
    """Print a PASS or FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + f"{clause}. {msg}")
    if not ok:
        failures.append(f"{clause}. {msg}")


def _record_slot_error(exc_type, exc, tb) -> None:
    """Record an exception raised inside a Qt slot (PySide6 prints it instead of raising)."""
    SLOT_ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(SLOT_ERRORS[-1])


def _runs(site: str) -> list[tuple[int, int]]:
    """Site Pk's one run, from hour k to hour k + 5."""
    k = int(site[1:])
    return [(int(T0.value + k * 3.6e12), int(T0.value + (k + 5) * 3.6e12))]


def _slow_read_runs(path, site: str, survey_name: str) -> dict:
    """Stand-in for `availability_model.read_runs`: 0.25 s per archive, recorded."""
    start = time.perf_counter()
    time.sleep(READ_S)
    with _lock:
        READS.append((site, start, time.perf_counter()))
    runs = _runs(site)
    return {"all": runs, "H": list(runs), "E": list(runs), "dc": {}}


def _counted_cache_read(self, survey, site, path):
    """`RunsCache.read`, recording the site."""
    with _lock:
        ASKED.append(site)
    return _real_cache_read(self, survey, site, path)


def _stand_in_archive_runs(site: str, path, channels) -> list:
    """Stand-in for the tab's run list read: site Pk's run, recorded."""
    RUN_LISTS.append(site)
    return _runs(site)


def _box(kind: str):
    """Return a QMessageBox static stand-in that records the box."""
    def show(_parent, title, text, *args, **kwargs):
        BOXES.append((title, text))
        return QMessageBox.Ok
    return show


def write_survey(folder: Path) -> Path:
    """Write the 40-site survey with placeholder archives and a basemap.json; return survey.yaml."""
    if folder.exists():
        shutil.rmtree(folder)
    mth5 = folder / "work" / "mth5"
    mth5.mkdir(parents=True)
    (folder / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    for site in SITES:
        (mth5 / f"{site}.h5").write_bytes(b"")
    survey = {"name": "lock_waiters", "instrument": "lemi424", "sample_rate": 1, "timezone": "UTC",
              "data_root": str(folder / "no_drive"), "workspace": str(folder / "work"),
              "processing": PROCESSING, "sites": {s: {} for s in SITES}}
    path = folder / "survey.yaml"
    path.write_text(yaml.safe_dump(survey, sort_keys=False), encoding="utf-8")
    return path


def pump(app, seconds: float) -> None:
    """Let queued signals run for `seconds`."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def lock_state(lock) -> str:
    """Describe what the lock still holds: '' when it is clean."""
    left = []
    if lock.holder is not None:
        left.append(f"holder {type(lock.holder).__name__}")
    if lock._claims:
        left.append(f"{len(lock._claims)} claim(s)")
    if lock._waiting:
        left.append(f"{len(lock._waiting)} waiter(s)")
    return ", ".join(left)


class Opening:
    """A State, an availability chart and a Process tab on a fresh copy of the survey."""

    def __init__(self, app, label: str):
        READS.clear()
        ASKED.clear()
        RUN_LISTS.clear()
        self.app = app
        self.state = State(REPO)
        self.chart = availability.AvailabilityChart(self.state)
        self.tab = process.ProcessTab(self.state)
        self.queued: list[tuple[float, list[str]]] = []  # (time, argv) per job added
        real_add = self.state.runner.add

        def add(label, argv, **details):
            self.queued.append((time.perf_counter(), [str(a) for a in argv]))
            return real_add(label, argv, **details)

        self.state.runner.add = add
        self.survey_yaml = write_survey(SCRATCH / label)
        self.state.open_survey(self.survey_yaml, fetch_basemap=False)
        self.tab.reload()
        tab = self.tab
        tab.type_combo.setCurrentIndex([None, "telluric", "magnetic"].index("telluric"))
        tab.select_station(STATION)
        pump(app, 0.05)
        tab.remote_combo.setCurrentIndex(tab.remote_combo.findData(REMOTE))
        tab.base_combo.setCurrentIndex(tab.base_combo.findData(BASE))
        tab.window_bar.set_window(START, END)
        pump(app, 0.05)
        self.chart.reload()

    def in_flight(self) -> bool:
        """True once the chart's first batch has read two archives and is still reading."""
        return len(READS) >= 2 and self.chart._thread is not None

    def done(self) -> bool:
        """True when the chart has read every archive and nothing waits."""
        return self.chart.reads_pending() == 0 and not self.chart._dirty and len(READS) >= len(SITES) \
            and self.chart._thread is None

    def run_until(self, predicate, timeout: float = 120) -> bool:
        """Pump until `predicate()` holds or `timeout` seconds pass."""
        end = time.time() + timeout
        while time.time() < end:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.005)
        return False

    def counts(self) -> tuple[dict, dict, list]:
        """Return the archives the chart read other than once, those asked other than once, and those unread."""
        read = {s: sum(r[0] == s for r in READS) for s in SITES}
        asked = {s: ASKED.count(s) for s in SITES}
        return ({s: n for s, n in read.items() if n > 1}, {s: n for s, n in asked.items() if n != 1},
                [s for s, n in read.items() if n == 0])

    def close(self) -> None:
        """Wait for the reads in flight and close the views."""
        self.chart.wait()
        self.tab.window_bar.wait_for_read()
        self.state.masks_reader.wait()
        self.chart.close()
        self.tab.close()
        self.app.processEvents()


def expected_lines(opening: Opening, locals_: list[str]) -> list[list[str]]:
    """Return the command lines `stacks.pair_argv` gives for these stations, or [] for a refused one."""
    state = opening.state
    out = []
    for site in locals_:
        argv, _why = stacks.pair_argv(state.python_exe, state.script("process_intersite.py"), str(state.survey_yaml),
                                      site, BASE, "telluric", REMOTE, START, END, None, False, survey=state.survey,
                                      runs_of=lambda s, p, c: _runs(s))
        if argv is not None:
            out.append([str(a) for a in argv])
    return out


def part_a(app) -> None:
    """Clauses 1 to 7 for the tensor command line."""
    # (1) (2) (3): a press while a batch is in flight, then a second press
    run = Opening(app, "a_press")
    try:
        status_waits = ""
        pressed = run.run_until(run.in_flight, 30)
        t_press = time.perf_counter()
        run.tab.add_button.click()
        status_waits = run.tab.status_label.text()
        lists_at_press = len(RUN_LISTS)
        run.tab.add_button.click()  # the second press while the first waits
        run.run_until(lambda: run.queued, 10)
        when = run.queued[0][0] - t_press if run.queued else float("inf")
        run.run_until(run.done, 60)
        pump(app, 0.3)
        twice, asked, unread = run.counts()
        want = expected_lines(run, [STATION])
        check(1, pressed and when <= 0.6 and lists_at_press == 0 and "waits for an archive read" in status_waits
              and sorted(RUN_LISTS) == sorted([STATION, BASE, REMOTE]),
              f"queued {when:.2f} s after the press (want <= 0.6 s; one archive is {READ_S} s), with no second "
              f"press needed; status while it waited {status_waits!r}; run lists read {sorted(RUN_LISTS)} "
              f"(want each of {STATION}, {BASE}, {REMOTE} once, none at the press)")
        check(2, not twice and not asked and not unread,
              f"archives read more than once: {twice or 'none'}; asked of the runs cache other than once: "
              f"{asked or 'none'}; unread: {unread or 'none'} ({len(READS)} reads of {len(SITES)})")
        check(3, [argv for _t, argv in run.queued] == want,
              f"two presses while waiting queued {len(run.queued)} job(s) (want one, the line of clause 6)")
        check(7, not lock_state(run.state.archive_lock),
              f"the lock after the opening: {lock_state(run.state.archive_lock) or 'clean'}")
    finally:
        run.close()

    # (4): the base changed while the press waits
    run = Opening(app, "a_dropped")
    try:
        run.run_until(run.in_flight, 30)
        run.tab.add_button.click()
        waited = "waits for an archive read" in run.tab.status_label.text()
        run.tab.base_combo.setCurrentIndex(run.tab.base_combo.findData(OTHER_BASE))
        status = run.tab.status_label.text()
        run.run_until(run.done, 60)
        pump(app, 0.3)
        check(4, waited and not run.queued and "dropped" in status and not RUN_LISTS,
              f"waited first: {waited}; jobs queued after the base changed: {len(run.queued)} (want 0); status "
              f"{status!r}; run lists read {RUN_LISTS or 'none'}")
        check(7, not lock_state(run.state.archive_lock),
              f"the lock after the dropped press: {lock_state(run.state.archive_lock) or 'clean'}")
    finally:
        run.close()

    # (5) (6): the star while a batch is in flight, then both buttons with no read in flight
    run = Opening(app, "a_star")
    try:
        sites = [s for s in SITES if s not in (BASE, REMOTE)]
        want_star = expected_lines(run, sites)
        run.run_until(run.in_flight, 30)
        t_press = time.perf_counter()
        run.tab.star_button.click()
        run.run_until(lambda: run.queued, 10)
        when = run.queued[0][0] - t_press if run.queued else float("inf")
        pump(app, 0.2)
        star_lines = [argv for _t, argv in run.queued]
        check(5, star_lines == want_star and when <= 0.6,
              f"the star queued {len(star_lines)} line(s) ({[a[3] for a in star_lines]}; want "
              f"{[a[3] for a in want_star]}) {when:.2f} s after the press (want <= 0.6 s)")
        run.run_until(run.done, 60)
        pump(app, 0.3)
        run.queued.clear()
        RUN_LISTS.clear()
        boxes = len(BOXES)
        argv = run.tab.queue_tensor()
        one_lists = sorted(RUN_LISTS)
        RUN_LISTS.clear()
        lines = run.tab.queue_star()
        star_lists = sorted(RUN_LISTS)
        queued = [a for _t, a in run.queued]
        want_one = expected_lines(run, [STATION])
        check(6, argv is not None and [argv] == want_one and lines == want_star
              and queued == want_one + want_star and len(BOXES) == boxes
              and one_lists == sorted([STATION, BASE, REMOTE]) and star_lists == sorted(SITES),
              f"lock free: Add to queue queued its line {queued[:1] == want_one}, the star "
              f"{lines == want_star} ({len(lines)} lines), boxes {len(BOXES) - boxes}; run lists read for one "
              f"press {one_lists}, for the star {len(star_lists)} (want each of the {len(SITES)} sites once: "
              f"{star_lists == sorted(SITES)})")
        check(7, not lock_state(run.state.archive_lock),
              f"the lock after the star: {lock_state(run.state.archive_lock) or 'clean'}")
    finally:
        run.close()


JOBS: list[tuple[float, str, list[str], str | None]] = []  # (time, label, argv, lock holder) per rebuild started
LOCKS: list = []  # the archive lock of the case running, read when a job starts


def _recording_run_now(self, label, argv, **details):
    """Stand-in for `JobRunner.run_now`: record a rebuild job and start nothing."""
    if label.startswith(metadata.REBUILD):
        holder = LOCKS[-1].holder if LOCKS else None
        JOBS.append((time.perf_counter(), label, [str(a) for a in argv],
                     None if holder is None else type(holder).__name__))
    return -1


def _raw_sites(self) -> dict:
    """Stand-in for `State.raw_sites`: every declared site has a folder under data_root."""
    if self.survey is None:
        return {}
    root = Path(self.survey.data_root)
    return {site: root / site for site in (self.survey.config.get("sites") or {})}


def write_survey_b(folder: Path) -> Path:
    """Write the survey of part A with a position per site entry (Save edits block entries) and a raw folder per site."""
    path = write_survey(folder)
    survey = yaml.safe_load(path.read_text(encoding="utf-8"))
    survey["sites"] = {s: {"latitude": -31.0 - i / 100, "longitude": 140.5} for i, s in enumerate(SITES)}
    path.write_text(yaml.safe_dump(survey, sort_keys=False), encoding="utf-8")
    for site in SITES:
        (folder / "no_drive" / site).mkdir(parents=True)
    return path


def tick_and_save(tab, site: str = STATION) -> bool:
    """Tick the site's "Ex and Ey swapped" box and press Save survey.yaml."""
    from PySide6.QtCore import Qt

    row = next(r for r in range(tab.table.rowCount()) if tab.table.item(r, 0).text() == site)
    tab.table.item(row, metadata.COLUMNS.index("swap_e")).setCheckState(Qt.Checked)
    return tab.save()


class SaveOpening:
    """A State, an availability chart and a Metadata tab on a fresh copy of the survey; the chart reads when `reads`."""

    def __init__(self, app, label: str, reads: bool = True):
        READS.clear()
        ASKED.clear()
        JOBS.clear()
        self.app = app
        self.state = State(REPO)
        self.chart = availability.AvailabilityChart(self.state)
        self.tab = metadata.MetadataTab(self.state)
        self.survey_yaml = write_survey_b(SCRATCH / label)
        self.state.open_survey(self.survey_yaml, fetch_basemap=False)
        LOCKS[:] = [self.state.archive_lock]
        self.tab.reload()
        if reads:
            self.chart.reload()

    in_flight = Opening.in_flight
    done = Opening.done
    run_until = Opening.run_until
    counts = Opening.counts

    def close(self) -> None:
        """Wait for the reads in flight and close the views."""
        self.chart.wait()
        self.state.masks_reader.wait()
        self.chart.close()
        self.tab.close()
        self.app.processEvents()


def part_b(app) -> None:
    """Clauses 8 to 13 for the rebuild a Save starts."""
    background = object()  # a background reader that only asks whether it may take the lock
    # (8) (9): a Save while a batch is in flight
    run = SaveOpening(app, "b_save")
    try:
        lock = run.state.archive_lock
        freed: list[float] = []  # the times the lock became free
        asked_up: list[float] = []  # the times a holder was asked to give the lock up
        lock.changed.connect(lambda: freed.append(time.perf_counter()) if lock.holder is None else None)
        lock.give_up.connect(lambda: asked_up.append(time.perf_counter()))
        pressed = run.run_until(run.in_flight, 30)
        t_save = time.perf_counter()
        saved = tick_and_save(run.tab)
        run.run_until(lambda: JOBS, 30)
        t_job = JOBS[0][0] if JOBS else float("inf")
        claims_after = list(lock._claims)
        t_free = max((t for t in freed if t <= t_job), default=t_save)
        t_ask = min((t for t in asked_up if t >= t_save), default=float("inf"))
        between = [r[0] for r in READS if t_free <= r[1] < t_job]
        before_ask = [r[0] for r in READS if t_save <= r[1] < min(t_ask, t_job)]
        run.run_until(run.done, 60)
        pump(app, 0.3)
        twice, asked, unread = run.counts()
        held = JOBS[0][3] if JOBS else "no job"
        check(8, pressed and saved and t_job - t_save <= 0.6 and not between and held is None,
              f"lock holder when the job started: {held}; "
              f"the rebuild job started {t_job - t_save:.2f} s after the Save (want <= 0.6 s; one archive is "
              f"{READ_S} s); chart reads started between the release before the job and the job: "
              f"{between or 'none'} (reads started during the Save, before it asked for the lock: "
              f"{before_ask or 'none'})")
        check(9, len(JOBS) == 1 and not claims_after and not twice and not asked and not unread,
              f"jobs started {len(JOBS)} (want 1); claims on the lock once it started {len(claims_after)}; archives "
              f"read more than once {twice or 'none'}, asked other than once {asked or 'none'}, unread "
              f"{unread or 'none'} ({len(READS)} reads)")
        check(13, not lock_state(run.state.archive_lock),
              f"the lock after the Save: {lock_state(run.state.archive_lock) or 'clean'}")
    finally:
        run.close()

    # (10) (11): a reader holds the lock; the claim, a foreground reader first, a job of the queue waited for
    run = SaveOpening(app, "b_held", reads=False)
    try:
        lock, holder, other = run.state.archive_lock, object(), object()
        lock.acquire(holder)
        tick_and_save(run.tab)
        claimed = run.tab in lock._claims and not JOBS
        lock.release(holder)
        fore_first = lock.can_take(other) and not lock.can_take(background, background=True)
        run.run_until(lambda: JOBS, 5)
        started = len(JOBS) == 1 and not lock._claims and lock.can_take(background, background=True)
        check(10, claimed and fore_first and started,
              f"while a reader held the lock the Save started no job and held a claim: {claimed}; at the release a "
              f"foreground reader may take the lock and a background one may not: {fore_first}; then the job "
              f"started and the claim ended: {started} ({len(JOBS)} job(s), {len(lock._claims)} claim(s))")
    finally:
        run.close()
    run = SaveOpening(app, "b_job", reads=False)
    try:
        lock, holder = run.state.archive_lock, object()
        lock.acquire(holder)
        tick_and_save(run.tab, "P30")
        claimed = run.tab in lock._claims
        run.state.runner._process = object()  # a job of the queue runs from here on
        lock.release(holder)
        pump(app, 0.2)
        while_job = len(lock._claims)
        free = lock.can_take(background, background=True)
        run.state.runner._process = None
        check(11, claimed and while_job == 0 and free and not JOBS,
              f"claim while the lock was held: {claimed}; claims while a job of the queue runs: {while_job} "
              f"(want 0); a background reader may take the lock meanwhile: {free}; rebuilds started {len(JOBS)}")
    finally:
        run.state.runner._process = None
        run.close()

    # (12): another survey opened while the rebuild waits, and the window closed while it waits
    run = SaveOpening(app, "b_survey", reads=False)
    try:
        lock, holder = run.state.archive_lock, object()
        lock.acquire(holder)
        tick_and_save(run.tab)
        claimed = run.tab in lock._claims
        run.state.open_survey(write_survey_b(SCRATCH / "b_survey_other"), fetch_basemap=False)
        after_open = len(lock._claims)
        lock.release(holder)
        pump(app, 0.3)
        survey_ok = claimed and after_open == 0 and not JOBS and lock.can_take(background, background=True)
        survey_note = (f"another survey: claim while waiting {claimed}, claims after the opening {after_open}, "
                       f"rebuilds started {len(JOBS)}")
    finally:
        run.close()
    from mt_workbench.gui.app import MainWindow

    JOBS.clear()
    window = MainWindow(survey_yaml=write_survey_b(SCRATCH / "b_close"))
    try:
        pump(app, 0.3)
        lock, holder = window.state.archive_lock, object()
        lock.acquire(holder)
        tick_and_save(window.metadata_tab)
        claimed = window.metadata_tab in lock._claims
        window.close()
        after_close = len(lock._claims)
        lock.release(holder)
        pump(app, 0.3)
        close_ok = claimed and after_close == 0 and not JOBS
        close_note = (f"window closed: claim while waiting {claimed}, claims after the close {after_close}, rebuilds "
                      f"started {len(JOBS)}")
    finally:
        window.deleteLater()
        app.processEvents()
    check(12, survey_ok and close_ok, f"{survey_note}; {close_note}")

    # (14): with no read in flight the Save starts its job at once, as before
    run = SaveOpening(app, "b_free")
    try:
        run.run_until(run.done, 60)
        pump(app, 0.3)
        saved = tick_and_save(run.tab)
        want = run.tab.rebuild_command(STATION)
        check(14, saved and [(j[1], j[2]) for j in JOBS] == [(f"{metadata.REBUILD} {STATION}", [str(a) for a in want])],
              f"lock free: the Save started {[(j[1], j[2][3:]) for j in JOBS]} at once (want one "
              f"'{metadata.REBUILD} {STATION}' with the rebuild command line)")
        check(13, not lock_state(run.state.archive_lock),
              f"the lock after the Save with no read: {lock_state(run.state.archive_lock) or 'clean'}")
    finally:
        run.close()


def main() -> int:
    """Run the parts; return 0 on success."""
    print(f"mt_workbench imported from {mt_workbench.__file__}")
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    sys.excepthook = _record_slot_error
    app = QApplication.instance() or QApplication(sys.argv)
    for name in ("warning", "critical", "information"):
        setattr(QMessageBox, name, _box(name))
    model.read_runs = _slow_read_runs
    model.RunsCache.read = _counted_cache_read
    process._archive_runs = _stand_in_archive_runs
    real_run_now, real_raw_sites = JobRunner.run_now, State.raw_sites
    JobRunner.run_now = _recording_run_now
    State.raw_sites = _raw_sites
    try:
        part_a(app)
        part_b(app)
    finally:
        JobRunner.run_now = real_run_now
        State.raw_sites = real_raw_sites
        model.read_runs = _real_read_runs
        model.RunsCache.read = _real_cache_read
        process._archive_runs = _real_archive_runs
    check(7, not SLOT_ERRORS and not BOXES, f"{len(SLOT_ERRORS)} Qt slot errors; boxes opened: {BOXES or 'none'}")
    print()
    if failures:
        print(f"{len(failures)} FAILED:")
        for line in failures:
            print("  " + line)
        return 1
    print("PASS  lock_waiters_unit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
