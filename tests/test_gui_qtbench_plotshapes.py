"""The shapes marked on a picture of two expressions, checked as numbers instead of pixels.

A rectangle, an ellipse and a polygon are the three ways a region on two axes can be written as
a cut, and what the mouse does to them - what it is on, what a drag carries, what a corner moves
- is arithmetic over two scales. Doing it here means a corner dragged past the one opposite it,
or a click in the hole of an ellipse's box, is a claim that can be checked without a picture.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from xrdroot.gui.bench.plotdata import Cells, PlotData, Shape
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import plotparts, plotshapes
from xrdroot.gui.qtbench.plotparts import Box, Look, pads_for, scales_for

#: The size every picture here is drawn at, and the frame a plot of two expressions gets in it.
SIZE = (640, 420)


@pytest.fixture(autouse=True)
def _application() -> None:
    """One ``QApplication`` for the whole file: Qt allows a process only one."""
    qt.application()


def heat_map() -> PlotData:
    """A two-dimensional histogram over 0..10 across and 0..4 up, which fixes both scales."""
    return PlotData(chart="COLZ", x_label="x", y_label="y",
                    cells=Cells(x_edges=np.arange(11, dtype=float),
                                y_edges=np.arange(5, dtype=float),
                                values=np.ones((10, 4))))  # fmt: skip


def frame_of(plot: PlotData) -> tuple[Box, object, object]:
    """The frame and the two scales a picture of two expressions is drawn in."""
    box = pads_for(plot, Look(width=SIZE[0], height=SIZE[1])).frame
    xs, ys = scales_for(plot, box)
    return box, xs, ys


def rectangle(low_x: float, high_x: float, low_y: float, high_y: float,
              label: str = "") -> Shape:  # fmt: skip
    """A rectangle Shape from two opposite corners, as the widget makes one."""
    return Shape("rectangle", np.array([low_x, high_x]), np.array([low_y, high_y]), label)


def ellipse(low_x: float, high_x: float, low_y: float, high_y: float) -> Shape:
    """An ellipse Shape, whose two corners are the corners of its bounding box."""
    return Shape("ellipse", np.array([low_x, high_x]), np.array([low_y, high_y]))


def polygon(*points: tuple[float, float]) -> Shape:
    """A polygon Shape from its corners, in the order they were clicked."""
    return Shape("polygon", np.array([x for x, _y in points]),
                 np.array([y for _x, y in points]))  # fmt: skip


def spot(plot: PlotData, x: float, y: float) -> tuple[float, float]:
    """The pixel a pair of data values is drawn at."""
    _box, xs, ys = frame_of(plot)
    return (xs.to_pixel(x), ys.to_pixel(y))


# -- where a shape's own points are --------------------------------------------------------


def test_a_rectangle_s_own_points_are_the_two_corners_it_was_dragged_between() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    points = plotshapes.pixels_of(rectangle(2.0, 4.0, 1.0, 3.0), xs, ys)
    assert points.shape == (2, 2)
    assert tuple(points[0]) == pytest.approx(spot(plot, 2.0, 1.0))
    assert tuple(points[1]) == pytest.approx(spot(plot, 4.0, 3.0))


def test_the_outline_of_a_box_is_its_four_corners_and_a_polygon_is_its_own() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    corners = plotshapes.outline(rectangle(2.0, 4.0, 1.0, 3.0), xs, ys)
    assert corners.shape == (4, 2)
    assert tuple(corners[0]) == pytest.approx(spot(plot, 2.0, 1.0))
    assert tuple(corners[1]) == pytest.approx(spot(plot, 4.0, 1.0))
    triangle = polygon((1.0, 1.0), (5.0, 1.0), (3.0, 3.0))
    assert plotshapes.outline(triangle, xs, ys).shape == (3, 2)
    left, top = spot(plot, 2.0, 3.0)  # the box is y down, so its top is the greater value
    right, bottom = spot(plot, 4.0, 1.0)
    assert plotshapes.bounds(corners) == pytest.approx((left, top, right, bottom))


# -- what the mouse is on ------------------------------------------------------------------


def test_a_click_on_a_corner_of_a_rectangle_takes_hold_of_that_corner() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (rectangle(2.0, 4.0, 1.0, 3.0),)
    found = plotshapes.hit(shapes, xs, ys, spot(plot, 4.0, 3.0))
    assert found == plotshapes.ShapeHit(0, "corner", 2)


def test_a_click_on_a_side_of_a_rectangle_takes_hold_of_that_side() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (rectangle(2.0, 4.0, 1.0, 3.0),)
    middle_of_the_right = (spot(plot, 4.0, 2.0)[0], spot(plot, 4.0, 2.0)[1])
    found = plotshapes.hit(shapes, xs, ys, middle_of_the_right)
    assert found == plotshapes.ShapeHit(0, "edge", 1)


def test_a_click_inside_a_rectangle_is_the_inside_of_it() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    found = plotshapes.hit((rectangle(2.0, 4.0, 1.0, 3.0),), xs, ys, spot(plot, 3.0, 2.0))
    assert found == plotshapes.ShapeHit(0, "inside", 0)


def test_a_click_away_from_every_shape_is_on_nothing_at_all() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    assert plotshapes.hit((rectangle(2.0, 4.0, 1.0, 3.0),), xs, ys, spot(plot, 8.0, 0.5)) is None
    assert plotshapes.hit((), xs, ys, spot(plot, 8.0, 0.5)) is None


def test_of_two_shapes_that_overlap_the_one_drawn_last_is_the_one_taken() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (rectangle(1.0, 5.0, 0.5, 3.5), rectangle(2.0, 4.0, 1.0, 3.0, "second"))
    found = plotshapes.hit(shapes, xs, ys, spot(plot, 3.0, 2.0))
    assert found is not None and found.shape == 1


def test_an_ellipse_is_taken_by_its_curve_and_not_by_the_corners_of_its_box() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (ellipse(2.0, 6.0, 1.0, 3.0),)
    inside = plotshapes.hit(shapes, xs, ys, spot(plot, 4.0, 2.0))
    assert inside == plotshapes.ShapeHit(0, "inside", 0)
    # a corner of the bounding box is outside the ellipse, and is still a corner to take hold of
    corner = plotshapes.hit(shapes, xs, ys, spot(plot, 2.0, 1.0))
    assert corner == plotshapes.ShapeHit(0, "corner", 0)
    # a point on a diagonal of the box, inside the box and outside the ellipse
    outside = plotshapes.hit(shapes, xs, ys, spot(plot, 2.4, 1.2))
    assert outside is None or outside.part != "inside"


def test_the_side_of_an_ellipse_a_press_takes_hold_of_is_the_one_on_its_curve() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (ellipse(2.0, 6.0, 1.0, 3.0),)
    right = plotshapes.hit(shapes, xs, ys, spot(plot, 6.0, 2.0))
    assert right == plotshapes.ShapeHit(0, "edge", 1)
    top = plotshapes.hit(shapes, xs, ys, spot(plot, 4.0, 3.0))
    assert top == plotshapes.ShapeHit(0, "edge", 2)


def test_a_polygon_is_taken_by_a_corner_a_side_or_its_inside() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    shapes = (polygon((1.0, 1.0), (5.0, 1.0), (5.0, 3.0)),)
    found = plotshapes.hit(shapes, xs, ys, spot(plot, 5.0, 3.0))
    assert found == plotshapes.ShapeHit(0, "corner", 2)
    edge = plotshapes.hit(shapes, xs, ys, spot(plot, 3.0, 1.0))
    assert edge is not None and edge.part == "edge"
    inner = plotshapes.hit(shapes, xs, ys, spot(plot, 4.0, 1.5))
    assert inner == plotshapes.ShapeHit(0, "inside", 0)
    assert plotshapes.hit(shapes, xs, ys, spot(plot, 1.5, 2.6)) is None


def test_a_press_on_the_one_point_of_a_shape_is_a_corner_of_it() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    tiny = Shape("rectangle", np.array([2.0, 2.0]), np.array([1.0, 1.0]))
    assert plotshapes.hit((tiny,), xs, ys, spot(plot, 2.0, 1.0)) == plotshapes.ShapeHit(
        0, "corner", 0)
    away = xs.to_pixel(2.0) + 30.0, ys.to_pixel(1.0)
    assert plotshapes.hit((tiny,), xs, ys, away) is None  # its sides have no length to be on


# -- what a drag does to a shape ------------------------------------------------------------


def test_the_inside_of_a_shape_carries_the_whole_of_it() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = rectangle(2.0, 4.0, 1.0, 3.0)
    start, end = spot(plot, 3.0, 2.0), spot(plot, 5.0, 3.0)
    carried = plotshapes.moved(was, xs, ys, start, end, plotshapes.ShapeHit(0, "inside", 0))
    assert carried.x == pytest.approx([4.0, 6.0])
    assert carried.y == pytest.approx([2.0, 4.0])


def test_a_corner_of_a_box_moves_that_corner_and_leaves_the_other_alone() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = rectangle(2.0, 4.0, 1.0, 3.0)
    start, end = spot(plot, 4.0, 3.0), spot(plot, 6.0, 3.8)
    resized = plotshapes.moved(was, xs, ys, start, end, plotshapes.ShapeHit(0, "corner", 2))
    assert resized.x == pytest.approx([2.0, 6.0])
    assert resized.y == pytest.approx([1.0, 3.8])
    corner = plotshapes.hit((was,), xs, ys, start)
    assert corner is not None and corner.part == "corner"


def test_a_corner_dragged_past_the_one_opposite_it_is_still_a_box_the_right_way_round() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = rectangle(2.0, 4.0, 1.0, 3.0)
    start, end = spot(plot, 4.0, 3.0), spot(plot, 1.0, 0.0)
    resized = plotshapes.moved(was, xs, ys, start, end, plotshapes.ShapeHit(0, "corner", 2))
    assert resized.x == pytest.approx([1.0, 2.0])
    assert resized.y == pytest.approx([0.0, 1.0])


def test_a_side_of_a_box_moves_only_the_number_that_side_is() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = rectangle(2.0, 4.0, 1.0, 3.0)
    right = spot(plot, 4.0, 2.0)
    pulled = plotshapes.moved(was, xs, ys, right, spot(plot, 6.0, 2.0),
                              plotshapes.ShapeHit(0, "edge", 1))  # fmt: skip
    assert pulled.x == pytest.approx([2.0, 6.0])
    assert pulled.y == pytest.approx([1.0, 3.0])
    top = spot(plot, 3.0, 3.0)
    raised = plotshapes.moved(was, xs, ys, top, spot(plot, 3.0, 4.0),
                              plotshapes.ShapeHit(0, "edge", 2))  # fmt: skip
    assert raised.y == pytest.approx([1.0, 4.0])
    assert raised.x == pytest.approx([2.0, 4.0])


def test_the_left_and_bottom_sides_of_a_box_move_their_own_number_too() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = rectangle(2.0, 4.0, 1.0, 3.0)
    left = plotshapes.moved(was, xs, ys, spot(plot, 2.0, 2.0), spot(plot, 1.0, 2.0),
                            plotshapes.ShapeHit(0, "edge", 3))  # fmt: skip
    assert left.x == pytest.approx([1.0, 4.0])
    under = plotshapes.moved(was, xs, ys, spot(plot, 3.0, 1.0), spot(plot, 3.0, 0.0),
                             plotshapes.ShapeHit(0, "edge", 0))  # fmt: skip
    assert under.y == pytest.approx([0.0, 3.0])


def test_a_polygon_s_corner_is_moved_on_its_own_and_its_label_is_kept() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = Shape("polygon", np.array([1.0, 5.0, 3.0]), np.array([1.0, 1.0, 3.0]), "triangle")
    dragged = plotshapes.moved(was, xs, ys, spot(plot, 3.0, 3.0), spot(plot, 4.0, 3.5),
                               plotshapes.ShapeHit(0, "corner", 2))  # fmt: skip
    assert dragged.x == pytest.approx([1.0, 5.0, 4.0])
    assert dragged.y == pytest.approx([1.0, 1.0, 3.5])
    assert dragged.label == "triangle"


def test_a_polygon_moved_by_its_inside_keeps_every_corner_in_order() -> None:
    plot = heat_map()
    _box, xs, ys = frame_of(plot)
    was = polygon((1.0, 1.0), (5.0, 1.0), (3.0, 3.0))
    carried = plotshapes.moved(was, xs, ys, spot(plot, 2.0, 1.5), spot(plot, 3.0, 2.5),
                               plotshapes.ShapeHit(0, "inside", 0))  # fmt: skip
    assert carried.x == pytest.approx([2.0, 6.0, 4.0])
    assert carried.y == pytest.approx([2.0, 2.0, 4.0])


# -- the label a shape carries --------------------------------------------------------------


def test_a_rectangle_s_label_names_it_and_writes_the_two_ranges_it_covers() -> None:
    assert plotshapes.label_text(rectangle(2.0, 4.0, 1.0, 3.0)) == (
        "rectangle  2 \u2013 4, 1 \u2013 3")
    assert plotshapes.label_text(rectangle(4.0, 2.0, 3.0, 1.0, "peak")) == (
        "peak  2 \u2013 4, 1 \u2013 3")


def test_a_polygon_s_label_says_how_many_corners_it_was_clicked_with() -> None:
    assert plotshapes.label_text(polygon((1.0, 1.0), (5.0, 1.0), (3.0, 3.0))) == (
        "cutg  3 points")


@pytest.mark.parametrize(("text", "ranges"), [
    ("2 \u2013 4, 1 \u2013 3", ((2.0, 4.0), (1.0, 3.0))),
    ("rectangle  4 \u2013 2, 3 \u2013 1", ((2.0, 4.0), (1.0, 3.0))),
    ("1 2, 3 4", ((1.0, 2.0), (3.0, 4.0))),
    ("1 2", None), ("1 2, 3", None), ("1, 2", None), ("x y, 3 4", None), ("1 2, 3 4, 5 6", None),
])  # fmt: skip
def test_the_two_ranges_of_a_shape_are_read_out_of_the_text_a_reader_types(
        text: str, ranges: object) -> None:
    assert plotshapes.parse_shape(text) == ranges


def test_each_shape_s_label_stands_above_the_shape_and_inside_the_frame() -> None:
    plot = heat_map()
    box, _xs, _ys = frame_of(plot)
    labelled = PlotData(chart="COLZ", cells=plot.cells,
                        shapes=(rectangle(2.0, 4.0, 1.0, 3.0),))  # fmt: skip
    label = plotshapes.shape_labels(labelled, box)[0]
    assert box.top <= label.top and label.top + label.height <= box.bottom
    assert box.left <= label.left and label.right <= box.right
    assert label.contains(label.left + 2.0, label.top + 2.0)
    assert label.closing(label.right - 1.0, label.top + 2.0)
    assert not label.closing(label.left + 1.0, label.top + 2.0)
    assert not label.contains(label.left - 40.0, label.top)


def test_a_label_near_the_top_of_the_frame_is_held_down_inside_it() -> None:
    plot = PlotData(chart="COLZ", cells=heat_map().cells,
                    shapes=(rectangle(2.0, 4.0, 3.0, 4.0),))  # fmt: skip
    box, _xs, _ys = frame_of(plot)
    label = plotshapes.shape_labels(plot, box)[0]
    assert label.top >= box.top


# -- labels laid out together ----------------------------------------------------------------


def overlap(first: Any, second: Any) -> bool:
    """Whether two label rectangles share a single pixel of the frame."""
    return (first.left < second.right and second.left < first.right
            and first.top < second.top + second.height
            and second.top < first.top + first.height)  # fmt: skip


def test_two_shapes_whose_corners_are_close_are_labelled_without_their_labels_overlapping() -> None:
    """A rectangle and the ellipse marked inside it: both labels want the box's own top line."""
    plot = PlotData(chart="COLZ", cells=heat_map().cells,
                    shapes=(rectangle(3.0, 6.0, 1.0, 3.0, "the rectangle"),
                            ellipse(3.15, 5.2, 1.2, 3.2)))  # fmt: skip
    box, _xs, _ys = frame_of(plot)
    first, second = plotshapes.shape_labels(plot, box)
    assert not overlap(first, second)
    for one in (first, second):
        assert box.left <= one.left and one.right <= box.right
        assert box.top <= one.top and one.top + one.height <= box.bottom


