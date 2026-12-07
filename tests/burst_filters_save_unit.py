# -*- coding: utf-8 -*-
"""
Unit test for saving filters under a burst site on the Filter Data tab, its "Copy to sites..." and its preview

A scratch Phoenix survey at 150 Hz declares E7 and RR and their burst sites
E7H and RRH (24 kHz). E7H's archive is written with the mth5 API (20 runs
of 2 s at 256 Hz, one every 30 s: the burst count is what is read) and its
grid is read once with `load_grid`, as the Filter Data tab's chooser reads
it when it lists E7H's windows. A `FiltersTab` is driven offscreen; the
question box (`QMessageBox.question`) is replaced by a recorder that
answers No, then Yes; "Copy to sites..." runs with the dialog's `exec`
replaced by one that presses "Select all" and records the ticks. The
preview is requested through `FilterPreview` on a burst window of E7H
(`burst_spectra_unit.burst_segment`: 20 bursts of 2 s every 30 s at 2400
Hz, gaps zeroed).

Usage:
    QT_QPA_PLATFORM=offscreen python tests/burst_filters_save_unit.py

:license: MIT

**This test fails if**
  - Save of a notch under E7H asks no question, asks more than one, or its
    question does not name E7H, its 20 bursts and that the filtered copy
    takes minutes, names a time per burst or a number of hours, does not
    give the copy's size in GB as the archive's file size (within 5 %),
    says "twice", "double" or "64-bit", or its default button is not No;
  - answered No, filters.yaml is written or its text changes; answered Yes,
    E7H's entry is not the notch;
  - with E7H's grid not kept, the question is not asked (it then names no
    count);
  - Save under the recorded site E7 asks any question, or does not write
    E7's entry;
  - "Select all" in "Copy to sites..." from E7 ticks E7H or RRH, or does not
    tick RR; or E7H cannot be ticked by hand, or its row is not marked
    "(burst site)";
  - the preview of E7H's burst window does not give, for both the raw and
    the filtered spectra, the stages of `burst_psd` (the mean of the
    bursts' own spectra) over the same window and channels.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402
from mt_metadata.timeseries import Magnetic  # noqa: E402
from mth5.mth5 import MTH5  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]

from mt_workbench.gui import archive  # noqa: E402
from mt_workbench.gui.app import State  # noqa: E402
from mt_workbench.gui.copy_filters import CopyFiltersDialog  # noqa: E402
from mt_workbench.gui.tabs.filters import FiltersTab  # noqa: E402
from mt_workbench.timefreq import burst_psd  # noqa: E402
from _scratch import scratch_dir  # noqa: E402
import burst_spectra_unit  # noqa: E402

SCRATCH = scratch_dir("burst_filters_save_unit")
SURVEY = "burst_save"
NOTCH = [{"notch": {"f0": 50.0, "harmonics": 1, "q": 30.0, "passes": 2}}]
T0 = pd.Timestamp("2020-12-06T03:56:03", tz="UTC")
ASKED: list[tuple] = []
ANSWER = {"button": QMessageBox.No}


def recorded_question(parent, title, text, buttons=None, default=None):
    """Stand-in for `QMessageBox.question`: record the call and give the answer set in ANSWER."""
    ASKED.append((title, text, buttons, default))
    return ANSWER["button"]


QMessageBox.question = staticmethod(recorded_question)


def build_bursts(path: Path, station: str, runs: int) -> None:
    """Write an archive of `runs` bursts of 2 s at 256 Hz, one every 30 s, with the mth5 API."""
    fs, n = 256.0, 512
    m = MTH5(file_version="0.2.0")
    m.open_mth5(path, mode="w")
    try:
        m.add_survey(SURVEY)
        group = m.add_station(station, survey=SURVEY)
        for k in range(runs):
            t0 = T0 + pd.Timedelta(seconds=30.0 * k)
            t1 = t0 + pd.Timedelta(seconds=(n - 1) / fs)
            run = group.add_run(f"sr256_{k + 1:05d}")
            for comp in ("hx", "hy"):
                md = Magnetic()
                md.component, md.sample_rate = comp, fs
                md.time_period.start, md.time_period.end = t0.isoformat(), t1.isoformat()
                run.add_channel(comp, md.type, np.zeros(n, dtype=np.int32), channel_metadata=md)
            run.metadata.update_time_period()
            run.write_metadata()
    finally:
        m.close_mth5()


def make_survey() -> Path:
    root = SCRATCH / "survey"
    shutil.rmtree(root, ignore_errors=True)
    for site in ("E7", "RR"):
        (root / "raw" / site).mkdir(parents=True)
    (root / "work" / "mth5").mkdir(parents=True)
    build_bursts(root / "work" / "mth5" / "E7H.h5", "E7H", 20)
    sites = {"E7": {}, "RR": {}, "E7H": {"bursts_of": "E7", "sample_rate": 24000.0},
             "RRH": {"bursts_of": "RR", "sample_rate": 24000.0}}
    config = {"name": SURVEY, "instrument": "phoenix", "sample_rate": 150, "data_root": str(root / "raw"),
              "workspace": str(root / "work"), "sites": sites}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def same_stages(a, b) -> bool:
    """True when two PSD stage lists hold the same rates, frequencies and channel PSDs."""
    if not a or len(a) != len(b):
        return False
    for (fs_a, f_a, row_a), (fs_b, f_b, row_b) in zip(a, b):
        if fs_a != fs_b or not np.array_equal(f_a, f_b) or set(row_a) != set(row_b):
            return False
        if not all(np.allclose(row_a[c], row_b[c], rtol=1e-6, atol=0) for c in row_a):
            return False
    return True


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication(sys.argv)
    survey_yaml = make_survey()
    filters_yaml = survey_yaml.parent / "filters.yaml"
    state = State()
    state.open_survey(survey_yaml, fetch_basemap=False)
    grid = archive.load_grid(state.archive_path("E7H"), SURVEY, "E7H")  # what the chooser's read keeps
    tab = FiltersTab(state)
    tab.reload()

    state.set_site("E7H")
    tab.entries = [dict(e) for e in NOTCH]
    ASKED.clear()
    ANSWER["button"] = QMessageBox.No
    saved = tab.save()
    title, text, _buttons, default = ASKED[0] if ASKED else ("", "", None, None)
    check("Save under E7H asks one question", len(ASKED) == 1, f"{len(ASKED)} asked")
    check("the question names E7H, its 20 bursts and that the copy takes minutes",
          "E7H" in text and f"its {len(grid.runs)} bursts" in text and len(grid.runs) == 20
          and "takes minutes" in text, f"{title!r}: {text!r}")
    timed = re.findall(r"\d[\d.,]*\s*(?:s|sec\w*|min\w*)\s+(?:a|per)\s+burst|\bhours?\b|\d\s*h\b", text)
    check("the question names no time per burst and no number of hours", not timed, f"{timed}")
    given = re.findall(r"\(([0-9.]+(?:e-?\d+)?) GB\)", text)
    want = state.archive_path("E7H").stat().st_size / 1e9
    check("the question gives the copy's size in GB, the archive's file size",
          len(given) == 1 and abs(float(given[0]) - want) <= 0.05 * want, f"given {given}, the file {want:.3g} GB")
    doubled = re.findall(r"\btwice\b|\bdouble\b|64-bit", text)
    check("the question says neither twice nor 64-bit", not doubled, f"{doubled}")
    check("No is the default button", default == QMessageBox.No, f"{default}")
    check("answered No: nothing written", not saved and not filters_yaml.exists(),
          f"save() {saved}, filters.yaml exists {filters_yaml.exists()}")

    ASKED.clear()
    ANSWER["button"] = QMessageBox.Yes
    state.set_site("E7H")
    tab.entries = [dict(e) for e in NOTCH]
    saved = tab.save()
    written = yaml.safe_load(filters_yaml.read_text(encoding="utf-8")) if filters_yaml.exists() else {}
    check("answered Yes: E7H's entry is the notch", saved and len(ASKED) == 1 and written.get("E7H") == NOTCH,
          f"save() {saved}, asked {len(ASKED)}, {written}")

    archive.clear_kept_grids()
    ASKED.clear()
    ANSWER["button"] = QMessageBox.No
    state.set_site("E7H")
    tab.entries = [dict(e) for e in NOTCH] * 2
    before = filters_yaml.read_text(encoding="utf-8")
    saved = tab.save()
    check("E7H's grid not kept: still asked, no count named, nothing written on No",
          len(ASKED) == 1 and "its 20 bursts" not in ASKED[0][1] and not saved
          and filters_yaml.read_text(encoding="utf-8") == before, f"{ASKED[0][1] if ASKED else None!r}")

    ASKED.clear()
    state.set_site("E7")
    tab.entries = [dict(e) for e in NOTCH]
    saved = tab.save()
    written = yaml.safe_load(filters_yaml.read_text(encoding="utf-8"))
    check("Save under the recorded site E7: no question, E7's entry written",
          saved and not ASKED and written.get("E7") == NOTCH, f"asked {len(ASKED)}, {written}")

    seen = {}

    def select_all_exec(dialog) -> int:
        dialog._select_all()
        seen["ticked"] = dialog.selected_sites()
        marks = {name: [w.text() for w in box.parent().findChildren(QLabel)] for name, box in dialog.boxes.items()}
        seen["marks"] = marks
        dialog.boxes["E7H"].setChecked(True)
        seen["by hand"] = dialog.boxes["E7H"].isChecked()
        return QDialog.Rejected

    real_exec = CopyFiltersDialog.exec
    CopyFiltersDialog.exec = select_all_exec
    try:
        state.set_site("E7")
        tab.entries = [dict(e) for e in NOTCH]
        tab._copy_to_sites()
    finally:
        CopyFiltersDialog.exec = real_exec
    marks = seen.get("marks", {})
    check('"Select all" from E7 ticks RR alone, not the burst sites', seen.get("ticked") == ["RR"],
          f"{seen.get('ticked')}")
    check("E7H can be ticked by hand, and its row is marked (burst site)",
          seen.get("by hand") is True and any("(burst site)" in t for t in marks.get("E7H", []))
          and not any("(burst site)" in t for t in marks.get("RR", [])), f"{marks}")

    segment = burst_spectra_unit.burst_segment("E7H", ["hx", "hy", "ex", "ey"], 3, True)
    results = []
    tab.preview.ready.connect(results.append)
    tab.preview.failed.connect(lambda message: results.append(message))
    tab.preview.request(segment, NOTCH)
    end = time.time() + 120
    while not results and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    result = results[0] if results else None
    if result is None or isinstance(result, str):
        check("the preview of E7H's burst window", False, f"{result!r}")
    else:
        comps = list(result.raw_stages[0][2]) if result.raw_stages else []
        want_raw, _n = burst_psd(segment.arrays, segment.gaps, segment.sample_rate, comps)
        want_filtered, _n = burst_psd(result.filtered, segment.gaps, segment.sample_rate, comps)
        check("the preview's raw spectra are the mean of the bursts' own (burst_psd)",
              same_stages(result.raw_stages, want_raw), f"{len(result.raw_stages)} stage(s), channels {comps}")
        check("the preview's filtered spectra are the mean of the bursts' own (burst_psd)",
              same_stages(result.filtered_stages, want_filtered), f"{len(result.filtered_stages or [])} stage(s)")
    tab.wait()
    state.masks_reader.wait()
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print()
    print(f"FAIL  burst_filters_save_unit: {len(failed)} check(s)" if failed else "PASS  burst_filters_save_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
