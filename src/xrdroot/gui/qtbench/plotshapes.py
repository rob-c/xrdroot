"""The shapes a reader marks on a picture of two expressions, and what the mouse does to them.

A rectangle, an ellipse and a polygon are regions like the bands of one axis: each writes a cut,
each has a label with its numbers and a cross, and each is moved by its edges, its corners or its
inside. The geometry lives here - where a shape's own points are on the paper, which part of
which shape the mouse is on, and what a drag does to it - because the painter and the mouse have
to agree to the pixel, and because all of it can be checked as numbers instead of by looking at
a picture.

The painting is here too, and reaches for :mod:`plotparts` for the pad's colours and its face:
one module owns a shape from the shape to the pixel, and nothing else has to know how a drag on
a corner of a polygon differs from one on the side of a rectangle.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from ..bench import axes
from ..bench.plotdata import Shape
from .plotparts import (
    BAND_ALPHA,
    CHOSEN_ALPHA,
    CROSS,
    RANGE_DASH,
    REGION_CLOSE,
    REGION_LABEL_HEIGHT,
    REGION_PIXELS,
    SEPARATORS,
    Box,
    Look,
    label_places,
    mount,
    scales_for,
    short,
    stroke,
    text_at,
    tint,
    tools,
)

__all__ = ["ShapeHit", "ShapeLabel", "bounds", "hit", "label_text", "moved", "outline",
           "paint", "parse_shape", "parse_shape_named", "pixels_of", "shape_labels"]  # fmt: skip

#: How near a corner or a side the mouse has to be to take hold of it, in pixels: a corner is
#: the smaller target and is asked for first, so a rectangle smaller than both is still movable.
CORNER_REACH, EDGE_REACH = 6.0, 5.0

#: How thick a shape's outline is drawn, and how much thicker when it is the chosen one.
OUTLINE_WIDTH, CHOSEN_WIDTH = 1.4, 2.2

#: The radius of the dots of a polygon being marked, and the colour its outline is drawn in
#: until it is closed: the region's own, because it is a region already, only not yet finished.
MARK_RADIUS = 2.5

#: Which side of a box each of the four sides of its outline is, in the order :func:`outline`
#: runs: the coordinate the side holds still, and which of the shape's two of them. A side is
#: dragged by moving that one number and leaving the other three where they are.
SIDES = ((1, 0), (0, 1), (1, 1), (0, 0))

#: The name a shape is given when nothing has named it, so that a cut can be quoted by a name.
NAMES = {"rectangle": "rectangle", "ellipse": "ellipse", "polygon": "cutg"}


class ShapeHit(NamedTuple):
    """What the mouse is on: which shape, and which part of it - its inside, a corner or a side.

    ``corner`` numbers a corner or a side in the order the shape's own points run, so that a
    drag knows what it has hold of without looking at the picture again.
    """

    shape: int
    part: str
    corner: int


class ShapeLabel(NamedTuple):
    """One shape's label: the box it fills, which shape it names, and the numbers it shows."""

    shape: int
    left: float
    top: float
    width: float
    height: float
    text: str

    @property
    def right(self) -> float:
        """The label's right edge."""
        return self.left + self.width

    def contains(self, x: float, y: float) -> bool:
        """Whether a point is anywhere on the label."""
        return self.left <= x <= self.right and self.top <= y <= self.top + self.height

    def closing(self, x: float, y: float) -> bool:
        """Whether a point is on the cross that removes the shape."""
        return self.contains(x, y) and x >= self.right - REGION_CLOSE


def pixels_of(shape: Shape, xs: axes.Scale, ys: axes.Scale) -> np.ndarray:
    """A shape's own points, on the paper: two opposite corners, or a polygon's every corner."""
    return np.array([[xs.to_pixel(float(x)), ys.to_pixel(float(y))]
                     for x, y in zip(shape.x, shape.y, strict=False)])  # fmt: skip


def outline(shape: Shape, xs: axes.Scale, ys: axes.Scale) -> np.ndarray:
    """The path a shape is drawn as: the four corners of its box, or the polygon's own points."""
    points = pixels_of(shape, xs, ys)
    if shape.kind == "polygon":
        return points
    (x0, y0), (x1, y1) = points
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


