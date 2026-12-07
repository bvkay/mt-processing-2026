# -*- coding: utf-8 -*-
"""
Unit test for the Grid read of mt_workbench.gui.archive (`_read_grid`)

`_read_grid` reaches the station's HDF5 group through the open MTH5 without
`MTH5.get_station`, which builds the station's metadata and a Run object for
every run it lists (seconds for a burst archive of thousands of runs). The
Grid it returns is compared field for field with the read as it was at
9213fd8 (`old_read_grid`, its body kept below), on two archives written
with the mth5 API in the scratch directory: a burst archive (60 runs of 2 s
at 256 Hz, one every 30 s), the same with its last run cut to 1.25 s (its
length is the last run's own, not the first's) and a continuous one (one
run of 1 h at 16 Hz). No Qt.

Usage:
    python tests/grid_read_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - on any archive, any field of the Grid `_read_grid` returns differs
    from the field of the old read (for every channel choice tried: all
    channels, ["hy", "ex"], and a list naming none the archive holds);
  - a Grid one sample longer is not reported as differing (the comparison
    could not see a difference);
  - on the archive whose last run is short, the Grid's length is not the
    first run's start to the last run's start plus the last run's 320
    samples (a length taken from the first run's 512 goes unnoticed
    otherwise, every other run being of one length);
  - `_read_grid` calls `MTH5.get_station` or `StationGroup.read_metadata`
    (the old read calls both once);
  - a station or a survey the archive does not hold does not raise the
    exception type the old read raises.
"""

from __future__ import annotations

import os
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from mt_metadata.timeseries import Electric, Magnetic  # noqa: E402
from mth5.groups import StationGroup  # noqa: E402
from mth5.mth5 import MTH5  # noqa: E402

from _scratch import scratch_dir  # noqa: E402
from mt_workbench.gui import archive, channels  # noqa: E402
from mt_workbench.gui.archive import Grid  # noqa: E402
from mt_workbench.timefreq import _real_runs, _scalar_gain  # noqa: E402

SCRATCH = scratch_dir("grid_read_unit")
SURVEY = "GR test"  # a space: the group is "GR_test"
T0 = pd.Timestamp("2021-03-01T00:00:00", tz="UTC")
CALLS = {"get_station": 0, "read_metadata": 0}
_get_station = MTH5.get_station
_read_metadata = StationGroup.read_metadata


def _counting_get_station(self, *args, **kwargs):
    CALLS["get_station"] += 1
    return _get_station(self, *args, **kwargs)


def _counting_read_metadata(self, *args, **kwargs):
    CALLS["read_metadata"] += 1
    return _read_metadata(self, *args, **kwargs)


MTH5.get_station = _counting_get_station
StationGroup.read_metadata = _counting_read_metadata


def old_grid(handle, station, survey, comps):
    """`archive._grid` as at 9213fd8."""
    station_group = handle.get_station(station, survey=survey)
    runs = _real_runs(station_group)
    if not runs:
        raise ValueError(f"{station}: no runs with data")
    available = station_group.get_run(runs[0][0]).groups_list
    comps = channels.display(available, comps)
    if not comps:
        raise ValueError(f"{station}: none of the requested channels are in the archive")
    sample_rate = float(
        handle.get_channel(station, runs[0][0], comps[0], survey).metadata.sample_rate
    )
    t0 = runs[0][1]
    last_id, last_start, _ = runs[-1]
    n_last = handle.get_channel(station, last_id, comps[0], survey).hdf5_dataset.shape[0]
    n = int(round((last_start - t0).total_seconds() * sample_rate)) + n_last
    return runs, comps, sample_rate, t0, n, station_group.hdf5_group.name


def old_read_grid(mth5_path, survey_name, station, comps) -> Grid:
    """`archive._read_grid` as at 9213fd8, with `old_grid`."""
    handle = archive._open(mth5_path)
    try:
        runs, comps, sample_rate, t0, n, group = old_grid(handle, station, survey_name, comps)
        gains, scalar_only = {}, set()
        for comp in comps:
            gain, skipped = _scalar_gain(handle.get_channel(station, runs[0][0], comp, survey_name))
            gains[comp] = gain
            if skipped:
                scalar_only.add(comp)
    finally:
        handle.close_mth5()
    return Grid(
        path=Path(mth5_path), station=station, survey=survey_name, t0=t0,
        sample_rate=sample_rate, n_samples=n, group=group, runs=runs, gains=gains,
        scalar_only=scalar_only,
    )


