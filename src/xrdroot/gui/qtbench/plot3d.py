"""A lego, a surface and a cloud of points: the box ROOT draws, and what stands inside it.

ROOT's three-dimensional picture is a box standing on white paper - the floor and the two walls
*behind* the data in black line, dotted rules up the walls at the height ticks, the height's
scale on the vertical edge to the viewer's left and the two expressions' scales along the floor's
front edges - and everything inside it is drawn back to front. The box is built here once for all
three ways of drawing, because a lego, a surface and a scatter differ in what stands in the box
and not in the box: the turning itself is :mod:`xrdroot.gui.bench.view3d`'s arithmetic, and this
module is only the polygons it orders.
"""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from ..bench import axes
from ..bench.plotdata import Cells, PlotData
from ..bench.view3d import View, Walls
from . import plotparts
from .plotparts import (
    TICK_PIXELS,
    Box,
    Look,
    cell_ends,
    mount,
    pen_of,
    stroke,
    text_at,
    tint,
    tint_of_kbird,  # fmt: skip
    tools,
)

__all__ = ["Frame", "coarsened", "frame_of", "paint"]

#: How much room the box's own width and height take of the frame: the projection's widest point
#: is about 1.7 floor half-sides across and 1.4 tall, and these numbers leave a margin round it.
FLOOR_SPREAD, HEIGHT_SPREAD = 3.4, 2.9

#: How far inside the card a thumbnail's box is held, and how heavy its three grey walls are
#: drawn: a hairline either way, which at 108 by 66 px is a line and not a smudge.
SKETCH_PAD, SKETCH_WIDTH = 1.0, 1.0

#: How far the box sits below the middle of the frame, so that a tall column has room above it.
LEAN = 0.03

#: The shade a column's two visible sides are darkened by, and the black hairline round it: a
#: lego's columns are told apart by their faces, and a face is only a face if it is darker.
SIDE_DARK, FACE_DARK, EDGE_WIDTH, EDGE_ALPHA = 125, 150, 0.5, 0.67

#: The power the height is raised to before it is coloured: ROOT colours a lego by height with a
#: power below one, so that its low structure is not all one shade of dark blue.
PALETTE_POWER = 0.6

#: A cloud of points: how small the farthest dot is, how much bigger the nearest, its opacity
#: range, and the dark rim that keeps bright palette colours readable on a solid white background.
DOT_SMALL, DOT_GROWTH = 2.0, 1.8
DOT_ALPHA_LOW, DOT_ALPHA_HIGH = 185.0, 255.0
DOT_EDGE_DARK, DOT_EDGE_WIDTH = 165, 0.75

#: How far outside the floor's front edges its numbers and its axis names are written, and how
#: long a tick of the height axis runs inwards.
TICK_GAP, NAME_GAP, TICK_RUN = 0.1, 0.36, 6.0

#: The two ways of drawing that stand a cloud of entries in the box rather than a grid of bins.
CLOUD = frozenset({"P", "PCOL"})


class Frame(NamedTuple):
    """How a point of the unit box becomes a pixel, and what the box's three axes run over.

    ``scale`` is what a unit of the projection is worth across the paper and ``rise`` what it is
    worth up it. The two are the same number everywhere but on a thumbnail, where the card is
    wider than it is tall and a box drawn to its own proportions would be a small picture with
    white on either side of it.
    """

    view: View
    scale: float
    centre: tuple[float, float]
    x_span: tuple[float, float]
    y_span: tuple[float, float]
    z_span: tuple[float, float]
    x_label: str
    y_label: str
    z_label: str
    rise: float = 0.0

    def pixel(self, x: float, y: float, z: float) -> tuple[float, float]:
        """Where a unit-box point is drawn on the paper, y down."""
        across, up = self.view.project(x, y, z)
        return (self.centre[0] + self.scale * across,
                self.centre[1] - (self.rise or self.scale) * up)  # fmt: skip


