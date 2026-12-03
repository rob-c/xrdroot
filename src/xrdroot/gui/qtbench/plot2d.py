"""Two expressions as a ROOT pad draws them: cells, dots, boxes, contours and a profile.

Five ways of drawing the same two-dimensional histogram, and the differences are not decoration:
a heat map answers *where is it dense*, boxes answer *how much is in this cell* when the cell is
small, contours answer *where is the edge of the shape* without any fill at all, a scatter shows
the entries rather than the bins, and a profile answers *what does the other expression average
to here*. Each is a few dozen lines because the paper and the frame belong to :mod:`plotparts`,
and the colour of anything coloured by a value is ROOT's kBird, so a picture drawn here and one
drawn by ROOT agree about what a colour means.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..bench.plotdata import Cells, PlotData
from .plotparts import (
    THUMB_BAR,
    Box,
    Look,
    cell_ends,
    paint_bar,
    paint_marker,
    pen_of,
    scales_for,
    stroke,
    tint,
    tint_of_kbird,
    tools,  # fmt: skip
)

__all__ = ["SEGMENTS", "paint", "segments"]

#: How wide a scatter's dots are and how see-through: light enough that a crowd of them reads as
#: a darker patch, which is the density the reader is looking for.
DOT_RADIUS, DOT_ALPHA = 1.2, 0.43

#: How wide a fitted function's contours are drawn over the cells: kRed, a little heavier
#: than a cell's own edge so that a contour reads as a line and not as a seam.
SURFACE_WIDTH = 1.6

#: How many contour lines a binned picture is cut at, between its least and its greatest bin.
LEVELS = 8

#: The radius of a profile's marker and the half-width of its error bar's cap.
MARK_RADIUS, CAP_WIDTH = 2.0, 3.0

#: Which edge of a cell each of the four sides of the marching-squares walk is on: bottom, right,
#: top, left, numbered to match the corners in :func:`segments`.
BOTTOM, RIGHT, TOP, LEFT = 0, 1, 2, 3

#: Which crossing points a level's line joins, by the four-bit number of corners above it. The
#: two saddle cases - two corners above and two below, diagonally - are one choice of the two
#: the walk allows, and either draws a line that separates what is above from what is below.
SEGMENTS: dict[int, tuple[tuple[int, int], ...]] = {
    0: (), 1: ((BOTTOM, LEFT),), 2: ((BOTTOM, RIGHT),), 3: ((RIGHT, LEFT),),
    4: ((RIGHT, TOP),), 5: ((BOTTOM, RIGHT), (TOP, LEFT)), 6: ((BOTTOM, TOP),),
    7: ((TOP, LEFT),), 8: ((TOP, LEFT),), 9: ((BOTTOM, TOP),),
    10: ((BOTTOM, LEFT), (RIGHT, TOP)), 11: ((RIGHT, TOP),), 12: ((RIGHT, LEFT),),
    13: ((BOTTOM, RIGHT),), 14: ((BOTTOM, LEFT),), 15: (),
}  # fmt: skip


def paint(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The picture this chart asks for, in the scales its axes have, and any fit over it."""
    xs, ys = scales_for(plot, box)
    families = {"PROF": _profile, "SCAT": _scatter, "CONT": _contours, "BOX": _boxes}
    families.get(plot.chart, _heat_map)(painter, plot, xs, ys, look)
    paint_surface(painter, plot, xs, ys)


