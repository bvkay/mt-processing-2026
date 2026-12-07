# -*- coding: utf-8 -*-
"""
MTH5 archive geometry for display

`load_grid` opens an archive read-only, reads the station's run periods from
the HDF5 attributes and the first run's channel metadata, and closes the file
before it returns. It reads no samples and does not build the station's
metadata, whose Run object per run takes seconds for a burst archive of
thousands of runs. The resulting `Grid`
holds the sample grid, the runs, the scalar channel gains and the station's
HDF5 group path. The Time Series tab's tree uses it to list a station's
windows (`mt_workbench.gui.windows`), and `mt_workbench.gui.segment.load_segment` uses it
to slice the datasets directly with h5py. Reading through h5py avoids
rebuilding mth5 channel metadata and filter chains on every read, which
takes most of the time of a read through `MTH5.get_station`.

All runs of a station go on one sample grid from the first run's start to the
last run's end. This is the same concatenation `mt_workbench.timefreq.load_station`
applies for the QC figures, so a window drawn in the GUI and figure 01 of
`scripts/site_qc.py` place each sample at the same time. Calibration matches
as well: the scalar (frequency-independent) part of the channel's MTH5 filter
chain, `mt_workbench.timefreq._scalar_gain`. This leaves the electrics fully
calibrated in mV/km and the magnetics in nT without the coil's frequency
response; such channels are listed in `Grid.scalar_only` so plots can label
them. An EDL chain is all coefficients (fully calibrated); a LEMI-424 has no
filters (gain 1, the reader's units).

Channels keep the archive's own names (`mt_workbench.gui.channels`). `load_grid`
takes every electric and magnetic channel by default, in stack order, or the
requested names that exist.

`load_grid` keeps the Grid it built for each archive, survey, station and
channel choice, with the archive's modification time and size, and returns
the kept Grid while both are unchanged, without opening the file. The Time
Series tree and the window chooser read the same grid many times. An
edit of the archive that keeps both its size and its modification time is
not seen. `kept_grid` gives the kept Grid, or None, and never opens the
file.

`read_span` returns the grid's span alone (its first sample and one past its
last) from the HDF5 attributes `load_grid` builds the grid from: the runs'
`time_period` and the first channel's `sample_rate` and length. It opens the
file with h5py and builds no mth5 or mt_metadata object, so it costs a few
milliseconds where `load_grid` takes about 0.13 s; the Process and
Cross-powers tabs' window bars read every archive's span this way.
`read_span_runs` gives the same span with the runs it is read from.

`run_slices` maps each run's samples onto the grid and `load_segment` fills a
window through it; it opens only the runs that can lie in the window.
`run_bounds` gives each run's place and length on the grid from `Grid.runs`
alone, which `mt_workbench.gui.windows.window_list` uses to find a station's
windows without opening the file.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, replace
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from mth5.helpers import validate_name
from mth5.mth5 import MTH5
from mth5.utils.exceptions import MTH5Error

from mt_workbench.timefreq import _real_runs_h5, _scalar_gain
from mt_workbench.gui import channels


@dataclass
class Grid:
    """A station's sample grid, runs and scalar gains.

    The grid starts at the first run's start `t0` and holds `n_samples` at
    `sample_rate`; sample i sits at `t0 + i / sample_rate`.

    Attributes:
        path (Path): The MTH5 file.
        station (str): Station name.
        survey (str): Survey name inside the MTH5.
        t0 (pd.Timestamp): Start of the grid, UTC.
        sample_rate (float): Sample rate in Hz.
        n_samples (int): Grid length in samples.
        group (str): The station's HDF5 group path, e.g.
            /Experiment/Surveys/X/Stations/S01, used to slice the datasets
            with h5py.
        runs (list[tuple[str, pd.Timestamp, pd.Timestamp]]): Run groups
            holding data as (id, start, end), earliest first.
        gains (dict[str, float]): Scalar gain per channel.
        scalar_only (set[str]): Channels whose filter chain has a
            frequency-dependent part that the scalar gain leaves out.
    """

    path: Path
    station: str
    survey: str
    t0: pd.Timestamp
    sample_rate: float
    n_samples: int
    group: str
    runs: list[tuple[str, pd.Timestamp, pd.Timestamp]]
    gains: dict[str, float]
    scalar_only: set[str]

    @property
    def comps(self) -> list[str]:
        """Channel names in stack order."""
        return list(self.gains)

    @property
    def duration_h(self) -> float:
        """Grid length in hours."""
        return self.n_samples / self.sample_rate / 3600.0

    def unit(self, comp: str) -> str:
        """Unit label of a channel, with ", scalar gain" for a `scalar_only` channel."""
        tag = ", scalar gain" if comp in self.scalar_only else ""
        return channels.unit(comp) + tag

    def time_at(self, hours: float) -> pd.Timestamp:
        """Return the UTC timestamp `hours` into the record, to the nearest microsecond."""
        # whole microseconds: Timedelta(seconds=<float>) truncates to the
        # nanosecond, and 50 min comes out 1 ns short, so 07:45:48 not 07:45:49
        return self.t0 + pd.Timedelta(microseconds=round(float(hours) * 3.6e9))

    def index_of(self, when) -> int:
        """Return the grid index nearest to a UTC timestamp; a naive timestamp is taken as UTC."""
        when = pd.Timestamp(when)
        if when.tzinfo is None:
            when = when.tz_localize("UTC")
        return int(round((when - self.t0).total_seconds() * self.sample_rate))


def _open(mth5_path: Path) -> MTH5:
    """Open an MTH5 file read-only."""
    handle = MTH5()
    handle.open_mth5(Path(mth5_path), mode="r")
    return handle


def _station_h5(handle: MTH5, station: str, survey: str) -> h5py.Group:
    """Return a station's h5py group through an open MTH5, without reading its metadata.

    `MTH5.get_station` builds the station's metadata, with a Run object for
    every run it lists: about 5 s for a burst archive of 6000 runs. The group
    is reached here by the path `get_station` looks up (`MTH5._make_h5_path`:
    both names made group names with `mth5.helpers.validate_name`) under the
    file's /Experiment group. A file of another version than 0.2.0 is read
    through `get_station`.

    Raises:
        MTH5Error: If the archive holds no such station under `survey`, as
            `get_station` raises.
    """
    if handle.file_version != "0.2.0":
        return handle.get_station(station, survey=survey).hdf5_group
    root = handle.experiment_group.hdf5_group
    try:
        return root[f"Surveys/{validate_name(survey)}/Stations/{validate_name(station)}"]
    except KeyError:
        raise MTH5Error(f"Could not find station {station}") from None


def _grid(handle: MTH5, station: str, survey: str, comps):
    """Read the grid geometry of a station from an open MTH5.

    The runs, the first run's channels and the last run's length are read
    from the station's HDF5 group (`_station_h5`), the sample rate from the
    first run's first channel's metadata (`MTH5.get_channel`); the station's
    metadata is not built.

    Returns:
        tuple: (runs, channels to draw, sample rate, t0, number of samples,
        HDF5 group path).

    Raises:
        MTH5Error: If the archive holds no such station under `survey`.
        ValueError: If the station has no runs with data, or none of the
            requested channels are in the archive.
    """
    group = _station_h5(handle, station, survey)
    runs = _real_runs_h5(group)
    if not runs:
        raise ValueError(f"{station}: no runs with data")
    comps = channels.display(list(group[runs[0][0]]), comps)
    if not comps:
        raise ValueError(f"{station}: none of the requested channels are in the archive")
    sample_rate = float(
        handle.get_channel(station, runs[0][0], comps[0], survey).metadata.sample_rate
    )
    t0 = runs[0][1]
    last_id, last_start, _ = runs[-1]
    n_last = group[last_id][comps[0]].shape[0]
    n = int(round((last_start - t0).total_seconds() * sample_rate)) + n_last
    return runs, comps, sample_rate, t0, n, group.name


# kept Grids: (resolved path, survey, station, channel choice) -> (stamp, Grid)
_KEPT: dict[tuple, tuple[tuple[int, int], Grid]] = {}
_KEPT_LOCK = threading.Lock()


def _stamp(path: Path) -> tuple[int, int] | None:
    """Return (modification time in ns, size) of a file, or None when it cannot be stat'ed."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime_ns, status.st_size


