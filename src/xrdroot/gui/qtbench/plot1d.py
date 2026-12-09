"""One expression as a ROOT pad draws it: the bars, or the points, and the curves over them.

A histogram is not a bar chart: it is the step outline of bins that tile their axis, so a bin is
drawn as a step and never as a bar with a gap beside it, and what a reader measures off the
picture is a bin's content and not the height of a rectangle. That is the whole of what this
module knows - the paper, the frame and the statistics box are :mod:`plotparts`'s, and the
curves over the bars are the fit's own, drawn solid where they were fitted and dashed where they
are a prediction.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..bench.plotdata import Bars, Curve, PlotData
from .plotparts import (
    THUMB_BAR,
    Box,
    Look,
    paint_bar,
    paint_marker,
    scales_for,
    stroke,
    tint,
    tools,  # fmt: skip
)

__all__ = ["paint", "paint_curve", "scaled_before"]

#: How wide the data's outline and a dashed prediction are drawn, in pixels: ROOT's hairline for
#: a histogram is a little heavier than one, and a curve being tried is lighter than one kept.
OUTLINE_WIDTH, CURVE_WIDTH, PREVIEW_WIDTH, GHOST_WIDTH = 1.3, 2.0, 1.4, 1.2

#: The radius of an E1 marker and the half-width of its error bar's cap.
DISC_RADIUS, CAP_WIDTH = 2.0, 3.0

#: The radius of a fitted spline's knot and the width of its ring: small and open, ROOT's ``P``.
KNOT_RADIUS, KNOT_WIDTH = 3.0, 1.2

#: Palette tokens cycled when several stored graphs share one frame (``TMultiGraph``).
GRAPH_TOKENS = ("data", "fit", "good", "region")

#: How solid the entries inside the regions are drawn over everything shown: enough to be read
#: as a second distribution over the first, little enough that the outline below it still does.
REGION_FILL, REGION_WIDTH = 0.45, 1.7


def scaled_before(plot: PlotData) -> np.ndarray | None:
    """The uncut distribution scaled so that its *area* is the data's, or ``None`` without it.

    A cut that keeps a fifth of the entries leaves a fifth of the bars, and drawn to its own
    height the uncut picture would dwarf the one being explored. Scaling it to the same area
    turns the comparison into one of shape - which is what the reader is looking for - and
    keeps the selection using the whole height of the frame.
    """
    before = [bars for bars in plot.bars if bars.style == "before"]
    data = [bars for bars in plot.bars if bars.style == "data"]
    if not before or not data:
        return None
    uncut = float(np.sum(before[0].values * np.diff(before[0].edges)))
    kept = float(np.sum(data[0].values * np.diff(data[0].edges)))
    return before[0].values * (kept / uncut if uncut else 0.0)


def paint(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The bars or the points in the order they stack, and then every curve over them."""
    xs, ys = scales_for(plot, box)
    ghost = scaled_before(plot)
    for bars in plot.bars:
        _layer(painter, plot, bars, ghost, xs, ys, box, look)
    for index, curve in enumerate(plot.curves):
        paint_curve(painter, curve, xs, ys, box, look, index)


def _layer(painter: Any, plot: PlotData, bars: Bars, ghost: np.ndarray | None, xs: Any,
           ys: Any, box: Box, look: Look) -> None:  # fmt: skip
    """One set of bars, drawn the way its style asks for: filled, as points, or as an outline."""
    if bars.style == "regions":
        _over_regions(painter, bars, xs, ys, box)
    elif bars.style != "data":
        _ghost(painter, bars, ghost if bars.style == "before" else None, xs, ys, box)
    elif plot.chart == "E1":
        _points(painter, bars, xs, ys, look)
    else:
        _filled(painter, bars, xs, ys, box)


