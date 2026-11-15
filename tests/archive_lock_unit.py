# -*- coding: utf-8 -*-
"""
Unit test for the two kinds of archive reader (mt_workbench.gui.reader.ArchiveLock, run headless)

Part 1 drives an `ArchiveLock` alone with three stand-in readers: two
foreground, one background. Part 2 opens a survey of 40 sites, P01-P40, at
1 Hz with an empty placeholder archive per site and a basemap.json (so no
fetch starts), in a `State` with an `AvailabilityChart`, driven as the
Stacks tab drives it. A stand-in for `availability_model.read_runs` takes
0.25 s per archive and records each read with its times. The segment
store's `load_segment` and `compute_segment_qc` are replaced by stand-ins
that take 0.3 s and 1.0 s and record their times. A window is requested
from the store (`SegmentStore.request`, as a click on a window makes it)
once the chart's first batch of 16 has read two archives.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/archive_lock_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. (lock alone) a background reader takes a free lock while a foreground
   reader waits; `wait_for` against a background holder emits no
   `give_up`; after a release that no waiting reader takes, the background
   reader cannot take the lock; or a background reader can take it while
   a foreground reader holds a claim (`hold_back`), or cannot after
   `let_go`;
2. the store's worker starts its read later than 0.6 s after the request
   made while the chart's batch is in flight (one archive is 0.25 s);
3. any archive is read other than once over the whole opening (by the
   stand-in read, and by the chart's batches asking the runs cache), or
   an archive is not read;
4. a background read starts between the store's `loaded` (its files
   closed) and its result;
5. with no request, the batches are other than 16, 16 and 8 archives, one
   after the other, each read once;
6. a Qt slot raised;
7. a mutant `_batch_read` that queues a stopped batch again whole passes
   clause 3, or the mutant BATCH = 8 passes clause 5 (so both
   clauses can fail);
8. a Compute pressed on the Cross-powers tab while the chart's batch is in
   flight starts later than 0.6 s after the press, or an archive is read
   other than once over that opening (by the stand-in read, and asked of
   the runs cache);
9. the segment store starts other than one worker for a request that
   ends with a result, for one whose read fails and for one whose
   spectra fail, or, for five requests made in a row while a worker
   computes its spectra, other than one worker for the first and one for
   the last (none for the three between);
10. a worker that ends without a result or a failure leaves the store
    busy or a claim on the lock, or the chart's batches do not read every
    archive afterwards;
11. the chart holds the lock after its last batch when the save of the
    kept runs raises, or a batch queued afterwards does not run;
12. right after a batch is stopped for a foreground reader, the archives
    it left are not at the head of the chart's queue in their order, or
    no batch was stopped.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import traceback
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench.gui import availability, segment_store  # noqa: E402
from mt_workbench.gui import availability_model as model  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.reader import ArchiveLock  # noqa: E402

SCRATCH = scratch_dir("archive_lock_unit")
SITES = [f"P{i:02d}" for i in range(1, 41)]
T0 = pd.Timestamp("2024-01-10 00:00", tz="UTC")
READ_S, LOAD_S, QC_S = 0.25, 0.3, 1.0
PROCESSING = {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0}

SLOT_ERRORS: list[str] = []
READS: list[tuple[str, float, float, int]] = []  # (site, start, end, thread id) per archive read
EVENTS: dict[str, float] = {}
_lock = threading.Lock()
failures: list[str] = []
_real_read_runs = model.read_runs
_real_load = segment_store.load_segment
_real_qc = segment_store.compute_segment_qc


def check(clause: int, ok: bool, msg: str) -> None:
    """Print a PASS or FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + f"{clause}. {msg}")
    if not ok:
        failures.append(f"{clause}. {msg}")


def _record_slot_error(exc_type, exc, tb) -> None:
    """Record an exception raised inside a Qt slot (PySide6 prints it instead of raising)."""
    SLOT_ERRORS.append("".join(traceback.format_exception(exc_type, exc, tb)))
    sys.stderr.write(SLOT_ERRORS[-1])


def _slow_read_runs(path, site: str, survey_name: str) -> dict:
    """Stand-in for `availability_model.read_runs`: 0.25 s per archive, recorded."""
    start = time.perf_counter()
    time.sleep(READ_S)
    with _lock:
        READS.append((site, start, time.perf_counter(), threading.get_ident()))
    k = int(site[1:])
    runs = [(int(T0.value + k * 3.6e12), int(T0.value + (k + 5) * 3.6e12))]
    return {"all": runs, "H": list(runs), "E": list(runs), "dc": {}}