def clear_kept_grids() -> None:
    """Empty the store of Grids `load_grid` keeps."""
    with _KEPT_LOCK:
        _KEPT.clear()


def load_grid(mth5_path: str | Path, survey_name: str, station: str, comps=None) -> Grid:
    """Return the station's `Grid`, built from its run metadata or kept from an earlier call.

    The Grid is kept for the resolved path, the survey, the station and the
    channel choice, with the archive's modification time (ns) and size taken
    before the read. A later call that finds both unchanged returns the kept
    Grid and opens no file; a changed archive is read again and its Grid
    replaces the kept one. A Grid is kept only when the archive's time and
    size after the read equal those before it, and a read that raises keeps
    nothing. An edit of the archive that keeps both its size and its
    modification time is not seen. The kept Grid is shared by every caller,
    which must not change it. Each caller gets a Grid whose `path` is the
    path as it passed it: a kept Grid held under another spelling of the
    same file is returned as a copy with the caller's path.

    A read opens the MTH5 once, read-only, and reads no samples. The scalar
    gain of each channel comes from the first run's filter chain
    (`mt_workbench.timefreq._scalar_gain`).

    Args:
        mth5_path (str | Path): The MTH5 file.
        survey_name (str): Survey name inside the MTH5.
        station (str): Station name.
        comps (list[str] | None): Channels to take. None takes every electric
            and magnetic channel of the first run in `channels.order`;
            otherwise the listed channels the run holds are taken, or all of
            them when it holds none (`channels.display`).

    Returns:
        Grid: The station's grid.

    Raises:
        ValueError: If the station has no runs with data.
    """
    resolved = Path(mth5_path).resolve()
    key = (str(resolved), survey_name, station, None if comps is None else tuple(comps))
    before = _stamp(resolved)
    if before is not None:
        with _KEPT_LOCK:
            kept = _KEPT.get(key)
        if kept is not None and kept[0] == before:
            grid = kept[1]
            path = Path(mth5_path)
            return grid if grid.path == path else replace(grid, path=path)
    grid = _read_grid(mth5_path, survey_name, station, comps)
    if before is not None and _stamp(resolved) == before:
        with _KEPT_LOCK:
            _KEPT[key] = (before, grid)
    return grid


