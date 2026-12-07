# -*- coding: utf-8 -*-
"""
Time windows of a station's archive

The Time Series tab lists each station in a tree, and clicking an entry
under it shows its time series, Welch spectrum, spectrogram and
coherence. An MTH5 archive has no files to list, so the tree lists windows
of a constant 7.2 million samples per channel: 2 h at 1000 Hz, 4 h at 500 Hz.
`window_hours` caps the length to between half an hour and a day, so a 10 Hz
EDL site (where 7.2 M samples would be 200 h) and a 1 Hz LEMI-424 get 24 h
windows of 864,000 and 86,400 samples. Windows are laid from the record's
grid start and the last one is shorter. A window is listed when it holds at
least `MIN_COVERED_S` (10 minutes) of samples inside the runs, or samples of
at least `MIN_BURSTS` (10) runs: a burst archive (one run per 2 s burst of a
Phoenix receiver's 24 kHz files, every 30 s) holds 120 s of samples in a
0.5 h window, in 60 runs. A window in a gap between runs or a sliver at the
end of a continuous record (fewer than 10 minutes, in fewer than 10 runs)
is left out.

`window_list` reads no file. Each run's first grid sample and its length come
from the grid's run list (`mt_workbench.gui.archive.run_bounds`): the run's
start and the time of its last sample, placed on the grid with the same
arithmetic `mt_workbench.gui.archive.run_slices` uses, so a window's coverage
matches what the segment load will fill wherever the stored run ends are
right. A burst archive of 6000 runs is listed in well under a second where a
walk that opened every run's dataset for every window took half a minute.
The module has no Qt dependency.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from mt_workbench.gui.archive import Grid, run_bounds

WINDOW_SAMPLES = 7_200_000  # per channel: 2 h at 1000 Hz, 4 h at 500 Hz
MIN_HOURS = 0.5
MAX_HOURS = 24.0
MIN_COVERED_S = 600.0  # a window with fewer seconds of samples than this is left out ...
MIN_BURSTS = 10  # ... unless it holds samples of at least this many runs (a burst archive's bursts)


def window_hours(sample_rate: float) -> float:
    """Return the window length in hours: `WINDOW_SAMPLES` samples, capped to [0.5, 24] h."""
    hours = WINDOW_SAMPLES / float(sample_rate) / 3600.0
    return min(MAX_HOURS, max(MIN_HOURS, hours))


def window_list(grid: Grid, station_group=None) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """List the windows of a station's record.

    Windows are `window_hours(grid.sample_rate)` long from the grid start, the
    last one shorter. A window whose runs cover less than `MIN_COVERED_S` of
    it is dropped, unless samples of `MIN_BURSTS` runs or more lie in it (the
    bursts of a burst archive). A run's samples in a window are its span on
    the grid by `run_bounds`, clipped to the window; no file is opened.

    Args:
        grid (Grid): The station's grid.
        station_group: No longer needed and not read; kept so that callers
            passing the station's h5py group still work.

    Returns:
        list[tuple[pd.Timestamp, pd.Timestamp]]: (start, end) UTC per window.
    """
    fs = grid.sample_rate
    n_win = int(round(window_hours(fs) * 3600.0 * fs))
    first, length = run_bounds(grid)
    stop = first + length
    out = []
    for i0 in range(0, grid.n_samples, n_win):
        n = min(n_win, grid.n_samples - i0)
        pieces = np.minimum(stop, i0 + n) - np.maximum(first, i0)
        held = pieces > 0
        if int(pieces[held].sum()) >= MIN_COVERED_S * fs or int(held.sum()) >= MIN_BURSTS:
            out.append((grid.time_at(i0 / fs / 3600.0), grid.time_at((i0 + n) / fs / 3600.0)))
    return out


def window_label(start: pd.Timestamp, end: pd.Timestamp) -> str:
    """Return the tree's row text, e.g. '2021-06-29 06:55 UTC (2.0 h)'."""
    hours = (end - start).total_seconds() / 3600.0
    return f"{start:%Y-%m-%d %H:%M} UTC ({hours:.1f} h)"
