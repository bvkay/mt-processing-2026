# -*- coding: utf-8 -*-
"""
Unit test for the GPS week rollover key of survey.yaml (`gps_week_rollover`)

Every Earth Data PR6-24 of AusLAMP Queensland 2025-26 names its files 1024
weeks (7168 days, 619,315,200 s) behind UTC. A synthetic EDL site Q01 is
written as two back-to-back one-hour files at 10 Hz named 2006-03-15 00:00
and 01:00 (one run of 72,000 samples per channel), and ingested with no key,
with the key 0, with the key 1 under `defaults:`, and with the key 1 and its
own `clock_offset_s: -1.0`. The archives are read back with h5py and mth5.
A three-hour site Q03 is ingested with the key and a UTC window over two of
its hours. The key's checks in `Survey.site`, the declination epoch of
scripts/declination.py, the warnings of scripts/check_survey.py (the GPS
leap seconds of the sites' .gps day files) and `new_survey.py
--gps-week-rollover` are tested on folders and survey files written here,
and two EDL sites with `h_from` are ingested under the key (the fixture of
tests/ingest_h_from_edl_unit.py). survey.yaml's `start` and `end` are UTC,
for a keyed site too.

The independent observables: the file names the test writes (2006-03-15
00:00:00 UTC; plus 1024 weeks is 2025-10-29 00:00:00 UTC by the calendar),
the samples of the archive built without the key, and the GPS-UTC leap
seconds of IERS Bulletin C (14 in 2006, 17 in 2016, 18 since 2017).

Usage:
    python tests/gps_week_rollover_unit.py

:license: MIT

This test fails if:
  - R1: with the key 1, the run start, every channel's start and end, the
    station's start or the time axis mth5 reads back for ex and hx is not
    the file name's time plus exactly 7168 days (2025-10-29T00:00:00Z at the
    first sample), any channel's samples differ from the no-key archive's,
    or the run comment, a channel comment or the station's provenance lacks
    the line "gps_week_rollover: 1024 weeks (619315200 s) added to every
    recorded time stamp at ingest (GPS week rollover of the logger), the
    samples as recorded";
  - R2: the archive with the key 0 differs from the no-key archive in any
    dataset's bytes or attribute (write times and object references left
    out), its run does not start at the file name's time, or it carries the
    line;
  - R3: with `clock_offset_s: -1.0` and the key 1 the run does not start at
    the file name's time plus 7168 days minus 1 s, or the run comment lacks
    either line;
  - R4: `Survey.site` accepts `gps_week_rollover` 2, -1, "yes", True, 1.0 or
    None (in the site's entry or in `defaults:`) or refuses with a message
    that does not name the site; the key in `defaults:` does not reach every
    site, a site entry of 0 does not override a default of 1, a derived or
    observatory site takes the default's 1 or may set its own, a burst site
    does not take its recorded site's value or may set its own, or the
    burst ingest accepts the value; or, with the key 1, a UTC `start`/`end`
    (2025) inside a 2025 `record_window` is refused, or the 2006 stamps are
    accepted there;
  - R5: `archive_gps_week_rollover` does not return 1 for the key-1
    archives (raw and filtered variant) and 0 for the key-0 one, or
    `archive_clock_offset` returns anything but the clock offset alone
    (0.0 and -1.0);
  - R6: the declination epoch of a site keyed 1 (its own or from
    `defaults:`) whose UTC `start`/`end` run 2025-10-29 to 2025-11-28 is not
    the decimal year of 2025-11-13 (within 0.001): a second rollover added
    (2045) fails it; or the same entry with the key 0 gives another epoch;
  - R7: check_survey.py does not print "WARN gps_week_rollover_unset" for
    G06 (a .gps with 18 leap seconds at a 2006 stamp, the key 0), naming the
    stamped date 2006-03-15 and both counts (18, and the 14 in force), or
    does not print "WARN gps_week_rollover_contradicted" for G16K (17 leap
    seconds at a 2016 stamp, the key 1: 2035 expects 18), or prints any
    rollover warning for G06K (G06's files, the key 1), G16 (the key 0),
    Z06 (a 2006 .gps reporting 00 only, the key 0) or D16 (G16 plus a first
    day file stamped 2003-01-01 by an unset logger clock, its sentence
    dated 2016 with 17); or the start and end in
    G06's warning are not its own plus 7168 days, or setting the key and
    those (scripts/survey_set.py, as the warning says) does not clear it;
  - R8: with the key 1 on both sites, the `h_from` ingest is refused, or
    the borrowing site's runs differ from the key-0 build in number, in any
    sample or in a start other than 7168 days later;
  - R9: Q03 (three one-hour files stamped 2006-03-15 00:00 to 02:00) keyed
    1 and ingested with the UTC window 2025-10-29 00:00 to 02:00 does not
    hold exactly those two hours (run start 2025-10-29T00:00:00Z, 72,000
    samples per channel, the third file left out), or the same window with
    the key 0 selects any file;
  - R10: new_survey.py --gps-week-rollover 1 on a two-site EDL tree stamped
    2006 does not write `gps_week_rollover: 1` under `defaults:`, or writes a
    site's start or end other than its stamps plus 7168 days, or a
    declination epoch outside 2025 (positions from a site table); or
    without the option it writes the key, or start and end other than the
    stamps; or a re-run on the keyed file does not add a new folder's site
    at its stamps plus 7168 days (the file's own key) or does not name a
    given --gps-week-rollover 0 as ignored.

Mutation: with `_shift_clock` handed the site with its rollover set to 0,
R1's time checks must fail, which shows they can.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import re
import shutil
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(REPO / "scripts"))

import mt_workbench.ingest as ingest  # noqa: E402
from mt_workbench.ingest import archive_clock_offset, build_variant, ingest_site  # noqa: E402
from mt_workbench.survey import Survey  # noqa: E402
from _scratch import scratch_dir  # noqa: E402

SCRATCH = scratch_dir("gps_week_rollover_unit")
ROLLOVER_S = 1024 * 7 * 86400  # 619,315,200 s, written here and not taken from the module under test
NAME_TIME = pd.Timestamp("2006-03-15T00:00:00Z")  # the first file's name, 060315000000
CORRECTED = pd.Timestamp("2025-10-29T00:00:00Z")  # 2006-03-15 plus 1024 weeks, by the calendar
STAMPS = ("060315000000", "060315010000")  # two back-to-back hours
N = 36000  # samples per file at 10 Hz
RUN = "sr10_0001"
COMPS = ("ex", "ey", "hx", "hy", "hz")
NOTE = ("gps_week_rollover: 1024 weeks (619315200 s) added to every recorded time stamp at ingest (GPS week "
        "rollover of the logger), the samples as recorded")
DEFAULTS = {"dipole_length_ex": 50.0, "dipole_length_ey": 50.0, "sensor_type": "bartington"}
NOTCH = [{"notch": {"f0": 1.0, "harmonics": 1, "q": 30.0, "passes": 1}}]
# attributes that carry the wall-clock time of the write, the only ones two builds may differ in
WRITE_TIME_ATTRS = {"file.access.time"}


def write_site(root: Path, name: str = "Q01", stamps: tuple = STAMPS) -> None:
    """Write the EDL site `name` under `root`/raw: one hour at 10 Hz in each file of `stamps`."""
    site = root / "raw" / name
    shutil.rmtree(site, ignore_errors=True)
    (site / "config").mkdir(parents=True)
    (site / "config" / "recorder.ini").write_text(
        "[recorder]\n" + "".join(f"channel_{n}_samplerate=10\n" for n in range(5)), encoding="utf-8")
    rng = np.random.default_rng(2006)
    levels = {"EX": (175_000, 2_000), "EY": (-228_000, 2_000), "BX": (3_600_000, 8_000), "BY": (660_000, 8_000),
              "BZ": (-5_000_000, 8_000)}
    for stamp in stamps:
        for suffix, (level, spread) in levels.items():
            values = level + np.round(rng.normal(0.0, spread, N)).astype(np.int64)
            np.savetxt(site / f"{name}_{stamp}.{suffix}", values, fmt="%d")


def survey(root: Path, own: dict | None = None, defaults: dict | None = None, extra: dict | None = None,
           filters: dict | None = None) -> Survey:
    """Build the survey of Q01 over `root`, with its own entry, more defaults and more sites."""
    sites = {"Q01": dict(own or {}), **(extra or {})}
    config = {"name": "t", "instrument": "edl", "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {**DEFAULTS, **(defaults or {})}, "sites": sites}
    built = Survey(config, root)
    built._filters.update(filters or {})
    return built


def build(root: Path, tag: str, own: dict | None = None, defaults: dict | None = None) -> Path:
    """Ingest Q01 into <root>/work/<tag>.h5."""
    return ingest_site(survey(root, own, defaults), "Q01", out_path=root / "work" / f"{tag}.h5", overwrite=True)


def ns(text) -> int:
    """Return an ISO time (or Timestamp) as integer nanoseconds since the epoch, UTC."""
    t = pd.Timestamp(text.decode() if isinstance(text, bytes) else str(text))
    return (t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).value


def text(value) -> str:
    """Return an HDF5 attribute as text."""
    return value.decode() if isinstance(value, bytes) else str(value if value is not None else "")


def read(path: Path) -> dict:
    """Read the run's and station's periods and comments and each channel's samples, period and comment."""
    with h5py.File(path, "r") as f:
        st = f["Experiment/Surveys/t/Stations/Q01"]
        run = st[RUN]
        out = {"station_start": ns(st.attrs["time_period.start"]),
               "provenance": text(st.attrs.get("provenance.comments")),
               "run_start": ns(run.attrs["time_period.start"]), "run_end": ns(run.attrs["time_period.end"]),
               "run_comment": text(run.attrs.get("comments")),
               "runs": sorted(k for k in st if isinstance(st[k], h5py.Group) and st[k].attrs.get("mth5_type") == "Run")}
        for comp in COMPS:
            ch = run[comp]
            out[comp] = {"samples": ch[()], "start": ns(ch.attrs["time_period.start"]),
                         "end": ns(ch.attrs["time_period.end"]), "comment": text(ch.attrs.get("comments"))}
    return out


