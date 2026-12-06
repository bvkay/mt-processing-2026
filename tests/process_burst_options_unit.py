# -*- coding: utf-8 -*-
"""
Unit test for processing a burst site from the Process tab: the min period box, the remote preset, process_rr.py

A scratch Phoenix survey at 150 Hz with the Kalkaroo walk's processing
block (min_period 4**(22/6)/6000 s) declares E7 and RR (synthetic
recordings, `phoenix_files_unit.write_recording`), E7's remote RR, and
their burst sites E7H and RRH (24 kHz), whose archives are empty files in
the workspace; a LEMI-423 survey at 1000 Hz (min_period 0.005) declares D02
and E08. The Process tab's `RunOptions` is driven offscreen on a `State`
that has the survey open; scripts/process_rr.py's `resolve` runs in this
process with `check_pair` replaced (no archive is read).

Usage:
    python tests/process_burst_options_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - (B5a) the flags of a continuous pair differ from the flags the window
    gave before: `--min-period 0.0269` for the 150 Hz Phoenix pair E7 /
    RR, none for the LEMI-423 pair D02 / E08, also after a burst station
    was shown in between;
  - (B5a) for the burst station E7H the box does not show 1/6000 s to 8
    decimals (0.00016667), the flags hold --min-period with the box left
    as it is, or a value typed in the box (0.0003) is not passed;
  - (F2) 0.05 typed in the box on E7, then E7H shown, then E7 again: the
    box does not read 0.05 or the flags do not hold `--min-period 0.05`;
    E7H shown again, `reload()`, then E7: the box does not read the
    survey's default (0.0269);
  - (B5b) the remote preset (`State.default_remote`) of E7H is not RRH,
    the burst site of E7's remote, or that of E7 is not RR;
  - (B5c) `process_rr.resolve` of E7H / RRH with no --min-period, or with
    `--min-period 0.0269` (the survey's at four decimals, as queues saved
    by the old window hold), does not give min_period 1/6000 s and a band
    scheme `build_band_scheme(24000, ...)` builds, or with 0.0269 does not
    print the line saying the site's own is used; or a --min-period of
    0.0003 on E7H, or 0.0269 on the 150 Hz pair E7 / RR, is not kept as
    given;
  - (F1) in a 128 Hz survey whose min_period 0.01 is exact at four
    decimals (an old queue never passed it), `--min-period 0.01` on the
    512 Hz pair F1 / F2 is not kept, the band scheme built from the
    resolution does not start at 0.01 s, or the line saying the site's own
    is used is printed.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts"), str(REPO / "tests")]

from mt_workbench.bands import build_band_scheme  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.stack_builder import RunOptions  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import phoenix_files_unit  # noqa: E402

SCRATCH = scratch_dir("process_burst_options_unit")
MIN_150 = 4 ** (22 / 6) / 6000
# the flags the window gave for these continuous pairs before burst sites had their own box (5ed2a8a)
FLAGS_BEFORE = {"phoenix": ["--min-period", "0.0269"], "lemi": []}


def phoenix_survey() -> Path:
    root = SCRATCH / "phx"
    shutil.rmtree(root, ignore_errors=True)
    for site, key in (("E7", "MTU5"), ("RR", "MTU8")):
        receiver, model, mapping = phoenix_files_unit.RECEIVERS[key]
        phoenix_files_unit.write_recording(root / "raw" / site, receiver, model, mapping)
    (root / "work" / "mth5").mkdir(parents=True)
    for site in ("E7H", "RRH"):
        (root / "work" / "mth5" / f"{site}.h5").write_bytes(b"")
    config = {"name": "burst_options", "instrument": "phoenix", "sample_rate": 150,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "defaults": {"dipole_length_ex": 0.0, "dipole_length_ey": 0.0, "calibration_dir": "sensors",
                           "channels": ["ex", "ey", "hx", "hy"]},
              "processing": {"min_period": MIN_150, "max_period": 5000.0, "periods_per_decade": 10.0,
                             "notch_frequencies": [50.0, 150.0]},
              "sites": {"E7": {"start": "2020-11-05T22:45:00Z", "end": "2020-11-06T01:00:00Z", "remote": "RR"},
                        "RR": {"start": "2020-11-05T22:45:00Z", "end": "2020-11-06T01:00:00Z"},
                        "E7H": {"bursts_of": "E7", "sample_rate": 24000.0},
                        "RRH": {"bursts_of": "RR", "sample_rate": 24000.0}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def lemi_survey() -> Path:
    root = SCRATCH / "lemi"
    shutil.rmtree(root, ignore_errors=True)
    for site in ("D02", "E08"):
        (root / "raw" / site).mkdir(parents=True)
        (root / "raw" / site / "1624949744.B423").write_bytes(b"")
    config = {"name": "lemi_options", "instrument": "lemi423", "sample_rate": 1000,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "processing": {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0,
                             "notch_frequencies": [50.0, 150.0]},
              "sites": {"D02": {"remote": "E08"}, "E08": {}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def exact_survey() -> Path:
    """A 128 Hz survey whose min_period 0.01 is exact at four decimals, with two sites F1 / F2 at 512 Hz."""
    root = SCRATCH / "exact"
    shutil.rmtree(root, ignore_errors=True)
    for site in ("F1", "F2"):
        (root / "raw" / site).mkdir(parents=True)
        (root / "raw" / site / "1624949744.B423").write_bytes(b"")
    config = {"name": "exact_options", "instrument": "lemi423", "sample_rate": 128,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "processing": {"min_period": 0.01, "max_period": 5000.0, "periods_per_decade": 10.0,
                             "notch_frequencies": [50.0, 150.0]},
              "sites": {"F1": {"remote": "F2", "sample_rate": 512.0}, "F2": {"sample_rate": 512.0}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def show(options: RunOptions, station: str) -> bool:
    """Tell the options the station shown, as the Process tab does; False when the code has no such call."""
    setter = getattr(options, "set_station", None)
    if setter is None:
        return False
    setter(station)
    return True


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    phx, lemi = phoenix_survey(), lemi_survey()
    state = State()
    state.open_survey(phx, fetch_basemap=False)
    options = RunOptions(state)
    options.reload()
    show(options, "E7")
    check("150 Hz Phoenix pair E7: the flags as before", options.flags() == FLAGS_BEFORE["phoenix"],
          f"{options.flags()}")
    known = show(options, "E7H")
    check("the options take the station shown (set_station)", known, "")
    value, decimals = options.min_spin.value(), options.min_spin.decimals()
    check("E7H: the box shows 1/6000 s to 8 decimals", decimals == 8 and abs(value - 1 / 6000) < 5e-9,
          f"{value!r} at {decimals} decimals")
    check("E7H: no --min-period with the box as shown", "--min-period" not in options.flags(), f"{options.flags()}")
    options.min_spin.setValue(0.0003)
    flags = options.flags()
    check("E7H: a typed 0.0003 is passed", flags[flags.index("--min-period") + 1:][:1] == ["0.0003"]
          if "--min-period" in flags else False, f"{flags}")
    show(options, "E7")
    check("E7 again after E7H: the flags as before", options.flags() == FLAGS_BEFORE["phoenix"], f"{options.flags()}")
    options.min_spin.setValue(0.05)
    show(options, "E7H")
    show(options, "E7")
    value, flags = options.min_spin.value(), options.flags()
    check("E7: a typed 0.05 survives a visit to E7H", abs(value - 0.05) < 1e-12 and "--min-period" in flags
          and flags[flags.index("--min-period") + 1] == "0.05", f"box {value!r}, flags {flags}")
    show(options, "E7H")
    options.reload()
    show(options, "E7")
    value = options.min_spin.value()
    check("E7 after E7H, reload, E7: the box reads the survey's default", abs(value - round(MIN_150, 4)) < 1e-12
          and options.flags() == FLAGS_BEFORE["phoenix"], f"box {value!r}, flags {options.flags()}")

    check("the remote preset of E7H is RRH", state.default_remote("E7H") == "RRH", f"{state.default_remote('E7H')}")
    check("the remote preset of E7 is RR", state.default_remote("E7") == "RR", f"{state.default_remote('E7')}")

    state.open_survey(lemi, fetch_basemap=False)
    options.reload()
    show(options, "D02")
    check("LEMI-423 pair D02: the flags as before", options.flags() == FLAGS_BEFORE["lemi"], f"{options.flags()}")

    import process_rr

    process_rr.check_pair = lambda *args, **kwargs: {}
    started = dt.datetime.now()

    def resolved(*argv, survey=phx):
        args = process_rr.build_parser().parse_args([str(survey), *argv])
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            try:
                res = process_rr.resolve(args, started)
            except (SystemExit, Exception) as exc:  # a refusal is a failed check, not a crash of the test
                return None, f"{type(exc).__name__}: {exc}"
        return res, printed.getvalue()

    for argv, what in (([], "no --min-period"), (["--min-period", "0.0269"], "--min-period 0.0269 (old queue)")):
        res, printed = resolved("E7H", "RRH", *argv)
        period = res["scheme_kwargs"]["min_period"] if res else None
        try:
            build_band_scheme(24000.0, **res["scheme_kwargs"])
            built = "built"
        except Exception as exc:  # the defect: no band scheme at 24 kHz
            built = f"{type(exc).__name__}: {exc}"
        line = "its own shortest period" in printed
        check(f"process_rr E7H / RRH, {what}: min_period 1/6000 s and a band scheme",
              period is not None and abs(period - 1 / 6000) < 1e-12 and built == "built"
              and (line or not argv), f"min_period {period}, scheme {built}, line printed {line}")
    res, printed = resolved("E7H", "RRH", "--min-period", "0.0003")
    check("process_rr E7H / RRH, --min-period 0.0003: kept", res is not None
          and res["scheme_kwargs"]["min_period"] == 0.0003, f"{res['scheme_kwargs']['min_period'] if res else printed}")
    res, printed = resolved("E7", "RR", "--min-period", "0.0269")
    check("process_rr E7 / RR (150 Hz), --min-period 0.0269: kept", res is not None
          and res["scheme_kwargs"]["min_period"] == 0.0269, f"{res['scheme_kwargs']['min_period'] if res else printed}")
    res, printed = resolved("F1", "F2", "--min-period", "0.01", survey=exact_survey())
    period = res["scheme_kwargs"]["min_period"] if res else None
    try:
        start = min(1 / float(edges[:, 1].max()) for edges in
                    build_band_scheme(512.0, **res["scheme_kwargs"])["band_edges"].values()) if res else None
    except Exception as exc:
        start = f"{type(exc).__name__}: {exc}"
    line = "its own shortest period" in printed
    check("process_rr F1 / F2 (512 Hz, survey 128 Hz at min_period 0.01), --min-period 0.01: kept, no old-box line",
          period == 0.01 and isinstance(start, float) and abs(start - 0.01) < 1e-9 and not line,
          f"min_period {period}, band scheme starts at {start}, line printed {line}")
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  process_burst_options_unit: {len(failed)} check(s)" if failed else "PASS  process_burst_options_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