def _slow_load(*args, **kwargs):
    """Stand-in for `load_segment`: 0.3 s, recorded."""
    EVENTS.setdefault("load_start", time.perf_counter())
    time.sleep(LOAD_S)
    return types.SimpleNamespace(name="segment")


def _slow_qc(*args, **kwargs):
    """Stand-in for `compute_segment_qc`: 1.0 s, recorded."""
    EVENTS.setdefault("qc_start", time.perf_counter())
    time.sleep(QC_S)
    EVENTS.setdefault("qc_end", time.perf_counter())
    return types.SimpleNamespace(note="")


ASKED: list[str] = []  # the sites the chart's batches asked the runs cache to read
_real_cache_read = model.RunsCache.read


def _counted_cache_read(self, survey, site, path):
    """`RunsCache.read`, recording the site."""
    with _lock:
        ASKED.append(site)
    return _real_cache_read(self, survey, site, path)


def write_survey(folder: Path) -> Path:
    """Write the 40-site survey with placeholder archives and a basemap.json; return survey.yaml."""
    if folder.exists():
        shutil.rmtree(folder)
    mth5 = folder / "work" / "mth5"
    mth5.mkdir(parents=True)
    (folder / "work" / "basemap.json").write_text("{}", encoding="utf-8")
    for site in SITES:
        (mth5 / f"{site}.h5").write_bytes(b"")
    survey = {"name": "lock_unit", "instrument": "lemi424", "sample_rate": 1, "timezone": "UTC",
              "data_root": str(folder / "no_drive"), "workspace": str(folder / "work"),
              "processing": PROCESSING, "sites": {s: {} for s in SITES}}
    path = folder / "survey.yaml"
    path.write_text(yaml.safe_dump(survey, sort_keys=False), encoding="utf-8")
    return path


def part_1() -> None:
    """Clause 1: the lock alone."""
    lock = ArchiveLock()
    if not hasattr(lock, "wait_for"):
        check(1, False, "the lock has no foreground and background readers (no wait_for)")
        return
    fore, other, back = object(), object(), object()
    asked: list[int] = []
    lock.give_up.connect(lambda: asked.append(1))
    lock.acquire(back, background=True)
    lock.wait_for(fore)
    gave = len(asked)
    lock.release(back)  # nobody connected retries: the waiter no longer waits
    after_stale = lock.can_take(back, background=True)
    lock.acquire(other)
    lock.wait_for(fore)
    lock.release(other)
    # a waiter that takes the lock in a slot of `changed`
    taken: list[object] = []

    def retry():
        if lock.holder is None and lock.acquire(fore):
            taken.append(fore)

    lock.acquire(other)
    lock.wait_for(fore)
    refused = not lock.acquire(back, background=True)
    lock.changed.connect(retry)
    lock.release(other)
    lock.changed.disconnect(retry)
    fore_took = lock.holder is fore
    lock.release(fore)
    lock.hold_back(fore)
    claimed = not lock.can_take(back, background=True) and lock.can_take(other)
    lock.let_go(fore)
    freed = lock.can_take(back, background=True)
    check(1, gave == 1 and after_stale and refused and fore_took and claimed and freed,
          f"give_up emitted {gave} time (want 1); background may take after a stale wait: {after_stale}; "
          f"background refused while a foreground reader waits: {refused}; the waiter took the lock on release: "
          f"{fore_took}; claim holds back the background and lets a foreground reader in: {claimed}; free "
          f"after let_go: {freed}")