def time_axis(path: Path, comp: str) -> np.ndarray:
    """Return the time axis mth5 reads back for one channel, as int64 ns."""
    from mth5.mth5 import MTH5

    m = MTH5()
    m.open_mth5(path, mode="r")
    try:
        ch = m.get_station("Q01", survey="t").get_run(RUN).get_channel(comp)
        return ch.to_channel_ts().data_array.coords["time"].values.astype("datetime64[ns]").astype("int64")
    finally:
        m.close_mth5()


def file_differences(a_path: Path, b_path: Path) -> list[str]:
    """Return every dataset whose bytes differ and every attribute that differs, write times left out."""
    out = []
    with h5py.File(a_path, "r") as a, h5py.File(b_path, "r") as b:
        names_a, names_b = [], []
        a.visit(names_a.append)
        b.visit(names_b.append)
        if sorted(names_a) != sorted(names_b):
            out.append(f"objects only in one: {sorted(set(names_a) ^ set(names_b))}")
        for name in [""] + sorted(set(names_a) & set(names_b)):
            obj_a, obj_b = (a[name], b[name]) if name else (a, b)
            if isinstance(obj_a, h5py.Dataset):
                x, y = obj_a[()], obj_b[()]
                fields = [f for f in (x.dtype.names or ()) if not f.endswith("reference")]
                if obj_a.dtype != obj_b.dtype:
                    out.append(f"{name}: dtype {obj_a.dtype} vs {obj_b.dtype}")
                elif fields:
                    out += [f"{name} {f}: bytes differ" for f in fields if x[f].tobytes() != y[f].tobytes()]
                elif x.tobytes() != y.tobytes():
                    out.append(f"{name}: bytes differ")
            for key in sorted((set(obj_a.attrs) | set(obj_b.attrs)) - WRITE_TIME_ATTRS):
                x, y = obj_a.attrs.get(key), obj_b.attrs.get(key)
                if isinstance(x, h5py.Reference) or isinstance(y, h5py.Reference):
                    continue
                if not np.array_equal(np.asarray(x), np.asarray(y)):
                    out.append(f"{name or '/'} attr {key}: {x!r} vs {y!r}")
    return out