class Sides(NamedTuple):
    """The four sides of the box the picture is drawn against, as unit-box coordinates.

    ``far_x`` and ``far_y`` are the walls behind the data; ``near_x`` and ``near_y`` are the floor
    edges the viewer is on, which is why the two expressions' numbers stand outside those.
    """

    near_x: float
    near_y: float
    far_x: float
    far_y: float

    def outside_x(self, gap: float) -> float:
        """A line ``gap`` outside the floor's near x edge."""
        return -gap if self.near_x == 0.0 else 1.0 + gap

    def outside_y(self, gap: float) -> float:
        """A line ``gap`` outside the floor's near y edge."""
        return -gap if self.near_y == 0.0 else 1.0 + gap


def sides_of(view: View) -> Sides:
    """The box's four interesting sides, from the view's walls and the faces it turns to us."""
    walls = view.walls()
    faces = view.faces()
    return Sides(faces[0], faces[1], walls.x_wall[0][0], walls.y_wall[0][1])


def frame_of(plot: PlotData, box: Box, look: Look) -> Frame:
    """The projection, scaled so the box fills the frame, over the three axes' spans."""
    span: dict[str, Any] = {"x_span": _xy_span(plot, 0), "y_span": _xy_span(plot, 1),
                           "z_span": _z_span(plot), "x_label": plot.x_label,
                           "y_label": plot.y_label,
                           "z_label": plot.z_label or "Entries"}  # fmt: skip
    if look.mini:
        return _mini_frame(look.view, box, span)
    scale = min(box.width() / FLOOR_SPREAD, box.height() / HEIGHT_SPREAD)
    centre = ((box.left + box.right) / 2.0, (box.top + box.bottom) / 2.0 + box.height() * LEAN)
    return Frame(view=look.view, scale=scale, centre=centre, **span)


def _mini_frame(view: View, box: Box, span: dict[str, Any]) -> Frame:
    """The projection a thumbnail is drawn with: the box filling the card, on both axes.

    A card is 108 by 66 px and the box's projection is wider than it is tall the other way
    round - about 1.16 to 1 where the card is 1.64 to 1 - so a box drawn inside the card at its
    own proportions leaves a third of the card empty on either side, and at that size there is
    nothing left to see. The thumbnail is a sketch: it is fitted to the card instead, which is
    why ``rise`` and ``scale`` differ here and nowhere else.
    """
    corners = [(x, y, z) for x in (0.0, 1.0) for y in (0.0, 1.0) for z in (0.0, 1.0)]
    projected = [view.project(*corner) for corner in corners]
    across = [point[0] for point in projected]
    up = [point[1] for point in projected]
    scale = (box.width() - 2.0 * SKETCH_PAD) / max(max(across) - min(across), 1e-9)
    rise = (box.height() - 2.0 * SKETCH_PAD) / max(max(up) - min(up), 1e-9)
    centre = ((box.left + box.right) / 2.0 - scale * (max(across) + min(across)) / 2.0,
              (box.top + box.bottom) / 2.0 + rise * (max(up) + min(up)) / 2.0)  # fmt: skip
    return Frame(view=view, scale=scale, centre=centre, rise=rise, **span)


def _xy_span(plot: PlotData, axis: int) -> tuple[float, float]:
    """The floor's span along one axis: a sample's own ranges, else the binning's edges."""
    points = plot.points
    if plot.chart in CLOUD and points is not None and len(points.ranges) > axis:
        return (float(points.ranges[axis][0]), float(points.ranges[axis][1]))
    return plotparts.x_range(plot) if axis == 0 else plotparts.y_range(plot)


def _z_span(plot: PlotData) -> tuple[float, float]:
    """What the box's height means: the third expression's range, else the cell contents."""
    points = plot.points
    if plot.chart in CLOUD and points is not None and len(points.ranges) == 3:
        return (float(points.ranges[2][0]), float(points.ranges[2][1]))
    cells = plot.cells
    if cells is None:
        return (0.0, 1.0)
    low, high = cell_ends(cells)
    return (low if low < 0.0 else 0.0, high)


