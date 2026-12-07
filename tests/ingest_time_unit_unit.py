# -*- coding: utf-8 -*-
"""
Unit test: ingest gives the same archive whatever the unit of the reader's time index

mt-timeseries 0.0.3 gives every RunTS a ``datetime64[ns]`` time index; later
versions keep the unit pandas gives it (``us`` for most records). The ingest
steps that read the index as numbers (`_h_from_pieces`, `_record_window`,
`_rot_h_parts`) must not care. The synthetic EDL sites of
tests/ingest_h_from_edl_unit.py (A electrics only with `h_from: B` and a
`record_window`), tests/ingest_record_window_unit.py (one site whose
second run lies wholly outside its `record_window`, so the station's
provenance names that run's span) and tests/ingest_rot_h_parts_unit.py
(one site turned between two parts) are ingested twice each, with every run the EDL reader
returns re-indexed in ``ns`` and in ``us`` (the samples and metadata
untouched), and the archives compared object by object with h5py.

Usage:
    python tests/ingest_time_unit_unit.py

:license: MIT

**This test fails if**

1. either ingest stops, or the ``us`` archive differs from the ``ns`` one in
   any dataset (one sample), any group or dataset, or any attribute other
   than those that differ between two ``ns`` ingests of the same files (the
   control, run first: the file's access time and the summary tables'
   object references, which are file addresses, are expected; the tables'
   other columns are compared);
2. the h_from archive does not hold the runs of
   tests/ingest_record_window_unit.py W4 (sizes 4800, 2000, 1000), or the
   rot_h_parts archive not its two parts (2800 and 2800 samples);
3. the re-indexing did not happen: a run read through the wrapper must hold
   the unit asked for;
4. the record_window site's archive does not hold one run of 3300 samples,
   or its station provenance (``ns`` and ``us`` ingest alike) does not name
   the left-out run as read from 2014-12-14T00:20:00 to 00:24:59.9 UTC (a
   unit-blind read of the ``us`` index gives a 1970 date).
"""

from __future__ import annotations

import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

import mt_workbench  # noqa: E402
import mt_workbench.ingest as ingest  # noqa: E402
from mt_workbench.ingest import ingest_site  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import ingest_h_from_edl_unit as hf  # noqa: E402
import ingest_record_window_unit as rw  # noqa: E402
import ingest_rot_h_parts_unit as rp  # noqa: E402
from ingest_rot_h_unit import SITE as RP_SITE, edl_survey  # noqa: E402

SCRATCH = scratch_dir("ingest_time_unit_unit")
REAL_READ = ingest.read_run
SEEN: list[str] = []


def reader_in(unit: str):
    """Return `ingest.read_run` with the run's time index re-cast to `unit`."""
    def read(*args, **kwargs):
        run = REAL_READ(*args, **kwargs)
        run.dataset = run.dataset.assign_coords(time=run.dataset.time.values.astype(f"datetime64[{unit}]"))
        SEEN.append(str(run.dataset.time.dtype))
        return run
    return read


def ingest_with(unit: str, make):
    """Run `make()` (one or more ingest_site calls) with the reader's index in `unit`; return its archive."""
    ingest.read_run = reader_in(unit)
    SEEN.clear()
    try:
        path = make()
    finally:
        ingest.read_run = REAL_READ
    assert SEEN and set(SEEN) == {f"datetime64[{unit}]"}, (unit, SEEN)
    return path


def content(dataset) -> bytes:
    """Return a dataset's bytes; a table's without its object-reference columns (file addresses)."""
    values = dataset[()]
    names = values.dtype.names
    if not names:
        return values.tobytes()
    keep = [n for n in names if h5py.check_ref_dtype(values.dtype[n]) is None]
    return b"".join(np.ascontiguousarray(values[n]).tobytes() for n in keep)


def tree(path: Path) -> dict:
    """Return {object path: ("group" or the dataset bytes, {attribute: value})} of an archive."""
    out = {}
    with h5py.File(path, "r") as f:
        def visit(name, obj):
            attrs = {k: (v.tobytes() if isinstance(v, np.ndarray) else v) for k, v in obj.attrs.items()}
            out[name] = ("group" if isinstance(obj, h5py.Group) else content(obj), attrs)
        visit("/", f)
        f.visititems(visit)
    return out


