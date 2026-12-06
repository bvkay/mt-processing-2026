# -*- coding: utf-8 -*-
"""
Unit test for the hidden Stacks tab (`MainWindow(show_stacks=...)`, ``--stacks``, ``MT_WORKBENCH_STACKS``)

The Stacks tab is built and wired in every window, and its tab is hidden
unless asked for. Run headless with QT_QPA_PLATFORM=offscreen.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/stacks_tab_hidden_unit.py

:license: MIT

**This test fails if**

1. a window started with no flag and no ``MT_WORKBENCH_STACKS`` (or the
   variable "0") shows the Stacks tab, or does not show the other ten tabs
   in the order Metadata, Time Series, Spectra, Spectrogram, Coherence,
   Filter Data, Cross-powers, Process, View EDIs, View tensors;
2. with ``show_stacks=True``, with ``MT_WORKBENCH_STACKS=1``, or through
   `mt_workbench.gui.__main__.main` with ``--stacks``, the Stacks tab is not
   visible at index 7 between Cross-powers and Process;
3. a hidden Stacks tab is not built and wired: the window has no
   ``stacks_tab``, it is not tab 7, or "Use in Process" from it does not
   reach the Process tab;
4. `edit_recipe` (the Process picker's "edit in Stacks tab...") on a window
   with the tab hidden does not show the tab and make it current.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

import mt_workbench  # noqa: E402
from mt_workbench.gui import __main__ as gui_main  # noqa: E402
from mt_workbench.gui import app as gui_app  # noqa: E402
from mt_workbench.gui.app import STACKS_ENV, MainWindow  # noqa: E402

TABS = ["Metadata", "Time Series", "Spectra", "Spectrogram", "Coherence", "Filter Data", "Cross-powers", "Stacks",
        "Process", "View EDIs", "View tensors"]


def visible(window) -> list[str]:
    """Return the texts of the tabs a user sees, in order."""
    tabs = window.tabs
    return [tabs.tabText(i) for i in range(tabs.count()) if tabs.isTabVisible(i)]


def with_env(value: str | None, make):
    """Build a window with `STACKS_ENV` set to `value` (None: unset) and restore the variable."""
    old = os.environ.pop(STACKS_ENV, None)
    if value is not None:
        os.environ[STACKS_ENV] = value
    try:
        return make()
    finally:
        os.environ.pop(STACKS_ENV, None)
        if old is not None:
            os.environ[STACKS_ENV] = old


def test_default_hidden(app):
    for value in (None, "0", ""):
        window = with_env(value, MainWindow)
        try:
            assert visible(window) == [t for t in TABS if t != "Stacks"], (value, visible(window))
            tabs = window.tabs
            assert [tabs.tabText(i) for i in range(tabs.count())] == TABS, "the tab is not built in its place"
            assert tabs.indexOf(window.stacks_tab) == 7, tabs.indexOf(window.stacks_tab)
        finally:
            window.close()
    print("  no flag, variable unset, '0' or '': ten tabs in order, Stacks built at index 7 and hidden")


def test_shown_when_asked(app):
    cases = {"show_stacks=True": lambda: with_env(None, lambda: MainWindow(show_stacks=True)),
             f"{STACKS_ENV}=1": lambda: with_env("1", MainWindow)}
    for label, make in cases.items():
        window = make()
        try:
            assert visible(window) == TABS, (label, visible(window))
            assert window.tabs.isTabVisible(7) and window.tabs.tabText(7) == "Stacks", label
        finally:
            window.close()
    made = {}

    class Recording(MainWindow):
        def show(self):
            made["window"] = self

    class Running:
        """The running application in place of a new one; its event loop returns at once."""

        def __init__(self, argv):
            self.app = app

        def __getattr__(self, name):
            return getattr(self.app, name)

        def exec(self):
            return 0

    real_window, real_app = gui_main.MainWindow, gui_main.QApplication
    gui_main.MainWindow, gui_main.QApplication = Recording, Running
    try:
        with_env(None, lambda: gui_main.main(["mt_workbench", "--stacks"]))
        flagged = made.pop("window")
        with_env(None, lambda: gui_main.main(["mt_workbench"]))
        plain = made.pop("window")
    finally:
        gui_main.MainWindow, gui_main.QApplication = real_window, real_app
    try:
        assert visible(flagged) == TABS, visible(flagged)
        assert "Stacks" not in visible(plain), visible(plain)
    finally:
        flagged.close()
        plain.close()
    print(f"  show_stacks=True, {STACKS_ENV}=1 and main(--stacks): Stacks visible at index 7; main() without it hidden")


def test_hidden_tab_wired(app):
    window = with_env(None, MainWindow)
    try:
        notes = []
        window.process_tab.use_recipe = lambda name: notes.append(name) or f"recipe {name}"
        window.stacks_tab.use_in_process_requested.emit("R1")
        assert notes == ["R1"] and window.tabs.currentWidget() is window.process_tab, (notes,)
        window.stacks_tab.select_recipe = lambda name: notes.append(("select", name))
        window.edit_recipe("R1")
        assert window.tabs.isTabVisible(7), "edit_recipe left the tab hidden"
        assert window.tabs.currentWidget() is window.stacks_tab, window.tabs.currentIndex()
        assert notes[-1] == ("select", "R1"), notes
    finally:
        window.close()
    print("  hidden tab still wired (Use in Process reaches the Process tab); edit_recipe shows it and makes it current")


if __name__ == "__main__":
    application = QApplication.instance() or QApplication(sys.argv)
    print(f"mt_workbench from {mt_workbench.__file__}")
    assert gui_app.stacks_wanted(None) == (os.environ.get(STACKS_ENV, "").strip() == "1")
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    for test in tests:
        test(application)
        print(f"  ok  {test.__name__}")
    print(f"\nPASS  stacks_tab_hidden_unit ({len(tests)} tests)")