def shift_problems(plain: Path, moved: Path, shift_ns: int) -> list[str]:
    """Return how `moved` differs from `plain` beyond every time moving by `shift_ns`; empty when right."""
    a, b = read(plain), read(moved)
    problems = []
    for key in ("station_start", "run_start", "run_end"):
        if b[key] - a[key] != shift_ns:
            problems.append(f"{key} moved by {(b[key] - a[key]) / 1e9} s")
    for comp in COMPS:
        for edge in ("start", "end"):
            if b[comp][edge] - a[comp][edge] != shift_ns:
                problems.append(f"{comp} {edge} moved by {(b[comp][edge] - a[comp][edge]) / 1e9} s")
        if not np.array_equal(a[comp]["samples"], b[comp]["samples"]):
            problems.append(f"{comp} samples differ")
    for comp in ("ex", "hx"):
        ta, tb = time_axis(plain, comp), time_axis(moved, comp)
        if ta.size != tb.size or not np.all(tb - ta == shift_ns):
            problems.append(f"{comp} time axis: {ta[0]} -> {tb[0]} ({ta.size} vs {tb.size} samples)")
    return problems


def ensure_plain() -> tuple[Path, Path]:
    """Write the fixture once and build the no-key archive; return (root, archive)."""
    root = SCRATCH / "edl"
    plain = root / "work" / "plain.h5"
    if not plain.exists():
        write_site(root)
        build(root, "plain")
    return root, plain


