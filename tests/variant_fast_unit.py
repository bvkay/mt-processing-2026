# -*- coding: utf-8 -*-
"""
Unit test for the filtered copy of a burst site written with h5py (mt_workbench.ingest._write_burst_variant)

`build_variant` writes a burst site's filtered copy with h5py, run by run,
and every other site's through mth5 (`RunGroup.to_runts`, then
`RunGroup.from_runts`), the route of every site up to 56be79d, kept here as
`present_route` (the loop of that commit's `build_variant`, writing to a
given file, with the copy's types applied as `copy_type` states them: a
channel a filter changed is stored in its raw channel's type when that is a
floating-point type and as float64 when the raw channel holds integers
(counts beyond 2**24 are not exact in float32); a channel no filter changed
as stored). The files are compared object by
object with h5py alone (`differences`): every group and dataset, each
dataset's type, shape, values and layout (chunks, compression, shuffle,
checksum, maximum shape, fill value), and every attribute, an object
reference compared by the path it points to.

The archives are synthetic raw archives written through mth5 as the
workbench ingests write them (`write_archive`), each channel with a filter
chain in which one filter is stage 2 of the electric chains and stage 3 of
the magnetic ones, as Phoenix's mv_to_v is: burst sites (XH, DH) of 0.2 s
bursts at 24 kHz, the rate a burst site must declare, with the station's
run list written once at the end as the Phoenix burst ingest does, or not
written (as `intersite_bursts_unit.write_bursts`); a burst archive whose
run 3 gives hx another chain; one whose runs list their channels in folder
order (``["hy", "hx"]``, as the burst ingest lists them at a site whose hy
coil is on the lower folder); one whose last run holds a short hy; and one of
2000 runs. The same shapes at 2000 Hz on a site that is not a burst site
(Y), and continuous runs (C1: one run; C3: three runs with gaps), are
written with `_write_burst_variant` called directly and by `build_variant`,
which keeps the mth5 route for them; the mth5 route reads these on both
stacks. Every archive above holds float32 samples, as the Phoenix ingests
write them; one archive of 8 runs holds ex float32, ey float64, hx and hy
int32 (`MIXED`), filtered on ex, ey and hx, at 24 kHz under XH and at
2000 Hz under Y.
The filters are those of the existing variant tests' fixtures and a notch
of 15 harmonics with two extra lines (`NOTCH_LINES`): notch, notch on hx
alone, hp, mains, and replace from a donor site followed by a notch.

Usage:
    python tests/variant_fast_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  1. for any archive and filter case, the copy `build_variant` writes for
     a burst site (or `_write_burst_variant` for another site) differs
     from the one `present_route` writes in any object, dataset type,
     shape, value or layout, or attribute, other than the root's
     ``file.access.time`` (the time each file was written); or, for a site
     that is not a burst site, the copy `build_variant` writes through
     mth5 differs so from the one `_write_burst_variant` writes;
  2. a burst site's copy is not written by `_write_burst_variant`, or
     another site's not by `_write_variant_mth5`;
  3. a burst archive whose last run holds channels of different lengths is
     not refused with a ValueError naming the site, the run and what differs
     and saying to ingest the burst site again, or the refusal goes through
     the mth5 route, takes 5 s or more, or leaves a copy or a ``.part`` file;
  4. the copy of a burst archive of 2000 runs takes 60 s or more, or holds
     another number of runs, or a run whose samples are not the filtered
     samples of its raw run cast to float32, or the copy's file size is
     more than 2 % from its raw archive's;
  5. the job log of that build has a per-run line, lacks the progress line
     of the last run ("filtered copy, run 2000 of 2000"), has two progress
     lines less than 10 s apart, or has other than one "applied" line for
     its one filter; or the log of a build of 30 runs has other than one
     per-run line and one "applied" line per filter per run, or a progress
     line;
  6. in any copy, by either writer, a channel a filter changed is not
     stored in `copy_type` of its raw channel's type, or a channel no
     filter changed not in its raw type: a filtered channel of a float32
     raw archive stored as float64 fails, as does a float64 raw channel not
     kept float64 or an int32 raw channel a filter changed not stored as
     float64 (`MIXED`);
  7. in the first run of the 30-run burst copy and in the one run of the
     continuous copy (notch; both writers), a channel's samples are not
     float32 or not, bit for bit, `apply_filters_arrays`'s float64 output
     on the raw samples cast to float32.

Where the mth5 route raises (it does with mt_timeseries 0.0.3 for 24 kHz
bursts, in the sample rate check of `from_runts`), case 1 reports it and
checks that the h5py route writes the copy.
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from loguru import logger  # noqa: E402

import mt_workbench.ingest as ingest  # noqa: E402
from mt_workbench.ingest import (_FILTERS_PREFIX, _VARIANT_HASH_PREFIX, _donor_channel, _donor_sites,  # noqa: E402
                                 _recorded_calibration, _variant_record, apply_filters_arrays, build_variant,
                                 default_archive_path, filters_hash)
from mt_workbench.survey import Survey  # noqa: E402
from mt_workbench.timefreq import _real_runs  # noqa: E402
from _scratch import scratch_dir  # noqa: E402

SCRATCH = scratch_dir("variant_fast_unit")
SURVEY = "variant_fast"
FS = 24000.0  # the rate a burst site declares
N = 4800  # 0.2 s bursts, to keep the test short
NOTCH_LINES = [{"notch": {"f0": 50.0, "harmonics": 15, "q": 80.0, "passes": 1, "extra": [950.0, 1250.0]}}]
# the filter of the 2000-run timing case: one notch of one harmonic, so that the time measured is the route's own
# rather than the filtering's, which grows with the harmonics and lines of a notch
NOTCH_50 = [{"notch": {"f0": 50.0, "harmonics": 1, "q": 30.0, "passes": 1}}]
CASES = {
    "notch": NOTCH_LINES,
    "notch_hx": [{"notch": {"f0": 50.0, "harmonics": 9, "q": 30.0, "passes": 2, "channels": ["hx"]}}],
    "hp": [{"hp": {"cutoff_hz": 1.0, "order": 4}}],
    "mains": [{"mains": {"f0": 50.0}}],
    "replace": [{"replace": {"hx": "DH"}}, {"notch": {"f0": 5.0, "harmonics": 2, "q": 10.0, "passes": 1}}],
}
# the mixed archive's channel types and its filter, which leaves hy alone
MIXED = {"ex": np.float32, "ey": np.float64, "hx": np.int32, "hy": np.int32}
NOTCH_MIXED = [{"notch": {"f0": 50.0, "harmonics": 9, "q": 30.0, "passes": 1, "channels": ["ex", "ey", "hx"]}}]
FAILED: list[str] = []


def copy_type(raw) -> np.dtype:
    """The type a copy stores a channel a filter changed in: integers become float64, other types are kept."""
    raw = np.dtype(raw)
    return np.dtype(np.float64) if raw.kind in "iu" else raw


def filtered_channels(filters: list, comps) -> set:
    """The channels the filter list changes: a `replace`'s channels, and each other filter's (all by default)."""
    out = set()
    for spec in filters:
        kind, opts = next(iter(spec.items()))
        if kind == "replace":
            out |= set(opts or {})
        else:
            out |= set((opts or {}).get("channels") or comps)
    return out & set(comps)


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


# ----------------------------------------------------------------- archives


def write_archive(path: Path, site: str, runs: list, station_record: bool = True, odd_run: int | None = None,
                  folder_order: bool = False, dtypes: dict | None = None) -> Path:
    """Write a raw archive through mth5 as the workbench ingests write one.

    Args:
        path (Path): The archive, written anew.
        site (str): The station.
        runs (list): ``(run_id, t0, fs, {comp: samples})`` per run.
        station_record (bool): Write the station's run list and period
            once after the last run, as the Phoenix burst ingest does
            (`ingest._write_group_metadata`); False leaves the station as
            mth5's `add_station` wrote it.
        odd_run (int, optional): A run (from 1) whose hx has another
            filter chain, without the gain stage the others name.
        folder_order (bool): List each run's recorded channels out of
            order (``["ey", "ex"]``, ``["hy", "hx"]``), as the burst ingest
            lists them in the order of the receiver's channel folders.
        dtypes (dict, optional): A channel's stored type (float32 when not
            named); an integer channel holds the samples x 1000, rounded.
    """
    from mt_metadata.timeseries import Electric, Magnetic
    from mt_metadata.timeseries.filters import CoefficientFilter, FrequencyResponseTableFilter
    from mth5.groups import FiltersGroup
    from mth5.mth5 import MTH5

    if path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        station_group = m.add_station(site, survey=SURVEY)
        station_meta = station_group.metadata
        station_meta.location.latitude, station_meta.location.longitude = -31.7, 140.5
        made = []
        for name, gain, units_in, units_out, note in (("v_to_mv", 1000.0, "V", "mV", "volts as receiver millivolts"),
                                                     ("dipole_50m", 50.0, "V/m", "V", "the dipole"),
                                                     ("b2_gain", 2.0, "V", "V", "a second gain stage")):
            f = CoefficientFilter()
            f.name, f.gain, f.units_in, f.units_out, f.comments = name, gain, units_in, units_out, note
            made.append(f)
        coil = FrequencyResponseTableFilter()
        coil.name, coil.units_in, coil.units_out = "coil_1", "nT", "V"
        coil.frequencies = np.logspace(-3, 4, 20)
        coil.amplitudes = np.linspace(0.1, 1.0, 20)
        coil.phases = np.linspace(0.0, 1.5, 20)
        made.append(coil)
        group = FiltersGroup(station_group.hdf5_group.parent.parent["Filters"])
        for f in made:
            group.add_filter(f)
        # v_to_mv is stage 2 of an electric chain and stage 3 of a magnetic one, as Phoenix's mv_to_v is
        chains = {"e": ["dipole_50m", "v_to_mv"], "h": ["coil_1", "b2_gain", "v_to_mv"]}
        first = last = None
        for k, (run_id, t0, fs, chans) in enumerate(runs, 1):
            n = len(next(iter(chans.values())))
            t1 = t0 + pd.Timedelta(seconds=(n - 1) / fs)
            first, last = (t0 if first is None else first), t1
            run_group = station_group.add_run(run_id)
            for comp, data in chans.items():
                md = Electric() if comp.startswith("e") else Magnetic()
                md.component, md.sample_rate, md.units = comp, fs, "V"
                end = t0 + pd.Timedelta(seconds=(len(data) - 1) / fs)
                md.time_period.start, md.time_period.end = t0.isoformat(), end.isoformat()
                md.comments = f"synthetic {comp}, run {run_id}"
                chain = ["coil_1", "v_to_mv"] if (k == odd_run and comp == "hx") else chains[comp[0]]
                for stage, name in enumerate(chain, 1):
                    md.add_filter(name=name, applied=True, stage=stage)
                kind = np.dtype((dtypes or {}).get(comp, np.float32))
                samples = np.round(np.asarray(data) * 1000) if kind.kind in "iu" else np.asarray(data)
                run_group.add_channel(comp, md.type, samples.astype(kind), channel_metadata=md)
            meta = run_group.metadata
            meta.id, meta.sample_rate = run_id, fs
            meta.time_period.start, meta.time_period.end = t0.isoformat(), t1.isoformat()
            meta.data_logger.id, meta.data_logger.manufacturer = "10240", "Phoenix Geophysics"
            meta.comments.value = f"synthetic run {run_id}; calibration_sha256: none"
            order = (lambda names: names[::-1]) if folder_order else (lambda names: names)
            meta.channels_recorded_electric = order([c for c in chans if c.startswith("e")])
            meta.channels_recorded_magnetic = order([c for c in chans if c.startswith("h")])
            run_group.write_metadata()
            if station_record:
                station_meta.add_run(meta, update=False)
        if station_record:
            station_meta.update_all()
            station_meta.time_period.start, station_meta.time_period.end = first.isoformat(), last.isoformat()
            ingest._write_group_metadata(station_group, station_meta)
    finally:
        m.close_mth5()
    return path


def bursts(n_runs: int, fs: float = FS, n: int = N, seed: int = 5, short_hy_run: int | None = None) -> list:
    """Bursts of white noise, 50 Hz harmonics and a 950 Hz line, `n` samples every 30 s."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fs
    line = sum(np.sin(2 * np.pi * 50 * k * t + k) / k for k in range(1, 8)) + 0.5 * np.sin(2 * np.pi * 950 * t)
    out = []
    for k in range(n_runs):
        t0 = pd.Timestamp("2020-12-06T03:56:30Z") + pd.Timedelta(seconds=30 * k)
        chans = {c: rng.standard_normal(n) + 3 * line + 100 * i for i, c in enumerate(("ex", "ey", "hx", "hy"))}
        if short_hy_run == k + 1:
            chans["hy"] = chans["hy"][: n - 100]
        out.append((f"sr{int(fs)}_{k + 1:05d}", t0, fs, chans))
    return out