def bounds(points: np.ndarray) -> tuple[float, float, float, float]:
    """The box a set of pixel points fills: left, top, right and bottom."""
    return (float(np.min(points[:, 0])), float(np.min(points[:, 1])),
            float(np.max(points[:, 0])), float(np.max(points[:, 1])))  # fmt: skip


# -- what the mouse is on ------------------------------------------------------------------


def hit(shapes: tuple[Shape, ...], xs: axes.Scale, ys: axes.Scale,
        spot: tuple[float, float]) -> ShapeHit | None:  # fmt: skip
    """Which shape a point is on, the last one drawn first: what is over is what is taken."""
    for index in reversed(range(len(shapes))):
        found = _one(shapes[index], index, xs, ys, spot)
        if found is not None:
            return found
    return None


def _one(shape: Shape, index: int, xs: axes.Scale, ys: axes.Scale,
         spot: tuple[float, float]) -> ShapeHit | None:  # fmt: skip
    """Which part of one shape a point is on, or ``None`` where the point is off it."""
    points = pixels_of(shape, xs, ys)
    corner = _corner(outline(shape, xs, ys), spot)
    if corner is not None:
        return ShapeHit(index, "corner", corner)
    if shape.kind == "ellipse":
        return _on_ellipse(index, points, spot)
    path = points if shape.kind == "polygon" else outline(shape, xs, ys)
    side = _side(path, spot)
    if side is not None:
        return ShapeHit(index, "edge", side)
    return ShapeHit(index, "inside", 0) if _inside(path, spot) else None


def _corner(points: np.ndarray, spot: tuple[float, float]) -> int | None:
    """Which of a shape's own corners a point is on, if any."""
    for index, point in enumerate(points):
        if (abs(point[0] - spot[0]) <= CORNER_REACH
                and abs(point[1] - spot[1]) <= CORNER_REACH):  # fmt: skip
            return index
    return None


def _side(points: np.ndarray, spot: tuple[float, float]) -> int | None:
    """Which of a path's sides a point is on, if any: the side, numbered from its first point."""
    for index in range(len(points)):
        start, end = points[index], points[(index + 1) % len(points)]
        if _apart_from(start, end, spot) <= EDGE_REACH:
            return index
    return None


def _apart_from(start: np.ndarray, end: np.ndarray, spot: tuple[float, float]) -> float:
    """How far a point is from the line between two others, in pixels."""
    across, along = end[0] - start[0], end[1] - start[1]
    length = across * across + along * along
    if not length:
        return float(np.hypot(spot[0] - start[0], spot[1] - start[1]))
    mix = ((spot[0] - start[0]) * across + (spot[1] - start[1]) * along) / length
    held = min(max(mix, 0.0), 1.0)
    return float(np.hypot(spot[0] - (start[0] + held * across),
                          spot[1] - (start[1] + held * along)))  # fmt: skip


def _inside(points: np.ndarray, spot: tuple[float, float]) -> bool:
    """Whether a point is inside a closed path: a ray cast along it, the odd crossings rule."""
    inside = False
    for index in range(len(points)):
        (x0, y0), (x1, y1) = points[index], points[(index + 1) % len(points)]
        if (y1 > spot[1]) != (y0 > spot[1]):
            crossing = x0 + (spot[1] - y0) * (x1 - x0) / (y1 - y0)
            inside = inside != (spot[0] < crossing)
    return inside


def _ellipse(points: np.ndarray) -> tuple[tuple[float, float], tuple[float, float]]:
    """An ellipse's centre and its two radii, from the box its corners mark out."""
    left, top, right, bottom = bounds(points)
    centre = ((left + right) / 2.0, (top + bottom) / 2.0)
    return centre, ((right - left) / 2.0, (bottom - top) / 2.0)


def _radius(points: np.ndarray, spot: tuple[float, float]) -> float:
    """How far a point is from an ellipse's centre, in radii: 1 is exactly on its curve."""
    (cx, cy), (rx, ry) = _ellipse(points)
    across = (spot[0] - cx) / (rx or 1.0)
    along = (spot[1] - cy) / (ry or 1.0)
    return float(np.hypot(across, along))


