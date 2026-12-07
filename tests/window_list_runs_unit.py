# -*- coding: utf-8 -*-
"""
Unit test for the window list and run slices of mt_workbench.gui.windows and archive

`window_list` places each run on the grid from `Grid.runs` alone
(`archive.run_bounds`) and opens no file; `run_slices` opens only the runs
that can lie in the window. Both are compared with the functions as they
were at 9213fd8 (`old_window_list`, `old_run_slices`, their bodies kept
below), which opened every run's dataset, on fake grids and station groups
whose datasets have the lengths the run ends give. The station group counts
every dataset it hands out. No Qt, no archive.

Usage:
    python tests/window_list_runs_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - for any of these records the new window list differs from the old one:
    one run of 41.268 h at 1000 Hz; three runs with gaps; a run ending in a
    5-minute sliver; 2 h of 2 s bursts every 30 s at 24 kHz; the same with
    a 40-minute stretch of bursts missing; a run that straddles a window
    edge; a run whose coverage of a window is exactly `MIN_COVERED_S`
    (600 s) of samples;
  - with every run length one sample short, the 600 s record's window list
    does NOT differ from the old one (the comparison could not see an
    off-by-one length);
  - for any window of those records and any channel, the new `run_slices`
    yields other datasets (by name) or other slices than the old one, also
    when each dataset is half a second longer than its stored run end;
  - on a 1000 Hz record whose first run's stored end lies 0.4 s before the
    second window's start while its dataset is 0.5 s longer (so it reaches
    0.1 s into that window), the new `run_slices` yields other slices than
    the old one, or does not yield the 100 samples of that run in the
    second window (the case is not the one meant): the one-second
    allowance of `run_slices` is what opens that run;
  - the new `run_slices` opens more datasets than the runs that overlap the
    window plus 2, over all windows of the 2 h burst record (the old one
    opens every run for every window and fails here);
  - `window_list` opens any dataset at all.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src")]

from mt_workbench.gui import windows  # noqa: E402
from mt_workbench.gui.archive import Grid, run_slices  # noqa: E402
from mt_workbench.gui.windows import MIN_BURSTS, MIN_COVERED_S, window_hours, window_list  # noqa: E402

T0 = pd.Timestamp("2021-06-29 06:55:49+00:00")
COMPS = ("ex", "hy")
EXTRA_OPENS = 2  # runs opened beyond those overlapping a window: a run ending within 1 s before it


def old_run_slices(grid, station_group, comp, i_win, n_win):
    """`archive.run_slices` as at 9213fd8: every run's dataset is opened."""
    fs = grid.sample_rate
    for run_id, run_start, _ in grid.runs:
        dataset = station_group[run_id][comp]
        i0 = int(round((run_start - grid.t0).total_seconds() * fs))
        a = max(i_win, i0)
        b = min(i_win + n_win, i0 + dataset.shape[0])
        if b > a:
            yield dataset, slice(a - i_win, b - i_win), slice(a - i0, b - i0)


def old_window_list(grid, station_group):
    """`windows.window_list` as at 9213fd8 (with a station group given)."""
    fs = grid.sample_rate
    n_win = int(round(window_hours(fs) * 3600.0 * fs))
    comp = grid.comps[0]
    out = []
    for i0 in range(0, grid.n_samples, n_win):
        n = min(n_win, grid.n_samples - i0)
        pieces = [dst.stop - dst.start for _ds, dst, _src in old_run_slices(grid, station_group, comp, i0, n)]
        if sum(pieces) >= MIN_COVERED_S * fs or len(pieces) >= MIN_BURSTS:
            out.append((grid.time_at(i0 / fs / 3600.0), grid.time_at((i0 + n) / fs / 3600.0)))
    return out


class _Dataset:
    """Stand-in for an h5py dataset: a name and a shape."""

    def __init__(self, name: str, n: int):
        self.name = name
        self.shape = (n,)


class _Run(dict):
    """A run group whose every dataset lookup is counted in `OPENS`."""

    def __getitem__(self, comp):
        OPENS["n"] += 1
        return dict.__getitem__(self, comp)


OPENS = {"n": 0}


def fake_grid(fs: float, runs: list[tuple[float, int]], extra: int = 0):
    """Build a `Grid` and a counting station group.

    Args:
        fs (float): Sample rate in Hz.
        runs (list[tuple[float, int]]): Start (s after T0, a whole number of
            samples) and number of samples of each run; the stored run end
            is the time of its last sample.
        extra (int): Samples each dataset holds beyond its stored run end.

    Returns:
        tuple[Grid, dict]: The grid and the station group.
    """
    run_list, station = [], {}
    for k, (start_s, n) in enumerate(runs):
        start = T0 + pd.Timedelta(microseconds=round(start_s * 1e6))
        end = start + pd.Timedelta(microseconds=round((n - 1) / fs * 1e6))
        run_id = f"r{k:05d}"
        run_list.append((run_id, start, end))
        station[run_id] = _Run({c: _Dataset(f"/g/{run_id}/{c}", n + extra) for c in COMPS})
    last_s, last_n = runs[-1]
    n_total = int(round(last_s * fs)) + last_n + extra
    grid = Grid(
        path=Path("fake.h5"), station="X", survey="s", t0=T0, sample_rate=fs, n_samples=n_total,
        group="/g", runs=run_list, gains={c: 1.0 for c in COMPS}, scalar_only=set(),
    )
    return grid, station


def bursts(n_bursts: int, skip=range(0)) -> list[tuple[float, int]]:
    """2 s bursts at 24 kHz every 30 s, the bursts numbered in `skip` left out."""
    return [(k * 30.0, 48_000) for k in range(n_bursts) if k not in skip]