def continuous(n_runs: int, fs: float = 150.0, n: int = 30000, seed: int = 9) -> list:
    """Continuous runs of `n` samples, 10 min apart."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fs
    out, t0 = [], pd.Timestamp("2020-12-06T03:56:06Z")
    for k in range(n_runs):
        chans = {c: rng.standard_normal(n) + 3 * np.sin(2 * np.pi * 50 * t) + 10 * i
                 for i, c in enumerate(("ex", "ey", "hx", "hy"))}
        out.append((f"sr{int(fs)}_{k + 1:04d}", t0, fs, chans))
        t0 = t0 + pd.Timedelta(seconds=n / fs + 600.0)
    return out


def make_survey(root: Path, declared: dict) -> Survey:
    """A survey at `root` (workspace root/work): burst sites XH (of X) and DH (of D), and the sites Y, DY, C1, C3."""
    shutil.rmtree(root, ignore_errors=True)
    (root / "raw").mkdir(parents=True)
    (root / "filters.yaml").write_text(yaml.safe_dump(declared, sort_keys=False), encoding="utf-8")
    sites = {"X": {}, "XH": {"bursts_of": "X", "sample_rate": FS}, "D": {}, "DH": {"bursts_of": "D", "sample_rate": FS},
             "Y": {}, "DY": {}, "C1": {}, "C3": {}}
    config = {"name": SURVEY, "instrument": "phoenix", "sample_rate": 150, "data_root": str(root / "raw"),
              "workspace": str(root / "work"), "sites": sites}
    return Survey(config, root)


# ----------------------------------------------------- the route of 56be79d


def present_route(survey: Survey, site_name: str, out_path: Path, workers: int = 4, chunk_workers: int = 4) -> Path:
    """Write the filtered copy as `build_variant` wrote it at 56be79d (through mth5), into `out_path`, each
    channel a filter changed cast to `copy_type` of its raw type."""
    from mth5.mth5 import MTH5

    filters = survey.site(site_name).filters or []
    raw_path = default_archive_path(survey, site_name)
    record = "; ".join(_variant_record(survey, site_name, raw_path, _recorded_calibration(raw_path)))
    h = filters_hash(filters)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    m_in = MTH5()
    m_in.open_mth5(raw_path, mode="r")
    try:
        station_in = m_in.get_station(site_name, survey=m_in.surveys_group.groups_list[0])
        runs = _real_runs(station_in)
        donor_sites = _donor_sites(filters)
        m_out = MTH5(file_version="0.2.0")
        m_out.open_mth5(out_path, mode="w")
        try:
            m_out.add_survey(survey.name)
            station_out = m_out.add_station(site_name, survey=survey.name)
            station_out.metadata.update(station_in.metadata)
            station_out.write_metadata()
            for run_id, t0, _t1 in runs:
                run = station_in.get_run(run_id).to_runts()
                comps = list(run.dataset.data_vars)
                donors = {}
                for donor in donor_sites:
                    needed = [c for spec in filters if "replace" in spec
                              for c, d in (spec["replace"] or {}).items() if str(d) == donor]
                    if needed:
                        donors[donor] = {c: _donor_channel(survey, donor, c, t0, run.dataset.time.size,
                                                           run.sample_rate, site_name) for c in needed}
                arrays = {c: run.dataset[c].data for c in comps}
                out, lines = apply_filters_arrays(arrays, run.sample_rate, filters, tag=site_name,
                                                  donors=donors, workers=workers, chunk_workers=chunk_workers)
                for comp in comps:
                    if not np.may_share_memory(out[comp], arrays[comp]):
                        run.dataset[comp].data = out[comp].astype(copy_type(arrays[comp].dtype))
                run.run_metadata.comments.value = (
                    f"{_VARIANT_HASH_PREFIX}{h}; {record}; {_FILTERS_PREFIX}" + "; then ".join(lines)
                )
                run_group = station_out.add_run(run_id)
                run_group.from_runts(run)
        finally:
            m_out.close_mth5()
    finally:
        m_in.close_mth5()
    return out_path


# --------------------------------------------------------------- comparing


def _deref(value, handle):
    """An object reference (or an array of them) as the path it points to."""
    if isinstance(value, h5py.Reference):
        return handle[value].name if value else None
    if isinstance(value, np.ndarray) and value.dtype == object and value.size and \
            all(isinstance(v, h5py.Reference) for v in value.ravel()):
        return np.array([handle[v].name if v else None for v in value.ravel()], dtype=object).reshape(value.shape)
    return value


def _same(a, b) -> bool:
    a, b = np.asarray(a), np.asarray(b)
    if a.shape != b.shape:
        return False
    if a.dtype.kind in "fc" and b.dtype.kind in "fc":
        return bool(np.array_equal(a, b, equal_nan=True))
    return bool(np.array_equal(a, b))


def _layout(d: h5py.Dataset) -> tuple:
    return (d.dtype.str, d.chunks, d.compression, d.compression_opts, d.shuffle, d.fletcher32, d.maxshape,
            None if d.dtype.names else d.fillvalue)


def _table(d: h5py.Dataset, handle) -> list:
    """A compound dataset's rows, each reference field as the path it points to."""
    rows = d[()]
    out = []
    for name in d.dtype.names:
        column = np.atleast_1d(rows[name])
        if h5py.check_dtype(ref=d.dtype[name]) is not None:
            column = _deref(column.astype(object), handle)
        out.append((name, column))
    return out