def test_a_crowd_of_long_shape_labels_is_given_a_row_of_its_own() -> None:
    """Two labels with nowhere to stand beside each other are stacked inside the frame."""
    narrow = Box(320.0, 60.0, 470.0, 300.0)
    shapes = (rectangle(2.0, 4.0, 1.0, 3.0, "the low side band of this sample"),
              ellipse(2.2, 4.2, 1.1, 3.1))  # fmt: skip
    plot = PlotData(chart="COLZ", cells=heat_map().cells, shapes=shapes)
    first, second = plotshapes.shape_labels(plot, narrow)
    assert not overlap(first, second)
    assert second.top < first.top  # the second stands on the row above the first
    assert first.top + first.height <= narrow.bottom


def test_two_shapes_marked_on_the_frame_s_top_edge_are_not_named_over_each_other() -> None:
    """No row of labels stands above the frame's own top edge, so only what fits is written.

    A label with no room over its shape is held down into the frame, and two labels held down
    together would be written over each other - so the rows are as many as the room over the
    highest shape allows, and a label that cannot stand there is left out. The shape keeps its
    outline on the picture and stays clickable; its cut is in the region line under the pad.
    """
    narrow = Box(0.0, 40.0, 150.0, 300.0)
    shapes = (rectangle(2.0, 5.0, 3.6, 4.0, "the low side band of this sample"),
              ellipse(2.2, 5.2, 3.6, 4.0))  # fmt: skip
    plot = PlotData(chart="COLZ", cells=heat_map().cells, shapes=shapes)
    labels = plotshapes.shape_labels(plot, narrow)
    assert 0 < len(labels) < len(shapes)
    for one in labels:
        assert narrow.left <= one.left and one.right <= narrow.right
        assert narrow.top <= one.top and one.top + one.height <= narrow.bottom


