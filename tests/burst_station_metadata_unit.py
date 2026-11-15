# -*- coding: utf-8 -*-
"""
Unit test for mt_workbench.process.slim_station_metadata and _keep_processed_runs on a burst station of many runs

A synthetic burst archive of 240 one-burst runs (tests/intersite_bursts_unit.write_bursts, the shape the Phoenix
burst ingest writes, with the station's run list as the ingest records it) is read the way aurora reads it, one
run at a time through RunGroup.to_runts. Outside the context, mth5 hands every channel a station metadata holding
all 240 runs; inside it, the one run.

Usage:
    python tests/burst_station_metadata_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. inside the context a channel's station metadata holds other than its one run, or outside it other than all;
2. inside the context the station metadata lacks the station id or the channel's run id, or the survey lacks
   the station;
3. the RunTS read inside the context differs from the one read outside in any sample, channel name, sample
   rate, run id or station id;
4. after the context the original mth5 method is back (a read then holds every run again);
5. reading 20 runs inside the context is not at least four times faster than outside (240 runs is small; the
   gain grows with the run count);
6. a mutation that leaves run_list untouched inside the context does not trip clause 1;
7. with `wanted` naming two runs, the station group's metadata holds other than those two with their channels,
   or a station read outside holds fewer than all;
8. `_keep_processed_runs` on a station of 300 runs whose estimate used two leaves other than those two, in their
   order, or a station metadata whose `to_dict` differs from that of the earlier form kept here
   (`parent_keep`, an update after every removal), or drops anything when every run was used;
9. with `wanted` naming 120 of the 240 runs, on the archive and on a copy whose station period is the 1980
   default, the station getter inside the context gives a `to_dict` other than that of the earlier getter kept
   here (`parent_station_getter`, an update after every run added) at a first or a second call, holds a run
   twice, or does not find a wanted run with `has_run`;
10. the station getter inside the context updates the station's time period other than once per call, with 30
    or with 120 wanted runs, at a first or a second call;
11. `_keep_processed_runs` updates the station's time period other than the same small number of times (at most
    two) on a station of 60 runs and of 300 runs;
12. with the station's run list out of step with its runs (an unused run missing from `run_list`),
    `_keep_processed_runs` leaves any unused run in the station metadata;
13. on a remote-reference station of 4 runs whose estimate used 3, with the remote's run, an id the station
    does not hold, among the used names (as many names as runs held), `_keep_processed_runs` on the names
    alone leaves the unused run in, or removes a used one;
14. with the remote's used run named as the unused local run, the unused run stays when the local station's
    run names are passed, or goes on the names alone (a name cannot tell the two runs apart);
15. when no run the station holds is among the used names (fewer names than runs, or as many), anything is
    removed or other than 0 returned;
16. when every run held was used, with more names than runs (the remote's and a repeated one), on the names
    alone or with the local names, anything is removed, other than 0 returned, or the station's `to_dict`
    changes.
"""
from __future__ import annotations

import os
import sys
import time
import types
from contextlib import contextmanager
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _scratch import scratch_dir  # noqa: E402
import intersite_bursts_unit as ibu  # noqa: E402

from mt_workbench import process  # noqa: E402

N_RUNS = 240
FAILED: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def build(path: Path) -> Path:
    """Write the burst archive and the station's run list, as the Phoenix burst ingest records it."""
    from mt_metadata.timeseries import Run
    from mth5.mth5 import MTH5

    rng = np.random.default_rng(7)
    bursts = [{"ex": rng.standard_normal(ibu.BURST_N), "ey": rng.standard_normal(ibu.BURST_N),
               "hx": rng.standard_normal(ibu.BURST_N), "hy": rng.standard_normal(ibu.BURST_N)}
              for _ in range(N_RUNS)]
    ibu.write_bursts(path, "S", bursts)
    m = MTH5()
    m.open_mth5(path, mode="a")
    try:
        st = m.get_station("S", "BURSTS")
        station = st.metadata  # one read: the mth5 getter fills every run again at each call
        for k in range(1, N_RUNS + 1):
            station.add_run(Run(id=f"sr24000_{k:05d}"))
        st.write_metadata()
    finally:
        m.close_mth5()
    return path


