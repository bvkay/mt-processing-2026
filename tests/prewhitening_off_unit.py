# -*- coding: utf-8 -*-
"""
Unit test for turning aurora's pre-whitening off (`mt_workbench.process.prewhitening_off`)

`--no-prewhiten` (scripts/process_rr.py) and the stack builder's unticked
"pre-whitening" box reach `apply_tweaks` with ``prewhiten: False``. On
mt_metadata 1.0.10 the empty type is written past the field's validator;
from 1.0.14 the type lives in ``stft.prewhitening.type`` behind a
``prewhitening_type`` property, and a write to the instance's ``__dict__``
does nothing. A config of four decimation levels is tweaked and read back.

Usage:
    python tests/prewhitening_off_unit.py

:license: MIT

**This test fails if**

1. after `apply_tweaks(config, {"prewhiten": False})` any of the four
   decimation levels reads a pre-whitening type other than none (the flat
   ``prewhitening_type`` and, where it exists, ``prewhitening.type``) or
   recolouring on;
2. mth5's own `apply_prewhitening`, called as this mth5 takes it (the type
   on mth5 0.6.9, the STFT config from 0.6.10), changes a series under a
   tweaked level, or leaves one unchanged under an untouched level (the
   control: first difference must change it);
3. a level not tweaked (``prewhiten`` True or absent) loses its first
   difference or recolouring;
4. `prewhitening_off` does not raise when the config still reads
   pre-whitening on after the change (an STFT stand-in whose type cannot be
   changed).
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np
import xarray as xr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import mt_workbench  # noqa: E402
from mt_metadata.processing.aurora import DecimationLevel, Processing  # noqa: E402
from mt_workbench.process import apply_tweaks, prewhitening_off, prewhitening_type  # noqa: E402


def config(n: int = 4) -> Processing:
    """Return an aurora processing config of `n` default decimation levels."""
    p = Processing()
    for level in range(n):
        dec = DecimationLevel()
        dec.decimation.level = level
        p.add_decimation_level(dec)
    return p


def nested_type(stft):
    """Return ``stft.prewhitening.type`` as text, None on an mt_metadata without it."""
    nested = getattr(stft, "prewhitening", None)
    if nested is None:
        return None
    value = getattr(nested.type, "value", nested.type)
    return "" if value == "none" else str(value)


def whitened(stft, ds):
    """Return mth5's apply_prewhitening of `ds` under `stft`, called with this mth5's signature."""
    from mth5.processing.spectre.prewhitening import apply_prewhitening

    first = next(iter(inspect.signature(apply_prewhitening).parameters))
    if first == "stft_config":  # mth5 0.6.10 and later: (stft_config, run_xrds) -> (dataset, results)
        out, _results = apply_prewhitening(stft, ds)
        return out
    return apply_prewhitening(stft.prewhitening_type, ds)  # mth5 0.6.9: (prewhitening_type, run_xrds)


def series() -> xr.Dataset:
    """Return a short red series on a 10 Hz axis."""
    rng = np.random.default_rng(3)
    t = np.datetime64("2021-06-29T12:00:00", "ns") + np.arange(256) * np.timedelta64(100_000_000, "ns")
    return xr.Dataset({"hx": ("time", np.cumsum(rng.standard_normal(256)))}, coords={"time": t})


def test_tweak_reaches_every_level():
    cfg = config()
    apply_tweaks(cfg, {"prewhiten": False})
    for dec in cfg.decimations:
        stft = dec.stft
        assert prewhitening_type(stft) == "", (dec.decimation.level, stft.prewhitening_type)
        assert nested_type(stft) in (None, ""), (dec.decimation.level, nested_type(stft))
        assert stft.recoloring is False, (dec.decimation.level, stft.recoloring)
        ds = series()
        out = whitened(stft, ds)
        assert out.sizes["time"] == ds.sizes["time"] and np.array_equal(out["hx"].values, ds["hx"].values), \
            (dec.decimation.level, "mth5 still pre-whitens")
    print(f"  {len(cfg.decimations)} levels: type none (flat and nested {nested_type(cfg.decimations[0].stft)!r}), "
          f"recoloring False; mth5's apply_prewhitening leaves the series as it is")


def test_untouched_levels_keep_first_difference():
    for tweaks in (None, {}, {"prewhiten": True}, {"taper": "hamming"}):
        cfg = config(2)
        apply_tweaks(cfg, tweaks)
        for dec in cfg.decimations:
            assert prewhitening_type(dec.stft) == "first difference", (tweaks, dec.stft.prewhitening_type)
            assert dec.stft.recoloring is True, tweaks
            ds = series()
            out = whitened(dec.stft, ds)
            changed = out.sizes["time"] != ds.sizes["time"] or not np.allclose(out["hx"].values, ds["hx"].values)
            assert changed, (tweaks, "the control: first difference left the series unchanged")
    print("  untouched levels keep first difference and recolouring, and mth5 changes the series (the control)")


def test_refuses_when_still_on():
    class Stuck:
        """An STFT whose type ignores every write."""

        recoloring = True

        @property
        def prewhitening_type(self):
            return "first difference"

        @prewhitening_type.setter
        def prewhitening_type(self, value):
            pass

    try:
        prewhitening_off(Stuck())
    except RuntimeError as exc:
        assert "still on" in str(exc), exc
    else:
        raise AssertionError("prewhitening_off accepted an STFT that still pre-whitens")
    print("  an STFT that still reads first difference after the change is refused (RuntimeError)")


if __name__ == "__main__":
    print(f"mt_workbench from {mt_workbench.__file__}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  prewhitening_off_unit ({len(tests)} tests)")
