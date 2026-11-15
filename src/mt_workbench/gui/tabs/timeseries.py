# -*- coding: utf-8 -*-
"""
Time Series tab

Selects a window of a site from the tree and shows it at full resolution,
as a stack of channel plots. The tree on the
left lists every site in the metadata and, under an archived site, its
windows (`mt_workbench.gui.site_tree`; 2 h at 1000 Hz, 4 h at 500 Hz, see
`mt_workbench.gui.windows`). Clicking a window makes it `State.selection`, which
requests it from the `SegmentStore`. The store emits the local `Segment` as
soon as it is read (`segment_loaded`),
and the tab draws it at the full sample rate: one x-linked pyqtgraph plot
per channel in the physical units of figure 01 of `scripts/site_qc.py`, with
the removed offset added back and gaps drawn as holes. The plots are handed
only the samples that hold data, with a break across each gap
(`mt_workbench.gui.plots.covered_series`), so a burst window, mostly gap,
costs what its bursts hold. Meanwhile the store
reads the remote and computes the QC drawn on the Spectra, Spectrogram and
Coherence tabs. Clicking a window of another site loads that one instead.

The plots are stacked Bx, By, Ex, Ey top to bottom,
magnetics blue and electrics red (`mt_workbench.gui.theme`), or the recorder's own
names such as Bx By Bz E1 E2 E3 E4 on a LEMI-424 (`mt_workbench.gui.channels`),
with no gap between plots, one shared x axis with tick labels on the bottom
plot only, and a vertical grid only.

The x axis is seconds since the window's start, with the UTC start in the
label. Wheel zoom and drag act along x only, within the window and down to
20 samples; each y axis follows the visible data at every zoom, from the
noise envelope over 2 h to single samples. The visible range is the
processing window: "Use visible range as processing window" sends its UTC
start and end to the Process tab for `scripts/process_rr.py`.
`State.goto_time` shows +-5 minutes around a time another tab
points at, within the loaded window.

Build MTH5, below the tree, ingests a site the tree shows without an
archive. It is enabled while such a site's row is selected and no job runs.
It runs `scripts/ingest_site.py <survey.yaml> <site>` on `state.runner`
immediately (`JobRunner.run_now`, a single utility job outside the
processing queue) and shows "building <site>.h5 ..." while the console strip
shows the script's log. When the job succeeds the site's row is refreshed
(`SiteTree.refresh_site`) and expanded to its windows. An archive deleted on
the Filter Data tab (`State.archive_changed`) returns the row to
"no MTH5 yet", as does a site whose archive a job is building, until the
job ends.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QProgressBar, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from mt_workbench.gui import channels, theme
from mt_workbench.gui.jobs import INGEST_SCRIPT, ingested_site
from mt_workbench.gui.plots import clear_layout, covered_series, follow_visible_y, stack_plots
from mt_workbench.gui.site_tree import SITE_ROLE, SiteTree

WINDOW_FMT = "%Y-%m-%d %H:%M"
MIN_SPAN_SAMPLES = 20  # the narrowest x range the view can zoom to
GOTO_HALF_SPAN_S = 5 * 60.0  # `goto_time` shows this much either side
PICK_HINT = "pick a site in the tree, then one of its windows"


class TimeSeriesTab(QWidget):
    """Tree of sites and windows on the left; the loaded window's channels on the right.

    Args:
        state: The shared `mt_workbench.gui.app.State`.
        parent (QWidget | None): Qt parent.
    """

    processing_window_selected = Signal(str, str)

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.segment = None  # the Segment on screen
        self.plots: list[pg.PlotWidget] = []
        self.comps: list[str] = []
        self._display: dict[str, np.ndarray] = {}  # what the curves show, per channel

        self.tree = SiteTree(state, self)
        self.tree.window_clicked.connect(self.state.set_selection)
        self.tree.currentItemChanged.connect(lambda *_: self._update_build())
        self.build_button = QPushButton("Build MTH5", self, enabled=False)
        self.build_button.clicked.connect(self.build_mth5)
        left = QWidget(self)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.tree, 1)
        left_layout.addWidget(self.build_button)

        self.progress = QProgressBar(self, maximumWidth=260, visible=False)
        self.hint_label = QLabel(PICK_HINT, self, wordWrap=True)
        self.use_button = QPushButton("Use visible range as processing window", self, enabled=False)
        self.use_button.clicked.connect(self.use_as_processing_window)
        top = QHBoxLayout()
        top.addWidget(self.use_button)
        top.addWidget(self.progress)
        top.addWidget(self.hint_label, 1)

        self.plot_box = QWidget(self)
        QVBoxLayout(self.plot_box).setContentsMargins(0, 0, 0, 0)
        right = QWidget(self)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addLayout(top)
        right_layout.addWidget(self.plot_box, 1)

        splitter = QSplitter(Qt.Horizontal, self)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 4)
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

        store = self.state.segment_store
        store.qc_started.connect(self._on_started)
        store.qc_progress.connect(self._on_progress)
        store.segment_loaded.connect(self._on_segment)
        store.qc_ready.connect(lambda _qc: self.progress.setVisible(False))
        store.qc_failed.connect(self._on_failed)
        self.state.selection_changed.connect(self._selection_changed)
        self.state.site_changed.connect(self.tree.select_site)
        self.state.goto_time.connect(self.goto_time)
        self.state.runner.queue_changed.connect(self._update_build)  # a job started or ended
        self.state.runner.job_finished.connect(self._job_finished)
        # an archive built or deleted elsewhere: the row is refreshed
        self.state.archive_changed.connect(lambda site: (self.tree.refresh_site(site), self._update_build()))

    # --------------------------------------------------------- the tree

    def reload(self) -> None:
        """List the sites of a newly opened survey and clear the plots."""
        self.tree.reload()
        self.clear_plots()
        self.hint_label.setText(PICK_HINT if self.state.survey is not None else "")
        self._update_build()

    def wait_for_read(self) -> None:
        """Block until the tree's archive read finishes; used on window close."""
        self.tree.wait_for_read()

    # ------------------------------------------------------ Build MTH5

    def selected_site(self) -> str | None:
        """Return the site of the tree's current row (a site row or a row under one)."""
        item = self.tree.currentItem()
        while item is not None and item.data(0, SITE_ROLE) is None:
            item = item.parent()
        return None if item is None else item.data(0, SITE_ROLE)

    def _update_build(self) -> None:
        """Enable Build MTH5 for a selected site with raw data and no archive while no job runs.

        A burst site (`bursts_of:`) has no folder of its own: its raw data
        is its recorded site's folder (`Survey.raw_site`), as
        scripts/ingest_site.py looks it up (upstream issue 72).
        """
        site, state = self.selected_site(), self.state
        raw = None if site is None or state.survey is None else state.survey.raw_site(site)
        why = ("select a site in the tree" if site is None
               else "archive exists" if state.has_archive(site)
               else f"no raw data folder for {raw or site}" if raw not in state.raw_sites()
               else "a job is running - wait for it to finish" if state.runner.running
               else None)
        self.build_button.setEnabled(why is None)
        self.build_button.setToolTip(why or f"ingest {site}'s B423 files into {state.archive_path(site)} "
                                            "(scripts/ingest_site.py)")

    def build_mth5(self) -> int | None:
        """Start scripts/ingest_site.py <survey.yaml> <site> immediately.

        Returns:
            int | None: The job's index, or None when Build MTH5 is disabled.
        """
        site = self.selected_site()
        if not self.build_button.isEnabled() or site is None:
            return None
        argv = [self.state.python_exe, self.state.script(INGEST_SCRIPT), str(self.state.survey_yaml), site]
        index = self.state.runner.run_now(f"build MTH5 {site}", argv, station=site)
        self.hint_label.setText(f"building {site}.h5 ... (the log is in the console strip below)")
        self._update_build()
        return index

    def _job_finished(self, index: int, ok: bool) -> None:
        """After an ingest_site.py job, refresh the site's row and expand it on success."""
        site = ingested_site(self.state.runner.jobs[index].argv)
        if site is None:
            return
        if ok:
            self.tree.refresh_site(site, expand=True)
            self.hint_label.setText(f"built {site}.h5 - pick one of its windows in the tree")
            self.state.archive_changed.emit(site)  # so the Filter Data tab's chooser lists it
        else:
            self.hint_label.setText(f"could not build {site}.h5 - the console strip says why")
        self._update_build()

    # ------------------------------------------------------ the loading

    def _selection_changed(self, selection) -> None:
        """Clear the plots for a new selection and show that it is loading."""
        if selection is None:
            self.clear_plots()
        elif self.segment is None or not self._matches(self.segment):
            self.clear_plots()  # the old window is cleared as soon as another is requested
            station, start, end = selection
            self.hint_label.setText(f"loading {station} {start:%Y-%m-%d %H:%M} to {end:%H:%M} UTC...")

    def _matches(self, segment) -> bool:
        """True if `segment` is the selected station over the selected window, to half a sample."""
        selection = self.state.selection
        if selection is None or segment.station != selection[0]:
            return False
        tol = 0.5 / segment.sample_rate
        return (abs((segment.t0 - selection[1]).total_seconds()) <= tol
                and abs((segment.end - selection[2]).total_seconds()) <= tol)

    def _on_started(self, what: str) -> None:
        """Show a busy progress bar while the window loads."""
        self.progress.setRange(0, 0)  # busy: the load reports no percentage
        self.progress.setFormat(f"loading {what}")
        self.progress.setVisible(True)

    def _on_progress(self, percent: int, message: str) -> None:
        """Show the QC progress."""
        if percent > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(percent)
            self.progress.setFormat(f"QC: {message} %p%")

    def _on_failed(self, message: str) -> None:
        """Report a failed load."""
        self.progress.setVisible(False)
        self.hint_label.setText(f"could not load the window: {message}")

    def _on_segment(self, segment) -> None:
        """Draw the local segment read by the store if it is still the selection."""
        if not self._matches(segment):
            return
        self.draw(segment)

    # ------------------------------------------------------- the plots

    def clear_plots(self) -> None:
        """Remove the plots and forget the segment."""
        self.segment = None
        self.plots, self.comps, self._display = [], [], {}
        clear_layout(self.plot_box.layout())
        self.use_button.setEnabled(False)

    def draw(self, segment) -> None:
        """Draw the segment's channels at the full rate, offsets added back and gaps as holes.

        The plots are handed only the samples that hold data, with a break
        across each gap (`plots.covered_series`); the segment is not changed.
        """
        self.clear_plots()
        self.segment = segment
        self.comps = theme.channel_order(segment.arrays)
        fs, n = segment.sample_rate, segment.n
        # the samples that hold data, offsets added, in seconds since the window start (x shared by the
        # curves), with one break point per gap: a burst window is mostly gap
        x, self._display = covered_series(
            segment, {comp: segment.arrays[comp] for comp in self.comps}, segment.offsets, dtype="float64",
        )
        self.plots = stack_plots(
            self.plot_box, self.comps, x, self._display,
            lambda comp: channels.unit(comp) + (", scalar gain" if comp in segment.scalar_only else ""),
            f"seconds since {segment.t0:%Y-%m-%d %H:%M:%S} UTC",
            span=(0.0, (n - 1) / fs),
        )
        duration = n / fs
        for comp, plot in zip(self.comps, self.plots):
            box = plot.getViewBox()
            box.setMouseEnabled(x=True, y=False)
            box.setLimits(xMin=0.0, xMax=duration, maxXRange=duration, minXRange=MIN_SPAN_SAMPLES / fs)
            follow_visible_y(plot)  # y fits the visible data at every zoom
        self.plots[0].setXRange(0.0, duration, padding=0)
        self.use_button.setEnabled(True)
        gaps = f", {len(segment.gaps)} gap(s)" if segment.gaps else ""
        self.hint_label.setText(
            f"{segment.station}: {segment.t0:%Y-%m-%d %H:%M:%S} to {segment.end:%H:%M:%S} UTC "
            f"({duration / 3600:.2f} h at {fs:g} Hz, {n:,} samples per channel{gaps})"
        )

    def visible_seconds(self) -> tuple[float, float]:
        """Return the visible x range in seconds since the window start."""
        return tuple(float(v) for v in self.plots[0].getViewBox().viewRange()[0])

    # ---------------------------------------------------- the windows

    def goto_time(self, when) -> None:
        """Show +-5 minutes around a UTC time, clipped to the loaded window."""
        if self.segment is None or not self.plots:
            return
        when = pd.Timestamp(when)
        if when.tzinfo is None:
            when = when.tz_localize("UTC")
        centre = (when - self.segment.t0).total_seconds()
        lo = max(0.0, centre - GOTO_HALF_SPAN_S)
        hi = min(self.segment.duration_s, centre + GOTO_HALF_SPAN_S)
        if hi > lo:
            self.plots[0].setXRange(lo, hi, padding=0)

    def use_as_processing_window(self) -> None:
        """Emit the visible x range as the processing window's UTC start and end for the Process tab."""
        if self.segment is None or not self.plots:
            return
        lo, hi = self.visible_seconds()
        start = self.segment.t0 + pd.Timedelta(microseconds=round(lo * 1e6))
        end = self.segment.t0 + pd.Timedelta(microseconds=round(hi * 1e6))
        self.processing_window_selected.emit(start.strftime(WINDOW_FMT), end.strftime(WINDOW_FMT))