def test_key_one() -> None:
    """R1: the key 1 moves every time by 7168 days, keeps the samples and writes the line."""
    root, plain = ensure_plain()
    a = read(plain)
    assert a["runs"] == [RUN], a["runs"]
    assert a["run_start"] == NAME_TIME.value, (pd.Timestamp(a["run_start"]), NAME_TIME)
    moved = build(root, "key1", defaults={"gps_week_rollover": 1})
    b = read(moved)
    assert b["run_start"] == NAME_TIME.value + ROLLOVER_S * 10**9 == CORRECTED.value, pd.Timestamp(b["run_start"])
    assert (CORRECTED - NAME_TIME) == pd.Timedelta(days=7168)
    problems = shift_problems(plain, moved, ROLLOVER_S * 10**9)
    assert not problems, problems
    assert NOTE in b["run_comment"].split("; "), b["run_comment"]
    assert NOTE in b["provenance"].split("; "), b["provenance"]
    for comp in COMPS:
        assert NOTE in b[comp]["comment"].split("; "), (comp, b[comp]["comment"])
    assert "clock_offset_s" not in b["run_comment"], b["run_comment"]

    # the mutation: the rollover dropped on its way into _shift_clock
    real = ingest._shift_clock

    def dropped(run, site):
        return real(run, dataclasses.replace(site, gps_week_rollover=0)) or NOTE

    ingest._shift_clock = dropped
    try:
        mutant = build(root, "mutant", defaults={"gps_week_rollover": 1})
    finally:
        ingest._shift_clock = real
    caught = shift_problems(plain, mutant, ROLLOVER_S * 10**9)
    assert len(caught) == 3 + 2 * len(COMPS) + 2, caught  # every time the check looks at, and no sample
    print(f"  key 1: run starts {pd.Timestamp(b['run_start'])} (file name {NAME_TIME}, + 7168 d); station, run, "
          f"{len(COMPS)} channel periods and the ex, hx axes ({len(time_axis(moved, 'hx'))} samples) moved by "
          f"exactly {ROLLOVER_S} s; samples identical; the line in the run, channel and station comments; "
          f"mutation (rollover dropped): {len(caught)} problems, e.g. {caught[0]!r}")


def test_key_zero() -> None:
    """R2: the key 0 writes the archive the missing key writes."""
    root, plain = ensure_plain()
    zero = build(root, "key0", own={"gps_week_rollover": 0})
    differ = file_differences(plain, zero)
    assert not differ, differ
    got = read(zero)
    assert got["run_start"] == NAME_TIME.value, pd.Timestamp(got["run_start"])
    assert "gps_week_rollover" not in got["run_comment"] + got["provenance"], got["run_comment"]
    moved = root / "work" / "key1.h5"
    if not moved.exists():
        build(root, "key1", defaults={"gps_week_rollover": 1})
    caught = file_differences(plain, moved)
    assert caught, "the comparison does not tell the key-1 archive from the no-key one"
    print(f"  key 0: every dataset and attribute as without the key; run starts {pd.Timestamp(got['run_start'])}; "
          f"the same comparison finds {len(caught)} differences at key 1")


def test_with_clock_offset() -> None:
    """R3: `clock_offset_s: -1.0` and the key 1 add up."""
    root, plain = ensure_plain()
    both = build(root, "both", own={"clock_offset_s": -1.0}, defaults={"gps_week_rollover": 1})
    got = read(both)
    want = NAME_TIME + pd.Timedelta(days=7168) - pd.Timedelta(seconds=1)
    assert got["run_start"] == want.value, (pd.Timestamp(got["run_start"]), want)
    problems = shift_problems(plain, both, ROLLOVER_S * 10**9 - 10**9)
    assert not problems, problems
    pieces = got["run_comment"].split("; ")
    assert NOTE in pieces and any(p.startswith("clock_offset_s: -1.0 s added") for p in pieces), pieces
    print(f"  clock_offset_s -1.0 and key 1: run starts {pd.Timestamp(got['run_start'])} (+ 7168 d - 1 s); "
          f"both lines in the run comment")