def paint(painter: Any, plot: PlotData, box: Box, look: Look) -> None:
    """The box ROOT draws, and then whatever this chart stands in it."""
    frame = frame_of(plot, box, look)
    _box(painter, frame, look)
    if plot.chart == "SURF1":
        _surface(painter, plot, frame, look)
    elif plot.chart in CLOUD:
        _cloud(painter, plot, frame, look)
    else:
        _lego(painter, plot, frame, look)
    if plot.chart not in CLOUD:
        _wire(painter, plot, frame)


# -- the box and its scales ----------------------------------------------------------------


def _box(painter: Any, frame: Frame, look: Look) -> None:
    """The floor and the walls behind the data, the dotted rules, and the three axes' scales.

    A thumbnail has none of that furniture: at 108 by 66 px the three scales and their numbers
    were drawn on top of one another in a corner of the card, and the card is there to say
    *what shape* the picture has. What it keeps is the box those numbers were written round - as
    three thin grey lines, so that a lego in a gallery is still a lego standing in a box.
    """
    if look.mini:
        _sketch(painter, frame)
        return
    qt = tools()
    walls = frame.view.walls()
    for wall in (walls.floor, walls.x_wall, walls.y_wall):
        _floor_wall(painter, frame, wall, qt)
    _height_rules(painter, frame, walls)
    _height_axis(painter, frame, walls)
    _floor_axes(painter, frame)


def _sketch(painter: Any, frame: Frame) -> None:
    """A thumbnail's box: the three walls as thin grey lines, and nothing written on them."""
    qt = tools()
    walls = frame.view.walls()
    painter.setPen(stroke("line", SKETCH_WIDTH))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    for wall in (walls.floor, walls.x_wall, walls.y_wall):
        painter.drawPolygon(qt.gui.QPolygonF(_points(frame, wall)))


def _floor_wall(painter: Any, frame: Frame, wall: tuple[tuple[float, float, float], ...],
                qt: Any) -> None:  # fmt: skip
    """One face of the box: white, outlined in ink, drawn before anything stands on it."""
    painter.setPen(stroke("ink"))
    painter.setBrush(tint("canvas"))
    painter.drawPolygon(qt.gui.QPolygonF(_points(frame, wall)))


def _points(frame: Frame, corners: tuple[tuple[float, float, float], ...]) -> list[Any]:
    """The corners of a polygon in pixels, in the order they are joined."""
    qt = tools()
    return [qt.core.QPointF(*frame.pixel(*corner)) for corner in corners]


def _quad(painter: Any, frame: Frame, corners: tuple[tuple[float, float, float], ...],
          colour: Any) -> None:  # fmt: skip
    """One flat polygon of what stands in the box, filled under the hairline drawn before it."""
    qt = tools()
    painter.setBrush(colour)
    painter.drawPolygon(qt.gui.QPolygonF(_points(frame, corners)))


def _z_marks(frame: Frame) -> list[tuple[float, bool]]:
    """The height axis's ticks: the round values between the floor and the top of the box."""
    step = plotparts.tick_values(frame.z_span[0], frame.z_span[1], 5)[1]
    return plotparts.tick_marks(frame.z_span[0], frame.z_span[1], step)


def _z_majors(frame: Frame) -> list[float]:
    """The height axis's labelled values: what the walls are ruled at and the axis is ticked."""
    return [value for value, major in _z_marks(frame) if major]


def _height_rules(painter: Any, frame: Frame, walls: Walls) -> None:
    """Dotted lines up both walls at the height ticks, as ROOT rules its box's walls."""
    qt = tools()
    far_x, far_y = walls.x_wall[0][0], walls.y_wall[0][1]
    painter.setPen(stroke("faint", 1.0, dashed=True))
    for value in _z_majors(frame):
        z = _fraction(value, frame.z_span)
        painter.drawLine(qt.core.QPointF(*frame.pixel(far_x, 0.0, z)),
                         qt.core.QPointF(*frame.pixel(far_x, 1.0, z)))  # fmt: skip
        painter.drawLine(qt.core.QPointF(*frame.pixel(0.0, far_y, z)),
                         qt.core.QPointF(*frame.pixel(1.0, far_y, z)))  # fmt: skip


