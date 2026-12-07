# -*- coding: utf-8 -*-
"""
Time stamps as integer nanoseconds, whatever the unit of the time index

A RunTS or ChannelTS time coordinate was always ``datetime64[ns]`` up to
mt-timeseries 0.0.3. Later versions keep the unit pandas gives the index
(``s``, ``ms``, ``us`` or ``ns``, by the digits of the start and end
times), so the integers behind an index (``DatetimeIndex.asi8``,
``values.view("int64")``) count seconds, milliseconds, microseconds or
nanoseconds depending on the run. Every place in the workbench that makes a
number from a time index goes through `ns_array` or `instant_ns`, which
always return nanoseconds since the epoch, UTC.

:license: MIT
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def ns_array(times) -> np.ndarray:
    """Return time stamps as int64 nanoseconds since the epoch, UTC.

    Args:
        times: A time index in any unit: a pandas DatetimeIndex or Series
            (naive taken as UTC, an aware one converted to UTC), a numpy
            datetime64 array, an xarray time coordinate, or a sequence of
            Timestamps or ISO texts.

    Returns:
        np.ndarray: int64 nanoseconds, one per stamp, in the order given.

    Raises:
        TypeError: If the values are numbers rather than times (integers
            would carry no unit).
    """
    if isinstance(times, (pd.DatetimeIndex, pd.Series)):
        index = pd.DatetimeIndex(times)
        if index.tz is not None:
            index = index.tz_convert("UTC").tz_localize(None)
        return np.asarray(index.as_unit("ns").asi8, dtype=np.int64)
    values = np.asarray(getattr(times, "values", times))
    if values.dtype.kind in "iuf":
        raise TypeError(f"time stamps must be datetime values, not {values.dtype} numbers of no stated unit")
    if values.dtype.kind != "M":
        return np.array([instant_ns(v) for v in values.ravel().tolist()], dtype=np.int64)
    return values.astype("datetime64[ns]").view(np.int64)


def instant_ns(value) -> int:
    """Return one instant as integer nanoseconds since the epoch, UTC.

    Args:
        value: A pandas Timestamp, numpy datetime64 of any unit, datetime,
            ISO text or bytes (naive taken as UTC).

    Returns:
        int: Nanoseconds since the epoch.

    Raises:
        TypeError: If the value is a number (it would carry no unit).
    """
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        raise TypeError(f"an instant must be a time, not the number {value!r} of no stated unit")
    if isinstance(value, bytes):
        value = value.decode()
    if isinstance(value, np.datetime64):
        return int(value.astype("datetime64[ns]").view(np.int64))
    stamp = pd.Timestamp(value)
    stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
    return int(stamp.value)
