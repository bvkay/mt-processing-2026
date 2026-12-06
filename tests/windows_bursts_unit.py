# -*- coding: utf-8 -*-
"""
Unit test for the window list of a burst archive (mt_workbench.gui.windows)

Runs on the fake `Grid` and station group of `windows_unit.fake_grid`,
without Qt or an archive. A burst archive is one run per burst: 2 s at
24 kHz (48000 samples) every 30 s, as a Phoenix MTU-5C writes its `.td_24k`
files. The window list of continuous archives is compared with the rule as
it was before burst archives were listed (`old_list`, the same walk with
the 10-minute rule alone).

Usage:
    python tests/windows_bursts_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - 2 h of bursts (240 runs of 48000 samples every 30 s at 24 kHz) do not
    give the four 0.5 h windows from the first burst, each holding 60
    bursts, or 9 bursts alone (4.5 min) give a window, or exactly
    `MIN_BURSTS` (10) bursts alone (5 min) do not give exactly one;
  - the window list of any of these continuous records differs from the
    10-minute rule's: one run of 41.268 h at 1000 Hz; two 2 h runs with a
    4 h gap; a second run starting 5.9 h and 5.8 h in (6 and 12 minutes in
    the gap's last window); a 10 Hz EDL record of 30 days in 3 runs; a 150
    Hz Phoenix record of 18 h ending in a 9 s sliver; a 1000 Hz record
    whose last window holds 9 short runs of 30 s (4.5 min in 9 runs).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.archive import run_slices  # noqa: E402
from mt_workbench.gui.windows import MIN_BURSTS, window_hours, window_list  # noqa: E402
from windows_unit import T0, fake_grid  # noqa: E402

BURST_N, BURST_EVERY_S, FS_BURST = 48_000, 30.0, 24_000.0


def old_list(grid, station) -> list:
    """The window list under the 10-minute rule alone (the rule before burst archives were listed)."""
    fs = grid.sample_rate
    n_win = int(round(window_hours(fs) * 3600.0 * fs))
    out = []
    for i0 in range(0, grid.n_samples, n_win):
        n = min(n_win, grid.n_samples - i0)
        covered = sum(dst.stop - dst.start for _ds, dst, _src in run_slices(grid, station, grid.comps[0], i0, n))
        if covered >= 600.0 * fs:
            out.append((grid.time_at(i0 / fs / 3600.0), grid.time_at((i0 + n) / fs / 3600.0)))
    return out


def bursts(n_bursts: int) -> list[tuple[float, int]]:
    return [(k * BURST_EVERY_S / 3600.0, BURST_N) for k in range(n_bursts)]


CONTINUOUS = {
    "one run 41.268 h at 1000 Hz": (1000.0, [(0.0, 148_564_754)]),
    "two 2 h runs, 4 h gap": (1000.0, [(0.0, 7_200_000), (6.0, 7_200_000)]),
    "second run 5.9 h in (6 min)": (1000.0, [(0.0, 7_200_000), (5.9, 7_200_000)]),
    "second run 5.8 h in (12 min)": (1000.0, [(0.0, 7_200_000), (5.8, 7_200_000)]),
    "10 Hz EDL, 30 days in 3 runs": (10.0, [(0.0, 8_640_000), (240.5, 8_640_000), (481.0, 8_640_000)]),
    "150 Hz Phoenix 18 h, 9 s sliver": (150.0, [(0.0, int((18 * 3600 + 9) * 150))]),
    "1000 Hz, 9 short runs in the last window": (
        1000.0, [(0.0, 7_200_000)] + [(2.0 + k * 60.0 / 3600.0, 30_000) for k in range(9)]),
}


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    grid, station = fake_grid(FS_BURST, bursts(240))
    windows = window_list(grid, station)
    starts = [(s - T0).total_seconds() / 3600.0 for s, _e in windows]
    held = [sum(1 for _ in run_slices(grid, station, "ex", grid.index_of(s), grid.index_of(e) - grid.index_of(s)))
            for s, e in windows]
    check("2 h of bursts give four 0.5 h windows of 60 bursts each",
          starts == [0.0, 0.5, 1.0, 1.5] and held == [60, 60, 60, 60], f"starts {starts} h, bursts {held}")
    grid, station = fake_grid(FS_BURST, bursts(9))
    windows = window_list(grid, station)
    check("9 bursts alone give no window", windows == [], f"{len(windows)} window(s)")
    grid, station = fake_grid(FS_BURST, bursts(10))
    windows = window_list(grid, station)
    check(f"10 bursts alone (MIN_BURSTS {MIN_BURSTS}) give one window", len(windows) == 1, f"{len(windows)} window(s)")
    for name, (fs, runs) in CONTINUOUS.items():
        grid, station = fake_grid(fs, runs)
        new, old = window_list(grid, station), old_list(grid, station)
        check(f"continuous, {name}: the same list as the 10-minute rule", new == old,
              f"{len(new)} window(s), 10-minute rule {len(old)}"
              + ("" if new == old else f": {[str(s) for s, _ in new]} vs {[str(s) for s, _ in old]}"))
    print()
    print(f"FAIL  windows_bursts_unit: {failed}" if failed else "PASS  windows_bursts_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