def _height_axis(painter: Any, frame: Frame, walls: Walls) -> None:
    """The height's scale, on the vertical edge to the viewer's left, as ROOT stands it."""
    qt = tools()
    sides = sides_of(frame.view)
    base = frame.pixel(sides.near_x, sides.far_y, 0.0)
    painter.setPen(stroke("ink"))
    painter.drawLine(qt.core.QPointF(*base),
                     qt.core.QPointF(*frame.pixel(sides.near_x, sides.far_y, 1.0)))  # fmt: skip
    mount(painter, TICK_PIXELS)
    outwards = -1.0 if base[0] < frame.centre[0] else 1.0
    for value in _z_majors(frame):
        _height_tick(painter, frame, value, outwards, sides)
    _name(painter, frame, frame.pixel(sides.near_x, sides.far_y, 1.0), frame.z_label)


def _height_tick(painter: Any, frame: Frame, value: float, outwards: float, sides: Sides) -> None:
    """One tick of the height axis, drawn inwards, with its number outside the box."""
    qt = tools()
    at = frame.pixel(sides.near_x, sides.far_y, _fraction(value, frame.z_span))
    painter.drawLine(qt.core.QPointF(*at), qt.core.QPointF(at[0] - TICK_RUN * outwards, at[1]))
    left = at[0] + (TICK_RUN + 2.0) * outwards
    box = qt.core.QRectF(left - (52.0 if outwards < 0 else 0.0), at[1] - 8.0, 52.0, 16.0)
    aligned = qt.core.Qt.AlignmentFlag
    across = aligned.AlignRight if outwards < 0 else aligned.AlignLeft
    text_at(painter, box, across, plotparts.short(value))


def _floor_axes(painter: Any, frame: Frame) -> None:
    """The two expressions' numbers along the floor's front edges, and their names beyond them."""
    sides = sides_of(frame.view)
    _floor_numbers(painter, frame, sides, "x")
    _floor_numbers(painter, frame, sides, "y")
    _name(painter, frame, frame.pixel(0.5, sides.outside_y(NAME_GAP), 0.0), frame.x_label)
    _name(painter, frame, frame.pixel(sides.outside_x(NAME_GAP), 0.5, 0.0), frame.y_label)


def _floor_numbers(painter: Any, frame: Frame, sides: Sides, which: str) -> None:
    """The round values along one floor edge, each under its own place on that edge."""
    qt = tools()
    mount(painter, TICK_PIXELS)
    painter.setPen(stroke("ink"))
    span = frame.x_span if which == "x" else frame.y_span
    majors, step = plotparts.tick_values(span[0], span[1], 5)
    for value in majors:
        pixel = _along_floor(frame, sides, which, _fraction(value, span))
        text_at(painter, qt.core.QRectF(pixel[0] - 30.0, pixel[1] - 2.0, 60.0, 16.0),
                qt.core.Qt.AlignmentFlag.AlignHCenter,
                axes.label(value, step))  # fmt: skip


def _along_floor(frame: Frame, sides: Sides, which: str,
                 fraction: float) -> tuple[float, float]:  # fmt: skip
    """The pixel where one floor edge's value sits, just outside that edge."""
    if which == "x":
        return frame.pixel(fraction, sides.outside_y(TICK_GAP), 0.0)
    return frame.pixel(sides.outside_x(TICK_GAP), fraction, 0.0)


def _name(painter: Any, frame: Frame, at: tuple[float, float], text: str) -> None:
    """An axis's name beyond its scale, centred on it: ROOT writes them round the box."""
    qt = tools()
    if not text:
        return
    mount(painter, plotparts.NAME_PIXELS)
    painter.setPen(stroke("ink"))
    text_at(painter, qt.core.QRectF(at[0] - 70.0, at[1] - 18.0, 140.0, 18.0),
            qt.core.Qt.AlignmentFlag.AlignHCenter, text)  # fmt: skip


# -- what stands in the box -----------------------------------------------------------------