def _on_ellipse(index: int, points: np.ndarray, spot: tuple[float, float]) -> ShapeHit | None:
    """Which part of an ellipse a point is on: its curve, its inside, or nothing at all."""
    (cx, cy), (rx, ry) = _ellipse(points)
    if abs(_radius(points, spot) - 1.0) * min(rx, ry) <= EDGE_REACH:
        return ShapeHit(index, "edge", _ellipse_side(cx, cy, rx, ry, spot))
    return ShapeHit(index, "inside", 0) if _radius(points, spot) <= 1.0 else None


def _ellipse_side(cx: float, cy: float, rx: float, ry: float,
                  spot: tuple[float, float]) -> int:  # fmt: skip
    """Which side of an ellipse's box a point on its curve is nearest: top, right, bottom, left.

    Numbered as a box's sides are numbered - nought is the side at the *bottom* of the paper,
    because the frame counts its rows downwards - so that one drag serves both shapes.
    """
    across = abs(spot[0] - cx) / (rx or 1.0)
    along = abs(spot[1] - cy) / (ry or 1.0)
    if across > along:
        return 1 if spot[0] > cx else 3
    return 2 if spot[1] < cy else 0


# -- what a drag does to a shape ------------------------------------------------------------


def moved(shape: Shape, xs: axes.Scale, ys: axes.Scale, start: tuple[float, float],
          spot: tuple[float, float], took: ShapeHit) -> Shape:  # fmt: skip
    """``shape`` with the part the mouse took hold of carried from ``start`` to ``spot``.

    The whole is dragged by its inside, a polygon by one of its corners, and a rectangle or an
    ellipse by a corner or by a side - so a painted shape is edited the way a drawing tool
    edits one, without a mode to choose first. Every drag is worked out from the shape as it
    was when the button went down, which is what lets a corner be dragged past the one opposite
    it without the picture turning inside out.
    """
    if took.part == "inside":
        return _carried(shape, xs, ys, start, spot)
    if shape.kind == "polygon":
        return _cornered(shape, xs, ys, took.corner, spot)
    if took.part == "corner":
        return _boxed(shape, xs, ys, _CORNER_X[took.corner % 4],
                      _CORNER_Y[took.corner % 4], spot)  # fmt: skip
    axis, index = SIDES[took.corner % 4]
    return _boxed(shape, xs, ys, index if axis == 0 else None,
                  index if axis == 1 else None, spot)  # fmt: skip


#: Which of a box's two coordinates each of its four outline corners moves. The corner opposite
#: the one being dragged keeps both of its own, so a corner drag changes exactly these two.
_CORNER_X, _CORNER_Y = (0, 1, 1, 0), (0, 0, 1, 1)


def _carried(shape: Shape, xs: axes.Scale, ys: axes.Scale, start: tuple[float, float],
             spot: tuple[float, float]) -> Shape:  # fmt: skip
    """The same shape, moved by however far the mouse has gone since the button went down."""
    across = xs.to_data(spot[0]) - xs.to_data(start[0])
    along = ys.to_data(spot[1]) - ys.to_data(start[1])
    return Shape(shape.kind, np.asarray(shape.x, dtype=float) + across,
                 np.asarray(shape.y, dtype=float) + along, shape.label)  # fmt: skip


def _cornered(shape: Shape, xs: axes.Scale, ys: axes.Scale, corner: int,
              spot: tuple[float, float]) -> Shape:  # fmt: skip
    """The same polygon with one of its corners put where the mouse is."""
    corner_x = np.array(shape.x, dtype=float)
    corner_y = np.array(shape.y, dtype=float)
    corner_x[corner], corner_y[corner] = xs.to_data(spot[0]), ys.to_data(spot[1])
    return Shape(shape.kind, corner_x, corner_y, shape.label)


def _boxed(shape: Shape, xs: axes.Scale, ys: axes.Scale, at_x: int | None,
           at_y: int | None, spot: tuple[float, float]) -> Shape:  # fmt: skip
    """The same box with one corner of it - one number across and one up - moved.

    A side is the same drag with one of the two left where it was, which is why either can be
    ``None``: a box has one drag for its corners and one for its sides, and a corner dragged
    past the one opposite it comes out the right way round because the pair is sorted after
    every move.
    """
    pair = [np.array(shape.x, dtype=float), np.array(shape.y, dtype=float)]
    if at_x is not None:
        pair[0][at_x] = xs.to_data(spot[0])
    if at_y is not None:
        pair[1][at_y] = ys.to_data(spot[1])
    return Shape(shape.kind, np.sort(pair[0]), np.sort(pair[1]), shape.label)


