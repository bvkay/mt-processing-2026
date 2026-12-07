# -*- coding: utf-8 -*-
"""
Metadata tab

Creates or opens a survey and shows and edits what `surveys/<name>/survey.yaml`
declares, through `mt_workbench.survey.Survey`. The table has one row per site
with:

* the field-sheet numbers as declared;
* the site's magnetic declination in degrees east of geographic north, its
  model and its epoch (decimal year), "-" when unset
  (scripts/declination.py fills them from the IGRF); stored with every
  product, never applied;
* the recorder, read-only (`Survey.instrument_of`: the site's own
  `instrument:` or what its folder holds), with the parent and rate of a
  derived site ("lemi423 (B01 at 1 Hz)") and an observatory's rate
  ("intermagnet (1 Hz)");
* two tick boxes, "Ex and Ey swapped" (`swap_e:`) and "Hx and Hy swapped"
  (`swap_h:`), for a site whose two electric lines or two horizontal coils
  were connected to each other's inputs; ingest exchanges the samples of the
  two channels, so a change reaches the data only when the archive is built
  again, which Save starts by itself (below); greyed on a derived, burst or
  observatory row, which takes no swap of its own (`_swap_elsewhere`); a box
  whose state differs from what the site's archive records
  (`mt_workbench.ingest.recorded_swaps`) is marked in the notice colour, with
  a tooltip that says to press Rebuild archive; the mark stays in that
  colour while its row is selected (`MarkDelegate`);
* the site's usual remote-reference partner (`remote:`), which the Process,
  Spectra and Coherence tabs preselect;
* its channels (`channels_column`);
* on a PR6-24 (EDL) row, the declared electric chain gain
  (`metadata_edit.electric_gain_cell`), "-" for other recorders;
* the recorder facts `scripts/new_survey.py` read from the B423 headers
  (serial, firmware, start, end), read-only;
* whether the raw folder and the MTH5 archive exist;
* the raw DC level the ingest recorded in the archive's run comments
  (`mt_workbench.dclevel.recorded_levels`), per channel its verdict ("ok",
  "open input?", "saturated?") and median in counts
  (`mt_workbench.dclevel.channel_summary`: the most severe verdict of its runs,
  followed by "in k of n runs" when only some of its runs have it, and the
  median of those runs' medians), e.g. "hx ok 4.30e7, hy ok 3.89e7, ex ok
  2.00e7, ey open input? 1.60e9"; the cell is red with an open input,
  yellow with a saturated channel, and its tooltip lists every run and
  channel; "-" for a site without an archive or an archive without the
  record (built before the ingest recorded it: scripts/dc_level_check.py
  reads its samples);
* whether the site has a declared noise filter list (`<survey>/filters.yaml`,
  merged into `Survey.site()` and edited on the Filter Data tab).

The dc level cell and the swap marks of a row come from one reading of the
site's archive (`mt_workbench.gui.archive_records.read_record`), kept in
`State.archive_records` under the file's path, modification time and size:
a fill of the table, the reopening of a Save and the refresh of a row after
a job open only the archives that changed since they were read.

The `metadata_edit.EDITABLE` columns are edited in place, by double-click or
with "Import site table..." from a CSV or XLSX (`mt_workbench.survey.merge_table_row`:
a position the site holds is kept). A row of a site folder with no entry in
survey.yaml is read-only until "Add sites" adds it: that button runs
scripts/new_survey.py again on the survey (`metadata_edit.start_add_sites`),
after a question that lists the folders and the burst sites it writes beside
them (a Phoenix folder with burst files and no ``<site>H``,
`Survey.missing_burst_sites`), and is refused while the table holds unsaved
edits. "Rebuild archive" builds the selected site's archive again
from its raw data (scripts/ingest_site.py <survey.yaml> <site> --force, on
`state.runner`), after a question, for a site with an entry, a raw data
folder and an archive, while no job runs and the table holds no unsaved edit.
"Check" lists what stops an ingest and what is doubtful
(`mt_workbench.survey_check`, the findings and lines scripts/check_survey.py
prints) in a table below the sites, one row per finding, the stops first; a
double click on a row selects its site. "Save survey.yaml" writes the
changed cells into the edited entries through `mt_workbench.survey_file.edit`,
which leaves every other line as it was and keeps the file as it was in
survey.yaml.previous, and reopens the survey, asking first when the file is
written again whole by a script (`generated_by:`, shown as a yellow line;
not for scripts/new_survey.py, which only adds sites to a file that
exists, `rewriting_script`). A Save that changes a swap box or the
electric gain of a site with an archive then builds that archive again by
itself, with the job Rebuild archive starts, one site after another
(`_advance`): a job starts once no reader of the window holds an archive
open, and while it waits the background reads are held back
(`State.archive_lock`). The tab then selects again the window the reopening cleared
(`_reselect`); a swap equal to what the archive records starts no job. Such a
Save is refused, the file unwritten and the edits kept, while a job runs or
when the site's raw data folder is not found. When a job ends, the row's
archive cells are read again, the window drops what it held of the site
(`State.archive_changed`), and the status line names the derived and burst
sites and the time stacks that still hold the old samples. "New survey..." queues
`scripts/new_survey.py` on `state.runner` and opens the survey it wrote when
the job finishes (`metadata_edit.start_new_survey`,
`handle_new_survey_finished`).

Selecting a row sets `State.site`, which the other tabs preselect. The site
column stays at the left edge when the table is scrolled sideways
(`FrozenSiteColumn`), so every row can be read against its site.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger
from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableView, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from mt_workbench import stacks, survey_check, survey_file
from mt_workbench.gui.archive_records import NO_RECORD, NO_RECORD_TIP, ArchiveRecord, read_record  # noqa: F401
from mt_workbench.survey import OBSERVATORY, merge_table_row, read_site_table
from mt_workbench.gui import channels_column, metadata_edit
from mt_workbench.gui.jobs import RUNNING
from mt_workbench.gui.metadata_edit import EDITABLE, format_cell, parse_cell
from mt_workbench.gui.theme import BAD_COLOUR, DISABLED, NOTICE_COLOUR

DC_LEVEL = "dc level"
COLUMNS = ["site", "instrument", "latitude", "longitude", "elevation", "declination", "declination_model",
           "declination_epoch", "dipole_length_ex", "dipole_length_ey",
           "azimuth_ex", "azimuth_ey", "swap_e", "swap_h", "timing", "remote", "channels",
           metadata_edit.ELECTRIC_GAIN, "serial", "firmware", "start", "end", "raw folder", "archive", DC_LEVEL,
           "filters", "notes"]
# the tick box columns: the site key, its header and the header's tooltip
SWAPS = {
    "swap_e": ("Ex and Ey swapped",
               "Ticked for a site whose two electric lines were connected to each other's inputs: ingest exchanges "
               "the samples of ex and ey, and the dipole lengths and azimuths are declared for the lines as they "
               "are after the exchange. Tick it and press Save survey.yaml, and the window builds the site's data "
               "again by itself."),
    "swap_h": ("Hx and Hy swapped",
               "Ticked for a site whose two horizontal coils were plugged into each other's inputs: ingest "
               "exchanges the samples of hx and hy. Tick it and press Save survey.yaml, and the window builds the "
               "site's data again by itself."),
}
# the tooltip of a tick box whose state differs from what the site's archive records, by the state of the box
SWAP_MARK_TIPS = {
    True: "ticked in survey.yaml, not in the data: select the site and press Rebuild archive",
    False: "not ticked in survey.yaml, exchanged in the data: select the site and press Rebuild archive",
}
# the same on a burst row, whose archive is ingested with the swap of its recorded site's row
BURST_MARK_TIPS = {
    True: "{site}: ticked on {parent}'s row, not in its data: select {site} and press Rebuild archive",
    False: "{site}: not ticked on {parent}'s row, exchanged in its data: select {site} and press Rebuild archive",
}
# what a Save builds again at a site with an archive: the keys that act at ingest, with the words for each
APPLIED = {"swap_e": "swap", "swap_h": "swap", metadata_edit.ELECTRIC_GAIN: "electric gain"}
NUMBERS = {"latitude", "longitude", "elevation", "declination", "declination_epoch", "dipole_length_ex",
           "dipole_length_ey", "azimuth_ex", "azimuth_ey"}
NO_ENTRY_TIP = "no entry yet: press Add sites"
ADD_SHOWN = 20  # the folders the question of Add sites names before "and N more"
CHECK_COLUMNS = ["level", "site", "finding", "message"]
INGEST_SCRIPT = "ingest_site.py"
REBUILD = "rebuild MTH5"  # the label of a Rebuild archive job, before the site
# Save tries the replace of a survey.yaml held open this many times, this far apart: the window waits about 2 s
SAVE_TRIES = 3
SAVE_WAIT_S = 1.0
ADDS_ONLY = "scripts/new_survey.py"  # run again on a survey.yaml, this script only adds site folders


def rewriting_script(survey) -> str | None:
    """Return the script that writes the survey.yaml again whole (`generated_by:`), None when none does.

    A file made by scripts/new_survey.py is not warned about: run again,
    that script adds the site folders with no entry and leaves every other
    line. The comparison is exact, so a `generated_by:` text that only
    mentions that script still counts as another script's.
    """
    by = survey.generated_by
    return None if by == ADDS_ONLY else by


class SortableItem(QTableWidgetItem):
    """A table cell that sorts on `key`, or its text, and displays `text` as given; a tick box sorts on its state.

    Qt's numeric sorting needs the number in the display role, which rounds a
    latitude to six digits on screen; a separate key keeps the YAML value
    shown as written. A number cell sorts on the number its text parses to.

    Args:
        text (str): Display text.
        key: Sort key; None sorts on the text.
        editable (bool): Make the cell editable.
        number (bool): Sort on the text parsed as a float.
    """

    def __init__(self, text: str, key=None, editable: bool = False, number: bool = False):
        super().__init__(text)
        self.key, self.number = key, number
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        self.setFlags(flags | Qt.ItemIsEditable if editable else flags)

    def sort_key(self):
        """Return the value the cell sorts on."""
        if self.data(Qt.CheckStateRole) is not None:  # a tick box sorts on its state, ticked last
            return 1 if self.checkState() == Qt.Checked else 0
        if self.number:
            try:
                return float(self.text())
            except ValueError:
                return float("-inf")  # a dash (no value) sorts first
        return self.text() if self.key is None else self.key

    def __lt__(self, other: "SortableItem") -> bool:
        """Compare sort keys, falling back to their text for mixed types."""
        try:
            return self.sort_key() < other.sort_key()
        except TypeError:
            return str(self.sort_key()) < str(other.sort_key())


def _yes_no(flag: bool) -> SortableItem:
    """Return a "yes"/"no" cell that sorts yes after no."""
    return SortableItem("yes" if flag else "no", 1 if flag else 0)


def _instrument_text(survey, name: str) -> str:
    """Return the instrument cell: the recorder, with the parent and rate of a derived site or an observatory's rate."""
    instrument = survey.instrument_of(name)
    parent = survey.parent_of(name)
    if parent:
        return f"{instrument} ({parent} at {survey.sample_rate_of(name):g} Hz)"
    if instrument == OBSERVATORY:
        return f"{instrument} ({survey.sample_rate_of(name):g} Hz)"
    return instrument


