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
that holds a break point, nor for the samples after the last whole block,
so the samples beside a gap in that block, a run of data shorter than
about two blocks between two gaps, and the end of a window that ends near
a gap are not drawn by the curve. The span item (`GapEdges`) draws them:
one vertical line in the curve's pen in each pixel column that holds
some, over their values. The samples after the last whole block count as
a block of their own: they are drawn when a break lies among them or in
the block before them, and otherwise left as the curve leaves them. The
item reads the blocks from what the curve hands to the paint, and
`stack_plots` makes each curve reduce its samples again once a resize of
its view has settled (`redraw_on_resize`), which pyqtgraph does by itself
only on a change of the range. A single sample alone between
two gaps is a dot at a coarse view and is not drawn at a fine view. The
lines do not set the y range: a run whose values lie beyond the rest of
the view is cut by the panel, and shows in full on zooming in, where the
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
from PySide6.QtCore import QRectF, QTimer
from PySide6.QtWidgets import QWidget

from mt_workbench.gui import theme

AXIS_WIDTH = 72  # px, every left axis in a stack: see `stack_plots`
CHUNK = 64  # samples a chunk whose extremes `GapEdges` keeps for a curve with gaps
MARK_PX = 5  # px, the mark `GapEdges` draws at the edge of a panel for samples wholly beyond its y range
RESIZE_SETTLE_MS = 150  # ms with no further resize before the curves of a plot reduce their samples again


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
    shorter than about two blocks between two gaps is drawn too, and the end
    of a window whose last span starts after a gap. Those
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
    """The window's extent, and at a coarse view the samples a peak block hides beside a gap.

    pyqtgraph's peak decimation cuts the samples in view into blocks and draws
    the largest and the smallest value of each; a block that holds a NaN
    break point gives NaN and draws nothing, and the samples after the last
    whole block are not drawn either. At a coarse view the samples of a span
    of data that share a block with its break point are then not drawn, nor
    a run of data shorter than about two blocks between two gaps, nor the end
    of a window that ends near a gap. This item draws those samples: in each
    pixel column that holds some, one vertical line in the pen of the curve
    from their smallest to their largest value. The samples after the last
    whole block count as a block of their own: when the view reaches the
    window's end and a break lies among them or in the block before them,
    the line stands for every finite sample among them, before and after the
    break; otherwise they get no line, as the curve leaves them, so a window
    without a gap gets no line.

    The blocks are read from what the curve hands to the paint (its
    `PlotCurveItem` data: two points a block, at the block's middle sample),
    not worked out again, so the lines follow the blocks the curve used
    whatever view or width they came from. The lines are worked out again
    whenever those points change. `stack_plots` makes each curve reduce its
    samples again once a resize of its view has settled, which pyqtgraph
    does by itself only on a change of the range. For a curve with gaps the
    item keeps the smallest and largest value of every chunk of `CHUNK`
    samples, worked out once per data, so the extremes of a long stretch are
    read from its whole chunks; the work of a change of the view grows with
    the width of the panel and the runs of blocks that hold a break, and the
    lines held are at most one per pixel column, whatever the count of gaps.

    Lines are drawn only while the curve is peak-decimated with two or more
    samples a block; at finer views and on a window without a gap the item
    draws nothing, so the picture is the curve's own. A single sample alone
    between two gaps is a dot at a coarse view, and is not drawn at a fine
    view (the curve draws no point without a neighbour). The lines set no
    bounds: the y range follows the curve alone, as with `WindowSpan`, and a
    line that leaves the visible range is cut by the panel. A line whose
    samples all lie above the visible range, or all below it, would be cut
    whole; it is drawn instead as a mark `MARK_PX` pixels long at the top or
    the bottom edge of the panel, in its column: there are samples beyond
    the scale here, and narrowing the view shows them.

    The item is not a data item: the plot does not list it, and the CSV
    export and the legend do not see it. It draws nothing while a transform
    of the plot menu is on (Log X, Log Y, the FFT, dy/dx, Y vs Y', the mean
    taken out) or the curve is not peak-decimated, and draws the lines of a
    curve only while that curve is on show. A failure while the lines are
    worked out or painted draws nothing and writes one line to the log, the
    first time only; the curve is drawn as before.

    Args:
        x0 (float): First x of the window.
        x1 (float): Last x of the window.
        plot_item (pg.PlotItem | None): The plot the item is added to.
        curves: The `pg.PlotDataItem` curves to serve; more with `add_curve`.
    """

    def __init__(self, x0: float, x1: float, plot_item=None, curves=()):
        super().__init__(x0, x1, plot_item=plot_item)
        self.curves = []
        self._breaks = {}  # id(curve) -> its break points and the extremes of its chunks
        self._key = None  # what the lines held were worked out from
        self._lines = []
        self._failure_logged = False
        for curve in curves:
            self.add_curve(curve)

    def add_curve(self, curve) -> None:
        """Serve one more curve of the plot."""
        self.curves.append(curve)
        curve.sigPlotChanged.connect(self._data_changed)
        curve.curve.sigPlotChanged.connect(self._painted_changed)  # the points handed to the paint
        self._data_changed()

    def _data_changed(self, *args) -> None:
        self._breaks.clear()
        self._painted_changed()
        self.update()

    def _painted_changed(self, *args) -> None:
        self._key = None  # the curve repaints the view, and this item with it

    def viewRangeChanged(self) -> None:  # noqa: N802 (pyqtgraph name)
        """Repaint for the new view."""
        super().viewRangeChanged()
        self.prepareGeometryChange()
        self.update()

    @staticmethod
    def reduced(curve) -> bool:
        """Return True when the curve draws its samples as they are, peak-decimated (no transform of the menu)."""
        opts = curve.opts
        if opts.get("downsampleMethod") != "peak":
            return False
        return not (opts.get("fftMode") or any(opts.get("logMode") or ()) or opts.get("derivativeMode")
                    or opts.get("phasemapMode") or opts.get("subtractMeanMode"))

    @staticmethod
    def blocks(curve) -> tuple[int, int, int]:
        """Return the blocks the curve's paint holds: (samples a block, first sample, count of blocks).

        Read from the points the curve hands to the paint: two a block at the
        time of the block's middle sample. (0, 0, 0) when the paint holds no
        blocks of two or more samples.

        Args:
            curve (pg.PlotDataItem): The curve.

        Returns:
            tuple[int, int, int]: The block size, the index of the first
            sample of the first block, and the count of blocks.
        """
        x = curve.xData
        xd = curve.curve.xData
        if x is None or xd is None or xd.size < 4 or xd.size % 2 or xd[0] != xd[1] or xd[2] != xd[3]:
            return 0, 0, 0
        c0, c1 = np.searchsorted(x, (xd[0], xd[2]))
        ds = int(c1 - c0)
        if ds < 2 or c0 >= x.size or x[c0] != xd[0]:
            return 0, 0, 0
        return ds, int(c0) - ds // 2, xd.size // 2

    def _summary(self, curve):
        """Return the break points of a curve and the extremes of each chunk of `CHUNK` samples, once per data."""
        if id(curve) not in self._breaks:
            y = curve.yData
            nan = np.flatnonzero(np.isnan(y))
            chunks = None
            if nan.size:
                whole = y[:y.size // CHUNK * CHUNK].reshape(-1, CHUNK)
                chunks = (np.r_[np.fmin.reduce(whole, axis=1), np.nan], np.r_[np.fmax.reduce(whole, axis=1), np.nan])
            self._breaks[id(curve)] = (nan, chunks)
        return self._breaks[id(curve)]

    @staticmethod
    def _extremes(y, chunks, a, b):
        """Return the smallest and largest finite y of each range a[k]:b[k] (sorted, apart, not empty).

        Whole chunks are read from their extremes; the samples before the
        first and after the last whole chunk of a range (fewer than `CHUNK`
        each) are read one by one.
        """
        c_lo, c_hi = chunks
        ca = -(-a // CHUNK)  # the first whole chunk
        cb = np.maximum(b // CHUNK, ca)  # the chunk after the last whole one
        full = cb > ca
        head = np.minimum(b, ca * CHUNK)
        idx = np.empty(2 * a.size, np.int64)
        idx[0::2], idx[1::2] = ca, cb
        idx = np.minimum(idx, c_lo.size - 1)
        f_lo = np.where(full, np.fmin.reduceat(c_lo, idx)[0::2], np.nan)
        f_hi = np.where(full, np.fmax.reduceat(c_hi, idx)[0::2], np.nan)
        step = np.arange(CHUNK)
        out_lo, out_hi = f_lo, f_hi
        for s0, s1 in ((a, head), (np.maximum(head, b // CHUNK * CHUNK), b)):  # each fewer than CHUNK samples
            at = s0[:, None] + step
            vals = np.where(at < s1[:, None], y[np.minimum(at, y.size - 1)], np.nan)
            out_lo = np.fmin(out_lo, np.fmin.reduce(vals, axis=1))
            out_hi = np.fmax(out_hi, np.fmax.reduce(vals, axis=1))
        return out_lo, out_hi

    def lines(self, x_range=None) -> list:
        """Return the lines at the present view, one per pixel column at most for each curve.

        The samples the paint leaves out are those of the blocks whose two
        points are NaN, and those after the last whole block when the view
        reaches the window's end and a break lies among them or in the block
        before them. They
        are cut at the pixel columns, and each column's line runs from their
        smallest to their largest value.

        Args:
            x_range (tuple[float, float] | None): Not used: the lines follow
                the view and what the curves hand to the paint.

        Returns:
            list[tuple]: (curve, x, low, high) per curve with lines: arrays of
            the x of each line (the middle of its pixel column) and of the
            smallest and largest value of the samples it stands for.
        """
        box = self.getViewBox()
        if box is None or not self.x_in_seconds() or not hasattr(box, "viewRange"):
            return []
        x0, x1 = (float(v) for v in box.viewRange()[0])
        width = float(box.width())
        if width <= 0 or x1 <= x0:
            return []
        painted = [(id(c.curve.xData), None if c.curve.xData is None else c.curve.xData.size, self.reduced(c))
                   for c in self.curves]
        key = (x0, x1, width, tuple(painted))
        if key == self._key:
            return self._lines
        out = []
        pixel = (x1 - x0) / width
        for curve, (_i, _n, reduced) in zip(self.curves, painted):
            x, y = curve.xData, curve.yData
            if not reduced or y is None or y.size == 0:
                continue
            ds, first, count = self.blocks(curve)
            if not ds:
                continue
            nan, chunks = self._summary(curve)
            if nan.size == 0:
                continue
            m = y.size
            holding = np.isnan(curve.curve.yData[0:2 * count:2])  # the blocks whose two points are NaN
            edge = np.diff(np.r_[0, holding.astype(np.int8), 0])
            a = first + np.flatnonzero(edge == 1) * ds  # runs of such blocks, as samples
            b = first + np.flatnonzero(edge == -1) * ds
            end = first + count * ds
            near_end = np.searchsorted(nan, end - ds)  # the first break from the last whole block on
            if m - end < ds and end < m and near_end < nan.size:  # the end of the window is in view
                a, b = np.r_[a, end], np.r_[b, m]  # the stretch after the last block, as a block of its own
            lo_s, hi_s = np.searchsorted(x, x0, side="left"), np.searchsorted(x, x1, side="right")  # in view
            a, b = np.maximum(a, lo_s), np.minimum(b, hi_s)
            keep = b > a
            a, b = a[keep], b[keep]
            if a.size == 0:
                continue
            columns = np.searchsorted(x, x0 + np.arange(-1, int(width) + 3) * pixel)
            cuts = np.unique(np.concatenate((a, b, columns)))
            j = np.searchsorted(a, cuts[:-1], side="right") - 1
            inside = (j >= 0) & (cuts[:-1] < b[np.maximum(j, 0)])
            p0, p1 = cuts[:-1][inside], cuts[1:][inside]
            low, high = self._extremes(y, chunks, p0, p1)
            found = np.isfinite(low)
            p0, low, high = p0[found], low[found], high[found]
            if p0.size == 0:
                continue
            column = np.floor((x[p0] - x0) / pixel).astype(np.int64)
            cut = np.flatnonzero(np.r_[True, column[1:] != column[:-1]])  # one line per pixel column
            where = np.minimum(x0 + (column[cut] + 0.5) * pixel, x1 - pixel)  # the last column can be cut
            out.append((curve, where, np.minimum.reduceat(low, cut).astype(float),
                        np.maximum.reduceat(high, cut).astype(float)))
        self._key, self._lines = key, out
        return out

    def _failed(self, exc: Exception) -> None:
        """Write one line to the log for the first failure of the item's drawing."""
        if not self._failure_logged:
            self._failure_logged = True
            logger.warning(f"the lines beside the gaps of a plot are not drawn: {type(exc).__name__}: {exc}")

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt name)
        """Return the visible rectangle of the view: the lines and the marks are drawn inside it, the rest is cut.

        The lines are not worked out here, so a change of the view does not
        work them out for the points the curves held before it.
        """
        try:
            box = self.getViewBox()
            if box is None or not self.x_in_seconds() or not hasattr(box, "viewRect"):
                return QRectF()
            return QRectF(box.viewRect())
        except Exception as exc:  # noqa: BLE001 (Qt calls this from the paint: a raise would end the window)
            self._failed(exc)
            return QRectF()

    def paint(self, painter, *args) -> None:
        """Draw the lines in the pens of their curves, for the curves on show; nothing when they fail.

        A line wholly above or below the visible y range is drawn as a mark
        `MARK_PX` pixels long at that edge of the panel.
        """
        try:
            y0, y1 = self.getViewBox().viewRange()[1]
            mark = MARK_PX * abs(self.pixelHeight() or 0.0)
            for curve, xs, lows, highs in self.lines():
                if not curve.isVisible() or curve.opts.get("pen") is None:
                    continue
                above, below = lows > y1, highs < y0
                lows = np.where(above, y1 - mark, np.where(below, y0, lows))
                highs = np.where(above, y1, np.where(below, y0 + mark, highs))
                painter.setRenderHint(painter.RenderHint.Antialiasing, bool(curve.opts.get("antialias")))
                painter.setPen(pg.mkPen(curve.opts["pen"]))
                ends = np.empty(2 * xs.size)
                ends[0::2], ends[1::2] = lows, highs
                painter.drawPath(pg.arrayToQPath(np.repeat(xs, 2), ends, connect="pairs"))
        except Exception as exc:  # noqa: BLE001 (a raise in a paint would end the window)
            self._failed(exc)


def reduce_again(plot) -> None:
    """Tell every data item of a plot that its x range changed, so each curve reduces its samples again.

    Args:
        plot (pg.PlotWidget): The plot.
    """
    view = plot.getViewBox()
    for curve in plot.getPlotItem().listDataItems():
        curve.viewRangeChanged(view, view.viewRange(), [True, False])  # pyqtgraph's own slot


def redraw_on_resize(plot) -> None:
    """Make the curves of a plot reduce their samples again once a resize of its view has settled.

    pyqtgraph works a curve's peak blocks out on a change of the range only,
    so a plot whose range was set before the layout gave it its width keeps
    blocks for the earlier width. Each resize of the view starts again a
    single-shot timer of `RESIZE_SETTLE_MS`; when it runs out, `reduce_again`
    tells the curves once. While a resize goes on the curves keep the blocks
    they hold, and `GapEdges` draws its lines from those blocks. The timer is
    a child of the plot, so Qt deletes it with the plot and it cannot fire
    for a plot that is gone.

    Args:
        plot (pg.PlotWidget): The plot.
    """
    timer = QTimer(plot)
    timer.setSingleShot(True)
    timer.setInterval(RESIZE_SETTLE_MS)
    timer.timeout.connect(lambda: reduce_again(plot))
    plot.getViewBox().sigResized.connect(lambda _view: timer.start())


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
        redraw_on_resize(plot)
        if plots:
            plot.setXLink(plots[0])
        plots.append(plot)
        layout.addWidget(plot)
    if plots:
        share_x_axis(plots)
        plots[-1].setLabel("bottom", x_label)
    return plots
