# -*- coding: utf-8 -*-
"""
Unit test for the run lists read from an archive's stored channel summary (availability_model.summary_runs)

Writes a synthetic 1 Hz survey into the test's scratch folder: archives
laid out as `mt_workbench.ingest.ingest_site` writes them (survey SYNTH,
runs sr1_<n> through RunTS / `from_runts`), then the workbench's own
writers on top of them:

- S1: hx hy ex ey, runs at 0-30 h and 31-80 h from 2024-03-01 00:00 UTC;
- S2: a run with hx hy ex ey at 2-12 h, then a run with hx hy only at 14-54 h;
- S3: hx hy ex ey, three runs at 0-20 h, 21-40 h and 41-72 h;
- S3L: S3 decimated to 0.1 Hz by scripts/decimate_site.py `write_derived`;
- STK_A: the stack of S1 and S3 over 2-70 h in pieces of at least 1 h
  (`virtual.build_synthetic_remote`, `min_piece_h`), so several runs.

Then copies of S1 changed with h5py, each one case the summary cannot be
trusted in: the table deleted; the table emptied; the table's station
column rewritten to another name; a run group deleted (the table lists
two runs, the station holds one, as a writer that stopped before its close
leaves it); a run group copied in (three groups, two in the table); one
run group deleted and another copied in under a new name (as many groups
as the table lists, other names).

Names the table holds cut (its station column holds 30 characters, its
run column 20): a file holding a station of 30 characters and one of 31
whose first 30 are the other's, with the same run names at other times;
a station whose second run is named with 20 characters; one whose second
run is named with 19. And S4, one run of hx hy ex ey whose channels start
and end at different times: the first channel of the table starts 10 min
after the others and another channel ends 10 min after the others (set
through mth5, which rewrites the table at its close).

The reference is three walks of the run groups by
`intersite.archive_runs`, which the build leaves as they were. h5py.File
opens are counted by wrapping its constructor, and attribute reads by
wrapping `h5py.AttributeManager.__getitem__` and `get`.

Usage:
    python tests/summary_runs_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. `read_runs` of S1, S2, S3, S3L or STK_A opens the archive more than
   twice (the table, then the dc record), or `summary_runs` of any of them
   reads an HDF5 attribute;
2. on those five, `summary_runs` answers None or lists other than the
   walk's ("all", "H" and "E"; S2's second run not under "E"), or
   `read_runs` answers lists or dc verdicts other than the walk's;
3. on any of the five changed copies, `summary_runs` answers lists (not
   None), or `read_runs` answers lists other than the walk's of that copy;
4. a mutant `summary_runs` that takes each run's span from its first row
   and leaves the roles out passes clause 2, or a mutant without the count
   of the run groups passes clause 3 (so both clauses can fail);
5. on the copy with one run group deleted and another added,
   `summary_runs` answers lists (not None), or `read_runs` answers lists
   other than the walk's of that copy;
6. for the 30-character station beside its 31-character twin, or for the
   station with a run name of 20 characters, `summary_runs` answers lists
   (not None) or `read_runs` lists other than the walk's; or, for the
   station with a run name of 19 characters, `summary_runs` answers None
   or lists other than the walk's;
7. for S4, `summary_runs` answers None or lists other than the walk's
   (the run from the earliest channel start to the latest channel end),
   or the case does not hold channels that start and end at other times.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
import yaml
from loguru import logger

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from mth5.mth5 import MTH5  # noqa: E402
from mth5.timeseries import ChannelTS, RunTS  # noqa: E402

from _scratch import scratch_dir  # noqa: E402
import mt_workbench  # noqa: E402
from mt_workbench import intersite, virtual  # noqa: E402
from mt_workbench.gui import availability_model as am  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402

SCRATCH = scratch_dir("summary_runs_unit")
SURVEY = "SYNTH"
TABLE = "Experiment/channel_summary"
FS = 1.0
T0 = pd.Timestamp("2024-03-01T00:00:00", tz="UTC")
H = 3600
FOUR = ("hx", "hy", "ex", "ey")
# site -> [(channels, start hour, samples)]
SITES = {
    "S1": [(FOUR, 0, 30 * H), (FOUR, 31, 49 * H)],
    "S2": [(FOUR, 2, 10 * H), (("hx", "hy"), 14, 40 * H)],
    "S3": [(FOUR, 0, 20 * H), (FOUR, 21, 19 * H), (FOUR, 41, 31 * H)],
}
NOTE = ("dc level (median counts, rail %): hx +1.000e+05 0.00 ok, hy +2.000e+05 0.00 ok, "
        "ex +1.600e+09 0.00 open input?, ey +3.000e+07 0.00 ok")
OPENS: list[str] = []
ATTRS: list[str] = []
failures: list[str] = []

_h5_init = h5py.File.__init__
_attr_getitem = h5py.AttributeManager.__getitem__
_attr_get = h5py.AttributeManager.get


def _counting_init(self, name, *args, **kwargs):
    if isinstance(name, (str, Path)):  # h5py also builds File objects from open ids
        OPENS.append(str(name))
    _h5_init(self, name, *args, **kwargs)


def _counting_getitem(self, name):
    ATTRS.append(str(name))
    return _attr_getitem(self, name)


def _counting_get(self, name, default=None):
    ATTRS.append(str(name))
    return _attr_get(self, name, default)


def check(clause: int, ok: bool, msg: str) -> None:
    """Print a PASS/FAIL line and record a failure."""
    print(("PASS " if ok else "FAIL ") + f"{clause}. {msg}")
    if not ok:
        failures.append(f"{clause}. {msg}")


def write_site(workspace: Path, site: str, runs) -> Path:
    """Write one site's archive at 1 Hz, as `ingest_site` lays it out, a dc record in its first run's comment."""
    path = workspace / "mth5" / f"{site}.h5"
    return write_file(path, {site: [(f"sr1_{i:04d}", *run) for i, run in enumerate(runs, 1)]})


def write_file(path: Path, stations: dict) -> Path:
    """Write an archive of one or more stations: {station: [(run id, channels, start hour, samples)]}."""
    path.parent.mkdir(parents=True, exist_ok=True)
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        for site, runs in stations.items():
            write_station(m, site, runs)
    finally:
        m.close_mth5()
    return path


def write_station(m, site: str, runs) -> None:
    """Add one station and its runs to the open MTH5 `m`, a dc record in its first run's comment."""
    rng = np.random.default_rng(sum(map(ord, site)))
    station = m.add_station(site, survey=SURVEY)
    for i, (run_id, comps, hour, n) in enumerate(runs, 1):
        start = (T0 + pd.Timedelta(hours=hour)).tz_localize(None).isoformat()
        chans = []
        for c in comps:
            kind = "magnetic" if c.startswith("h") else "electric"
            chans.append(ChannelTS(channel_type=kind, data=rng.integers(-1000, 1000, n).astype("int32"),
                                   channel_metadata={kind: {"component": c, "sample_rate": FS,
                                                            "time_period.start": start}}))
        meta = {"id": run_id, "sample_rate": FS}
        if i == 1:
            meta["comments"] = NOTE
        run = RunTS(chans, run_metadata=meta, station_metadata={"id": site})
        station.add_run(run_id).from_runts(run)


