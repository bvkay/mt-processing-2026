# -*- coding: utf-8 -*-
"""
Unit test for the settings check of scripts/bench_pipeline.py (`compare_settings`)

The identity check of a bench run compares the recorded settings of the
run's sidecar with a reference sidecar. Every sidecar written since the AR
pre-whitening option carries ``prewhiten_ar_order: 0`` in its ``tweaks``; a
reference written before it has no such key. The two must still read as the
same settings, while a real difference in ``tweaks`` must not. The function
is imported without running a bench.

Usage:
    python tests/bench_settings_unit.py

:license: MIT

**This test fails if**

1. a sidecar whose ``tweaks`` are `ESTIMATOR_DEFAULTS` (as process_rr.py
   writes them now) and a reference whose ``tweaks`` lack
   ``prewhiten_ar_order``, all else equal, do not give verdict "pass";
2. ``prewhiten_ar_order: 3`` on one side does not give verdict "fail"
   with ``tweaks`` the only difference;
3. a different taper (dpss against hann) does not give verdict "fail"
   with ``tweaks`` the only difference.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "scripts")]

from mt_workbench.process import ESTIMATOR_DEFAULTS  # noqa: E402


def load_bench():
    """Import scripts/bench_pipeline.py as a module (nothing runs at import)."""
    spec = importlib.util.spec_from_file_location("bench_pipeline", REPO / "scripts" / "bench_pipeline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sidecar(tweaks: dict) -> dict:
    """Return the settings part of a sidecar with these tweaks."""
    return {"band_scheme": {"min_period": 0.005, "max_period": 5000.0, "periods_per_decade": 10.0},
            "lowest_harmonic": 6.4, "tweaks": tweaks, "masks": [], "window": None, "filters": {"D02": "abc"},
            "masks_ignored": False, "mask_scope": {}, "channel_runs": {},
            "local_archive": {"path": "work/mth5/D02.h5"}, "remote_archive": {"path": "work/mth5/E08.h5"},
            "mask_counts": {}}


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    bench = load_bench()
    before = {k: v for k, v in ESTIMATOR_DEFAULTS.items() if k != "prewhiten_ar_order"}
    failed = []
    for name, tweaks, want in (
            ("1 default key on one side only", dict(ESTIMATOR_DEFAULTS), ("pass", [])),
            ("2 prewhiten_ar_order 3 on one side", {**ESTIMATOR_DEFAULTS, "prewhiten_ar_order": 3}, ("fail", ["tweaks"])),
            ("3 taper dpss against hann", {**before, "taper": "dpss"}, ("fail", ["tweaks"])),
    ):
        got = bench.compare_settings(sidecar(tweaks), sidecar(dict(before)))
        ok = (got["verdict"], got["differences"]) == want
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {got['verdict']} {got['differences']}")
        if not ok:
            failed.append(name)
    print()
    print(f"FAIL  bench_settings_unit: {len(failed)} check(s)" if failed else "PASS  bench_settings_unit (3 checks)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