def _fraction(value: float, span: tuple[float, float]) -> float:
    """Where a value sits along an axis' span, 0 at its bottom and 1 at its top."""
    low, high = span
    return (float(value) - low) / ((high - low) or 1.0)


def _shade(portion: float) -> float:
    """The colour a height is given: kBird, through a power below one, so low things differ."""
    return float(min(max(float(portion), 0.0), 1.0) ** PALETTE_POWER)


def _normalised(values: Any, span: tuple[float, float]) -> np.ndarray:
    """Contents as fractions of their axis' span: what the box's height and colour work in."""
    return (_as_float(values) - span[0]) / ((span[1] - span[0]) or 1.0)


def _as_float(values: Any) -> np.ndarray:
    """Values that can be drawn: what is not a number has no height and no colour."""
    return np.nan_to_num(np.asarray(values, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)


def _edges_unit(edges: np.ndarray) -> np.ndarray:
    """Bin edges as 0..1 across the box, so a column's place does not depend on the data's."""
    low, high = float(edges[0]), float(edges[-1])
    return (_as_float(edges) - low) / ((high - low) or 1.0)


def _midpoints(edges: np.ndarray) -> np.ndarray:
    """The middle of each bin: where a binned picture's content is drawn."""
    return (edges[:-1] + edges[1:]) / 2.0


def coarsened(cells: Cells) -> Cells:
    """The same picture at half its bins, in each direction: every four bins summed into one.

    A frame drawn while the button is down is a frame the hand is waiting for, so it is drawn
    coarser rather than late: the shape of the ridge is the same, at a quarter of the polygons.
    """
    values = np.nan_to_num(np.asarray(cells.values, dtype=float), nan=0.0)
    rows, columns = values.shape[0] - values.shape[0] % 2, values.shape[1] - values.shape[1] % 2
    blocks = values[:rows, :columns].reshape(rows // 2, 2, columns // 2, 2).sum(axis=(1, 3))
    return Cells(x_edges=np.asarray(cells.x_edges)[::2][: blocks.shape[0] + 1],
                 y_edges=np.asarray(cells.y_edges)[::2][: blocks.shape[1] + 1],
                 values=blocks)  # fmt: skip


def _binned(plot: PlotData, look: Look) -> Cells | None:
    """The cells to draw: the plot's own, or half as many where the hand is waiting."""
    cells = plot.cells
    if cells is None or not look.coarse:
        return cells
    return coarsened(cells)


def _heights(cells: Cells, plot: PlotData, look: Look) -> np.ndarray:
    """Cell heights as 0..1 of the box: a coarsened 2x2 block sums four cells, so divide by four."""
    values = cells.values / 4.0 if look.coarse else cells.values
    return _normalised(values, _z_span(plot))


def _lego(painter: Any, plot: PlotData, frame: Frame, look: Look) -> None:
    """A column per bin, painted back to front, and an empty bin as a tile of the floor.

    ROOT draws an empty cell of a lego as a flat tile in the palette's lowest colour and not as
    a hole: a floor with white holes in it reads as a picture with pieces missing. Painting
    every cell also means the floor is covered before any column stands on it, so what shows
    between two columns is the palette's bottom and never the paper.
    """
    qt = tools()
    cells = _binned(plot, look)
    if cells is None:
        return
    floors = (_edges_unit(cells.x_edges), _edges_unit(cells.y_edges))
    heights = _heights(cells, plot, look)
    grid = np.meshgrid(_midpoints(floors[0]), _midpoints(floors[1]), indexing="ij")
    sides = sides_of(frame.view)
    painter.save()
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, False)
    painter.setPen(stroke("ink", EDGE_WIDTH, alpha=EDGE_ALPHA))
    for flat in frame.view.order(*(part.ravel() for part in grid)):
        _column(painter, frame, floors, heights, divmod(int(flat), heights.shape[1]), sides)
    painter.restore()


def _column(painter: Any, frame: Frame, floors: tuple[np.ndarray, np.ndarray],
            heights: np.ndarray, which: tuple[int, int], sides: Sides) -> None:  # fmt: skip
    """One cell: its two sides turned to the viewer darkened, then its top in full colour.

    A cell with nothing in it is its top alone, standing on the floor at height nought, which
    is a flat tile in the lowest colour there is. A side is drawn only where it can be seen: a
    column at least as tall standing next to it, nearer the viewer, hides it whole.
    """
    across, along = floors
    i, j = which
    x0, x1 = float(across[i]), float(across[i + 1])
    y0, y1 = float(along[j]), float(along[j + 1])
    z = max(float(heights[which]), 0.0)
    colour = tint_of_kbird(_shade(z))
    face_x, face_y = _face(x0, x1, sides.near_x), _face(y0, y1, sides.near_y)
    if z > 0.0 and _height(heights, (i - 1 if sides.near_x == 0.0 else i + 1, j)) < z:
        _quad(painter, frame, ((face_x, y0, 0.0), (face_x, y1, 0.0), (face_x, y1, z),
                               (face_x, y0, z)), colour.darker(SIDE_DARK))  # fmt: skip
    if z > 0.0 and _height(heights, (i, j - 1 if sides.near_y == 0.0 else j + 1)) < z:
        _quad(painter, frame, ((x0, face_y, 0.0), (x1, face_y, 0.0), (x1, face_y, z),
                               (x0, face_y, z)), colour.darker(FACE_DARK))  # fmt: skip
    _quad(painter, frame, ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)), colour)