def read_runs(h5: Path, run_ids: list[str]):
    from mth5.mth5 import MTH5

    m = MTH5()
    m.open_mth5(h5, mode="r")
    try:
        st = m.get_station("S", "BURSTS")
        out = []
        for rid in run_ids:
            run = st.get_run(rid)
            levels = run.get_channel("ex")._metadata_levels()
            out.append((run.to_runts(), levels))
        return out
    finally:
        m.close_mth5()


def station_runs(h5: Path, wanted=None) -> list[str]:
    """The run ids a station read holds with channels, inside the context with `wanted` or outside it."""
    from mth5.mth5 import MTH5

    m = MTH5()
    m.open_mth5(h5, mode="r")
    try:
        if wanted is None:
            return [r.id for r in m.get_station("S", "BURSTS").metadata.runs if r.channels]
        with process.slim_station_metadata(wanted):
            return [r.id for r in m.get_station("S", "BURSTS").metadata.runs if r.channels]
    finally:
        m.close_mth5()


@contextmanager
def counted(cls, name: str, box: list):
    """Count the calls of the method `name` of `cls` in box[0] while the context is open."""
    original = getattr(cls, name)

    def wrapped(self, *args, **kwargs):
        box[0] += 1
        return original(self, *args, **kwargs)

    setattr(cls, name, wrapped)
    try:
        yield box
    finally:
        setattr(cls, name, original)


@contextmanager
def parent_station_getter(wanted: set):
    """The station getter of `process.slim_station_metadata` in its earlier form, as the reference.

    It adds each wanted run with mt_metadata `Station.add_run` and its default update, which walks every run
    already added.

    Args:
        wanted (set): Run ids whose metadata the getter fills.
    """
    from mt_metadata import timeseries as ts_metadata
    from mth5.groups.station import StationGroup
    from mth5.helpers import read_attrs_to_dict
    from mth5.utils.exceptions import MTH5Error

    prop = StationGroup.metadata

    def getter(self):
        if not self._has_read_metadata or len(self._metadata.runs) > len(wanted):
            attrs = dict(self.hdf5_group.attrs)
            attrs["run_list"] = [key for key in self.groups_list if key in wanted]
            station = ts_metadata.Station()
            station.from_dict({"station": read_attrs_to_dict(attrs, station)})
            self._metadata = station
            self._has_read_metadata = True
        for key in self.groups_list:
            if key not in wanted:
                continue
            try:
                group = self.get_run(key)
                if group.metadata.mth5_type.lower() in ["run"]:
                    self._metadata.add_run(group.metadata)
            except MTH5Error:
                pass
        return self._metadata

    StationGroup.metadata = property(getter, prop.fset, prop.fdel)
    try:
        yield
    finally:
        StationGroup.metadata = prop


def station_calls(h5: Path, context, wanted: set) -> list[dict]:
    """Two calls of the station getter on one station group inside `context(wanted)`.

    Args:
        h5 (Path): The burst archive.
        context: `process.slim_station_metadata` or `parent_station_getter`.
        wanted (set): Run ids passed to the context.

    Returns:
        list of dict: Per call, the `to_dict`, the number of `Station.update_time_period` calls, the run ids
        held, and whether `has_run` finds every wanted run.
    """
    from mt_metadata.timeseries import Station
    from mth5.mth5 import MTH5

    m = MTH5()
    m.open_mth5(h5, mode="r")
    try:
        out = []
        with context(wanted):
            group = m.get_station("S", "BURSTS")
            for _ in range(2):
                box = [0]
                with counted(Station, "update_time_period", box):
                    station = group.metadata
                out.append({"to_dict": station.to_dict(), "updates": box[0], "runs": [r.id for r in station.runs],
                            "found": all(station.has_run(rid) for rid in wanted)})
        return out
    finally:
        m.close_mth5()


