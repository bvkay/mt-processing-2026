# -*- coding: utf-8 -*-
"""
Unit test for the engine choice of the Process tab with and without MANTLE (run headless)

The test runs itself twice, each time in a process of its own. In the
first, "absent", None is put into `sys.modules` for both import names of
MANTLE ("mantle" and "mt_proc") before anything of mt_workbench is
imported: an import of either name then raises ImportError and a spec
lookup finds none, as on a machine where MANTLE is not installed. In the
second, "present", the process is left as it is; where MANTLE is not
installed on the machine running the test, that part says SKIP and passes.

Each process writes a survey into its own scratch folder (two LEMI-423
sites, S01 and S02, each a raw folder with one empty B423 file named by its
epoch, and the workspace made), opens `MainWindow` on it and selects the
Process tab. `JobRunner.run_now` is wrapped so a fetch_basemap.py job is
recorded instead of started, and the `QMessageBox` calls are recorded, so
the test runs offline without a box holding it.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/mantle_engine_choice_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**

1. Absent: the window does not open, the Engine combo does not list
   "mantle" as its second item, or that item is enabled.
2. Absent: the item's tooltip is not "MANTLE is not installed on this
   machine." or the combo's tooltip lacks that sentence.
3. Absent: after `setCurrentText("mantle")`, after `setCurrentIndex(1)` and
   after the Down key on the combo, the combo does not read "aurora",
   `engine()` is not "aurora" or the flags hold `--engine`; or after
   `reload` the engine is not "aurora".
4. Absent: the process_rr command line queued for S01 against S02, right
   after the try to set "mantle" by code, holds `--engine` or "mantle".
5. Absent: the View EDIs tab, given a MANTLE product (an EDI path with its
   sidecar and report JSON), does not find it as a MANTLE row, does not
   show its verdict counts, leaves the notes button disabled, or its notes
   lack the report's note.
6. Present: the item "mantle" is disabled, or choosing it does not give
   `engine()` "mantle", flags ending `--engine mantle` and a queued command
   line ending the same way.
7. Either case: opening the window, choosing an engine or queueing a run
   imports a MANTLE package (a module under either name in `sys.modules`
   that is not None), or a modal box was opened.
8. A child process exits non-zero or does not print its PASS line.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

NAMES = ("mantle", "mt_proc")
CASE = sys.argv[sys.argv.index("--case") + 1] if "--case" in sys.argv else None
if CASE == "absent":
    for _name in NAMES:
        sys.modules[_name] = None  # an import raises ImportError, find_spec returns None

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

EPOCH = 1624510579


def loaded_mantle() -> list[str]:
    """Return the MANTLE import names that hold a module in `sys.modules`."""
    return [name for name in NAMES if sys.modules.get(name) is not None]


def make_survey(root: Path) -> Path:
    """Write the two-site survey of the module docstring under `root`; return its survey.yaml."""
    import shutil

    import yaml

    shutil.rmtree(root, ignore_errors=True)
    sites = {}
    for i, site in enumerate(("S01", "S02")):
        (root / "raw" / site).mkdir(parents=True)
        (root / "raw" / site / f"{EPOCH}.B423").write_bytes(b"")
        sites[site] = {"latitude": -31.5, "longitude": 138.5 + 0.01 * i}
    (root / "work").mkdir()
    config = {"name": "engine_choice", "instrument": "lemi423", "sample_rate": 1000,
              "data_root": str(root / "raw"), "workspace": str(root / "work"), "sites": sites}
    (root / "survey.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return root / "survey.yaml"


def make_mantle_product(tf_dir: Path) -> Path:
    """Write a MANTLE product as the View EDIs tab reads it (EDI, sidecar, report JSON); return the EDI path."""
    import json

    tf_dir.mkdir(parents=True, exist_ok=True)
    edi = tf_dir / "S01_rr-S02_mantle.edi"
    edi.write_text("", encoding="utf-8")
    sidecar = {"engine": "mantle", "mantle_report": "S01_rr-S02_mantle_report.json",
               "engine_config": {"verdict_words": {"ok": 3, "low_dof": 1}, "snr_gate_ran": True}}
    report = {"site_id": "S01", "n_freq": 4, "period_s": [1.0, 10.0], "notes": ["a note of the report"],
              "verdicts": [{"word": "ok", "freq_hz": [1.0, 0.5, 0.25]}, {"word": "low_dof", "freq_hz": [0.1]}]}
    (tf_dir / "S01_rr-S02_mantle.json").write_text(json.dumps(sidecar), encoding="utf-8")
    (tf_dir / "S01_rr-S02_mantle_report.json").write_text(json.dumps(report), encoding="utf-8")
    return edi


def child(case: str) -> int:
    """Open the window in this process and check the engine choice for `case` ("absent" or "present")."""
    import importlib.util
    import time

    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox

    import mt_workbench
    from mt_workbench.gui.app import MainWindow
    from mt_workbench.gui.jobs import JobRunner
    from _scratch import scratch_dir

    print(f"  case {case}: mt_workbench from {mt_workbench.__file__}")
    found = [name for name in NAMES if sys.modules.get(name, 0) is not None
             and importlib.util.find_spec(name) is not None]
    if case == "present" and not found:
        print("SKIP  present: MANTLE is not installed on this machine")
        print(f"PASS  mantle_engine_choice_unit case {case}")
        return 0
    if case == "absent":
        assert not found, f"a spec was found for {found} with None in sys.modules"

    boxes: list[tuple[str, str]] = []
    real_run_now = JobRunner.run_now

    def run_now(self, label, argv, **details):
        """Record a fetch_basemap.py job instead of starting it; run any other job as usual."""
        if any(Path(str(a)).name == "fetch_basemap.py" for a in argv):
            return -1
        return real_run_now(self, label, argv, **details)

    def box(kind: str):
        def record(parent, title, text, *args, **kwargs):
            boxes.append((kind, f"{title}: {text}"))
            return QMessageBox.Ok
        return staticmethod(record)

    JobRunner.run_now = run_now
    for kind in ("warning", "critical", "information", "question"):
        setattr(QMessageBox, kind, box(kind))

    def pump(app, seconds: float = 0.3) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()

    failed: list[str] = []

    def check(name: str, ok: bool, detail: str) -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {case}: {name}: {detail}")
        if not ok:
            failed.append(name)

    survey_yaml = make_survey(scratch_dir("mantle_engine_choice_unit") / case)
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow(survey_yaml=survey_yaml)
    window.resize(1400, 900)
    window.show()
    tab = window.process_tab
    window.tabs.setCurrentWidget(tab)
    pump(app)
    check("no MANTLE module after the window opened", not loaded_mantle(), f"loaded {loaded_mantle()}")
    options, combo = tab.options, tab.options.engine_combo
    item = combo.model().item(1)
    check("the combo lists aurora and mantle", [combo.itemText(i) for i in range(combo.count())]
          == ["aurora", "mantle"], f"items {[combo.itemText(i) for i in range(combo.count())]}")
    tab.select_station("S01")
    index = tab.remote_combo.findData("S02")
    check("S02 is a remote choice", index >= 0, f"index {index}")
    tab.remote_combo.setCurrentIndex(index)
    pump(app)

    if case == "absent":
        tip = "MANTLE is not installed on this machine."
        check("the item mantle is disabled", not item.isEnabled(), f"enabled {item.isEnabled()}")
        check("the item tooltip", item.toolTip() == tip, repr(item.toolTip()))
        check("the combo tooltip says so", combo.toolTip().endswith(" " + tip), repr(combo.toolTip()[-60:]))
        combo.setCurrentText("mantle")
        pump(app, 0.1)
        check("setCurrentText(mantle) leaves aurora",
              (combo.currentText(), options.engine()) == ("aurora", "aurora") and "--engine" not in options.flags(),
              f"combo {combo.currentText()!r}, engine {options.engine()!r}, flags {options.flags()}")
        argv = tab.queue_process()  # queued right after the try to set mantle by code
        check("the queued command line has no --engine", argv is not None and "--engine" not in argv
              and "mantle" not in argv, f"argv tail {None if argv is None else argv[-4:]}")
        combo.setCurrentIndex(0)
        combo.setCurrentIndex(1)
        pump(app, 0.1)
        check("setCurrentIndex(1) leaves aurora", options.engine() == "aurora", f"engine {options.engine()!r}")
        combo.setCurrentIndex(0)
        combo.setFocus()
        QTest.keyClick(combo, Qt.Key_Down)
        pump(app, 0.1)
        check("the Down key leaves aurora", options.engine() == "aurora", f"engine {options.engine()!r}")
        options.reload()
        check("reload leaves aurora", options.engine() == "aurora", f"engine {options.engine()!r}")
        edi = make_mantle_product(survey_yaml.parent / "work" / "tf")
        edis = window.edis_tab
        row = edis.mantle_row([("S01 [mantle]", edi)])
        check("View EDIs finds the MANTLE row", row is not None and row[1] == edi, f"row {row}")
        edis._describe_mantle(row)
        label = edis.mantle_label.text()
        check("View EDIs shows the verdict counts", "ok 3" in label and "low_dof 1" in label, repr(label))
        check("View EDIs enables the notes button", edis.notes_button.isEnabled(), "")
        dialog = edis.show_notes()
        text = edis._notes_view.toPlainText() if dialog is not None else ""
        check("View EDIs shows the report notes", "a note of the report" in text, repr(text[-80:]))
        if dialog is not None:
            dialog.close()
    else:
        check("the item mantle is enabled", item.isEnabled(), f"enabled {item.isEnabled()}")
        combo.setCurrentText("mantle")
        pump(app, 0.1)
        check("choosing mantle gives --engine mantle",
              options.engine() == "mantle" and options.flags()[-2:] == ["--engine", "mantle"],
              f"engine {options.engine()!r}, flags {options.flags()}")
        argv = tab.queue_process()
        check("the queued command line ends --engine mantle", argv is not None and argv[-2:] == ["--engine", "mantle"],
              f"argv tail {None if argv is None else argv[-4:]}")
        combo.setCurrentText("aurora")
        pump(app, 0.1)

    check("no MANTLE module at the end", not loaded_mantle(), f"loaded {loaded_mantle()}")
    check("no modal box", not boxes, f"boxes {boxes}")
    window.close()
    if failed:
        print(f"FAIL  mantle_engine_choice_unit case {case}: {failed}")
        return 1
    print(f"PASS  mantle_engine_choice_unit case {case}")
    return 0


def main() -> int:
    """Run the two cases, each in a process of its own, and return 0 when both pass."""
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    codes = []
    for case in ("absent", "present"):
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--case", case],
                              capture_output=True, text=True, timeout=600)
        out = done.stdout + done.stderr
        print(out.rstrip())
        ok = done.returncode == 0 and f"PASS  mantle_engine_choice_unit case {case}" in done.stdout
        codes.append(ok)
    if all(codes):
        print("PASS  mantle_engine_choice_unit")
        return 0
    print(f"FAIL  mantle_engine_choice_unit: cases {dict(zip(('absent', 'present'), codes, strict=True))}")
    return 1


if __name__ == "__main__":
    sys.exit(child(CASE) if CASE else main())