H = 3600.0
RECORDS = {
    "one run 41.268 h at 1000 Hz": (1000.0, [(0.0, 148_564_754)]),
    "three runs with gaps": (1000.0, [(0.0, 5_000_000), (2.5 * H, 9_000_000), (9.0 * H, 3_600_000)]),
    "a 5-minute sliver at the end": (1000.0, [(0.0, int((4 * H + 300) * 1000))]),
    "2 h of 2 s bursts every 30 s": (24_000.0, bursts(240)),
    "bursts with a 40-minute stretch missing": (24_000.0, bursts(240, skip=range(50, 130))),
    "a run straddling a window edge": (1000.0, [(0.0, 3_000_000), (1.9 * H, 1_000_000), (5.0 * H, 3_000_000)]),
    # window 1 ([2 h, 4 h)) holds the whole second run, exactly 600 s of samples: the limit
    "600 s of a run in a window, exactly": (1000.0, [(0.0, 7_200_000), (2.5 * H, 600_000)]),
}


def slices_of(fn, grid, station, comp, i_win, n_win):
    return [(ds.name, dst, src) for ds, dst, src in fn(grid, station, comp, i_win, n_win)]


def window_spans(grid):
    fs = grid.sample_rate
    n_win = int(round(window_hours(fs) * 3600.0 * fs))
    return [(i0, min(n_win, grid.n_samples - i0)) for i0 in range(0, grid.n_samples, n_win)]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    for name, (fs, runs) in RECORDS.items():
        grid, station = fake_grid(fs, runs)
        OPENS["n"] = 0
        new = window_list(grid, station)
        opened = OPENS["n"]
        old = old_window_list(grid, station)
        check(f"window list, {name}", new == old,
              f"{len(new)} window(s), old {len(old)}" + ("" if new == old else f": {new} vs {old}"))
        check(f"window_list opens no dataset, {name}", opened == 0, f"{opened} opened")

    # the comparison sees a length one sample short at the 600 s limit
    fs, runs = RECORDS["600 s of a run in a window, exactly"]
    grid, station = fake_grid(fs, runs)
    old = old_window_list(grid, station)
    real_bounds = getattr(windows, "run_bounds", None)
    if real_bounds is None:
        check("a length one sample short changes the 600 s record's list", False, "windows has no run_bounds")
    else:
        windows.run_bounds = lambda g: (real_bounds(g)[0], real_bounds(g)[1] - 1)
        try:
            short = window_list(grid, station)
        finally:
            windows.run_bounds = real_bounds
        check("a length one sample short changes the 600 s record's list", short != old,
              f"{len(short)} window(s) with the short length, old {len(old)}")

    for extra in (0, 12_000):  # 12,000 samples: half a second at 24 kHz
        for name, (fs, runs) in RECORDS.items():
            ex = extra if fs == 24_000.0 else 0
            if extra and not ex:
                continue
            grid, station = fake_grid(fs, runs, extra=ex)
            bad = []
            for i_win, n_win in window_spans(grid):
                for comp in COMPS:
                    a = slices_of(run_slices, grid, station, comp, i_win, n_win)
                    b = slices_of(old_run_slices, grid, station, comp, i_win, n_win)
                    if a != b:
                        bad.append((i_win, comp, len(a), len(b)))
            tag = f", datasets {ex} samples past the run end" if ex else ""
            check(f"run_slices, {name}{tag}", not bad,
                  f"{len(window_spans(grid))} window(s) x {len(COMPS)} channels" + (f"; differ at {bad[:3]}" if bad else ""))

    # a dataset reaching across a window's start beyond its stored run end: its stored end lies 0.4 s before
    # the second 2 h window, its dataset is 0.5 s longer; only run_slices's one-second allowance opens it
    grid, station = fake_grid(1000.0, [(0.0, 7_200_000 - 400), (3 * H, 600_000)], extra=500)
    bad = []
    for i_win, n_win in window_spans(grid):
        for comp in COMPS:
            if slices_of(run_slices, grid, station, comp, i_win, n_win) != slices_of(old_run_slices, grid, station,
                                                                                 comp, i_win, n_win):
                bad.append((i_win, comp))
    second = slices_of(run_slices, grid, station, "ex", *window_spans(grid)[1])
    reached = [(name, dst.stop - dst.start) for name, dst, _src in second if "/r00000/" in name]
    check("run_slices, a dataset reaching 0.1 s into a window beyond its stored end", not bad and reached == [
        ("/g/r00000/ex", 100)], f"differ at {bad[:3]}; first run in the second window: {reached}")

    fs, runs = RECORDS["2 h of 2 s bursts every 30 s"]
    grid, station = fake_grid(fs, runs)
    for label, fn in (("new", run_slices), ("old", old_run_slices)):
        worst = []
        for i_win, n_win in window_spans(grid):
            OPENS["n"] = 0
            held = len(slices_of(fn, grid, station, "ex", i_win, n_win))
            worst.append((OPENS["n"], held))
        over = max(opened - held for opened, held in worst)
        detail = f"opens per window {[o for o, _ in worst]}, runs overlapping {[h for _, h in worst]}"
        if label == "new":
            check(f"run_slices opens at most the overlapping runs + {EXTRA_OPENS}", over <= EXTRA_OPENS, detail)
        else:
            print(f"  info  old run_slices on the same windows: {detail}")
    print()
    print(f"FAIL  window_list_runs_unit: {failed}" if failed else "PASS  window_list_runs_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