def default_period_copy(h5: Path) -> Path:
    """A copy of the archive whose station period is the 1980 default, so the getter's update has a period to set."""
    import shutil

    import h5py

    copy = h5.with_name(h5.stem + "_default_period.h5")
    shutil.copyfile(h5, copy)
    with h5py.File(copy, "r+") as fh:
        attrs = fh["Experiment/Surveys/BURSTS/Stations/S"].attrs
        attrs["time_period.start"] = "1980-01-01T00:00:00+00:00"
        attrs["time_period.end"] = "1980-01-01T00:00:00+00:00"
    return copy


def getter_checks(h5: Path, ids_all: list[str]) -> None:
    """Clauses 9 and 10: the station getter inside the context against the earlier getter, and its update count."""
    many = set(ids_all[::2])
    equal, once_each, found = [], True, True
    new = []
    for archive in (h5, default_period_copy(h5)):
        new = station_calls(archive, process.slim_station_metadata, many)
        ref = station_calls(archive, parent_station_getter, many)
        equal += [a["to_dict"] == b["to_dict"] for a, b in zip(new, ref)]
        once_each &= all(len(c["runs"]) == len(set(c["runs"])) == len(many) for c in new)
        found &= all(c["found"] for c in new)
    check(all(equal) and once_each and found,
          f"(9) with {len(many)} wanted runs the getter equals the earlier one at the first and second call, on the "
          f"archive and on a copy with the 1980 station period {equal}, each run held once {once_each}, every "
          f"wanted run found {found}")
    few = set(ids_all[:30])
    counts = {len(many): [c["updates"] for c in new],
              len(few): [c["updates"] for c in station_calls(h5, process.slim_station_metadata, few)]}
    check(all(n == 1 for calls in counts.values() for n in calls),
          f"(10) station period updates per getter call, by wanted runs: {counts} (one per call)")


def parent_keep(tf) -> int:
    """`process._keep_processed_runs` in its earlier form, as the reference: an update after every removal."""
    sm = tf.station_metadata
    used = set(sm.transfer_function.runs_processed or [])
    if not used or len(sm.runs) <= len(used):
        return 0
    unused = [run.id for run in sm.runs if run.id not in used]
    for run_id in unused:
        sm.remove_run(run_id)
    return len(unused)


def keep_station(n: int):
    """A transfer function holding a station of `n` runs an hour apart, the 10th and 11th used, run list in step."""
    import pandas as pd
    from mt_metadata.timeseries import Run
    from mt_metadata.transfer_functions.tf import Station

    station = Station(id="S")
    t0 = pd.Timestamp("2020-11-06T00:00:00", tz="UTC")
    for k in range(1, n + 1):
        run = Run(id=f"sr24000_{k:05d}")
        run.time_period.start = (t0 + pd.Timedelta(hours=k)).isoformat()
        run.time_period.end = (t0 + pd.Timedelta(hours=k, minutes=30)).isoformat()
        station.add_run(run, update=False)
    station.update_all()
    station.transfer_function.runs_processed = ["sr24000_00010", "sr24000_00011"]
    return types.SimpleNamespace(station_metadata=station)


