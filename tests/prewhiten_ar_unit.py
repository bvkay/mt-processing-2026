# -*- coding: utf-8 -*-
"""
Unit test for the AR pre-whitening run option (``prewhiten_ar_order``, `--prewhiten-ar N`)

The option selects the AR pre-whitening of mth5 0.6.10 and later on every
decimation level (`mt_workbench.process.prewhitening_ar`: nested
``stft.prewhitening`` type "ARMA", ``ar_order`` N, ``ma_order`` 0,
recolouring on); 0, the default, is the first difference. It is refused
below 0, with pre-whitening off, on a library stack without it
(`ar_prewhitening_missing`) and on burst runs (`check_runs_for_ar`,
process_rr.py's burst-site check). The window's "AR prewhitening order" spin
box passes `--prewhiten-ar N` when moved off 0, and is disabled, passing
nothing, in the refused cases.

Runs on either library stack: where the stack has AR pre-whitening (the
TRIAL stack, mth5 0.6.10+) checks 1, 2, 4 and 6 run in full; where it has
none (the LIVE stack, mth5 0.6.9) check 1 asserts the refusal instead and
check 6 is replaced by the same refusal on a real `process_station` call.

Usage:
    python tests/prewhiten_ar_unit.py

:license: MIT

**This test fails if**

1. on a stack with AR pre-whitening, after `apply_tweaks(config,
   {"prewhiten_ar_order": 3})` any of four decimation levels does not read
   type "ARMA", ar_order 3, ma_order 0 and recolouring on (nested fields),
   or mth5's `apply_prewhitening` under that level does not return three AR
   coefficients for the channel; on a stack without it, the tweak is not
   refused with a ValueError naming the library stack;
2. a config tweaked with no tweaks, ``{}``, ``{"prewhiten_ar_order": 0}``
   or ``{"prewhiten_ar_order": None}`` differs in any level's
   ``to_dict`` (and nested ``stft.prewhitening`` dict) from an untweaked one;
3. an order below 0, a non-whole order (2.5), an order with
   ``prewhiten`` False, or a kernel dataset whose median run lasts 2 s is
   not refused with a ValueError, or a continuous kernel dataset is
   refused; process_rr.py's resolution does not exit for
   `--prewhiten-ar -1`, `--prewhiten-ar 3 --no-prewhiten`, or a burst site
   as remote, or exits for `--prewhiten-ar 3` on a plain pair where the
   stack has it; on a stack without it `--prewhiten-ar 3` does not exit
   with the message naming the library stack; on a stack with it a stack
   made to lack it (`_ar_prewhitening_missing` replaced) is not refused;
4. the window's estimator block (`EstimatorOptions`): with the spin box at
   3 its flags do not hold ``--prewhiten-ar 3`` (stack with it), at 0 they
   hold no ``--prewhiten-ar``; with pre-whitening unticked or a burst site
   named, the box is enabled or its flags hold ``--prewhiten-ar``; on a
   stack without it the box is enabled or passes the flag;
5. the EDI INFO text (`prewhitening_text`) does not read "AR(3)" for order
   3, "first difference" for 0 and "none" with pre-whitening off;
6. on a stack with it, `process_station` with ``prewhiten_ar_order`` 3 on
   the synthetic two-site archives of tests/crosspower_unit.py does not
   return a TF, its `PREWHITENING_ATTR` does not list ARMA 3 on every
   level, or the sidecar process_rr.py builds from that run does not carry
   ``tweaks.prewhiten_ar_order`` 3 and ``prewhitening`` with ar_order 3 on
   every level; and the same archives cut into 2 s runs, or the run with
   the available memory read as 0 GiB, are not refused.
   The products of that run are written and searched for the AR order
   (reported: the processing config saved with a TF keeps none);
7. on a stack made to lack AR pre-whitening, the refusal of
   `check_ar_order` or the window's tooltip on the AR box does not list the
   missing piece, or either names a python environment (holds "bbmt-");
8. `check_ar_memory` on a kernel dataset whose longest run holds 14.4
   million samples: with the available memory read as 20 GiB, AR order 3
   (about 30 GiB) is not refused with a ValueError giving the estimate,
   the available memory, the run's length and what to do; with 64 GiB it
   is refused; order 0 is refused with 0.001 GiB; with psutil not
   importable it is refused, or it does not log exactly one warning
   giving the estimate.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

import yaml  # noqa: E402

import mt_workbench  # noqa: E402
import mt_workbench.process as mp  # noqa: E402
from mt_metadata.processing.aurora import DecimationLevel, Processing  # noqa: E402
from mt_workbench.bands import build_band_scheme  # noqa: E402
from _scratch import scratch_dir  # noqa: E402

HAS_AR = not mp.ar_prewhitening_missing()
ROOT = scratch_dir("prewhiten_ar_unit")
STARTED = dt.datetime(2026, 12, 7, 2, 0).astimezone()
QUADRANT = {"pmin": 0.1, "pmax": 10.0, "xy": 45.0, "yx": -135.0, "xy_ok": True, "yx_ok": True, "reason": ""}


def config(n: int = 4) -> Processing:
    """Return an aurora processing config of `n` default decimation levels."""
    p = Processing()
    for level in range(n):
        dec = DecimationLevel()
        dec.decimation.level = level
        p.add_decimation_level(dec)
    return p


def series() -> xr.Dataset:
    """Return a red series of 2048 samples on a 10 Hz axis."""
    rng = np.random.default_rng(3)
    t = np.datetime64("2021-06-29T12:00:00", "ns") + np.arange(2048) * np.timedelta64(100_000_000, "ns")
    return xr.Dataset({"hx": ("time", np.cumsum(rng.standard_normal(2048)))}, coords={"time": t})


def level_dicts(cfg) -> list:
    """Return each level's to_dict and its nested pre-whitening dict, where there is one."""
    out = []
    for dec in cfg.decimations:
        nested = getattr(dec.stft, "prewhitening", None)
        out.append((dec.to_dict(single=True), None if nested is None else nested.to_dict(single=True),
                    dec.stft.to_dict(single=True)))
    return out


