# -*- coding: utf-8 -*-
"""
Unit test for what the Time Series tab hands its plots (run headless)

The tab draws Segments built here, in a MainWindow with no survey open:
a burst-like window (2400 Hz, 30 min, a 2 s burst every 30 s from 7 s, so
it starts and ends in a gap), a continuous window (1000 Hz, 10 min) and the
same with one 30 s gap, and windows with short runs between gaps
(`run_segment`). The reference is a draw of every sample, kept
here (`every_sample_series`: one float64 value per sample, offsets added,
NaN in the gaps), drawn through `stack_plots` into a box of the same size.
The draw without lines is the tab's own draw of a Segment with a plain
`WindowSpan` in place of each panel's span item (`without_lines`), so it
draws no line at the gap edges.

**This test fails if**

(1) on the burst window, a curve of the tab holds other than one point per
    sample that holds data plus one per gap (the window holds 4,320,000
    samples per channel, 288,000 of them data), x and y are not float64 of
    that length, x is not increasing, a sample is not at its own time
    (sample index / rate) with its value plus the offset, a break point is
    not NaN, a break point is not at the time of the first sample of its
    gap (of the window's last sample when the gap ends the window), or the
    arrays the tab keeps (x and the curves) take as many bytes as one
    float64 copy of the window;
(2) on the burst window drawn first in a new window, a panel shows fewer
    than 50 pixel columns in its pen colour at the full view (pyqtgraph's
    peak decimation draws nothing for a block that holds a NaN, which can
    leave a whole panel empty);
(3) on the burst window, a grab of the plots at a view of 200 samples
    inside a burst or across the start of a burst differs from the reference
    in any pixel, or a panel's y range there differs from the reference's;
(4) on the continuous window without a gap, the x or a y the tab hands a
    curve differs from the reference's (values and dtype), or a grab at
    the full view differs in any pixel;
(5) on the burst window, zoomed to 100 to 110 s, the "A" button or the view
    menu's View All (`ViewBox.autoRange`) does not show the whole window,
    0 to 1800 s (the window starts and ends in a gap, so the curve alone
    would show less);
(6) the zoom limits are not 0 to the window's length and down to 20
    samples: a range asked for beyond the window or narrower than 20
    samples is not clamped;
(7) "Use visible range as processing window" at a view of 600 to 1200 s
    does not send 2020-01-01 00:10 and 2020-01-01 00:20;
(8) `goto_time` at 15:00, 01:00 and 29:50 into the 30 min window does not
    show 600 to 1200 s, 0 to 360 s and 1490 to 1800 s;
(9) at a view of one burst a panel's y range does not fit the visible
    samples as the reference's does, or a view that holds only gap
    (from just after the last sample of the first burst, 8.9999 s, to
    30 s) changes the y range of a panel from the view before it
    (the reference keeps it);
(10) the draw changes the Segment: its arrays (SHA-1 before and after) or
    the array objects it holds, or the tab does not keep that Segment;
(11) the Filter Data preview (`SeriesPreview`) of the burst window, with
    float32 filtered arrays that are the raw ones less a 50 Hz sinusoid,
    hands its raw, filtered and removed curves other than the samples that
    hold data plus one point per gap (the message names the count), at
    their own times (names the times), with the values of the segment, of
    the filtered arrays and of raw minus filtered (names the values); or, on
    the continuous window without a gap, its raw curves do not share the
    memory of the segment's own arrays (no copy);
(12) on the burst window, zoomed to 100 to 110 s, with Log X on in the
    panels' menu, or the FFT on in the top panel's menu, View All gives
    another x range than the same plot gives with the span item taken out
    (the item must give no x bounds in those modes); in Log X the curve's
    ink, first to last pixel column, spans under a quarter of the panel; in
    the FFT (which draws nothing for a curve with NaN breaks, in any version)
    the x range runs past 1.1 times the Nyquist frequency; or, back in the
    linear mode, View All does not show 0 to 1800 s;
(13) on the continuous window with one 30 s gap, a curve of the preview
    (raw, filtered or removed) is not float32, the y arrays of a channel's
    three curves take more bytes than three float32 copies of the window
    (the form before the plots were handed only the samples with data), or
    the removed curve is not raw minus filtered; or, without a gap, the
    filtered curve does not share the memory of the filtered array or the
    removed curve is not float64;
(14) a Segment whose gaps are listed out of order, with two that touch,
    two that overlap and one inside another, hands the tab other samples
    (x and y of the points that hold data) than the Segment of the same
    holes listed in order, a break point falls on a sample with data, or
    two handed samples that are not neighbours have no break between them;
(15) a window that is all gap raises in the draw, or a panel holds a
    finite point or curve ink;
(16) at the full view of three Segments with short runs (the burst window
    with a run of 40 samples alone inside a gap, a 10 Hz window of 42 h with
    four gaps and two runs of 80 samples between gaps, and a 100 Hz window
    that ends in a run of 150 samples after a gap), the runs holding
    values a little above the rest of the window: a pixel column that holds
    a sample of a run has no ink in the run's colour in the rows of the run
    that no other sample within one column reaches; or a sample the curve
    leaves out of what it hands to the paint (a decimation block that holds
    a break, or after the last whole block when a break lies there or in the
    block before, found from the points the curve hands to the paint) lies under no
    line of its curve within one pixel column; or a line's low or high is not
    the value of such a sample within one column (pixels read as ink within
    `INK_TOLERANCE` of the pen in every clause);
(17) on those two Segments and on the burst window, at the full view, at a
    view of three bursts (an hour across the 57 s gap for the 42 h window)
    and at 200 samples across the start of a run, a pixel column farther
    than one column from every span of data holds ink in the channel's
    colour (gaps drawn as holes);
(18) at each of those views a panel's y range differs from the y range of
    the same Segment drawn in the tab without the lines (`without_lines`),
    each worked out again from what the curve paints (`settle_y`);
(19) at 200 samples across the start of a run (of a burst on the burst
    window), and at the full view, an hour and 200 samples of a 42 h window
    without a gap, a grab of the tab differs from the draw without the lines
    in any pixel, or the span item draws a line;
(20) on the window with the lone run at the full view, with Log X or Log Y
    on in the panels' menu or the FFT on in the top panel's menu, the span
    item of that panel draws a line; or in the linear mode, before and after,
    a panel's span item draws none;
(21) the Filter Data preview of the window with the lone run, with
    filtered arrays: at the full view the run is not inked in the modes
    that show the curve it belongs to: its filtered curve in After and
    Both, its removed curve in Removed (in the channel colour, in the rows
    of the run that no other sample within one column reaches), and its
    raw curve in Before (the grab differs in the run's columns from the
    same grab with the span items hidden);
(23) right after the draw, with no change of the view, on a 100 Hz window
    of 5,000 gaps and on the burst window: a sample a panel's curve leaves
    out of the paint (a block that holds a break, or after the last whole
    block when a break lies there or in the block before) lies under no line of its
    curve within one pixel column (from the line's low to its high), or a
    line's low or high is not the value of such a sample within one column;
    or a panel's curve paints blocks of another size than its view and
    width give (beyond pyqtgraph's hold of one per cent);
(24) the same after the window is resized to three sizes with the x range
    kept; each count of (23) and (24) follows a pump longer than the time a
    resize takes to settle (`RESIZE_SETTLE_MS`), so the curves have reduced
    their samples again for the new width;
(25) at the full view of the window of 5,000 gaps a panel holds more lines
    than its view is wide in pixels (plus two);
(26) in the preview, a grab of a panel changes when the hidden curves are
    taken out of the span item's curves (After: the raw curve; Before: the
    filtered and removed curves);
(27) in the preview in Before, the lone run drawn by its line in the faint
    raw pen differs by more than 12 (the sum of the three colour
    differences) from one stroke of that pen over the panel's background
    in any row of the run;
(28) at the full view of a 42 h window with two runs alone inside two long
    gaps (`off_scale_segment`), the first five to ten ranges above the rest
    and the second as far below, a panel holds fewer than two lines wholly
    beyond its y range, or no ink within one column of a run's column in
    the three rows at the top edge (first run) or at the bottom edge
    (second run), or a panel's y range differs from the draw without lines;
    or at an hour across the first run (the run in the y range) a line lies
    wholly beyond the y range;
(29) on a 100 Hz window of 2 h that ends in its only gap, at four views
    that reach its end: no sample after the last whole block is counted (the
    clause proves nothing), or a sample left out lies under no line, or a
    line's low or high is not the value of such a sample;
(30) on a window whose one short gap lies in the last whole block of a view
    that reaches its end, and none after it: no such view is found, or no
    sample after the last whole block is counted, or one lies under no line,
    or a line is not true;
(31) on a window whose one gap lies far from its end, at a view that reaches
    the end and leaves samples after the last whole block: no such view is
    found, or a panel holds a line in its last pixel column (those samples
    stay as the curve leaves them);
(32) on the window of 5,000 gaps right after the draw, with the events of
    the layout processed (the layout is the first resize of the new plots'
    views) and before the curves reduce their samples again: no panel paints
    blocks of another size than its view gives (the clause would prove
    nothing), or a sample left out lies under no line, or a line is not
    true;
(33) over 20 resize events in a row, with the events processed after each
    and no wait, then a pump longer than the settle: the curves of a plot
    are told to reduce their samples again more than once, or never;
(34) at the full view of a 42 h window with a run alone inside a gap whose
    values reach from below the y range to above it: a panel holds no ink in
    the run's column (or a column beside it) in the top rows, the bottom rows
    or the middle third of the panel, or a column of the run holds ink only
    near an edge (the run drawn as a mark);
(22) with the work of the span item's lines made to raise, at the full
    view of the window with the lone run and through four more changes of
    the view: the test process ends, a panel shows fewer than 50 pixel
    columns of its curve, or the log holds other than one line a panel about
    the lines not drawn.

Usage:
    QT_QPA_PLATFORM=offscreen python tests/timeseries_draw_unit.py

@author: ben kay (ben@auscope.org.au)

:license: MIT
"""