def run_opening(app, label: str, click: bool) -> dict:
    """Open the survey and let the chart read; with `click`, request a window from the store meanwhile."""
    READS.clear()
    EVENTS.clear()
    ASKED.clear()
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    chart = availability.AvailabilityChart(state)
    store = state.segment_store
    holders: list[tuple[float, str]] = []
    state.archive_lock.changed.connect(lambda: holders.append(
        (time.perf_counter(), type(state.archive_lock.holder).__name__)))
    store.segment_loaded.connect(lambda _s: EVENTS.setdefault("segment", time.perf_counter()))
    store.qc_ready.connect(lambda _q: EVENTS.setdefault("result", time.perf_counter()))
    store.qc_failed.connect(lambda m: EVENTS.setdefault("failed", time.perf_counter()))
    real_loaded = store._on_loaded
    real_batch_read = chart._batch_read
    stops: list[tuple[list, list]] = []  # (archives a stopped batch left, the queue's head right after)

    def batch_read(tag, value):
        real_batch_read(tag, value)
        left = value[1] if isinstance(value, tuple) else []
        if left:
            stops.append((list(left), list(chart._queue[:len(left)])))

    chart._batch_read = batch_read

    def on_loaded(params):
        EVENTS.setdefault("loaded", time.perf_counter())
        real_loaded(params)

    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        store._on_loaded = on_loaded  # after open_survey: the worker connects at its start
        chart.reload()
        end = time.time() + 120
        requested = False
        while time.time() < end:
            app.processEvents()
            if click and not requested and len(READS) >= 2 and chart._thread is not None:
                EVENTS["request"] = time.perf_counter()
                store.request("P30", T0, T0 + pd.Timedelta(hours=1), None, store.win_s, store.step_s)
                requested = True
            done = chart.reads_pending() == 0 and not chart._dirty and len(READS) >= len(SITES)
            if done and (not click or "result" in EVENTS or "failed" in EVENTS):
                break
            time.sleep(0.005)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)
        return {"reads": list(READS), "events": dict(EVENTS), "holders": holders, "asked": list(ASKED),
                "stops": stops}
    finally:
        chart.wait()
        store.wait()
        state.masks_reader.wait()
        chart.close()
        app.processEvents()


WORKER_RUNS: list = []  # the params of each SegmentWorker run
_real_worker_run = segment_store.SegmentWorker.run


def _counted_worker_run(self):
    """`SegmentWorker.run`, recording its params."""
    with _lock:
        WORKER_RUNS.append(self.params)
    _real_worker_run(self)


def _failing_load(*args, **kwargs):
    """Stand-in for `load_segment` that fails after 0.3 s."""
    time.sleep(LOAD_S)
    raise ValueError("stand-in: the window is outside the record")


def _failing_qc(*args, **kwargs):
    """Stand-in for `compute_segment_qc` that fails after 1.0 s."""
    EVENTS.setdefault("qc_start", time.perf_counter())
    time.sleep(QC_S)
    raise ValueError("stand-in: the spectra failed")


def _silent_run(self):
    """Stand-in for `SegmentWorker.run` that closes its files and ends with no result and no failure."""
    with _lock:
        WORKER_RUNS.append(self.params)
    time.sleep(LOAD_S)
    self.loaded.emit(self.params)


def run_requests(app, label: str, mode: str) -> dict:
    """Request windows from the segment store on a survey with no chart; count the workers per request.

    Args:
        app: The QApplication.
        label (str): The scratch folder of the case.
        mode (str): "result", "load_fails", "qc_fails" (one request each) or
            "reselect" (one request, then five more in a row once its
            spectra have started).

    Returns:
        dict: ``runs`` {window start hour: workers run}, ``asked`` (the
        hours requested), ``busy`` (the store still busy at the end).
    """
    EVENTS.clear()
    WORKER_RUNS.clear()
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    store = state.segment_store
    segment_store.load_segment = _failing_load if mode == "load_fails" else _slow_load
    segment_store.compute_segment_qc = _failing_qc if mode == "qc_fails" else _slow_qc
    segment_store.SegmentWorker.run = _counted_worker_run
    asked = [0]

    def ask(hour):
        store.request("P30", T0 + pd.Timedelta(hours=hour), T0 + pd.Timedelta(hours=hour + 1), None,
                      store.win_s, store.step_s)

    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        ask(0)
        end = time.time() + 30
        while time.time() < end:
            app.processEvents()
            if mode == "reselect" and len(asked) == 1 and "qc_start" in EVENTS:
                for hour in range(1, 6):
                    ask(hour)
                    asked.append(hour)
            if store._thread is None and store._running is None:
                break
            time.sleep(0.005)
        tail = time.time() + 1.5  # a second worker would start at once; give it time to show
        while time.time() < tail:
            app.processEvents()
            time.sleep(0.005)
        runs = {}
        for params in WORKER_RUNS:
            hour = int((params.start - T0) / pd.Timedelta(hours=1))
            runs[hour] = runs.get(hour, 0) + 1
        return {"runs": runs, "asked": asked, "busy": store.busy or store._running is not None}
    finally:
        store.wait()
        state.masks_reader.wait()
        segment_store.SegmentWorker.run = _real_worker_run
        segment_store.load_segment = _slow_load
        segment_store.compute_segment_qc = _slow_qc
        app.processEvents()