def test_survey_site() -> None:
    """R4: the values refused, the default reaching every site, the overrides and the window check."""
    root = SCRATCH / "edl"
    refused = {}
    for value in (2, -1, "yes", True, 1.0, None):
        for where in ("entry", "defaults"):
            config = survey(root, own={"gps_week_rollover": value} if where == "entry" else {},
                            defaults={"gps_week_rollover": value} if where == "defaults" else {})
            try:
                config.site("Q01")
            except ValueError as exc:
                assert "Q01" in str(exc) and "gps_week_rollover" in str(exc), exc
                refused[(value, where)] = str(exc)
                continue
            raise AssertionError(f"gps_week_rollover {value!r} accepted in the {where}")
    sites = {"Q02": {}, "Q03": {"gps_week_rollover": 0}, "Q01L": {"derived_from": "Q01", "sample_rate": 1.0},
             "OBS": {"instrument": "intermagnet", "channels": ["hx", "hy", "hz"]},
             "Q01H": {"bursts_of": "Q01", "sample_rate": 24000}}
    config = survey(root, defaults={"gps_week_rollover": 1}, extra=sites)
    got = {name: config.site(name).gps_week_rollover for name in ("Q01", "Q02", "Q03", "Q01L", "OBS", "Q01H")}
    assert got == {"Q01": 1, "Q02": 1, "Q03": 0, "Q01L": 0, "OBS": 0, "Q01H": 1}, got
    assert all(isinstance(v, int) for v in got.values()), got
    try:  # the burst ingest refuses it before it opens anything
        ingest._ingest_bursts(config, config.site("Q01H"), root / "raw" / "Q01", None, None, root / "work" / "H.h5")
    except ValueError as exc:
        assert "gps_week_rollover" in str(exc) and not (root / "work" / "H.h5").exists(), exc
    else:
        raise AssertionError("the burst ingest accepted gps_week_rollover 1")
    own_refused = []
    for name, entry in (("Q01L", {"derived_from": "Q01", "sample_rate": 1.0, "gps_week_rollover": 1}),
                        ("OBS", {"instrument": "intermagnet", "gps_week_rollover": 1}),
                        ("Q01H", {"bursts_of": "Q01", "sample_rate": 24000, "gps_week_rollover": 1})):
        try:
            survey(root, extra={name: entry}).site(name)
        except ValueError as exc:
            assert name in str(exc) and "gps_week_rollover" in str(exc), exc
            own_refused.append(name)
            continue
        raise AssertionError(f"{name} accepted its own gps_week_rollover")
    window = ["2025-10-28T00:00:00Z", "2025-10-30T00:00:00Z"]
    utc = {"start": "2025-10-29T00:00:00Z", "end": "2025-10-29T01:59:59.9Z", "record_window": window}
    assert survey(root, own=utc, defaults={"gps_week_rollover": 1}).site("Q01").record_window == window
    stamps = {"start": "2006-03-15T00:00:00Z", "end": "2006-03-15T01:59:59.9Z", "record_window": window}
    try:
        survey(root, own=stamps, defaults={"gps_week_rollover": 1}).site("Q01")
    except ValueError as exc:
        assert "record_window" in str(exc), exc
    else:
        raise AssertionError("the 2006 stamps accepted as start and end inside a 2025 record_window")
    print(f"  refused: 2, -1, 'yes', True, 1.0, None in the entry and in defaults: ({len(refused)} cases, e.g. "
          f"{refused[(2, 'entry')][:70]!r}); defaults 1 reaches Q01 and Q02, Q03's 0 wins, the derived and "
          f"observatory sites keep 0, the burst site takes 1 and its ingest refuses it; own key refused on "
          f"{', '.join(own_refused)}; key 1: a UTC (2025) start inside a 2025 record_window accepted, the 2006 "
          f"stamps refused")


def test_read_back() -> None:
    """R5: `archive_gps_week_rollover` and `archive_clock_offset` read their own lines back."""
    from mt_workbench.ingest import archive_gps_week_rollover

    root, plain = ensure_plain()
    paths = {name: root / "work" / f"{name}.h5" for name in ("key0", "key1", "both")}
    if not paths["key0"].exists():
        build(root, "key0", own={"gps_week_rollover": 0})
    if not paths["key1"].exists():
        build(root, "key1", defaults={"gps_week_rollover": 1})
    if not paths["both"].exists():
        build(root, "both", own={"clock_offset_s": -1.0}, defaults={"gps_week_rollover": 1})
    got = {name: (archive_gps_week_rollover(p, "Q01"), archive_clock_offset(p, "Q01")) for name, p in paths.items()}
    assert got == {"key0": (0, 0.0), "key1": (1, 0.0), "both": (1, -1.0)}, got
    filtered = survey(root, defaults={"gps_week_rollover": 1}, filters={"Q01": NOTCH})
    raw = ingest_site(filtered, "Q01", overwrite=True)
    variant = build_variant(filtered, "Q01")
    assert archive_gps_week_rollover(variant, "Q01") == 1, variant
    assert np.array_equal(time_axis(raw, "hx"), time_axis(variant, "hx")), "the variant's axis is not the raw one's"
    print(f"  read back (rollover, clock offset): {got}; the filtered variant {variant.name} keeps 1 and the axis")


