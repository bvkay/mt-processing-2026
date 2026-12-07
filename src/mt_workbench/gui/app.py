# -*- coding: utf-8 -*-
"""
Main window and shared application state

`State` holds the survey the window is showing (the `survey.yaml` path, the
`mt_workbench.survey.Survey` built from it and the selected site), the repo root
used as the working directory of every subprocess, and the Python executable
that runs the scripts. Tabs ask `State` for everything they need about the
survey, so opening a different survey is one signal and one `reload()` per
tab.

`State` holds the window's single `JobRunner`. Every tab queues on
`state.runner`, so the GUI runs one job at a time and an MTH5 file is open in
one process at a time; the Process tab's `queue_table.QueuePanel` lists every
job. Opening a survey with no basemap fetches one through
`site_map.fetch_basemap_if_missing`; a workspace not made yet (the default
`<survey dir>/work`, or a folder whose parent exists) is fetched into.
When the workspace and its parent folder are both missing
(`site_map.workspace_unreachable`: a wrong `workspace:` path or a drive not
connected), no basemap is fetched and `MainWindow.open_survey` names the folder
in the status bar and in a non-modal message box, so the window, and a test
that builds it, carry on.

`State` also carries what the Time Series tab and the QC tabs share:

* `selection`: the (station, start, end) UTC window clicked in the Time Series
  tree, or None; emitted on `selection_changed`.
* `remote`: the remote the QC is computed against, chosen on the Coherence
  tab and reset to None on every new station; emitted on `remote_changed`.
* `segment_store`: the `mt_workbench.gui.segment_store.SegmentStore` that loads the
  selected window and computes its QC off the GUI thread.
* `archive_lock`: the `ArchiveLock` that keeps the store's worker and the
  tree's archive reads from opening a file at the same time.
* `masks_reader`: the `mt_workbench.gui.masks_reader.MasksReader` that parses
  masks.yaml off the GUI thread when it changed, for the Process and
  Cross-powers tabs.
* `spans`: the `mt_workbench.gui.window_bar.SpanCache` of archive spans the
  Process and Cross-powers tabs' window bars share.
* `runs_cache`: the `mt_workbench.gui.availability_model.RunsCache` of each
  archive's runs, which the Stacks tab's availability chart and the Process
  tab's recipe picker read in, and the picker judges a base recipe's members
  from.
* `archive_records`: the `mt_workbench.gui.archive_records.ArchiveRecords`
  of each archive's dc levels and swaps, which the Metadata tab's table
  shows; kept, like `spans` and `runs_cache`, across a survey being opened
  again, and read again for a file that changed.
* `goto_time`: emitted by any tab to put the Time Series view on a moment.
* `archive_changed`: emitted when a site's archive is built, replaced or
  deleted. `State` itself emits it when a scripts/ingest_site.py job of a
  site starts, and the Time Series and Metadata tabs when one ends. While
  that job runs, `has_archive` answers False for its site, so no tab opens
  the file the job is writing. On the signal the segment store drops what
  it holds of the site and loads the selection again when the site is its
  station or its remote (`_forget_archive`).

`request_qc()` asks the store for the selection with the current remote and
window ladder.

`MainWindow` is a QTabWidget over eleven tabs in this order (QC
first: Metadata, Time Series, Spectra, Spectrogram, Coherence; then Filter
Data, Cross-powers, Stacks, Process, View EDIs, View tensors), with a status bar, a File menu and,
below the tabs in a vertical `QSplitter`, the `console.ConsoleStrip` showing
the runner's log, loguru output and `qc_started` messages. The Stacks tab
hands its work to the Process tab: Build archive queues through
`ProcessTab.queue_stack`, Use in Process calls `use_recipe`, a saved recipe
reloads the Process tab's recipe picker, and the picker's "edit in Stacks
tab..." calls `edit_recipe`.

The Stacks tab is built and wired in every window but its tab is hidden
unless the window is asked for it (`MainWindow(show_stacks=True)`, the
``--stacks`` option of ``python -m mt_workbench``, or the environment variable
``MT_WORKBENCH_STACKS=1``); `edit_recipe` shows it before switching to it.
Hidden, the tab is dormant (`StacksTab(active=False)`): `reload_tabs` skips
it, and its chart reads no archive, computes no row and starts no thread.
`show_stacks_tab` (called by `edit_recipe`) shows it and, the first time,
reloads it for the open survey; from then on it works as in a window asked
for it. The Process tab's recipe picker reads the runs it judges a base
recipe from itself (`stack_builder.StackBuilder`), so its commands do not
wait on the Stacks tab.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

import pandas as pd
from loguru import logger
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QSplitter, QTabWidget

from mt_workbench.ingest import variant_path, variant_ready
from mt_workbench.survey import OBSERVATORY, Survey
from mt_workbench.gui.archive_records import ArchiveRecords
from mt_workbench.gui.availability_model import RunsCache
from mt_workbench.gui.console import ConsoleStrip, LoguruQtSink
from mt_workbench.gui.jobs import JobRunner, ingested_site
from mt_workbench.gui.masks_reader import MasksReader
from mt_workbench.gui.reader import ArchiveLock
from mt_workbench.gui.segment_store import SegmentStore
from mt_workbench.gui.site_map import fetch_basemap_if_missing, workspace_unreachable
from mt_workbench.gui.window_bar import SpanCache

# the environment variable that shows the Stacks tab when set to "1" (`stacks_wanted`)
STACKS_ENV = "MT_WORKBENCH_STACKS"


def stacks_wanted(show_stacks: bool | None = None) -> bool:
    """Return whether the window shows its Stacks tab.

    Args:
        show_stacks (bool | None): The caller's choice; None defers to the
            environment variable `STACKS_ENV` ("1" shows the tab).

    Returns:
        bool: True to show the tab.
    """
    if show_stacks is not None:
        return bool(show_stacks)
    return os.environ.get(STACKS_ENV, "").strip() == "1"

# src/mt_workbench/gui/app.py -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
# stem of a filtered variant (`<site>_f<hash>.h5`, `mt_workbench.ingest.variant_path`);
# such a file is another archive of the site named before the `_f<hash>`
_VARIANT_SUFFIX = re.compile(r"_f[0-9a-f]{8}$")


class State(QObject):
    """Survey, site, selection and job queue shared by every tab.

    Emits `survey_changed` and `site_changed` when either changes, and
    `selection_changed`, `remote_changed`, `goto_time` and `archive_changed`
    for the QC tabs.

    Args:
        repo_root (Path | str): Repository root, the working directory of
            every script run. Defaults to the root above this package.
        parent (QObject | None): Qt parent.
    """

    survey_changed = Signal()
    site_changed = Signal(str)
    selection_changed = Signal(object)  # (station, start, end) or None
    remote_changed = Signal(object)  # the remote's name, or None
    goto_time = Signal(object)  # a pd.Timestamp the Time Series tab should show
    archive_changed = Signal(str)  # a site's archive was built or deleted: the tree and chooser look again

    def __init__(self, repo_root: Path | str = REPO_ROOT, parent=None):
        super().__init__(parent)
        self.repo_root = Path(repo_root)
        self.python_exe = sys.executable
        # the queue the whole window shares: one job at a time
        self.runner = JobRunner(self.repo_root, self)
        self.survey_yaml: Path | None = None
        self.survey: Survey | None = None
        self.site: str | None = None
        self._raw_sites: dict[str, Path] | None = None
        # the selected window, its remote, and the in-process worker that reads
        # and QCs it; the lock keeps that worker and the tree's reads apart
        self.selection: tuple[str, pd.Timestamp, pd.Timestamp] | None = None
        self.remote: str | None = None
        self.archive_lock = ArchiveLock(self)
        self.segment_store = SegmentStore(self, self)
        self.masks_reader = MasksReader(self, self)
        self.spans = SpanCache()  # archive spans for every window bar, kept across survey reloads
        self.runs_cache = RunsCache()  # archive runs for the Stacks chart and the recipe picker, kept likewise
        self.archive_records = ArchiveRecords()  # the dc levels and swaps the Metadata table shows, kept likewise
        # a site whose archive a job is building has none until the job ends
        self.runner.job_started.connect(self._job_started)
        self.archive_changed.connect(self._forget_archive)

    # ------------------------------------------------------------ survey

    def open_survey(self, path: str | Path, fetch_basemap: bool = True) -> None:
        """Load a survey.yaml and tell every tab to reload.

        Clears the site, the selection, the remote and the segment store, then
        fetches a basemap if the workspace has none.

        Args:
            path (str | Path): The survey YAML to open.
            fetch_basemap (bool): False skips the basemap fetch, as for a
                workspace folder New survey could not make
                (`metadata_edit.handle_new_survey_finished`).
        """
        self.survey_yaml = Path(path).resolve()
        self.survey = Survey.from_yaml(self.survey_yaml)
        self.site = None
        self._raw_sites = None
        self.segment_store.clear()
        self.selection, self.remote = None, None
        self.selection_changed.emit(None)
        self.survey_changed.emit()
        if fetch_basemap:
            fetch_basemap_if_missing(self)  # no <workspace>/basemap.json: run fetch_basemap.py now

    def set_site(self, name: str | None) -> None:
        """Set the selected site and emit `site_changed` if it differs."""
        if name != self.site:
            self.site = name or None
            self.site_changed.emit(self.site or "")

    # --------------------------------------------------------- selection

    def set_selection(self, station: str, start, end) -> None:
        """Make a window clicked in the tree the selection and request its QC.

        On a change of station the remote is reset to None, so the segment QC
        runs on the local pairs; while the station stays the same, a remote
        picked on the Coherence tab is kept. The station also becomes `site`,
        so the Process and Filter Data tabs follow the tree.

        Args:
            station (str): Station name.
            start: Window start, anything `pd.Timestamp` accepts (UTC).
            end: Window end, anything `pd.Timestamp` accepts (UTC).
        """
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        if self.selection is None or station != self.selection[0]:
            # the segment QC runs on the local pairs by default; the remote
            # pairs, which separate a dead coil from a quiet field, are
            # switched on from the Coherence tab. The Process tab presets the
            # station's declared remote.
            self.remote = None
        self.selection = (station, start, end)
        self.set_site(station)
        self.selection_changed.emit(self.selection)
        self.request_qc()

    def set_remote(self, remote: str | None) -> None:
        """Set the remote chosen on the Coherence tab and request the QC against it.

        Args:
            remote (str | None): Remote station name, or None for local pairs.
        """
        remote = remote or None
        if remote != self.remote:
            self.remote = remote
            self.remote_changed.emit(remote)
            self.request_qc()

    def request_qc(self) -> bool:
        """Request the selection's QC with the current remote and window ladder.

        Returns:
            bool: The store's answer to the request; False when there is no
            selection.
        """
        if self.selection is None:
            return False
        station, start, end = self.selection
        store = self.segment_store
        return store.request(station, start, end, self.remote, store.win_s, store.step_s)

    # ------------------------------------------------------- survey facts

    def raw_sites(self) -> dict[str, Path]:
        """Map each site to its raw data folder.

        Uses `Survey.site_dirs()` and caches the result per survey. An
        unreachable `data_root` (for example an unplugged external drive)
        gives an empty mapping.

        Returns:
            dict[str, Path]: Site name to raw data folder.
        """
        if self.survey is None:
            return {}
        if self._raw_sites is None:
            try:
                self._raw_sites = self.survey.site_dirs()
            except OSError:
                # data_root on an external drive that is not plugged in
                self._raw_sites = {}
        return self._raw_sites

    def configured_sites(self) -> list[str]:
        """Sites named in the YAML `sites:` block."""
        if self.survey is None:
            return []
        return list((self.survey.config.get("sites") or {}).keys())

    def all_sites(self) -> list[str]:
        """Every site of the survey: configured plus raw folders found."""
        return sorted(set(self.configured_sites()) | set(self.raw_sites()))

    def _product_site(self, name: str) -> bool:
        """True for a declared derived site, burst site or observatory: an archive no raw folder holds."""
        survey = self.survey
        entry = (survey.config.get("sites") or {}).get(name) or {}
        return bool(survey.parent_of(name) or survey.bursts_parent(name) or entry.get("instrument") == OBSERVATORY)

    def recorded_sites(self) -> list[str]:
        """List the recorded sites: every raw folder found, and every declared recorded site with an archive.

        A declared site that is not derived, a burst site or an
        observatory counts when its raw archive exists, so a survey whose
        `data_root` is stale or on a drive not plugged in still lists the
        sites it has archives of. A raw folder not declared counts as
        before; an archive not declared (a stack) does not.

        Returns:
            list[str]: Sorted site names.
        """
        if self.survey is None:
            return []
        archived = {n for n in self.configured_sites() if not self._product_site(n) and self.has_archive(n)}
        return sorted(set(self.raw_sites()) | archived)

    def station_choices(self) -> list[tuple[str, str]]:
        """List the sites the Process tab may process as the station.

        The recorded sites (`recorded_sites`) and the declared derived and
        burst sites that have an archive. An observatory is left out: it
        records the magnetic field only and is a remote. A site with no raw
        folder is labelled with its kind (`archive_kind`), as
        "A01  (archive)", so a survey whose raw folders are present lists
        its recorded sites as before.

        Returns:
            list[tuple[str, str]]: (display label, site name) pairs, sorted by name.
        """
        if self.survey is None:
            return []
        names = set(self.recorded_sites())
        names |= {n for n in self.configured_sites()
                  if (self.survey.parent_of(n) or self.survey.bursts_parent(n)) and self.has_archive(n)}
        raw = self.raw_sites()
        return [(n if n in raw else f"{n}  ({self.archive_kind(n)})", n) for n in sorted(names)]

    def archive_dir(self) -> Path | None:
        """`<workspace>/mth5`, or None with no survey open."""
        return None if self.survey is None else self.survey.workspace / "mth5"

    def archive_path(self, site: str) -> Path | None:
        """`<workspace>/mth5/<site>.h5`, or None with no survey open."""
        d = self.archive_dir()
        return None if d is None else d / f"{site}.h5"

    def has_archive(self, site: str) -> bool:
        """True if the site's raw archive exists and no running job is building it (`JobRunner.ingesting`).

        scripts/ingest_site.py --force deletes the archive and writes the new
        one at the same path, so the file is partial while its job runs and
        a window that held it open would make the job fail.
        """
        p = self.archive_path(site)
        return bool(p and p.exists()) and self.runner.ingesting() != site

    def _job_started(self, index: int) -> None:
        """Emit `archive_changed` for the site a starting scripts/ingest_site.py job builds."""
        site = ingested_site(self.runner.jobs[index].argv) if 0 <= index < len(self.runner.jobs) else None
        if site:
            self.archive_changed.emit(site)

    def _forget_archive(self, site: str) -> None:
        """Drop the segment store's data of a site whose archive changed, and load the selection again.

        The store is cleared when it holds, runs or waits for a load of the
        site as the station or the remote, or when the selection names it.
        The selection is then requested again when its station has an
        archive, so the tabs show the new samples; while a job builds that
        archive, the request waits for the end of the job, which emits
        `archive_changed` again.

        Args:
            site (str): The site whose archive was built, replaced or deleted.
        """
        store = self.segment_store
        held = {name for p in (store.params, store._running, store._pending) if p for name in (p.station, p.remote)}
        selected = self.selection is not None and site in (self.selection[0], self.remote)
        if site not in held and not selected:
            return
        store.clear()
        if selected and self.has_archive(self.selection[0]):
            self.request_qc()

    def processing_archive(self, site: str, use_filters: bool = True) -> tuple[Path | None, bool]:
        """Return the archive processing would read for `site`.

        Returns the filtered variant (`mt_workbench.ingest.variant_path`) when
        `use_filters` is set and the variant is ready
        (`mt_workbench.ingest.variant_ready`: built and current for the filters
        `filters.yaml` declares), otherwise the raw archive (`archive_path`).
        The lookup has no side effects; variants are built by
        `mt_workbench.ingest.build_variant`, called from `scripts/process_rr.py` and
        the stack builder.

        Args:
            site (str): Site name.
            use_filters (bool): Prefer the filtered variant when it is ready.

        Returns:
            tuple[Path | None, bool]: The archive path and whether it is the
            filtered variant.
        """
        raw = self.archive_path(site)
        if use_filters and self.survey is not None and variant_ready(self.survey, site):
            return variant_path(self.survey, site), True
        return raw, False

    def archived_sites(self) -> list[str]:
        """List every `<workspace>/mth5/*.h5` stem, raw site or not.

        Filtered variants (``<site>_f<hash>.h5``) are left out, since each is
        another archive of the site named before the `_f<hash>`.

        Returns:
            list[str]: Sorted archive stems.
        """
        d = self.archive_dir()
        if d is None or not d.exists():
            return []
        return sorted(p.stem for p in d.glob("*.h5") if not _VARIANT_SUFFIX.search(p.stem))

    def stacked_remotes(self) -> list[str]:
        """List the archives with no raw folder (`archive_kind`).

        Stacks, observatories, derived and burst sites, and declared sites
        whose raw folder is not found under `data_root`.

        Returns:
            list[str]: Sorted archive stems.
        """
        raw = self.raw_sites()
        return [s for s in self.archived_sites() if s not in raw]

    def remote_choices(self, site: str | None) -> list[tuple[str, str]]:
        """List the remotes available to `site`: raw sites plus stacked archives.

        Every tab that takes a remote uses this list. It has no single-station
        entry; the GUI processes remote reference only.

        A burst site (`Survey.bursts_parent`) is offered only the remotes at
        its own sample rate (`Survey.sample_rate_of`), and any other site no
        burst site: a run of a pair at two rates is refused, and a burst
        site's runs are read on a grid of its bursts alone. Every other
        remote stays offered whatever its rate, as before: a recorded site
        is still offered a derived 1 Hz site or an observatory, and the
        refusal of that pair names the derived site to process instead.

        Args:
            site (str | None): The local site, left out of the list.

        Returns:
            list[tuple[str, str]]: (display label, remote name) pairs.
        """
        out = [(n, n) for n in sorted(self.raw_sites()) if n != site]
        out += [(f"{n}  ({self.archive_kind(n)})", n) for n in self.stacked_remotes() if n != site]
        survey = self.survey
        if site and survey is not None:
            if survey.bursts_parent(site):
                rate = survey.sample_rate_of(site)
                out = [(d, n) for d, n in out if math.isclose(survey.sample_rate_of(n), rate, rel_tol=1e-9)]
            else:
                out = [(d, n) for d, n in out if not survey.bursts_parent(n)]
        return out

    def archive_kind(self, name: str) -> str:
        """Describe an archive with no raw folder, for the station and remote lists.

        Args:
            name (str): Archive stem.

        Returns:
            str: "derived from <parent>, <rate> Hz" for a derived site,
            "bursts of <site>, <rate> Hz" for a burst site, "observatory,
            <rate> Hz" for an INTERMAGNET entry, "archive" for another
            declared site (a recorded site whose raw folder is not found
            under `data_root`), else "stack".
        """
        if self.survey is None:
            return "stack"
        parent = self.survey.parent_of(name)
        bursts = self.survey.bursts_parent(name)
        rate = self.survey.sample_rate_of(name)
        if parent:
            return f"derived from {parent}, {rate:g} Hz"
        if bursts:
            return f"bursts of {bursts}, {rate:g} Hz"
        if ((self.survey.config.get("sites") or {}).get(name) or {}).get("instrument") == OBSERVATORY:
            return f"observatory, {rate:g} Hz"
        if name in self.survey.site_names():
            return "archive"
        return "stack"

    def default_remote(self, site: str | None) -> str | None:
        """`survey.yaml`'s declared remote for `site`, if it is a usable one.

        A burst site that declares no remote of its own takes the burst
        site of its recorded site's remote (`Survey.bursts_parent`), when
        one is declared: a 24 kHz local needs a 24 kHz remote.
        """
        if self.survey is None or not site:
            return None
        remote = self.survey.site(site).remote
        parent = self.survey.bursts_parent(site)
        if not remote and parent:
            recorded = self.survey.site(parent).remote
            remote = next((name for name in self.survey.site_names()
                           if recorded and self.survey.bursts_parent(name) == recorded), None)
        if not remote:
            return None
        return remote if any(remote == n for _d, n in self.remote_choices(site)) else None

    def filters_yaml(self) -> Path | None:
        """`<survey>/filters.yaml`, whether or not it exists yet."""
        return None if self.survey_yaml is None else self.survey_yaml.parent / "filters.yaml"

    def reference_edis_yaml(self) -> Path | None:
        """`<survey>/reference_edis.yaml`, whether or not it exists yet."""
        return None if self.survey_yaml is None else self.survey_yaml.parent / "reference_edis.yaml"

    def qc_dir(self) -> Path | None:
        """`<workspace>/qc`, or None with no survey open."""
        return None if self.survey is None else self.survey.workspace / "qc"

    def tf_dir(self) -> Path | None:
        """`<workspace>/tf`, or None with no survey open."""
        return None if self.survey is None else self.survey.workspace / "tf"

    def script(self, name: str) -> str:
        """Absolute path of a script in `scripts/`."""
        return str(self.repo_root / "scripts" / name)


class MainWindow(QMainWindow):
    """Tabbed launcher and viewer window over one survey and one job queue.

    Args:
        survey_yaml (str | Path | None): Survey to open on start.
        parent (QWidget | None): Qt parent.
        show_stacks (bool | None): Show the Stacks tab; None defers to
            `STACKS_ENV` (`stacks_wanted`). Hidden, the tab is still built
            and wired to the Process tab, and dormant until
            `show_stacks_tab`.
    """

    def __init__(self, survey_yaml: str | Path | None = None, parent=None, show_stacks: bool | None = None):
        super().__init__(parent)
        # imported here so `app.py` stays importable from a tab module
        from mt_workbench.gui.tabs.coherence import CoherenceTab
        from mt_workbench.gui.tabs.crosspower import CrossPowerTab
        from mt_workbench.gui.tabs.edis import EdiTab
        from mt_workbench.gui.tabs.filters import FiltersTab
        from mt_workbench.gui.tabs.metadata import MetadataTab
        from mt_workbench.gui.tabs.process import ProcessTab
        from mt_workbench.gui.tabs.spectra import SpectraTab
        from mt_workbench.gui.tabs.spectrogram import SpectrogramTab
        from mt_workbench.gui.tabs.stacks import StacksTab
        from mt_workbench.gui.tabs.tensors import TensorTab
        from mt_workbench.gui.tabs.timeseries import TimeSeriesTab

        self.setWindowTitle("mt-workbench")
        # the non-modal box `open_survey` shows for a workspace it cannot reach, or None
        self.workspace_notice: QMessageBox | None = None
        self.state = State()

        self.tabs = QTabWidget(self)
        self.metadata_tab = MetadataTab(self.state, self)
        self.timeseries_tab = TimeSeriesTab(self.state, self)
        self.process_tab = ProcessTab(self.state, self)
        self.spectra_tab = SpectraTab(self.state, self)
        self.spectrogram_tab = SpectrogramTab(self.state, self)
        self.coherence_tab = CoherenceTab(self.state, self)
        self.filters_tab = FiltersTab(self.state, self)
        self.edis_tab = EdiTab(self.state, self)
        self.tensors_tab = TensorTab(self.state, self)
        self.crosspower_tab = CrossPowerTab(self.state, self)
        stacks_shown = stacks_wanted(show_stacks)
        self.stacks_tab = StacksTab(self.state, self, active=stacks_shown)  # hidden, it does no work
        # tab order: QC tabs, then filters, then processing, then EDIs, then the inter-site tensors
        self.tabs.addTab(self.metadata_tab, "Metadata")
        self.tabs.addTab(self.timeseries_tab, "Time Series")
        self.tabs.addTab(self.spectra_tab, "Spectra")
        self.tabs.addTab(self.spectrogram_tab, "Spectrogram")
        self.tabs.addTab(self.coherence_tab, "Coherence")
        self.tabs.addTab(self.filters_tab, "Filter Data")
        self.tabs.addTab(self.crosspower_tab, "Cross-powers")
        self.tabs.addTab(self.stacks_tab, "Stacks")
        self.tabs.addTab(self.process_tab, "Process")
        self.tabs.addTab(self.edis_tab, "View EDIs")
        self.tabs.addTab(self.tensors_tab, "View tensors")
        self.tabs.setTabVisible(self.tabs.indexOf(self.stacks_tab), stacks_shown)

        self.metadata_tab.open_requested.connect(self.choose_survey)
        self.timeseries_tab.processing_window_selected.connect(self.use_processing_window)
        self.process_tab.show_edi_requested.connect(self.show_edi)
        self.stacks_tab.build_requested.connect(self.process_tab.queue_stack)
        self.stacks_tab.use_in_process_requested.connect(self.use_recipe)
        self.stacks_tab.recipe_saved.connect(lambda _name: self.process_tab.stack_builder.reload())
        # the chart's reads land in State.runs_cache, from which the picker judges a base recipe's members
        self.stacks_tab.chart.rows_changed.connect(self.process_tab.stack_builder.refresh)
        self.process_tab.stack_builder.edit_requested.connect(self.edit_recipe)
        self.state.survey_changed.connect(self.reload_tabs)
        self.state.goto_time.connect(lambda _t: self.tabs.setCurrentWidget(self.timeseries_tab))

        # the console strip: under the tabs in a splitter (console.py)
        self.console = ConsoleStrip(self)
        self._console_sink = LoguruQtSink()
        self._console_sink.line_written.connect(self.console.append, Qt.QueuedConnection)
        self._log_sink_id = logger.add(
            self._console_sink.write, level="INFO", format="{time:HH:mm:ss} | {name} | {message}"
        )
        self.state.runner.log_line.connect(self.console.append)
        self.state.segment_store.qc_started.connect(
            lambda message: self.console.append(f"[segment] {message}"))
        self.console_splitter = QSplitter(Qt.Vertical, self)
        self.console_splitter.addWidget(self.tabs)
        self.console_splitter.addWidget(self.console)
        self.console_splitter.setStretchFactor(0, 1)
        self.console_splitter.setStretchFactor(1, 0)
        self.console_splitter.setSizes([800, self.console.sizeHint().height()])
        self.setCentralWidget(self.console_splitter)

        self._build_menu()
        self.statusBar().showMessage("no survey loaded - File > Open survey...")
        self.resize(1280, 860)

        if survey_yaml:
            self.open_survey(survey_yaml)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        open_action = QAction("&Open survey...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.choose_survey)
        file_menu.addAction(open_action)
        file_menu.addSeparator()
        quit_action = QAction("&Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

    # ------------------------------------------------------------- slots

    def choose_survey(self) -> None:
        """Ask for a survey.yaml with a file dialog and open it."""
        start_dir = str(self.state.survey_yaml.parent if self.state.survey_yaml
                        else self.state.repo_root / "surveys")
        path, _ = QFileDialog.getOpenFileName(
            self, "Open survey.yaml", start_dir, "Survey config (*.yaml *.yml);;All files (*)"
        )
        if path:
            self.open_survey(path)

    def open_survey(self, path: str | Path) -> None:
        """Open a survey, reporting a load error or a workspace it cannot reach.

        A load error shows in a message box and the status bar. A workspace
        whose folder and parent folder are both missing
        (`site_map.workspace_unreachable`) is named in the status bar and in
        a non-modal box (`workspace_notice`), so nothing waits on it; a
        workspace that is only not made yet opens as any other.

        Args:
            path (str | Path): The survey YAML to open.
        """
        try:
            self.state.open_survey(path)
        except Exception as exc:  # a bad YAML should not kill the window
            QMessageBox.critical(self, "Could not open survey", f"{path}\n\n{exc}")
            self.statusBar().showMessage(f"could not open {path}: {exc}")
            return
        survey = self.state.survey
        self.close_workspace_notice()
        if workspace_unreachable(survey):
            self.statusBar().showMessage(
                f"{survey.name}: workspace folder {survey.workspace} does not exist, nor its parent folder")
            where = (f"Check `workspace:` in {self.state.survey_yaml}, or connect the drive it is on."
                     if survey.config.get("workspace") else
                     f"It is the default <survey dir>/work of {self.state.survey_yaml}.")
            self.show_workspace_notice(
                "Workspace folder not found",
                f"The workspace folder of {survey.name} does not exist, nor its parent folder:\n\n"
                f"{survey.workspace}\n\nNo MTH5 archive, transfer function or basemap can be found there, "
                f"and no basemap is fetched. {where}",
            )
            return
        self.show_survey_status()

    def show_survey_status(self) -> None:
        """Put the usual "<name>: <n> sites, data_root ..., workspace ..." line in the status bar."""
        survey = self.state.survey
        self.statusBar().showMessage(
            f"{survey.name}: {len(self.state.all_sites())} sites, "
            f"data_root {survey.data_root}, workspace {survey.workspace}"
        )

    def show_workspace_notice(self, title: str, text: str) -> None:
        """Show a workspace problem in a non-modal warning box (`workspace_notice`).

        A box of a previous call is closed first. `open_survey` closes this
        one at the next survey open, as does a New survey job whose
        workspace folder is made (`metadata_edit.handle_new_survey_finished`).
        Nothing waits on the box.

        Args:
            title (str): The box's title.
            text (str): The box's text.
        """
        self.close_workspace_notice()
        self.workspace_notice = QMessageBox(QMessageBox.Warning, title, text, QMessageBox.Ok, self)
        self.workspace_notice.setWindowModality(Qt.NonModal)
        self.workspace_notice.show()

    def close_workspace_notice(self) -> None:
        """Close the box of `show_workspace_notice`, if one is up."""
        if self.workspace_notice is not None:
            self.workspace_notice.close()
            self.workspace_notice.deleteLater()
            self.workspace_notice = None

    def reload_tabs(self) -> None:
        """Call `reload()` on every tab; a dormant Stacks tab is reloaded when first shown instead."""
        for tab in (self.metadata_tab, self.timeseries_tab, self.spectra_tab, self.spectrogram_tab,
                    self.coherence_tab, self.filters_tab, self.process_tab, self.crosspower_tab, self.stacks_tab,
                    self.edis_tab, self.tensors_tab):
            if tab is not self.stacks_tab or tab.active:
                tab.reload()

    def use_processing_window(self, start: str, end: str) -> None:
        """Set the window chosen on the Time Series tab on the Process tab and show it."""
        self.process_tab.set_window(start, end)
        self.tabs.setCurrentWidget(self.process_tab)
        self.statusBar().showMessage(f"processing window set: {start} to {end} UTC")

    def use_recipe(self, name: str) -> None:
        """Hand a stack recipe from the Stacks tab to the Process tab and show it.

        Args:
            name (str): The recipe, saved in stacks.yaml.
        """
        note = self.process_tab.use_recipe(name)
        self.tabs.setCurrentWidget(self.process_tab)
        self.statusBar().showMessage(note)

    def edit_recipe(self, name: str) -> None:
        """Open a stack recipe on the Stacks tab (the Process picker's "edit in Stacks tab..."), showing the tab.

        Args:
            name (str): The recipe; "" for a new one.
        """
        self.show_stacks_tab()  # loaded first, so the recipe chosen here is not reset by the load
        self.stacks_tab.select_recipe(name)
        self.tabs.setCurrentWidget(self.stacks_tab)

    def show_stacks_tab(self) -> None:
        """Show the Stacks tab in the tab bar and wake it: a dormant tab is reloaded for the open survey."""
        self.tabs.setTabVisible(self.tabs.indexOf(self.stacks_tab), True)
        self.stacks_tab.activate()

    def show_edi(self, path: Path) -> None:
        """Show an EDI written by a Process job on the View EDIs tab.

        Ticks the EDI and the station's lemimt reference, then brings the tab
        to the front.

        Args:
            path (Path): The EDI, named
                ``<station>_rr-<remote>_<started>[_<tag>].edi``.
        """
        path = Path(path)
        self.edis_tab.reload()
        self.edis_tab.check(path.name)
        station = path.stem.split("_rr-")[0]  # <station>_rr-<remote>_<started>[_<tag>].edi
        self.edis_tab.check(f"{station} (lemimt)")
        self.tabs.setCurrentWidget(self.edis_tab)
        self.statusBar().showMessage(f"showing {path.name} against {station}'s lemimt reference")

    def closeEvent(self, event) -> None:
        """Wait for archive reads in flight, then close.

        Qt aborts the process if a running QThread is destroyed with its
        parent window. A tree read takes under a second and a segment QC up
        to a minute. A tensor press or a Save's rebuild still waiting for
        the archive lock is dropped first. The console strip and the loguru sink are detached
        first, so a log line arriving during teardown is dropped.
        """
        self.console.begin_shutdown()
        logger.remove(self._log_sink_id)
        self.process_tab.stop_waiting()  # a tensor press waiting for the archive lock is not finished
        self.metadata_tab.stop_waiting()  # a Save's rebuild waiting for the lock is not started
        self.timeseries_tab.wait_for_read()
        self.process_tab.window_bar.wait_for_read()
        self.process_tab.stack_builder.wait()  # the picker's run reads
        self.state.segment_store.wait()
        self.filters_tab.wait()  # the filter preview's worker and its chooser's read
        self.crosspower_tab.wait()  # a chunk-impedance compute or a window read
        self.stacks_tab.wait()  # the availability chart's run reads and the member check's reads
        self.state.masks_reader.wait()  # a masks.yaml parse
        self.tensors_tab.wait()  # the read of the tf folder's tensor sidecars
        super().closeEvent(event)