def kept_grid(mth5_path: str | Path, survey_name: str, station: str, comps=None) -> Grid | None:
    """Return the Grid `load_grid` keeps for the archive as it is now, or None; no file is opened.

    Args:
        mth5_path (str | Path): The MTH5 file.
        survey_name (str): Survey name inside the MTH5.
        station (str): Station name.
        comps (list[str] | None): The channel choice of the `load_grid` call.

    Returns:
        Grid | None: The kept Grid, shared (not to be changed); None when
        none is kept for the file's modification time and size.
    """
    resolved = Path(mth5_path).resolve()
    stamp = _stamp(resolved)
    with _KEPT_LOCK:
        kept = _KEPT.get((str(resolved), survey_name, station, None if comps is None else tuple(comps)))
    return kept[1] if stamp is not None and kept is not None and kept[0] == stamp else None


def _read_grid(mth5_path: str | Path, survey_name: str, station: str, comps) -> Grid:
    """Read the station's `Grid` from the archive (`load_grid` without the kept Grids)."""
    handle = _open(mth5_path)
    try:
        runs, comps, sample_rate, t0, n, group = _grid(handle, station, survey_name, comps)
        gains, scalar_only = {}, set()
        for comp in comps:
            gain, skipped = _scalar_gain(handle.get_channel(station, runs[0][0], comp, survey_name))
            gains[comp] = gain
            if skipped:
                scalar_only.add(comp)
    finally:
        handle.close_mth5()
    return Grid(
        path=Path(mth5_path), station=station, survey=survey_name, t0=t0,
        sample_rate=sample_rate, n_samples=n, group=group, runs=runs, gains=gains,
        scalar_only=scalar_only,
    )


