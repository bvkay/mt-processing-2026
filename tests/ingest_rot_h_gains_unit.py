# -*- coding: utf-8 -*-
"""
Unit test for `rot_h` on a pair whose hx and hy chains are two different flat gains (an Orange Box)

`mt_workbench.ingest._turn_h` turned the stored counts of hx and hy and so refused a pair whose chains differ.
An Orange Box's hy gain is the negative of its hx gain, so the 16 boxes of Stuart Shelf 2009 could not be put on
magnetic north (Ben, 5 Dec 2026: "even if the orange box's are within 1.3 deg we still want them rotated to
geomagnetic north, this way all sites are on the same coordinate frame"). The turn is now made in physical units
when the chains differ and each is one flat real gain. A run-like object (an xarray dataset, coefficient filters)
is turned directly.

This test fails if:
  - G1: with equal chains the samples differ at all from cos(r) hx + sin(r) hy, -sin(r) hx + cos(r) hy on the
    stored counts (the path every earlier survey used must not move by a bit);
  - G2: with gains (+g, -g) the calibrated pair after the turn differs from R(r) times the calibrated pair before
    by more than 1e-9 of |H|, the median calibrated hy of a field at azimuth r is not 0 to 1e-4 of |H| (first written
    as 1e-9: the median of a turned pair of noisy series is not the turned pair of medians, 5e-6 here) with mean hx
    positive, or the returned azimuths are not (r, 0) to 0.01 deg;
  - G3: the same with gains (g, 2.5 g);
  - G4 (the check can fail): the OLD rule (the counts turned as they are) on the (+g, -g) pair does NOT leave a
    mean calibrated hy far from 0;
  - G5: chains that differ and are not flat (hy with a pole-zero stage) are turned instead of raising ValueError.

Usage:
    python tests/ingest_rot_h_gains_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import xarray as xr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from mt_metadata.timeseries.filters import CoefficientFilter, PoleZeroFilter  # noqa: E402

import mt_workbench.ingest as ingest  # noqa: E402

N, FS, H, R = 20000, 10.0, 24000.0, 17.3
fails = []


def check(name, ok, text):
    print(f"{'PASS' if ok else 'FAIL'} {name}: {text}")
    if not ok:
        fails.append(name)


def coeff(name, gain):
    return CoefficientFilter(name=name, gain=gain, units_in="nanoTesla", units_out="digital counts")


def make(gx, gy, azimuth_deg, extra_y=None, seed=1):
    """A run whose calibrated field is H at `azimuth_deg` in the sensor frame plus zero-mean variations."""
    rng = np.random.default_rng(seed)
    v = rng.normal(0, 30.0, (2, N))
    v -= np.median(v, axis=1, keepdims=True)
    a = math.radians(azimuth_deg)
    bx, by = H * math.cos(a) + v[0], H * math.sin(a) + v[1]
    filters = {"fx": coeff("fx", gx), "fy": coeff("fy", gy)}
    ychain = [{"applied_filter": {"name": "fy"}}]
    if extra_y is not None:
        filters[extra_y.name] = extra_y
        ychain.append({"applied_filter": {"name": extra_y.name}})
    ds = xr.Dataset({"hx": ("time", bx * gx), "hy": ("time", by * gy)})
    ds["hx"].attrs["filters"] = [{"applied_filter": {"name": "fx"}}]
    ds["hy"].attrs["filters"] = ychain
    return SimpleNamespace(dataset=ds, filters=filters, sample_rate=FS), bx, by


site = SimpleNamespace(name="BOX")
c, s = math.cos(math.radians(R)), math.sin(math.radians(R))

run, bx, by = make(142.857, 142.857, R)
x0, y0 = run.dataset["hx"].values.copy(), run.dataset["hy"].values.copy()
before, after = ingest._turn_h(run, site, R)
same = np.array_equal(run.dataset["hx"].values, c * x0 + s * y0) and np.array_equal(run.dataset["hy"].values, -s * x0 + c * y0)
check("G1", same and (before, after) == (R, 0.0), f"equal chains: bit-identical {same}; azimuth {before} -> {after}")

for name, gx, gy in (("G2", 119.84, -119.84), ("G3", 100.0, 250.0)):
    run, bx, by = make(gx, gy, R)
    before, after = ingest._turn_h(run, site, R)
    cx, cy = run.dataset["hx"].values / gx, run.dataset["hy"].values / gy
    err = max(np.max(np.abs(cx - (c * bx + s * by))), np.max(np.abs(cy - (-s * bx + c * by)))) / H
    ok = err <= 1e-9 and abs(np.median(cy)) / H <= 1e-4 and np.median(cx) > 0 and abs(before - R) <= 0.01 and abs(after) <= 0.01
    check(name, ok, f"gains ({gx}, {gy}): calibrated pair off R times the input by {err:.1e} of H; mean hy {np.median(cy):+.2e} nT; "
                    f"azimuth {before} -> {after}")

run, bx, by = make(119.84, -119.84, R)
x0, y0 = run.dataset["hx"].values, run.dataset["hy"].values
old_hy = (-s * x0 + c * y0) / -119.84
check("G4", abs(np.median(old_hy)) / H > 0.1, f"the old rule on (+g, -g) leaves mean hy {np.median(old_hy):+.0f} nT of {H:.0f}: the check can fail")

pz = PoleZeroFilter(name="lp", poles=[-2 * math.pi * 0.5 + 0j], zeros=[], normalization_factor=2 * math.pi * 0.5,
                    units_in="digital counts", units_out="digital counts")
run, bx, by = make(119.84, -119.84, R, extra_y=pz)
try:
    ingest._turn_h(run, site, R)
    check("G5", False, "a non-flat, differing chain was turned")
except ValueError as exc:
    check("G5", "flat" in str(exc), str(exc)[:150])

print(f"{5 - len(fails)} of 5 checks pass" + (f"; FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
