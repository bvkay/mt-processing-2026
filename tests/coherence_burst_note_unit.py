# -*- coding: utf-8 -*-
"""
Unit test for the Coherence tab on a burst site's window: one line in place of empty panels (run headless)

A scratch Phoenix survey at 150 Hz declares E7 and its burst site E7H
(24 kHz). The QC drawn is computed here with `compute_segment_qc`, as the
segment store computes it: on a 10-minute window of E7H at 2400 Hz holding
20 bursts of 2 s every 30 s, the gaps zeroed and listed
(`burst_spectra_unit.burst_segment`), with ``bursts=True``; and, as the
control, on 1 h of white noise of E7 at 150 Hz with no gap. Each QC goes to
`CoherenceTab.draw` as `qc_ready` hands it over.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/coherence_burst_note_unit.py

:license: MIT

**This test fails if**
  - for the burst window, any band panel is shown (a plot not hidden, its
    parent not hidden), or no label of the tab says that E7H is a burst
    site whose window is mostly gap, names the Spectra tab and names E7,
    the recorded site;
  - for the continuous window that follows, the four local panels are not
    shown, any of them draws no curve, or a label still holds the burst
    line where it can be seen;
  - after `clear()`, the panels are not shown again or the burst line can
    be seen.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.segment import Segment, compute_segment_qc  # noqa: E402
from mt_workbench.gui.tabs.coherence import CoherenceTab  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import burst_spectra_unit  # noqa: E402

SCRATCH = scratch_dir("coherence_burst_note_unit")


def survey_yaml() -> Path:
    """Write a survey of E7 (150 Hz) and its burst site E7H; no data is read."""
    root = SCRATCH / "phx"
    shutil.rmtree(root, ignore_errors=True)
    (root / "raw" / "E7").mkdir(parents=True)
    (root / "work").mkdir(parents=True)
    config = {"name": "coherence_note", "instrument": "phoenix", "sample_rate": 150,
              "data_root": str(root / "raw"), "workspace": str(root / "work"),
              "sites": {"E7": {}, "E7H": {"bursts_of": "E7", "sample_rate": 24000.0}}}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def continuous_segment() -> Segment:
    """Return 1 h of white noise of E7 at 150 Hz, no gap."""
    rng = np.random.default_rng(5)
    fs, n = 150.0, 150 * 3600
    comps = ["hx", "hy", "ex", "ey"]
    common = rng.standard_normal(n)
    arrays = {c: (common + 0.5 * rng.standard_normal(n)).astype("float32") for c in comps}
    return Segment(station="E7", survey="s", t0=pd.Timestamp("2020-11-05 23:00:00+00:00"), sample_rate=fs, n=n,
                   arrays=arrays, offsets={c: 0.0 for c in comps}, gains={c: 1.0 for c in comps}, gaps=[])


def shown_plots(tab) -> list:
    """Return the band panels a user can see: not hidden, nor their parent."""
    return [pair for pair, plot in tab.band_plots.items()
            if not plot.isHidden() and not plot.parentWidget().isHidden()]


def burst_lines(tab) -> list[str]:
    """Return the texts of the tab's labels that are not hidden and speak of a burst site."""
    return [label.text() for label in tab.findChildren(QLabel)
            if not label.isHidden() and "burst site" in label.text()]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    state = State()
    state.open_survey(survey_yaml(), fetch_basemap=False)
    tab = CoherenceTab(state)
    tab.reload()

    burst = burst_spectra_unit.burst_segment("E7H", ["hx", "hy", "ex", "ey"], 1, True)
    qc = compute_segment_qc(burst, None, bursts=True)
    finite = sum(int(np.isfinite(values).sum()) for curves in qc.band_curves.values() for _t, values in curves.values())
    print(f"  info  burst window: {qc.bursts} bursts, {finite} finite band-coherence values")
    tab.draw(qc)
    lines = burst_lines(tab)
    check("burst window: no band panel shown", not shown_plots(tab), f"shown {shown_plots(tab)}")
    check("burst window: one line says E7H is a burst site, mostly gap, and names Spectra and E7",
          len(lines) == 1 and all(word in lines[0] for word in ("E7H", "mostly gap", "Spectra", "E7.")),
          f"{lines}")

    qc = compute_segment_qc(continuous_segment(), None)
    tab.draw(qc)
    local = [("hy", "ex"), ("hx", "ey"), ("hx", "hy"), ("ex", "ey")]
    drawn = {pair: len([i for i in tab.band_plots[pair].getPlotItem().listDataItems()]) for pair in local}
    check("continuous window: the four local panels shown, each with curves",
          set(shown_plots(tab)) == set(local) and all(drawn.values()), f"shown {shown_plots(tab)}, curves {drawn}")
    check("continuous window: no burst line seen", not burst_lines(tab), f"{burst_lines(tab)}")

    tab.draw(compute_segment_qc(burst, None, bursts=True))
    tab.clear()
    check("clear() after a burst window: the panels shown, no burst line",
          set(shown_plots(tab)) == set(local) and not burst_lines(tab), f"shown {shown_plots(tab)}")
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  coherence_burst_note_unit: {len(failed)} check(s)" if failed else "PASS  coherence_burst_note_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
