# -*- coding: utf-8 -*-
"""
Unit test for the kept Grids of mt_workbench.gui.archive.load_grid

`load_grid` keeps the Grid it built, keyed by the resolved path, the
survey, the station and the channel choice, with the archive's modification
time and size, and returns it while both are unchanged. The archive is a
small one written with the mth5 API in the scratch directory (three runs of
ex, ey, hx and hy at 1 Hz). Every h5py file open and every MTH5 open is
counted. No Qt.

Usage:
    python tests/grid_cache_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

This test fails if:

1. A second call for an unchanged archive opens a file (h5py or MTH5), or
   returns a Grid that is not equal to the first.
2. After an in-place h5py edit of a run end, or after `os.replace` by a
   rebuilt copy, a call does not read the archive again, or returns another
   Grid than a read of the changed archive gives; or the store holds more
   than one entry for the key.
3. A read that raises is kept: the next call does not open the file, or
   does not return the Grid of the archive.
4. A Grid is kept although the archive changed during its read (its time
   and size after the read differ from those before it): the store holds
   an entry for it, or the next call opens no file.
5. Another channel choice does not get its own Grid, or its call returns
   the Grid of the other choice.
6. Two threads calling at once do not both get a Grid equal to a read of
   the archive.
7. `clear_kept_grids` leaves a Grid kept: the next call does not open the
   file.
8. Two calls for one archive under two spellings of its path (relative,
   then absolute; and absolute, then relative on a second archive) do not
   each return a Grid whose `path` is the spelling that call passed, or
   the second call opens a file, or the two Grids differ in any other
   field.
9. After a Grid is kept for one survey of an archive that holds the
   station under two surveys, a call under a survey name the archive does
   not hold does not raise the exception a read without kept Grids
   raises, or a call under the second survey does not return that
   survey's Grid (equal to a read without kept Grids).
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mt_metadata.timeseries import Electric, Magnetic  # noqa: E402
from mth5.mth5 import MTH5  # noqa: E402

from _scratch import scratch_dir  # noqa: E402
from mt_workbench.gui import archive  # noqa: E402

SCRATCH = scratch_dir("grid_cache_unit")
PATH = SCRATCH / "G01.h5"
SURVEY, STATION = "GC", "G01"
GROUP = f"Experiment/Surveys/{SURVEY}/Stations/{STATION}"
T0 = pd.Timestamp("2021-03-01T00:00:00", tz="UTC")
FAILS: list[str] = []
OPENS = {"n": 0}
_h5_init = h5py.File.__init__
_open_mth5 = MTH5.open_mth5


def _counting_init(self, name, *args, **kwargs):
    if isinstance(name, (str, os.PathLike)):  # h5py also builds File objects from open ids
        OPENS["n"] += 1
    _h5_init(self, name, *args, **kwargs)


def _counting_open(self, *args, **kwargs):
    OPENS["n"] += 1
    return _open_mth5(self, *args, **kwargs)


h5py.File.__init__ = _counting_init
MTH5.open_mth5 = _counting_open


def check(ok: bool, line: str) -> None:
    """Record a failed check and print every check."""
    print(("  ok    " if ok else "  FAIL  ") + line)
    if not ok:
        FAILS.append(line)


def build(path: Path, n_runs: int = 3) -> None:
    """Write the test archive: `n_runs` runs of 100 s, one every hour."""
    if path.exists():
        path.unlink()
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        station = m.add_station(STATION, survey=SURVEY)
        for k in range(n_runs):
            t0 = T0 + pd.Timedelta(hours=k)
            t1 = t0 + pd.Timedelta(seconds=99)
            run = station.add_run(f"sr1_{k + 1:03d}")
            for comp in ("ex", "ey", "hx", "hy"):
                md = Electric() if comp.startswith("e") else Magnetic()
                md.component, md.sample_rate = comp, 1.0
                md.time_period.start, md.time_period.end = t0.isoformat(), t1.isoformat()
                run.add_channel(comp, md.type, np.arange(100, dtype=np.int32), channel_metadata=md)
            run.metadata.update_time_period()
            run.write_metadata()
    finally:
        m.close_mth5()


def clear() -> None:
    """Empty the store (`clear_kept_grids`; a `load_grid` without one keeps nothing)."""
    emptier = getattr(archive, "clear_kept_grids", None)
    if emptier is not None:
        emptier()


def fresh(comps=None):
    """Read the Grid of the archive as it is now, past the store."""
    clear()
    return archive.load_grid(PATH, SURVEY, STATION, comps)


def calls(comps=None):
    """Return (Grid, files opened) of one `load_grid` call."""
    OPENS["n"] = 0
    grid = archive.load_grid(PATH, SURVEY, STATION, comps)
    return grid, OPENS["n"]


def entries():
    """Return the number of kept entries for the test archive's all-channel key."""
    key = (str(PATH.resolve()), SURVEY, STATION, None)
    return sum(1 for k in getattr(archive, "_KEPT", {}) if k == key)