from __future__ import annotations

import hashlib
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

import mt_workbench  # noqa: E402
from mt_workbench.gui import channels, theme  # noqa: E402
from mt_workbench.gui.app import MainWindow  # noqa: E402
from mt_workbench.gui.filter_views import SeriesPreview  # noqa: E402
from mt_workbench.gui.jobs import JobRunner  # noqa: E402
from mt_workbench.gui.plots import WindowSpan, covered_series, follow_visible_y, stack_plots  # noqa: E402
from mt_workbench.gui.segment import Segment  # noqa: E402
from mt_workbench.gui.tabs.timeseries import MIN_SPAN_SAMPLES  # noqa: E402

JobRunner.run_now = lambda self, label, argv, **details: -1  # the runner starts no process
T0 = pd.Timestamp("2020-01-01T00:00:00Z")
FAILS: list[str] = []
# a pixel is ink of a pen within this sum of the three colour differences: a pen of the magnetics
# where a vertical grid line crosses it differs from the pen by 63, so 60 read it as no ink
INK_TOLERANCE = 100


def check(ok: bool, clause: int, message: str) -> None:
    """Record a failed clause."""
    if not ok:
        FAILS.append(f"({clause}) {message}")


def pump(app: QApplication, seconds: float = 0.3) -> None:
    """Let queued signals, layout and paint run."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()


def make_segment(fs: float, duration_s: float, covered: np.ndarray, seed: int) -> Segment:
    """Return a Segment of four channels, zero in the gaps as `load_segment` leaves them."""
    n = int(round(duration_s * fs))
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fs
    arrays = {}
    for k, (comp, amp) in enumerate((("hx", 1.0), ("hy", 2.0), ("ex", 50.0), ("ey", 80.0))):
        values = (amp * (rng.standard_normal(n) + 3 * np.sin(2 * np.pi * t / (40.0 + 7 * k)))).astype("float32")
        values[~covered] = 0.0
        arrays[comp] = values
    edges = np.diff(np.r_[1, covered.astype(np.int8), 1])
    gaps = [(int(a), int(b)) for a, b in zip(np.flatnonzero(edges == -1), np.flatnonzero(edges == 1))]
    return Segment(station="SYN", survey="syn", t0=T0, sample_rate=fs, n=n, arrays=arrays,
                   offsets={"hx": 10.0, "hy": -5.0, "ex": 100.0, "ey": 0.5},
                   gains={c: 1.0 for c in arrays}, gaps=gaps)


def burst_segment() -> Segment:
    """2400 Hz, 30 min, a 2 s burst every 30 s from 7 s."""
    fs, duration = 2400.0, 1800.0
    covered = np.zeros(int(duration * fs), bool)
    for start in np.arange(7.0, duration, 30.0):
        a = int(round(start * fs))
        covered[a:a + int(2 * fs)] = True
    return make_segment(fs, duration, covered, 1)


def continuous_segment(gap=None) -> Segment:
    """1000 Hz, 10 min, with one gap from `gap[0]` to `gap[1]` s if given."""
    fs, duration = 1000.0, 600.0
    covered = np.ones(int(duration * fs), bool)
    if gap is not None:
        covered[int(gap[0] * fs):int(gap[1] * fs)] = False
    return make_segment(fs, duration, covered, 2)


def mains_filtered(segment) -> dict:
    """Return float32 filtered arrays as a notch gives them: each channel less a 50 Hz sinusoid."""
    t = np.arange(segment.n) / segment.sample_rate
    out = {}
    for k, (comp, values) in enumerate(segment.arrays.items()):
        hum = (0.4 + 0.1 * k) * float(np.abs(values).max()) * np.sin(2 * np.pi * 50.0 * t + k)
        out[comp] = (values.astype("float64") - hum).astype("float32")
    return out


def curve_fault(x, y, want: int, idx: np.ndarray, fs: float, values: np.ndarray) -> str:
    """Return what is wrong with a curve that should hold the samples `idx` and one break per gap, or ""."""
    if x is None or y is None or x.size != want or y.size != want:
        return f"{0 if y is None else y.size} points, want {want} (the count)"
    data = np.isfinite(y)
    if int(data.sum()) != idx.size:
        return f"{int(data.sum())} finite points, want {idx.size} (the count of samples with data)"
    if not np.array_equal(x[data], idx / fs):
        return "a sample is not at its own time (the times)"
    if not np.allclose(y[data], values[idx], rtol=1e-6, atol=1e-6):
        return f"values differ by up to {float(np.max(np.abs(y[data] - values[idx]))):.3g} (the values)"
    return ""


def every_sample_series(segment) -> tuple[np.ndarray, dict]:
    """The reference arrays: every sample as float64, offset added, NaN in the gaps."""
    x = np.arange(segment.n) / segment.sample_rate
    series = {}
    for comp in theme.channel_order(segment.arrays):
        y = segment.arrays[comp].astype("float64")
        y += segment.offsets[comp]
        for a, b in segment.gaps:
            y[a:b] = np.nan
        series[comp] = y
    return x, series


def every_sample_draw(box: QWidget, segment) -> list:
    """Draw the segment into `box` with every sample; return the plots."""
    comps = theme.channel_order(segment.arrays)
    x, series = every_sample_series(segment)
    fs, n = segment.sample_rate, segment.n
    plots = stack_plots(box, comps, x, series, channels.unit, f"seconds since {segment.t0:%Y-%m-%d %H:%M:%S} UTC")
    duration = n / fs
    for plot in plots:
        vb = plot.getViewBox()
        vb.setMouseEnabled(x=True, y=False)
        vb.setLimits(xMin=0.0, xMax=duration, maxXRange=duration, minXRange=MIN_SPAN_SAMPLES / fs)
        follow_visible_y(plot)
    plots[0].setXRange(0.0, duration, padding=0)
    return plots


def grab(widget) -> np.ndarray:
    """Return a widget's pixels as an RGB array."""
    img = widget.grab().toImage().convertToFormat(QImage.Format_RGB32)
    w, h = img.width(), img.height()
    a = np.frombuffer(img.constBits(), np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine() // 4, 4)
    return a[:, :w, 2::-1].copy()


def ink_columns(plot, comp) -> int:
    """Return the number of pixel columns of a plot's view that hold the channel's pen colour."""
    rect = plot.getViewBox().sceneBoundingRect().toRect()
    img = plot.grab(rect).toImage().convertToFormat(QImage.Format_RGB32)
    w, h = img.width(), img.height()
    a = np.frombuffer(img.constBits(), np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine() // 4, 4)
    rgb = a[:, :w, 2::-1].astype(int)
    c = QColor(theme.colour(comp))
    ink = np.abs(rgb - np.array([c.red(), c.green(), c.blue()])).sum(axis=2) < INK_TOLERANCE
    return int(ink.any(axis=0).sum())


def ink_span(plot, comp) -> int:
    """Return the number of pixel columns from the first to the last that hold the channel's pen colour."""
    rect = plot.getViewBox().sceneBoundingRect().toRect()
    img = plot.grab(rect).toImage().convertToFormat(QImage.Format_RGB32)
    w, h = img.width(), img.height()
    a = np.frombuffer(img.constBits(), np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine() // 4, 4)
    c = QColor(theme.colour(comp))
    cols = np.flatnonzero((np.abs(a[:, :w, 2::-1].astype(int) - np.array([c.red(), c.green(), c.blue()]))
                           .sum(axis=2) < INK_TOLERANCE).any(axis=0))
    return int(cols[-1] - cols[0] + 1) if cols.size else 0


def curve_data(plot) -> tuple[np.ndarray, np.ndarray]:
    """Return the x and y a plot's curve was handed."""
    item = plot.getPlotItem().listDataItems()[0]
    return item.xData, item.yData


def segment_hash(segment) -> str:
    """Return the SHA-1 of a Segment's arrays."""
    h = hashlib.sha1()
    for comp in sorted(segment.arrays):
        h.update(comp.encode())
        h.update(np.ascontiguousarray(segment.arrays[comp]).view(np.uint8))
    return h.hexdigest()


def covered_index(segment) -> np.ndarray:
    """Return the indices of the samples that hold data."""
    covered = np.ones(segment.n, bool)
    for a, b in segment.gaps:
        covered[a:b] = False
    return np.flatnonzero(covered)


def break_times(segment) -> np.ndarray:
    """Return the time of each gap's first sample, or of the window's last sample for a gap that ends it.

    The gaps of the Segments built here are in order and apart.
    """
    n, fs = segment.n, segment.sample_rate
    return np.array([(a if b < n else n - 1) / fs for a, b in segment.gaps])


def set_view(app, plots, lo, hi) -> None:
    """Set the x range of a stack and let it settle."""
    plots[0].setXRange(lo, hi, padding=0)
    pump(app, 0.4)


def y_ranges(plots) -> list:
    """Return each panel's y range."""
    return [tuple(float(v) for v in p.getViewBox().viewRange()[1]) for p in plots]


def run_segment(lone: bool, end_run: bool = False) -> tuple[Segment, list]:
    """Return a Segment with short runs between gaps, and the runs as (first, end) samples.

    `lone`: the burst window with a run of 40 samples alone inside its first
    gap; `end_run`: 100 Hz, 2 h, data, a 30 s gap and a last run of 150
    samples that ends the window, its last 30 samples above its first 120;
    else a 10 Hz window of 42 h with a 6 h
    gap, a run of 80 samples, a 57 s gap, data, a 13 h gap, a run of 80
    samples, a 57 s gap and data. The runs hold values a little above the
    largest of the rest of the window, inside the margin the y range leaves
    above the data.
    """
    if end_run:
        fs, duration = 100.0, 7200.0
        covered = np.ones(int(duration * fs), bool)
        n = covered.size
        covered[n - 150 - 3000:n - 150] = False
        runs = [(n - 150, n)]
        seed = 6
    elif lone:
        fs, duration = 2400.0, 1800.0
        covered = np.zeros(int(duration * fs), bool)
        for start in np.arange(7.0, duration, 30.0):
            a = int(round(start * fs))
            covered[a:a + int(2 * fs)] = True
        a = int(round(21.3 * fs))  # inside the first gap, off the grid lines
        runs = [(a, a + 40)]
        seed = 1
    else:
        fs, duration = 10.0, 42 * 3600.0
        covered = np.ones(int(duration * fs), bool)
        runs = []
        for g0, r0 in ((20000.0, 41600.0), (80000.0, 126800.0)):
            covered[int(g0 * fs):int(r0 * fs)] = False
            covered[int((r0 + 8) * fs):int((r0 + 65) * fs)] = False
            runs.append((int(r0 * fs), int((r0 + 8) * fs)))
        seed = 3
    for a, b in runs:
        covered[a:b] = True
    segment = make_segment(fs, duration, covered, seed)
    rest = covered.copy()
    for a, b in runs:
        rest[a:b] = False
    rng = np.random.default_rng(7)
    for values in segment.arrays.values():
        hi, lo = float(values[rest].max()), float(values[rest].min())
        for a, b in runs:
            values[a:b] = (hi + (hi - lo) * rng.uniform(0.01, 0.06, b - a)).astype("float32")
            if end_run:  # the samples after the last whole block hold the run's largest values
                values[a:b - 30] = (hi + (hi - lo) * rng.uniform(0.01, 0.03, b - 30 - a)).astype("float32")
                values[b - 30:b] = (hi + (hi - lo) * rng.uniform(0.04, 0.06, 30)).astype("float32")
    return segment, runs


def many_gaps_segment(count: int) -> Segment:
    """Return a 100 Hz Segment that starts in a gap and holds `count` gaps of 1 to 600 samples.

    Runs of 1 to 3,000 samples alternate with the gaps (lengths drawn
    log-uniform); a run of 7 samples ends the window.
    """
    rng = np.random.default_rng(11)
    pieces = [np.zeros(250, bool)]
    for _k in range(count):
        pieces.append(np.ones(int(np.exp(rng.uniform(0, np.log(3000)))), bool))
        pieces.append(np.zeros(int(np.exp(rng.uniform(0, np.log(600)))), bool))
    pieces.append(np.ones(7, bool))
    covered = np.concatenate(pieces)
    return make_segment(100.0, covered.size / 100.0, covered, 5)


def off_scale_segment() -> tuple[Segment, list]:
    """Return a 10 Hz window of 42 h with two runs of 80 samples alone inside its two long gaps.

    The gaps run from 20,000 to 41,600 s and from 80,000 to 126,800 s; the
    runs start at 30,000 s and 100,000 s. The first run holds values five
    to ten ranges of the rest above it, the second as far below.
    """
    fs, duration = 10.0, 42 * 3600.0
    covered = np.ones(int(duration * fs), bool)
    for g0, g1 in ((20000.0, 41600.0), (80000.0, 126800.0)):
        covered[int(g0 * fs):int(g1 * fs)] = False
    runs = [(int(30000 * fs), int(30000 * fs) + 80), (int(100000 * fs), int(100000 * fs) + 80)]
    for a, b in runs:
        covered[a:b] = True
    segment = make_segment(fs, duration, covered, 3)
    rest = covered.copy()
    for a, b in runs:
        rest[a:b] = False
    rng = np.random.default_rng(8)
    for values in segment.arrays.values():
        hi, lo = float(values[rest].max()), float(values[rest].min())
        (a1, b1), (a2, b2) = runs
        values[a1:b1] = (hi + (hi - lo) * rng.uniform(5.0, 10.0, b1 - a1)).astype("float32")
        values[a2:b2] = (lo - (hi - lo) * rng.uniform(5.0, 10.0, b2 - a2)).astype("float32")
    return segment, runs


def end_segment(kind: str) -> Segment:
    """Return a 100 Hz window of 2 h whose gaps sit where a clause about the end of the window needs them.

    `kind` is "end gap" (one 60 s gap that ends the window), "near end" (one
    gap of 3 samples, 150 samples before the end) or "far" (one 60 s gap from
    1,000 s on, far from the end).
    """
    fs, duration = 100.0, 7200.0
    n = int(fs * duration)
    covered = np.ones(n, bool)
    if kind == "end gap":
        covered[n - 6000:] = False
    elif kind == "near end":
        covered[n - 150:n - 147] = False
    else:
        covered[100000:106000] = False
    return make_segment(fs, duration, covered, 9)


def crossing_segment() -> tuple[Segment, tuple]:
    """Return a 10 Hz window of 42 h with a run of 80 samples alone inside a gap, reaching from five ranges of
    the rest below them to five above."""
    fs, duration = 10.0, 42 * 3600.0
    covered = np.ones(int(duration * fs), bool)
    covered[int(20000 * fs):int(41600 * fs)] = False
    a = int(30000 * fs)
    covered[a:a + 80] = True
    segment = make_segment(fs, duration, covered, 3)
    rest = covered.copy()
    rest[a:a + 80] = False
    for values in segment.arrays.values():
        hi, lo = float(values[rest].max()), float(values[rest].min())
        values[a:a + 80] = np.linspace(lo - 5 * (hi - lo), hi + 5 * (hi - lo), 80).astype("float32")
    return segment, (a, a + 80)


def painted_blocks(curve) -> tuple[int, int, int]:
    """Return (samples a block, first sample, count of blocks) of the points a curve hands to the paint, or zeros."""
    x, xd = curve.xData, curve.curve.xData
    if xd is None or xd.size < 4 or xd.size % 2 or xd[0] != xd[1]:
        return 0, 0, 0
    c0, c1 = np.searchsorted(x, (xd[0], xd[2]))
    ds = int(c1 - c0)
    return (ds, int(c0) - ds // 2, xd.size // 2) if ds >= 2 else (0, 0, 0)


def end_view(app, plots, segment, want) -> tuple:
    """Set views that reach the window's end, from a little later starts on, until `want(ds, end, nan)` holds.

    Returns (start of the view, ds, end of the last whole block) of the first
    view where it holds, or None after a block's worth of starts.
    """
    fs, n = segment.sample_rate, segment.n
    curve = plots[0].getPlotItem().listDataItems()[0]
    nan = np.flatnonzero(np.isnan(curve.yData))
    for k in range(400):
        x0 = k / fs
        plots[0].setXRange(x0, n / fs, padding=0)
        pump(app, 0.05)
        ds, first, count = painted_blocks(curve)
        if ds and want(ds, first + count * ds, nan, curve.yData.size):
            pump(app, 0.3)
            ds2, first2, count2 = painted_blocks(curve)
            if (ds2, first2, count2) == (ds, first, count):
                return x0, ds, first + count * ds
    return None


def without_lines(plots) -> None:
    """Replace the span item of each plot by a plain `WindowSpan` of the same extent, which draws nothing."""
    for plot in plots:
        item = plot.getPlotItem()
        for span in [i for i in item.items if isinstance(i, WindowSpan)]:
            item.removeItem(span)
            item.addItem(WindowSpan(*span.span, plot_item=item))


def settle_y(app: QApplication, plots) -> None:
    """Work each panel's y range out again from what its curve now paints.

    The y range a panel holds after a change of the x range can depend on
    the views before it; worked out again here, it depends on the present
    view alone, so two draws can be compared.
    """
    for plot in plots:
        plot.getViewBox().updateAutoRange()
    pump(app, 0.3)


def span_item(plot):
    """Return the item of a plot that gives the window's extent."""
    return next(i for i in plot.getPlotItem().items if isinstance(i, WindowSpan))


def item_lines(plot) -> list:
    """Return (curve, x, low, high) of each line the span item of a plot holds at the present view.

    The item gives its lines per curve as arrays, or one tuple a line; an
    item without lines gives none.
    """
    item = span_item(plot)
    out = []
    for entry in (item.lines() if hasattr(item, "lines") else []):
        if np.ndim(entry[1]):
            out += [(entry[0], float(t), float(p), float(q)) for t, p, q in zip(entry[1], entry[2], entry[3])]
        else:
            out.append((entry[0], float(entry[1]), float(entry[2]), float(entry[3])))
    return out


def stale_blocks(plots) -> list:
    """Return, per panel, (block the curve paints, block its present view and width give) when they differ.

    The block a curve paints is read from its `PlotCurveItem` data (two
    points a block at the block's middle sample); the block of the view is
    pyqtgraph's rule (the view's width over the mean spacing of the curve's
    x, over the view's width in pixels times five), with its hold of one per
    cent. A panel whose curve is not reduced at either gives nothing.
    """
    out = []
    for plot in plots:
        curve = plot.getPlotItem().listDataItems()[0]
        vb = plot.getViewBox()
        x, xd = curve.xData, curve.curve.xData
        painted = 1
        if xd is not None and xd.size >= 4 and xd[0] == xd[1]:
            c0, c1 = np.searchsorted(x, (xd[0], xd[2]))
            painted = int(c1 - c0)
        x0, x1 = vb.viewRange()[0]
        dx = float(x[-1] - x[0]) / (x.size - 1)
        want = int(max(1.0, (x1 - x0) / dx / (vb.width() * 5.0)))
        if abs(painted - want) > 0.01 * max(painted, want):
            out.append((painted, want))
    return out


def cover(plot) -> tuple[int, int, int, int, int]:
    """Count, at the present view, the samples the panel's curve leaves out of the paint against its lines.

    Returns (samples left out, of them after the last whole block, of them
    under no line, lines, lines whose low or high is not the value of a
    sample left out within one pixel column of it). A sample is under a line
    when a line of its curve lies within one pixel column of it and the
    sample's value lies from its low to its high.
    """
    curve = plot.getPlotItem().listDataItems()[0]
    vb = plot.getViewBox()
    x0, x1 = vb.viewRange()[0]
    pixel = (x1 - x0) / vb.width()
    blocks, tail = left_out(curve, x0, x1)
    left = np.r_[blocks, tail].astype(np.int64)
    lines = sorted((t, p, q) for c, t, p, q in item_lines(plot) if c is curve)
    lx = np.array([ln[0] for ln in lines])
    lo = np.array([ln[1] for ln in lines])
    hi = np.array([ln[2] for ln in lines])
    xs, ys = curve.xData[left], curve.yData[left].astype(float)
    under = np.zeros(left.size, bool)
    if lines:
        i0 = np.searchsorted(lx, xs - pixel, side="left")
        i1 = np.searchsorted(lx, xs + pixel, side="right")
        for k in range(6):
            j = np.minimum(i0 + k, lx.size - 1)
            under |= (i0 + k < i1) & (lo[j] <= ys) & (ys <= hi[j])
    unsupported = 0
    order = np.argsort(xs)
    xs_sorted, ys_sorted = xs[order], ys[order]
    for t, p, q in lines:
        a, b = np.searchsorted(xs_sorted, (t - pixel, t + pixel + 1e-12 * max(1.0, abs(t))))
        near = ys_sorted[a:b]
        unsupported += int(not (np.any(near == p) and np.any(near == q)))
    return left.size, tail.size, int((~under).sum()), len(lines), unsupported


def colour_mask(rgb: np.ndarray, colour) -> np.ndarray:
    """Return the pixels of an RGB array within `INK_TOLERANCE` of a colour (the sum of the three differences)."""
    c = QColor(colour)
    return np.abs(rgb.astype(int) - np.array([c.red(), c.green(), c.blue()])).sum(axis=2) < INK_TOLERANCE


def panel_frame(plot) -> tuple:
    """Return the view rectangle in widget pixels and the view range: (left, top, width, height, x0, x1, y0, y1)."""
    vb = plot.getViewBox()
    r = vb.sceneBoundingRect()
    (x0, x1), (y0, y1) = vb.viewRange()
    return r.left(), r.top(), r.width(), r.height(), x0, x1, y0, y1


def run_columns_unlinked(plot, colour, t, v, run, rgb=None) -> tuple[int, int, int]:
    """Return the columns of the runs in view, those with no ink in the rows only a run reaches, and those without such rows.

    t, v: times and values of the samples with data; run: which of them
    belong to a short run.
    """
    left, top, width, height, x0, x1, y0, y1 = panel_frame(plot)
    ink = colour_mask(grab(plot) if rgb is None else rgb, colour)
    c_lo, c_hi = int(np.ceil(left)), int(np.floor(left + width)) - 1
    r_lo, r_hi = int(np.ceil(top)), int(np.floor(top + height)) - 1
    col = np.floor(left + (t - x0) / (x1 - x0) * width).astype(np.int64)
    row = np.floor(top + (y1 - v) / (y1 - y0) * height).astype(np.int64)
    col = np.minimum(col, c_hi)  # a sample in the column the panel cuts reads in the last whole one
    cols = [c for c in np.unique(col[run]) if c_lo <= c <= c_hi]
    missing = bare = 0
    for c in cols:
        mine = run & (col == c)
        rows = np.arange(max(int(row[mine].min()), r_lo), min(int(row[mine].max()), r_hi) + 1)
        near = ~run & (np.abs(col - c) <= 1)
        if near.any():
            rows = rows[(rows < row[near].min() - 1) | (rows > row[near].max() + 1)]
        if rows.size == 0:
            bare += 1
        elif not ink[rows, c].any():
            missing += 1
    return len(cols), missing, bare


def left_out(curve, x0: float, x1: float) -> tuple[np.ndarray, np.ndarray]:
    """Return the samples with data in x0 to x1 that the curve hands no point of to the paint.

    Worked out from the points the curve hands to the paint (its
    `PlotCurveItem`'s data): with peak decimation they are two points a block
    at the time of the block's middle sample, NaN for a block that holds a
    break. Returns the samples of such blocks, and those after the last whole
    block when a break lies among them or in the block before them.
    """
    x, y = curve.xData, curve.yData
    xd, yd = curve.curve.xData, curve.curve.yData
    none = np.empty(0, np.int64)
    if xd is None or xd.size < 4 or xd.size % 2 or not np.array_equal(xd[0::2], xd[1::2]):
        return none, none  # not reduced: every handed point is painted
    centre = np.searchsorted(x, xd[0::2])
    ds = int(centre[1] - centre[0])
    first = int(centre[0]) - ds // 2
    blocks = np.flatnonzero(np.isnan(yd[0::2]))
    idx = (first + blocks[:, None] * ds + np.arange(ds)).ravel()
    end = first + centre.size * ds
    tail = np.arange(end, x.size)
    if not np.isnan(y[max(end - ds, 0):]).any():  # no break in the stretch nor in the block before it
        tail = none
    out = []
    for part in (idx, tail):
        part = part[(part >= 0) & (part < x.size)]
        out.append(part[np.isfinite(y[part]) & (x[part] >= x0) & (x[part] <= x1)])
    return out[0], out[1]


def ink_in_gaps(plot, colour, spans_t, rgb=None) -> int:
    """Return the pixel columns of a panel that hold ink and lie farther than one column from every span of data."""
    left, _top, width, _height, x0, x1, _y0, _y1 = panel_frame(plot)
    ink = colour_mask(grab(plot) if rgb is None else rgb, colour)
    c_lo, c_hi = int(np.ceil(left)), int(np.floor(left + width)) - 1
    data = np.zeros(ink.shape[1] + 2, bool)
    for a, b in spans_t:
        if b < x0 or a > x1:
            continue
        ca = int(np.floor(left + (max(a, x0) - x0) / (x1 - x0) * width))
        cb = int(np.floor(left + (min(b, x1) - x0) / (x1 - x0) * width))
        data[max(ca - 1, 0):cb + 2] = True
    inked = np.flatnonzero(ink[:, c_lo:c_hi + 1].any(axis=0)) + c_lo
    return int(np.sum(~data[inked]))


def spans_in_time(segment) -> list:
    """Return the first and last time of each span of data of a Segment."""
    covered = np.ones(segment.n, bool)
    for a, b in segment.gaps:
        covered[a:b] = False
    d = np.diff(np.r_[0, covered.astype(np.int8), 0])
    fs = segment.sample_rate
    return [(a / fs, (b - 1) / fs) for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1))]


def main() -> int:
    print(__doc__.split("**This test fails if**")[1].split("Usage:")[0].strip())
    print()
    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow()
    window.resize(1600, 1000)
    window.show()
    tab = window.timeseries_tab
    window.tabs.setCurrentWidget(tab)
    pump(app)
    burst = burst_segment()
    fs, n = burst.sample_rate, burst.n
    duration = n / fs
    idx = covered_index(burst)
    hash_before = segment_hash(burst)
    arrays_before = dict(burst.arrays)
    tab.draw(burst)  # the first draw of this window
    pump(app, 1.0)

    # (2) every panel drawn at the full view
    inks = {comp: ink_columns(plot, comp) for comp, plot in zip(tab.comps, tab.plots)}
    print(f"  (2) burst window, full view: pixel columns in the pen colour per panel {inks}")
    for comp, k in inks.items():
        check(k >= 50, 2, f"{comp} panel shows {k} pixel columns at the full view of a burst window")

    # (1) what the curves are handed
    want = idx.size + len(burst.gaps)
    held = 0
    x_kept = None
    for comp, plot in zip(tab.comps, tab.plots):
        x, y = curve_data(plot)
        x_kept = x
        held += y.nbytes
        print(f"  (1) {comp}: {y.size:,} points ({y.nbytes:,} bytes) for {idx.size:,} samples with data and "
              f"{len(burst.gaps)} gaps in a window of {n:,}")
        check(x.size == want and y.size == want, 1, f"{comp}: {y.size} points, want {want}")
        check(x.dtype == np.float64 and y.dtype == np.float64, 1, f"{comp}: dtypes {x.dtype}, {y.dtype}")
        if x.size != want:
            continue
        check(bool(np.all(np.diff(x) > 0)), 1, f"{comp}: x not increasing")
        data = np.isfinite(y)
        check(int(data.sum()) == idx.size, 1, f"{comp}: {int(data.sum())} finite points, want {idx.size}")
        if int(data.sum()) == idx.size:
            check(np.array_equal(x[data], idx / fs), 1, f"{comp}: a sample is not at its own time")
            check(np.array_equal(y[data], burst.arrays[comp][idx].astype("float64") + burst.offsets[comp]), 1,
                  f"{comp}: a sample's value is not the segment's plus the offset")
            breaks = x[~data]
            check(np.array_equal(breaks, break_times(burst)), 1,
                  f"{comp}: break points at {breaks[:3]} ..., want the first sample of each gap "
                  f"{break_times(burst)[:3]} ...")
    held += 0 if x_kept is None else x_kept.nbytes
    one_copy = 8 * n
    print(f"  (1) the tab holds {held:,} bytes in x and its curves; one float64 copy of the window is {one_copy:,}")
    check(held < one_copy, 1, f"the tab holds {held} bytes, one float64 copy of the window is {one_copy}")

    # (10) the Segment is unchanged
    check(tab.segment is burst, 10, "the tab does not keep the Segment it drew")
    check(segment_hash(burst) == hash_before, 10, "the draw changed the Segment's arrays")
    check(all(burst.arrays[c] is arrays_before[c] for c in arrays_before), 10, "the Segment holds other arrays")
    print(f"  (10) Segment arrays SHA-1 {hash_before[:12]} before the draw, {segment_hash(burst)[:12]} after")

    # the reference: every sample drawn in a box of the same size
    ref_box = QWidget()
    QVBoxLayout(ref_box).setContentsMargins(0, 0, 0, 0)
    ref_box.resize(tab.plot_box.size())
    ref_box.show()
    ref = every_sample_draw(ref_box, burst)
    pump(app, 1.0)

    # (3) and (9): views inside a burst, across a burst start, one burst, gap only
    starts = [b for _a, b in burst.gaps if b < n]  # the first sample of each burst
    b3 = starts[3]
    views = {"200 samples inside a burst": ((b3 + 1500) / fs, (b3 + 1700) / fs),
             "200 samples across a burst start": ((b3 - 100) / fs, (b3 + 100) / fs)}
    for name, (lo, hi) in views.items():
        set_view(app, tab.plots, lo, hi)
        set_view(app, ref, lo, hi)
        a, b = grab(tab.plot_box), grab(ref_box)
        differ = int((a != b).any(axis=2).sum()) if a.shape == b.shape else -1
        yt, yr = y_ranges(tab.plots), y_ranges(ref)
        same_y = all(abs(p - q) <= 1e-9 * max(1.0, abs(q)) for r1, r2 in zip(yt, yr) for p, q in zip(r1, r2))
        print(f"  (3) {name}: {differ} pixels differ from the reference; y ranges equal: {same_y}")
        check(differ == 0, 3, f"{name}: {differ} pixels differ from the reference")
        check(same_y, 3, f"{name}: y ranges {yt} against the reference's {yr}")
    lo, hi = (b3 - 0.5 * fs) / fs, (b3 + 2.5 * fs) / fs  # one burst and a little gap either side
    set_view(app, tab.plots, lo, hi)
    set_view(app, ref, lo, hi)
    yt, yr = y_ranges(tab.plots), y_ranges(ref)
    fit = all(abs(p - q) <= 1e-6 * max(1.0, abs(q)) for r1, r2 in zip(yt, yr) for p, q in zip(r1, r2))
    print(f"  (9) one burst ({lo:.1f} to {hi:.1f} s): y ranges as the reference's: {fit}")
    check(fit, 9, f"y ranges at one burst {yt}, the reference's {yr}")
    before_gap = y_ranges(tab.plots)
    gap_view = (8.9999, 30.0)  # the first gap from its first sample: no sample with data inside
    set_view(app, tab.plots, *gap_view)
    set_view(app, ref, *gap_view)
    after_gap, ref_gap = y_ranges(tab.plots), y_ranges(ref)
    print(f"  (9) gap only ({gap_view[0]} to {gap_view[1]} s): y range kept from the view before: {after_gap == before_gap} "
          f"(reference: {ref_gap == yr})")
    check(after_gap == before_gap, 9, f"a gap-only view changed the y ranges {before_gap} to {after_gap}")

    # (5) View All
    for how in ("the A button", "View All"):
        set_view(app, tab.plots, 100.0, 110.0)
        if how == "the A button":
            for plot in tab.plots:
                plot.getPlotItem().autoBtnClicked()
        else:
            tab.plots[0].getViewBox().autoRange()
        pump(app, 0.6)
        got = tuple(float(v) for v in tab.plots[0].getViewBox().viewRange()[0])
        print(f"  (5) {how} from 100 to 110 s: x {got[0]:.3f} to {got[1]:.3f} s")
        check(abs(got[0]) < 1e-6 and abs(got[1] - duration) < 1e-6, 5, f"{how} shows {got}, not 0 to {duration}")
        for plot in tab.plots:  # back to the tab's own following of the visible y
            follow_visible_y(plot)

    # (12) View All with Log X or the FFT on in a panel's menu
    top = tab.plots[0]
    top_item, top_vb = top.getPlotItem(), top.getViewBox()
    others = [item for item in top_item.items if item not in top_item.listDataItems()]  # the span item

    def log_x(state):
        for plot in tab.plots:
            plot.getPlotItem().setLogMode(x=state)

    def fft(state):
        top_item.ctrl.fftCheck.setChecked(state)

    def view_all_in(mode, bare=False):
        """View All from 100 to 110 s with a mode switched on; the x range and the ink extent."""
        set_view(app, tab.plots, 100.0, 110.0)
        mode(True)
        pump(app, 0.4)
        if bare:
            for item in others:
                top_item.removeItem(item)
        top_vb.autoRange()
        pump(app, 0.6)
        got = tuple(float(v) for v in top_vb.viewRange()[0])
        cols = ink_span(top, tab.comps[0])
        if bare:
            for item in others:
                top_item.addItem(item)
        mode(False)
        pump(app, 0.4)
        return got, cols

    width = top_vb.sceneBoundingRect().toRect().width()
    check(len(others) == 1, 12, f"the top panel holds {len(others)} items besides its curve, want the span item")
    for name, mode in (("Log X", log_x), ("FFT", fft)):
        got, cols = view_all_in(mode)
        bare, _cols = view_all_in(mode, bare=True)
        same = all(abs(p - q) <= 1e-9 * max(1.0, abs(q)) for p, q in zip(got, bare))
        print(f"  (12) {name}: View All x {got[0]:.4g} to {got[1]:.4g}, without the span item {bare[0]:.4g} to "
              f"{bare[1]:.4g}; curve ink over {cols} of {width} pixel columns")
        check(same, 12, f"{name}: View All gives {got}, the plot without the span item {bare}")
        if name == "Log X":
            check(cols >= width / 4, 12, f"{name}: the curve fills {cols} of {width} pixel columns after View All")
        else:  # the spectrum of a window with NaN breaks is all NaN and draws nothing, so the axis is checked
            check(got[1] <= 1.1 * fs / 2, 12, f"{name}: View All runs to {got[1]:g}, past the Nyquist frequency")
    set_view(app, tab.plots, 100.0, 110.0)
    top_vb.autoRange()
    pump(app, 0.6)
    got = tuple(float(v) for v in top_vb.viewRange()[0])
    print(f"  (12) linear again: View All x {got[0]:.3f} to {got[1]:.3f} s")
    check(abs(got[0]) < 1e-6 and abs(got[1] - duration) < 1e-6, 12, f"linear again: View All shows {got}")
    for plot in tab.plots:
        follow_visible_y(plot)

    # (6) zoom limits
    vb = tab.plots[0].getViewBox()
    limits = vb.state["limits"]
    set_view(app, tab.plots, -50.0, duration + 50.0)
    wide = tuple(float(v) for v in vb.viewRange()[0])
    set_view(app, tab.plots, 900.0, 900.0 + 2 / fs)
    narrow = tuple(float(v) for v in vb.viewRange()[0])
    print(f"  (6) limits x {limits['xLimits']}, x range {limits['xRange']}; asked -50 to {duration + 50:g}: got "
          f"{wide[0]:.3f} to {wide[1]:.3f}; asked 2 samples: got {(narrow[1] - narrow[0]) * fs:.2f} samples")
    check(list(limits["xLimits"]) == [0.0, duration], 6, f"x limits {limits['xLimits']}")
    check(abs(limits["xRange"][0] - MIN_SPAN_SAMPLES / fs) < 1e-12 and limits["xRange"][1] == duration, 6,
          f"x range limits {limits['xRange']}")
    check(wide[0] >= -1e-9 and wide[1] <= duration + 1e-9, 6, f"a range beyond the window gave {wide}")
    check((narrow[1] - narrow[0]) * fs >= MIN_SPAN_SAMPLES - 1e-6, 6, f"a 2-sample range gave {narrow}")

    # (7) Use visible range as processing window
    sent = []
    tab.processing_window_selected.connect(lambda a, b: sent.append((a, b)))
    set_view(app, tab.plots, 600.0, 1200.0)
    tab.use_as_processing_window()
    print(f"  (7) Use visible range at 600 to 1200 s sends {sent}")
    check(sent[-1:] == [("2020-01-01 00:10", "2020-01-01 00:20")], 7, f"sent {sent}")

    # (8) goto_time
    for at, want_range in ((900.0, (600.0, 1200.0)), (60.0, (0.0, 360.0)), (1790.0, (1490.0, 1800.0))):
        tab.goto_time(T0 + pd.Timedelta(seconds=at))
        pump(app, 0.3)
        got = tuple(float(v) for v in vb.viewRange()[0])
        print(f"  (8) goto_time {at:g} s: x {got[0]:.3f} to {got[1]:.3f}")
        check(all(abs(p - q) < 1e-6 for p, q in zip(got, want_range)), 8, f"goto_time {at} gave {got}")

    # (4) a continuous window without a gap: the same arrays and pixels as the reference
    plain = continuous_segment()
    tab.draw(plain)
    ref_plots = every_sample_draw(ref_box, plain)
    pump(app, 1.0)
    x_ref, s_ref = every_sample_series(plain)
    for comp, plot in zip(tab.comps, tab.plots):
        x, y = curve_data(plot)
        same = (x.dtype == x_ref.dtype and y.dtype == s_ref[comp].dtype and np.array_equal(x, x_ref)
                and np.array_equal(y, s_ref[comp]))
        check(same, 4, f"{comp}: arrays differ from the reference's on a window without a gap")
    a, b = grab(tab.plot_box), grab(ref_box)
    differ = int((a != b).any(axis=2).sum()) if a.shape == b.shape else -1
    print(f"  (4) continuous, no gap: arrays equal the reference's; full view: {differ} pixels differ")
    check(differ == 0, 4, f"{differ} pixels differ at the full view of a window without a gap")
    del ref_plots

    # (11) the Filter Data preview
    preview = SeriesPreview()
    preview.resize(1400, 700)
    preview.show()
    filtered = mains_filtered(burst)
    preview.show_result(SimpleNamespace(segment=burst, filtered=filtered))
    pump(app, 0.5)
    for comp in ("hx", "ey"):
        for kind, items, values in (("raw", preview.raw_items, burst.arrays[comp].astype("float64")),
                                    ("filtered", preview.filtered_items, filtered[comp].astype("float64")),
                                    ("removed", preview.removed_items,
                                     burst.arrays[comp].astype("float64") - filtered[comp])):
            item = items[comp]
            x, y = item.xData, item.yData
            failed = curve_fault(x, y, want, idx, fs, values)
            print(f"  (11) preview {kind} {comp}: {0 if y is None else y.size:,} points, the samples with data at "
                  f"their times and values: {failed or 'yes'}")
            check(not failed, 11, f"preview {kind} {comp}: {failed}")
    preview.show_result(SimpleNamespace(segment=plain, filtered=None))
    pump(app, 0.3)
    own = all(np.shares_memory(preview.raw_items[c].yData, plain.arrays[c]) for c in preview.raw_items)
    print(f"  (11) preview of a window without a gap: raw curves handed the segment's own arrays: {own}")
    check(own, 11, "the preview copied the arrays of a window without a gap")

    # (13) the dtypes and bytes of the preview curves, with and without a gap
    gapped = continuous_segment(gap=(200.0, 230.0))
    g_idx = covered_index(gapped)
    g_want = g_idx.size + len(gapped.gaps)
    g_filtered = mains_filtered(gapped)
    preview.show_result(SimpleNamespace(segment=gapped, filtered=g_filtered))
    pump(app, 0.5)
    for comp in theme.channel_order(gapped.arrays):
        curves = {"raw": preview.raw_items[comp].yData, "filtered": preview.filtered_items[comp].yData,
                  "removed": preview.removed_items[comp].yData}
        dtypes = {kind: str(y.dtype) for kind, y in curves.items()}
        held = sum(y.nbytes for y in curves.values())
        three = 3 * 4 * gapped.n
        removed = gapped.arrays[comp].astype("float64") - g_filtered[comp]
        failed = curve_fault(preview.removed_items[comp].xData, curves["removed"], g_want, g_idx,
                             gapped.sample_rate, removed)
        print(f"  (13) preview with a gap, {comp}: dtypes {dtypes}, y bytes {held:,} (three float32 copies of the "
              f"window {three:,}); removed is raw minus filtered: {failed or 'yes'}")
        check(all(d == "float32" for d in dtypes.values()), 13, f"{comp} with a gap: dtypes {dtypes}")
        check(held <= three, 13, f"{comp} with a gap: the three curves hold {held} bytes, more than {three}")
        check(not failed, 13, f"{comp} with a gap: removed curve: {failed}")
    p_filtered = mains_filtered(plain)
    preview.show_result(SimpleNamespace(segment=plain, filtered=p_filtered))
    pump(app, 0.5)
    shared = all(np.shares_memory(preview.filtered_items[c].yData, p_filtered[c]) for c in preview.filtered_items)
    removed_dtypes = sorted({str(preview.removed_items[c].yData.dtype) for c in preview.removed_items})
    print(f"  (13) preview without a gap: filtered curves the filtered arrays themselves: {shared}; removed curve "
          f"dtypes {removed_dtypes}")
    check(shared, 13, "without a gap the preview copied the filtered arrays")
    check(removed_dtypes == ["float64"], 13, f"without a gap the removed curves are {removed_dtypes}")

    # (14) gaps out of order, touching, overlapping and nested
    holes = [(5000, 9000), (60000, 61000), (100000, 101000), (300000, 330000)]  # in order and apart
    odd_gaps = [(300000, 320000), (100000, 100500), (5000, 7000), (60000, 61000), (310000, 330000),
                (100500, 101000), (7000, 9000), (6000, 6500)]  # the same holes
    mask = np.ones(600000, bool)
    for a, b in holes:
        mask[a:b] = False
    ordered = make_segment(1000.0, 600.0, mask, 4)
    odd = make_segment(1000.0, 600.0, mask, 4)
    check(ordered.gaps == holes, 14, f"the ordered Segment lists {ordered.gaps}")
    odd.gaps = odd_gaps
    handed = {}
    for name, seg in (("ordered", ordered), ("odd", odd)):
        tab.draw(seg)
        pump(app, 0.3)
        handed[name] = [curve_data(plot) for plot in tab.plots]
    o_idx = np.flatnonzero(mask)
    for comp, (xo, yo), (xd, yd) in zip(tab.comps, handed["ordered"], handed["odd"]):
        do, dd = np.isfinite(yo), np.isfinite(yd)
        same = np.array_equal(xo[do], xd[dd]) and np.array_equal(yo[do], yd[dd])
        on_data = np.isin(np.rint(xd[~dd] * 1000.0).astype(np.int64), o_idx)
        k = np.rint(xd * 1000.0).astype(np.int64)
        joined = int(np.sum(dd[:-1] & dd[1:] & (np.diff(k) != 1)))
        print(f"  (14) {comp}: gaps listed out of order: {int(dd.sum()):,} samples with data as in order "
              f"({int(do.sum()):,}): {same}; {int((~dd).sum())} break points, {int(on_data.sum())} on a sample with "
              f"data; {joined} pairs of samples joined across a hole")
        check(same, 14, f"{comp}: gaps out of order hand other samples than the same gaps in order")
        check(not on_data.any(), 14, f"{comp}: {int(on_data.sum())} break points on a sample with data")
        check(joined == 0, 14, f"{comp}: {joined} pairs of handed samples joined across a hole")

    # (15) a window that is all gap
    empty = make_segment(1000.0, 60.0, np.zeros(60000, bool), 5)
    try:
        tab.draw(empty)
        pump(app, 0.5)
        raised = ""
    except Exception as exc:  # noqa: BLE001 (the clause is that the draw does not raise)
        raised = f"{type(exc).__name__}: {exc}"
    check(not raised, 15, f"the draw of an all-gap window raised {raised}")
    if not raised:
        finite = [int(np.isfinite(curve_data(plot)[1]).sum()) for plot in tab.plots]
        inks = [ink_columns(plot, comp) for comp, plot in zip(tab.comps, tab.plots)]
        print(f"  (15) all gap: finite points per panel {finite}, ink columns {inks}")
        check(not any(finite) and not any(inks), 15, f"an all-gap window: finite points {finite}, ink {inks}")

    # (16) to (20): short runs between gaps, the tab with its span items against the same draw without lines
    window.tabs.setCurrentWidget(tab)  # the tab on show, laid out at the window's width
    pump(app, 0.5)
    lone, lone_runs = run_segment(lone=True)
    long_win, long_runs = run_segment(lone=False)
    end_win, end_runs = run_segment(lone=False, end_run=True)
    no_gap = make_segment(10.0, 42 * 3600.0, np.ones(42 * 36000, bool), 4)
    cases = {"lone run": (lone, lone_runs), "42 h": (long_win, long_runs), "end run": (end_win, end_runs),
             "burst": (burst, []), "42 h without a gap": (no_gap, [])}
    for name, (seg, runs) in cases.items():
        fs, n = seg.sample_rate, seg.n
        spans_t = spans_in_time(seg)
        inner = [b for a, b in seg.gaps if 0 < a and b < n]
        if name == "42 h":
            g = seg.gaps[1]  # the 57 s gap after the first run
            mid = 0.5 * (g[0] + g[1]) / fs
            middle = ("an hour across the 57 s gap", mid - 1800.0, mid + 1800.0)
        elif name == "42 h without a gap":
            middle = ("an hour", n / fs / 2 - 1800.0, n / fs / 2 + 1800.0)
        elif name == "end run":
            middle = ("the last hour", n / fs - 3600.0, n / fs)
        else:
            k = spans_t[10][0]
            middle = ("three bursts", k - 1.0, k + 63.0)
        start = runs[0][0] if runs else (inner[10] if inner else n // 2)
        views = [("full", 0.0, n / fs), middle, ("200 samples", (start - 100) / fs, (start + 100) / fs)]
        idx = covered_index(seg)
        t = idx / fs
        run = np.zeros(idx.size, bool)
        for a, b in runs:
            run |= (idx >= a) & (idx < b)
        seen = {}
        for bare in (False, True):  # the tab as drawn, then the same draw with a plain `WindowSpan`
            tab.draw(seg)
            if bare:
                without_lines(tab.plots)
            pump(app, 1.0)
            for label, lo, hi in views:
                set_view(app, tab.plots, lo, hi)
                settle_y(app, tab.plots)
                seen[bare, label] = (grab(tab.plot_box), y_ranges(tab.plots), [len(item_lines(p)) for p in tab.plots])
                if bare:
                    continue
                holes = [ink_in_gaps(plot, theme.colour(comp), spans_t) for comp, plot in zip(tab.comps, tab.plots)]
                print(f"  (17) {name}, {label}: lines per panel {seen[bare, label][2]}; ink columns away from the "
                      f"data {holes}")
                check(not any(holes), 17, f"{name}, {label}: {holes} ink columns farther than one column from the data")
                if label != "full" or not runs:
                    continue
                for comp, plot in zip(tab.comps, tab.plots):
                    v = seg.arrays[comp][idx].astype("float64") + seg.offsets[comp]
                    cols, missing, none = run_columns_unlinked(plot, theme.colour(comp), t, v, run)
                    left, tail, not_under, _count, unsupported = cover(plot)
                    print(f"  (16) {name} {comp}: {cols} run columns, {missing} without ink in the rows only the run "
                          f"reaches, {none} without such rows; {left} samples left out of the paint beside a "
                          f"break ({tail} after the last block), {not_under} not under a line; {unsupported} lines "
                          f"without a sample of their low and high within a pixel")
                    check(cols > 0 and missing == 0 and none == 0, 16,
                          f"{name} {comp}: {cols} run columns, {missing} without ink, {none} without rows of the run alone")
                    check(left > 0 and not_under == 0 and unsupported == 0, 16,
                          f"{name} {comp}: {not_under} of {left} samples left out of the paint not under a line, "
                          f"{unsupported} lines without their samples")
            if name == "lone run" and not bare:
                # (20) the plot menu's transforms
                set_view(app, tab.plots, 0.0, n / fs)
                before = [len(item_lines(plot)) for plot in tab.plots]
                got = {}
                for mode, on in (("Log X", lambda s: [p.getPlotItem().setLogMode(x=s) for p in tab.plots]),
                                 ("Log Y", lambda s: [p.getPlotItem().setLogMode(y=s) for p in tab.plots]),
                                 ("FFT", lambda s: tab.plots[0].getPlotItem().ctrl.fftCheck.setChecked(s))):
                    on(True)
                    pump(app, 0.5)
                    got[mode] = [len(item_lines(plot)) for plot in (tab.plots[:1] if mode == "FFT" else tab.plots)]
                    on(False)
                    pump(app, 0.4)
                set_view(app, tab.plots, 0.0, n / fs)
                again = [len(item_lines(plot)) for plot in tab.plots]
                print(f"  (20) lone run, full view: lines {before}; in {got}; linear again {again}")
                check(all(k > 0 for k in before) and not any(sum(v) for v in got.values())
                      and all(k > 0 for k in again), 20,
                      f"lines {before} linear, {got} in the transforms, {again} linear again")
        for label, _lo, _hi in views:
            (a, yt, lines), (b, yb, _none) = seen[False, label], seen[True, label]
            differ = int((a != b).any(axis=2).sum()) if a.shape == b.shape else -1
            same_y = all(abs(p - q) <= 1e-9 * max(1.0, abs(q)) for r1, r2 in zip(yt, yb) for p, q in zip(r1, r2))
            print(f"  (18) {name}, {label}: y ranges as the draw without lines: {same_y}; {differ} pixels differ")
            check(same_y, 18, f"{name}, {label}: y ranges {yt} against {yb} without lines")
            if label == "200 samples" or name == "42 h without a gap":
                print(f"  (19) {name}, {label}: {differ} pixels differ from the draw without lines; lines {lines}")
                check(differ == 0 and not any(lines), 19,
                      f"{name}, {label}: {differ} pixels differ from the draw without lines, lines {lines}")

    # (21) the preview of the window with the lone run
    lone_filtered = mains_filtered(lone)
    preview.show_result(SimpleNamespace(segment=lone, filtered=lone_filtered))
    pump(app, 0.8)
    idx = covered_index(lone)
    t = idx / lone.sample_rate
    run = (idx >= lone_runs[0][0]) & (idx < lone_runs[0][1])
    for mode in ("After", "Both", "Removed", "Before"):
        preview.mode = mode
        preview.restyle()
        pump(app, 0.6)
        result = {}
        for comp, plot in preview.plots.items():
            raw = lone.arrays[comp][idx].astype("float64")
            if mode == "Before":
                spans = [span_item(p) for p in preview.plots.values()]
                shown = grab(plot)
                for item in spans:
                    item.setVisible(False)
                pump(app, 0.3)
                hidden = grab(plot)
                for item in spans:
                    item.setVisible(True)
                pump(app, 0.3)
                left, top, width, height, x0, x1, _y0, _y1 = panel_frame(plot)
                cols = np.unique(np.floor(left + (t[run] - x0) / (x1 - x0) * width).astype(np.int64))
                rows = slice(int(np.ceil(top)), int(np.floor(top + height)))
                differs = [bool((shown[rows, c] != hidden[rows, c]).any()) for c in cols]
                result[comp] = (len(cols), len(cols) - sum(differs), 0)
            else:
                values = lone_filtered[comp][idx].astype("float64") if mode != "Removed" else raw - lone_filtered[comp][idx]
                result[comp] = run_columns_unlinked(plot, theme.colour(comp), t, values, run)
        print(f"  (21) preview {mode}, full view: (run columns, without ink, without rows of the run alone) {result}")
        for comp, (cols, missing, bare) in result.items():
            check(cols > 0 and missing == 0 and bare == 0, 21,
                  f"preview {mode} {comp}: {cols} run columns, {missing} without ink, {bare} without rows of the run alone")

    # (23) a count right after the draw, with no change of the view; (24) after three sizes of the window
    many = many_gaps_segment(5000)
    window.tabs.setCurrentWidget(tab)
    pump(app, 0.5)
    for name, seg in (("5,000 gaps", many), ("burst", burst)):
        tab.draw(seg)
        pump(app, 1.0)
        counts = [cover(plot) for plot in tab.plots]
        stale = stale_blocks(tab.plots)
        print(f"  (23) {name}, right after the draw: (left out, after the last block, not under a line, lines, "
              f"lines without their samples) per panel {counts}; blocks painted against the view's {stale}")
        check(all(c[2] == 0 and c[4] == 0 for c in counts) and not stale, 23,
              f"{name} after the draw: {counts}; stale blocks {stale}")
        if name == "5,000 gaps":
            widths = [int(plot.getViewBox().width()) for plot in tab.plots]
            lines = [c[3] for c in counts]
            print(f"  (25) {name}, full view: lines per panel {lines}, view widths {widths} pixels")
            check(all(k <= w + 2 for k, w in zip(lines, widths)), 25,
                  f"{name}: lines per panel {lines}, more than the widths {widths} pixels")
        x_kept = tab.plots[0].getViewBox().viewRange()[0]
        for size in ((1200, 825), (1900, 1100), (1600, 1000)):
            window.resize(*size)
            pump(app, 1.0)
            counts = [cover(plot) for plot in tab.plots]
            stale = stale_blocks(tab.plots)
            x_now = tab.plots[0].getViewBox().viewRange()[0]
            print(f"  (24) {name}, window {size[0]} x {size[1]}, x range kept "
                  f"{all(abs(a - b) < 1e-9 * max(1.0, abs(b)) for a, b in zip(x_now, x_kept))}: per panel {counts}; "
                  f"blocks painted against the view's {stale}")
            check(all(c[2] == 0 and c[4] == 0 for c in counts) and not stale, 24,
                  f"{name} at {size}: {counts}; stale blocks {stale}")

    # (26) a hidden curve of the preview draws no line; (27) a faint pen paints a run once
    preview.show_result(SimpleNamespace(segment=lone, filtered=lone_filtered))
    differ = {}
    for mode, hidden_of in (("After", lambda c: [preview.raw_items[c]]),
                            ("Before", lambda c: [preview.filtered_items[c], preview.removed_items[c]])):
        preview.mode = mode
        preview.restyle()
        pump(app, 0.6)
        for comp, plot in preview.plots.items():
            item = span_item(plot)
            kept = list(item.curves)
            shown = grab(plot)
            for curve in hidden_of(comp):
                item.curves.remove(curve)
            item._key = None
            item.update()
            pump(app, 0.3)
            alone = grab(plot)
            item.curves[:] = kept
            item._key = None
            item.update()
            pump(app, 0.3)
            differ[mode, comp] = int((shown != alone).any(axis=2).sum())
    print(f"  (26) preview, pixels that change when the hidden curves are not served (After: the raw curve; Before: "
          f"the filtered and removed curves) {differ}")
    check(not any(differ.values()), 26, f"a hidden curve draws: {differ}")
    preview.mode = "Before"
    preview.restyle()
    pump(app, 0.6)
    idx = covered_index(lone)
    t = idx / lone.sample_rate
    run = (idx >= lone_runs[0][0]) & (idx < lone_runs[0][1])
    strokes = {}
    for comp, plot in preview.plots.items():
        rgb = grab(plot)
        left, top, width, height, x0, x1, y0, y1 = panel_frame(plot)
        pen = preview.raw_items[comp].opts["pen"]
        colour = pg.mkPen(pen).color()
        bg = rgb[int(top + 3), int(left + 3)].astype(float)  # the panel's background, away from the traces
        alpha = colour.alphaF()
        once = alpha * np.array([colour.red(), colour.green(), colour.blue()]) + (1 - alpha) * bg
        col = int(np.floor(left + (t[run][0] - x0) / (x1 - x0) * width))
        v = lone.arrays[comp][idx[run]].astype(float)
        r_top = int(np.floor(top + (y1 - v.max()) / (y1 - y0) * height))
        r_bot = int(np.floor(top + (y1 - v.min()) / (y1 - y0) * height))
        rows = rgb[max(r_top, int(np.ceil(top))) + 1:min(r_bot, int(top + height) - 1), col].astype(float)
        strokes[comp] = (rows.shape[0], round(float(np.abs(rows - once).sum(axis=1).max()) if rows.size else -1.0, 1))
    print(f"  (27) preview Before, the lone run in the faint raw pen: (rows read, largest difference from one stroke) "
          f"{strokes}")
    check(all(r > 0 and d <= 12 for r, d in strokes.values()), 27,
          f"the lone run in the faint pen differs from one stroke: {strokes}")

    # (28) runs wholly beyond the y range leave a mark at the panel's edge
    off, off_runs = off_scale_segment()
    window.tabs.setCurrentWidget(tab)
    fs = off.sample_rate
    idx = covered_index(off)
    t = idx / fs
    r1 = (idx >= off_runs[0][0]) & (idx < off_runs[0][1])
    r2 = (idx >= off_runs[1][0]) & (idx < off_runs[1][1])
    mid = off_runs[0][0] / fs
    seen = {}
    for bare in (False, True):
        tab.draw(off)
        if bare:
            without_lines(tab.plots)
        pump(app, 1.0)
        for label, lo, hi in (("full", 0.0, off.n / fs), ("an hour across the first run", mid - 1800.0, mid + 1800.0)):
            set_view(app, tab.plots, lo, hi)
            settle_y(app, tab.plots)
            seen[bare, label] = y_ranges(tab.plots)
            if bare:
                continue
            marks, outside = {}, {}
            for comp, plot in zip(tab.comps, tab.plots):
                left, top, width, height, x0, x1, y0, y1 = panel_frame(plot)
                outside[comp] = sum(1 for c, _t, p, q in item_lines(plot) if p > y1 or q < y0)
                if label != "full":
                    continue
                ink = colour_mask(grab(plot), theme.colour(comp))
                r_lo, r_hi = int(np.ceil(top)), int(np.floor(top + height)) - 1
                got = []
                for run, rows in ((r1, slice(r_lo, r_lo + 3)), (r2, slice(r_hi - 2, r_hi + 1))):
                    col = int(np.floor(left + (t[run][0] - x0) / (x1 - x0) * width))
                    others = ~(r1 | r2) & (np.abs(np.floor(left + (t - x0) / (x1 - x0) * width) - col) <= 1)
                    v = off.arrays[comp][idx[others]].astype(float) + off.offsets[comp]
                    near_edge = bool(v.size) and (v.max() >= y1 - 4 * (y1 - y0) / height or
                                                  v.min() <= y0 + 4 * (y1 - y0) / height)
                    got.append("data at the edge" if near_edge else bool(ink[rows, col - 1:col + 2].any()))
                marks[comp] = got
            print(f"  (28) runs off the scale, {label}: ink at the top and the bottom edge in the runs' columns {marks}; "
                  f"lines wholly beyond the y range {outside}")
            if label == "full":
                check(all(m == [True, True] for m in marks.values()) and all(k >= 2 for k in outside.values()), 28,
                      f"{label}: ink at the edges in the runs' columns {marks}, lines beyond the y range {outside}")
            else:
                check(not any(outside.values()), 28, f"{label}: lines wholly beyond the y range {outside}")
    for label in ("full", "an hour across the first run"):
        same = seen[False, label] == seen[True, label]
        print(f"  (28) runs off the scale, {label}: y ranges as the draw without lines: {same}")
        check(same, 28, f"{label}: y ranges {seen[False, label]} against {seen[True, label]} without lines")

    # (29) to (31) the end of the window
    window.tabs.setCurrentWidget(tab)
    pump(app, 0.5)
    ends = {}
    for kind in ("end gap", "near end", "far"):
        seg = end_segment(kind)
        tab.draw(seg)
        pump(app, 1.0)
        n, fs = seg.n, seg.sample_rate
        if kind == "end gap":
            counts = []
            for lo in (0.0, n / fs - 3600.0, n / fs - 600.0, n / fs - 120.0):
                set_view(app, tab.plots, lo, n / fs)
                counts.append([cover(plot) for plot in tab.plots])
            tails = sum(c[1] for view in counts for c in view)
            bad = [c for view in counts for c in view if c[2] or c[4]]
            print(f"  (29) a window that ends in its only gap, four views reaching its end: samples after the last "
                  f"whole block {tails}; panel views with samples under no line or lines without their samples {bad}")
            check(tails > 0 and not bad, 29, f"end gap: {tails} samples after the last block, {bad}")
        elif kind == "near end":
            found = end_view(app, tab.plots, seg, lambda ds, end, nan, m: end < m and np.any((nan >= end - ds) & (nan < end))
                             and not np.any(nan >= end))
            counts = [cover(plot) for plot in tab.plots] if found else []
            print(f"  (30) the last whole block holds the break, the stretch after it none: view from "
                  f"{found and round(found[0], 2)} s (block {found and found[1]}); per panel {counts}")
            check(bool(found) and all(c[1] > 0 and c[2] == 0 and c[4] == 0 for c in counts), 30,
                  f"near end: view {found}, counts {counts}")
        else:
            found = end_view(app, tab.plots, seg, lambda ds, end, nan, m: end < m and not np.any(nan >= end - ds))
            last = []
            for plot in tab.plots:
                vb = plot.getViewBox()
                x0, x1 = vb.viewRange()[0]
                pixel = (x1 - x0) / vb.width()
                last.append(sum(1 for _c, t, _p, _q in item_lines(plot) if t >= x1 - 1.5 * pixel))
            curve = tab.plots[0].getPlotItem().listDataItems()[0]
            stretch = found and curve.yData.size - found[2]
            print(f"  (31) gaps far from the end: view from {found and round(found[0], 2)} s, {stretch} samples after "
                  f"the last whole block; lines in the last column per panel {last}")
            check(bool(found) and stretch > 0 and not any(last), 31,
                  f"far: view {found}, stretch {stretch}, lines in the last column {last}")

    # (32) right after a resize, before the curves reduce again; (33) the reduce calls over 20 resize events
    many = many_gaps_segment(5000)
    window.resize(1600, 1000)
    pump(app, 0.5)
    tab.draw(many)  # the layout gives the new plots their width: the first resize of their views
    for _k in range(5):
        app.processEvents()
    counts = [cover(plot) for plot in tab.plots]
    stale = stale_blocks(tab.plots)
    print(f"  (32) right after the draw has laid the plots out, events processed, before the curves reduce again: "
          f"per panel {counts}; blocks painted against the view's {stale}")
    check(bool(stale) and all(c[2] == 0 and c[4] == 0 for c in counts), 32,
          f"in flight: counts {counts}, stale blocks {stale}")
    window.resize(1600, 1000)
    pump(app, 1.0)
    import mt_workbench.gui.plots as plots_module
    calls = {}
    kept_reduce = getattr(plots_module, "reduce_again", None)
    if kept_reduce is not None:
        def counting(plot):
            calls[id(plot)] = calls.get(id(plot), 0) + 1
            kept_reduce(plot)
        plots_module.reduce_again = counting
    try:
        for k in range(20):
            window.resize(1500 if k % 2 == 0 else 1600, 1000)
            app.processEvents()
        pump(app, 1.0)
    finally:
        if kept_reduce is not None:
            plots_module.reduce_again = kept_reduce
    per_plot = [calls.get(id(plot), 0) for plot in tab.plots]
    print(f"  (33) 20 resize events in a row: the curves of each plot told to reduce again {per_plot} times")
    check(kept_reduce is not None and all(k <= 1 for k in per_plot) and any(per_plot), 33,
          f"reduce calls per plot over 20 resize events {per_plot}")

    # (34) a run that crosses the y range is a line, never a mark
    cross, (ca, cb) = crossing_segment()
    tab.draw(cross)
    pump(app, 1.0)
    set_view(app, tab.plots, 0.0, cross.n / cross.sample_rate)
    seen = {}
    for comp, plot in zip(tab.comps, tab.plots):
        left, top, width, height, x0, x1, _y0, _y1 = panel_frame(plot)
        ink = colour_mask(grab(plot), theme.colour(comp))
        r_lo, r_hi = int(np.ceil(top)), int(np.floor(top + height)) - 1
        col = int(np.floor(left + (ca / cross.sample_rate - x0) / (x1 - x0) * width))
        middle = slice(r_lo + (r_hi - r_lo) // 3, r_hi - (r_hi - r_lo) // 3)
        cols = range(col - 1, col + 2)
        edge_only = [c for c in cols if ink[r_lo:r_hi + 1, c].any() and not ink[middle, c].any()]
        seen[comp] = (bool(ink[r_lo:r_lo + 3, col - 1:col + 2].any()), bool(ink[r_hi - 2:r_hi + 1, col - 1:col + 2].any()),
                      bool(ink[middle, col - 1:col + 2].any()), len(edge_only))
    print(f"  (34) a run across the y range at the full view: (ink at the top, at the bottom, in the middle, columns "
          f"with ink only at an edge) {seen}")
    check(all(v[:3] == (True, True, True) and v[3] == 0 for v in seen.values()), 34, f"crossing run: {seen}")

    # (22) a failure in the work of the lines
    from loguru import logger
    tab.draw(lone)
    pump(app, 0.5)
    kind = type(span_item(tab.plots[0]))
    kept = kind.lines
    logged = []
    sink = logger.add(lambda m: logged.append(str(m)), level="WARNING")

    def failing(self, x_range=None):
        raise RuntimeError("made to fail")

    kind.lines = failing
    try:
        for lo, hi in ((0.0, lone.n / lone.sample_rate), (0.0, 900.0), (100.0, 400.0), (0.0, 1800.0),
                       (0.0, lone.n / lone.sample_rate)):
            set_view(app, tab.plots, lo, hi)
            grab(tab.plot_box)
        inks = [ink_columns(plot, comp) for comp, plot in zip(tab.comps, tab.plots)]
    finally:
        kind.lines = kept
        logger.remove(sink)
    about = [m for m in logged if "lines beside the gaps" in m]
    print(f"  (22) lines made to fail: the window is up; ink columns per panel {inks}; {len(about)} log lines "
          f"about it for {len(tab.plots)} panels")
    check(all(k >= 50 for k in inks) and len(about) == len(tab.plots), 22,
          f"lines made to fail: ink columns {inks}, {len(about)} log lines for {len(tab.plots)} panels")

    window.close()
    print(f"\nmt_workbench {mt_workbench.__file__}")
    if FAILS:
        print(f"FAIL  timeseries_draw_unit ({len(FAILS)} checks failed)")
        for line in FAILS:
            print(f"  {line}")
        return 1
    print("PASS  timeseries_draw_unit (34 clauses)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