def run_silent_worker(app, label: str) -> dict:
    """A worker that ends with no result and no failure, made before the chart's reads start."""
    READS.clear()
    EVENTS.clear()
    ASKED.clear()
    WORKER_RUNS.clear()
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    chart = availability.AvailabilityChart(state)
    store = state.segment_store
    segment_store.SegmentWorker.run = _silent_run
    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        store.request("P30", T0, T0 + pd.Timedelta(hours=1), None, store.win_s, store.step_s)
        end = time.time() + 5
        while time.time() < end and not WORKER_RUNS:
            app.processEvents()
            time.sleep(0.005)
        tail = time.time() + 1.0
        while time.time() < tail:
            app.processEvents()
            time.sleep(0.005)
        chart.reload()
        end = time.time() + 60
        while time.time() < end:
            app.processEvents()
            if chart.reads_pending() == 0 and not chart._dirty and len(READS) >= len(SITES):
                break
            time.sleep(0.005)
        lock = state.archive_lock
        return {"workers": len(WORKER_RUNS), "busy": store.busy, "claims": len(lock._claims),
                "read": len({r[0] for r in READS})}
    finally:
        segment_store.SegmentWorker.run = _real_worker_run
        chart.wait()
        try:
            store.wait()
        except RuntimeError:  # the store still names a worker whose object is gone (the case failed)
            pass
        state.masks_reader.wait()
        chart.close()
        app.processEvents()


MARK = "stand-in: no thread can be started"


def run_save_raises(app, label: str) -> dict:
    """Let the chart read every archive with a save of the kept runs that raises; then queue two more reads."""
    READS.clear()
    ASKED.clear()
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    chart = availability.AvailabilityChart(state)

    def raising_save(wait: bool = False):
        raise RuntimeError(MARK)

    chart._save_kept = raising_save  # as `threading.Thread.start` raises when no thread can be made
    errors_before = len(SLOT_ERRORS)
    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        chart.reload()
        end = time.time() + 60
        while time.time() < end:
            app.processEvents()
            if (chart.reads_pending() == 0 and not chart._dirty and len(READS) >= len(SITES)
                    and chart._thread is None):
                break
            time.sleep(0.005)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)
        holder = type(state.archive_lock.holder).__name__ if state.archive_lock.busy else None
        ASKED.clear()
        chart._queue_reads(["P01", "P02"])
        end = time.time() + 10
        while time.time() < end and not ({"P01", "P02"} <= set(ASKED) and chart._thread is None):
            app.processEvents()
            time.sleep(0.005)
        raised = [e for e in SLOT_ERRORS[errors_before:] if MARK in e]
        SLOT_ERRORS[errors_before:] = [e for e in SLOT_ERRORS[errors_before:] if MARK not in e]  # the case
        return {"holder": holder, "asked": sorted(set(ASKED)), "raised": len(raised),
                "free_at_end": not state.archive_lock.busy}
    finally:
        del chart._save_kept
        chart.wait()
        state.masks_reader.wait()
        chart.close()
        app.processEvents()


def run_compute(app, label: str) -> dict:
    """Open the survey and let the chart read; press Compute on a Cross-powers tab once a batch is in flight.

    The tab's compute function is replaced by a stand-in that records its start and raises at once (the tab
    then says the compute failed), so the time measured is the wait for the archive lock alone.
    """
    from mt_workbench.gui.tabs import crosspower as xp

    READS.clear()
    EVENTS.clear()
    ASKED.clear()
    survey_yaml = write_survey(SCRATCH / label)
    state = State(REPO)
    chart = availability.AvailabilityChart(state)
    tab = xp.CrossPowerTab(state)
    real_compute = xp._compute

    def stand_in(*args, **kwargs):
        EVENTS.setdefault("compute_start", time.perf_counter())
        raise RuntimeError("stand-in compute")

    xp._compute = stand_in
    try:
        state.open_survey(survey_yaml, fetch_basemap=False)
        chart.reload()
        end = time.time() + 120
        pressed = False
        while time.time() < end:
            app.processEvents()
            if not pressed and len(READS) >= 2 and chart._thread is not None:
                EVENTS["press"] = time.perf_counter()
                tab._pending = ("P30", "P31", xp.OVERLAP, T0, T0 + pd.Timedelta(hours=1),
                                str(state.archive_path("P30")), str(state.archive_path("P31")))
                tab._kick()  # what Compute does once its combos give a site, a remote and a window
                pressed = True
            done = chart.reads_pending() == 0 and not chart._dirty and len(READS) >= len(SITES)
            if done and "compute_start" in EVENTS and tab._thread is None:
                break
            time.sleep(0.005)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)
        return {"reads": list(READS), "events": dict(EVENTS), "asked": list(ASKED)}
    finally:
        xp._compute = real_compute
        chart.wait()
        if tab._thread is not None:
            tab._thread.wait()
        state.masks_reader.wait()
        chart.close()
        tab.close()
        app.processEvents()