def build(path: Path, station: str, fs: float, starts_s: list[float], n: int, n_last: int | None = None) -> None:
    """Write an archive of one station whose runs start at `starts_s` (s after T0) and hold `n` samples.

    With `n_last` the last run holds that many samples instead.
    """
    if path.exists():
        path.unlink()
    n_samples = n
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        group = m.add_station(station, survey=SURVEY)
        for k, start_s in enumerate(starts_s):
            n = n_last if n_last is not None and k == len(starts_s) - 1 else n_samples
            t0 = T0 + pd.Timedelta(seconds=start_s)
            t1 = t0 + pd.Timedelta(seconds=(n - 1) / fs)
            run = group.add_run(f"sr{int(fs)}_{k + 1:05d}")
            for comp in ("ex", "ey", "hx", "hy", "hz"):
                md = Electric() if comp.startswith("e") else Magnetic()
                md.component, md.sample_rate = comp, fs
                md.time_period.start, md.time_period.end = t0.isoformat(), t1.isoformat()
                run.add_channel(comp, md.type, np.arange(n, dtype=np.int32), channel_metadata=md)
            run.metadata.update_time_period()
            run.write_metadata()
    finally:
        m.close_mth5()


def differing(a: Grid, b: Grid) -> list[str]:
    """Names of the Grid fields whose values differ."""
    return [f.name for f in fields(Grid) if getattr(a, f.name) != getattr(b, f.name)]


def outcome(fn, *args):
    """The exception type a call raises, or None."""
    try:
        fn(*args)
    except Exception as exc:  # noqa: BLE001 - the type is what is compared
        return type(exc).__name__
    return None


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    archives = {
        "burst": (SCRATCH / "B01H.h5", "B01H", 256.0, [30.0 * k for k in range(60)], 512, None),
        "burst, last run short": (SCRATCH / "B02H.h5", "B02H", 256.0, [30.0 * k for k in range(60)], 512, 320),
        "continuous": (SCRATCH / "C01.h5", "C01", 16.0, [0.0], 16 * 3600, None),
    }
    for kind, (path, station, fs, starts, n, n_last) in archives.items():
        build(path, station, fs, starts, n, n_last)
        if n_last is not None:
            grid = archive._read_grid(path, SURVEY, station, None)
            want = int(round(starts[-1] * fs)) + n_last
            check(f"{kind}: the Grid's length ends with the last run's own {n_last} samples",
                  grid.n_samples == want, f"{grid.n_samples} samples, want {want}")
        for comps in (None, ["hy", "ex"], ["zz"]):
            old = old_read_grid(path, SURVEY, station, comps)
            for key in CALLS:
                CALLS[key] = 0
            new = archive._read_grid(path, SURVEY, station, comps)
            calls = dict(CALLS)
            diff = differing(new, old)
            check(f"{kind}, channels {comps}: Grid equal field for field", not diff,
                  f"{len(new.runs)} runs, {new.n_samples} samples, group {new.group}, comps {new.comps}"
                  + (f"; differ in {diff}" if diff else ""))
            check(f"{kind}, channels {comps}: no station metadata read", not any(calls.values()), f"{calls}")
        longer = replace(old, n_samples=old.n_samples + 1)
        check(f"{kind}: a Grid one sample longer is seen to differ", differing(longer, old) == ["n_samples"],
              f"{differing(longer, old)}")
        for label, args in (("station", (path, SURVEY, "NOPE", None)), ("survey", (path, "NOPE", station, None))):
            a, b = outcome(archive._read_grid, *args), outcome(old_read_grid, *args)
            check(f"{kind}: a {label} not in the archive raises as before", a == b and a is not None, f"{a} vs {b}")
    print()
    print(f"FAIL  grid_read_unit: {failed}" if failed else "PASS  grid_read_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.exit(main())