def differences(path_a: Path, path_b: Path) -> list[str]:
    """Every difference between two HDF5 files, object by object (empty when the files are the same)."""
    lines = []
    with h5py.File(path_a, "r") as fa, h5py.File(path_b, "r") as fb:
        objects = []
        for handle in (fa, fb):
            found = {"/": handle["/"]}
            handle.visititems(lambda name, obj, found=found: found.__setitem__("/" + name, obj))
            objects.append(found)
        left, right = objects
        lines += [f"ONLY-A {p}" for p in sorted(set(left) - set(right))]
        lines += [f"ONLY-B {p}" for p in sorted(set(right) - set(left))]
        for path in sorted(set(left) & set(right)):
            a, b = left[path], right[path]
            if isinstance(a, h5py.Dataset) != isinstance(b, h5py.Dataset):
                lines.append(f"KIND {path}")
                continue
            if isinstance(a, h5py.Dataset):
                if _layout(a) != _layout(b):
                    lines.append(f"LAYOUT {path}: {_layout(a)} vs {_layout(b)}")
                if a.shape != b.shape:
                    lines.append(f"SHAPE {path}: {a.shape} vs {b.shape}")
                elif a.dtype.names or b.dtype.names:
                    ta, tb = _table(a, fa), _table(b, fb)
                    if [n for n, _ in ta] != [n for n, _ in tb]:
                        lines.append(f"FIELDS {path}")
                    else:
                        lines += [f"TABLE {path}[{n}]" for (n, x), (_, y) in zip(ta, tb) if not _same(x, y)]
                elif not _same(a[()], b[()]):
                    lines.append(f"DATA {path}")
            for key in sorted(set(a.attrs) | set(b.attrs)):
                if key not in a.attrs or key not in b.attrs:
                    lines.append(f"ATTR {path}@{key}: in one file only")
                elif not _same(_deref(a.attrs[key], fa), _deref(b.attrs[key], fb)):
                    lines.append(f"ATTR {path}@{key}")
    return lines