def write_survey(workspace: Path) -> Path:
    """Write survey.yaml for S1-S3 over the workspace; return its path."""
    doc = {"name": SURVEY, "instrument": "lemi424", "sample_rate": 1, "timezone": "UTC",
           "data_root": str(SCRATCH / "no_drive"), "workspace": str(workspace),
           "processing": {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0},
           "sites": {s: {} for s in SITES}}
    path = SCRATCH / "survey.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


def walk(path, site) -> dict:
    """The reference: three walks of the run groups."""
    return {key: intersite.archive_runs(path, site, roles) for key, roles in am.FIELD_ROLES.items()}


def lists(runs: dict) -> dict:
    """The run lists of a read_runs answer."""
    return {key: runs[key] for key in am.FIELD_ROLES}


def changed_copies(source: Path) -> dict[str, Path]:
    """Copies of S1 changed with h5py, one case each; return {case: path}."""
    out = {}

    def copy(case: str) -> Path:
        path = source.with_name(f"S1_{case}.h5")
        shutil.copyfile(source, path)
        out[case] = path
        return path

    with h5py.File(copy("table_deleted"), "r+") as f:
        del f["Experiment/channel_summary"]
    with h5py.File(copy("table_empty"), "r+") as f:
        table = f["Experiment/channel_summary"]
        dtype = table.dtype
        del f["Experiment/channel_summary"]
        f.create_dataset("Experiment/channel_summary", shape=(0,), maxshape=(None,), dtype=dtype)
    with h5py.File(copy("station_absent"), "r+") as f:
        table = f["Experiment/channel_summary"]
        rows = table[()]
        rows["station"] = b"OTHER"
        table[...] = rows
    with h5py.File(copy("run_deleted"), "r+") as f:
        del f[f"Experiment/Surveys/{SURVEY}/Stations/S1/sr1_0002"]
    with h5py.File(copy("run_copied"), "r+") as f:
        station = f[f"Experiment/Surveys/{SURVEY}/Stations/S1"]
        f.copy(station["sr1_0001"], station, name="sr1_0003")
    return out