def _outline(bars: Bars, heights: Any, xs: Any, ys: Any, box: Box) -> Any:
    """The bars as the step outline of a histogram, closed on the axis floor."""
    qt = tools()
    values = np.nan_to_num(np.asarray(heights, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    path = qt.gui.QPainterPath(qt.core.QPointF(xs.to_pixel(float(bars.edges[0])), box.bottom))
    for index in range(len(values)):
        top = ys.to_pixel(float(values[index]))
        for edge in (bars.edges[index], bars.edges[index + 1]):
            path.lineTo(qt.core.QPointF(xs.to_pixel(float(edge)), top))
    path.lineTo(qt.core.QPointF(xs.to_pixel(float(bars.edges[-1])), box.bottom))
    return path


def _filled(painter: Any, bars: Bars, xs: Any, ys: Any, box: Box) -> None:
    """The histogram as ROOT draws it by default: a flat fill under the data's own outline."""
    qt = tools()
    path = _outline(bars, bars.values, xs, ys, box)
    painter.setPen(qt.core.Qt.PenStyle.NoPen)
    painter.setBrush(tint("fill"))
    painter.drawPath(path)
    painter.setPen(stroke("data", OUTLINE_WIDTH))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def _over_regions(painter: Any, bars: Bars, xs: Any, ys: Any, box: Box) -> None:
    """The entries inside the regions marked on another expression, over everything shown.

    A region belongs to its expression and not to the picture it was dragged on, so the entries
    it keeps are drawn over whatever is now on the pad - an amber histogram over the outline of
    all of them - which is a side-band study of a second branch without a second picture.
    """
    path = _outline(bars, bars.values, xs, ys, box)
    painter.setPen(stroke("region", REGION_WIDTH))
    painter.setBrush(tint("region", REGION_FILL))
    painter.drawPath(path)


def _ghost(painter: Any, bars: Bars, heights: np.ndarray | None, xs: Any, ys: Any,
           box: Box) -> None:  # fmt: skip
    """A distribution that is not the one being explored, as an outline and never as a fill.

    What was there before cuts is dashed, so that it cannot be mistaken for data; what a study
    subtracted is solid, because it is a result rather than a memory.
    """
    qt = tools()
    path = _outline(bars, bars.values if heights is None else heights, xs, ys, box)
    painter.setPen(stroke("faint", GHOST_WIDTH, dashed=heights is not None))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def _points(painter: Any, bars: Bars, xs: Any, ys: Any, look: Look) -> None:
    """A disc per non-empty bin with its error bar through it: ROOT's ``E1``.

    An empty bin has no measurement to draw, so ROOT leaves it out rather than drawing a disc on
    the axis floor, and so does this: a row of dots along the bottom reads as data that is not
    there. A thumbnail whose bins are closer together than the pixels it has for them draws the
    line through the points instead, because a hundred marks on a hundred pixels is a smear
    from which not one of them can be read.
    """
    values = np.nan_to_num(bars.values, nan=0.0, posinf=0.0)
    errors = np.nan_to_num(bars.errors, nan=0.0, posinf=0.0)
    if look.mini and len(values) > pixels_across(xs):
        _traced(painter, bars, values, xs, ys)
        return
    painter.setPen(stroke("ink", THUMB_BAR if look.mini else 1.0))
    painter.setBrush(tint("ink"))
    for index in np.nonzero(values > 0.0)[0]:
        centre, value = bin_centre(bars, int(index), xs), float(values[index])
        paint_bar(painter, centre, ys.to_pixel(value + errors[index]),
                  ys.to_pixel(value - errors[index]), CAP_WIDTH, look.mini)  # fmt: skip
        paint_marker(painter, (centre, ys.to_pixel(value)), DISC_RADIUS, look.mini)


def pixels_across(xs: Any) -> int:
    """How many pixels the horizontal axis covers: more points than this cannot be told apart."""
    return int(abs(xs.to_pixel(xs.data_high) - xs.to_pixel(xs.data_low)))


def bin_centre(bars: Bars, index: int, xs: Any) -> float:
    """The pixel the middle of one bin is drawn at: where a point of an ``E1`` stands."""
    ends = [float(xs.to_pixel(float(bars.edges[index + side]))) for side in (0, 1)]
    return (ends[0] + ends[1]) / 2.0


def _traced(painter: Any, bars: Bars, values: np.ndarray, xs: Any, ys: Any) -> None:
    """The line through the points, for a thumbnail with more of them than it has pixels.

    It is what a reader of a small picture can read: the shape of the distribution, which is
    all a 108 by 66 px card is for. The marks and their bars are the pad's, at its own size.
    """
    qt = tools()
    centres = [bin_centre(bars, index, xs) for index in range(len(values))]
    painter.setPen(stroke("ink", THUMB_BAR))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawPolyline(qt.gui.QPolygonF(
        [qt.core.QPointF(x, ys.to_pixel(float(value)))
         for x, value in zip(centres, values, strict=False)]))  # fmt: skip


def paint_curve(painter: Any, curve: Curve, xs: Any, ys: Any, box: Box,
                look: Look, index: int = 0) -> None:  # fmt: skip
    """A function over the bars: solid where it was fitted, dashed where it only predicts.

    Fitted in two side bands, the background is a fit inside them and a *guess* between them -
    the dashes under the peak are the background those bands expect where nobody looked. A
    curve being tried from the function explorer is dashed everywhere, and a thumbnail keeps
    no knots: they are a note about how the curve was made, and a card is the data alone.
    """
    if curve.markers:
        _paint_graph(painter, curve, xs, ys, look, index)
        return
    qt = tools()
    heights = np.nan_to_num(curve.y, nan=0.0, posinf=0.0, neginf=0.0)
    points = [qt.core.QPointF(xs.to_pixel(float(x)), ys.to_pixel(float(y)))
              for x, y in zip(curve.x, heights, strict=False)]  # fmt: skip
    if len(points) < 2:
        return
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    if curve.preview or not curve.ranges:
        _line(painter, points, PREVIEW_WIDTH if curve.preview else CURVE_WIDTH,
              dashed=curve.preview)  # fmt: skip
    else:
        _line(painter, points, PREVIEW_WIDTH, dashed=True)
        for low, high in curve.ranges:
            _within(painter, points, (low, high), xs, box)
    if not look.mini:
        paint_knots(painter, curve, xs, ys)


def _paint_graph(painter: Any, curve: Curve, xs: Any, ys: Any, look: Look, index: int) -> None:
    """A stored graph: connected polyline, optional x/y error bars, and a disc at each point."""
    qt = tools()
    heights = np.nan_to_num(curve.y, nan=0.0, posinf=0.0, neginf=0.0)
    coords = [(xs.to_pixel(float(x)), ys.to_pixel(float(y)))
              for x, y in zip(curve.x, heights, strict=False)]  # fmt: skip
    token = GRAPH_TOKENS[index % len(GRAPH_TOKENS)]
    if len(coords) >= 2:
        painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
        painter.setPen(stroke(token, OUTLINE_WIDTH))
        painter.drawPolyline([qt.core.QPointF(px, py) for px, py in coords])
    if curve.errors is not None:
        _paint_graph_errors(painter, curve, heights, xs, ys, look, token)
    painter.setPen(stroke(token, THUMB_BAR if look.mini else 1.0))
    painter.setBrush(tint(token))
    for px, py in coords:
        paint_marker(painter, (px, py), DISC_RADIUS, look.mini)


def _paint_graph_errors(painter: Any, curve: Curve, heights: np.ndarray, xs: Any, ys: Any,
                        look: Look, token: str) -> None:  # fmt: skip
    """Draw horizontal and vertical error bars for a stored ``TGraphErrors``/``AsymmErrors``."""
    qt = tools()
    assert curve.errors is not None
    (x_low, x_high), (y_low, y_high) = curve.errors
    painter.setPen(stroke(token, THUMB_BAR if look.mini else 1.0))
    for x, y, xl, xh, yl, yh in zip(curve.x, heights, x_low, x_high, y_low, y_high, strict=False):
        px, py = xs.to_pixel(float(x)), ys.to_pixel(float(y))
        if yl > 0.0 or yh > 0.0:
            paint_bar(painter, px, ys.to_pixel(float(y + yh)), ys.to_pixel(float(y - yl)),
                      CAP_WIDTH, look.mini)  # fmt: skip
        if xl > 0.0 or xh > 0.0:
            left, right = xs.to_pixel(float(x - xl)), xs.to_pixel(float(x + xh))
            painter.drawLine(qt.core.QPointF(left, py), qt.core.QPointF(right, py))
            if not look.mini:
                for end in (left, right):
                    painter.drawLine(qt.core.QPointF(end, py - CAP_WIDTH),
                                     qt.core.QPointF(end, py + CAP_WIDTH))  # fmt: skip


def paint_knots(painter: Any, curve: Curve, xs: Any, ys: Any) -> None:
    """The knots a fitted spline was free to bend at, as small open circles on its curve.

    A spline through a chart's points has a number of places it is free to bend, and that
    number is what tells a reader whether what they see is a trend or a line through the bins:
    ROOT marks them with its ``P`` option, and drawing them open keeps the curve visible inside
    the ring so that the knots mark the curve and never look like data on it.
    """
    qt = tools()
    if curve.knots is None:
        return
    knot_x, knot_y = curve.knots
    painter.setPen(stroke("fit", KNOT_WIDTH))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    for x, y in zip(knot_x, knot_y, strict=False):
        painter.drawEllipse(qt.core.QPointF(xs.to_pixel(float(x)), ys.to_pixel(float(y))),
                            KNOT_RADIUS, KNOT_RADIUS)  # fmt: skip


def _line(painter: Any, points: list[Any], width: float, dashed: bool) -> None:
    """The curve's polyline, in the fit colour, at the weight it is meant to read at."""
    painter.setPen(stroke("fit", width, dashed=dashed))
    painter.drawPolyline(points)


def _within(painter: Any, points: list[Any], span: tuple[float, float], xs: Any,
            box: Box) -> None:  # fmt: skip
    """The curve solid inside one range it was fitted in, and nowhere else."""
    qt = tools()
    low, high = sorted((xs.to_pixel(span[0]), xs.to_pixel(span[1])))
    painter.save()
    painter.setClipRect(qt.core.QRectF(low, box.top, high - low, box.height()),
                        qt.core.Qt.ClipOperation.IntersectClip)  # fmt: skip
    _line(painter, points, CURVE_WIDTH, dashed=False)
    painter.restore()