ALLOWED = {"ATTR /@file.access.time"}


def compare(label: str, path_a: Path, path_b: Path) -> None:
    """Check clause 1 for one pair of files."""
    found = differences(path_a, path_b)
    other = [line for line in found if line not in ALLOWED]
    with h5py.File(path_b, "r") as handle:
        n_objects = sum(1 for _ in _walk(handle))
    check(not other, f"{label}: the h5py copy is the mth5 route's file ({n_objects} objects; differences besides "
                     f"the time of writing: {len(other)} {other[:5]})")


def _walk(handle):
    found = []
    handle.visititems(lambda name, obj: found.append(name))
    return found


def _runs(handle, site: str) -> dict:
    group = handle[f"Experiment/Surveys/{SURVEY}/Stations/{site}"]
    return {k: group[k] for k in group if k.startswith("sr")}


def types_check(label: str, raw: Path, copy: Path, site: str, filters: list) -> None:
    """Check clause 6 for one copy: every channel of every run in the type the rule gives."""
    wrong, counts = [], {}
    with h5py.File(raw, "r") as fr, h5py.File(copy, "r") as fc:
        runs_raw, runs_copy = _runs(fr, site), _runs(fc, site)
        for run_id, run in runs_copy.items():
            comps = [c for c in run if isinstance(run[c], h5py.Dataset)]
            changed = filtered_channels(filters, comps)
            for comp in comps:
                raw_type = runs_raw[run_id][comp].dtype
                want = copy_type(raw_type) if comp in changed else raw_type
                got = run[comp].dtype
                key = f"{comp} {raw_type.name}->{got.name}"
                counts[key] = counts.get(key, 0) + 1
                if got != want:
                    wrong.append(f"{run_id}/{comp}: raw {raw_type.name}, copy {got.name}, want {want.name}")
    check(not wrong and bool(counts), f"{label}: stored types {sorted(counts)}; wrong {len(wrong)} {wrong[:3]}")