def test_declination_epoch() -> None:
    """R6: scripts/declination.py takes its epoch from the UTC start and end, the rollover not added again."""
    import declination

    def decimal(t: pd.Timestamp) -> float:
        start = pd.Timestamp(year=t.year, month=1, day=1, tz="UTC")
        end = pd.Timestamp(year=t.year + 1, month=1, day=1, tz="UTC")
        return t.year + (t - start) / (end - start)

    entry = {"start": "2025-10-29T00:00:00Z", "end": "2025-11-28T00:00:00Z", "latitude": -20.0, "longitude": 140.0}
    want = decimal(pd.Timestamp("2025-11-13T00:00:00Z"))  # the midpoint, UTC
    own = declination.site_epoch({**entry, "gps_week_rollover": 1})
    assert abs(own - want) < 1e-3, (own, want)
    config = {"defaults": {"gps_week_rollover": 1},
              "sites": {"Q01": dict(entry), "Q02": {**entry, "gps_week_rollover": 0}}}
    merged = declination.merged_entries(config)
    epochs = {site: declination.site_epoch(e) for site, e in merged.items()}
    assert abs(epochs["Q01"] - want) < 1e-3 and abs(epochs["Q02"] - want) < 1e-3, epochs
    filled = declination.fill(merged["Q01"])
    assert filled["declination_epoch"] == round(want, 2), filled
    print(f"  epoch of a keyed site from UTC 2025-10-29 .. 2025-11-28: {own:.3f} (2025-11-13 is {want:.3f}); from "
          f"defaults: {epochs['Q01']:.3f}; the key 0: {epochs['Q02']:.3f}; fill writes declination_epoch "
          f"{filled['declination_epoch']}")


def write_gps_site(root: Path, name: str, stamp: str, leap: str) -> None:
    """Write a small EDL site: two seconds of the five channel files and one .gps day file with leap `leap`."""
    site = root / "raw" / name
    shutil.rmtree(site, ignore_errors=True)
    day = site / "074"
    (site / "config").mkdir(parents=True)
    day.mkdir()
    (site / "config" / "recorder.ini").write_text(
        "[recorder]\n" + "".join(f"channel_{n}_samplerate=10\n" for n in range(5)), encoding="utf-8")
    for suffix in ("EX", "EY", "BX", "BY", "BZ"):
        np.savetxt(day / f"{name}_{stamp}.{suffix}", np.arange(20), fmt="%d")
    when = pd.Timestamp(f"20{stamp[:2]}-{stamp[2:4]}-{stamp[4:6]}T00:00:00Z")
    lines = []
    for k, hour in enumerate((0, 6, 12)):  # TAIP: >RTM hhmmss + ms, DDMMYYYY, GPS-UTC seconds, fix, satellites
        lines.append(f">RTM{hour:02d}0000{188 + k:03d}{when:%d%m%Y}{leap}107100000;*66<")
    (day / f"{name}_{stamp}.gps").write_text(">RAL21077+00232+00002;*42<\n" + "\n".join(lines) + "\n",
                                             encoding="ascii")