def differences(a: Path, b: Path) -> set[str]:
    """Return what differs between two archives: object paths, and object paths with an attribute name."""
    ta, tb = tree(a), tree(b)
    out = {f"object {k}" for k in set(ta) ^ set(tb)}
    for k in set(ta) & set(tb):
        if ta[k][0] != tb[k][0]:
            out.add(f"data {k}")
        aa, ab = ta[k][1], tb[k][1]
        out |= {f"attr {k}:{n}" for n in set(aa) | set(ab) if aa.get(n, None) != ab.get(n, None)}
    return out


def run_sizes(path: Path, station: str) -> list[int]:
    """Return the ex sample count of each run of a station, in time order."""
    with h5py.File(path, "r") as f:
        st = f[f"Experiment/Surveys/t/Stations/{station}"]
        runs = sorted((str(g.attrs["time_period.start"]), g["ex"].shape[0]) for g in st.values()
                      if isinstance(g, h5py.Group) and g.attrs.get("mth5_type") == "Run")
    return [n for _start, n in runs]


def compare(label: str, make) -> None:
    """Ingest with ns twice (the control) and with us; the us archive must equal the ns one."""
    ns1 = ingest_with("ns", lambda: make("ns1"))
    ns2 = ingest_with("ns", lambda: make("ns2"))
    volatile = differences(ns1, ns2)
    us = ingest_with("us", lambda: make("us"))
    found = differences(ns1, us) - volatile
    assert not found, (label, sorted(found)[:20])
    print(f"  {label}: archive with a us index == with an ns index, object by object "
          f"({len(tree(ns1))} objects; differ between two ns ingests: {sorted(volatile) or 'nothing'})")
    return ns1


def test_h_from_record_window() -> None:
    root = SCRATCH / "pair"
    hf.write(root, "A", hf.A_FILES, 1, field=False)
    hf.write(root, "B", hf.B_FILES, 2, field=True)
    lo, hi = hf.T0 + pd.Timedelta(seconds=120), hf.T0 + pd.Timedelta(seconds=3900)
    own = {"record_window": [lo.strftime("%Y-%m-%dT%H:%M:%SZ"), hi.strftime("%Y-%m-%dT%H:%M:%SZ")]}

    def make(tag):
        return ingest_site(hf.survey(root, own), "A", out_path=root / "work" / f"A_{tag}.h5", overwrite=True)

    path = compare("h_from + record_window (A borrows B's hx, hy)", make)
    sizes = run_sizes(path, "A")
    assert sizes == [4800, 2000, 1000], sizes


def test_record_window_left_out() -> None:
    root = SCRATCH / "window"
    rw.write_site(root)
    own = {"record_window": [rw.iso(120), rw.iso(450)]}  # the run of 00:20-00:25 lies wholly outside

    def make(tag):
        return ingest_site(rw.survey(root, own), rw.SITE, out_path=root / "work" / f"W_{tag}.h5", overwrite=True)

    ns = compare("record_window, one run left out", make)
    want = (f"record_window: the run read {rw.iso(1200).replace('Z', '+00:00')} .. "
            f"2014-12-14T00:24:59.900000+00:00 left out, wholly outside the window")
    for path in (ns, root / "work" / "W_us.h5"):
        runs, prov = rw.runs_of(path)
        assert [r["ex"].size for r in runs] == [3300], [r["ex"].size for r in runs]
        assert want in prov, (path.name, want, prov[-400:])
    print(f"  the provenance of both archives reads {want!r}")


def test_rot_h_parts() -> None:
    root = SCRATCH / "parts"
    rp.write_turned_site(root)

    def make(tag):
        return ingest_site(edl_survey(root, {"rot_h_parts": rp.PARTS, **rp.SPAN}), RP_SITE,
                           out_path=root / "work" / f"parts_{tag}.h5", overwrite=True)

    path = compare("rot_h_parts (two parts, the turn left out)", make)
    sizes = run_sizes(path, RP_SITE)
    assert sizes == [2800, 2800], sizes


if __name__ == "__main__":
    from loguru import logger

    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    print(f"mt_workbench from {mt_workbench.__file__}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  ingest_time_unit_unit ({len(tests)} tests)")