def refused(fn, *args, words=()) -> str:
    """Return the ValueError text `fn(*args)` raises; fail if it raises none or lacks `words`."""
    try:
        fn(*args)
    except ValueError as exc:
        text = str(exc)
        assert all(w in text for w in words), (words, text)
        return text
    raise AssertionError(f"{fn.__name__}{args!r} was not refused")


class FakeKD:
    """A kernel dataset stand-in: the df columns `check_runs_for_ar` and `check_ar_memory` read."""

    def __init__(self, seconds: float, n: int, fs: float = 1000.0):
        start = pd.Timestamp("2023-09-22T00:00:00", tz="UTC") + pd.to_timedelta(np.arange(n) * 30.0, unit="s")
        rows = [{"station": s, "start": t, "end": t + pd.Timedelta(seconds=seconds), "sample_rate": fs}
                for s in ("L", "R") for t in start]
        self.df = pd.DataFrame(rows)


def load_process_rr():
    """Import scripts/process_rr.py as a module, its loguru sinks removed."""
    spec = importlib.util.spec_from_file_location("process_rr", REPO / "scripts" / "process_rr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from loguru import logger

    logger.remove()
    return module


def survey_yaml(name: str, bursts: bool = False) -> Path:
    """Write a two-site LEMI-423 survey A, B (or a Phoenix one with burst sites AH, BH); return its path."""
    root = ROOT / name
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    span = {"start": "2023-09-22T12:21:22Z", "end": "2023-09-24T10:51:26Z"}
    sites = {"A": {"latitude": 31.0, "longitude": -5.5, **span}, "B": {"latitude": 31.05, "longitude": -5.5, **span}}
    cfg = {"name": "SYN", "instrument": "lemi423", "sample_rate": 1000, "data_root": str(root / "raw"),
           "workspace": str(root / "work"), "processing": {"min_period": 0.005, "max_period": 5000.0},
           "sites": sites}
    if bursts:
        cfg.update(instrument="phoenix", sample_rate=150)
        sites.update(AH={"bursts_of": "A", "sample_rate": 24000}, BH={"bursts_of": "B", "sample_rate": 24000})
    (root / "survey.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    (root / "filters.yaml").write_text("{}\n", encoding="utf-8")
    return root / "survey.yaml"


def resolve_exit(pr, path: Path, *argv: str):
    """Return process_rr's resolution of `argv` on `path`, or the SystemExit (or other exception) it raised."""
    args = pr.build_parser().parse_args([str(path), *argv, "--no-masks"])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return args, pr.resolve(args, STARTED)
    except (SystemExit, Exception) as exc:
        return args, exc


def test_1_option_reaches_every_level():
    cfg = config()
    if not HAS_AR:
        text = refused(mp.apply_tweaks, cfg, {"prewhiten_ar_order": 3}, words=("library stack",))
        print(f"  no AR on this stack: refused ({text[:110]}...)")
        return
    from mth5.processing.spectre.prewhitening import apply_prewhitening

    mp.apply_tweaks(cfg, {"prewhiten_ar_order": 3})
    for dec in cfg.decimations:
        stft, nested = dec.stft, dec.stft.prewhitening
        got = (mp._text(nested.type), int(nested.ar_order), int(nested.ma_order), bool(stft.recoloring))
        assert got == ("ARMA", 3, 0, True), (dec.decimation.level, got)
        _out, results = apply_prewhitening(stft, series())
        assert len(results["hx"].ar_coefficients) == 3, (dec.decimation.level, results)
    print(f"  {len(cfg.decimations)} levels read ARMA, ar_order 3, ma_order 0, recoloring True; mth5 fits 3 "
          f"AR coefficients under each")


def test_2_default_leaves_config_unchanged():
    want = level_dicts(config())
    for tweaks in (None, {}, {"prewhiten_ar_order": 0}, {"prewhiten_ar_order": None}):
        cfg = config()
        mp.apply_tweaks(cfg, tweaks)
        assert level_dicts(cfg) == want, (tweaks, "the config differs from one built without the option")
    print("  order 0, None, {} and no tweaks: every level's to_dict equals the untweaked config's")


def test_3_refusals():
    refused(mp.check_ar_order, -1, words=("give 0",))
    refused(mp.check_ar_order, 2.5, words=("give 0",))
    refused(mp.check_ar_order, 3, False, words=("contradict",))
    refused(mp.check_runs_for_ar, FakeKD(2.0, 100), 3, words=("burst", "median run"))
    mp.check_runs_for_ar(FakeKD(3600.0, 4), 3)  # continuous runs pass
    mp.check_runs_for_ar(FakeKD(2.0, 100), 0)  # the first difference checks nothing
    pr = load_process_rr()
    plain, burst = survey_yaml("plain"), survey_yaml("bursts", bursts=True)
    for argv, words in ((("A", "B", "--prewhiten-ar", "-1"), "give 0"),
                        (("A", "B", "--prewhiten-ar", "3", "--no-prewhiten"), "contradict")):
        _args, out = resolve_exit(pr, plain, *argv)
        assert isinstance(out, SystemExit) and words in str(out), (argv, out)
    _args, out = resolve_exit(pr, plain, "A", "B", "--prewhiten-ar", "3")
    if HAS_AR:
        assert not isinstance(out, SystemExit), out
        assert out["tweaks"]["prewhiten_ar_order"] == 3, out["tweaks"]
        _args, out = resolve_exit(pr, burst, "AH", "BH", "--prewhiten-ar", "3")
        assert isinstance(out, SystemExit) and "AH, BH are burst sites" in str(out), out
        saved = mp._ar_prewhitening_missing
        mp._ar_prewhitening_missing = lambda: "mth5's apply_prewhitening takes the type name"
        try:
            refused(mp.check_ar_order, 3, words=("library stack", "type name"))
        finally:
            mp._ar_prewhitening_missing = saved
    else:
        assert isinstance(out, SystemExit) and "library stack" in str(out), out
        print(f"  LIVE refusal: {str(out)[:160]}...")
    print("  refused: -1, 2.5, with prewhiten off, 2 s runs" + (", burst remote (resolution), a stack made to lack AR"
                                                               if HAS_AR else ", --prewhiten-ar 3 on this stack"))


def test_4_window_flags():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from mt_workbench.gui.stack_builder import EstimatorOptions

    app = QApplication.instance() or QApplication([])
    box = EstimatorOptions()
    assert box.ar_spin.value() == 0 and "--prewhiten-ar" not in box.flags(), box.flags()
    box.ar_spin.setValue(3)
    if not HAS_AR:
        assert not box.ar_spin.isEnabled() and "--prewhiten-ar" not in box.flags(), box.flags()
        assert "library stack" in box.ar_spin.toolTip(), box.ar_spin.toolTip()
        print("  no AR on this stack: the box is disabled, says why and passes nothing at 3")
        return
    flags = box.flags()
    i = flags.index("--prewhiten-ar")
    assert flags[i + 1] == "3" and box.ar_spin.isEnabled(), flags
    box.prewhiten_check.setChecked(False)
    assert not box.ar_spin.isEnabled() and "--prewhiten-ar" not in box.flags(), box.flags()
    assert "pre-whitening is off" in box.ar_spin.toolTip()
    box.prewhiten_check.setChecked(True)
    box.set_bursts(["COL15H"])
    assert not box.ar_spin.isEnabled() and "--prewhiten-ar" not in box.flags() and "COL15H" in box.ar_spin.toolTip()
    box.set_bursts([])
    box.ar_spin.setValue(0)
    assert box.ar_spin.isEnabled() and "--prewhiten-ar" not in box.flags(), box.flags()
    app.processEvents()
    print("  box at 3: --prewhiten-ar 3; at 0: nothing; unticked or a burst site: disabled, nothing passed")


def test_5_info_text():
    assert "AR(3)" in mp.prewhitening_text({"prewhiten_ar_order": 3})
    assert mp.prewhitening_text({"prewhiten_ar_order": 0}).startswith("first difference")
    assert mp.prewhitening_text({}).startswith("first difference")
    assert mp.prewhitening_text({"prewhiten": False}) == "none"
    print("  INFO text: AR(3) / first difference / none")


def test_6_synthetic_run():
    import crosspower_unit as cu

    data = cu.field_and_channels()
    tweaks = {"prewhiten_ar_order": 3}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        local, remote, bursty = tmp / "L.h5", tmp / "R.h5", tmp / "LB.h5"
        cu.write_archive(local, "L", [(cu.T0 + pd.Timedelta(seconds=a),
                                       {c: data[c][cu.index(a): cu.index(b)] for c in ("ex", "ey", "hx", "hy")})
                                      for a, b in cu.L_RUNS_S])
        cu.write_archive(remote, "R", [(cu.T0 - pd.Timedelta(seconds=cu.LEAD_S),
                                        {"hx": data["r_hx"], "hy": data["r_hy"]})])
        cu.write_archive(bursty, "L", [(cu.T0 + pd.Timedelta(seconds=a),
                                        {c: data[c][cu.index(a): cu.index(a + 2.0)] for c in ("ex", "ey", "hx", "hy")})
                                       for a in np.arange(0.0, 300.0, 10.0)])
        scheme = build_band_scheme(cu.FS, max_period=10.0)
        if not HAS_AR:
            refused(lambda: mp.process_station(local, "L", remote, "R", band_scheme=scheme, tweaks=tweaks),
                    words=("library stack",))
            print("  no AR on this stack: process_station refused")
            return
        text = refused(lambda: mp.process_station(bursty, "L", remote, "R", band_scheme=scheme, tweaks=tweaks,
                                                  output_channels=["ex", "ey"]), words=("median run",))
        print(f"  2 s runs refused: {text[:100]}...")
        saved = mp._memory_available
        mp._memory_available = lambda: 0.0  # process_station runs the memory check before aurora
        try:
            text = refused(lambda: mp.process_station(local, "L", remote, "R", band_scheme=scheme, tweaks=tweaks,
                                                      output_channels=["ex", "ey"]), words=("is available now",))
        finally:
            mp._memory_available = saved
        print(f"  no memory available: refused ({text[:80]}...)")
        tf = mp.process_station(local, "L", remote, "R", band_scheme=scheme, tweaks=tweaks,
                                output_channels=["ex", "ey"])
        assert hasattr(tf, "station_metadata"), tf
        table = getattr(tf, mp.PREWHITENING_ATTR)
        assert table and all((e["type"], e["ar_order"], e["ma_order"], e["recoloring"]) == ("ARMA", 3, 0, True)
                             for e in table), table
        pr = load_process_rr()
        args, res = resolve_exit(pr, survey_yaml("sidecar"), "A", "B", "--prewhiten-ar", "3")
        res["prewhitening_levels"] = table
        side = pr.build_sidecar(res, args, STARTED, STARTED, Path("x.edi"), Path("x.png"), QUADRANT, [])
        assert side["tweaks"]["prewhiten_ar_order"] == 3, side["tweaks"]
        assert side["prewhitening"] and all(e["ar_order"] == 3 for e in side["prewhitening"]), side["prewhitening"]
        assert any("AR(3)" in line for line in pr.edi_info_lines({**side, "versions": {"mt_workbench": "v"},
                                                                    "edi": "x.edi"}))
        out = ROOT / "products"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        mp.write_products(tf, out / "syn.edi")
        found = {}
        for path in sorted(out.iterdir()):
            raw = path.read_bytes()
            found[path.name] = [w for w in (b"ar_order", b"ARMA", b"prewhitening") if w in raw]
        print(f"  synthetic L rr R, AR 3: {tf.period.size} periods; {len(table)} levels ARMA 3; sidecar "
              f"tweaks.prewhiten_ar_order 3 and prewhitening listed; products hold {found}")


def test_7_no_environment_name():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from mt_workbench.gui.stack_builder import EstimatorOptions

    app = QApplication.instance() or QApplication([])
    saved = mp._ar_prewhitening_missing
    mp._ar_prewhitening_missing = lambda: "statsmodels, which fits the AR model, is not installed"
    try:
        text = refused(mp.check_ar_order, 3, words=("library stack", "statsmodels"))
        box = EstimatorOptions()
        box.ar_spin.setValue(3)
        tip = box.ar_spin.toolTip()
    finally:
        mp._ar_prewhitening_missing = saved
    assert "statsmodels" in tip, tip
    for name, words in (("refusal", text), ("tooltip", tip)):
        assert "bbmt-" not in words, (name, words)
    app.processEvents()
    print("  the refusal and the tooltip list the missing pieces and name no environment")


def test_8_memory_refusal():
    from loguru import logger

    kd = FakeKD(14_400.0, 1)  # 4 h at 1000 Hz: 14.4 million samples a run
    saved = mp._memory_available
    try:
        mp._memory_available = lambda: 20.0
        text = refused(mp.check_ar_memory, kd, 3, words=("30.2 GiB", "20.0 GiB", "14.4 million samples",
                                                         "shorter window", "lower order", "first difference"))
        mp._memory_available = lambda: 64.0
        mp.check_ar_memory(kd, 3)
        mp._memory_available = lambda: 0.001
        mp.check_ar_memory(kd, 0)
    finally:
        mp._memory_available = saved
    warnings: list = []
    sink = logger.add(lambda message: warnings.append(str(message)), level="WARNING")
    real = sys.modules.get("psutil")
    sys.modules["psutil"] = None  # import psutil now raises ImportError
    try:
        mp.check_ar_memory(kd, 3)
    finally:
        logger.remove(sink)
        if real is None:
            sys.modules.pop("psutil", None)
        else:
            sys.modules["psutil"] = real
    assert len(warnings) == 1 and "psutil" in warnings[0] and "30.2 GiB" in warnings[0], warnings
    print(f"  14.4 M samples, AR 3: refused at 20 GiB ({text[:90]}...), kept at 64 GiB; order 0 kept at 0.001 GiB; "
          f"without psutil kept with one warning")


if __name__ == "__main__":
    print(f"mt_workbench from {mt_workbench.__file__}; AR pre-whitening on this stack: "
          f"{'yes' if HAS_AR else 'no (' + mp.ar_prewhitening_missing() + ')'}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  prewhiten_ar_unit ({len(tests)} tests)")