def _swap_elsewhere(survey, name: str) -> str | None:
    """Return why a site's swap boxes are greyed, naming the site that holds the setting; None when they are not.

    A swap acts at ingest, on the raw samples of a recorded site. A derived
    site's archive is decimated from its parent's, a burst site's is
    ingested with its recorded site's settings, and an observatory's is
    fetched from INTERMAGNET, so none of them takes a swap of its own.
    """
    parent = survey.parent_of(name) or survey.bursts_parent(name)
    if parent:
        kind = "derived from" if survey.parent_of(name) else "a burst site of"
        return (f"{name} is {kind} {parent}: its archive is made from {parent}'s, so the swap is set on "
                f"{parent}'s row")
    if survey.instrument_of(name) == OBSERVATORY:
        return f"{name} is an observatory: its archive is fetched from INTERMAGNET, so it takes no swap"
    return None


def derived_sites(survey, site: str, has_archive) -> list[tuple[str, str | None]]:
    """Return the derived sites of `site` that have an archive, each with the command that builds it again.

    A derived site's archive is made from its parent's, so a rebuilt parent
    leaves it as it was. ``<site>L`` is built by scripts/decimate_site.py at
    its own rate, ``<site>D`` by scripts/diagonal_site.py; any other has no
    command here.

    Args:
        survey: The open `Survey`.
        site (str): The recorded site whose archive is rebuilt.
        has_archive: Callable, site name -> whether it has an archive.

    Returns:
        list[tuple[str, str | None]]: (name, command or None), in the order of
        survey.yaml.
    """
    out = []
    for name in survey.site_names():
        if survey.parent_of(name) != site or not has_archive(name):
            continue
        if name == f"{site}L":
            out.append((name, f"python scripts/decimate_site.py survey.yaml {site} --rate "
                              f"{survey.sample_rate_of(name):g}"))
        elif name == f"{site}D":
            out.append((name, f"python scripts/diagonal_site.py survey.yaml {site}, with the --sign it was built "
                              f"with if one was given"))
        else:
            out.append((name, None))
    return out


def member_stacks(survey, site: str, has_archive) -> list[str]:
    """Return the time stacks of stacks.yaml that list `site` as a member and have an archive.

    A time recipe (`mt_workbench.stacks`, engine "time") is an archive
    written by scripts/build_stack.py from its members' archives, so a
    rebuilt member leaves it as it was. A band recipe is formed from the
    archives at each run and is not named. A stack built without a recipe
    declares no members and is not found here. An unreadable stacks.yaml
    gives none.

    Args:
        survey: The open `Survey`.
        site (str): The recorded site whose archive is rebuilt.
        has_archive: Callable, name -> whether it has an archive.

    Returns:
        list[str]: Recipe names, in the order of stacks.yaml.
    """
    try:
        recipes, _errors = stacks.load_recipes(survey)
    except (OSError, ValueError):  # StacksError is a ValueError
        return []
    return [name for name, recipe in recipes.items()
            if recipe.engine == "time" and recipe.members and site in recipe.members and has_archive(name)]


def derived_rebuilds(survey, site: str, has_archive) -> str:
    """Return the sentence naming the derived sites a rebuild of `site` leaves with the old samples, "" when none.

    Each derived site that has an archive (`derived_sites`) is named with the
    command that builds it again, or alone when it has none here.

    Args:
        survey: The open `Survey`.
        site (str): The recorded site whose archive is rebuilt.
        has_archive: Callable, site name -> whether it has an archive.

    Returns:
        str: The sentence, or "".
    """
    parts = [f"{name} ({command})" if command else name for name, command in derived_sites(survey, site, has_archive)]
    if not parts:
        return ""
    return (f"the derived sites of {site} keep the old samples until they are built again, after the rebuild: "
            f"{', '.join(parts)}")


def _dc_level_item(survey_name: str, site: str, path) -> SortableItem:
    """Return the dc level cell of a site, read from its archive now (`_dc_level_cell`).

    Args:
        survey_name (str): The survey's name.
        site (str): Site name.
        path (Path | None): The site's archive; None without one.

    Returns:
        SortableItem: As `_dc_level_cell`.
    """
    if path is None:
        return _dc_level_cell(None)
    try:
        return _dc_level_cell(read_record(path, survey_name, site))
    except (OSError, KeyError) as exc:
        return _dc_level_cell(exc)


def _dc_level_cell(record) -> SortableItem:
    """Return the dc level cell of a site: each channel's recorded verdict and median in counts.

    Args:
        record (ArchiveRecord | Exception | None): What the site's archive
            records (`mt_workbench.gui.archive_records.read_record`), the
            error its read raised, or None for a site without an archive.

    Returns:
        SortableItem: "<channel> <verdict> <median>" per channel
        (`mt_workbench.gui.archive_records.dc_level_cell`), sorting open
        input? first, then saturated?, ok and "-"; red text with an open
        input, yellow with a saturated channel; the tooltip lists every run
        and channel. "-" with the error in its tooltip for an archive that
        does not open, and "-" with no tooltip for a site without an archive.
    """
    if record is None:
        return SortableItem("-", NO_RECORD + 1)
    if isinstance(record, Exception):
        item = SortableItem("-", NO_RECORD)
        item.setToolTip(f"archive unreadable: {record}")
        return item
    item = SortableItem(record.dc_text, record.dc_key)
    if record.dc_colour is not None:
        item.setForeground(QColor(record.dc_colour))
    item.setToolTip(record.dc_tip)
    return item


class MarkDelegate(QStyledItemDelegate):
    """Draws a marked cell of the table in its notice colour, also while its row is selected.

    A cell is marked when its (site, column) pair is in `marks`, the
    tab's own dict: a swap box or a burst row's box that differs from what
    the archive records, and the archive cell of a file that does not open.
    Such a cell is drawn as a cell of an unselected row, so its background
    (the notice colour) and its readable text stay while the row is
    selected or the table has no focus; every other cell is drawn as Qt
    draws it. The tick box is drawn and takes clicks as before.

    Args:
        marks (dict): The tab's marks, {(site, column): tooltip}, read at each paint.
        parent (QTableWidget): The table.
    """

    def __init__(self, marks: dict, parent):
        super().__init__(parent)
        self.marks = marks

    def paint(self, painter, option, index) -> None:
        """Draw the cell, without the selected state when it is marked."""
        site = index.sibling(index.row(), 0).data()
        if (site, COLUMNS[index.column()]) in self.marks:
            option = QStyleOptionViewItem(option)
            option.state &= ~QStyle.StateFlag.State_Selected
        super().paint(painter, option, index)