def paint_surface(painter: Any, plot: PlotData, xs: Any, ys: Any) -> None:
    """A kept function of two variables as contours over the cells, at its own levels.

    ROOT draws a ``TF2`` kept on a ``TH2`` as contour lines at the heights the caller asks for
    - one, two and three sigma of a Gaussian - so that what the fit says and what the cells
    hold are compared by eye at the places the fit is most precise about.
    """
    surface = plot.surface
    if surface is None or not surface.levels:
        return
    qt = tools()
    values = np.nan_to_num(np.asarray(surface.z, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    painter.setPen(stroke("fit", SURFACE_WIDTH, dashed=surface.preview))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    for level in surface.levels:
        for segment in segments_on(np.asarray(surface.x, dtype=float),
                                   np.asarray(surface.y, dtype=float), values, float(level)):
            painter.drawLine(qt.core.QPointF(xs.to_pixel(segment[0]), ys.to_pixel(segment[1])),
                             qt.core.QPointF(xs.to_pixel(segment[2]),
                                             ys.to_pixel(segment[3])))  # fmt: skip


#: What a value looks like as a colour: the same for a cell, a column and a contour line.
def portion_of(value: float, ends: tuple[float, float]) -> float:
    """Where a value sits between the two ends of the colour scale, 0 to 1."""
    low, high = ends
    return (float(value) - low) / ((high - low) or 1.0)


def _heat_map(painter: Any, plot: PlotData, xs: Any, ys: Any, _look: Look) -> None:
    """Cells painted without antialiasing so that two neighbours share one edge."""
    qt = tools()
    cells = plot.cells
    if cells is None:
        return
    ends = cell_ends(cells)
    painter.save()
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, False)
    for column in range(len(cells.x_edges) - 1):
        for row in range(len(cells.y_edges) - 1):
            _cell(painter, cells, (column, row), xs, ys, ends)
    painter.restore()


def _cell(painter: Any, cells: Cells, which: tuple[int, int], xs: Any, ys: Any,
          ends: tuple[float, float]) -> None:  # fmt: skip
    """One cell of a heat map: its four edges snapped to whole pixels, its colour its content.

    Both edges are rounded rather than the width being rounded, because the rounding has to
    agree with the neighbouring cell's: a shared edge is then one number, so no pixel between
    the two is painted twice and left lighter than either.
    """
    qt = tools()
    column, row = which
    value = float(cells.values[column, row])
    if value <= 0.0 or not math.isfinite(value):
        return
    left = round(xs.to_pixel(float(cells.x_edges[column])))
    right = round(xs.to_pixel(float(cells.x_edges[column + 1])))
    bottom = round(ys.to_pixel(float(cells.y_edges[row])))
    top = round(ys.to_pixel(float(cells.y_edges[row + 1])))
    painter.fillRect(qt.core.QRectF(left, top, right - left, bottom - top),
                     tint_of_kbird(portion_of(value, ends)))  # fmt: skip


def _scatter(painter: Any, plot: PlotData, xs: Any, ys: Any, look: Look) -> None:
    """A sample of the entries themselves, at 43%, so that where they crowd the picture darkens."""
    qt = tools()
    points = plot.points
    if points is None:
        return
    painter.setPen(qt.core.Qt.PenStyle.NoPen)
    painter.setBrush(tint("data", DOT_ALPHA))
    for x, y in zip(points.x, points.y, strict=False):
        paint_marker(painter, (xs.to_pixel(float(x)), ys.to_pixel(float(y))),
                     DOT_RADIUS, look.mini)  # fmt: skip


def _boxes(painter: Any, plot: PlotData, xs: Any, ys: Any, _look: Look) -> None:
    """A centred square per bin whose *area* is proportional to its content, as ROOT draws BOX."""
    qt = tools()
    cells = plot.cells
    if cells is None:
        return
    _lows, top = cell_ends(cells)
    tallest = top or 1.0
    painter.setPen(stroke("ink"))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    for column in range(len(cells.x_edges) - 1):
        for row in range(len(cells.y_edges) - 1):
            _box(painter, cells, (column, row), xs, ys, tallest)


def _box(painter: Any, cells: Cells, which: tuple[int, int], xs: Any, ys: Any,
         tallest: float) -> None:  # fmt: skip
    """One box: the square of the cell's area, centred in the cell, in the cell's own outline."""
    qt = tools()
    column, row = which
    value = float(cells.values[column, row])
    if value <= 0.0:
        return
    left, right = xs.to_pixel(float(cells.x_edges[column])), xs.to_pixel(
        float(cells.x_edges[column + 1]))  # fmt: skip
    bottom, top = ys.to_pixel(float(cells.y_edges[row])), ys.to_pixel(
        float(cells.y_edges[row + 1]))  # fmt: skip
    side = math.sqrt(min(value / tallest, 1.0))
    painter.drawRect(qt.core.QRectF((left + right) / 2.0 - (right - left) * side / 2.0,
                                    (top + bottom) / 2.0 - (bottom - top) * side / 2.0,
                                    (right - left) * side, (bottom - top) * side))  # fmt: skip


def _contours(painter: Any, plot: PlotData, xs: Any, ys: Any, _look: Look) -> None:
    """Eight lines between the least and the greatest bin, each in kBird's colour for its level."""
    qt = tools()
    cells = plot.cells
    if cells is None:
        return
    ends = cell_ends(cells)
    for level in np.linspace(ends[0], ends[1], LEVELS + 2)[1:-1]:
        painter.setPen(pen_of(tint_of_kbird(portion_of(float(level), ends))))
        for segment in segments(cells, float(level)):
            painter.drawLine(qt.core.QPointF(xs.to_pixel(segment[0]), ys.to_pixel(segment[1])),
                             qt.core.QPointF(xs.to_pixel(segment[2]),
                                             ys.to_pixel(segment[3])))  # fmt: skip


def segments(cells: Cells, level: float) -> list[tuple[float, float, float, float]]:
    """One level's line, as segments in data units, walked over the grid of bin centres.

    Marching squares: each square of four neighbouring bins is crossed by the level along the
    edges where its corners change sides, and the crossings are joined. Being in data units
    means the walk can be checked as numbers - where a level through a ramp crosses - rather
    than by looking at where a line landed on the paper.
    """
    values = np.nan_to_num(cells.values, nan=0.0, posinf=0.0, neginf=0.0)
    return segments_on(_centres(cells.x_edges), _centres(cells.y_edges), values, level)


def segments_on(across: np.ndarray, along: np.ndarray, values: np.ndarray,
                level: float) -> list[tuple[float, float, float, float]]:  # fmt: skip
    """One level's line over a grid of values known at ``across`` by ``along``.

    The same walk serves a binned picture, whose value is known at the middle of each bin, and
    a fitted function, whose value is known on the grid it was sampled on: both are a table of
    heights at two coordinates, and a contour is a contour whichever of the two it is.
    """
    found = []
    for column in range(len(across) - 1):
        for row in range(len(along) - 1):
            found.extend(_square_segments(_square(values, across, along, (column, row)), level))
    return found


def _centres(edges: np.ndarray) -> np.ndarray:
    """The middle of each bin, which is where a binned picture's value is known."""
    return (np.asarray(edges, dtype=float)[:-1] + np.asarray(edges, dtype=float)[1:]) / 2.0


def _square(values: np.ndarray, across: np.ndarray, along: np.ndarray,
            which: tuple[int, int]) -> tuple[tuple[float, float, float], ...]:  # fmt: skip
    """The four corners of one square of bins: left bottom, right bottom, right top, left top."""
    column, row = which
    return ((float(across[column]), float(along[row]), float(values[column, row])),
            (float(across[column + 1]), float(along[row]),
             float(values[column + 1, row])),
            (float(across[column + 1]), float(along[row + 1]),
             float(values[column + 1, row + 1])),
            (float(across[column]), float(along[row + 1]),
             float(values[column, row + 1])))  # fmt: skip


def _square_segments(corners: tuple[tuple[float, float, float], ...], level: float) -> list[
        tuple[float, float, float, float]]:  # fmt: skip
    """The segments of one square of bins: which crossings join depends on which corners are up."""
    code = sum(1 << index for index, corner in enumerate(corners) if corner[2] > level)
    crossings = _crossings(corners, level)
    return [(*crossings[start], *crossings[end]) for start, end in SEGMENTS[code]]


def _crossings(corners: tuple[tuple[float, float, float], ...], level: float) -> dict[
        int, tuple[float, float]]:  # fmt: skip
    """Where the level crosses each side that has a corner above it and one below."""
    found: dict[int, tuple[float, float]] = {}
    for side in range(4):
        (xa, ya, va), (xb, yb, vb) = corners[side], corners[(side + 1) % 4]
        if (va > level) != (vb > level):
            mix = (level - va) / (vb - va)
            found[side] = (xa + (xb - xa) * mix, ya + (yb - ya) * mix)
    return found


def _profile(painter: Any, plot: PlotData, xs: Any, ys: Any, look: Look) -> None:
    """The mean of one expression in bins of the other, with the error on the mean: TProfile.

    Fifty bins of means are fifty marks on a pad and a smear on a card: a thumbnail whose bins
    are closer together than its own pixels draws the line through the means, which is the
    shape a reader of a small picture is looking at anyway.
    """
    profile = plot.profile
    if profile is None:
        return
    if look.mini and len(profile.x) > _across(xs):
        _profile_line(painter, profile, xs, ys)
        return
    painter.setPen(stroke("ink", THUMB_BAR if look.mini else 1.0))
    painter.setBrush(tint("ink"))
    for x, mean, error in zip(profile.x, profile.mean, profile.error, strict=False):
        at = xs.to_pixel(float(x))
        paint_bar(painter, at, ys.to_pixel(float(mean + error)),
                  ys.to_pixel(float(mean - error)), CAP_WIDTH, look.mini)  # fmt: skip
        paint_marker(painter, (at, ys.to_pixel(float(mean))), MARK_RADIUS, look.mini)


def _across(xs: Any) -> int:
    """How many pixels the horizontal axis covers: more bins than this cannot be told apart."""
    return int(abs(xs.to_pixel(xs.data_high) - xs.to_pixel(xs.data_low)))


def _profile_line(painter: Any, profile: Any, xs: Any, ys: Any) -> None:
    """The line through a profile's means, for a thumbnail with more bins than it has pixels."""
    qt = tools()
    painter.setPen(stroke("ink", THUMB_BAR))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    painter.drawPolyline(qt.gui.QPolygonF(
        [qt.core.QPointF(xs.to_pixel(float(x)), ys.to_pixel(float(mean)))
         for x, mean in zip(profile.x, profile.mean, strict=False)]))  # fmt: skip