def test_unchanged() -> None:
    """Clause 1."""
    clear()
    first, opened_first = calls()
    second, opened_second = calls()
    check(opened_first > 0, f"the first call reads the archive ({opened_first} opens)")
    check(opened_second == 0, f"a second call for an unchanged archive opens no file ({opened_second} opens)")
    check(second == first, "the second call returns an equal Grid")


def test_changed() -> None:
    """Clause 2."""
    clear()
    before, _ = calls()
    time.sleep(0.05)
    with h5py.File(PATH, "r+") as handle:
        for target in ("sr1_003", "sr1_003/ex", "sr1_003/ey", "sr1_003/hx", "sr1_003/hy"):
            handle[f"{GROUP}/{target}"].attrs["time_period.end"] = "2021-03-01T02:01:00+00:00"
    after, opened = calls()
    want = fresh()
    check(opened > 0 and after == want and after != before,
          f"after an in-place edit of a run end the archive is read again ({opened} opens; end "
          f"{after.runs[-1][2]} was {before.runs[-1][2]})")
    clear()
    calls()
    time.sleep(0.05)
    with h5py.File(PATH, "r+") as handle:
        handle[f"{GROUP}/sr1_003"].attrs["time_period.end"] = "2021-03-01T02:01:10+00:00"
    calls()
    check(entries() == 1, f"one entry per key after a changed archive is read again ({entries()})")
    rebuilt = SCRATCH / "G01_rebuilt.h5"
    build(rebuilt, n_runs=2)
    calls()
    os.replace(rebuilt, PATH)
    replaced, opened = calls()
    want = fresh()
    check(opened > 0 and replaced == want and len(replaced.runs) == 2,
          f"after os.replace by a rebuilt copy the archive is read again ({opened} opens, "
          f"{len(replaced.runs)} runs)")
    build(PATH)


def test_raise_not_kept() -> None:
    """Clause 3."""
    clear()
    real_open = archive._open

    def failing_open(path):
        raise OSError("unable to open (made to fail here)")

    archive._open = failing_open
    try:
        try:
            archive.load_grid(PATH, SURVEY, STATION)
            raised = False
        except OSError:
            raised = True
    finally:
        archive._open = real_open
    grid, opened = calls()
    check(raised and opened > 0 and grid == fresh(),
          f"a read that raises is not kept: the next call reads the archive ({opened} opens)")


def test_change_during_read() -> None:
    """Clause 4."""
    clear()
    real_grid = archive._grid

    def touching_grid(*args, **kwargs):
        out = real_grid(*args, **kwargs)
        later = time.time() + 5
        os.utime(PATH, (later, later))
        return out

    archive._grid = touching_grid
    try:
        calls()
    finally:
        archive._grid = real_grid
    held = entries()
    _grid, opened = calls()
    check(held == 0 and opened > 0, f"a Grid read while the archive changed is not kept ({held} entries kept, "
                                    f"{opened} opens on the next call)")


def test_channel_choice() -> None:
    """Clause 5."""
    clear()
    all_comps, _ = calls()
    hx, opened_hx = calls(["hx"])
    again, opened_again = calls()
    hx_again, opened_hx_again = calls(["hx"])
    check(opened_hx > 0 and hx.comps == ["hx"] and all_comps.comps != ["hx"],
          f"another channel choice is read as its own entry ({opened_hx} opens, {hx.comps} and {all_comps.comps})")
    check(opened_again == 0 and again == all_comps and opened_hx_again == 0 and hx_again == hx,
          "each choice then returns its own kept Grid with no file opened")


def test_threads() -> None:
    """Clause 6."""
    want = fresh()
    clear()
    barrier = threading.Barrier(2)
    out: list = [None, None]

    def worker(i):
        barrier.wait()
        out[i] = archive.load_grid(PATH, SURVEY, STATION)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=120)
    check(out[0] == want and out[1] == want, "two threads calling at once both get a Grid equal to a read")