def samples_check(label: str, raw: Path, copy: Path, site: str, filters: list) -> None:
    """Check clause 7 for the first run of one copy: float32, and the float64 filter output cast to float32 to the bit."""
    with h5py.File(raw, "r") as fr, h5py.File(copy, "r") as fc:
        run_id, group_raw = next(iter(_runs(fr, site).items()))
        group_copy = _runs(fc, site)[run_id]
        arrays = {c: group_raw[c][()] for c in group_raw if isinstance(group_raw[c], h5py.Dataset)}
        want, _ = apply_filters_arrays(arrays, float(group_raw.attrs["sample_rate"]), filters, tag=site)
        bad = []
        for comp, w in want.items():
            got = group_copy[comp][()]
            if w.dtype != np.float64 or got.dtype != np.float32 or \
                    not np.array_equal(got.view(np.uint32), w.astype(np.float32).view(np.uint32)):
                bad.append(f"{comp} ({w.dtype.name} -> {got.dtype.name})")
    check(not bad, f"{label}: run {run_id}, every channel the float64 filter output cast to float32, bit for bit "
                   f"({len(want)} channels; not: {bad})")


# ------------------------------------------------------------------- cases


class Routes:
    """Records which writer `build_variant` called."""

    def __init__(self):
        self.calls: list[str] = []
        self.fast, self.slow = ingest._write_burst_variant, ingest._write_variant_mth5

    def __enter__(self):
        def fast(*args, **kwargs):
            self.calls.append("h5py")
            return self.fast(*args, **kwargs)

        def slow(*args, **kwargs):
            self.calls.append("mth5")
            return self.slow(*args, **kwargs)

        ingest._write_burst_variant, ingest._write_variant_mth5 = fast, slow
        return self

    def __exit__(self, *exc):
        ingest._write_burst_variant, ingest._write_variant_mth5 = self.fast, self.slow


