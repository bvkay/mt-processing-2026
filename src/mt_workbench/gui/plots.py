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
burst window is mostly gap. An item that draws no data (`GapEdges`, a
`WindowSpan`) gives each plot the window's extent, so View All still shows
the whole window when it starts or ends in a gap.

At a coarse view pyqtgraph's peak decimation draws nothing for the block
that holds a break point, so the samples beside a gap in that block, and a
run of data shorter than about two blocks between two gaps, are not drawn
by the curve. The span item (`GapEdges`) draws them: one vertical line in
the curve's pen at each edge of a span of data next to a break, over the
samples of that span that one block can hide. The lines repeat the block
rule of pyqtgraph 0.14 (the block size from the mean spacing of the x it is
handed and the view's width in pixels); if a later version changes that
rule, the lines can come where no sample is dropped (ink over ink already
drawn) or miss where a block is dropped, which is the curve without them.
The lines do not set the y range: a run whose values lie beyond the rest
of the view is cut by the panel, and shows in full on zooming in, where the
curve draws it and the y range follows it. pyqtgraph takes the block size
from the mean spacing of the x it is handed, so a burst window is reduced
less than a window of every sample at the views between the full view and
a single burst (finer, not wrong). A CSV export from the menu of a panel
lists the samples that hold data and one row per gap, y NaN.

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from loguru import logger
from PySide6.QtCore import QLineF, QRectF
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
    point at a coarse view; `stack_plots` adds an item (`GapEdges`) that
    draws the samples such a block hides beside each gap, so a run of data
    shorter than about two blocks between two gaps is drawn too. Those
    samples do not set the y range at that view, as before: a run far beyond
    the rest is cut by the panel until the view is narrowed. The block size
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


class GapEdges(WindowSpan):
    """The window's extent, and at a coarse view a vertical line at each edge of a gap.

    pyqtgraph's peak decimation cuts the samples in view into blocks and draws
    the largest and the smallest value of each; a block that holds a NaN
    break point gives NaN and draws nothing. At a coarse view the samples of
    a span of data that share a block with its break point are then not
    drawn, nor a run of data shorter than about two blocks between two gaps.
    This item draws, at the first and the last sample of each span of data
    that a break point bounds, one vertical line in the pen of the curve,
    from the smallest to the largest value of the samples of that span that
    one block can hide beside the break: up to a block of samples from the
    edge, never past the span's other end. A run shorter than a block is
    drawn whole by its two lines.

    The block size is worked out as pyqtgraph 0.14 does it: the width of the
    view divided by the mean spacing of the curve's x and by the view's width
    in pixels times `autoDownsampleFactor`, rounded down. pyqtgraph keeps its
    last block size while a new one is within one per cent of it, so a line
    takes that much more. Lines are drawn only while the curve is
    peak-decimated with two or more samples a block; at finer views and on a
    window without a gap the item draws nothing, so the picture is the
    curve's own. If pyqtgraph changes its rule, lines can come where no
    sample is dropped (ink over samples the curve draws) or miss where a block is
    dropped (the curve without lines). The lines are worked out again on
    every change of the x range, from the samples beside the gaps only.

    The lines set no bounds: the y range follows the curve alone, as with
    `WindowSpan`, and a line that leaves the visible range is cut by the
    panel. The item is not a data item: the plot does not list it, and the
    CSV export and the legend do not see it. It draws nothing while a
    transform of the plot menu is on (Log X, Log Y, the FFT, dy/dx, Y vs Y',
    the mean taken out) or the curve is not peak-decimated, and draws the
    lines of a curve only while that curve is on show. A failure while the
    lines are worked out or painted draws nothing and writes one line to the
    log, the first time only; the curve is drawn as before.

    Args:
        x0 (float): First x of the window.
        x1 (float): Last x of the window.
        plot_item (pg.PlotItem | None): The plot the item is added to.
        curves: The `pg.PlotDataItem` curves to serve; more with `add_curve`.
    """

    def __init__(self, x0: float, x1: float, plot_item=None, curves=()):
        super().__init__(x0, x1, plot_item=plot_item)
        self.curves = []
        self._edges = {}  # id(curve) -> the edges of its spans, from its samples
        self._key = None  # (x range, view width) of the lines held
        self._lines = []
        self._failure_logged = False
        for curve in curves:
            self.add_curve(curve)

    def add_curve(self, curve) -> None:
        """Serve one more curve of the plot."""
        self.curves.append(curve)
        curve.sigPlotChanged.connect(self._data_changed)
        self._data_changed()

    def _data_changed(self, *args) -> None:
        self._edges.clear()
        self._key = None
        self.prepareGeometryChange()
        self.update()

    def viewRangeChanged(self) -> None:  # noqa: N802 (pyqtgraph name)
        """Work the lines out again for the new x range."""
        super().viewRangeChanged()
        self.prepareGeometryChange()
        self.update()

    @staticmethod
    def _spans(y):
        """Return the edges of the spans of finite y that a NaN bounds.

        Returns:
            tuple: (starts, starts_last, ends, ends_first): the first sample of
            each span that follows a NaN and the last sample of that span; the
            last sample of each span that precedes a NaN and the first sample
            of that span.
        """
        m = y.size
        nan = np.flatnonzero(np.isnan(y))
        if nan.size == 0 or nan.size == m:
            empty = np.empty(0, np.int64)
            return empty, empty, empty, empty
        after = np.r_[nan[1:], m]  # the next NaN after each NaN, or the end
        before = np.r_[-1, nan[:-1]]  # the NaN before each NaN, or the start
        s_ok = after > nan + 1  # a span of data follows this NaN
        e_ok = before < nan - 1  # a span of data precedes it
        return nan[s_ok] + 1, after[s_ok] - 1, nan[e_ok] - 1, before[e_ok] + 1

    @staticmethod
    def _extremes(y, first, end):
        """Return the smallest and largest y of each range first[k]:end[k] (none empty).

        Only the samples of the ranges are read.
        """
        if first.size == 0:
            return np.empty(0), np.empty(0)
        size = end - first
        starts = np.r_[0, np.cumsum(size)[:-1]]
        index = np.arange(int(size.sum())) + np.repeat(first - starts, size)
        part = y[index]
        return np.minimum.reduceat(part, starts), np.maximum.reduceat(part, starts)

    @staticmethod
    def block(curve, x0: float, x1: float, width: float) -> int:
        """Return the samples a peak block of the curve holds at an x range, or 0 when no block is dropped.

        0 when the curve is not peak-decimated, a transform of the plot menu
        is on, or a block holds one sample. The rule is pyqtgraph's (see the
        class docstring).

        Args:
            curve (pg.PlotDataItem): The curve.
            x0 (float): First x of the view.
            x1 (float): Last x of the view.
            width (float): The view's width in pixels.

        Returns:
            int: The samples of one block, or 0.
        """
        opts, x = curve.opts, curve.xData
        if opts.get("downsampleMethod") != "peak":
            return 0
        if (opts.get("fftMode") or any(opts.get("logMode") or ()) or opts.get("derivativeMode")
                or opts.get("phasemapMode") or opts.get("subtractMeanMode")):
            return 0  # the curve does not draw its samples as they are
        if not opts.get("autoDownsample"):
            ds = opts.get("downsample")
            return ds if isinstance(ds, int) and ds > 1 else 0
        if x is None or x.size < 2 or x[-1] <= x[0] or width <= 0:
            return 0
        dx = float(x[-1] - x[0]) / (x.size - 1)
        ds = int(max(1.0, (x1 - x0) / dx / (width * opts.get("autoDownsampleFactor", 5.0))))
        return ds if ds > 1 else 0

    def lines(self, x_range=None) -> list:
        """Return the lines at an x range (the view's when None).

        Args:
            x_range (tuple[float, float] | None): The x range.

        Returns:
            list[tuple]: (curve, x, low, high, first, end) per line: the x of
            the edge sample, the smallest and largest value of the samples
            first to end - 1 of the curve that the line stands for.
        """
        box = self.getViewBox()
        if box is None or not self.x_in_seconds() or not hasattr(box, "viewRange"):
            return []
        if x_range is None or x_range[0] is None or x_range[1] is None:
            x_range = box.viewRange()[0]
        x0, x1 = float(x_range[0]), float(x_range[1])
        width = float(box.width())
        if width <= 0 or x1 <= x0:
            return []
        blocks = [self.block(curve, x0, x1, width) for curve in self.curves]
        key = (x0, x1, width, tuple(blocks))  # a block size of 0 when a transform is switched on
        if key == self._key:
            return self._lines
        out = []
        pixel = (x1 - x0) / width
        for curve, ds in zip(self.curves, blocks):
            x, y = curve.xData, curve.yData
            if ds and y is not None and y.size:
                hide = int(ds / 0.99)  # the last block size, kept while within one per cent
                if id(curve) not in self._edges:
                    self._edges[id(curve)] = self._spans(y)
                starts, starts_last, ends, ends_first = self._edges[id(curve)]
                for edge, limit, after in ((starts, starts_last, True), (ends, ends_first, False)):
                    at = x[edge]
                    keep = (at >= x0 - pixel) & (at <= x1 + pixel)  # a block can reach into the view
                    edge, limit, at = edge[keep], limit[keep], at[keep]
                    if after:
                        first, end = edge, np.minimum(edge + hide, limit + 1)
                    else:
                        first, end = np.maximum(edge + 1 - hide, limit), edge + 1
                    low, high = self._extremes(y, first, end)
                    out.extend((curve, float(t), float(p), float(q), int(a), int(b))
                               for t, p, q, a, b in zip(at, low, high, first, end))
        self._key, self._lines = key, out
        return out

    def _failed(self, exc: Exception) -> None:
        """Write one line to the log for the first failure of the item's drawing."""
        if not self._failure_logged:
            self._failure_logged = True
            logger.warning(f"the lines beside the gaps of a plot are not drawn: {type(exc).__name__}: {exc}")

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt name)
        """Return the rectangle of the lines, a pixel wider, or an empty one (also when the lines fail)."""
        try:
            lines = self.lines()
            if not lines:
                return QRectF()
            xs = [line[1] for line in lines]
            low = min(line[2] for line in lines)
            high = max(line[3] for line in lines)
            px, py = self.pixelWidth() or 0.0, self.pixelHeight() or 0.0
            return QRectF(min(xs) - px, low - py, max(xs) - min(xs) + 2 * px, high - low + 2 * py)
        except Exception as exc:  # noqa: BLE001 (Qt calls this from the paint: a raise would end the window)
            self._failed(exc)
            return QRectF()

    def paint(self, painter, *args) -> None:
        """Draw the lines in the pens of their curves, for the curves on show; nothing when they fail."""
        try:
            by_curve = {}
            for curve, t, low, high, _first, _end in self.lines():
                by_curve.setdefault(id(curve), (curve, []))[1].append(QLineF(t, low, t, high))
            for curve, segments in by_curve.values():
                if not curve.isVisible() or curve.opts.get("pen") is None:
                    continue
                painter.setRenderHint(painter.RenderHint.Antialiasing, bool(curve.opts.get("antialias")))
                painter.setPen(pg.mkPen(curve.opts["pen"]))
                painter.drawLines(segments)
        except Exception as exc:  # noqa: BLE001 (a raise in a paint would end the window)
            self._failed(exc)


def gap_edges(plot):
    """Return the `GapEdges` item of a plot made by `stack_plots`, or None."""
    return next((item for item in plot.getPlotItem().items if isinstance(item, GapEdges)), None)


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
            which View All shows (`GapEdges`); the first and last of `x`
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
        curve = plot.plot(x, series[comp], pen=theme.pen(comp), connect="finite")
        plot.addItem(GapEdges(*span, plot_item=plot.getPlotItem(), curves=[curve]))
        if plots:
            plot.setXLink(plots[0])
        plots.append(plot)
        layout.addWidget(plot)
    if plots:
        share_x_axis(plots)
        plots[-1].setLabel("bottom", x_label)
    return plots