def keep_checks() -> None:
    """Clauses 8, 11 and 12: `_keep_processed_runs` against the earlier form, its update count, a run list out of step."""
    import copy

    from mt_metadata.timeseries import Run
    from mt_metadata.timeseries import Station as TsStation
    from mt_metadata.transfer_functions.tf import Station

    tf = keep_station(300)
    reference = copy.deepcopy(tf)
    box = [0]
    with counted(TsStation, "update_time_period", box):
        dropped = process._keep_processed_runs(tf)
    updates_300 = box[0]
    parent_keep(reference)
    kept = [r.id for r in tf.station_metadata.runs]
    same = tf.station_metadata.to_dict() == reference.station_metadata.to_dict()
    full = Station(id="S")
    full.add_run(Run(id="a"))
    full.transfer_function.runs_processed = ["a"]
    none_dropped = process._keep_processed_runs(types.SimpleNamespace(station_metadata=full))
    check(dropped == 298 and kept == ["sr24000_00010", "sr24000_00011"] and same and none_dropped == 0,
          f"(8) the product keeps the estimate's runs: dropped {dropped}, kept {kept}, to_dict equal to the earlier "
          f"form {same}; a full use drops {none_dropped}")
    small = keep_station(60)  # built outside the count: its own update is not the removal's
    box = [0]
    with counted(TsStation, "update_time_period", box):
        process._keep_processed_runs(small)
    updates_60 = box[0]
    check(updates_60 == updates_300 <= 2,
          f"(11) station period updates during the removal: {updates_60} at 60 runs, {updates_300} at 300 runs "
          f"(the same, at most two)")
    tf = keep_station(300)
    tf.station_metadata.run_list.remove("sr24000_00001")  # in place: the validator does not put it back
    process._keep_processed_runs(tf)
    kept = [r.id for r in tf.station_metadata.runs]
    check(kept == ["sr24000_00010", "sr24000_00011"],
          f"(12) with the run list out of step every unused run goes: kept {kept[:4]}{' ...' if len(kept) > 4 else ''}"
          f" ({len(kept)} runs)")


def pair_station(names: list[str]):
    """A transfer function holding a local station of 4 runs a day apart, `names` as the used names."""
    import pandas as pd
    from mt_metadata.timeseries import Run
    from mt_metadata.transfer_functions.tf import Station

    station = Station(id="L")
    t0 = pd.Timestamp("2016-11-01T00:00:00", tz="UTC")
    for k in range(1, 5):
        run = Run(id=f"sr10_{k:04d}")
        run.time_period.start = (t0 + pd.Timedelta(days=k)).isoformat()
        run.time_period.end = (t0 + pd.Timedelta(days=k, hours=20)).isoformat()
        station.add_run(run, update=False)
    station.update_all()
    station.transfer_function.runs_processed = list(names)
    return types.SimpleNamespace(station_metadata=station)


def keep_call(tf, local_runs=None):
    """Call `_keep_processed_runs`, with the local names only when given; an exception is returned as text."""
    try:
        if local_runs is None:
            dropped = process._keep_processed_runs(tf)
        else:
            dropped = process._keep_processed_runs(tf, local_runs)
    except Exception as exc:  # the earlier form takes no local names
        return f"{type(exc).__name__}: {exc}", [r.id for r in tf.station_metadata.runs]
    return dropped, [r.id for r in tf.station_metadata.runs]


def guard_checks() -> None:
    """Clauses 13 to 16: the decision is made on the runs held, not on the count of used names."""
    used = ["sr10_0001", "sr10_0002", "sr10_0003"]
    dropped, kept = keep_call(pair_station(used + ["sr10_0042"]))
    check(dropped == 1 and kept == used,
          f"(13) 4 runs held, 3 used, the remote run sr10_0042 among the names: dropped {dropped}, kept {kept}")
    named = used + ["sr10_0004"]
    d_local, k_local = keep_call(pair_station(named), local_runs=list(used))
    d_names, k_names = keep_call(pair_station(named))
    check(d_local == 1 and k_local == used and d_names == 0 and k_names == used + ["sr10_0004"],
          f"(14) the remote run named as the unused local run: with the local names dropped {d_local}, kept "
          f"{k_local}; on the names alone dropped {d_names}, kept {k_names} (stays)")
    answers = {}
    for label, names in (("two names", ["sr10_0042", "sr10_0043"]),
                         ("four names", ["a1", "a2", "a3", "a4"])):
        answers[label] = keep_call(pair_station(names))
    answers["local names of no held run"] = keep_call(pair_station(used), local_runs=["x1"])
    held = ["sr10_0001", "sr10_0002", "sr10_0003", "sr10_0004"]
    check(all(d == 0 and k == held for d, k in answers.values()),
          f"(15) no held run among the used names, station left as it is: {answers}")
    more = held + ["sr10_0042", "sr10_0001"]
    results = {}
    for label, local in (("names alone", None), ("local names", list(held) + ["sr10_0001"])):
        tf = pair_station(more)
        before = tf.station_metadata.to_dict()
        d, k = keep_call(tf, local_runs=local)
        results[label] = (d, k, tf.station_metadata.to_dict() == before)
    check(all(d == 0 and k == held and same for d, k, same in results.values()),
          f"(16) every held run used, more names than runs: (dropped, kept, to_dict unchanged) {results}")


