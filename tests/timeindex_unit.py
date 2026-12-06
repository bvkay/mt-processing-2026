# -*- coding: utf-8 -*-
"""
Unit test for mt_workbench.timeindex

A RunTS time index may be datetime64 in s, ms, us or ns (mt-timeseries keeps
the unit pandas gives it). `ns_array` and `instant_ns` must turn each into
the same nanoseconds. Runs without an archive.

Usage:
    python tests/timeindex_unit.py

:license: MIT

**This test fails if**

1. `ns_array` gives, for the same instants held as datetime64 in s, ms, us
   and ns, other than the nanoseconds of the ns form, for any of a numpy
   array, a naive DatetimeIndex, a UTC DatetimeIndex, a pandas Series, an
   xarray time coordinate, the coordinate's values, a list of Timestamps and
   a list of ISO texts; or returns other than int64;
2. `instant_ns` gives, for one instant as np.datetime64 in each unit, a
   naive and an aware Timestamp (UTC and +08:00), ISO text and bytes, other
   than the same nanoseconds;
3. either helper accepts plain integers or floats (they carry no unit) instead
   of raising TypeError;
4. the control fails: `DatetimeIndex.asi8`, the read the helpers replace,
   must differ from the ns answer for every unit other than ns (else this
   test could not tell a unit-blind read from a correct one).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import mt_workbench  # noqa: E402
from mt_workbench.timeindex import instant_ns, ns_array  # noqa: E402

UNITS = ("s", "ms", "us", "ns")
# whole seconds, so that every unit can hold them exactly
TEXTS = ["2021-06-24T04:56:19", "2021-06-24T04:56:20", "2016-08-10T00:00:00", "2026-12-31T23:59:59"]
WANT = np.array([pd.Timestamp(t, tz="UTC").value for t in TEXTS], dtype=np.int64)


def forms(unit: str) -> dict:
    """Return the instants of TEXTS in every container a caller hands over, in one unit."""
    values = np.array(TEXTS, dtype=f"datetime64[{unit}]")
    index = pd.DatetimeIndex(values)
    coord = xr.DataArray(np.zeros(values.size), coords={"time": values}, dims=("time",)).coords["time"]
    return {
        "numpy": values,
        "index": index,
        "index UTC": index.tz_localize("UTC"),
        "series": pd.Series(index),
        "xarray coord": coord,
        "coord values": coord.values,
        "Timestamps": [pd.Timestamp(v) for v in values],
        "texts": list(TEXTS),
    }


def test_arrays():
    for unit in UNITS:
        for name, value in forms(unit).items():
            got = ns_array(value)
            assert got.dtype == np.int64, (unit, name, got.dtype)
            assert np.array_equal(got, WANT), (unit, name, got, WANT)
        print(f"  ns_array, unit {unit}: 8 containers give the same ns")


def test_instants():
    want = int(WANT[0])
    for unit in UNITS:
        assert instant_ns(np.datetime64(TEXTS[0], unit)) == want, unit
    assert instant_ns(pd.Timestamp(TEXTS[0])) == want
    assert instant_ns(pd.Timestamp(TEXTS[0], tz="UTC").as_unit("s")) == want
    assert instant_ns(pd.Timestamp(TEXTS[0], tz="UTC").tz_convert("Etc/GMT-8")) == want
    assert instant_ns(TEXTS[0]) == want
    assert instant_ns(TEXTS[0].encode()) == want
    assert instant_ns("2021-06-24T12:56:19+08:00") == want
    print("  instant_ns: datetime64 in s, ms, us, ns, Timestamps naive and aware, text, bytes give the same ns")


def test_numbers_refused():
    for bad in (np.arange(3, dtype=np.int64), np.arange(3.0), [1, 2, 3]):
        try:
            ns_array(bad)
        except TypeError:
            pass
        else:
            raise AssertionError(f"ns_array took {bad!r}")
    for bad in (1624510579, 1.5, np.int64(7)):
        try:
            instant_ns(bad)
        except TypeError:
            pass
        else:
            raise AssertionError(f"instant_ns took {bad!r}")
    print("  numbers of no unit refused by both")


def test_control():
    for unit in UNITS:
        blind = pd.DatetimeIndex(np.array(TEXTS, dtype=f"datetime64[{unit}]")).asi8
        same = np.array_equal(blind, WANT)
        assert same == (unit == "ns"), (unit, blind)
    print("  control: DatetimeIndex.asi8 is off by 1e9, 1e6, 1e3 for s, ms, us and right for ns")


if __name__ == "__main__":
    print(f"mt_workbench from {mt_workbench.__file__}")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  timeindex_unit ({len(tests)} tests)")
