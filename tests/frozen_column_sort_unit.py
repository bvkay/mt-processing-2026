# -*- coding: utf-8 -*-
"""
Unit test for the sort arrow of the Metadata tab's frozen site column

`mt_workbench.gui.tabs.metadata.FrozenSiteColumn` shows the table's sort
column and order on its own header. Connecting the table header's
`sortIndicatorChanged` straight to the view header's `setSortIndicator`
made PySide print "addMetaMethod: Cannot add dynamic method
setSortIndicator(int,Qt::SortOrder) ... No Wrapper found" each time the
column was built. A Qt message handler collects every message while the
column is built on a small table and its sort order is changed. Runs
offscreen.

Usage:
    python tests/frozen_column_sort_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT

**This test fails if**
  - any Qt message containing "addMetaMethod" is given while a
    `FrozenSiteColumn` is built on a table or while the table's sort
    indicator changes;
  - after `table.horizontalHeader().setSortIndicator(2, Qt.DescendingOrder)`
    the view's header does not show section 2, descending; or after a
    sort of the table by column 0, ascending, it does not show section 0,
    ascending.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from PySide6.QtCore import Qt, qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem  # noqa: E402

from mt_workbench.gui.tabs.metadata import FrozenSiteColumn  # noqa: E402

MESSAGES: list[str] = []


def _collect(_mode, _context, message) -> None:
    MESSAGES.append(message)


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].strip())
    print()
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}: {detail}")
        if not ok:
            failed.append(name)

    app = QApplication.instance() or QApplication([])
    previous = qInstallMessageHandler(_collect)
    try:
        table = QTableWidget(4, 3)
        for row, site in enumerate(("S03", "S01", "S04", "S02")):
            for column in range(3):
                table.setItem(row, column, QTableWidgetItem(f"{site}-{column}" if column else site))
        table.setSortingEnabled(True)
        table.resize(400, 200)
        table.show()
        view = FrozenSiteColumn(table)
        app.processEvents()
        table.horizontalHeader().setSortIndicator(2, Qt.DescendingOrder)
        app.processEvents()
        header = view.horizontalHeader()
        shown = (header.sortIndicatorSection(), header.sortIndicatorOrder())
        table.sortByColumn(0, Qt.AscendingOrder)
        app.processEvents()
        shown_again = (header.sortIndicatorSection(), header.sortIndicatorOrder())
    finally:
        qInstallMessageHandler(previous)
    meta = [m for m in MESSAGES if "addMetaMethod" in m]
    check("no addMetaMethod message", not meta, f"{len(MESSAGES)} Qt message(s), {len(meta)} addMetaMethod"
          + (f": {meta[0][:120]}" if meta else ""))
    check("the view shows section 2, descending", shown == (2, Qt.DescendingOrder), f"{shown}")
    check("the view shows section 0, ascending, after a sort", shown_again == (0, Qt.AscendingOrder), f"{shown_again}")
    print()
    print(f"FAIL  frozen_column_sort_unit: {failed}" if failed else "PASS  frozen_column_sort_unit")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