def swapped_copy(source: Path) -> Path:
    """A copy of S1 with run 2 deleted and run 1 copied in as run 9: as many run groups as the table lists."""
    path = source.with_name("S1_run_swapped.h5")
    shutil.copyfile(source, path)
    with h5py.File(path, "r+") as f:
        station = f[f"Experiment/Surveys/{SURVEY}/Stations/S1"]
        del station["sr1_0002"]
        f.copy(station["sr1_0001"], station, name="sr1_0009")
    return path


def long_name_files(workspace: Path) -> dict[str, tuple[Path, str]]:
    """The archives of names the table holds cut; return {case: (path, station)}."""
    mth5 = workspace / "mth5"
    s30, s31 = "P" * 30, "P" * 30 + "Q"
    twins = write_file(mth5 / "TWINS.h5", {s30: [("sr1_0001", FOUR, 0, 2 * H), ("sr1_0002", FOUR, 3, 2 * H)],
                                           s31: [("sr1_0001", FOUR, 10, 2 * H), ("sr1_0002", FOUR, 13, 2 * H)]})
    run20 = write_file(mth5 / "R20.h5", {"R20": [("sr1_0001", FOUR, 0, 2 * H), ("r" * 20, FOUR, 3, 2 * H)]})
    run19 = write_file(mth5 / "R19.h5", {"R19": [("sr1_0001", FOUR, 0, 2 * H), ("r" * 19, FOUR, 3, 2 * H)]})
    return {"station_30_beside_31": (twins, s30), "run_name_20": (run20, "R20"), "run_name_19": (run19, "R19")}


def uneven_site(workspace: Path) -> tuple[Path, dict]:
    """S4: one run whose first channel in the table starts 10 min late and another channel ends 10 min late.

    Returns:
        tuple: (archive, {component: (start, end)} as the table holds them after the change).
    """
    path = write_site(workspace, "S4", [(FOUR, 0, 10 * H)])
    with h5py.File(path, "r") as f:
        first = f[TABLE][()]["component"][0].decode()
    other = [c for c in FOUR if c != first][-1]
    m = MTH5()
    m.open_mth5(path, mode="a")
    try:
        run = m.get_run("S4", "sr1_0001", survey=SURVEY)
        late = run.get_channel(first)
        late.metadata.time_period.start = str(pd.Timestamp(str(late.metadata.time_period.start))
                                              + pd.Timedelta(minutes=10))
        late.write_metadata()
        longer = run.get_channel(other)
        longer.metadata.time_period.end = str(pd.Timestamp(str(longer.metadata.time_period.end))
                                              + pd.Timedelta(minutes=10))
        longer.write_metadata()
        run.write_metadata()  # its getter widens the run to its channels
    finally:
        m.close_mth5()
    with h5py.File(path, "r") as f:
        rows = f[TABLE][()]
    return path, {r["component"].decode(): (r["start"].decode(), r["end"].decode()) for r in rows}


def mutant_first_row(path, site):
    """Mutant of `summary_runs`: each run's span from its first row, every run under every field."""
    with h5py.File(Path(path), "r") as f:
        if TABLE not in f:
            return None
        rows = f[TABLE][()]
    mine = rows["station"] == site.encode()
    if not mine.any():
        return None
    first = {}
    for run, start, end in zip(rows["run"][mine], rows["start"][mine], rows["end"][mine]):
        first.setdefault(run, (intersite._ns(start), intersite._ns(end)))
    spans = sorted(first.values())
    return {"all": spans, "H": list(spans), "E": list(spans)}