def _face(near: float, far: float, side: float) -> float:
    """The edge of one cell that is turned to the viewer: its own near edge, not the box's wall.

    This is what a lego of a picture with empty cells is most easily got wrong about, and what
    makes a far column appear in front of a near one when it is: every column's side face drawn
    on the *wall* instead of on the column puts every tall thing at the front of the box.
    """
    return near if side == 0.0 else far


def _height(heights: np.ndarray, which: tuple[int, int]) -> float:
    """One bin's height, and nothing at all outside the grid: the box's edge is not a column."""
    row, column = which
    if 0 <= row < heights.shape[0] and 0 <= column < heights.shape[1]:
        return float(heights[row, column])
    return 0.0


def _surface(painter: Any, plot: PlotData, frame: Frame, look: Look) -> None:
    """The mesh through the bin centres, each square coloured by its corners' mean height."""
    qt = tools()
    cells = _binned(plot, look)
    if cells is None:
        return
    across = _midpoints(_edges_unit(cells.x_edges))
    along = _midpoints(_edges_unit(cells.y_edges))
    heights = _heights(cells, plot, look)
    grid = np.meshgrid(_midpoints(across), _midpoints(along), indexing="ij")
    painter.save()
    painter.setRenderHint(qt.gui.QPainter.RenderHint.Antialiasing, False)
    painter.setPen(stroke("ink", EDGE_WIDTH, alpha=EDGE_ALPHA))
    for flat in frame.view.order(*(part.ravel() for part in grid)):
        _mesh_square(painter, frame, (across, along, heights),
                     divmod(int(flat), len(along) - 1))  # fmt: skip
    painter.restore()


def _mesh_square(painter: Any, frame: Frame,
                 grid: tuple[np.ndarray, np.ndarray, np.ndarray],
                 which: tuple[int, int]) -> None:  # fmt: skip
    """One square of the surface: its four bin centres, coloured by their own mean."""
    across, along, heights = grid
    i, j = which
    corners = ((across[i], along[j], heights[i, j]),
               (across[i + 1], along[j], heights[i + 1, j]),
               (across[i + 1], along[j + 1], heights[i + 1, j + 1]),
               (across[i], along[j + 1], heights[i, j + 1]))  # fmt: skip
    _quad(painter, frame, corners,
          tint_of_kbird(_shade(sum(corner[2] for corner in corners) / 4.0)))  # fmt: skip


#: How wide a fitted function's wire is drawn over the columns: kRed, as ROOT draws a
#: ``TF2`` on a ``LEGO``, a hairline so that the columns under it still read as columns.
WIRE_WIDTH = 1.0