def burst_case(label: str, filters: list, runs: list, station_record: bool = True, odd_run: int | None = None,
               donor_runs: list | None = None, folder_order: bool = False, dtypes: dict | None = None,
               samples: bool = False) -> None:
    """Clauses 1, 2 and 6 for a burst site: `build_variant` of XH against `present_route`; clause 7 when
    `samples`."""
    root = SCRATCH / label
    survey = make_survey(root, {"XH": filters})
    mth5 = survey.workspace / "mth5"
    raw = write_archive(mth5 / "XH.h5", "XH", runs, station_record=station_record, odd_run=odd_run,
                        folder_order=folder_order, dtypes=dtypes)
    if donor_runs is not None:
        write_archive(mth5 / "DH.h5", "DH", donor_runs)
    try:
        reference = present_route(survey, "XH", root / "present" / "XH.h5")
    except TypeError as exc:  # the sample rate check of from_runts in mt_timeseries 0.0.3, at 24 kHz
        reference = None
        print(f"NOTE {label}: the mth5 route raises on this stack ({type(exc).__name__}: {str(exc)[:90]}); "
              f"only the h5py route is checked")
    with Routes() as routes:
        built = build_variant(survey, "XH")
    check(routes.calls == ["h5py"], f"{label}: the burst site's copy is written by the h5py route ({routes.calls})")
    if reference is not None:
        compare(label, reference, built)
    else:
        with h5py.File(built, "r") as handle:
            group = handle[f"Experiment/Surveys/{SURVEY}/Stations/XH"]
            n_runs = sum(1 for k in group if k.startswith("sr"))
        check(n_runs == len(runs), f"{label}: the h5py route wrote {n_runs} of {len(runs)} runs")
    types_check(label, raw, built, "XH", filters)
    if samples:
        samples_check(label, raw, built, "XH", filters)


def direct_case(label: str, filters: list, site: str, runs: list, station_record: bool = True,
                odd_run: int | None = None, donor_runs: list | None = None, folder_order: bool = False,
                dtypes: dict | None = None, samples: bool = False) -> None:
    """Clauses 1, 2 and 6 for a site that is not a burst site: `_write_burst_variant` called directly against
    `present_route` and against `build_variant`, which keeps the mth5 route; clause 7 when `samples`."""
    root = SCRATCH / label
    survey = make_survey(root, {site: filters})
    mth5 = survey.workspace / "mth5"
    raw = write_archive(mth5 / f"{site}.h5", site, runs, station_record=station_record, odd_run=odd_run,
                        folder_order=folder_order, dtypes=dtypes)
    if donor_runs is not None:
        write_archive(mth5 / "DY.h5", "DY", donor_runs)
    reference = present_route(survey, site, root / "present" / f"{site}.h5")
    record = "; ".join(_variant_record(survey, site, raw, _recorded_calibration(raw)))
    head = f"{_VARIANT_HASH_PREFIX}{filters_hash(filters)}; {record}; {_FILTERS_PREFIX}"
    direct = root / "direct" / f"{site}.h5"
    direct.parent.mkdir(parents=True, exist_ok=True)
    ingest._write_burst_variant(survey, site, raw, direct, filters, head, 4, 4, time.perf_counter())
    compare(f"{label} (h5py writer called directly)", reference, direct)
    with Routes() as routes:
        built = build_variant(survey, site)
    check(routes.calls == ["mth5"], f"{label}: the copy of a site that is not a burst site is written by the mth5 "
                                    f"route ({routes.calls})")
    compare(f"{label} (mth5 writer of build_variant against the h5py writer)", built, direct)
    for writer, path in (("mth5 writer", built), ("h5py writer", direct)):
        types_check(f"{label} ({writer})", raw, path, site, filters)
        if samples:
            samples_check(f"{label} ({writer})", raw, path, site, filters)