# -- the label a shape carries --------------------------------------------------------------


def label_text(shape: Shape) -> str:
    """A shape's label: its name, and the numbers a reader would edit or quote as a cut."""
    name = shape.label or NAMES[shape.kind]
    if shape.kind == "polygon":
        return f"{name}  {len(shape.x)} points"
    low_x, high_x = sorted(float(value) for value in shape.x)
    low_y, high_y = sorted(float(value) for value in shape.y)
    return (f"{name}  {short(low_x)} {RANGE_DASH} {short(high_x)}, "
            f"{short(low_y)} {RANGE_DASH} {short(high_y)}")  # fmt: skip


def parse_shape(text: str) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """The two ranges a shape's label names - across, then up - or ``None`` where it names none."""
    named = parse_shape_named(text)
    return None if named is None else (named[1], named[2])


def parse_shape_named(
    text: str,
) -> tuple[str, tuple[float, float], tuple[float, float]] | None:
    """The name and the two ranges a shape's label names, or ``None`` where it names no ranges.

    A label is ``shape 1  4 \u2013 6, 10 \u2013 30``: the name is whatever stands before the last
    two numbers of each half, exactly as a region's label is read, so that a reader can rename
    a shape and move its edges in the one place the shape's own numbers are. The name comes
    back empty when the text is numbers alone, which is a label edited for its ends only.
    """
    halves = text.split(",")
    if len(halves) != 2:
        return None
    across = _range_of(halves[0])
    along = _range_of(halves[1])
    if across is None or along is None:
        return None
    return _name_of(halves[0]), across, along


def _name_of(part: str) -> str:
    """What a label's first half says before its last two numbers: the shape's name, or none."""
    parts = [token for token in SEPARATORS.split(part.strip()) if token]
    return " ".join(parts[:-2]).strip()


def _range_of(part: str) -> tuple[float, float] | None:
    """The last two numbers of one half of a label, the smaller one first."""
    numbers = [token for token in SEPARATORS.split(part.strip()) if token]
    if len(numbers) < 2:
        return None
    try:
        low, high = float(numbers[-2]), float(numbers[-1])
    except ValueError:
        return None
    return (min(low, high), max(low, high))


def shape_labels(plot: Any, box: Box) -> tuple[ShapeLabel, ...]:
    """The label each shape gets: above its own box, laid out with every other label's.

    Two shapes marked on the same corner ask for the same place, and two labels written over
    each other name neither of them. They are therefore laid out together - each as near the
    top of its own shape as it can stand, slid sideways until it clears its neighbours, and
    given a row of its own inside the frame where there is no room beside them, as far as the
    room over the shapes reaches: a shape marked hard against the frame's own top edge has no
    row above it to give, and a label that cannot stand there is left out rather than written
    over another. The shape itself stays on the picture and stays clickable.
    """
    xs, ys = scales_for(plot, box)
    corners = [bounds(outline(shape, xs, ys)) for shape in plot.shapes]
    return tuple(ShapeLabel(place.place, place.left,
                            _label_top(corners[place.place][1], place.row, box),
                            place.width, REGION_LABEL_HEIGHT, place.text)
                 for place in _places(plot, corners, box))  # fmt: skip


def _places(plot: Any, corners: list[tuple[float, float, float, float]],
            box: Box) -> list[Any]:  # fmt: skip
    """Where each shape's label goes: its own name and numbers, laid out with the others'.

    How many rows they may use is the room over the highest of the shapes, because each label
    stands over its own shape and no label may be held down into the frame by the widget's own
    top edge: a label held down there can land on a label that already stood there.
    """
    centres = [(left + right) / 2.0 for left, _top, right, _bottom in corners]
    texts = [label_text(shape) for shape in plot.shapes]
    span = (box.left + 2.0, max(box.right - 2.0, box.left + 2.0))
    return label_places(centres, texts, span, _rows_over(corners, box))


