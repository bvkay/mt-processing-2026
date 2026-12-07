# -*- coding: utf-8 -*-
"""
Unit test for the Process tab's sync lamp on a burst pair and on a continuous pair (run headless)

A scratch Phoenix survey at 150 Hz declares the recorded sites E7, RR, R2,
R3 and R4 and their burst sites E7H, RRH, R2H, R3H and R4H (24 kHz). Their archives
are written here with h5py in the layout `read_span` reads (run groups with
their period, hx and hy datasets of the run's length, allocated but never
written): every burst archive holds 2 s bursts every 30 s; E7 and RR hold
one run each. The window bar of the Process tab (`WindowBar`) reads the
spans in its thread as in the window, the window 2020-12-06 03:56-05:56 is
typed in, and its lamp is read (`status_state` and the colour painted on
the status line and both lamps).

  - RRH: the walk's case. Its first burst starts 3 s after the window's
    start and its last burst ends 25 s before the window's end, less than
    one burst spacing (30 s).
  - R2H: its bursts stop ten minutes before the window's end.
  - R3H: its last burst inside the window is missing, so its record ends
    55 s before the window's end, more than one burst spacing.
  - R4H: its bursts have a 40 minute hole inside the window and stop 31
    minutes before its end. The spacing is the usual step between bursts
    (30 s), not the largest one: the hole must not widen what counts as
    covered.
  - E7 / RR: a continuous pair; four windows (inside RR's run, across its
    start, after its end, exactly its run) are compared with the lamp as it
    was at 56be79d (`old_status_state`, its body kept below).

Usage:
    QT_QPA_PLATFORM=offscreen python tests/burst_lamp_unit.py

:license: MIT

**This test fails if**
  - E7H / RRH is not lit in the OK colour with a text saying the remote's
    bursts cover the whole window to within one burst spacing of 30 s;
  - E7H / R2H is not lit in the warning colour with "remote covers 91 % of
    the window - adjust it", the old lamp's text;
  - E7H / R3H is not lit in the warning colour (the rule is one burst
    spacing, not any shortfall);
  - E7H / R4H is not lit in the warning colour with the old lamp's text
    (a hole inside the window would then hide a remote that stops early);
  - for E7 / RR, any of the four windows gives another colour or text than
    the old lamp, or the colour painted is not the colour returned.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import h5py  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.theme import BAD_COLOUR, IDLE_COLOUR, OK_COLOUR, WARN_COLOUR  # noqa: E402
from mt_workbench.gui.window_bar import WindowBar, overlap  # noqa: E402
from _scratch import scratch_dir  # noqa: E402

SCRATCH = scratch_dir("burst_lamp_unit")
SURVEY = "burst_lamp"
DAY = "2020-12-06"
WINDOW = (f"{DAY} 03:56", f"{DAY} 05:56")
FS_BURST, BURST_N, EVERY_S = 24000.0, 48000, 30.0


def old_status_state(bar) -> tuple[str, str]:
    """`WindowBar.status_state` as at 56be79d."""
    if not bar.remote:
        return IDLE_COLOUR, "no remote selected - every product here is remote-referenced"
    remote_span, window = bar.span(bar.remote), bar.window()
    if remote_span is None or window is None:
        return IDLE_COLOUR, f"waiting for {bar.remote}'s recorded span"
    common = overlap(window, remote_span)
    if common is None:
        return BAD_COLOUR, "no overlap between station and remote"
    covered = (common[1] - common[0]).total_seconds()
    asked = (window[1] - window[0]).total_seconds()
    if covered >= asked - 1.0:
        return OK_COLOUR, f"remote covers the whole window (overlap {covered / 3600:.1f} h)"
    return WARN_COLOUR, f"remote covers {100.0 * covered / asked:.0f} % of the window - adjust it"


def write_archive(path: Path, station: str, fs: float, starts: list[pd.Timestamp], n: int) -> None:
    """Write a station whose runs start at `starts` and hold `n` samples each (datasets allocated, not written)."""
    with h5py.File(path, "w") as f:
        group = f.create_group(f"Experiment/Surveys/{SURVEY}/Stations/{station}")
        for k, t0 in enumerate(starts):
            t1 = t0 + pd.Timedelta(seconds=(n - 1) / fs)
            run = group.create_group(f"sr{int(fs)}_{k + 1:05d}")
            run.attrs["time_period.start"], run.attrs["time_period.end"] = t0.isoformat(), t1.isoformat()
            for comp in ("hx", "hy"):
                ds = run.create_dataset(comp, shape=(n,), dtype="i4")
                ds.attrs["sample_rate"] = fs
                ds.attrs["time_period.start"], ds.attrs["time_period.end"] = t0.isoformat(), t1.isoformat()


def bursts(first: str, last: str) -> list[pd.Timestamp]:
    """Burst starts every 30 s from `first` to `last` (both UTC, on the day)."""
    t, end, out = pd.Timestamp(f"{DAY} {first}", tz="UTC"), pd.Timestamp(f"{DAY} {last}", tz="UTC"), []
    while t <= end:
        out.append(t)
        t += pd.Timedelta(seconds=EVERY_S)
    return out


def make_survey() -> Path:
    root = SCRATCH / "survey"
    shutil.rmtree(root, ignore_errors=True)
    (root / "raw").mkdir(parents=True)
    mth5 = root / "work" / "mth5"
    mth5.mkdir(parents=True)
    write_archive(mth5 / "E7H.h5", "E7H", FS_BURST, bursts("03:50:03", "06:00:03"), BURST_N)
    write_archive(mth5 / "RRH.h5", "RRH", FS_BURST, bursts("03:56:03", "05:55:33"), BURST_N)
    write_archive(mth5 / "R2H.h5", "R2H", FS_BURST, bursts("03:56:03", "05:45:33"), BURST_N)
    write_archive(mth5 / "R3H.h5", "R3H", FS_BURST, bursts("03:56:03", "05:55:03"), BURST_N)
    write_archive(mth5 / "R4H.h5", "R4H", FS_BURST, bursts("03:56:03", "04:40:03") + bursts("05:20:03", "05:25:03"),
                  BURST_N)
    write_archive(mth5 / "E7.h5", "E7", 150.0, [pd.Timestamp(f"{DAY} 01:00", tz="UTC")], 150 * 7 * 3600)
    write_archive(mth5 / "RR.h5", "RR", 150.0, [pd.Timestamp(f"{DAY} 03:00", tz="UTC")], int(150 * 3.5 * 3600))
    sites = {name: {} for name in ("E7", "RR", "R2", "R3", "R4")}
    sites.update({f"{name}H": {"bursts_of": name, "sample_rate": FS_BURST}
                  for name in ("E7", "RR", "R2", "R3", "R4")})
    config = {"name": SURVEY, "instrument": "phoenix", "sample_rate": 150, "data_root": str(root / "raw"),
              "workspace": str(root / "work"), "sites": sites}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def show(app, bar, station: str, remote: str, window: tuple[str, str]) -> tuple[str, str, bool]:
    """Show a pair and a window; return (colour, text, whether the line and both lamps are painted in it)."""
    bar.set_sites(station, remote)
    end = time.time() + 30
    while not (bar.known(station) and bar.known(remote)) and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    bar.set_window(*window)
    app.processEvents()
    colour, text = bar.status_state()
    painted = (f"color: {colour}" in bar.status.styleSheet() and bar.status.text() == text
               and all(f"background-color: {colour}" in lamp.styleSheet() for lamp in bar.lamps))
    return colour, text, painted


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication(sys.argv)
    state = State()
    state.open_survey(make_survey(), fetch_basemap=False)
    bar = WindowBar(state)
    bar.reload()

    colour, text, painted = show(app, bar, "E7H", "RRH", WINDOW)
    check("E7H / RRH (last burst ends 25 s before the end): OK, the bursts cover the window within 30 s",
          colour == OK_COLOUR and painted and "bursts cover the whole window to within one burst spacing (30 s"
          in text, f"{colour} {text!r}; old lamp {old_status_state(bar)}")
    colour, text, painted = show(app, bar, "E7H", "R2H", WINDOW)
    check("E7H / R2H (ten minutes missing): warned as before", colour == WARN_COLOUR and painted
          and text == "remote covers 91 % of the window - adjust it" and (colour, text) == old_status_state(bar),
          f"{colour} {text!r}")
    colour, text, painted = show(app, bar, "E7H", "R3H", WINDOW)
    check("E7H / R3H (record ends 55 s before the end, more than one spacing): warned",
          colour == WARN_COLOUR and painted, f"{colour} {text!r}")
    colour, text, painted = show(app, bar, "E7H", "R4H", WINDOW)
    check("E7H / R4H (a 40 min hole in the bursts, and they end 31 min early): warned",
          colour == WARN_COLOUR and painted and (colour, text) == old_status_state(bar), f"{colour} {text!r}")

    for window in (WINDOW, (f"{DAY} 02:00", f"{DAY} 05:00"), (f"{DAY} 06:40", f"{DAY} 07:00"),
                   (f"{DAY} 03:00", f"{DAY} 06:30")):
        colour, text, painted = show(app, bar, "E7", "RR", window)
        old = old_status_state(bar)
        check(f"E7 / RR (continuous), window {window[0][11:]}-{window[1][11:]}: the lamp as before",
              (colour, text) == old and painted, f"{colour} {text!r}; old {old}")
    bar.wait_for_read()
    state.masks_reader.wait()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  burst_lamp_unit: {len(failed)} check(s)" if failed else "PASS  burst_lamp_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