def refusal_case() -> None:
    """Clause 3: a burst archive whose last run holds a short channel is refused at once.

    mth5's `to_runts` refuses such a run too (its channels' sample rates
    differ once put on one index), after writing every run before it; the
    build must refuse before writing anything, say why and what to do, and
    leave no copy and no ``.part`` file.
    """
    label = "short_channel"
    root = SCRATCH / label
    survey = make_survey(root, {"XH": NOTCH_LINES})
    write_archive(survey.workspace / "mth5" / "XH.h5", "XH", bursts(30, short_hy_run=30))
    error, routes = None, None
    started = time.perf_counter()
    try:
        with Routes() as routes:
            build_variant(survey, "XH")
    except Exception as exc:  # noqa: BLE001 - the outcome checked, whatever it is
        error = exc
    took = time.perf_counter() - started
    text = str(error) if error is not None else ""
    left = sorted(p.name for p in (survey.workspace / "mth5").glob("XH_f*"))
    check(isinstance(error, ValueError) and routes.calls == ["h5py"] and took < 5.0 and not left
          and text.startswith("XH: ") and "the channels of run sr24000_00030 differ in start, length or rate" in text
          and "ingest the burst site again" in text,
          f"{label}: refused in {took:.1f} s by {routes.calls} ({type(error).__name__}: {text[:160]}); "
          f"copies or .part files left {left}")


def big_case() -> None:
    """Clauses 4 and 5: 2000 runs under 60 s, every run filtered, progress lines; 30 runs: per-run lines."""
    label = "bursts_2000"
    root = SCRATCH / label
    survey = make_survey(root, {"XH": NOTCH_50})
    raw = survey.workspace / "mth5" / "XH.h5"
    write_archive(raw, "XH", bursts(1, seed=11))
    clone_runs(raw, "XH", 2000)
    seen = []
    sink = logger.add(lambda m: seen.append(m.record["message"]), level="INFO",
                      filter=lambda r: r["name"].startswith("mt_workbench"))
    try:
        started = time.perf_counter()
        built = build_variant(survey, "XH")
        took = time.perf_counter() - started
    finally:
        logger.remove(sink)
    with h5py.File(raw, "r") as fr, h5py.File(built, "r") as fb:
        g_raw = fr[f"Experiment/Surveys/{SURVEY}/Stations/XH"]
        g_out = fb[f"Experiment/Surveys/{SURVEY}/Stations/XH"]
        ids = [k for k in g_out if k.startswith("sr")]
        bad = 0
        for run_id in ids[::97] + [ids[-1]]:
            arrays = {c: g_raw[run_id][c][()] for c in ("ex", "ey", "hx", "hy")}
            want, _ = apply_filters_arrays(arrays, FS, NOTCH_50, tag="XH")
            bad += sum(g_out[run_id][c].dtype != np.float32
                       or not np.array_equal(g_out[run_id][c][()], want[c].astype(np.float32)) for c in arrays)
    size, raw_size = built.stat().st_size / 1e6, raw.stat().st_size / 1e6
    check(took < 60.0 and len(ids) == 2000 and bad == 0,
          f"{label}: copy of 2000 runs in {took:.1f} s, {len(ids)} runs, {bad} sampled channels not the filtered "
          f"raw samples cast to float32")
    check(abs(size / raw_size - 1.0) <= 0.02,
          f"{label}: the copy is {size:.1f} MB, its raw archive {raw_size:.1f} MB ({100 * (size / raw_size - 1):+.1f} "
          f"%; within 2 % wanted)")
    per_run = [m for m in seen if "variant run" in m]
    progress = [m for m in seen if "filtered copy, run" in m]
    seconds = [float(m.rsplit(", ", 1)[1].rstrip(" s")) for m in progress]
    gaps = np.diff(seconds[:-1]) if len(seconds) > 2 else np.array([])
    check(not per_run and progress and progress[-1].startswith("XH: filtered copy, run 2000 of 2000")
          and bool(np.all(gaps >= 10.0 - 1.0)),
          f"{label}: progress lines {progress}, per-run lines {len(per_run)}")
    applied = [m for m in seen if m.startswith("XH: applied ")]
    check(len(applied) == len(NOTCH_50) and applied[0].startswith("XH: applied notch"),
          f"{label}: {len(applied)} 'applied' line(s) for {len(NOTCH_50)} filter(s) ({applied[:2]})")

    root = SCRATCH / "bursts_30_log"
    survey = make_survey(root, {"XH": NOTCH_LINES})
    write_archive(survey.workspace / "mth5" / "XH.h5", "XH", bursts(30, seed=12))
    seen.clear()
    sink = logger.add(lambda m: seen.append(m.record["message"]), level="INFO",
                      filter=lambda r: r["name"].startswith("mt_workbench"))
    try:
        build_variant(survey, "XH")
    finally:
        logger.remove(sink)
    per_run = [m for m in seen if "variant run" in m]
    progress = [m for m in seen if "filtered copy, run" in m]
    applied = [m for m in seen if m.startswith("XH: applied ")]
    check(len(per_run) == 30 and not progress and len(applied) == 30 * len(NOTCH_LINES),
          f"30 runs: {len(per_run)} per-run lines, {len(progress)} progress lines, {len(applied)} 'applied' lines")