def test_clear() -> None:
    """Clause 7."""
    calls()
    clear()
    _grid, opened = calls()
    check(opened > 0, f"after clear_kept_grids the next call reads the archive ({opened} opens)")


def test_path_spelling() -> None:
    """Clause 8."""
    second = SCRATCH / "G02.h5"
    shutil.copy(PATH, second)
    here = os.getcwd()
    os.chdir(SCRATCH)
    try:
        for path, relative_first in ((PATH, True), (second, False)):
            relative, absolute = Path(path.name), path.resolve()
            spellings = (relative, absolute) if relative_first else (absolute, relative)
            clear()
            first = archive.load_grid(spellings[0], SURVEY, STATION)
            OPENS["n"] = 0
            later = archive.load_grid(spellings[1], SURVEY, STATION)
            opened = OPENS["n"]
            rest_equal = replace(later, path=first.path) == first
            check(first.path == spellings[0] and later.path == spellings[1] and opened == 0 and rest_equal,
                  f"{path.name}, {'relative then absolute' if relative_first else 'absolute then relative'}: "
                  f"paths {str(first.path)!r} and {str(later.path)!r}, {opened} opens on the second call, "
                  f"other fields equal {rest_equal}")
    finally:
        os.chdir(here)


def build_two_surveys(path: Path) -> None:
    """Write an archive of station G01 in survey GC (three runs) and in survey GC2 (two runs, a day later)."""
    build(path)
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="a")
    try:
        m.add_survey("GC2")
        station = m.add_station(STATION, survey="GC2")
        for k in range(2):
            t0 = T0 + pd.Timedelta(days=1, hours=k)
            run = station.add_run(f"sr1_{k + 1:03d}")
            for comp in ("ex", "hx"):
                md = Electric() if comp.startswith("e") else Magnetic()
                md.component, md.sample_rate = comp, 1.0
                md.time_period.start = t0.isoformat()
                md.time_period.end = (t0 + pd.Timedelta(seconds=99)).isoformat()
                run.add_channel(comp, md.type, np.arange(100, dtype=np.int32), channel_metadata=md)
            run.metadata.update_time_period()
            run.write_metadata()
    finally:
        m.close_mth5()


def outcome(fn, *args):
    """Return ("ok", value) or ("raises", exception class name) of a call."""
    try:
        return "ok", fn(*args)
    except Exception as error:  # noqa: BLE001 - the clause compares the class with a read without kept Grids
        return "raises", type(error).__name__


def test_survey_in_key() -> None:
    """Clause 9."""
    path = SCRATCH / "G03.h5"
    build_two_surveys(path)
    clear()
    unkept_other = outcome(archive.load_grid, path, "NOT_HELD", STATION)
    clear()
    unkept_gc2 = archive.load_grid(path, "GC2", STATION)
    clear()
    kept_gc = archive.load_grid(path, SURVEY, STATION)
    other = outcome(archive.load_grid, path, "NOT_HELD", STATION)
    check(unkept_other[0] == "raises" and other == unkept_other,
          f"after a Grid is kept for {SURVEY}, a survey the archive does not hold: {other[0]} {other[1] if other[0] == 'raises' else ''} "
          f"(a read without kept Grids: {unkept_other[0]} {unkept_other[1] if unkept_other[0] == 'raises' else ''})")
    gc2 = archive.load_grid(path, "GC2", STATION)
    check(gc2 == unkept_gc2 and gc2.survey == "GC2" and gc2 != kept_gc and len(gc2.runs) == 2,
          f"after a Grid is kept for {SURVEY}, survey GC2 gets its own Grid ({gc2.survey}, {len(gc2.runs)} runs, "
          f"first {gc2.runs[0][1]})")


def main() -> int:
    build(PATH)
    start = time.time()
    for test in (test_unchanged, test_changed, test_raise_not_kept, test_change_during_read,
                 test_channel_choice, test_threads, test_clear, test_path_spelling, test_survey_in_key):
        test()
    if FAILS:
        print(f"FAIL  grid_cache_unit ({len(FAILS)} checks failed)")
        for line in FAILS:
            print("  " + line)
        return 1
    print(f"PASS  grid_cache_unit (0 checks failed, {time.time() - start:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
