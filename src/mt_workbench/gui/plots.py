# -*- coding: utf-8 -*-
"""
Stacked channel plots

pyqtgraph helpers for a stack of x-linked channel plots, used by the Time
Series tab and the filter preview. One plot per channel is stacked top to
bottom with no gap, the x axes are linked so panning one pans all, and only
the bottom plot shows the x tick values and label (`share_x_axis`). This
stack takes its colours and grid from `mt_workbench.gui.theme`:
magnetics blue, electrics red, vertical grid only. Curves use pyqtgraph's
automatic peak (per-pixel min/max) decimation and clipping to the view, so a
2 h window at 1000 Hz (7.2 M points per channel) pans and zooms smoothly.

A curve is handed only the samples of a window that hold data
(`covered_series`), each at its own time, with one break point per gap: a
burst window is mostly gap, and pyqtgraph's peak decimation draws
nothing for a block that holds a NaN. An item that draws nothing
(`WindowSpan`) gives each plot the window's extent, so View All still shows
the whole window when it starts or ends in a gap.

Limits of this form. At a coarse view the decimation block that holds a
break point is not drawn: the samples beside a gap that fall in that block,
and a run of data shorter than about two blocks between two gaps, appear
only on zooming in, and are left out of the y range until then. pyqtgraph
takes the block size from the mean spacing of the x it is handed, so a burst
window is reduced less than a window of every sample at the views between
the full view and a single burst (finer, not wrong). A CSV export from the
menu of a panel lists the samples that hold data and one row per gap, y NaN.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QWidget

from mt_workbench.gui import theme

AXIS_WIDTH = 72  # px, every left axis in a stack: see `stack_plots`


def covered_series(segment, arrays=None, offsets=None, dtype=None):
    """Return the x and y a plot is handed for a segment: the samples that hold data.

    Each sample keeps its own time, in seconds since the window start. A gap
    (`segment.gaps`) is handed as one point with y NaN at the time of its
    first sample, or of the window's last sample when the gap ends the
    window, so a curve drawn with `connect="finite"` breaks there and x
    still runs to the window's last sample. The arrays are in proportion to
    the samples that hold data, not to the window. Without a gap x is
    `np.arange(n) / sample_rate` and each y holds every sample.

    A plot with peak decimation does not draw the block that holds a break
    point at a coarse view, so the samples beside a gap in that block, and a
    run of data shorter than about two blocks between two gaps, appear only
    on zooming in and are left out of the y range until then. The block size
    comes from the mean spacing of the handed x, so a burst window is
    reduced less than a window of every sample at the views between the
    full view and a single burst. A CSV export from the menu of a panel lists
    the handed points: the samples that hold data and one row per gap, y NaN.

    Args:
        segment: A `mt_workbench.gui.segment.Segment`; its `n`, `sample_rate`
            and `gaps` are read.
        arrays (dict | None): Channel name to one value per sample of the
            segment; the segment's own arrays when None.
        offsets (dict | None): Channel name to a value added to y, or None.
        dtype: dtype of y; None keeps each array's own (as a float). With no
            gap, no offsets and no dtype the arrays are handed on uncopied.

    Returns:
        tuple[np.ndarray, dict[str, np.ndarray]]: x (float64, seconds) and y
        per channel, the same length.
    """
    arrays = segment.arrays if arrays is None else arrays
    n, fs = segment.n, segment.sample_rate
    pieces = []  # (first, end) of a span of data, or (sample, None) for a break
    prev = 0
    for a, b in sorted(segment.gaps):
        a, b = max(a, prev), min(b, n)
        if b <= a:
            continue
        if a > prev:
            pieces.append((prev, a))
        pieces.append((a if b < n else n - 1, None))
        prev = b
    if prev < n:
        pieces.append((prev, n))
    m = sum(1 if end is None else end - first for first, end in pieces)
    x = np.empty(m)
    k = 0
    for first, end in pieces:
        if end is None:
            x[k] = first / fs
            k += 1
        else:
            x[k:k + end - first] = np.arange(first, end) / fs
            k += end - first
    series = {}
    for comp, values in arrays.items():
        if m == n and len(pieces) == 1 and offsets is None and dtype is None:
            series[comp] = values
            continue
        y = np.empty(m, dtype=np.dtype(dtype) if dtype is not None else np.result_type(values.dtype, np.float32))
        k = 0
        for first, end in pieces:
            if end is None:
                y[k] = np.nan
                k += 1
            else:
                y[k:k + end - first] = values[first:end]
                k += end - first
        if offsets is not None:
            y += offsets[comp]  # NaN stays NaN
        series[comp] = y
    return x, series


class WindowSpan(pg.GraphicsObject):
    """An item that draws nothing and gives its view the x extent of a window.

    pyqtgraph's View All (the "A" button and the menu entry) fits the view
    to its items' data. A curve handed only the samples that hold data
    (`covered_series`) ends where the data end; this item adds the window's
    first and last x, and no y, so View All shows the whole window.

    The extent is in seconds. While the plot it sits in shows Log X or the
    FFT (entries of the plot's menu), its x axis is not in seconds, and the
    item gives no x bounds: View All then fits the curve alone.

    Args:
        x0 (float): First x of the window.
        x1 (float): Last x of the window.
        plot_item (pg.PlotItem | None): The plot the item is added to, whose
            Log X and FFT state is read; None gives the extent in every mode.
    """

    def __init__(self, x0: float, x1: float, plot_item=None):
        super().__init__()
        self.span = (float(x0), float(x1))
        self.plot_item = plot_item

    def x_in_seconds(self) -> bool:
        """Return False while the plot shows Log X or the FFT."""
        if self.plot_item is None:
            return True
        ctrl = self.plot_item.ctrl
        return not (ctrl.logXCheck.isChecked() or ctrl.fftCheck.isChecked())

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt name)
        """Return an empty rectangle: the item draws nothing."""
        return QRectF()

    def paint(self, *args) -> None:
        """Draw nothing."""

    def dataBounds(self, ax: int, frac: float = 1.0, orthoRange=None):  # noqa: N802,N803 (pyqtgraph names)
        """Return the window's x extent for the x axis in seconds, else no bounds."""
        return self.span if ax == 0 and self.x_in_seconds() else (None, None)


def clear_layout(layout) -> None:
    """Remove and delete every widget in a layout."""
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()


def follow_visible_y(plot: pg.PlotWidget) -> None:
    """Make the y range follow the visible data, recomputed on every pan and zoom."""
    plot.setAutoVisible(y=True)
    plot.enableAutoRange(axis="y")


def share_x_axis(plots) -> None:
    """Show x tick values on the bottom plot of a stack only.

    The upper plots keep their bottom axis, which draws the vertical grid and
    the inward ticks; without values it takes no height, so the plots meet
    with no gap.

    Args:
        plots: The plots of the stack, top to bottom.
    """
    for k, plot in enumerate(plots):
        plot.getAxis("bottom").setStyle(showValues=(k == len(plots) - 1))


def stack_plots(box: QWidget, comps, x, series, unit_of, x_label: str, span=None) -> list[pg.PlotWidget]:
    """Build one x-linked PlotWidget per channel in `box`, top to bottom, with no gaps.

    Every left axis is `AXIS_WIDTH` wide rather than sized to its own tick
    text. pyqtgraph aligns linked views by screen pixel, so axes of different
    widths give the panels different x ranges (1.3 s between E and H at a
    10-minute view). 72 px holds the widest tick text seen (30 px) plus the
    tick offsets and the rotated label. Peak decimation and clipping to the
    view are on; the grid is vertical only.

    Args:
        box (QWidget): Widget whose layout receives the plots; cleared first.
        comps: Channel names, top to bottom.
        x: Shared x values.
        series (dict): Channel name to y values.
        unit_of: Callable giving a channel's unit; the axis reads "Bx (nT, ...)".
        x_label (str): Label of the bottom plot's x axis.
        span (tuple[float, float] | None): First and last x of the window,
            which View All shows (`WindowSpan`); the first and last of `x`
            when None.

    Returns:
        list[pg.PlotWidget]: The plots, top to bottom.
    """
    layout = box.layout()
    clear_layout(layout)
    layout.setSpacing(0)
    plots: list[pg.PlotWidget] = []
    if span is None:
        span = (x[0], x[-1]) if len(x) else (0.0, 0.0)
    for comp in comps:
        plot = pg.PlotWidget(parent=box)
        plot.setMinimumHeight(110)
        plot.showGrid(x=True, y=False, alpha=theme.GRID_ALPHA)
        plot.setLabel("left", f"{theme.label(comp)} ({unit_of(comp)})")
        plot.getAxis("left").setWidth(AXIS_WIDTH)
        for side in ("left", "bottom"):  # ticks stay in the stated unit, no "(x0.001)"
            plot.getAxis(side).enableAutoSIPrefix(False)
        plot.setDownsampling(auto=True, mode="peak")  # per-pixel min/max: the same noise envelope as drawing every sample
        plot.setClipToView(True)
        plot.plot(x, series[comp], pen=theme.pen(comp), connect="finite")
        plot.addItem(WindowSpan(*span, plot_item=plot.getPlotItem()))
        if plots:
            plot.setXLink(plots[0])
        plots.append(plot)
        layout.addWidget(plot)
    if plots:
        share_x_axis(plots)
        plots[-1].setLabel("bottom", x_label)
    return plots