def read_span(mth5_path: str | Path, survey_name: str, station: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Return the span of a station's `Grid` from the archive's HDF5 attributes alone.

    The same arithmetic as `load_grid` on the same values: the runs are
    those `load_grid` reads (`mt_workbench.timefreq._real_runs_h5`, the
    groups with a period from 1990 on and an end after the start), earliest
    first; the sample rate is the first run's first channel's
    (`channels.display` order), and
    the grid ends one sample past the last run's start plus that channel's
    length in the last run. Both names are first made group names as mth5
    makes them for `load_grid` (`MTH5._make_h5_path` applies
    `mth5.helpers.validate_name`: spaces to "_", commas dropped), so a
    survey.yaml name such as "MT Morocco Atlas Mountains" finds the group
    "MT_Morocco_Atlas_Mountains" in both. The station is then looked up
    under that survey alone, with no other survey group tried, so a survey
    or station the archive does not hold raises in both.

    Args:
        mth5_path (str | Path): The MTH5 file, opened read-only.
        survey_name (str): Survey name inside the MTH5.
        station (str): Station name.

    Returns:
        tuple: (first sample, one past the last sample), as `load_grid`'s
        ``t0`` and ``t0 + n_samples / sample_rate``.

    Raises:
        KeyError: If the archive holds no such station under `survey_name`
            (`load_grid` raises `MTH5Error` there).
        ValueError: If the station has no runs with data.
    """
    t0, end, _runs = read_span_runs(mth5_path, survey_name, station)
    return t0, end


def read_span_runs(mth5_path: str | Path, survey_name: str, station: str):
    """Return `read_span`'s span with the runs it is read from, in one opening of the file.

    The Process tab's window bar reads a burst site's runs this way, to
    judge a window by the spacing of the remote's bursts.

    Args:
        mth5_path (str | Path): The MTH5 file, opened read-only.
        survey_name (str): Survey name inside the MTH5.
        station (str): Station name.

    Returns:
        tuple: (first sample, one past the last sample, runs), the runs as
        `mt_workbench.timefreq._real_runs_h5` gives them: (id, start, end),
        earliest first.

    Raises:
        KeyError: As `read_span`.
        ValueError: As `read_span`.
    """
    survey_key, station_key = validate_name(survey_name), validate_name(station)
    with h5py.File(Path(mth5_path), "r") as handle:
        surveys = handle["Experiment/Surveys"]
        if survey_key not in surveys or station_key not in surveys[survey_key]["Stations"]:
            raise KeyError(f"{station}: not in survey {survey_name} of {Path(mth5_path).name}")
        group = surveys[survey_key]["Stations"][station_key]
        runs = _real_runs_h5(group)
        if not runs:
            raise ValueError(f"{station}: no runs with data")
        first = group[runs[0][0]]
        comp = channels.display(list(first))[0]
        sample_rate = float(first[comp].attrs["sample_rate"])
        last_id, last_start, _ = runs[-1]
        n_last = group[last_id][comp].shape[0]
    t0 = runs[0][1]
    n = int(round((last_start - t0).total_seconds() * sample_rate)) + n_last
    return t0, t0 + pd.Timedelta(seconds=n / sample_rate), runs


def run_bounds(grid: Grid) -> tuple[np.ndarray, np.ndarray]:
    """Return each run's first grid sample and its length, from `grid.runs` alone.

    A run starts at grid sample `round((start - t0) * fs)` and holds
    `round((end - start) * fs) + 1` samples, `end` being the time of its last
    sample. No file is read, so the length is the dataset's own only when the
    stored run end is right.

    Args:
        grid (Grid): The station's grid.

    Returns:
        tuple[np.ndarray, np.ndarray]: (first grid sample, number of samples)
        per run, int64, in the order of `grid.runs`.
    """
    fs = grid.sample_rate
    first = [int(round((start - grid.t0).total_seconds() * fs)) for _id, start, _end in grid.runs]
    length = [int(round((end - start).total_seconds() * fs)) + 1 for _id, start, end in grid.runs]
    return np.array(first, dtype=np.int64), np.array(length, dtype=np.int64)


def run_slices(grid: Grid, station_group, comp: str, i_win: int, n_win: int):
    """Yield the part of each run that overlaps a window of the grid.

    A run starts at grid sample `round((start - t0) * fs)`; its overlap with
    the window is clipped to both, the run's length being its dataset's.

    Only the runs that can lie in the window are opened: a run is passed
    over, its dataset never looked up, when it starts at or after the
    window's end, or when its last sample by `grid.runs` (`run_bounds`) lies
    more than one second of samples before the window's start. A burst
    archive of thousands of runs therefore opens the few dozen of a window,
    not all of them. What is yielded equals what a walk that opens every
    run yields for every archive whose datasets end no more than one second
    after the stored run ends; a run whose dataset reaches further into the
    window than that is missed.

    Args:
        grid (Grid): The station's grid.
        station_group: The station's open h5py group.
        comp (str): Channel name.
        i_win (int): First grid sample of the window.
        n_win (int): Window length in samples.

    Yields:
        tuple: (h5py dataset, slice into the window, slice into the run) for
        each run that overlaps the window, in the order of `grid.runs`.
    """
    first, length = run_bounds(grid)
    near = (first < i_win + n_win) & (first + length - 1 >= i_win - grid.sample_rate)
    for k in np.flatnonzero(near):
        run_id = grid.runs[k][0]
        i0 = int(first[k])
        dataset = station_group[run_id][comp]
        a = max(i_win, i0)
        b = min(i_win + n_win, i0 + dataset.shape[0])
        if b > a:
            yield dataset, slice(a - i_win, b - i_win), slice(a - i0, b - i0)