def test_check_survey() -> None:
    """R7: check_survey.py sets the GPS receiver's leap seconds against the date the key gives the record."""
    import check_survey
    import survey_set

    root = SCRATCH / "check"
    shutil.rmtree(root, ignore_errors=True)
    for name, stamp, leap in (("G06", "060315000000", "18"), ("G06K", "060315000000", "18"),
                              ("G16", "160315000000", "17"), ("G16K", "160315000000", "17"),
                              ("Z06", "060315000000", "00")):
        write_gps_site(root, name, stamp, leap)
    # D16: a 2016 record whose first day file was stamped by a logger clock not yet set (2003-01-01), its
    # sentences reading the receiver's 2016 date (as Grampians 2016's GRA03)
    write_gps_site(root, "D16", "160315000000", "17")
    (root / "raw" / "D16" / "001").mkdir()
    (root / "raw" / "D16" / "001" / "D16_030101000000.gps").write_text(
        ">RTM0510372381503201617106100000;*66<\n", encoding="ascii")
    place = "    latitude: -20.0\n    longitude: 140.0\n    declination: 6.5\n"
    entries = {"G06": ("2006-03-15T00:00:00Z", "2006-03-15T00:00:01.900000Z", 0),
               "G06K": ("2025-10-29T00:00:00Z", "2025-10-29T00:00:01.900000Z", 1),
               "G16": ("2016-03-15T00:00:00Z", "2016-03-15T00:00:01.900000Z", 0),
               "G16K": ("2035-10-30T00:00:00Z", "2035-10-30T00:00:01.900000Z", 1),
               "Z06": ("2006-03-15T00:00:00Z", "2006-03-15T00:00:01.900000Z", 0),
               "D16": ("2016-03-15T00:00:00Z", "2016-03-15T00:00:01.900000Z", 0)}
    body = (f"name: t\ninstrument: edl\ndata_root: {(root / 'raw').as_posix()}\n"
            f"workspace: {(root / 'work').as_posix()}\n"
            "defaults:\n  dipole_length_ex: 50.0\n  dipole_length_ey: 50.0\nsites:\n" +
            "".join(f"  {name}:\n    start: '{a}'\n    end: '{b}'\n    gps_week_rollover: {k}\n" + place
                    for name, (a, b, k) in entries.items()))
    yaml_path = root / "survey.yaml"
    yaml_path.write_text(body, encoding="utf-8")

    def run() -> list[str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            check_survey.main([str(yaml_path), "--all"])
        return [x for x in out.getvalue().splitlines() if "gps_week_rollover" in x.split(":")[0]]

    lines = run()
    named = sorted(x.split(":")[0] + ":" + x.split(":")[1] for x in lines)
    assert named == ["WARN gps_week_rollover_contradicted: G16K", "WARN gps_week_rollover_unset: G06"], lines
    unset = next(x for x in lines if "_unset: G06" in x)
    for words in ("reports 18 leap seconds", "stamped 2006-03-15", "when 14 were in force"):
        assert words in unset, (words, unset)
    contradicted = next(x for x in lines if "_contradicted: G16K" in x)
    assert "to 2035-10-30, when 18 leap seconds" in contradicted and "reports 17" in contradicted, contradicted
    # the warning's own start and end for G06: its stamps plus 7168 days; set them with the key, and it clears
    moved = re.search(r"G06 start=(\S+) end=(\S+?)\)", unset)
    assert moved, unset
    assert pd.Timestamp(moved.group(1)) == pd.Timestamp("2025-10-29T00:00:00Z"), moved.group(1)
    assert pd.Timestamp(moved.group(2)) - pd.Timestamp(entries["G06"][1]) == pd.Timedelta(days=7168), moved.group(2)
    with contextlib.redirect_stdout(io.StringIO()):
        status = survey_set.main([str(yaml_path), "G06", "gps_week_rollover=1", f"start={moved.group(1)}",
                                  f"end={moved.group(2)}"])
    entry = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))["sites"]["G06"]
    assert status == 0 and entry["gps_week_rollover"] == 1 and isinstance(entry["gps_week_rollover"], int), entry
    after = run()
    assert [x.split(":")[1].strip() for x in after] == ["G16K"], after
    print(f"  {unset[:200]!r}...; {contradicted[:120]!r}...; G06K (key 1), G16 (2016, 17, key 0), Z06 (00 only) "
          f"and D16 (a first file on an unset 2003 clock) not named; the warning's start and end are G06's plus 7168 days, and survey_set.py with them and the "
          f"key clears it")


def test_h_from() -> None:
    """R8: two EDL sites with `h_from`, both keyed 1, give the key-0 build's runs 7168 days later."""
    import ingest_h_from_edl_unit as hfe

    root = SCRATCH / "h_from"
    hfe.write(root, "A", hfe.A_FILES, seed=1, field=False)
    hfe.write(root, "B", hfe.B_FILES, seed=2, field=True)
    built = {}
    for key in (0, 1):
        config = hfe.survey(root)
        config._defaults["gps_week_rollover"] = key
        built[key] = hfe.runs_of(ingest_site(config, "A", out_path=root / "work" / f"A{key}.h5", overwrite=True),
                                 "A")
    a, b = built[0], built[1]
    assert len(a) == len(b) >= 2, (len(a), len(b))
    for ra, rb in zip(a, b):
        assert rb["start"] - ra["start"] == ROLLOVER_S * 10**9, (ra["id"], ra["start"], rb["start"])
        for comp in ("ex", "ey", "hx", "hy"):
            assert np.array_equal(ra[comp], rb[comp]), (ra["id"], comp)
    print(f"  h_from with the key 1 on A and B: {len(b)} runs, each 7168 days after the key-0 build's, every "
          f"sample of ex, ey and the borrowed hx, hy identical")