class FrozenSiteColumn(QTableView):
    """The first column of a table, kept at the left edge while the table scrolls sideways.

    Qt's frozen-column arrangement: a second view over the table's own model
    and selection model, showing the first column only, laid over the
    table's first column and kept in step with its vertical scrolling, row
    heights, column width and sort order. The rows, their order, the
    selection and the edits are the table's own, so the two views cannot
    disagree on them. A click on its header sorts the table by that column,
    and a drag of its header edge widens the column in both views. The table
    scrolls by pixel, and a cell made current, by a click or the keyboard,
    is scrolled out from under the view.

    Args:
        table (QTableWidget): The table; this view becomes its child.
    """

    def __init__(self, table: QTableWidget):
        super().__init__(table)
        self.table = table
        self.setModel(table.model())
        self.setSelectionModel(table.selectionModel())
        self.setSelectionBehavior(table.selectionBehavior())
        self.setSelectionMode(table.selectionMode())
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFrameShape(QFrame.NoFrame)
        self.setAlternatingRowColors(table.alternatingRowColors())
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(table.verticalScrollMode())
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(table.verticalHeader().defaultSectionSize())
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)  # its edge widens the site column
        self.horizontalHeader().setSectionsClickable(True)
        self.horizontalHeader().setSortIndicatorShown(True)
        for column in range(1, table.columnCount()):
            self.setColumnHidden(column, True)
        table.viewport().stackUnder(self)

        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)  # no column starts half under this view
        table.horizontalHeader().sectionResized.connect(self._column_resized)
        self.horizontalHeader().sectionResized.connect(self._dragged)
        table.selectionModel().currentChanged.connect(self._keep_clear)
        table.verticalHeader().sectionResized.connect(lambda row, _old, new: self.setRowHeight(row, new))
        table.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self.verticalScrollBar().valueChanged.connect(table.verticalScrollBar().setValue)
        table.horizontalHeader().sortIndicatorChanged.connect(self._follow_sort)
        self.horizontalHeader().sectionClicked.connect(self._sort)
        table.installEventFilter(self)
        table.viewport().installEventFilter(self)
        self.place()

    def place(self) -> None:
        """Lay the view over the table's first column, from the top of its header to the foot of its rows."""
        table = self.table
        header = table.horizontalHeader()
        self.setColumnWidth(0, table.columnWidth(0))
        self.horizontalHeader().setFixedHeight(header.height())
        self.setGeometry(table.viewport().x(), header.y(), table.columnWidth(0),
                         header.height() + table.viewport().height())

    def _column_resized(self, column: int, _old: int, _new: int) -> None:
        """Follow a new width of the table's first column."""
        if column == 0:
            self.place()

    def _dragged(self, column: int, _old: int, new: int) -> None:
        """Give the table's first column the width dragged on this view's header."""
        if column == 0 and new != self.table.columnWidth(0):
            self.table.setColumnWidth(0, new)

    def _keep_clear(self, current, _previous) -> None:
        """Scroll a current cell that lies partly under this view out from under it (Qt's frozen-column scrollTo)."""
        if not current.isValid() or current.column() == 0:
            return
        under = self.table.columnWidth(0) - self.table.columnViewportPosition(current.column())
        if under > 0:
            bar = self.table.horizontalScrollBar()
            bar.setValue(bar.value() - under)

    def _follow_sort(self, column: int, order: Qt.SortOrder) -> None:
        """Show the table's sort column and order on this view's header.

        A method of the view, not the header's own `setSortIndicator`: PySide
        cannot connect a signal to that slot of a header it did not make and
        prints an "addMetaMethod" warning each time it is tried.
        """
        self.horizontalHeader().setSortIndicator(column, order)

    def _sort(self, _column: int) -> None:
        """Sort the table by its first column, the other way round when it is sorted by it already."""
        header = self.table.horizontalHeader()
        again = header.sortIndicatorSection() == 0 and header.sortIndicatorOrder() == Qt.AscendingOrder
        self.table.sortByColumn(0, Qt.DescendingOrder if again else Qt.AscendingOrder)

    def eventFilter(self, watched, event) -> bool:
        """Lay the view again when the table or its viewport is resized or shown."""
        if event.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            self.place()
        return False


