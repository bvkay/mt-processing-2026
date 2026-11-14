# -*- coding: utf-8 -*-
"""
Unit test for the run comment read from HDF5 attributes (mt_workbench.ingest._all_real_run_comments)

`mt_workbench.ingest._all_real_run_comments` reads the comments of a
station's real runs with h5py, where the earlier form built the mth5 run
metadata of every run. The earlier form is kept here as the reference
(`reference_comments`). Each case is a small archive written with the mth5
API in the scratch directory (two runs of ex and hx at 1 Hz, the comments
"run 0" and "run 1"), then edited with h5py; the new read and the reference
read the same file. A variant is built by `build_variant` from a small raw
archive (`ingest_unit._write_raw_archive`).

Usage:
    python tests/run_comments_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

This test fails if:

1. On any comment case, `_all_real_run_comments` gives other comments than
   `reference_comments`; or, on a case where the reference raises or reads
   the text otherwise, not the comments the case states.
2. `_all_real_run_comments` builds any mth5 run metadata or opens the file
   through `MTH5.open_mth5`.
3. A ``.part`` path or a missing file does not give None, or an archive
   with no station or no survey does not give [].
4. `variant_ready` or `archive_filter_kinds` answer otherwise with the new
   read than with the reference read in its place, on a variant built by
   `build_variant` and on its raw archive.
5. A read of a file that is not HDF5, or of an archive another process
   holds open for writing, does not end as the reference read ends: both
   raise OSError, or both read the same comments.
6. A comment text the workbench writes (the filter, variant, source,
   calibration and donor records, the dc level note, the swap and flip
   notes, the decimation and diagonal source notes) is of a kind the new read
   gives otherwise than the reference: one holding "|", or one written as a
   JSON object or list.
7. A read of an HDF5 file without an ``Experiment/Surveys`` group does not
   raise the exception the reference raises (KeyError).
8. On an archive of two stations in its first survey (S01, then S02 in
   h5py order), the comments are not those of S01, or differ from the
   reference's.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "scripts"))

from mt_metadata.timeseries import Electric, Magnetic  # noqa: E402
from mth5.groups import base as mth5_base  # noqa: E402
from mth5.groups import run as mth5_run  # noqa: E402
from mth5.mth5 import MTH5  # noqa: E402

from _scratch import scratch_dir  # noqa: E402
from mt_workbench import ingest  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402

SCRATCH = scratch_dir("run_comments_unit")
BASE = SCRATCH / "base.h5"
SURVEY, STATION = "SV", "S01"
GROUP = f"Experiment/Surveys/{SURVEY}/Stations/{STATION}"
T0 = pd.Timestamp("2020-01-01T00:00:00", tz="UTC")
FAILS: list[str] = []

# ------------------------------------------------------------ counting mth5

RUN_METADATA = {"n": 0}
MTH5_OPENS = {"n": 0}
_read_metadata = mth5_base.BaseGroup.read_metadata
_run_metadata = mth5_run.RunGroup.metadata
_open_mth5 = MTH5.open_mth5


def _counting_read_metadata(self):
    if isinstance(self, mth5_run.RunGroup):
        RUN_METADATA["n"] += 1
    return _read_metadata(self)


def _counting_run_metadata(self):
    RUN_METADATA["n"] += 1
    return _run_metadata.fget(self)


def _counting_open(self, *args, **kwargs):
    MTH5_OPENS["n"] += 1
    return _open_mth5(self, *args, **kwargs)


mth5_base.BaseGroup.read_metadata = _counting_read_metadata
mth5_run.RunGroup.metadata = property(_counting_run_metadata, _run_metadata.fset)
MTH5.open_mth5 = _counting_open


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


def reference_comments(path: Path) -> list[str] | None:
    """The comments through mth5 (the earlier `_all_real_run_comments`)."""
    path = Path(path)
    if path.suffix == ".part" or not path.exists():
        return None
    m = MTH5()
    m.open_mth5(path, mode="r")
    try:
        stations = m.station_list
        if not stations:
            return []
        survey_name = m.surveys_group.groups_list[0]
        station = m.get_station(stations[0], survey=survey_name)
        out = []
        for run_id, _start, _end in reference_real_runs(station):
            comment = station.get_run(run_id).metadata.comments
            out.append("" if comment is None else str(getattr(comment, "value", comment) or ""))
        return out
    finally:
        m.close_mth5()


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


# ------------------------------------------------------------------ comments


def _comment(text):
    def edit(g):
        g["sr1_001"].attrs["comments"] = text
    return edit


def _no_comment(g):
    del g["sr1_001"].attrs["comments"]


def _value_author(g):
    del g["sr1_001"].attrs["comments"]
    g["sr1_001"].attrs["comments.value"] = "the value"
    g["sr1_001"].attrs["comments.author"] = "an author"


def _value_and_comments(g):
    g["sr1_001"].attrs["comments.value"] = "the value"


def _bytes(g):
    g["sr1_001"].attrs["comments"] = np.bytes_("bytes text".encode())


# (name, edit, the comments the new read gives where the reference raises or reads otherwise)
COMMENT_CASES = [
    ("a plain comment", lambda g: None, None),
    ("no comment attribute", _no_comment, None),
    ('"none"', _comment("none"), None),
    ('"None"', _comment("None"), None),
    ("comments.value with comments.author", _value_author, None),
    ("comments.value beside comments", _value_and_comments, None),
    ("a bytes comment", _bytes, ["bytes text", "run 1"]),
    ("non-ASCII text", _comment("déclinaison 11.2° – Gingin été"), None),
    ("a newline", _comment("line one\nline two"), None),
    ('" | ", two pieces', _comment("first | second"), None),
    ('" | ", three pieces, a time first', _comment("2020-01-01T00:00:00+00:00 | someone | the text"), None),
    ('" | ", three pieces, no time first', _comment("first | second | third"), ["third", "run 1"]),
    ('" | ", four pieces', _comment("a | b | c | d"), None),
    ("leading and trailing spaces", _comment("  padded  "), None),
    ("a JSON object", _comment('{"value": "x"}'), ['{"value": "x"}', "run 1"]),
]


def test_comments() -> None:
    """Clauses 1 and 2 on every comment case."""
    print("comment cases (clauses 1 and 2)")
    for k, (name, edit, stated) in enumerate(COMMENT_CASES):
        path = edited(f"comment_{k:02d}", edit)
        ref = outcome(reference_comments, path)
        RUN_METADATA["n"] = MTH5_OPENS["n"] = 0
        new = _all_real_run_comments_or_raise(path)
        built, opens = RUN_METADATA["n"], MTH5_OPENS["n"]
        check(built == 0 and opens == 0, f"{name}: no run metadata built, no MTH5 open ({built}, {opens})")
        if stated is None:
            check(ref == ("ok", new), f"{name}: {new!r} (reference {ref[1]!r})")
        else:
            check(new == stated, f"{name}: {new!r} as stated (reference {ref[0]} {ref[1]!r})")


def _all_real_run_comments_or_raise(path):
    return ingest._all_real_run_comments(path)


def test_none_and_empty() -> None:
    """Clause 3."""
    print("missing, .part, no station, no survey (clause 3)")
    part = SCRATCH / "base.h5.part"
    shutil.copy(BASE, part)
    check(ingest._all_real_run_comments(part) is None, ".part path gives None")
    check(ingest._all_real_run_comments(SCRATCH / "missing.h5") is None, "missing file gives None")
    no_station = SCRATCH / "no_station.h5"
    no_survey = SCRATCH / "no_survey.h5"
    for path in (no_station, no_survey):
        if path.exists():
            path.unlink()
        m = MTH5(file_version="0.2.0")
        m.open_mth5(path, mode="w")
        if path is no_station:
            m.add_survey(SURVEY)
        m.close_mth5()
        new, ref = ingest._all_real_run_comments(path), reference_comments(path)
        check(new == [] and ref == [], f"{path.stem}: [] (reference {ref!r})")


def test_variant_answers() -> None:
    """Clause 4."""
    print("variant_ready and archive_filter_kinds (clause 4)")
    from ingest_unit import _write_raw_archive

    site = "RV01"
    config = {"name": "run_comments_unit", "instrument": "lemi423", "sample_rate": 10.0,
              "data_root": str(SCRATCH / "variant_raw"), "workspace": str(SCRATCH / "variant_work"),
              "sites": {site: {"filters": [{"notch": {"f0": 2.0, "harmonics": 1, "q": 10.0, "passes": 1}}]}}}
    survey = Survey(config, SCRATCH)
    raw = ingest.default_archive_path(survey, site)
    rng = np.random.default_rng(3)
    _write_raw_archive(raw, site, "run_comments_unit", {"hx": rng.normal(size=600), "hy": rng.normal(size=600)},
                       10.0, "2020-01-01T00:00:00+00:00", comment="calibration_sha256: none")
    for path in survey.workspace.joinpath("mth5").glob(f"{site}_f*.h5"):
        path.unlink()

    def answers():
        return (ingest.variant_ready(survey, site), ingest.archive_filter_kinds(raw),
                ingest.archive_filter_kinds(ingest.variant_path(survey, site)))

    def with_reference():
        new_read = ingest._all_real_run_comments
        ingest._all_real_run_comments = reference_comments
        try:
            return answers()
        finally:
            ingest._all_real_run_comments = new_read

    before_new, before_ref = answers(), with_reference()
    check(before_new == before_ref, f"before the build: {before_new} (reference {before_ref})")
    variant = ingest.build_variant(survey, site)
    after_new, after_ref = answers(), with_reference()
    check(after_new == after_ref and after_new[0] is True, f"after the build: {after_new} (reference {after_ref})")
    comments = ingest._all_real_run_comments(variant)
    check(comments == reference_comments(variant) and comments[0].startswith(ingest._VARIANT_HASH_PREFIX),
          f"the variant comment as build_variant writes it: {comments[0][:70]}...")
    WRITTEN.extend(comments + ingest._all_real_run_comments(raw))


HOLDER = """
import sys, h5py
f = h5py.File(sys.argv[1], "r+")
print("HELD", flush=True)
sys.stdin.read()
f.close()
"""


def test_open_failures() -> None:
    """Clause 5."""
    print("a file that is not HDF5, an archive held by a writer (clause 5)")
    text = SCRATCH / "not_hdf5.h5"
    text.write_text("not an HDF5 file\n")
    new, ref = outcome(ingest._all_real_run_comments, text), outcome(reference_comments, text)
    check(new[0] == ref[0] == "raises" and new[1] == "OSError" and ref[1] == "OSError",
          f"not HDF5: {new} (reference {ref})")
    held = edited("held", lambda g: None)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(held)], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True)
    try:
        line = holder.stdout.readline().strip()
        check(line == "HELD", f"the writer process holds the archive ({line!r})")
        new, ref = outcome(ingest._all_real_run_comments, held), outcome(reference_comments, held)
        same = new[0] == ref[0] and (new[1] == ref[1] if new[0] == "ok" else
                                     (new[1] == "OSError" and ref[1] == "OSError"))
        check(same, f"held by a writer: {new} (reference {ref})")
    finally:
        holder.stdin.close()
        holder.wait(timeout=60)


WRITTEN: list[str] = []


def test_written_kinds() -> None:
    """Clause 6."""
    print("comment texts the workbench writes (clause 6)")
    from decimate_site import SOURCE_RUN_COMMENT
    from mt_workbench import dclevel

    rows = [{"channel": "ex", "median_counts": 2.0e7, "rail_fraction": 0.0, "verdict": "ok", "rail_level": 2.25},
            {"channel": "hx", "median_counts": -3.0e5, "rail_fraction": 0.01, "verdict": "ok"}]
    texts = list(WRITTEN) + [
        ingest._FILTERS_PREFIX, ingest._VARIANT_HASH_PREFIX, ingest._SOURCE_PREFIX, ingest._CALIBRATION_PREFIX,
        ingest._DONOR_PREFIX, ingest.source_note(BASE), dclevel.level_note(rows), dclevel.level_note(rows, unit="V"),
        dclevel.NOTE_PREFIX, dclevel.NOTE_PREFIX_V, dclevel.RAIL_PREFIX, dclevel.RAIL_PREFIX_COUNTS,
        *ingest.SWAP_PIECES.values(), "flip_h: ", SOURCE_RUN_COMMENT,
    ]
    for text in texts:
        odd = "|" in text or (text.startswith("{") and text.endswith("}")) or (
            text.startswith("[") and text.endswith("]"))
        check(not odd, f"no '|' and not JSON: {text[:70]!r}")


def build_two_stations(path: Path) -> None:
    """Write an archive of two stations in one survey: S01 as the base archive, then S02 of one run."""
    build_base(path)
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="a")
    try:
        station = m.add_station("S02", survey=SURVEY)
        t0 = T0 - pd.Timedelta(hours=4)
        run = station.add_run("sr1_001")
        for comp in ("ex", "hx"):
            md = Electric() if comp.startswith("e") else Magnetic()
            md.component, md.sample_rate = comp, 1.0
            md.time_period.start, md.time_period.end = t0.isoformat(), (t0 + pd.Timedelta(seconds=99)).isoformat()
            run.add_channel(comp, md.type, np.zeros(100, np.int32), channel_metadata=md)
        run.metadata.comments = "the second station"
        run.metadata.update_time_period()
        run.write_metadata()
    finally:
        m.close_mth5()


def test_two_stations() -> None:
    """Clause 8."""
    print("two stations in the first survey (clause 8)")
    path = SCRATCH / "two_stations.h5"
    build_two_stations(path)
    with h5py.File(path, "r") as handle:
        order = list(handle[f"Experiment/Surveys/{SURVEY}/Stations"])
    new, ref = outcome(ingest._all_real_run_comments, path), outcome(reference_comments, path)
    check(order == ["S01", "S02"] and new == ref == ("ok", ["run 0", "run 1"]),
          f"stations {order}: {new} (reference {ref})")


def test_no_surveys_group() -> None:
    """Clause 7."""
    print("an HDF5 file without an Experiment/Surveys group (clause 7)")
    path = SCRATCH / "no_surveys_group.h5"
    with h5py.File(path, "w") as handle:
        handle.create_group("Other").attrs["note"] = "an HDF5 file that is not an MTH5 archive"
    new, ref = outcome(ingest._all_real_run_comments, path), outcome(reference_comments, path)
    check(new[0] == ref[0] == "raises" and new[1] == ref[1] == "KeyError",
          f"no Experiment/Surveys group: {new} (reference {ref})")


def main() -> int:
    build_base(BASE)
    start = time.time()
    test_comments()
    test_none_and_empty()
    test_variant_answers()
    test_open_failures()
    test_written_kinds()
    test_no_surveys_group()
    test_two_stations()
    if FAILS:
        print(f"FAIL  run_comments_unit ({len(FAILS)} checks failed)")
        for line in FAILS:
            print("  " + line)
        return 1
    print(f"PASS  run_comments_unit (0 checks failed, {time.time() - start:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