def test_utc_window() -> None:
    """R9: a UTC ingest window on a keyed site chooses the files by their recorded stamps."""
    root = SCRATCH / "window"
    write_site(root, "Q03", ("060315000000", "060315010000", "060315020000"))

    def config(key: int) -> Survey:
        built = survey(root, extra={"Q03": {}}, defaults={"gps_week_rollover": key})
        built._sites.pop("Q01", None)
        return built

    path = ingest_site(config(1), "Q03", start="2025-10-29T00:00:00", end="2025-10-29T02:00:00",
                       out_path=root / "work" / "Q03.h5", overwrite=True)
    with h5py.File(path, "r") as f:
        st = f["Experiment/Surveys/t/Stations/Q03"]
        runs = sorted(k for k in st if isinstance(st[k], h5py.Group) and st[k].attrs.get("mth5_type") == "Run")
        assert runs == [RUN], runs
        start = ns(st[RUN].attrs["time_period.start"])
        sizes = {comp: st[RUN][comp].shape[0] for comp in COMPS}
    assert start == CORRECTED.value, pd.Timestamp(start)
    assert set(sizes.values()) == {2 * N}, sizes
    try:
        ingest_site(config(0), "Q03", start="2025-10-29T00:00:00", end="2025-10-29T02:00:00",
                    out_path=root / "work" / "Q03_key0.h5", overwrite=True)
    except ValueError as exc:
        assert "overlap" in str(exc), exc
    else:
        raise AssertionError("the 2025 window selected 2006 files with the key 0")
    print(f"  Q03 keyed, UTC window 2025-10-29 00:00 .. 02:00: one run from {pd.Timestamp(start)}, {2 * N} samples per "
          f"channel (the 02:00 file left out); the same window with the key 0 selects nothing")


def test_new_survey() -> None:
    """R10: new_survey.py --gps-week-rollover 1 writes the key and UTC start and end."""
    import new_survey

    root = SCRATCH / "new_survey"
    shutil.rmtree(root, ignore_errors=True)
    for name in ("N01", "N02"):
        write_gps_site(root, name, "060315000000", "18")
    table = root / "sites.csv"
    table.write_text("site,latitude,longitude\nN01,-20.0,140.0\nN02,-20.1,140.1\n", encoding="utf-8")
    written = {}
    for key in (None, 1):
        out = root / f"survey_{key}" / "survey.yaml"
        argv = [str(root / "raw"), "--name", "rolltest", "--out", str(out), "--site-table", str(table)]
        argv += ["--gps-week-rollover", str(key)] if key else []
        with contextlib.redirect_stdout(io.StringIO()):
            status = new_survey.main(argv)
        assert status == 0, (key, status)
        written[key] = yaml.safe_load(out.read_text(encoding="utf-8"))
    stamp = pd.Timestamp("2006-03-15T00:00:00Z")
    for key, shift in ((None, pd.Timedelta(0)), (1, pd.Timedelta(days=7168))):
        config = written[key]
        assert (config["defaults"].get("gps_week_rollover")) == key, (key, config["defaults"])
        for name in ("N01", "N02"):
            entry = config["sites"][name]
            plain = written[None]["sites"][name]
            assert pd.Timestamp(entry["start"]) == stamp + shift, (key, name, entry["start"])
            assert pd.Timestamp(entry["end"]) - pd.Timestamp(plain["end"]) == shift, (key, name, entry["end"])
            year = 2025 if key else 2006
            assert year <= float(entry["declination_epoch"]) < year + 1, (key, name, entry["declination_epoch"])
    # a re-run adds a new folder's site by the file's own key, and names a differing option as ignored
    write_gps_site(root, "N03", "060316000000", "18")
    out = root / "survey_1" / "survey.yaml"
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = new_survey.main([str(root / "raw"), "--name", "rolltest", "--out", str(out),
                                  "--gps-week-rollover", "0"])
    added = yaml.safe_load(out.read_text(encoding="utf-8"))["sites"]["N03"]
    assert status == 0 and pd.Timestamp(added["start"]) == pd.Timestamp("2006-03-16T00:00:00Z") + pd.Timedelta(
        days=7168), (status, added)
    assert "ignored on a re-run: --gps-week-rollover 0 (survey.yaml keeps 1 in defaults:)" in printed.getvalue(), \
        printed.getvalue()
    one = written[1]["sites"]["N01"]
    print(f"  --gps-week-rollover 1: defaults gps_week_rollover 1; N01 start {one['start']}, end {one['end']} (the "
          f"stamps plus 7168 days), declination_epoch {one['declination_epoch']}; without the option: no key, start "
          f"{written[None]['sites']['N01']['start']}; a re-run adds N03 at {added['start']} by the file's key and "
          f"names --gps-week-rollover 0 as ignored")


if __name__ == "__main__":
    from loguru import logger

    logger.remove()  # the readers' INFO lines would bury the test's own
    logger.add(sys.stderr, level="ERROR")
    print("This test fails if" + __doc__.split("This test fails if", 1)[1].split("\n\nMutation")[0])
    print()
    tests = [test_key_one, test_key_zero, test_with_clock_offset, test_survey_site, test_read_back,
             test_declination_epoch, test_check_survey, test_h_from, test_utc_window, test_new_survey]
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  gps_week_rollover_unit ({len(tests)} tests)")