def main() -> int:
    scratch = scratch_dir("burst_station_metadata_unit")
    h5 = build(scratch / "S.h5")
    ids = [f"sr24000_{k:05d}" for k in range(1, 21)]
    t0 = time.perf_counter()
    plain = read_runs(h5, ids)
    t_plain = time.perf_counter() - t0
    with process.slim_station_metadata():
        t0 = time.perf_counter()
        slim = read_runs(h5, ids)
        t_slim = time.perf_counter() - t0
    after = read_runs(h5, ids[:1])
    n_plain = sorted({len(levels[1].runs) for _, levels in plain})
    n_slim = sorted({len(levels[1].runs) for _, levels in slim})
    check(n_slim == [1] and n_plain == [N_RUNS],
          f"(1) runs in a channel's station metadata: inside {n_slim}, outside {n_plain} (one and {N_RUNS})")
    ok2 = all(levels[1].id == "S" and levels[1].runs[0].id == rid and levels[2].stations[0].id == "S"
              for (_, levels), rid in zip(slim, ids))
    check(ok2, "(2) inside the context the station keeps its id and the channel's run, the survey its station")
    same = True
    for (a, _), (b, _) in zip(plain, slim):
        same &= list(a.channels) == list(b.channels) and a.sample_rate == b.sample_rate
        same &= a.run_metadata.id == b.run_metadata.id and a.station_metadata.id == b.station_metadata.id
        for c in a.channels:
            same &= np.array_equal(a.dataset[c].values, b.dataset[c].values)
    check(same, "(3) the RunTS read inside the context equals the one read outside: samples, channels, rate, ids")
    n_after = len(after[0][1][1].runs)
    check(n_after == N_RUNS, f"(4) after the context a read holds every run again ({n_after})")
    ratio = t_plain / max(t_slim, 1e-9)
    check(ratio >= 4.0, f"(5) 20 runs read in {t_slim:.2f} s inside against {t_plain:.2f} s outside: "
                        f"{ratio:.1f}x (at least 4x)")
    from mth5.groups.channel_dataset import ChannelDataset

    original = ChannelDataset._station_metadata_with

    def untrimmed(self, run_metadata):
        return original(self, run_metadata)

    ChannelDataset._station_metadata_with = untrimmed
    try:
        mutant = read_runs(h5, ids[:2])
    finally:
        ChannelDataset._station_metadata_with = original
    check(all(len(levels[1].runs) == N_RUNS for _, levels in mutant),
          "(6) mutation (run_list left untouched) trips clause 1: every run comes back")
    want = {ids[4], ids[5]}
    filled = sorted(station_runs(h5, want))
    filled_all = len(station_runs(h5))
    check(set(filled) == want and filled_all == N_RUNS,
          f"(7) the station getter holds the wanted runs inside ({filled}) and every run outside "
          f"({filled_all} of {N_RUNS})")
    keep_checks()
    guard_checks()
    getter_checks(h5, [f"sr24000_{k:05d}" for k in range(1, N_RUNS + 1)])
    print(("FAIL  " if FAILED else "PASS  ") + f"burst_station_metadata_unit ({len(FAILED)} of 16 failed)")
    return 1 if FAILED else 0


if __name__ == "__main__":
    os.environ.setdefault("MT_WORKBENCH_TEST_SCRATCH", str(Path(__file__).resolve().parents[1] / "work" / "scratch"))
    sys.exit(main())