def test_a_label_that_cannot_stand_beside_another_is_shortened_in_its_middle() -> None:
    """Both ends of the label still read: the middle of a long name is what gives way."""
    narrow = Box(0.0, 40.0, 120.0, 300.0)
    shape = rectangle(2.0, 4.0, 1.0, 3.0, "a rectangle with a very long name indeed")
    plot = PlotData(chart="COLZ", cells=heat_map().cells, shapes=(shape,))
    label = plotshapes.shape_labels(plot, narrow)[0]
    assert plotparts.ELLIPSIS in label.text
    assert label.text.startswith("a rect")  # the name, as far as it can be read
    assert label.text.endswith("1 \u2013 3")  # and the numbers, which are what a cut is
    assert label.right <= narrow.right


# -- what a shape looks like ----------------------------------------------------------------


def painted(plot: PlotData, box: Box, look: Look | None = None) -> Any:
    """A plot's shapes painted into a white image, which is what the pixels below are read off."""
    qt_tools = plotparts.tools()
    image = qt_tools.gui.QImage(SIZE[0], SIZE[1], qt_tools.gui.QImage.Format.Format_ARGB32)
    image.fill(qt_tools.gui.QColor("#ffffff"))
    painter = qt_tools.gui.QPainter(image)
    painter.setRenderHint(qt_tools.gui.QPainter.RenderHint.Antialiasing, True)
    plotshapes.paint(painter, plot, box, look or Look(width=SIZE[0], height=SIZE[1]))
    painter.end()
    return image


