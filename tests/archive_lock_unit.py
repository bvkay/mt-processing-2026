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
   the runs cache).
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
        return {"reads": list(READS), "events": dict(EVENTS), "holders": holders, "asked": list(ASKED)}
    finally:
        chart.wait()
        store.wait()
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