BATCHES: list[tuple[int, int]] = []  # (archives given, archives left) per batch
_real_read_batch = availability._read_batch


def _recorded_read_batch(cache, survey, items, *args):
    """`availability._read_batch`, recording how many archives each batch was given and left."""
    out = _real_read_batch(cache, survey, items, *args)
    left = out[1] if isinstance(out, tuple) else []
    with _lock:
        BATCHES.append((len(items), len(left)))
    return out


def main() -> int:
    """Run both parts; return 0 on success."""
    print(f"mt_workbench imported from {mt_workbench.__file__}")
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    sys.excepthook = _record_slot_error
    app = QApplication.instance() or QApplication(sys.argv)
    part_1()
    model.read_runs = _slow_read_runs
    model.RunsCache.read = _counted_cache_read
    availability._read_batch = _recorded_read_batch
    segment_store.load_segment = _slow_load
    segment_store.compute_segment_qc = _slow_qc
    try:
        seen = run_opening(app, "click", click=True)
        ev = seen["events"]
        wait = ev.get("load_start", float("inf")) - ev.get("request", 0.0)
        check(2, wait <= 0.6, f"the worker started its read {wait:.2f} s after the request (want <= 0.6 s; "
                              f"one archive is {READ_S} s)")
        counts = {site: sum(r[0] == site for r in seen["reads"]) for site in SITES}
        twice = {s: n for s, n in counts.items() if n != 1}
        asked = {s: seen["asked"].count(s) for s in SITES if seen["asked"].count(s) != 1}
        check(3, not twice and not asked,
              f"archives read other than once: {twice or 'none'} ({len(seen['reads'])} reads of {len(SITES)} "
              f"archives); asked of the runs cache other than once: {asked or 'none'}")
        lo, hi = ev.get("loaded"), ev.get("result")
        between = [r[0] for r in seen["reads"] if lo is not None and hi is not None and lo < r[1] < hi]
        when = {k: "-" if ev.get(k) is None else f"{ev[k] - ev['request']:.2f}" for k in ("loaded", "result")}
        check(4, lo is not None and hi is not None and not between,
              f"background reads started between the worker's loaded and its result: {between or 'none'} "
              f"(loaded {when['loaded']} s, result {when['result']} s after the request)")
        stops = seen["stops"]
        check(12, bool(stops) and all(left == head for left, head in stops),
              f"{len(stops)} batch stopped; the archives it left at the head of the queue in their order: "
              f"{[left == head for left, head in stops]} (left {[s[0][:3] for s in stops]}, queue head "
              f"{[s[1][:3] for s in stops]})")
        BATCHES.clear()
        plain = run_opening(app, "plain", click=False)
        counts = {site: sum(r[0] == site for r in plain["reads"]) for site in SITES}
        check(5, BATCHES == [(16, 0), (16, 0), (8, 0)] and all(n == 1 for n in counts.values()),
              f"with no request: (given, left) per batch {BATCHES} (want 16, 16 and 8, none left); every "
              f"archive read once: {all(n == 1 for n in counts.values())}")
        pressed = run_compute(app, "compute")
        ev = pressed["events"]
        wait = ev.get("compute_start", float("inf")) - ev.get("press", 0.0)
        twice = {s: sum(r[0] == s for r in pressed["reads"]) for s in SITES}
        twice = {s: n for s, n in twice.items() if n != 1}
        asked = {s: pressed["asked"].count(s) for s in SITES if pressed["asked"].count(s) != 1}
        check(8, wait <= 0.6 and not twice and not asked,
              f"the Cross-powers compute started {wait:.2f} s after the press (want <= 0.6 s; one archive is "
              f"{READ_S} s); archives read other than once: {twice or 'none'}; asked of the runs cache other "
              f"than once: {asked or 'none'}")
    finally:
        model.read_runs = _real_read_runs
        model.RunsCache.read = _real_cache_read
        availability._read_batch = _real_read_batch
        segment_store.load_segment = _real_load
        segment_store.compute_segment_qc = _real_qc
    model.read_runs = _slow_read_runs
    model.RunsCache.read = _counted_cache_read
    availability._read_batch = _recorded_read_batch
    segment_store.load_segment = _slow_load
    segment_store.compute_segment_qc = _slow_qc
    try:
        per_case = {}
        for mode in ("result", "load_fails", "qc_fails", "reselect"):
            per_case[mode] = run_requests(app, f"requests_{mode}", mode)
        plain_ok = all(per_case[m]["runs"] == {0: 1} and not per_case[m]["busy"]
                       for m in ("result", "load_fails", "qc_fails"))
        again = per_case["reselect"]
        check(9, plain_ok and again["runs"] == {0: 1, 5: 1} and not again["busy"],
              "workers per window requested (by its start hour): "
              + "; ".join(f"{m} {per_case[m]['runs']} (asked {per_case[m]['asked']})" for m in per_case)
              + " (want one worker for each request that runs: {0: 1}, and {0: 1, 5: 1} for the reselections)")
        silent = run_silent_worker(app, "silent")
        check(10, silent["workers"] == 1 and not silent["busy"] and silent["claims"] == 0
              and silent["read"] == len(SITES),
              f"a worker that ended with no result: workers {silent['workers']}; store busy afterwards "
              f"{silent['busy']}; claims left on the lock {silent['claims']}; archives the chart read afterwards "
              f"{silent['read']} of {len(SITES)}")
        saved = run_save_raises(app, "save_raises")
        check(11, saved["raised"] >= 1 and saved["holder"] is None and saved["asked"] == ["P01", "P02"],
              f"the save raised {saved['raised']} times; lock holder after the last batch: {saved['holder']} "
              f"(want None); the batch queued afterwards asked {saved['asked']} (want P01, P02); lock free at "
              f"the end: {saved['free_at_end']}")
    finally:
        segment_store.SegmentWorker.run = _real_worker_run
        model.read_runs = _real_read_runs
        model.RunsCache.read = _real_cache_read
        availability._read_batch = _real_read_batch
        segment_store.load_segment = _real_load
        segment_store.compute_segment_qc = _real_qc
    check(6, not SLOT_ERRORS, f"{len(SLOT_ERRORS)} Qt slot errors")
    mutants_tripped = []
    real_batch_read = availability.AvailabilityChart._batch_read

    def requeuing_batch_read(self, tag, value):
        errors, left = value
        return real_batch_read(self, tag, (errors, list(tag[1]) if left else []))

    model.read_runs = _slow_read_runs
    model.RunsCache.read = _counted_cache_read
    availability._read_batch = _recorded_read_batch
    segment_store.load_segment = _slow_load
    segment_store.compute_segment_qc = _slow_qc
    real_batch = availability.BATCH
    try:
        availability.AvailabilityChart._batch_read = requeuing_batch_read
        seen = run_opening(app, "mutant_requeue", click=True)
        availability.AvailabilityChart._batch_read = real_batch_read
        again = [s for s in SITES if seen["asked"].count(s) > 1]
        mutants_tripped.append(bool(again))
        availability.BATCH = 8
        BATCHES.clear()
        run_opening(app, "mutant_batch", click=False)
        mutants_tripped.append(BATCHES != [(16, 0), (16, 0), (8, 0)])
    finally:
        availability.AvailabilityChart._batch_read = real_batch_read
        availability.BATCH = real_batch
        model.read_runs = _real_read_runs
        model.RunsCache.read = _real_cache_read
        availability._read_batch = _real_read_batch
        segment_store.load_segment = _real_load
        segment_store.compute_segment_qc = _real_qc
    check(7, all(mutants_tripped),
          f"the requeuing mutant fails clause 3: {mutants_tripped[0]}; the BATCH = 8 mutant fails clause 5: "
          f"{mutants_tripped[1]}")
    print()
    if failures:
        print(f"{len(failures)} FAILED:")
        for line in failures:
            print("  " + line)
        return 1
    print("PASS  archive_lock_unit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