def test_an_ellipse_is_painted_as_a_curve_inside_its_box_and_leaves_the_corners_empty() -> None:
    """A rectangle and the ellipse inside it are the same four numbers and not the same shape."""
    plot = PlotData(chart="COLZ", cells=heat_map().cells,
                    shapes=(ellipse(2.0, 6.0, 1.0, 3.0),))  # fmt: skip
    box, xs, ys = frame_of(plot)
    image = painted(plot, box)
    left, top = xs.to_pixel(2.0), ys.to_pixel(3.0)
    assert image.pixelColor(int(left) + 3, int(top) + 3).name() == "#ffffff"  # its box's corner
    middle = (xs.to_pixel(4.0), ys.to_pixel(2.0))
    assert image.pixelColor(int(middle[0]), int(middle[1])).name() != "#ffffff"
    boxed = replace_shapes(plot, rectangle(2.0, 6.0, 1.0, 3.0))
    assert painted(boxed, box).pixelColor(int(left) + 3, int(top) + 3).name() != "#ffffff"


def replace_shapes(plot: PlotData, *shapes: Shape) -> PlotData:
    """The same picture with these shapes on it, and no others."""
    return PlotData(chart=plot.chart, cells=plot.cells, shapes=shapes)


def test_the_chosen_shape_is_painted_more_strongly_than_the_others() -> None:
    """A chosen region is heavier and a little deeper: that is all "chosen" means on the pad."""
    plot = PlotData(chart="COLZ", cells=heat_map().cells,
                    shapes=(rectangle(2.0, 4.0, 1.0, 3.0),))  # fmt: skip
    box, _xs, _ys = frame_of(plot)
    plain = painted(plot, box)
    chosen = painted(plot, box, Look(width=SIZE[0], height=SIZE[1], chosen_shape=0))
    assert plain != chosen