def _wire(painter: Any, plot: PlotData, frame: Frame) -> None:
    """A fitted function of two variables drawn over the columns as a red wire mesh.

    ROOT draws a ``TF2`` kept on a ``LEGO`` as a wireframe over the lego, and it is the one way
    to see how a two-dimensional fit sits on the picture without turning it into a contour
    map: the columns say what the data is and the mesh says where the fit put it.
    """
    surface = plot.surface
    if surface is None:
        return
    qt = tools()
    across = _clipped(surface.x, frame.x_span)
    along = _clipped(surface.y, frame.y_span)
    heights = _clipped(surface.z, frame.z_span)
    painter.save()
    painter.setPen(stroke("fit", WIRE_WIDTH, dashed=surface.preview))
    painter.setBrush(qt.core.Qt.BrushStyle.NoBrush)
    for index in range(heights.shape[0]):
        _wire_line(painter, frame, across[index], along, heights[index, :], qt, by_row=True)
    for index in range(heights.shape[1]):
        _wire_line(painter, frame, across, along[index], heights[:, index], qt, by_row=False)
    painter.restore()


def _wire_line(painter: Any, frame: Frame, across: Any, along: Any, heights: Any,
               qt: Any, by_row: bool) -> None:  # fmt: skip
    """One thread of the wire: a row of the function's grid, or a column of it."""
    if by_row:
        points = [qt.core.QPointF(*frame.pixel(float(across), float(along[j]), float(heights[j])))
                  for j in range(len(along))]  # fmt: skip
    else:
        points = [qt.core.QPointF(*frame.pixel(float(across[i]), float(along), float(heights[i])))
                  for i in range(len(across))]  # fmt: skip
    painter.drawPolyline(qt.gui.QPolygonF(points))


def _clipped(values: Any, span: tuple[float, float]) -> np.ndarray:
    """Values as fractions of a span, held inside the box: a fit may reach past the data."""
    return np.clip(_normalised(values, span), 0.0, 1.0)


def _cloud(painter: Any, plot: PlotData, frame: Frame, _look: Look) -> None:
    """The entries themselves in the box, each dot larger and more solid the nearer it is."""
    qt = tools()
    points = plot.points
    if points is None or points.z is None:
        return
    across = _normalised(points.x, frame.x_span)
    along = _normalised(points.y, frame.y_span)
    up = _normalised(points.z, frame.z_span)
    inside = _inside(across, along, up)
    xs, ys, zs = across[inside], along[inside], up[inside]
    coloured = plot.chart == "PCOL"
    for index in frame.view.order(xs, ys):
        _dot(painter, frame, (float(xs[index]), float(ys[index]), float(zs[index])), coloured, qt)


def _inside(across: np.ndarray, along: np.ndarray, up: np.ndarray) -> np.ndarray:
    """Which entries fall inside the box: a sample's own extremes may lie outside its ranges."""
    return ((across >= 0.0) & (across <= 1.0) & (along >= 0.0) & (along <= 1.0)
            & (up >= 0.0) & (up <= 1.0))  # fmt: skip


def _dot(painter: Any, frame: Frame, at: tuple[float, float, float], coloured: bool,
         qt: Any) -> None:  # fmt: skip
    """One entry of a cloud: nearness is its radius and opacity, colour is its height."""
    near = min(max((1.5 - frame.view.depth(at[0], at[1])) / 3.0, 0.0), 1.0)
    colour = tint_of_kbird(_shade(at[2])) if coloured else tint("data")
    colour.setAlphaF((DOT_ALPHA_LOW + (DOT_ALPHA_HIGH - DOT_ALPHA_LOW) * near) / 255.0)
    painter.setPen(pen_of(colour.darker(DOT_EDGE_DARK), DOT_EDGE_WIDTH))
    painter.setBrush(colour)
    radius = DOT_SMALL + DOT_GROWTH * near
    painter.drawEllipse(qt.core.QPointF(*frame.pixel(*at)), radius, radius)