def mutant_no_count(path, site):
    """Mutant of `summary_runs`: no count of the run groups (the table is trusted whenever it names the station)."""
    with h5py.File(Path(path), "r") as f:
        if TABLE not in f or f[TABLE].shape[0] == 0:
            return None
        rows = f[TABLE][()]
    mine = rows["station"] == site.encode()
    if not mine.any():
        return None
    runs = {}
    for run, comp, start, end in zip(rows["run"][mine], rows["component"][mine], rows["start"][mine],
                                     rows["end"][mine]):
        runs.setdefault(run, []).append((comp.decode(), intersite._ns(start), intersite._ns(end)))
    out = {key: [] for key in am.FIELD_ROLES}
    for chans in runs.values():
        span = (min(c[1] for c in chans), max(c[2] for c in chans))
        for key, roles in am.FIELD_ROLES.items():
            try:
                intersite._roles([c[0] for c in chans], roles)
            except ValueError:
                continue
            out[key].append(span)
    return {key: sorted(v) for key, v in out.items()}


def clause_2(summary_fn, archives, verbose: bool) -> list[str]:
    """Clause 2 with `summary_fn` in place of summary_runs; return the failed messages."""
    bad = []
    for site, path in archives.items():
        ref = walk(path, site)
        got = summary_fn(path, site) if summary_fn is not None else None
        full = am.read_runs(path, site, SURVEY)
        ok = got is not None and got == ref and lists(full) == ref
        msg = (f"{site}: summary_runs {'None' if got is None else {k: len(v) for k, v in got.items()}}, "
               f"walk {({k: len(v) for k, v in ref.items()})}, equal: {got == ref}; read_runs lists equal: "
               f"{lists(full) == ref}")
        if verbose:
            check(2, ok, msg)
        elif not ok:
            bad.append(msg)
    return bad


def clause_3(summary_fn, copies, verbose: bool) -> list[str]:
    """Clause 3 with `summary_fn` in place of summary_runs; return the failed messages."""
    bad = []
    for case, path in copies.items():
        ref = walk(path, "S1")
        got = summary_fn(path, "S1") if summary_fn is not None else None
        full = am.read_runs(path, "S1", SURVEY)
        ok = got is None and lists(full) == ref
        msg = (f"S1 {case}: summary_runs {'None' if got is None else {k: len(v) for k, v in got.items()}} "
               f"(want None); read_runs lists equal to the walk's ({len(ref['all'])} runs): {lists(full) == ref}")
        if verbose:
            check(3, ok, msg)
        elif not ok:
            bad.append(msg)
    return bad