class MetadataTab(QWidget):
    """The survey's sites as a sortable, editable table; selecting a row sets `State.site`.

    Args:
        state: The shared `mt_workbench.gui.app.State`.
        parent (QWidget | None): Qt parent.
    """

    open_requested = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self._syncing = False
        self._shown: dict[tuple[str, str], str] = {}  # (site, column) -> the text loaded
        # (site, swap key) -> the tooltip of a tick box whose state the site's archive does not record
        self.marks: dict[tuple[str, str], str] = {}
        # the sites a Save builds again, one job at a time: (site, keys) waiting, the site whose job runs, and the
        # survey.yaml they belong to; then each finished site with whether its job ended well
        self._apply: list[tuple[str, set]] = []
        self._applying: tuple[str, set] | None = None
        self._apply_yaml: Path | None = None
        self._applied: list[tuple[str, set, bool]] = []
        # the derived sites and time stacks the finished rebuilds left with the old samples, and their commands
        self._stale: tuple[list[str], list[str]] = ([], [])
        self._stopped = False  # Cancel or Reset queue ended the rebuilds of the Save
        self._saved_tip = ""  # the status label's tooltip after the Save that started them
        self._wanted = None  # (selection, remote) to select again when its site's rebuild ends
        # site -> the record of its archive (`State.archive_records`) or the error its read raised, once per fill
        self._records: dict[str, ArchiveRecord | Exception] = {}
        self._recorded: dict[str, dict | None] = {}  # site -> the swaps its archive records, once per fill
        self._broken: set[str] = set()  # the sites whose archive file is there and does not open (`_recorded_of`)
        self._reread: set[str] = set()  # the sites whose archive was read while the window held a file open
        # where "New survey..." writes <name>/survey.yaml; the smoke test points it at a scratch folder
        self.surveys_dir = state.repo_root / "surveys"

        self.path_edit = QLineEdit(self)
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("no survey.yaml loaded")
        self.open_button = QPushButton("Open survey.yaml...", self)
        self.open_button.clicked.connect(self.open_requested.emit)
        self.new_button = QPushButton("New survey...", self)
        self.new_button.setToolTip("scripts/new_survey.py: a survey.yaml from a folder of site folders")
        self.new_button.clicked.connect(self.new_survey)
        self.import_button = QPushButton("Import site table...", self)
        self.import_button.setToolTip("a CSV or XLSX with a site column plus any editable column")
        self.import_button.clicked.connect(self._choose_site_table)
        self.save_button = QPushButton("Save survey.yaml", self)
        self.save_button.setToolTip("write the edited cells into the sites: block, nothing else")
        self.save_button.clicked.connect(self.save)
        self.add_button = QPushButton("Add sites", self)
        self.add_button.setToolTip("add the site folders under data_root that have no entry yet; a second "
                                   "deployment goes in its own folder (SA106_2); nothing else changes")
        self.add_button.clicked.connect(self.add_sites)
        self.check_button = QPushButton("Check", self)
        self.check_button.setToolTip("list what stops an ingest (STOP) and what to look at (WARN), site by site, "
                                     "as scripts/check_survey.py prints it")
        self.check_button.clicked.connect(self.run_check)
        self.rebuild_button = QPushButton("Rebuild archive", self)
        self.rebuild_button.clicked.connect(self.rebuild_archive)

        self.name_label, self.data_root_label, self.workspace_label = (QLabel("-", self) for _ in range(3))
        self.count_label, self.status_label, self.warning_label = (QLabel("", self) for _ in range(3))
        self.status_label.setWordWrap(True)  # a long message wraps instead of widening the window
        self.warning_label.setStyleSheet(f"color: {NOTICE_COLOUR}; font-weight: bold")
        self.warning_label.hide()

        header = QGridLayout()
        header.addWidget(QLabel("Survey file", self), 0, 0)
        header.addWidget(self.path_edit, 0, 1)
        header.addWidget(self.open_button, 0, 2)
        header.addWidget(self.new_button, 0, 3)
        for row, (text, label) in enumerate(
            [("Name", self.name_label), ("data_root", self.data_root_label),
             ("workspace", self.workspace_label)], start=1):
            header.addWidget(QLabel(text, self), row, 0)
            header.addWidget(label, row, 1, 1, 3)
        header.setColumnStretch(1, 1)
        edit_row = QHBoxLayout()
        edit_row.addWidget(self.import_button)
        edit_row.addWidget(self.save_button)
        edit_row.addWidget(self.add_button)
        edit_row.addWidget(self.check_button)
        edit_row.addWidget(self.rebuild_button)
        edit_row.addWidget(self.status_label, 1)

        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels([SWAPS[c][0] if c in SWAPS else c for c in COLUMNS])
        for key, (_label, tip) in SWAPS.items():
            self.table.horizontalHeaderItem(COLUMNS.index(key)).setToolTip(tip)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.setSortingEnabled(True)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemChanged.connect(lambda _item: self._show_pending())
        self.table.setItemDelegate(MarkDelegate(self.marks, self.table))  # a mark stays on a selected row
        self.table.setItemDelegateForColumn(COLUMNS.index("channels"),
                                            channels_column.ChannelsDelegate(state, self.table))
        self.site_column = FrozenSiteColumn(self.table)  # the site stays at the left edge when scrolled sideways

        self.check_label = QLabel("", self)
        self.check_label.setWordWrap(True)
        self.check_table = QTableWidget(0, len(CHECK_COLUMNS), self)
        self.check_table.setHorizontalHeaderLabels(CHECK_COLUMNS)
        self.check_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.check_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.check_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.check_table.verticalHeader().setVisible(False)
        self.check_table.horizontalHeader().setStretchLastSection(True)
        self.check_table.setMaximumHeight(180)
        self.check_table.cellDoubleClicked.connect(self._finding_selected)
        self._clear_check()

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.warning_label)
        layout.addLayout(edit_row)
        layout.addWidget(self.count_label)
        layout.addWidget(self.table)
        layout.addWidget(self.check_label)
        layout.addWidget(self.check_table)

        self.state.site_changed.connect(self.select_site)
        self.state.runner.job_finished.connect(self._job_finished)
        self.state.runner.queue_changed.connect(self._update_rebuild)  # a job started or ended
        self.state.archive_lock.changed.connect(self._lock_changed)  # a read a Save's rebuild waits for ended
        self.state.survey_changed.connect(self._survey_opened)  # drops the rebuilds a Save left waiting
        # a job of the queue that starts while a rebuild waits for the lock ends the claim (`_advance`)
        self.state.runner.job_started.connect(
            lambda _index: self._applying is None and self.state.archive_lock.let_go(self))
        self._set_enabled(False)

    # ------------------------------------------------------------ filling

    def reload(self) -> None:
        """Rebuild the table from `State.survey`, discarding unsaved edits."""
        survey = self.state.survey
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self._shown.clear()
        self.marks.clear()
        self._records.clear()
        self._recorded.clear()
        self._broken.clear()
        self._reread.clear()
        self.status_label.clear()
        self.status_label.setToolTip("")
        self._clear_check()
        self._set_enabled(survey is not None)
        if survey is None:
            self.count_label.setText("")
            return

        self.path_edit.setText(str(self.state.survey_yaml))
        self.name_label.setText(survey.name)
        self.data_root_label.setText(str(survey.data_root))
        self.workspace_label.setText(str(survey.workspace))
        script = rewriting_script(survey)
        self.warning_label.setText(
            f"survey.yaml is generated by {script}: regenerating will overwrite "
            "edits made here" if script else "")
        self.warning_label.setVisible(bool(script))

        raw_sites = self.state.raw_sites()
        sites = self.state.all_sites()
        entries = set(self.state.configured_sites())
        self.table.blockSignals(True)  # filling is not editing
        self.table.setRowCount(len(sites))
        for row, name in enumerate(sites):
            cfg = survey.site(name)
            for column, key in enumerate(COLUMNS):
                if key in ("site", "instrument"):
                    item = SortableItem(name if key == "site" else _instrument_text(survey, name))
                elif key in EDITABLE:
                    text = format_cell(key, getattr(cfg, key))
                    self._shown[(name, key)] = text
                    item = SortableItem(text, editable=True, number=key in NUMBERS)
                elif key == "channels":  # greyed when an archive holds the set it was built with
                    item = channels_column.cell(SortableItem, cfg.channels, survey.instrument_of(name),
                                                self.state.has_archive(name))
                    self._shown[(name, key)] = item.text()
                elif key == metadata_edit.ELECTRIC_GAIN:  # the EDL electric chain's declared gain: EDL rows only
                    item = metadata_edit.electric_gain_cell(SortableItem, cfg.electric_gain,
                                                            survey.instrument_of(name), self.state.has_archive(name),
                                                            name, survey.parent_of(name))
                    if item.flags() & Qt.ItemIsEditable:
                        self._shown[(name, key)] = item.text()
                elif key in SWAPS:  # a tick box: the site's merged value, false when unset
                    flag = bool(getattr(cfg, key))
                    item = SortableItem("")
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked if flag else Qt.Unchecked)
                    elsewhere = _swap_elsewhere(survey, name)
                    if elsewhere:  # shown greyed, as the site reads it; set on the recorded site
                        item.setFlags(item.flags() & ~Qt.ItemIsUserCheckable & ~Qt.ItemIsEnabled)
                        item.setForeground(QColor(DISABLED))
                        item.setToolTip(elsewhere)
                        if survey.bursts_parent(name) and name in entries:  # its own archive takes the swap
                            self._mark_burst(item, name, key, flag)
                    else:
                        self._shown[(name, key)] = flag
                        self._mark_swap(item, name, key, flag)
                elif key == "raw folder":
                    item = _yes_no(name in raw_sites)
                elif key == "archive":
                    item = self._archive_item(name, self.state.has_archive(name))
                elif key == DC_LEVEL:
                    item = _dc_level_cell(self._record_of(name) if self.state.has_archive(name) else None)
                elif key == "filters":
                    item = _yes_no(bool(cfg.filters))
                else:  # serial, firmware, start, end: header facts, read-only
                    item = SortableItem(getattr(cfg, key) or "-")
                if name not in entries:  # a folder with no entry: Save has no entry to write into
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable & ~Qt.ItemIsUserCheckable
                                  & ~(Qt.ItemIsEnabled if key in SWAPS else Qt.NoItemFlags))
                    item.setForeground(QColor(DISABLED))
                    item.setToolTip(NO_ENTRY_TIP)
                    self._shown.pop((name, key), None)
                self.table.setItem(row, column, item)
        self.table.setSortingEnabled(True)
        self.table.sortItems(0, Qt.AscendingOrder)
        self.table.resizeColumnsToContents()
        self.table.blockSignals(False)

        n_raw = sum(1 for s in sites if s in raw_sites)
        n_archive = sum(1 for s in sites if self.state.has_archive(s))
        self.count_label.setText(
            f"{len(sites)} sites - {n_raw} with a raw folder, {n_archive} with an MTH5 archive"
        )
        if self.state.site:
            self.select_site(self.state.site)

    def _set_enabled(self, loaded: bool) -> None:
        """Enable Import, Save and Add sites when a survey is loaded."""
        self.import_button.setEnabled(loaded)
        self.save_button.setEnabled(loaded)
        self.add_button.setEnabled(loaded)
        self.check_button.setEnabled(loaded)
        self._update_rebuild()

    def _update_rebuild(self) -> None:
        """Enable Rebuild archive for the selected site when it has an entry, raw data and an archive, and no job runs.

        A burst site's raw data is its recorded site's folder
        (`Survey.raw_site`), as scripts/ingest_site.py looks it up.
        """
        site, state = self.state.site, self.state
        survey = state.survey
        raw = None if site is None or survey is None else survey.raw_site(site)
        why = ("open a survey" if survey is None
               else "select a site in the table" if site is None
               else f"{site} has no entry yet: press Add sites" if site not in state.configured_sites()
               else f"no raw data folder for {raw}" if raw not in state.raw_sites()
               else "a job is running - wait for it to finish" if state.runner.running or self.applying()
               else f"{site} has no archive yet: Build MTH5 on the Time Series tab builds it"
               if not state.has_archive(site)
               else None)
        self.rebuild_button.setEnabled(why is None)
        self.rebuild_button.setToolTip(why or f"build the archive of {site} again from its raw data "
                                              f"(scripts/ingest_site.py --force), after a question")

    def _status(self, text: str, colour: str | None = None, tip: str = "") -> None:
        """Show a status message, optionally coloured, with `tip` as the label's tooltip."""
        self.status_label.setStyleSheet(f"color: {colour}" if colour else "")
        self.status_label.setText(text)
        self.status_label.setToolTip(tip)

    def _record_of(self, site: str) -> ArchiveRecord | Exception:
        """Return the record of a site's archive, or the error its read raised, taken once per fill of the table.

        The record comes from `State.archive_records`, which reads the file
        only when it changed since it was last read; the dc level cell and
        the swap marks of the row take it from here, so a fill opens each
        archive at most once. A failed read is held for this fill alone.
        """
        if site not in self._records:
            try:
                self._records[site] = self.state.archive_records.get(
                    self.state.archive_path(site), self.state.survey.name, site)
            except (OSError, KeyError) as exc:  # a partial file records nothing to compare
                self._records[site] = exc
        return self._records[site]

    def _recorded_of(self, site: str) -> dict | None:
        """Return the swaps a site's archive records (`_record_of`), once per fill of the table.

        None for a site with no archive (also while a job builds it), for an
        observatory, and for an archive file that does not open or holds no
        station of the site, as a job stopped while it wrote the file
        leaves it; such a site is listed in `_broken`. An archive that does
        not open while the window holds a file open (`State.archive_lock`)
        may be held by that read, with other HDF5 lock settings: it is read
        again when the lock is released (`_lock_changed`), and meanwhile
        counts as neither read nor broken.
        """
        if site not in self._recorded:
            recorded = None
            self._broken.discard(site)
            if self.state.has_archive(site) and self.state.survey.instrument_of(site) != OBSERVATORY:
                record = self._record_of(site)
                if isinstance(record, Exception):
                    if self.state.archive_lock.busy:
                        self._reread.add(site)
                        return None
                    logger.info(f"{site}: the archive does not open: {record}")
                    self._broken.add(site)
                else:
                    recorded = record.swaps
            self._recorded[site] = recorded
        return self._recorded[site]

    def _archive_item(self, site: str, archived: bool):
        """Build a row's archive cell: yes or no, marked in the notice colour when the file does not open.

        A marked cell has a tooltip that says what to do, Rebuild archive for
        a recorded site and a build from the parent for a derived one, and
        is listed in `marks` under (site, "archive").
        """
        item = _yes_no(archived)
        if archived:
            self._recorded_of(site)
        if archived and site in self._broken:
            parent = self.state.survey.parent_of(site)
            tip = (f"{site}: its data are incomplete. Build it again from {parent}'s data." if parent
                   else f"{site}: its data are incomplete. Select the site and press Rebuild archive.")
            item.setBackground(QColor(NOTICE_COLOUR))
            item.setToolTip(tip)
            self.marks[(site, "archive")] = tip
        else:
            self.marks.pop((site, "archive"), None)
        return item

    def _mark_burst(self, item, site: str, key: str, ticked: bool) -> None:
        """Mark a burst row's greyed box whose state, its recorded site's, differs from what its own archive records.

        A burst site is ingested with its recorded site's swap keys
        (`Survey.bursts_parent`), so a Save of the recorded site leaves the
        burst site's archive as it was until that site is built again.
        Unmarked, the box keeps the tooltip of `_swap_elsewhere`.
        """
        parent = self.state.survey.bursts_parent(site)
        tips = {flag: text.format(site=site, parent=parent) for flag, text in BURST_MARK_TIPS.items()}
        self._mark_swap(item, site, key, ticked, tips, _swap_elsewhere(self.state.survey, site) or "")

    def _mark_swap(self, item, site: str, key: str, ticked: bool, tips: dict | None = None, plain: str = "") -> None:
        """Mark a tick box whose state, as survey.yaml reads it, differs from what the site's archive records.

        What the archive records is taken once per fill of the table
        (`_recorded_of`); a site without an archive, or whose archive does
        not open (its archive cell is marked instead, `_archive_item`),
        gets no mark, and neither does a site whose rebuild after a Save is
        still to come (`_waiting`), since Rebuild archive is off until those
        rebuilds end. A marked cell takes the notice colour as its
        background and a tooltip from `SWAP_MARK_TIPS`, listed in `marks`
        (`MarkDelegate` keeps the colour on a selected row); an unmarked one
        loses both.

        Args:
            item (SortableItem): The tick box cell.
            site (str): Its site.
            key (str): "swap_e" or "swap_h".
            ticked (bool): The site's value as survey.yaml reads it.
            tips (dict | None): The tooltips by `ticked`; `SWAP_MARK_TIPS` when None.
            plain (str): The tooltip of the box when it is not marked.
        """
        recorded = None if site in self._waiting() else self._recorded_of(site)
        tip = (tips or SWAP_MARK_TIPS)[ticked]
        if recorded is not None and recorded[key] != ticked:
            item.setBackground(QColor(NOTICE_COLOUR))
            item.setToolTip(tip)
            self.marks[(site, key)] = tip
        else:
            item.setData(Qt.BackgroundRole, None)
            item.setToolTip(plain)
            self.marks.pop((site, key), None)

    # ------------------------------------------------------------ editing

    def pending(self) -> dict[str, dict]:
        """Collect the edited cells.

        Returns:
            dict[str, dict]: {site: {column: value}} for every editable cell
            whose value differs from the loaded one. A value of None drops
            the site's key (a blank or "-" cell, or channels or electric gain
            equal to the survey default), so the default applies again. A
            ticked swap box gives True; an unticked one None, or False when
            `defaults:` holds True.

        Raises:
            ValueError: If a number cell, including electric gain, does not
                parse; the message names the site and column.
        """
        edits: dict[str, dict] = {}
        for row in range(self.table.rowCount()):
            site = self.table.item(row, 0).text()
            for key in EDITABLE:
                item, shown = self.table.item(row, COLUMNS.index(key)), self._shown.get((site, key))
                if item is None or shown is None or item.text() == shown:
                    continue
                try:
                    value = parse_cell(key, item.text())
                except ValueError:
                    raise ValueError(f"{site} {key} {item.text()!r} is not a number: type the number alone, with "
                                     f"no unit") from None
                if value != parse_cell(key, shown):
                    edits.setdefault(site, {})[key] = value
            value = channels_column.edit(self.state.survey, self.table.item(row, COLUMNS.index("channels")),
                                         self._shown.get((site, "channels")), site)
            if value is not channels_column.UNCHANGED:  # a key is written only when it differs from the default
                edits.setdefault(site, {})["channels"] = value
            gain = self.table.item(row, COLUMNS.index(metadata_edit.ELECTRIC_GAIN))
            value = metadata_edit.electric_gain_edit(self.state.survey, site, gain.text() if gain else None,
                                                      self._shown.get((site, metadata_edit.ELECTRIC_GAIN)))
            if value is not channels_column.UNCHANGED:  # likewise for the electric gain
                edits.setdefault(site, {})[metadata_edit.ELECTRIC_GAIN] = value
            for key in SWAPS:  # a tick box: true is written, false removes the key (false is the default)
                item, shown = self.table.item(row, COLUMNS.index(key)), self._shown.get((site, key))
                ticked = item is not None and item.checkState() == Qt.Checked
                if shown is None or ticked == shown:
                    continue
                edits.setdefault(site, {})[key] = True if ticked else (False if self.state.survey.defaults.get(key)
                                                                       else None)
        return edits

    def _show_pending(self) -> None:
        """Show the number of unsaved changes, or the parse error."""
        try:
            n = sum(len(v) for v in self.pending().values())
        except ValueError as exc:
            self._status(str(exc), BAD_COLOUR)
            return
        self._status(f"{n} unsaved change(s) - press Save survey.yaml" if n else "")

    def _unsaved(self) -> int:
        """Return the number of unsaved changes; a cell that does not parse counts as one."""
        try:
            return sum(len(v) for v in self.pending().values())
        except ValueError:
            return 1

    def save(self) -> bool:
        """Write the changed cells into their sites' entries, then reopen the survey.

        One `survey_file.edit` call writes every edited site: only the lines
        of those entries change, a cell equal to the `defaults:` value
        removes the site's own key, and the file as it was is kept as
        survey.yaml.previous. A refused edit is shown in a box and the file
        is left as it was. A file another program holds open, or a
        read-only one, is tried `SAVE_TRIES` times, `SAVE_WAIT_S` apart,
        so the window waits about two seconds before the box says so.

        Returns:
            bool: True if the file was written.
        """
        survey, path = self.state.survey, self.state.survey_yaml
        if survey is None:
            return False
        try:
            edits = self.pending()
        except ValueError as exc:
            self._status(f"not saved: {exc}", BAD_COLOUR)
            return False
        if not edits:
            self._status("nothing to save")
            return False
        # a swap and the electric gain act at ingest: a site with an archive is built again after the Save
        ingest_keys = set(APPLIED)
        rebuilt = [s for s, values in edits.items() if set(values) & ingest_keys and self._archive_file(s)]
        if rebuilt and (self.state.runner.running or self.applying()):
            self._status(f"{', '.join(rebuilt)}: not saved while {self._running_words()} to end, then "
                         f"press Save survey.yaml again.", BAD_COLOUR)
            return False
        missing = [s for s in rebuilt if not self._raw_found(s)]
        if missing:
            self._status(f"{', '.join(missing)}: not saved, the raw data folder is not found. Connect the drive, "
                         f"then press Save survey.yaml again.", BAD_COLOUR)
            return False
        script = rewriting_script(survey)
        if script and not metadata_edit.ask_yes_no(
            self, "Save survey.yaml",
            f"{path.name} is generated by {script}.\n\nRegenerating it will "
            "overwrite the edits made here. Save anyway?",
        ):
            return False
        try:
            result = survey_file.edit(path, sites=edits, tries=SAVE_TRIES, wait_s=SAVE_WAIT_S)
        except Exception as exc:  # a refused edit or a malformed file is reported and left unwritten
            QMessageBox.critical(self, "Could not save", f"{path}\n\n{exc}")
            return False
        site, selection, remote = self.state.site, self.state.selection, self.state.remote
        self.state.open_survey(path)
        self.state.set_site(site)
        if not result.written:
            self._status(f"nothing written: {path.name} already reads as the table")
            return False
        n = sum(len(v) for v in edits.values())
        # the copy of the file as it was and every summary line, so a removed key and the value the site now takes
        # are seen, go in the label's tooltip and the console strip
        lines = [f"the file as it was: {result.previous.name}", *result.summary]
        for line in lines:
            logger.info(f"Save survey.yaml: {line}")
        jobs = self._needs_rebuild(rebuilt, edits)
        if not jobs:
            k = len(edits)
            self._status(f"Saved {n} change{'s' if n != 1 else ''} at {k} site{'s' if k != 1 else ''}.",
                         tip="\n".join(lines))
            return True
        self._apply, self._apply_yaml, self._applied = list(jobs), self.state.survey_yaml, []
        self._stale, self._stopped = ([], []), False
        self._saved_tip = "\n".join(lines)
        site, keys = jobs[0]
        self._status(f"Saved. {site}: applying the {self._what(keys)} to its data ...", tip=self._saved_tip)
        for waiting, _keys in jobs:  # the reopening marked them; no mark while their rebuild is to come
            self._refresh_archive_cells(waiting)
        self._advance()
        self._reselect(selection, remote)
        return True

    def _running_words(self) -> str:
        """Return the words naming what runs (the job by its label, the rebuilds of a Save, or a job) and what to wait for."""
        runner = self.state.runner
        job = runner.current_job() if runner.running else None
        if job is not None and job.status == RUNNING:
            return f"the job {job.label} runs. Wait for it"
        return "the rebuilds of the last Save run. Wait for them" if self.applying() else "a job runs. Wait for it"

    def _reselect(self, selection, remote) -> None:
        """Select again the window the survey's reopening cleared, so the tabs show its new samples after the job.

        A window of a site whose rebuild runs is requested at once: the
        segment store reads nothing while the job runs and loads it when the
        job ends (`State.archive_changed`). A window of a site still waiting
        for its rebuild is selected when that rebuild ends, so the window
        holds no file the job is about to replace; a remote still waiting is
        left out.

        Args:
            selection: (station, start, end) before the Save, or None.
            remote (str | None): The remote before the Save.
        """
        self._wanted = None
        if selection is None:
            return
        waiting = {site for site, _keys in self._apply}
        if selection[0] in waiting:
            self._wanted = (selection, remote)
            return
        self.state.set_selection(*selection)
        if remote and remote not in waiting:
            self.state.set_remote(remote)

    def _waiting(self) -> set[str]:
        """Return the sites of the open survey whose rebuild after a Save is still to come."""
        same = self._apply_yaml is not None and self.state.survey_yaml == self._apply_yaml
        return {site for site, _keys in self._apply} if same else set()

    def applying(self) -> bool:
        """Return whether a Save's rebuilds are running or waiting."""
        return self._applying is not None or bool(self._apply)

    def _archive_file(self, site: str) -> bool:
        """Return whether the site's archive file exists, also while a job builds it."""
        path = self.state.archive_path(site)
        return bool(path and path.exists())

    def _raw_found(self, site: str) -> bool:
        """Return whether a site's raw data folder (a burst site's is its recorded site's) is there now."""
        folder = self.state.raw_sites().get(self.state.survey.raw_site(site))
        return folder is not None and Path(folder).is_dir()

    def _needs_rebuild(self, sites: list[str], edits: dict) -> list[tuple[str, set]]:
        """Return the sites a Save builds again, each with the keys that need it.

        A swap key whose value, as the reopened survey.yaml reads it, equals
        what the archive records (`State.archive_records`, kept from the
        fill of the reopened table while the file is unchanged) needs no
        rebuild; one whose archive does not open does. The electric gain
        always does.

        Args:
            sites (list[str]): The edited sites with an archive and a key of `APPLIED`.
            edits (dict): The saved edits, {site: {key: value}}.

        Returns:
            list[tuple[str, set]]: (site, keys), in the order of `sites`.
        """
        out = []
        for site in sites:
            keys = set(edits[site]) & set(APPLIED)
            try:
                recorded = self.state.archive_records.get(self.state.archive_path(site), self.state.survey.name,
                                                          site).swaps
            except (OSError, KeyError):
                recorded = None
            if recorded is not None:
                reads = self.state.survey.site(site)
                keys = {key for key in keys if key not in SWAPS or bool(getattr(reads, key)) != recorded[key]}
            if keys:
                out.append((site, keys))
        return out

    @staticmethod
    def _what(keys: set) -> str:
        """Return "swap", "electric gain" or "swap and electric gain" for a set of `APPLIED` keys."""
        return " and ".join(dict.fromkeys(APPLIED[key] for key in sorted(keys, key=list(APPLIED).index)))

    def _advance(self) -> None:
        """Start the next rebuild of a Save when none of them runs and the runner is free.

        Called after a Save, after every job that ends and when the archive
        lock changes: a job of the Process tab's queue that runs meanwhile
        is waited for, and so is a read of an archive in flight
        (`State.archive_lock`), which would hold the file the job deletes; a
        survey opened in between drops the sites still waiting (their marks
        show on the swap boxes when the survey is opened again).

        While it waits for the lock the tab asks the holder to give it up
        (`ArchiveLock.wait_for`: a batch of the availability chart stops at
        its next archive) and holds the background readers back
        (`ArchiveLock.hold_back`), so the job starts at the first moment no
        reader holds a file open. The claim ends when the job has started,
        when a job of the queue starts and while it is waited for, when the
        sites waiting are dropped, and when the window closes
        (`stop_waiting`). A foreground reader, such as a click on a window,
        may still take the lock first. When the job cannot be started
        (`run_now` raises), the status line says so and the next site goes
        on.
        """
        if self._applying is not None or not self._apply:
            return
        if self.state.survey_yaml != self._apply_yaml:
            self._drop_apply()
            return
        lock = self.state.archive_lock
        if self.state.runner.running:
            lock.let_go(self)  # the claim is for the wait on the lock alone
            return  # the next job_finished calls this again
        if lock.busy:
            lock.wait_for(self)
            lock.hold_back(self)
            return  # the lock's release calls this again (`_lock_changed`)
        site, keys = self._applying = self._apply.pop(0)
        try:
            self.state.runner.run_now(f"{REBUILD} {site}", self.rebuild_command(site), station=site)
        except Exception as exc:  # no job: the site is not applying, and the next one goes on
            logger.info(f"{site}: the rebuild could not be started: {type(exc).__name__}: {exc}")
            self._applying = None
            self._applied.append((site, keys, False))
            self._status(f"{site}: the rebuild could not be started. The change is saved in survey.yaml.",
                         BAD_COLOUR, tip=self._saved_tip)
            if self._apply:
                QTimer.singleShot(0, self._advance)
            self._update_rebuild()
            return
        finally:
            lock.let_go(self)  # after the job has started: the background readers go on
        self._refresh_archive_cells(site)  # no archive and no mark while its job runs (`State.has_archive`)
        before = ""
        if self._applied:
            done, done_keys, ok = self._applied[-1]
            before = f"{done}: {self._what(done_keys)} applied. " if ok else f"{done}: not applied. "
        self._status(f"{'Saved. ' if not self._applied else before}{site}: applying the {self._what(keys)} to its "
                     f"data ...", tip=self._saved_tip)
        self._update_rebuild()

    def _drop_apply(self) -> None:
        """Drop the rebuilds of a Save still waiting after another survey was opened, and end the tab's claim."""
        if self._apply:
            logger.info(f"Save survey.yaml: another survey was opened, not built again: "
                        f"{', '.join(site for site, _keys in self._apply)}")
        self._apply = []
        self.state.archive_lock.let_go(self)

    def _survey_opened(self) -> None:
        """Drop the rebuilds still waiting for the lock or a job when another survey is opened."""
        if self._apply and self._applying is None and self.state.survey_yaml != self._apply_yaml:
            self._drop_apply()

    def stop_waiting(self) -> None:
        """End the claim on the archive lock of a rebuild still waiting; the window calls this when it closes.

        The sites still waiting are not built: their marks show on the swap
        boxes when the survey is opened again.
        """
        if self._apply:
            logger.info(f"Save survey.yaml: the window closed, not built again: "
                        f"{', '.join(site for site, _keys in self._apply)}")
        self._apply = []
        self.state.archive_lock.let_go(self)

    def _lock_changed(self) -> None:
        """Start a Save's next rebuild once the archive lock is free, after the slot that released it returns.

        The tab's claim (`_advance`) keeps the background readers off the
        lock during that turn of the event loop.
        """
        if self._apply and self._applying is None:
            QTimer.singleShot(0, self._advance)
        if self._reread and not self.state.archive_lock.busy:
            QTimer.singleShot(0, self._read_again)

    def _read_again(self) -> None:
        """Read again the archive and swap marks of the rows whose archive was read while a file was held open."""
        if self.state.archive_lock.busy:
            return  # the next release calls `_lock_changed` again
        sites, self._reread = self._reread, set()
        for site in sites:
            self._refresh_archive_cells(site)

    def _stale_note(self, site: str) -> tuple[list[str], list[str]]:
        """Return the derived and burst sites and the time stacks a rebuild of `site` leaves old, and their commands.

        A burst site (`bursts_of`) has an archive of its own, ingested with
        `site`'s settings, so it keeps the old exchange until it is built
        again with scripts/ingest_site.py --force.
        """
        survey, has = self.state.survey, self.state.has_archive
        derived = derived_sites(survey, site, has)
        stacked = member_stacks(survey, site, has)
        bursts = [name for name in survey.site_names() if survey.bursts_parent(name) == site and has(name)]
        names = [name for name, _command in derived] + bursts + stacked
        commands = [f"{name}: {command}" if command else f"{name}: derived from {site}" for name, command in derived]
        commands += [f"{name}: python scripts/ingest_site.py survey.yaml {name} --force" for name in bursts]
        commands += [f"{name}: python scripts/build_stack.py survey.yaml --recipe {name} --overwrite"
                     for name in stacked]
        return names, commands

    def _apply_finished(self, site: str, ok: bool) -> None:
        """Record one rebuild of a Save, then start the next one, or report them all when it was the last."""
        _site, keys = self._applying
        self._applying = None
        self._applied.append((site, keys, ok))
        wanted, self._wanted = self._wanted, None
        if wanted is not None and wanted[0][0] != site:
            self._wanted = wanted  # its site's rebuild is still to come
        elif wanted is not None and self.state.selection is None:
            self._reselect(*wanted)
        if ok:
            names, commands = self._stale_note(site)
            for line in commands:
                logger.info(f"{site} rebuilt, built again from it: {line}")
            self._stale[0].extend(names)
            self._stale[1].extend(commands)
        else:
            logger.info(f"{site}: the {self._what(keys)} is saved in survey.yaml and not in the data")
        if self.state.runner.cancelled:
            self._stop_apply()
        if self._apply:
            QTimer.singleShot(0, self._advance)  # after the runner has started any job of its own queue
            return
        self._report_end()

    def _stop_apply(self) -> None:
        """End the rebuilds of a Save after Cancel or Reset queue: the sites still waiting are not built.

        Reached at the end of a job: Cancel or Reset queue pressed while a
        rebuild job of the Save runs. Pressed while a rebuild still waits
        for the archive lock they stop nothing, and the rebuild starts at the
        next release. The rows of the sites not built are read again, so
        their swap boxes show the marks of
        what the file and the data hold, and a window waiting for its
        site's rebuild is selected again.
        """
        self._stopped = True
        dropped, self._apply = self._apply, []
        self.state.archive_lock.let_go(self)  # a claim of a rebuild waiting for the lock (`_advance`)
        self._applied.extend((site, keys, False) for site, keys in dropped)
        if dropped:
            logger.info(f"Save survey.yaml: stopped, not built again: {', '.join(site for site, _keys in dropped)}")
        for site, _keys in dropped:
            self._refresh_archive_cells(site)
        wanted, self._wanted = self._wanted, None
        if wanted is not None and self.state.selection is None:
            self._reselect(*wanted)

    def _report_end(self) -> None:
        """Show the status line after the last rebuild of a Save, with the commands of what it left old."""
        text, failed = self._end_line()
        tip = "\n".join(["to build again from the new data:", *self._stale[1]]) if self._stale[1] else ""
        self._status(text, BAD_COLOUR if failed else None, tip)
        self._update_rebuild()

    def _end_line(self) -> tuple[str, bool]:
        """Return the status line after the last rebuild of a Save, and whether a site's rebuild failed.

        The sites whose rebuild ended well are named first, then those that
        failed with what to do next: Rebuild archive while the site has an
        archive, Build MTH5 on the Time Series tab when the job left none.
        The derived sites and time stacks still holding the old samples are
        named last; their commands are in the label's tooltip.
        """
        done = [(s, keys) for s, keys, good in self._applied if good]
        failed = [s for s, _keys, good in self._applied if not good]
        words = []
        if done and not failed:
            sites = ", ".join(s for s, _keys in done)
            words.append(f"{sites}: {self._what(done[0][1]) if len(done) == 1 else 'changes'} applied. Process "
                         f"{'the site' if len(done) == 1 else 'the sites'} again for new results.")
        elif done:
            words.append(f"{', '.join(s for s, _keys in done)}: applied.")
        their = "its" if len(failed) == 1 else "their"
        if failed and self._stopped:
            words.append(f"{', '.join(failed)}: stopped, the change is saved but not in {their} data.")
        elif failed:
            words.append(f"{', '.join(failed)}: the change is saved but not in {their} data, and the console strip "
                         f"says why.")
        if failed:
            words.append(self._try_again(failed))
        names = self._stale[0]
        if names:
            listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            words.append(f"{listed} still {'holds' if len(names) == 1 else 'hold'} the old data.")
        return " ".join(words), bool(failed)

    def _try_again(self, sites: list[str]) -> str:
        """Return what to press for sites whose change is not in the data: Rebuild archive, or Build MTH5 without an archive."""
        kept = [s for s in sites if self.state.has_archive(s)]
        gone = [s for s in sites if s not in kept]
        if not gone:
            return f"Select {'the site' if len(kept) == 1 else 'each site'} and press Rebuild archive to try again."
        if not kept:
            return (f"{'Its' if len(gone) == 1 else 'Their'} data are gone: select {'it' if len(gone) == 1 else 'each'}"
                    f" on the Time Series tab and press Build MTH5.")
        return (f"{', '.join(kept)}: press Rebuild archive to try again. {', '.join(gone)}: the data are gone, press "
                f"Build MTH5 on the Time Series tab.")

    def _choose_site_table(self) -> None:
        """Ask for a site table file and import it."""
        start = str(self.state.survey_yaml.parent) if self.state.survey_yaml else ""
        path, _ = QFileDialog.getOpenFileName(self, "Import site table", start, metadata_edit.TABLE_FILTER)
        if path:
            self.import_site_table(path)

    def import_site_table(self, path) -> tuple[int, int]:
        """Merge a site table's columns into the table for the sites it matches.

        Each row goes through `merge_table_row` against the cells as shown:
        a latitude, longitude or elevation the site already shows is kept,
        and one that differs from the table's is named in the status line;
        every other column the file has is set. Rows of folders with no
        entry are left alone and named. The file is written by Save.

        Args:
            path: CSV or XLSX site table.

        Returns:
            tuple[int, int]: (sites matched, sites in the file).
        """
        try:
            rows, ignored = read_site_table(path)
        except (OSError, ValueError) as exc:
            self._status(f"not imported: {exc}", BAD_COLOUR)
            return 0, 0
        by_site = {self.table.item(r, 0).text(): r for r in range(self.table.rowCount())}
        entries = set(self.state.configured_sites())
        matched = [site for site in rows if site in by_site and site in entries]
        no_entry = [site for site in rows if site in by_site and site not in entries]
        missing = [site for site in rows if site not in by_site]
        n_changed, disagreements = 0, []
        self.table.setSortingEnabled(False)
        for site in matched:
            cells = {key: self.table.item(by_site[site], COLUMNS.index(key)) for key in rows[site]}
            shown = {}
            for key, item in cells.items():
                try:
                    shown[key] = parse_cell(key, item.text())
                except ValueError:  # a number cell typed wrong counts as no value
                    shown[key] = None
            values, disagree = merge_table_row(shown, rows[site])
            disagreements += [f"{site} {key} {rows[site][key]:g} in the table, {shown[key]:g} kept"
                              for key in disagree]
            n_changed += any(value != shown[key] for key, value in values.items())
            for key, value in values.items():
                cells[key].setText(format_cell(key, value))
        self.table.setSortingEnabled(True)
        text = (f"{len(matched)} of {len(rows)} sites matched: {len(matched) - n_changed} as in the file, "
                f"{n_changed} changed")
        text += f"; not a site with an entry: {', '.join(no_entry)} (press Add sites first)" if no_entry else ""
        text += f"; not in this survey: {', '.join(missing)}" if missing else ""
        text += f"; position kept where the table differs: {', '.join(disagreements)}" if disagreements else ""
        text += f"; ignored columns: {', '.join(ignored)}" if ignored else ""
        warn = missing or no_entry or disagreements or ignored
        self._status(text + " - Save survey.yaml writes them", BAD_COLOUR if warn else None)
        return len(matched), len(rows)

    def add_sites(self) -> bool:
        """Add the site folders that have no entry, after a question that lists them.

        Refused while the table holds unsaved edits, since the survey opens
        again when the job ends and the edits would be lost. The data folder
        is listed again, so a folder put there since the survey was opened
        counts. With no such folder, or with the data folder not found,
        nothing runs and the status line says why. Otherwise `metadata_edit.ask_yes_no` names the
        folders, and on Yes `metadata_edit.start_add_sites` runs
        scripts/new_survey.py again, as the command line re-run does.

        Returns:
            bool: True if the job was started.
        """
        if self.state.survey is None:
            return False
        n = self._unsaved()
        if n:
            self._status(f"{n} unsaved change(s): press Save survey.yaml first, or open the survey again to drop "
                         f"them, then Add sites", BAD_COLOUR)
            return False
        entries = set(self.state.configured_sites())
        try:  # read again: a folder put under data_root since the survey was opened counts
            found = self.state.survey.site_dirs()
        except OSError:  # data_root on a drive that is not connected
            self._status(f"data folder {self.state.survey.data_root} not found: connect the drive, or correct "
                         f"data_root in survey.yaml, then press Add sites", BAD_COLOUR)
            return False
        folders = sorted(site for site in found if site not in entries)
        # the burst sites new_survey.py will write beside them (names only: no file is opened here)
        bursts = list(self.state.survey.missing_burst_sites(found, read_rate=False)[0])
        if not folders and not bursts:
            self._status("nothing to add: every site folder has an entry")
            return False

        def listed(names):
            return ", ".join(names[:ADD_SHOWN]) + (f" and {len(names) - ADD_SHOWN} more"
                                                   if len(names) > ADD_SHOWN else "")

        parts = ([f"{len(folders)} site(s) that have a folder and no entry: {listed(folders)}"] if folders else [])
        parts += ([f"{len(bursts)} burst site(s): {listed(bursts)}"] if bursts else [])
        if not metadata_edit.ask_yes_no(self, "Add sites", f"Add {' and '.join(parts)}? Nothing else in the file "
                                                           f"changes."):
            return False
        if not metadata_edit.start_add_sites(self, self.state):
            return False
        self._status(f"adding {len(folders) + len(bursts)} site(s) ... (the log is in the console strip below)")
        return True

    def run_check(self) -> list:
        """List the findings of `mt_workbench.survey_check.check_survey` below the site table.

        The data folder is listed again, so a site folder put there since
        the survey was opened is found. One row per finding, in
        `survey_check.ORDER` (the stops first),
        with its level, site, name and message, the text
        scripts/check_survey.py --all prints; STOP rows red, WARN rows
        yellow. The line on the usual dipoles and the count line of the
        command stand above the list.

        Returns:
            list: The findings.
        """
        survey = self.state.survey
        if survey is None:
            return []
        findings = survey_check.check_survey(survey)  # lists the data folder itself, as the command does
        findings.sort(key=lambda f: survey_check.ORDER.index(f.name))  # stable: sites keep their order
        self.check_table.setRowCount(len(findings))
        for row, finding in enumerate(findings):
            colour = QColor(BAD_COLOUR if finding.level == survey_check.STOP else NOTICE_COLOUR)
            texts = (finding.level.upper(), finding.site or "", finding.name, finding.message)
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setForeground(colour)
                item.setToolTip(finding.message)
                self.check_table.setItem(row, column, item)
        self.check_table.resizeColumnsToContents()
        folders = {f.site for f in findings if f.name == "folder_without_entry"}
        self.check_label.setText(survey_check.usual_dipoles_text(survey) + "\n"
                                 + survey_check.count_line(findings, len(survey.site_names()) + len(folders)))
        self.check_label.show()
        self.check_table.setVisible(bool(findings))
        self._status("check done: double-click a finding to select its site" if findings else "check done")
        return findings

    def _clear_check(self) -> None:
        """Empty and hide the Check list."""
        self.check_table.setRowCount(0)
        self.check_table.hide()
        self.check_label.clear()
        self.check_label.hide()

    def _finding_selected(self, row: int, _column: int) -> None:
        """Select the site of a double-clicked finding in the site table (`State.set_site`)."""
        item = self.check_table.item(row, CHECK_COLUMNS.index("site"))
        if item is not None and item.text():
            self.state.set_site(item.text())

    def rebuild_command(self, site: str) -> list[str]:
        """Return the command line that rebuilds a site's archive: scripts/ingest_site.py <survey.yaml> SITE --force."""
        return [self.state.python_exe, self.state.script(INGEST_SCRIPT), str(self.state.survey_yaml), site, "--force"]

    def rebuild_archive(self) -> int | None:
        """Build the selected site's archive again from its raw data, after a question.

        Refused while the table holds unsaved edits, since the job reads
        survey.yaml as saved. The question says that the present archive is
        replaced and, for a
        site with declared filters, that its filtered variant is built again
        too, as scripts/ingest_site.py --force does. On Yes the command of
        `rebuild_command` starts at once on `state.runner`
        (`JobRunner.run_now`), as Build MTH5 does on the Time Series tab, and
        the status line follows it.

        Returns:
            int | None: The job's index, or None when nothing was started.
        """
        self._update_rebuild()
        site = self.state.site
        if not self.rebuild_button.isEnabled() or not site:
            return None
        n = self._unsaved()
        if n:  # the job reads survey.yaml as saved
            self._status(f"{n} unsaved change(s): press Save survey.yaml first, then Rebuild archive", BAD_COLOUR)
            return None
        variant = (" Its filtered variant is built again from the new archive too."
                   if self.state.survey.site(site).filters else "")
        derived = derived_rebuilds(self.state.survey, site, self.state.has_archive)
        derived = f"\n\nThen {derived}." if derived else ""
        if not metadata_edit.ask_yes_no(self, "Rebuild archive", f"Rebuild the archive of {site} from its raw data? "
                                                                 f"The present archive is replaced.{variant}{derived}"):
            return None
        index = self.state.runner.run_now(f"{REBUILD} {site}", self.rebuild_command(site), station=site)
        self._status(f"rebuilding {site}.h5 ... (the log is in the console strip below)")
        self._update_rebuild()
        return index

    def _refresh_archive_cells(self, site: str) -> None:
        """Read the archive and dc level cells of one row again; the other cells, edited or not, stay as they are.

        The record is taken from `State.archive_records` after a stat: a
        file the job built again, replaced or deleted is read again, and an
        unchanged one is taken as kept.
        """
        row = next((r for r in range(self.table.rowCount()) if self.table.item(r, 0).text() == site), None)
        if row is None or self.state.survey is None:
            return
        archived = self.state.has_archive(site)
        sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)  # the row stays where it is while its cells are replaced
        self.table.blockSignals(True)
        self._records.pop(site, None)  # the archive as the job left it
        self._recorded.pop(site, None)
        self.table.setItem(row, COLUMNS.index("archive"), self._archive_item(site, archived))
        self.table.setItem(row, COLUMNS.index(DC_LEVEL),
                           _dc_level_cell(self._record_of(site) if archived else None))
        burst = self.state.survey.bursts_parent(site) and site in self.state.configured_sites()
        for key in SWAPS:
            ticked = bool(getattr(self.state.survey.site(site), key))
            if (site, key) in self._shown:
                self._mark_swap(self.table.item(row, COLUMNS.index(key)), site, key, ticked)
            elif burst:
                self._mark_burst(self.table.item(row, COLUMNS.index(key)), site, key, ticked)
        self.table.blockSignals(False)
        self.table.setSortingEnabled(sorting)
        self._update_rebuild()

    def _job_finished(self, index: int, ok: bool) -> None:
        """Open what a New survey or Add sites job wrote, and report an Add sites or Rebuild archive job.

        A Rebuild archive job, from the button or from a Save, refreshes the
        archive and dc level cells and the swap marks of its site's row alone,
        so unsaved edits of the table are kept. A job that failed emits
        `State.archive_changed` here (the Time Series tab emits it after one
        that ended well), so the window drops what it held of the site. Any
        job's end lets the next rebuild of a Save start (`_advance`), except
        a job ended by Cancel or Reset queue, which ends the Save's
        rebuilds (`_stop_apply`).
        """
        metadata_edit.handle_new_survey_finished(self, self.state, index, ok)
        job = self.state.runner.jobs[index] if 0 <= index < len(self.state.runner.jobs) else None
        if job is not None and job.label.startswith(REBUILD):
            site = job.label[len(REBUILD):].strip()
            ours = self._applying is not None and self._applying[0] == site
            if ours and self.state.survey_yaml != self._apply_yaml:  # another survey was opened during the job
                self._applying, self._apply, ours = None, [], False
            self._refresh_archive_cells(site)
            if not ok:
                self.state.archive_changed.emit(site)
            if ours:
                self._apply_finished(site, ok)
                return
            self._status(f"rebuilt {site}.h5 from its raw data" if ok else
                         f"could not rebuild {site}.h5: the console strip says why", None if ok else BAD_COLOUR)
            QTimer.singleShot(0, self._advance)
            return
        if self.applying() and self._applying is None and self.state.runner.cancelled:
            self._stop_apply()  # the job a Save's rebuild was waiting for was cancelled
            self._report_end()
        elif self.applying():
            QTimer.singleShot(0, self._advance)
        if job is None or not ok or not metadata_edit.is_new_survey_job(job) \
                or not job.label.startswith(metadata_edit.ADD_SITES):
            return
        said = [line for line in job.output if line.startswith(("added ", "nothing to add"))]
        if any(" burst site(s): " in line for line in said):  # the sites' line and the burst sites' line
            said = ["; ".join(said)]
        self._status(said[-1] if said else "Add sites finished")

    def new_survey(self) -> None:
        """Show the New survey dialog, then run scripts/new_survey.py through `metadata_edit.start_new_survey`."""
        dialog = metadata_edit.NewSurveyDialog(self.surveys_dir, self)
        accepted, values, out = dialog.exec(), dialog.values(), dialog.out_path()
        dialog.deleteLater()
        if accepted:
            metadata_edit.start_new_survey(self, self.state, values, out)

    # ------------------------------------------------------------- slots

    def _selection_changed(self) -> None:
        """Set `State.site` from the selected row."""
        if self._syncing:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        item = self.table.item(rows[0].row(), 0)
        if item is not None:
            self.state.set_site(item.text())

    def select_site(self, name: str) -> None:
        """Select `name`'s row after another tab changes the site."""
        self._update_rebuild()
        if not name:
            return
        self._syncing = True
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, 0)
                if item is not None and item.text() == name:
                    self.table.selectRow(row)
                    break
        finally:
            self._syncing = False