def clone_runs(path: Path, site: str, total: int) -> None:
    """Grow a one-run burst archive to `total` runs with h5py, 30 s apart, and record them in the station."""
    with h5py.File(path, "r+") as handle:
        group = handle[f"Experiment/Surveys/{SURVEY}/Stations/{site}"]
        first = next(k for k in group if k.startswith("sr"))
        t0 = pd.Timestamp(group[first].attrs["time_period.start"])
        span = pd.Timestamp(group[first].attrs["time_period.end"]) - t0
        ids = [first]
        for k in range(1, total):
            run_id = f"sr{int(FS)}_{k + 1:05d}"
            group.copy(group[first], run_id)
            start = t0 + pd.Timedelta(seconds=30 * k)
            for obj in [group[run_id]] + [group[run_id][c] for c in group[run_id]]:
                obj.attrs["time_period.start"] = start.isoformat()
                obj.attrs["time_period.end"] = (start + span).isoformat()
            group[run_id].attrs["id"] = run_id
            ids.append(run_id)
        group.attrs["run_list"] = str(ids).replace("'", '"')
        group.attrs["time_period.end"] = (t0 + pd.Timedelta(seconds=30 * (total - 1)) + span).isoformat()


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    logger.remove()
    logger.add(sys.stderr, level="WARNING", filter=lambda r: r["name"].startswith("mt_workbench"))
    burst_case("bursts_30_notch", NOTCH_LINES, bursts(30), samples=True)
    burst_case("bursts_8_mixed_types", NOTCH_MIXED, bursts(8, seed=15), dtypes=MIXED)
    for kind in ("notch_hx", "hp", "mains"):
        burst_case(f"bursts_8_{kind}", CASES[kind], bursts(8, seed=6))
    burst_case("bursts_8_replace", CASES["replace"], bursts(8, seed=7), donor_runs=bursts(8, seed=8))
    burst_case("bursts_12_no_station_record", NOTCH_LINES, bursts(12, seed=9), station_record=False)
    burst_case("bursts_12_odd_chain", NOTCH_LINES, bursts(12, seed=10), odd_run=3)
    burst_case("bursts_8_folder_order", NOTCH_LINES, bursts(8, seed=14), folder_order=True)
    # the same shapes at 2000 Hz on a site that is not a burst site, which the mth5 route reads on every stack
    slow = {"fs": 2000.0, "n": 4000}
    direct_case("y_30_notch", NOTCH_LINES, "Y", bursts(30, **slow))
    for kind in ("notch_hx", "hp", "mains"):
        direct_case(f"y_8_{kind}", CASES[kind], "Y", bursts(8, seed=6, **slow))
    replace_dy = [{"replace": {"hx": "DY"}}] + CASES["replace"][1:]
    direct_case("y_8_replace", replace_dy, "Y", bursts(8, seed=7, **slow), donor_runs=bursts(8, seed=8, **slow))
    direct_case("y_12_no_station_record", NOTCH_LINES, "Y", bursts(12, seed=9, **slow), station_record=False)
    direct_case("y_12_odd_chain", NOTCH_LINES, "Y", bursts(12, seed=10, **slow), odd_run=3)
    direct_case("y_8_folder_order", NOTCH_LINES, "Y", bursts(8, seed=14, **slow), folder_order=True)
    direct_case("y_8_mixed_types", NOTCH_MIXED, "Y", bursts(8, seed=15, **slow), dtypes=MIXED)
    for kind in ("notch", "hp"):
        direct_case(f"continuous_1_{kind}", CASES[kind], "C1", continuous(1), samples=kind == "notch")
        direct_case(f"continuous_3_gaps_{kind}", CASES[kind], "C3", continuous(3))
    refusal_case()
    big_case()
    print()
    print(f"{len(FAILED)} failure(s)" if FAILED else "all checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