def main() -> int:
    """Build the archives and run the clauses; return 0 on success."""
    print(f"mt_workbench imported from {mt_workbench.__file__}")
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    logger.remove()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    SCRATCH.mkdir(parents=True)
    workspace = SCRATCH / "work"
    archives = {site: write_site(workspace, site, runs) for site, runs in SITES.items()}
    survey = Survey.from_yaml(write_survey(workspace))
    spec = importlib.util.spec_from_file_location("decimate_site", REPO / "scripts" / "decimate_site.py")
    decimate_site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decimate_site)
    derived = workspace / "mth5" / "S3L.h5"
    decimate_site.write_derived(archives["S3"], "S3", derived, 0.1)
    archives["S3L"] = derived
    archives["STK_A"] = virtual.build_synthetic_remote(
        survey, ["S1", "S3"], T0 + pd.Timedelta(hours=2), T0 + pd.Timedelta(hours=70), name="STK_A",
        min_piece_h=1.0)
    copies = changed_copies(archives["S1"])
    summary = getattr(am, "summary_runs", None)

    h5py.File.__init__ = _counting_init
    h5py.AttributeManager.__getitem__ = _counting_getitem
    h5py.AttributeManager.get = _counting_get
    try:
        for site, path in archives.items():
            OPENS.clear()
            am.read_runs(path, site, SURVEY)
            opens = len(OPENS)
            ATTRS.clear()
            if summary is not None:
                summary(path, site)
            attrs = len(ATTRS) if summary is not None else None
            check(1, opens <= 2 and attrs == 0,
                  f"{site}: read_runs opened the archive {opens} times (want <= 2); summary_runs read "
                  f"{'no summary_runs' if attrs is None else attrs} attributes (want 0)")
    finally:
        h5py.File.__init__ = _h5_init
        h5py.AttributeManager.__getitem__ = _attr_getitem
        h5py.AttributeManager.get = _attr_get

    clause_2(summary, archives, verbose=True)
    s2 = walk(archives["S2"], "S2")
    check(2, len(s2["all"]) == 2 and len(s2["E"]) == 1 and len(walk(archives["STK_A"], "STK_A")["all"]) >= 2,
          f"the cases hold what they are for: S2 has {len(s2['all'])} runs, {len(s2['E'])} with E (want 2, 1); "
          f"STK_A has {len(walk(archives['STK_A'], 'STK_A')['all'])} runs (want >= 2)")
    dc = am.read_runs(archives["S1"], "S1", SURVEY)["dc"]
    check(2, dc == {"hx": "ok", "hy": "ok", "ex": "open input?", "ey": "ok"}, f"S1 dc verdicts {dc}")
    clause_3(summary, copies, verbose=True)
    walks = {case: len(walk(p, "S1")["all"]) for case, p in copies.items()}
    check(3, walks["run_deleted"] == 1 and walks["run_copied"] == 3,
          f"the walk of the changed copies sees the change: runs {walks} (run_deleted 1, run_copied 3)")

    real = am.summary_runs if summary is not None else None
    try:
        am.summary_runs = mutant_first_row
        tripped_2 = clause_2(mutant_first_row, archives, verbose=False)
        am.summary_runs = mutant_no_count
        tripped_3 = clause_3(mutant_no_count, copies, verbose=False)
    finally:
        if real is not None:
            am.summary_runs = real
        else:
            del am.summary_runs
    check(4, bool(tripped_2) and bool(tripped_3),
          f"the first-row mutant fails clause 2 on {len(tripped_2)} archives ({tripped_2[:1]}); the mutant "
          f"without the count fails clause 3 on {len(tripped_3)} copies ({tripped_3[:1]})")

    def counts(runs):
        return "None" if runs is None else {k: len(v) for k, v in runs.items()}

    swapped = swapped_copy(archives["S1"])
    ref, got = walk(swapped, "S1"), am.summary_runs(swapped, "S1")
    full = lists(am.read_runs(swapped, "S1", SURVEY))
    check(5, got is None and full == ref,
          f"S1 run_swapped: summary_runs {counts(got)} (want None); read_runs lists equal to the walk's "
          f"({len(ref['all'])} runs): {full == ref}")
    for case, (path, site) in long_name_files(workspace).items():
        ref, got = walk(path, site), am.summary_runs(path, site)
        full = lists(am.read_runs(path, site, SURVEY))
        want_none = case != "run_name_19"
        ok = (got is None if want_none else got == ref) and full == ref and len(ref["all"]) == 2
        check(6, ok, f"{case} ({len(site)}-character station): summary_runs {counts(got)} "
                     f"(want {'None' if want_none else 'the walk'}); equal to the walk: {got == ref}; read_runs "
                     f"lists equal to the walk's ({len(ref['all'])} runs, want 2): {full == ref}")
    path, table = uneven_site(workspace)
    ref, got = walk(path, "S4"), am.summary_runs(path, "S4")
    starts, ends = {s for s, _e in table.values()}, {e for _s, e in table.values()}
    span = (intersite._ns(min(starts)), intersite._ns(max(ends)))
    check(7, got == ref and ref["all"] == [span] and len(starts) == 2 and len(ends) == 2,
          f"S4: summary_runs {got['all'] if got else None}, walk {ref['all']}, earliest start to latest end "
          f"{[span]}; the table holds {len(starts)} starts and {len(ends)} ends (want 2 and 2): {table}")
    print()
    if failures:
        print(f"{len(failures)} FAILED:")
        for line in failures:
            print("  " + line)
        return 1
    print("PASS  summary_runs_unit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