def _rows_over(corners: list[tuple[float, float, float, float]], box: Box) -> int:
    """How many rows of labels stand over the highest shape and still inside the frame."""
    highest = min((top for _left, top, _right, _bottom in corners), default=box.bottom)
    return max(int((highest - box.top - 4.0) // REGION_LABEL_HEIGHT), 1)


def _label_top(above: float, row: int, box: Box) -> float:
    """Where a label stands: above its shape, a whole label higher for each row it was pushed.

    Held inside the frame at both of its own ends, because a label over the frame's edge is a
    label half off the picture, and because the frame is what the mouse reads its labels from.
    """
    top = above - REGION_LABEL_HEIGHT - 2.0 - row * REGION_LABEL_HEIGHT
    return min(max(top, box.top + 2.0), box.bottom - REGION_LABEL_HEIGHT - 2.0)


# -- what a shape looks like ----------------------------------------------------------------


def paint(painter: Any, plot: Any, box: Box, look: Look) -> None:
    """Every shape on the picture, then the one being dragged, then the polygon being marked.

    Shapes are drawn *over* the data and not under it, unlike a band of one axis: a heat map is
    opaque, and a region marked on it that is painted underneath is a region nobody can see.
    """
    xs, ys = scales_for(plot, box)
    for index, shape in enumerate(plot.shapes):
        if look.shape_drag is None or look.shape_drag[0] != index:
            _drawn(painter, shape, xs, ys, index == look.chosen_shape)
    if look.shape_drag is not None:
        _drawn(painter, look.shape_drag[1], xs, ys, True)
    _marks(painter, look.polygon)
    if not look.mini:  # a thumbnail is the data alone, and a label would be a grey smudge in it
        for label in shape_labels(plot, box):
            _label(painter, label)


def _path(shape: Shape, xs: axes.Scale, ys: axes.Scale) -> Any:
    """A shape as a painter's path: a box, an ellipse inside a box, or a closed polygon."""
    qt = tools()
    points = pixels_of(shape, xs, ys)
    left, top, right, bottom = bounds(points)
    path = qt.gui.QPainterPath()
    if shape.kind == "ellipse":
        path.addEllipse(qt.core.QRectF(left, top, right - left, bottom - top))
        return path
    corners = [(qt.core.QPointF(float(x), float(y))) for x, y in outline(shape, xs, ys)]
    path.addPolygon(qt.gui.QPolygonF(corners))
    path.closeSubpath()
    return path


def _drawn(painter: Any, shape: Shape, xs: axes.Scale, ys: axes.Scale, chosen: bool) -> None:
    """One shape: its inside shaded, then its outline, heavier when it is the chosen one."""
    path = _path(shape, xs, ys)
    painter.setPen(stroke("region", CHOSEN_WIDTH if chosen else OUTLINE_WIDTH))
    painter.setBrush(tint("region", CHOSEN_ALPHA if chosen else BAND_ALPHA))
    painter.drawPath(path)


def _marks(painter: Any, polygon: tuple[tuple[float, float], ...]) -> None:
    """The corners of a polygon being clicked so far: dots joined, waiting for a double click."""
    if not polygon:
        return
    qt = tools()
    painter.setPen(stroke("region", CHOSEN_WIDTH))
    painter.setBrush(tint("region", CHOSEN_ALPHA))
    if len(polygon) > 1:
        painter.drawPolyline(qt.gui.QPolygonF(
            [qt.core.QPointF(x, y) for x, y in polygon]))  # fmt: skip
    for x, y in polygon:
        painter.drawEllipse(qt.core.QPointF(x, y), MARK_RADIUS, MARK_RADIUS)


def _label(painter: Any, label: ShapeLabel) -> None:
    """One shape's label: its box, its name and numbers, then the cross that removes it."""
    qt = tools()
    painter.setPen(stroke("region"))
    painter.setBrush(tint("canvas"))
    painter.drawRect(qt.core.QRectF(label.left, label.top, label.width, label.height))
    mount(painter, REGION_PIXELS)
    painter.setPen(stroke("ink"))
    text_at(painter, qt.core.QRectF(label.left + 6.0, label.top,
                                    label.width - REGION_CLOSE - 6.0, label.height),
            qt.core.Qt.AlignmentFlag.AlignLeft, label.text)  # fmt: skip
    painter.setPen(stroke("mute"))
    text_at(painter, qt.core.QRectF(label.right - REGION_CLOSE, label.top,
                                    REGION_CLOSE - 4.0, label.height),
            qt.core.Qt.AlignmentFlag.AlignRight, CROSS)  # fmt: skip
