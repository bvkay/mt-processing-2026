# -*- coding: utf-8 -*-
"""
Unit test for the run read from HDF5 attributes (mt_workbench.timefreq._real_runs_h5)

`mt_workbench.timefreq._real_runs_h5` lists a station's runs from HDF5
attributes, where the earlier `_real_runs` built the mth5 run metadata of
every run; `_real_runs` now reads through it. The earlier form is kept here
as the reference (`reference_real_runs`). Each case is a small archive
written with the mth5 API in the scratch directory (two runs of ex and hx at
1 Hz, with the auxiliary station groups mth5 makes), then edited with h5py;
the new read and the reference read the same file.

Usage:
    python tests/real_runs_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

This test fails if:

1. On any run case, `_real_runs_h5` gives another list of (run id, start,
   end) than `reference_real_runs`, compared as values, or a time the
   reference gives as "+00:00" prints otherwise; or, on a case where the
   reference raises or gives a time in another zone, the new list is not
   the one the case states.
2. `_real_runs` of an mth5 station group, or `_real_runs_h5`, builds any
   mth5 run metadata: a call of `RunGroup.metadata` or of `read_metadata`
   on a run group during the call; or `_real_runs` gives another list than
   `_real_runs_h5`.
3. A run end and its channels' ends stored as any text mt_metadata's
   MTime reads as its null time (or "none" in another letter case), a run
   end or a run start stored as "None" under channels as stored, or one
   channel end stored as "NaT" makes `_real_runs_h5` raise, or give
   another list than `reference_real_runs`.
4. A run whose stored end equals its start, its channels the same, is
   kept, where `reference_real_runs` drops it (a run case of clause 1).
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from mt_metadata.timeseries import Electric, Magnetic  # noqa: E402
from mth5.groups import base as mth5_base  # noqa: E402
from mth5.groups import run as mth5_run  # noqa: E402
from mth5.mth5 import MTH5  # noqa: E402

from _scratch import scratch_dir  # noqa: E402
from mt_workbench.timefreq import _real_runs, _real_runs_h5  # noqa: E402

SCRATCH = scratch_dir("real_runs_unit")
BASE = SCRATCH / "base.h5"
SURVEY, STATION = "SV", "S01"
GROUP = f"Experiment/Surveys/{SURVEY}/Stations/{STATION}"
T0 = pd.Timestamp("2020-01-01T00:00:00", tz="UTC")
NULL = "1980-01-01T00:00:00+00:00"
FAILS: list[str] = []

# ------------------------------------------------------------ counting mth5

RUN_METADATA = {"n": 0}
_read_metadata = mth5_base.BaseGroup.read_metadata
_run_metadata = mth5_run.RunGroup.metadata


def _counting_read_metadata(self):
    if isinstance(self, mth5_run.RunGroup):
        RUN_METADATA["n"] += 1
    return _read_metadata(self)


def _counting_run_metadata(self):
    RUN_METADATA["n"] += 1
    return _run_metadata.fget(self)


mth5_base.BaseGroup.read_metadata = _counting_read_metadata
mth5_run.RunGroup.metadata = property(_counting_run_metadata, _run_metadata.fset)


def check(ok: bool, line: str) -> None:
    """Record a failed check and print every check."""
    print(("  ok    " if ok else "  FAIL  ") + line)
    if not ok:
        FAILS.append(line)


# ------------------------------------------------------- reference (mth5) forms


def reference_real_runs(station_group) -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    """The run list through the mth5 run metadata getter (the earlier `_real_runs`)."""
    runs = []
    for run_id in station_group.groups_list:
        t = station_group.get_run(run_id).metadata.time_period
        start, end = pd.Timestamp(str(t.start)), pd.Timestamp(str(t.end))
        if start.year < 1990 or end <= start:
            continue
        runs.append((run_id, start, end))
    return sorted(runs, key=lambda r: r[1])


def outcome(fn, *args):
    """Return ("ok", value) or ("raises", exception class name) of a call."""
    try:
        return "ok", fn(*args)
    except Exception as error:  # noqa: BLE001 - the case records what the reference raises
        return "raises", type(error).__name__


# ------------------------------------------------------------------- archives


def build_base(path: Path) -> None:
    """Write the two-run archive every case starts from."""
    if path.exists():
        path.unlink()
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        station = m.add_station(STATION, survey=SURVEY)
        for k in range(2):
            t0 = T0 + pd.Timedelta(hours=2 * k)
            t1 = t0 + pd.Timedelta(seconds=99)
            run = station.add_run(f"sr1_{k + 1:03d}")
            for comp in ("ex", "hx"):
                md = Electric() if comp.startswith("e") else Magnetic()
                md.component, md.sample_rate = comp, 1.0
                md.time_period.start, md.time_period.end = t0.isoformat(), t1.isoformat()
                run.add_channel(comp, md.type, np.zeros(100, np.int32), channel_metadata=md)
            run.metadata.comments = f"run {k}"
            run.metadata.update_time_period()
            run.write_metadata()
    finally:
        m.close_mth5()


def edited(name: str, edit) -> Path:
    """Return a copy of the base archive with `edit(station h5py group)` applied."""
    path = SCRATCH / f"{name}.h5"
    shutil.copy(BASE, path)
    with h5py.File(path, "r+") as handle:
        edit(handle[GROUP])
    return path


def set_period(attrs, start: str, end: str) -> None:
    attrs["time_period.start"], attrs["time_period.end"] = start, end


def _run_end_earlier(g):
    g["sr1_001"].attrs["time_period.end"] = "2020-01-01T00:01:00+00:00"


def _run_start_later(g):
    g["sr1_001"].attrs["time_period.start"] = "2020-01-01T00:00:30+00:00"


def _channel_wider(g):
    g["sr1_001/hx"].attrs["time_period.end"] = "2020-01-01T00:05:00+00:00"


def _channel_null(g):
    set_period(g["sr1_001/hx"].attrs, NULL, NULL)


def _run_null(g):
    set_period(g["sr1_001"].attrs, NULL, NULL)


def _drop_recorded(attrs):
    for key in [k for k in attrs if k.startswith("channels_recorded")]:
        del attrs[key]


def _run_null_unlisted(g):
    _run_null(g)
    _drop_recorded(g["sr1_001"].attrs)


def _run_null_listed_other(g):
    _run_null(g)
    g["sr1_001"].attrs["channels_recorded_electric"] = '["ex", "ey"]'


def _run_null_start(g):
    g["sr1_001"].attrs["time_period.start"] = NULL


def _run_null_end(g):
    g["sr1_001"].attrs["time_period.end"] = NULL


def _no_period(g):
    del g["sr1_001"].attrs["time_period.start"]
    del g["sr1_001"].attrs["time_period.end"]


def _no_period_unlisted(g):
    _no_period(g)
    _drop_recorded(g["sr1_001"].attrs)


def _no_zone(g):
    set_period(g["sr1_001"].attrs, "2020-01-01T00:00:00", "2020-01-01T00:01:39")


def _no_zone_wider(g):
    set_period(g["sr1_001"].attrs, "2020-01-01T00:00:10", "2020-01-01T00:01:00")


def _zone_1030(g):
    set_period(g["sr1_001"].attrs, "2020-01-01T10:30:00+10:30", "2020-01-01T10:31:39+10:30")


def _ids_order(g):
    g.move("sr1_001", "zz_first")


def _same_start(g):
    for target in ("sr1_002", "sr1_002/ex", "sr1_002/hx"):
        set_period(g[target].attrs, g["sr1_001"].attrs["time_period.start"], g["sr1_001"].attrs["time_period.end"])


def _no_channels(g):
    del g["sr1_001/ex"]
    del g["sr1_001/hx"]


def _dataset_among_runs(g):
    g.create_dataset("a_dataset", data=np.zeros(3))


def _end_equals_start(g):
    for target in ("sr1_001", "sr1_001/ex", "sr1_001/hx"):
        set_period(g[target].attrs, "2020-01-01T00:00:00+00:00", "2020-01-01T00:00:00+00:00")


def _r(run_id, start, end):
    return run_id, pd.Timestamp(start), pd.Timestamp(end)


R1 = _r("sr1_001", "2020-01-01T00:00:00+00:00", "2020-01-01T00:01:39+00:00")
R2 = _r("sr1_002", "2020-01-01T02:00:00+00:00", "2020-01-01T02:01:39+00:00")

# (name, edit, what the new function gives where the reference raises or prints another zone)
RUN_CASES = [
    ("no edit", lambda g: None, None),
    ("run end earlier than its channels'", _run_end_earlier, None),
    ("run start later than its channels'", _run_start_later, None),
    ("one channel wider, the other equal", _channel_wider, None),
    ("a channel with the 1980 period under a real run", _channel_null, None),
    ("run period 1980 at both ends, channels listed", _run_null, None),
    ("run period 1980 at both ends, no channels listed", _run_null_unlisted, None),
    ("run period 1980 at both ends, other channels listed", _run_null_listed_other, None),
    ("1980 at the start only", _run_null_start, None),
    ("1980 at the end only", _run_null_end, None),
    ("no time_period attributes, channels listed", _no_period, None),
    ("no time_period attributes, no channels listed", _no_period_unlisted, None),
    ("a time without a zone", _no_zone, None),
    ("a time without a zone, inside the channels'", _no_zone_wider, None),
    ("a time written with +10:30", _zone_1030, [R1, R2]),
    ("run ids whose text order and start order disagree", _ids_order, None),
    ("two runs with the same start", _same_start, None),
    ("a run group without channels", _no_channels, None),
    ("a dataset among the run groups", _dataset_among_runs, [R1, R2]),
    ("run end equal to its start, channels the same", _end_equals_start, None),
]


def test_runs() -> None:
    """Clauses 1 and 2 on every run case."""
    print("run cases (clauses 1 and 2)")
    with h5py.File(BASE, "r") as handle:
        aux = {"Features", "Fourier_Coefficients", "Transfer_Functions"}
        check(aux <= set(handle[GROUP]), f"the base archive holds the auxiliary groups {sorted(aux)}")
    for k, (name, edit, stated) in enumerate(RUN_CASES):
        path = edited(f"runs_{k:02d}", edit)
        m = MTH5()
        m.open_mth5(path, mode="r")
        try:
            station = m.get_station(STATION, survey=SURVEY)
            ref = outcome(reference_real_runs, station)
            RUN_METADATA["n"] = 0
            via_mth5 = _real_runs(station)
            built = RUN_METADATA["n"]
        finally:
            m.close_mth5()
        with h5py.File(path, "r") as handle:
            RUN_METADATA["n"] = 0
            new = _real_runs_h5(handle[GROUP])
            built += RUN_METADATA["n"]
        check(built == 0, f"{name}: no run metadata built ({built} builds)")
        check(new == via_mth5, f"{name}: _real_runs equals _real_runs_h5")
        printed = [(r, str(s), str(e)) for r, s, e in new]
        if stated is None:
            ok = ref[0] == "ok" and new == ref[1]
            ref_printed = [(r, str(s), str(e)) for r, s, e in ref[1]] if ref[0] == "ok" else None
            same_print = ref_printed is not None and all(
                a == b for a, b in zip(printed, ref_printed)) and len(printed) == len(ref_printed)
            check(ok and same_print, f"{name}: {printed} (reference {ref_printed if ref[0] == 'ok' else ref})")
        else:
            check(new == stated and all(str(s).endswith("+00:00") and str(e).endswith("+00:00")
                                        for _r_, s, e in new),
                  f"{name}: reference {('raises ' + ref[1]) if ref[0] == 'raises' else [(r, str(s), str(e)) for r, s, e in ref[1]]}; "
                  f"the new list as stated, in UTC: {printed}")
            if ref[0] == "ok":
                check(new == ref[1], f"{name}: the same instants as the reference")


# the texts mt_metadata's MTime reads as its null time, and one more letter case of "none", which mth5
# drops before MTime reads it
NULL_TEXTS = ["", "None", "NONE", "none", "nOnE", "Na", "NaT", "nat", "NAT", "nan", "NaN", "NAN"]


def test_null_texts() -> None:
    """Clause 3."""
    print("time texts read as the null time (clause 3)")
    every = ("sr1_001", "sr1_001/ex", "sr1_001/hx")
    cases = [(f"run and channel ends {text!r}", every, "time_period.end", text) for text in NULL_TEXTS]
    cases += [("run end 'None', channels as stored", ("sr1_001",), "time_period.end", "None"),
              ("run start 'None', channels as stored", ("sr1_001",), "time_period.start", "None"),
              ("one channel end 'NaT'", ("sr1_001/hx",), "time_period.end", "NaT")]
    for k, (name, targets, key, text) in enumerate(cases):
        def edit(g, targets=targets, key=key, text=text):
            for target in targets:
                g[target].attrs[key] = text
        path = edited(f"null_{k:02d}", edit)
        m = MTH5()
        m.open_mth5(path, mode="r")
        try:
            ref = outcome(reference_real_runs, m.get_station(STATION, survey=SURVEY))
        finally:
            m.close_mth5()
        with h5py.File(path, "r") as handle:
            new = outcome(_real_runs_h5, handle[GROUP])

        def shown(out):
            return [(r, str(s), str(e)) for r, s, e in out[1]] if out[0] == "ok" else out

        same = ref[0] == new[0] == "ok" and new[1] == ref[1] and shown(new) == shown(ref)
        check(same, f"{name}: {shown(new)} (reference {shown(ref)})")


def main() -> int:
    build_base(BASE)
    start = time.time()
    test_runs()
    test_null_texts()
    if FAILS:
        print(f"FAIL  real_runs_unit ({len(FAILS)} checks failed)")
        for line in FAILS:
            print("  " + line)
        return 1
    print(f"PASS  real_runs_unit (0 checks failed, {time.time() - start:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
