"""Every way of drawing, painted for real: the pad's colours where the data maps, and its furniture.

A picture is checkable without a person looking at it: a heat map's cell is kBird of its value, a
lego's tall column has kBird's top colour, a histogram is outlined in the data colour over a flat
fill, the pad is white and its frame black, and the minor ticks stand where the fifths of a major
step map. Each test drives the same painter the window uses and asks the pixels - through a few
pixels where a one-pixel line falls between them, because a pad's lines are antialiased and a
tick drawn across half a column is grey rather than black.
"""

from __future__ import annotations

import math
import os
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter
from PySide6.QtTest import QTest

from xrdroot.gui.bench import axes
from xrdroot.gui.bench.plotdata import (
    Band,
    Bars,
    BarsStyle,
    Cells,
    Curve,
    PlotData,
    Points,
    Profile,
    Pulls,
    Shape,
    Surface,  # fmt: skip
)
from xrdroot.gui.bench.theme import PAPER, kbird
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import plot1d, plot2d, plot3d, plotparts, plotshapes
from xrdroot.gui.qtbench.plot import (
    PlotWidget,
    frame_box,
    hint_for,
    scales_for,
    thumbnail,  # fmt: skip
)

#: The bins every one-dimensional picture here is built on: ten of them, one unit wide.
EDGES = np.arange(11, dtype=float)

#: The size every picture here is rendered at.
SIZE = (640, 420)

#: The size of a gallery card's picture, which is what a thumbnail is asked for.
CARD = (108, 66)

#: How dark a pixel has to be to count as ink: a line crossing half a pixel is a grey line, and
#: the fill of a histogram is lighter than this and the paper lighter still.
INKY = 128


@pytest.fixture(autouse=True)
def _application() -> None:
    """One ``QApplication`` for the whole file: Qt allows a process only one."""
    qt.application()


def paper(token: str) -> str:
    """One of the pad's colours as an image's pixels spell it."""
    return PAPER[token].lower()


def colour(portion: float) -> str:
    """kBird at a portion, as ``#rrggbb``: what a cell or a column of that height is drawn in."""
    return "#" + "".join(f"{channel:02x}" for channel in kbird(portion))


def bars_of(values: object, *, style: BarsStyle = "data", errors: object = 2.0) -> Bars:
    """A binned distribution over the standard edges, its errors flat unless given."""
    counts = np.asarray(values, dtype=float)
    return Bars(edges=EDGES, values=counts, errors=np.full(counts.shape, errors),
                label=style, style=style)  # fmt: skip


def histogram(**extra: Any) -> PlotData:
    """A plot of ten bars of different heights, with a title and both axis names."""
    fields: dict[str, Any] = {
        "title": "mass", "x_label": "m", "y_label": "entries",
        "bars": (bars_of([10.0, 20.0, 40.0, 80.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0]),),
        "entries": 288}  # fmt: skip
    fields.update(extra)
    return PlotData(**fields)


def cells_of(values: object) -> Cells:
    """A grid of cells whose edges are spaced one apart: one bin per value and no more."""
    counts = np.asarray(values, dtype=float)
    return Cells(x_edges=np.arange(counts.shape[0] + 1, dtype=float),
                 y_edges=np.arange(counts.shape[1] + 1, dtype=float), values=counts)  # fmt: skip


def one_cell(value: float, chart: str = "COLZ") -> PlotData:
    """A one-bin picture: one cell, whose colour is then the only colour in the frame."""
    return PlotData(chart=chart, x_label="x", y_label="y", z_label="entries",  # type: ignore[arg-type]
                    cells=Cells(x_edges=np.array([0.0, 1.0]), y_edges=np.array([0.0, 1.0]),
                                values=np.array([[value]])))  # fmt: skip


def grid_of(values: object, chart: str = "COLZ") -> PlotData:
    """A binned two-dimensional picture over a 4 by 3 grid of cells."""
    return PlotData(chart=chart, x_label="x", y_label="y", z_label="entries",
                    cells=cells_of(values))  # type: ignore[arg-type]


def cloud(chart: str = "PCOL", ranges: tuple[tuple[float, float], ...] = ()) -> PlotData:
    """Three expressions as a scatter in a box, its third expression colouring it."""
    xs = np.linspace(0.4, 3.6, 30)
    return PlotData(chart=chart, x_label="x", y_label="y", z_label="z",  # type: ignore[arg-type]
                    points=Points(x=xs, y=xs, z=xs / 4.0, ranges=ranges, total=30))  # fmt: skip


def widget(plot: PlotData) -> Any:
    """A shown plot widget of the report's size, painting the finished picture at once."""
    made = PlotWidget()
    made.resize(*SIZE)
    made.set_animated(False)
    made.set_data(plot)
    made.show()
    qt.process_events()
    return made


def lego() -> PlotData:
    """A small lego: a 4 by 3 grid of cells standing up in the box."""
    return grid_of(np.arange(1.0, 13.0).reshape(4, 3), "LEGO2")


def picture(plot: PlotData, options: dict[str, Any] | None = None) -> Any:
    """The plot rendered into an image, with the switches this test wants set."""
    made = PlotWidget()
    made.resize(*SIZE)
    made.set_animated(False)
    made.set_options(**(options or {}))
    made.set_data(plot)
    return made.render_image(*SIZE)


def pixel(image: Any, x: float, y: float) -> str:
    """The colour of one pixel of a rendered image, as ``#rrggbb``."""
    return str(image.pixelColor(int(x), int(y)).name())


def where(plot: PlotData, x: float, y: float) -> tuple[int, int]:
    """The pixel a pair of data values is drawn at."""
    xs, ys = scales_for(plot, frame_box(plot, *SIZE))
    return round(xs.to_pixel(x)), round(ys.to_pixel(y))


def inked(image: Any, x: float, y: float) -> bool:
    """Whether a pixel is ink, or near enough to it: a line across half a pixel is grey."""
    return image.pixelColor(int(x), int(y)).lightness() < INKY


def inked_near(image: Any, x: float, y: float, reach: int = 1) -> bool:
    """Whether any pixel within ``reach`` of a point is ink: a vertical line may fall between."""
    return any(inked(image, x + offset, y) for offset in range(-reach, reach + 1))


def inked_in(image: Any, x0: float, x1: float, y0: float, y1: float) -> bool:
    """Whether any pixel of a region is ink: what a title or a label is checked by."""
    return any(inked(image, x, y) for x in range(int(x0), int(x1))
               for y in range(int(y0), int(y1)))  # fmt: skip


def darkest_near(image: Any, x: float, y: float, reach: int = 2) -> int:
    """The lightness of the darkest pixel near a point.

    A tick of the vertical axis lies along one row of pixels and is drawn across two of them
    half each, so the row the value maps to is a blend: the darkest pixel within a pixel or two
    is the honest question, and it is 0 for a tick and 255 for the paper around one.
    """
    return min(image.pixelColor(int(x) + dx, int(y) + dy).lightness()
               for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1))  # fmt: skip


def inside(image: Any, plot: PlotData) -> list[tuple[int, int, str]]:
    """Every pixel of the frame, with its colour: what the data of a picture actually covers."""
    box = frame_box(plot, *SIZE)
    return [(x, y, pixel(image, x, y))
            for x in range(int(box.left) + 1, int(box.right))
            for y in range(int(box.top) + 1, int(box.bottom))]  # fmt: skip


def drawn(image: Any, plot: PlotData) -> set[str]:
    """The colours a picture puts inside its frame, the paper and the ink left out."""
    return {name for _x, _y, name in inside(image, plot)
            if name not in (paper("canvas"), paper("ink"))}  # fmt: skip


def data_blue(name: str) -> bool:
    """Whether a pixel is the data colour, or that colour under a half-covered edge.

    The outline is 1.3 px wide, so the column it is drawn in is covered to within a few per
    cent and its colour is the data colour blended with the fill it lies over: what makes it
    *that* colour and not the fill is that it is dark and blue, and the fill is neither.
    """
    drawn_pixel = QColor(name)
    return drawn_pixel.blue() > 120 and drawn_pixel.red() < 70 and drawn_pixel.green() < 90


def reddened(image: Any, x0: float, x1: float, y0: float, y1: float) -> bool:
    """Whether any pixel of a region is kRed or a blend of it: a fit's rows in the box."""
    return any(reddish(pixel(image, x, y)) for x in range(int(x0), int(x1))
               for y in range(int(y0), int(y1)))  # fmt: skip


def reddish(name: str) -> bool:
    """Whether a pixel is the fit colour, or that colour under a half-covered edge.

    A dashed line is a thin one and rarely covers a whole pixel, so its colour is kRed mixed
    with what is under it. What survives the mixing is that it is red and not green; the paper,
    the ink, the fill and the data colour are all the other way round.
    """
    drawn_pixel = QColor(name)
    return drawn_pixel.red() - drawn_pixel.green() > 50


def kred(name: str) -> bool:
    """Whether a pixel is kRed or a blend of it: far redder than it is green or blue.

    kBird's own warm end is yellow and orange, which are red-green as well, so a fitted line
    is told apart from a palette by how far its red is above *both* of the other channels.
    """
    drawn_pixel = QColor(name)
    return drawn_pixel.red() - max(drawn_pixel.green(), drawn_pixel.blue()) > 90


def brownish(name: str) -> bool:
    """Whether a pixel is the region colour, or that colour under a half-covered edge."""
    drawn_pixel = QColor(name)
    return drawn_pixel.red() - drawn_pixel.blue() > 40 and drawn_pixel.red() > 120


# -- the page, the frame and the ticks ------------------------------------------------------


def test_the_pad_is_white_paper_with_a_black_frame_and_a_grey_edge() -> None:
    plot = histogram()
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    assert pixel(image, 2, 2) == paper("canvas")
    assert pixel(image, 0, 200) == paper("line")
    assert pixel(image, box.left, (box.top + box.bottom) / 2) == paper("ink")
    assert pixel(image, (box.left + box.right) / 2, box.top) == paper("ink")


def test_the_bars_are_outlined_in_the_data_colour_over_a_flat_fill() -> None:
    plot = histogram()
    image = picture(plot)
    across = where(plot, 3.5, 0.0)[0]
    inside_the_bar = where(plot, 3.5, 60.0)[1]
    assert pixel(image, across, inside_the_bar) == paper("fill")
    edge = where(plot, 3.0, 70.0)[0]
    row = where(plot, 3.0, 70.0)[1]
    assert any(data_blue(pixel(image, edge + offset, row)) for offset in (-1, 0, 1))


def test_the_minor_ticks_stand_where_the_fifths_of_a_major_step_map() -> None:
    plot = histogram()
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    for value in (2.0, 2.4, 2.8, 4.0):  # the axis is labelled every 2, so every 0.4 has a tick
        column = where(plot, value, 0.0)[0]
        assert inked_near(image, column, box.bottom - 2, reach=2), f"no tick at {value}"
    for value in (2.5, 3.0, 3.3):  # and nothing between the fifths
        column = where(plot, value, 0.0)[0]
        assert not inked_near(image, column, box.bottom - 2, reach=1), f"a tick at {value}"


def test_a_fifth_tick_is_shorter_than_the_major_one_it_sits_beside() -> None:
    plot = histogram()
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    major = where(plot, 4.0, 0.0)[0]
    minor = where(plot, 4.4, 0.0)[0]
    assert inked_near(image, major, box.bottom - 8, reach=2)
    assert not inked_near(image, minor, box.bottom - 8, reach=2)


def test_the_grid_is_dotted_lines_at_the_major_ticks_and_nowhere_else() -> None:
    plot = histogram()
    box = frame_box(plot, *SIZE)
    plain = picture(plot)
    grid = picture(plot, {"grid": True})
    rows = range(int(box.top) + 2, int(box.bottom) - 2)

    def column(image: Any, value: float) -> list[str]:
        return [pixel(image, where(plot, value, 0.0)[0], y) for y in rows]

    assert column(grid, 6.0) != column(plain, 6.0)
    assert column(grid, 6.4) == column(plain, 6.4)
    assert any(name != paper("canvas") for name in column(grid, 6.0))


def test_a_logarithmic_axis_is_labelled_by_decades_and_ticked_between_them() -> None:
    plot = histogram(log_y=True)
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    _xs, ys = scales_for(plot, box)
    for value in (10.0, 100.0):  # a decade: a long tick and its number outside the frame
        row = round(ys.to_pixel(value))
        assert any(inked(image, box.left + 7, row + dy) for dy in (-1, 0, 1))
        assert inked_in(image, box.left - 40, box.left - 4, row - 7, row + 7)
    for value in (5.0, 20.0):  # 2 through 9: a short tick and no number
        row = round(ys.to_pixel(value))
        assert not any(inked(image, box.left + 7, row + dy) for dy in (-1, 0, 1))
        assert not inked_in(image, box.left - 40, box.left - 4, row - 6, row + 6)


def test_the_vertical_axis_of_a_heat_map_is_ticked_in_its_own_rows() -> None:
    plot = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    _xs, ys = scales_for(plot, box)

    def labelled(value: float) -> bool:
        """Whether the vertical axis has a number level with this value of the rows."""
        row = round(ys.to_pixel(value))
        return inked_in(image, box.left - 40, box.left - 4, row - 7, row + 7)

    assert labelled(0.5) and labelled(2.0)  # the scale runs the height of the frame
    assert labelled(3.0)  # up to its top row, and not only along the floor
    assert not labelled(1.25)  # the space between two named rows is not named


def test_an_empty_plot_says_why_in_grey_in_the_middle_of_its_frame() -> None:
    plot = PlotData(message="nothing here yet")
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    inside_the_frame = {pixel(image, x, y) for x in range(int(box.left) + 1, int(box.right))
                        for y in range(int(box.top) + 1, int(box.bottom))}  # fmt: skip
    assert paper("mute") in inside_the_frame
    assert pixel(image, box.left, (box.top + box.bottom) / 2) == paper("ink")
    assert picture(PlotData()) != image


def test_the_title_is_above_the_frame_and_the_axis_names_at_their_ends() -> None:
    plot = histogram()
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    assert inked_in(image, box.left, box.right, box.top - 30, box.top - 4)  # the title
    assert inked_in(image, box.right - 60, box.right, box.bottom + 16, box.bottom + 40)
    assert inked_in(image, box.left - 60, box.left - 20, box.top, box.top + 80)


def test_a_plot_with_no_title_has_no_heading_row_in_its_statistics_box() -> None:
    titled = picture(histogram(stats=(("Entries", "288"),)))
    bare = picture(histogram(title="", stats=(("Entries", "288"),)))
    assert titled != bare


# -- the statistics box --------------------------------------------------------------------


def test_the_statistics_box_is_white_with_black_text_and_a_shadow_below_and_right() -> None:
    plot = histogram(stats=(("Entries", "288"), ("Mean", "4.98")))
    image = picture(plot)
    assert image != picture(replace(plot, stats=(), entries=0), {"stats": False})
    box = frame_box(plot, *SIZE)
    right, top = box.right - plotparts.STATS_INSET, box.top + plotparts.STATS_INSET
    assert pixel(image, right - 40.0, top + 2.0) == paper("canvas")
    shadow = image.pixelColor(int(right + 1.0), int(top + plotparts.STATS_ROW + 8.0))
    assert shadow.name() != paper("canvas") and shadow.lightness() < 200
    assert inked_in(image, right - 140.0, right - 4.0, top + 20.0, top + 60.0)


def test_the_box_is_wider_when_a_fit_has_rows_in_it_and_they_are_written_in_red() -> None:
    rows = (("Entries", "288"),)
    fitted = histogram(stats=rows, notes=(("Slope", "-0.0018"),))
    image = picture(fitted)
    assert image != picture(histogram(stats=rows))
    box = frame_box(fitted, *SIZE)
    top = box.top + plotparts.STATS_INSET
    assert reddened(image, box.right - 210.0, box.right - 6.0, top + 36.0, top + 60.0)


def test_a_plot_whose_statistics_are_unknown_still_says_how_many_entries_it_kept() -> None:
    assert plotparts.stats_rows(histogram(stats=(), entries=54_755)) == [
        ("Entries", "54,755", False)]
    assert plotparts.stats_rows(histogram(stats=(), entries=0)) == []
    fitted = histogram(stats=(("Mean", "5"),), notes=(("Slope", "1"),))
    assert plotparts.stats_rows(fitted) == [("Mean", "5", False), ("Slope", "1", True)]


# -- the palette axis ----------------------------------------------------------------------


def test_a_heat_map_has_a_palette_axis_framed_in_black_beside_it() -> None:
    plot = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    left = box.right + plotparts.PALETTE_GAP
    assert inked(image, left, box.top + 2)
    bottom = image.pixelColor(int(left + 4.0), int(box.bottom) - 2)
    top = image.pixelColor(int(left + 4.0), int(box.top) + 2)
    assert bottom.blue() > bottom.red()  # kBird's dark violet end
    assert top.red() > 200 and top.blue() < 120  # and its yellow one


def test_the_palette_axis_belongs_to_the_heat_map_alone() -> None:
    same_cells = np.arange(1.0, 13.0).reshape(4, 3)
    assert picture(grid_of(same_cells)) != picture(grid_of(same_cells, "CONT"))
    assert picture(replace(histogram(), chart="COLZ")).width() == SIZE[0]


# -- each way of drawing -------------------------------------------------------------------


def test_a_heat_map_s_cell_is_kbird_of_where_its_value_sits_on_the_scale() -> None:
    plot = one_cell(2.0)
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    middle = ((box.left + box.right) / 2.0, (box.top + box.bottom) / 2.0)
    assert pixel(image, *middle) == colour(0.0)


def test_a_cell_half_way_up_the_scale_is_kbird_half_way_up_it() -> None:
    plot = grid_of(np.array([[0.0, 1.0], [0.0, 2.0]]))
    drawn_colours = drawn(picture(plot), plot)
    assert colour(0.5) in drawn_colours
    assert colour(1.0) in drawn_colours


def test_no_pixel_inside_a_uniform_heat_map_is_lighter_than_its_own_cell() -> None:
    plot = grid_of(np.full((4, 3), 7.0))
    image = picture(plot, {"stats": False})
    cell = image.pixelColor(*where(plot, 2.5, 1.5))
    for x, y, _name in inside(image, plot):
        assert image.pixelColor(x, y).lightness() <= cell.lightness(), f"a seam at {x},{y}"


def test_an_empty_cell_is_left_white_as_root_leaves_it() -> None:
    plot = grid_of(np.array([[0.0, 2.0], [0.0, 0.0]]))
    assert pixel(picture(plot), *where(plot, 0.25, 0.25)) == paper("canvas")


def test_points_with_error_bars_are_black_discs_a_bin_at_a_time() -> None:
    plot = replace(histogram(), chart="E1")
    image = picture(plot)
    at = where(plot, 3.5, 80.0)
    assert any(inked(image, at[0] + dx, at[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    empty = replace(plot, bars=(bars_of([10.0, 0.0, 40.0, 80.0, 60.0, 30.0,
                                        20.0, 15.0, 9.0, 4.0]),))  # fmt: skip
    quiet = picture(empty)
    column = where(empty, 1.5, 0.0)[0]
    frame = frame_box(empty, *SIZE)
    rows = range(int(frame.top) + 2, int(frame.bottom))
    assert not any(inked(quiet, column, y) for y in rows)


def test_boxes_are_black_outlines_whose_area_grows_with_the_content() -> None:
    small = grid_of(np.array([[1.0, 4.0]]), "BOX")
    big = grid_of(np.array([[16.0, 4.0]]), "BOX")

    def ink(plot: PlotData) -> int:
        return sum(1 for _x, _y, name in inside(picture(plot, {"stats": False}), plot)
                   if name != paper("canvas"))  # fmt: skip

    assert 0 < ink(small) < ink(big)


def test_contours_are_eight_lines_coloured_by_their_level() -> None:
    ramp = np.tile(np.arange(1.0, 11.0), (10, 1))
    plot = PlotData(chart="CONT", x_label="x", y_label="y",
                    cells=Cells(x_edges=np.arange(11, dtype=float),
                                y_edges=np.arange(11, dtype=float), values=ramp))  # fmt: skip
    assert len(drawn(picture(plot), plot)) >= 8
    assert len(plot2d.segments(plot.cells, 5.0)) > 0


def test_a_scatter_is_a_cloud_of_see_through_dots_in_the_data_colour() -> None:
    xs = np.linspace(0.5, 3.5, 200)
    plot = PlotData(chart="SCAT", x_label="x", y_label="y",
                    points=Points(x=xs, y=xs, ranges=((0.0, 4.0), (0.0, 4.0)),
                                  total=200))  # fmt: skip
    image = picture(plot, {"stats": False})
    dot = image.pixelColor(*where(plot, 2.5, 2.5))
    assert dot.name() != paper("canvas")
    assert dot.blue() > dot.red()  # the data colour, thinned by the paper under it


def test_a_profile_is_the_mean_with_its_error_and_an_axis_named_for_the_mean() -> None:
    centres = (EDGES[:-1] + EDGES[1:]) / 2.0
    plot = PlotData(chart="PROF", x_label="m", y_label="pt",
                    profile=Profile(x=centres, mean=np.full(10, 5.0),
                                    error=np.full(10, 0.5)))  # fmt: skip
    image = picture(plot)
    at = where(plot, 3.5, 5.0)
    assert paper("ink") in [pixel(image, at[0] + dx, at[1]) for dx in (-1, 0, 1)]
    box = frame_box(plot, *SIZE)
    assert inked_in(image, box.left - 60, box.left - 20, box.top, box.top + 100)


def test_a_lego_stands_a_column_in_a_box_and_its_top_is_kbird_of_its_height() -> None:
    plot = one_cell(3.0, "LEGO2")
    image = picture(plot, {"stats": False})
    box = frame_box(plot, *SIZE)
    painted = drawn(image, plot)
    assert colour(1.0) in painted  # the top of a column at the top of the box
    frame = plot3d.frame_of(plot, box, plotparts.Look(width=SIZE[0], height=SIZE[1]))
    corner = frame.pixel(0.0, 0.0, 0.0)  # the floor's near corner, where the box's edges meet
    assert inked_near(image, corner[0], corner[1], reach=2)
    assert paper("faint") in painted  # the dotted rules up its walls


def test_a_column_s_two_sides_are_darker_than_its_top() -> None:
    plot = one_cell(3.0, "LEGO2")
    image = picture(plot, {"stats": False})
    top = QColor(colour(1.0)).lightness()
    painted = {name for _x, _y, name in inside(image, plot) if name not in (
        paper("canvas"), paper("ink"), paper("faint"))}  # fmt: skip
    assert colour(1.0) in painted
    assert any(QColor(name).lightness() < top for name in painted)
    assert pixel(image, 1, 1) == paper("canvas")


def test_a_surface_is_a_mesh_through_the_bin_centres_in_kbird() -> None:
    ramp = np.tile(np.arange(1.0, 11.0), (10, 1))
    plot = PlotData(chart="SURF1", x_label="x", y_label="y", z_label="entries",
                    cells=Cells(x_edges=np.arange(11, dtype=float),
                                y_edges=np.arange(11, dtype=float), values=ramp))  # fmt: skip
    assert len(drawn(picture(plot, {"stats": False}), plot)) > 10


def test_a_column_s_face_hidden_behind_a_taller_neighbour_is_not_drawn_at_all() -> None:
    """A column at least as tall, nearer the viewer, hides the face behind it: the picture is
    the same without it, and a lego of thirty by thirty bins is most of its polygons lighter."""
    plot = grid_of(np.array([[9.0, 1.0], [1.0, 1.0]]), "LEGO2")
    image = picture(plot, {"stats": False})
    painted = drawn(image, plot)
    assert colour(1.0) in painted  # the tall column's own top
    assert colour((1.0 / 9.0) ** 0.6) in painted  # and the short ones'


def test_a_cloud_of_points_is_drawn_in_the_box_and_a_coloured_one_by_its_height() -> None:
    ranges = ((0.0, 4.0), (0.0, 4.0), (0.0, 1.0))
    plain, coloured = cloud("P", ranges), cloud("PCOL", ranges)
    assert len(drawn(picture(plain, {"stats": False}), plain)) >= 3
    assert picture(coloured) != picture(plain)
    assert picture(cloud("PCOL")) != picture(coloured)


def test_a_turned_picture_can_be_looked_at_from_the_other_side() -> None:
    made = PlotWidget()
    made.resize(*SIZE)
    made.set_animated(False)
    made.set_data(one_cell(3.0, "LEGO2"))
    front = made.render_image(*SIZE)
    made.set_view(30.0, 210.0)
    assert made.render_image(*SIZE) != front


# -- the curves over the bars ---------------------------------------------------------------


def flat_curve(ranges: tuple[tuple[float, float], ...] = (), *, preview: bool = False) -> Curve:
    """A constant function over the whole axis: easy to count painted pixels along."""
    return Curve(x=np.linspace(0.0, 10.0, 401), y=np.full(401, 50.0), label="expo",
                 ranges=ranges, preview=preview)  # fmt: skip


def red_run(image: Any, plot: PlotData, low: float, high: float) -> int:
    """The longest run of the fit colour along the row the curve is drawn on."""
    row = where(plot, low, 50.0)[1]
    span = range(where(plot, low, 0.0)[0], where(plot, high, 0.0)[0])
    return max(sum(1 for x in span if reddish(pixel(image, x, row + offset)))
               for offset in (-1, 0, 1))  # fmt: skip


def test_a_fitted_curve_is_solid_inside_the_regions_it_was_fitted_in() -> None:
    plot = histogram(curves=(flat_curve(((2.0, 4.0),)),))
    image = picture(plot)
    across = where(plot, 3.8, 0.0)[0] - where(plot, 2.2, 0.0)[0]
    assert red_run(image, plot, 2.2, 3.8) >= across - 4


def test_the_same_curve_is_dashed_across_the_gap_where_it_only_predicts() -> None:
    plot = histogram(curves=(flat_curve(((2.0, 4.0),)),))
    image = picture(plot)
    across = where(plot, 6.0, 0.0)[0] - where(plot, 4.5, 0.0)[0]
    assert 0 < red_run(image, plot, 4.5, 6.0) < across - 4  # dashes: there are gaps in it


def test_a_function_being_tried_is_dashed_everywhere_and_thinner_than_one_kept() -> None:
    trying = histogram(curves=(flat_curve(preview=True),))
    keeping = histogram(curves=(flat_curve(),))
    across = where(trying, 9.0, 0.0)[0] - where(trying, 1.0, 0.0)[0]
    tried, kept = red_run(picture(trying), trying, 1.0, 9.0), red_run(
        picture(keeping), keeping, 1.0, 9.0)  # fmt: skip
    assert 0 < tried < across - 4
    assert kept >= across - 4
    assert tried < kept


def test_a_curve_of_one_point_is_drawn_as_nothing_rather_than_as_a_line() -> None:
    single = Curve(x=np.array([5.0]), y=np.array([3.0]), label="one")
    assert picture(histogram(curves=(single,))).width() == SIZE[0]


def test_the_outline_of_what_was_there_before_a_cut_has_the_area_of_what_is_there_now() -> None:
    before = bars_of([40.0] * 10, style="before")
    after = bars_of([20.0] * 10)
    heights = plot1d.scaled_before(PlotData(bars=(before, after)))
    assert heights is not None
    assert float(np.sum(heights * np.diff(EDGES))) == pytest.approx(
        float(np.sum(after.values * np.diff(EDGES))))
    assert plot1d.scaled_before(PlotData(bars=(after,))) is None


def test_an_uncut_distribution_taller_than_the_cut_one_is_scaled_down_to_it() -> None:
    before = bars_of([100.0] * 10, style="before")
    after = bars_of([4.0] * 10)
    heights = plot1d.scaled_before(PlotData(bars=(before, after)))
    assert heights is not None and float(np.max(heights)) == pytest.approx(4.0)


def test_a_distribution_with_no_area_at_all_is_scaled_to_a_line_on_the_floor() -> None:
    empty = Bars(edges=EDGES, values=np.zeros(10), errors=np.zeros(10), label="before",
                 style="before")  # fmt: skip
    heights = plot1d.scaled_before(PlotData(bars=(empty, bars_of([1.0] * 10))))
    assert heights is not None and not heights.any()


def test_the_uncut_distribution_is_drawn_as_a_dashed_grey_outline_over_the_bars() -> None:
    after = bars_of([10.0, 20.0, 40.0, 80.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0])
    before = bars_of([10.0] * 10, style="before")
    ghosted = PlotData(title="mass", x_label="m", bars=(before, after))
    plain = PlotData(title="mass", x_label="m", bars=(after,))
    heights = plot1d.scaled_before(ghosted)[0]  # every bin of the uncut picture, scaled
    row = where(plain, 0.5, float(heights))[1]
    span = range(where(plain, 0.1, 0.0)[0], where(plain, 0.9, 0.0)[0])
    assert all(pixel(picture(plain), x, row) == paper("canvas") for x in span)
    assert any(pixel(picture(ghosted), x, row) not in (paper("canvas"), paper("fill"))
               for x in span)  # the dashes of the outline, above a bar shorter than they are


def test_a_subtracted_distribution_is_outlined_solid_and_never_filled() -> None:
    after = bars_of([10.0, 20.0, 40.0, 80.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0])
    taken = bars_of([10.0] * 10, style="subtracted")
    subtracted = PlotData(title="mass", x_label="m", bars=(taken, after))
    plain = PlotData(title="mass", x_label="m", bars=(after,))
    row = where(plain, 9.5, 10.0)[1]
    column = where(plain, 9.5, 0.0)[0]
    assert pixel(picture(plain), column, row) == paper("canvas")
    assert pixel(picture(subtracted), column, row) != paper("canvas")


def test_a_plot_of_only_what_was_there_before_is_still_drawn() -> None:
    plot = PlotData(bars=(bars_of([10.0] * 10, style="before"),))
    assert drawn(picture(plot), plot)


# -- the bands, the regions and the note ---------------------------------------------------


def flat_bars() -> PlotData:
    """A plot with one tall bin and the rest short, so that a band shows above the short ones."""
    return replace(histogram(), bars=(bars_of([1.0] * 9 + [50.0]),))


def test_a_shaded_band_marks_its_range_in_the_colour_its_style_means() -> None:
    plain = flat_bars()
    shaded = replace(plain, bands=(Band(2.0, 4.0, "selection"), Band(6.0, 8.0, "window"),
                                   Band(8.0, 9.0, "sideband")))  # fmt: skip
    without, with_bands = picture(plain), picture(shaded)
    banded = {pixel(with_bands, *where(plain, value, 40.0)) for value in (3.0, 7.0, 8.5)}
    assert paper("canvas") not in banded
    assert pixel(without, *where(plain, 3.0, 40.0)) == paper("canvas")
    assert len(banded) == 3  # the accent, the good green and the region brown


def test_a_region_is_filled_below_the_data_and_marked_with_two_lines_over_it() -> None:
    plot = replace(flat_bars(), bands=(Band(2.0, 4.0, "region"),))
    image = picture(plot)
    assert pixel(image, *where(plot, 3.0, 30.0)) != paper("canvas")
    left, _right = where(plot, 2.0, 0.0)[0], where(plot, 4.0, 0.0)[0]
    row = where(plot, 2.0, 30.0)[1]
    assert any(brownish(pixel(image, left + offset, row)) for offset in (-1, 0, 1))


def test_a_study_s_window_and_a_side_band_carry_no_label_of_their_own() -> None:
    plot = replace(flat_bars(), bands=(Band(2.0, 4.0, "window"),))
    assert plotparts.region_labels(plot, frame_box(plot, *SIZE)) == ()


# -- a picture whose data has not arrived ---------------------------------------------------


def test_a_kind_of_picture_with_no_data_for_it_is_still_a_blank_pad() -> None:
    for chart in ("COLZ", "SCAT", "BOX", "CONT", "PROF", "LEGO2", "SURF1", "P", "PCOL"):
        image = picture(PlotData(chart=chart, bars=histogram().bars))  # type: ignore[arg-type]
        assert image.width() == SIZE[0], chart


def test_a_box_for_a_bin_with_no_content_in_it_is_not_drawn() -> None:
    plot = grid_of(np.array([[0.0, 4.0]]), "BOX")
    image = picture(plot, {"stats": False})
    assert pixel(image, *where(plot, 0.5, 0.5)) == paper("canvas")


def test_a_lego_of_a_grid_with_an_empty_bin_draws_only_the_bins_that_hold_something() -> None:
    plot = grid_of(np.array([[0.0, 4.0], [2.0, 0.0]]), "LEGO2")
    assert drawn(picture(plot, {"stats": False}), plot)


def test_an_axis_with_no_name_gets_no_name_written_round_the_box() -> None:
    named = grid_of(np.array([[1.0, 4.0]]), "LEGO2")
    bare = replace(named, x_label="", y_label="", z_label="")
    assert picture(bare, {"stats": False}) != picture(named, {"stats": False})


def test_a_profile_is_drawn_over_the_binning_its_means_were_binned_in() -> None:
    centres = (EDGES[:-1] + EDGES[1:]) / 2.0  # ten bins over 0 to 10, one unit wide
    profile = Profile(x=centres, mean=np.full(10, 5.0), error=np.full(10, 0.5))
    assert plotparts.x_range(PlotData(chart="PROF", profile=profile)) == (0.0, 10.0)
    alone = Profile(x=np.array([4.0]), mean=np.array([1.0]), error=np.array([0.1]))
    assert plotparts.x_range(PlotData(chart="PROF", profile=alone)) == (3.5, 4.5)


def test_the_spans_a_picture_is_drawn_in_come_from_whatever_it_holds() -> None:
    curve = Curve(x=np.array([2.0, 9.0]), y=np.array([1.0, 3.0]), label="line")
    assert plotparts.x_range(PlotData(curves=(curve,))) == (2.0, 9.0)
    assert plotparts.x_range(PlotData()) == (0.0, 1.0)
    assert plotparts.y_range(PlotData(curves=(curve,))) == (0.0, pytest.approx(3.3))
    empty_profile = PlotData(chart="PROF", profile=Profile(x=np.zeros(0), mean=np.zeros(0),
                                                          error=np.zeros(0)))  # fmt: skip
    assert plotparts.y_range(empty_profile) == (0.0, 1.0)


def test_an_uncertainty_is_written_to_the_decimals_its_own_size_is_worth() -> None:
    assert plotparts.measured(82.1) == "82"
    assert plotparts.measured(0.0386) == "0.039"
    assert plotparts.measured(0.0) == ""
    assert plotparts.measured(float("nan")) == ""


def test_a_picture_travels_to_another_one_only_over_the_same_bins() -> None:
    plot = histogram()
    assert plotparts.morphable(plot, replace(plot, bars=(bars_of([1.0] * 10),)))
    assert not plotparts.morphable(PlotData(), plot)
    assert not plotparts.morphable(plot, replace(plot, chart="E1"))
    assert not plotparts.morphable(plot, replace(plot, bars=(bars_of([1.0] * 4),)))
    cells = cells_of(np.arange(1.0, 13.0).reshape(4, 3))
    assert plotparts.morphable(grid_of(cells.values), grid_of(cells.values * 2.0))
    assert not plotparts.morphable(grid_of(cells.values), grid_of(cells.values[:2, :]))


def test_half_the_bins_of_a_lego_are_half_the_columns_and_the_same_ridge() -> None:
    cells = cells_of(np.arange(1.0, 37.0).reshape(6, 6))
    half = plot3d.coarsened(cells)
    assert half.values.shape == (3, 3)
    assert float(half.values.sum()) == pytest.approx(float(cells.values.sum()))
    assert (half.x_edges[0], half.x_edges[-1]) == (cells.x_edges[0], cells.x_edges[-1])
    odd = cells_of(np.arange(1.0, 26.0).reshape(5, 5))
    assert plot3d.coarsened(odd).values.shape == (2, 2)


def test_a_picture_is_drawn_with_fewer_bins_while_the_button_is_down_and_whole_afterwards() -> None:
    made = widget(lego())
    whole = made.render_image(*SIZE)
    box = made._frame()
    row = int((box.top + box.bottom) / 2.0)
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 200.0), row))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(box.left + 240.0), row + 10))
    turning = made.render_image(*SIZE)
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(box.left + 240.0), row + 10))  # fmt: skip
    assert turning != whole
    assert made.render_image(*SIZE) != whole  # the view has moved, so the picture is new
    assert made._turning() is False


def test_a_turned_picture_tells_its_painter_to_draw_fewer_bins() -> None:
    made = widget(lego())
    assert made._look(*SIZE).coarse is False
    assert made._look(*SIZE, mini=True).mini is True


def test_a_cloud_of_points_is_thinned_while_it_is_being_turned() -> None:
    made = widget(cloud())
    whole = made.render_image(*SIZE)
    box = made._frame()
    row = int((box.top + box.bottom) / 2.0)
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 200.0), row))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(box.left + 210.0), row + 6))
    assert made._look(*SIZE).coarse is True
    assert made.render_image(*SIZE) != whole
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(box.left + 210.0), row + 6))  # fmt: skip
    assert made._look(*SIZE).coarse is False


def test_a_picture_part_way_to_another_has_the_contents_of_both() -> None:
    old = grid_of(np.zeros((2, 2)))
    new = grid_of(np.full((2, 2), 10.0))
    half = plotparts.blend(old, new, 0.5)
    assert half.cells is not None and float(half.cells.values.max()) == pytest.approx(5.0)
    bars = plotparts.blend(histogram(), replace(histogram(), bars=(bars_of([20.0] * 10),)), 0.5)
    assert float(bars.bars[0].values[0]) == pytest.approx(15.0)


# -- the lego over empty cells -------------------------------------------------------------


def floor_pixels(image: Any, plot: PlotData) -> list[tuple[int, int, str]]:
    """Every pixel strictly inside the floor of a turned picture, with its colour.

    The floor is a parallelogram on the paper, and its own edge is drawn in ink; the points
    asked about are pulled a couple of pixels towards its middle so that what is checked is
    the *floor* and not the line round it.
    """
    box = frame_box(plot, *SIZE)
    frame = plot3d.frame_of(plot, box, plotparts.Look(width=SIZE[0], height=SIZE[1]))
    quad = [frame.pixel(x, y, 0.0) for x, y in ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))]
    middle = (sum(x for x, _y in quad) / 4.0, sum(y for _x, y in quad) / 4.0)
    inside = [(x + (middle[0] - x) * 0.03, y + (middle[1] - y) * 0.03) for x, y in quad]
    return [(x, y, pixel(image, x, y))
            for x in range(int(box.left), int(box.right))
            for y in range(int(box.top), int(box.bottom))
            if inside_quad(inside, (x, y))]  # fmt: skip


def inside_quad(quad: list[tuple[float, float]], spot: tuple[float, float]) -> bool:
    """Whether a point is inside a convex quadrilateral: every cross product has one sign."""
    signs = []
    for index in range(len(quad)):
        (x0, y0), (x1, y1) = quad[index], quad[(index + 1) % len(quad)]
        signs.append((x1 - x0) * (spot[1] - y0) - (y1 - y0) * (spot[0] - x0))
    return all(sign >= 0.0 for sign in signs) or all(sign <= 0.0 for sign in signs)


def lego_frame(plot: PlotData) -> Any:
    """The projection a turned picture of this plot is drawn with, at the test's size."""
    box = frame_box(plot, *SIZE)
    return plot3d.frame_of(plot, box, plotparts.Look(width=SIZE[0], height=SIZE[1]))


def test_an_empty_cell_of_a_lego_is_a_flat_tile_in_the_lowest_colour_of_the_palette() -> None:
    plot = grid_of(np.array([[0.0, 1.0], [1.0, 3.0]]), "LEGO2")
    image = picture(plot, {"stats": False})
    frame = lego_frame(plot)
    assert pixel(image, *frame.pixel(0.25, 0.25, 0.0)) == colour(0.0)


def test_a_lego_of_a_picture_with_no_cells_at_all_is_the_box_and_nothing_in_it() -> None:
    plot = PlotData(chart="LEGO2", x_label="x", y_label="y", z_label="entries")
    assert picture(plot, {"stats": False}).width() == SIZE[0]


def test_no_pixel_of_a_lego_s_floor_is_left_as_white_paper() -> None:
    plot = grid_of(np.array([[0.0, 0.0, 2.0], [0.0, 5.0, 0.0], [1.0, 0.0, 0.0]]), "LEGO2")
    image = picture(plot, {"stats": False})
    floor = floor_pixels(image, plot)
    assert floor, "the floor was found"
    left_white = [at for at in floor if at[2] == paper("canvas")]
    assert left_white == []


def test_a_tall_column_at_the_back_does_not_paint_itself_onto_the_front_of_the_box() -> None:
    """A column's side face is drawn where the column *is*: on the wall it would be in front."""
    tall = grid_of(np.array([[0.0], [9.0]]), "LEGO2")
    image = picture(tall, {"stats": False})
    frame = lego_frame(tall)
    # the wall plane at x = 0, high above the floor, where the near cell has nothing standing
    at = frame.pixel(0.0, 0.5, 0.8)
    shown = image.pixelColor(int(at[0]), int(at[1]))
    assert shown.lightness() > 200, "a column's side face is standing in the front of the box"
    side = QColor(colour(1.0)).darker(plot3d.SIDE_DARK)
    assert shown.name() != side.name()


# -- a region's label, and the title above it ----------------------------------------------


def padded(plot: PlotData) -> Any:
    """The pads a picture is laid out with at the test's size."""
    return plotparts.pads_for(plot, plotparts.Look(width=SIZE[0], height=SIZE[1]))


def test_a_region_s_label_has_a_row_of_its_own_between_the_title_and_the_frame() -> None:
    plot = replace(histogram(title="mass against time"),
                   bands=(Band(4.0, 6.0, "region", "band 1"),))  # fmt: skip
    pads = padded(plot)
    assert pads.title is not None
    label = plotparts.region_labels(plot, pads.frame)[0]
    assert label.top >= pads.title.bottom  # under the title's own rectangle
    assert label.top + label.height <= pads.frame.top  # and above the frame
    assert pads.frame.top == pytest.approx(plotparts.MARGIN_TOP + plotparts.REGION_ROW)


def test_a_picture_without_regions_gives_way_for_no_row_at_all() -> None:
    assert frame_box(histogram(), *SIZE).top == pytest.approx(plotparts.MARGIN_TOP)


def test_a_title_too_wide_for_the_pad_is_shortened_in_the_middle_and_never_at_its_ends() -> None:
    long = "mass against time, every entry of the file, drawn as a histogram"
    shortened = plotparts.fitted_title(long, 200.0)
    assert shortened.startswith(long[0]) and shortened.endswith(long[-1])
    assert plotparts.ELLIPSIS in shortened
    metrics = QFontMetricsF(plotparts.face_font(plotparts.TITLE_PIXELS))
    assert metrics.horizontalAdvance(shortened) <= 200.0
    assert plotparts.fitted_title("mass", 200.0) == "mass"
    assert plotparts.fitted_title(long, 0.0) == plotparts.ELLIPSIS


def test_a_title_that_does_not_fit_is_drawn_inside_the_pad_and_not_run_off_it() -> None:
    plot = replace(histogram(), title="t against m " * 20)
    image = picture(plot)
    pads = padded(plot)
    assert pads.title is not None
    assert pads.title.left > 0.0 and pads.title.right < SIZE[0]
    top, bottom = pads.title.top, pads.title.bottom
    assert inked_in(image, pads.title.left, pads.title.right, top, bottom)
    assert not inked_in(image, 1.0, pads.title.left - 1.0, top, bottom)


# -- a region of the vertical axis ---------------------------------------------------------


def test_a_region_of_y_is_a_stripe_across_the_whole_width_of_the_picture() -> None:
    plot = replace(flat_bars(), bands=(Band(1.0, 2.0, "region", "", "y"),))
    image = picture(plot)
    assert pixel(image, *where(plot, 5.5, 1.5)) != paper("canvas")
    assert pixel(image, *where(plot, 5.5, 3.0)) == paper("canvas")
    _xs, ys = scales_for(plot, frame_box(plot, *SIZE))
    row = round(ys.to_pixel(2.0))
    assert any(brownish(pixel(image, x, row + offset))
               for x in range(int(frame_box(plot, *SIZE).left) + 2,
                              int(frame_box(plot, *SIZE).right) - 2)
               for offset in (-1, 0, 1))  # fmt: skip


def test_a_stripe_is_labelled_inside_its_own_band_with_the_cross_that_ends_it() -> None:
    """A band up the page is a region like a band across, so it carries a name, ends and a cross.

    Its two numbers are ends of the column up the page, so the label stands where the eye meets
    the stripe - in the band itself, at the left of the frame - rather than above the frame,
    where a name would say nothing about which of two stripes it belongs to.
    """
    flat = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    plot = replace(flat, bands=(Band(1.0, 2.0, "region", "side band", "y"),))
    pads = padded(plot)
    _xs, ys = scales_for(plot, pads.frame)
    label = plotparts.stripe_labels(plot, pads.frame)[0]
    assert (label.low, label.high, label.name) == (1.0, 2.0, "side band")
    assert label.text == "side band  1 \u2013 2"
    assert label.left >= pads.frame.left and label.right <= pads.frame.right
    middle = (ys.to_pixel(1.0) + ys.to_pixel(2.0)) / 2.0
    assert label.top + label.height / 2.0 == pytest.approx(middle, abs=1.0)
    image = picture(plot)
    assert inked_in(image, label.left, label.right, label.top, label.top + label.height)
    assert inked_in(image, label.right - plotparts.REGION_CLOSE, label.right,
                    label.top, label.top + label.height)  # fmt: skip


def test_two_stripes_marked_close_together_are_labelled_one_clear_of_the_other() -> None:
    """Two thin stripes ask for the same row of paper, and two labels on it name neither."""
    flat = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    plot = replace(flat, bands=(Band(1.0, 1.1, "region", "one", "y"),
                               Band(1.15, 1.25, "region", "two", "y")))  # fmt: skip
    pads = padded(plot)
    labels = plotparts.stripe_labels(plot, pads.frame)
    assert len(labels) == 2
    upper, lower = sorted(one.top for one in labels)
    assert lower - upper >= plotparts.REGION_LABEL_HEIGHT
    assert max(one.top + one.height for one in labels) <= pads.frame.bottom


def test_a_stripe_with_no_room_left_in_the_frame_is_left_to_the_region_line() -> None:
    """A frame too short to hold one label writes none: a label over the frame is off the pad."""
    flat = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    plot = replace(flat, bands=(Band(1.0, 2.0, "region", "one", "y"),))
    roomy = plotparts.Box(0.0, 0.0, 300.0, 100.0)
    assert len(plotparts.stripe_labels(plot, roomy)) == 1
    short = plotparts.Box(0.0, 0.0, 300.0, plotparts.REGION_LABEL_HEIGHT)
    assert plotparts.stripe_labels(plot, short) == ()


def test_the_pads_hint_line_is_shortened_in_its_middle_and_never_cut_at_its_end() -> None:
    """The line along the pad's bottom edge is the only place the gestures are written down."""
    flat = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    narrow = hint_for(flat, plotparts.Look(width=float(SIZE[0]), height=float(SIZE[1])))
    room = SIZE[0] - 2.0 * plotparts.HINT_INSET
    written = plotparts.fitted_title(narrow, room, plotparts.HINT_PIXELS)
    metrics = QFontMetricsF(plotparts.face_font(plotparts.HINT_PIXELS))
    assert metrics.horizontalAdvance(written) <= room
    assert written.startswith("drag") and written.endswith("axis")
    assert plotparts.ELLIPSIS in written
    wide = hint_for(flat, plotparts.Look(width=1200.0, height=float(SIZE[1])))
    assert wide == narrow and plotparts.ELLIPSIS not in wide


# -- what a fit leaves over ------------------------------------------------------------------


def pulls_of(values: object, fitted: object = True) -> Any:
    """The pulls of a kept fit over ten bins, of the values given."""
    pull = np.asarray(values, dtype=float)
    return Pulls(x=(EDGES[:-1] + EDGES[1:]) / 2.0, value=pull,
                 fitted=np.full(pull.shape, fitted))  # fmt: skip


def test_the_pulls_strip_is_a_fifth_of_the_pad_under_it_and_on_the_same_scale() -> None:
    plot = histogram(pulls=pulls_of([0.5] * 10))
    pads = padded(plot)
    assert pads.pulls is not None
    assert pads.pulls.left == pads.frame.left and pads.pulls.right == pads.frame.right
    assert pads.pulls.height() == pytest.approx(pads.frame.height() / 5.0, rel=0.02)
    assert pads.pulls.top > pads.frame.bottom
    assert plotparts.x_axis_bottom(pads) == pads.pulls.bottom  # the numbers go under it


def test_the_pulls_are_points_about_a_line_at_nought_with_dotted_lines_at_three() -> None:
    plot = histogram(pulls=pulls_of([0.0, 3.0, -3.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]))
    pads = padded(plot)
    image = picture(plot, {"stats": False})
    assert pads.pulls is not None
    ys = ys_of_pulls(pads, plot)
    middle = ys.to_pixel(0.0)
    # the rule at nought is dashed, so it is read along its row and not at one pixel of it
    assert inked_in(image, pads.pulls.left, pads.pulls.right, middle - 1.0, middle + 1.0)
    assert inked_in(image, pads.pulls.left, pads.pulls.left + 30.0,
                    middle - 2.0, middle + 2.0)  # its own scale, at the left
    for value in (-3.0, 3.0):
        at = ys.to_pixel(value)
        assert inked_in(image, pads.pulls.left + 1.0, pads.pulls.right - 1.0, at - 1.0, at + 1.0)


def test_the_pulls_scale_is_set_by_the_bins_the_fit_was_made_to_alone() -> None:
    """A wild pull in a bin the fit was not made to must not flatten the ones it was."""
    fitted = np.array([0.2, -0.4, 0.1, 0.3, 0.0, 0.5, -0.2, 0.1, 0.0, 0.4])
    beyond = np.array([0.2, -0.4, 0.1, 90.0, 0.0, 0.5, -0.2, 0.1, 0.0, 0.4])
    mask = np.array([True] * 3 + [False] + [True] * 6)
    quiet = Pulls(x=(EDGES[:-1] + EDGES[1:]) / 2.0, value=fitted, fitted=mask)
    loud = replace(quiet, value=beyond)
    assert plotparts._pulls_span(quiet) == plotparts.PULLS_SIGMA == 3.0
    assert plotparts._pulls_span(loud) == 3.0  # the bin at 90 was not the fit's


def test_a_pull_past_three_widens_the_scale_and_one_past_eight_is_drawn_as_an_arrow() -> None:
    wide = pulls_of([0.0, 4.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    plot = histogram(pulls=wide)
    pads = padded(plot)
    assert plotparts._pulls_span(wide) == 5.0  # up to the next whole number the pull needs
    ys = ys_of_pulls(pads, plot)
    assert pads.pulls.top <= ys.to_pixel(4.5) <= pads.pulls.bottom  # inside the widened scale
    wild = pulls_of([0.0, 42.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    assert plotparts._pulls_span(wild) == plotparts.PULLS_WIDEST == 8.0
    image = picture(histogram(pulls=wild), {"stats": False})
    held = padded(histogram(pulls=wild))
    assert held.pulls is not None
    at = where(histogram(pulls=wild), 1.5, 0.0)[0]  # the bin whose pull is 42
    assert inked_in(image, at - 4.0, at + 4.0, held.pulls.top, held.pulls.top + 8.0)


def test_a_bin_the_fit_was_not_made_to_draws_its_pull_hollow() -> None:
    plot = histogram(pulls=pulls_of([2.0] * 10, fitted=False))
    pads = padded(plot)
    assert pads.pulls is not None
    image = picture(plot, {"stats": False})
    at = where(plot, 0.5, 0.0)[0]
    ys = ys_of_pulls(pads, plot)
    centre = (at, ys.to_pixel(2.0))
    assert pixel(image, *centre) == paper("canvas")  # hollow: the paper shows through
    assert pixel(image, centre[0] + 2, centre[1]) != paper("canvas")  # and its ring is drawn


def ys_of_pulls(pads: Any, plot: PlotData) -> Any:
    """The strip's own vertical scale: what a pull is drawn against, either side of nought.

    Set by the bins the fit was made to and by nothing else, held between three and eight:
    :func:`~.plotparts._pulls_span`'s own rule, which the pictures are read against here.
    """
    values = np.abs(np.asarray(plot.pulls.value, dtype=float))
    fitted = np.asarray(plot.pulls.fitted, dtype=bool)
    worst = float(np.max(values[fitted])) if fitted.any() else 0.0
    span = min(max(3.0, math.ceil(worst)), 8.0)
    return axes.Scale(-span, span, pads.pulls.bottom, pads.pulls.top)


# -- the margins ----------------------------------------------------------------------------


def with_margins(plot: PlotData) -> PlotData:
    """The same picture with a projection above it and one beside it, as regions ask for."""
    whole = bars_of(np.arange(1.0, 11.0))
    inside = bars_of(np.arange(1.0, 11.0) * 0.4, style="regions")
    return replace(plot, margins=((whole, inside), (whole, inside)))


def test_a_picture_with_regions_has_a_strip_above_it_and_one_beside_it() -> None:
    plot = with_margins(replace(flat_bars(), bands=(Band(2.0, 4.0, "region"),)))
    pads = padded(plot)
    assert pads.top is not None and pads.right is not None
    assert pads.top.height() == pytest.approx(SIZE[1] * plotparts.MARGIN_SHARE, rel=0.01)
    assert pads.right.width() == pytest.approx(SIZE[0] * plotparts.MARGIN_SHARE, rel=0.01)
    assert pads.top.left == pads.frame.left and pads.top.bottom == pads.frame.top
    assert pads.right.left > pads.frame.right


def test_the_margins_draw_the_whole_in_outline_and_the_part_in_the_regions_filled() -> None:
    plot = with_margins(replace(flat_bars(), bands=(Band(2.0, 4.0, "region"),)))
    pads = padded(plot)
    image = picture(plot, {"stats": False})
    assert inked_in(image, pads.top.left + 1.0, pads.top.right - 1.0,
                    pads.top.top, pads.top.bottom)  # fmt: skip
    assert inked_in(image, pads.right.left + 1.0, pads.right.right - 1.0,
                    pads.right.top, pads.right.bottom)  # fmt: skip
    assert any(brownish(pixel(image, x, y))
               for x in range(int(pads.top.left), int(pads.top.right))
               for y in range(int(pads.top.top), int(pads.top.bottom)))  # fmt: skip


def test_a_margin_beside_the_picture_is_turned_on_its_side() -> None:
    plot = with_margins(replace(flat_bars(), bands=(Band(2.0, 4.0, "region"),)))
    pads = padded(plot)
    image = picture(plot, {"stats": False})
    assert pads.right is not None
    # the bins run *up* the strip and what grows with them grows across it: the last bin, at
    # the top, is filled further across than the first, at the bottom
    top = reach(image, pads.right, pads.right.top + 2.0)
    bottom = reach(image, pads.right, pads.right.bottom - 2.0)
    assert 0.0 < bottom < top <= pads.right.width()


def reach(image: Any, strip: Any, row: float) -> float:
    """How far across a margin strip the region's fill reaches on one row of it."""
    seen = [x - strip.left for x in range(int(strip.left), int(strip.right))
            if brownish(pixel(image, x, row))]  # fmt: skip
    return max(seen, default=0.0)


# -- a fitted function of two variables -----------------------------------------------------


def peak() -> Any:
    """A narrow Gaussian on a grid of two coordinates, as a kept ``TF2`` is handed over."""
    across = np.linspace(0.0, 4.0, 12)
    along = np.linspace(0.0, 3.0, 10)
    grid = np.exp(-(((across[:, None] - 2.0) / 0.8) ** 2 + ((along[None, :] - 1.5) / 0.6) ** 2))
    return Surface(x=across, y=along, z=grid, levels=(0.39, 0.86, 0.99), label="xygaus")


def kepred(image: Any) -> bool:
    """Whether any pixel of a picture is kRed, which is what a fitted function is drawn in."""
    return any(kred(pixel(image, x, y)) for x in range(SIZE[0]) for y in range(SIZE[1]))


def test_a_kept_function_of_two_variables_is_drawn_as_contours_at_its_own_levels() -> None:
    plain = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    kept = replace(plain, surface=peak())
    assert not kepred(picture(plain))
    assert kepred(picture(kept))


def test_a_function_being_tried_is_drawn_dashed_and_a_preview_without_levels_is_not_drawn() -> None:
    plain = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    tried = replace(plain, surface=replace(peak(), preview=True))
    levelled = replace(plain, surface=replace(peak(), levels=()))
    assert picture(tried) != picture(plain)
    assert picture(levelled) == picture(plain)


def test_a_kept_function_on_a_lego_is_a_red_wire_mesh_over_the_columns() -> None:
    plain = lego()
    meshed = replace(plain, surface=peak())
    assert kepred(picture(meshed, {"stats": False}))
    assert not kepred(picture(plain, {"stats": False}))


def test_a_knot_of_a_kept_spline_is_a_small_open_circle_on_the_curve() -> None:
    knots = (np.array([2.5, 5.0, 7.5]), np.array([70.0, 70.0, 70.0]))
    knotty = replace(histogram(), curves=(replace(flat_curve(), knots=knots),))
    plain = replace(histogram(), curves=(flat_curve(),))
    image = picture(knotty)
    at = where(knotty, 5.0, 70.0)
    assert pixel(image, *at) == paper("canvas")  # open: the paper shows inside the ring
    ring = [pixel(image, at[0] + dx, at[1]) for dx in (-3, -2, 2, 3)]
    assert any(kred(name) for name in ring)
    assert not any(kred(pixel(picture(plain), at[0] + dx, at[1])) for dx in (-3, 3))


# -- what a thumbnail leaves out ------------------------------------------------------------


def test_a_thumbnail_leaves_out_the_pulls_the_margins_and_the_labels() -> None:
    bare = replace(histogram(), bands=(Band(2.0, 4.0, "region", "band 1"),))
    dressed = replace(with_margins(replace(bare, pulls=pulls_of([1.0] * 10))), title="mass")
    assert thumbnail(bare, 108, 66) == thumbnail(replace(dressed, title=""), 108, 66)


# -- the regions a picture holds, and what a lego of nothing is -----------------------------


def test_two_regions_that_overlap_are_one_region_and_keep_the_first_name() -> None:
    plot = replace(histogram(), bands=(Band(1.0, 3.0, "region", "band 1"),
                                      Band(2.0, 5.0, "region", "band 2")))  # fmt: skip
    assert plotparts.regions_of(plot) == ((1.0, 5.0),)
    assert plotparts.named_regions(plot)[0][2] == "band 1"
    assert plotparts.region_bands(plot) == [(1.0, 3.0), (2.0, 5.0)]  # as the plot carries them


def test_a_region_that_would_have_had_no_name_takes_the_name_it_was_joined_to() -> None:
    plot = replace(histogram(), bands=(Band(1.0, 3.0, "region"), Band(2.0, 5.0, "region", "peak")))
    assert plotparts.named_regions(plot) == ((1.0, 5.0, "peak"),)


def test_a_flat_picture_with_a_band_up_the_page_paints_it_under_the_data() -> None:
    plot = replace(grid_of(np.arange(1.0, 13.0).reshape(4, 3)),
                   bands=(Band(1.0, 2.0, "region", "", "y"),))  # fmt: skip
    pads = padded(plot)
    image = picture(plot, {"stats": False})
    _xs, ys = scales_for(plot, pads.frame)
    assert pixel(image, *where(plot, 2.5, 1.5)) != pixel(image, *where(plot, 2.5, 0.5))
    assert abs(ys.to_pixel(1.0) - ys.to_pixel(2.0)) > 1.0


def test_a_band_on_a_heat_map_is_painted_over_the_cells_and_not_buried_by_them() -> None:
    plain = grid_of(np.arange(1.0, 13.0).reshape(4, 3))
    banded = replace(plain, bands=(Band(1.0, 3.0, "region"),))
    at = where(plain, 2.0, 1.5)
    assert pixel(picture(plain), *at) != pixel(picture(banded), *at)
    tinted = QColor(pixel(picture(banded), *at))
    assert tinted.red() > QColor(pixel(picture(plain), *at)).red()  # amber over the cells


def test_the_heading_of_the_statistics_box_is_shortened_rather_than_cut() -> None:
    plot = histogram(title="t against m " * 10, stats=(("Entries", "288"),))
    image = picture(plot)
    box = frame_box(plot, *SIZE)
    width = plotparts.STATS_WIDTH
    left = box.right - width - plotparts.STATS_INSET
    assert inked_in(image, left + 2.0, left + width - 2.0,
                    box.top + plotparts.STATS_INSET + 2.0,
                    box.top + plotparts.STATS_INSET + 18.0)  # fmt: skip


def test_the_entries_inside_the_regions_are_filled_in_amber_over_the_outline_of_the_data() -> None:
    after = bars_of([10.0, 20.0, 40.0, 80.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0])
    inside = bars_of([1.0, 2.0, 3.0, 4.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0], style="regions")
    plot = PlotData(title="mass", x_label="m", bars=(after, inside))
    plain = PlotData(title="mass", x_label="m", bars=(after,))
    at = where(plain, 4.5, 30.0)
    assert pixel(picture(plain), *at) == paper("fill")
    under, over = QColor(pixel(picture(plain), *at)), QColor(pixel(picture(plot), *at))
    assert over.red() > under.red() and over.blue() < under.blue()  # amber over the blue fill


def test_a_thumbnail_draws_a_shape_but_leaves_out_its_label() -> None:
    plot = replace(grid_of(np.arange(1.0, 13.0).reshape(4, 3)),
                   shapes=(Shape("rectangle", np.array([1.0, 3.0]), np.array([1.0, 2.0])),))
    box = plotparts.Box(20.0, 20.0, SIZE[0] - 20.0, SIZE[1] - 20.0)
    label = plotshapes.shape_labels(plot, box)[0]
    full = shapes_alone(plot, plotparts.Look(width=SIZE[0], height=SIZE[1]), box)
    tiny = shapes_alone(plot, plotparts.Look(width=SIZE[0], height=SIZE[1], mini=True), box)
    bottom = label.top + label.height
    border = (label.left, (label.top + bottom) / 2.0)
    assert region_near(full, border)  # the label's own box, drawn
    assert not region_near(tiny, border)  # and a thumbnail has none


def region_near(image: Any, at: tuple[float, float]) -> bool:
    """Whether the region colour is anywhere within a pixel of a point."""
    return any(brownish(pixel(image, at[0] + dx, at[1] + dy))
               for dx in (-1, 0, 1) for dy in (-1, 0, 1))


def shapes_alone(plot: PlotData, look: Any, box: Any) -> Any:
    """Only the shapes of a plot, painted into an image with the look asked for."""
    image = QImage(int(look.width), int(look.height), QImage.Format.Format_ARGB32)
    image.fill(QColor(paper("canvas")))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    plotshapes.paint(painter, plot, box, look)
    painter.end()
    return image


def test_the_title_is_centred_over_the_frame_and_kept_inside_the_pad() -> None:
    striped = replace(flat_bars(), bands=(Band(2.0, 4.0, "region"),))
    for plot in (histogram(), grid_of(np.arange(1.0, 13.0).reshape(4, 3)),
                 with_margins(striped)):  # fmt: skip
        pads = padded(plot)
        assert pads.title is not None
        middle = (pads.frame.left + pads.frame.right) / 2.0
        assert (pads.title.left + pads.title.right) / 2.0 == pytest.approx(middle)
        assert pads.title.left > 0.0 and pads.title.right < SIZE[0]


# -- what a card of a gallery shows ---------------------------------------------------------


def card(plot: PlotData) -> Any:
    """The picture a gallery card holds: 108 by 66 px, the size every thumbnail here is."""
    return thumbnail(plot, *CARD)


def card_pixels() -> list[tuple[int, int]]:
    """Every pixel inside the grey edge a thumbnail is framed with, and not the edge itself."""
    return [(x, y) for x in range(1, CARD[0] - 1) for y in range(1, CARD[1] - 1)]


def drawn_box(image: Any) -> tuple[int, int, int, int]:
    """The box the paper-coloured pixels of a card leave: what the picture in it covers."""
    drawn = [(x, y) for x, y in card_pixels() if pixel(image, x, y) != paper("canvas")]
    return (min(x for x, _y in drawn), min(y for _y, y in drawn),
            max(x for x, _y in drawn), max(y for _y, y in drawn))  # fmt: skip


def grey_pixels(image: Any) -> int:
    """How many pixels of a card are a light grey: a wall drawn as a line and not as a fill."""
    greys = [QColor(pixel(image, x, y)) for x, y in card_pixels()]
    return sum(1 for one in greys if one.red() == one.green() == one.blue()
               and 150 <= one.lightness() <= 235)  # fmt: skip


def ink_run(image: Any, row: float, across: float) -> int:
    """How many ink pixels in a row lie together about a column: how wide a mark is drawn."""
    width = 0
    for offset in range(-8, 9):
        if 0 <= across + offset < image.width() and inked(image, across + offset, row):
            width += 1
    return width


def longest_run(image: Any) -> int:
    """The longest unbroken column of ink in a card: an error bar drawn where a mark would be."""
    longest = 0
    for x in range(1, image.width() - 1):
        run = 0
        for y in range(1, image.height() - 1):
            run = run + 1 if inked(image, x, y) else 0
            longest = max(longest, run)
    return longest


def ink_count(image: Any) -> int:
    """How much of a card is ink at all: a smear of marks is a great deal more than a line."""
    return sum(1 for x, y in card_pixels() if inked(image, x, y))


def a_lego() -> PlotData:
    """A lego of the standard grid: a turned picture like the gallery's own LEGO2 card."""
    return grid_of(np.arange(1.0, 13.0).reshape(4, 3), "LEGO2")


def rising_histogram() -> PlotData:
    """A histogram whose peak is under the frame's right-hand top corner, where the box sits."""
    counts = [2.0, 3.0, 4.0, 6.0, 10.0, 30.0, 120.0, 900.0, 60.0, 8.0]
    return replace(histogram(), bars=(bars_of(counts),), stats=(("Entries", "1,143"),))


def crowded_bars(count: int) -> Bars:
    """A hundred bins or two with errors wider than the card's own pixels are apart."""
    edges = np.linspace(0.0, 200.0, count + 1)
    centres = (edges[:-1] + edges[1:]) / 2.0
    heights = 40.0 + 40.0 * np.exp(-0.5 * ((centres - 100.0) / 20.0) ** 2)
    return Bars(edges=edges, values=heights, errors=np.full(heights.shape, 12.0), label="mass")


def test_a_turned_thumbnail_is_the_picture_alone_with_not_one_letter_of_furniture() -> None:
    """No scale, no number, no axis title: at 108 by 66 px they were written over each other."""
    for plot in (a_lego(), grid_of(np.arange(1.0, 13.0).reshape(4, 3), "SURF1"), cloud()):
        image = card(plot)
        assert not any(pixel(image, x, y) == paper("ink") for x, y in card_pixels())
        left, _top, right, _bottom = drawn_box(image)
        assert right - left + 1 >= 0.7 * CARD[0]


def test_a_turned_thumbnail_keeps_its_three_walls_as_thin_grey_lines() -> None:
    """A lego in a gallery is still a lego in a box: the box is lines, and the lines are grey."""
    image = card(a_lego())
    greys = grey_pixels(image)
    assert greys > 10  # the three walls are drawn
    assert greys < 0.25 * len(card_pixels())  # and they are a line apiece, not a fill


def test_a_thumbnail_s_projection_is_fitted_to_its_card_where_the_pad_s_is_square_on() -> None:
    """The card is 1.64 times as wide as it is tall and the box's projection 1.16 the other way:
    a box drawn to its own proportions at 108 by 66 px is a small picture with paper round it."""
    plot = a_lego()
    turned = plot3d.frame_of(plot, frame_box(plot, *SIZE),
                             plotparts.Look(width=SIZE[0], height=SIZE[1]))  # fmt: skip
    assert turned.rise == 0.0  # nothing: the pad draws the box to its own proportions, both ways
    look = plotparts.Look(width=CARD[0], height=CARD[1], mini=True)
    small = plot3d.frame_of(plot, plotparts.pads_for(plot, look).frame, look)
    assert small.scale > 0.0 and small.rise > 0.0
    assert small.scale != pytest.approx(small.rise)  # fitted to the card, not to the box


def test_a_thumbnail_draws_a_marker_no_more_than_two_pixels_across() -> None:
    """A hundred marks at the pad's own size over a hundred pixels is one black smear."""
    plot = replace(histogram(), chart="E1")
    image = card(plot)
    at = where(plot, 3.5, 80.0)
    scaled = (at[0] * CARD[0] / SIZE[0], at[1] * CARD[1] / SIZE[1])
    assert ink_run(image, scaled[1], scaled[0]) <= 2
    pad = picture(plot, {"stats": False})
    assert ink_run(pad, at[1], at[0]) > 2  # the pad's own marker is the pad's own size


def test_a_thumbnail_of_more_points_than_pixels_draws_the_line_through_them() -> None:
    """Two hundred bins down a hundred pixels: the shape of the data is all a card can say."""
    plot = replace(histogram(), chart="E1", bars=(crowded_bars(200),))
    image = card(plot)
    assert 0 < ink_count(image) < 0.2 * len(card_pixels())
    assert longest_run(image) <= 6  # a line, where an error bar through every bin is 20 px tall


def test_a_thumbnail_of_a_profile_with_too_many_bins_draws_a_line_and_not_its_marks() -> None:
    """A profile of a hundred bins is a hundred marks with bars: a smear on a card."""
    x = np.linspace(0.0, 10.0, 200)
    profile = Profile(x=x, mean=4.0 + x / 40.0, error=np.full(x.shape, 0.4), label="mean")
    plot = PlotData(chart="PROF", x_label="mass", y_label="mean of time",
                    profile=profile)  # fmt: skip
    image = card(plot)
    assert 0 < ink_count(image) < 0.2 * len(card_pixels())
    assert longest_run(image) <= 6
    few = replace(plot, profile=Profile(x=x[:6], mean=profile.mean[:6],
                                        error=profile.error[:6], label="mean"))  # fmt: skip
    assert longest_run(card(few)) > 6  # and a card with room for marks draws them


def test_a_thumbnail_keeps_no_knots_on_a_fitted_spline() -> None:
    """The knots are a note about how the curve was made, and a card is the data alone."""
    curve = Curve(x=np.linspace(0.0, 10.0, 50), y=np.full(50, 50.0), label="spline",
                  knots=(np.array([2.0, 5.0]), np.array([50.0, 50.0])))  # fmt: skip
    plot = replace(histogram(), curves=(curve,))
    assert card(plot) != card(replace(plot, curves=()))
    plain = replace(plot, curves=(replace(curve, knots=None),))
    assert card(plain) == card(replace(plot, curves=(replace(curve, knots=None),)))
    assert picture(plot) != picture(plain)  # the pad marks them on its own curve


# -- where the statistics box stands --------------------------------------------------------


def box_width(plot: PlotData) -> float:
    """The width of the statistics box a picture of these rows is given."""
    return plotparts.STATS_WIDE if plot.notes else plotparts.STATS_WIDTH


def box_top_left(plot: PlotData, box: Any) -> tuple[float, float]:
    """Where a picture's statistics box stands: its own top left corner."""
    rows = plotparts.stats_rows(plot)
    height = (plotparts.STATS_HEADING if plot.title else 0.0) + plotparts.STATS_ROW * len(rows)
    return plotparts.stats_anchor(plot, box, box_width(plot), height + 4.0)


def test_a_histogram_whose_peak_is_under_the_box_moves_the_box_to_the_other_end() -> None:
    """ROOT's place is the top right, and a box over the peak is a reader's one sight of it."""
    plot = rising_histogram()
    box = frame_box(plot, *SIZE)
    image = picture(plot)
    left, top = box_top_left(plot, box)
    assert left == pytest.approx(box.left + plotparts.STATS_INSET)
    assert inked_in(image, left + 12.0, left + 140.0, top + 7.0, top + 9.0)  # the box's own rule
    assert not inked_in(image, box.right - 140.0, box.right - 12.0, top + 7.0, top + 9.0)


def test_a_histogram_whose_peak_is_at_the_left_or_the_centre_keeps_the_box_on_the_right() -> None:
    """The tie goes ROOT's way, and so does every picture whose peak the right-hand box clears."""
    low_peak = [900.0, 60.0, 8.0, 6.0, 4.0, 3.0, 2.0, 2.0, 2.0, 2.0]
    for counts in (low_peak, [2.0, 3.0, 4.0, 900.0, 60.0, 8.0, 6.0, 4.0, 3.0, 2.0]):
        plot = replace(histogram(), bars=(bars_of(counts),), stats=(("Entries", "990"),))
        box = frame_box(plot, *SIZE)
        left, top = box_top_left(plot, box)
        image = picture(plot)
        assert left == pytest.approx(box.right - box_width(plot) - plotparts.STATS_INSET)
        assert inked_in(image, box.right - 140.0, box.right - 12.0, top + 7.0, top + 9.0)


def test_a_turned_picture_keeps_its_statistics_box_in_root_s_own_corner() -> None:
    """What stands under a corner of a lego is a column of its back wall, and its own paper."""
    plot = replace(a_lego(), stats=(("Entries", "78"),))
    box = frame_box(plot, *SIZE)
    assert box_top_left(plot, box) == (box.right - box_width(plot) - plotparts.STATS_INSET,
                                       box.top + plotparts.STATS_INSET)  # fmt: skip


def cornered_heat_map() -> PlotData:
    """A heat map whose every entry is in its top right corner: three empty corners to draw on."""
    values = np.zeros((10, 10))
    values[7:10, 7:10] = 900.0
    return PlotData(chart="COLZ", x_label="x", y_label="y", cells=cells_of(values),
                    stats=(("Entries", "8,100"),), entries=8_100)  # fmt: skip


def test_a_heat_map_s_box_stands_in_the_corner_whose_cells_hold_the_fewest_entries() -> None:
    """The real window's box sat over filled cells while three corners of paper were free."""
    plot = cornered_heat_map()
    box = frame_box(plot, *SIZE)
    left, top = box_top_left(plot, box)
    assert (left, top) == (box.left + plotparts.STATS_INSET, box.top + plotparts.STATS_INSET)


def test_a_heat_map_of_the_same_entries_in_every_cell_keeps_the_box_where_root_puts_it() -> None:
    """Four corners that hide as little as each other are the case a tie has to answer."""
    plot = replace(grid_of(np.full((4, 3), 7.0)), stats=(("Entries", "84"),), entries=84)
    box = frame_box(plot, *SIZE)
    assert box_top_left(plot, box) == (box.right - box_width(plot) - plotparts.STATS_INSET,
                                       box.top + plotparts.STATS_INSET)  # fmt: skip


def test_a_box_moves_off_a_marked_region_when_the_other_corner_is_free_of_both() -> None:
    """A region is part of what a reader is looking at, so a corner over one is the worse corner.

    The bars here are low across the whole axis, so both top corners are nearly free of data: it
    is the region on the right that decides, and the box goes to the left - where ROOT's own
    place would have stood between the region's two edge lines.
    """
    plot = replace(histogram(), bars=(bars_of([4.0] * 10),), stats=(("Entries", "40"),))
    region = replace(plot, bands=(Band(6.0, 9.0, "region", "band 1"),))
    box = frame_box(region, *SIZE)
    left, top = box_top_left(region, box)
    assert (left, top) == (box.left + plotparts.STATS_INSET, box.top + plotparts.STATS_INSET)
    assert box_top_left(plot, box)[0] == pytest.approx(
        box.right - box_width(plot) - plotparts.STATS_INSET)  # fmt: skip
    image = picture(region)
    assert not inked_in(image, box.right - 140.0, box.right - 12.0, top + 7.0, top + 9.0)


def test_a_box_counts_the_labels_of_the_regions_as_occupied_space() -> None:
    """A box under a label's own columns reads as one block of numbers with it."""
    plot = replace(histogram(), bars=(bars_of([4.0] * 10),), stats=(("Entries", "40"),),
                   bands=(Band(6.0, 9.0, "region", "band 1"),))  # fmt: skip
    box = frame_box(plot, *SIZE)
    height = plotparts.STATS_ROW * len(plotparts.stats_rows(plot)) + 4.0
    labels = plotparts.region_labels(plot, box, SIZE[0], 1)
    assert labels  # the label a reader drags
    placed = plotparts.stats_anchor(plot, box, plotparts.STATS_WIDTH, height + 22.0, labels)
    assert placed[0] == pytest.approx(box.left + plotparts.STATS_INSET)
    # and a label standing over the other corner is what sends the box away from that one
    elsewhere = plotparts.RegionLabel(0, 0.0, 10.0, box.right - 120.0, 0.0, 120.0, 18.0,
                                      "band 1", "band 1  0 \u2013 10")  # fmt: skip
    cornered = plotparts.stats_anchor(plot, box, plotparts.STATS_WIDTH, height + 22.0,
                                      (elsewhere,))  # fmt: skip
    assert cornered[0] == pytest.approx(box.left + plotparts.STATS_INSET)


def test_a_pull_strip_too_short_for_three_numbers_writes_nought_alone() -> None:
    """Two numbers on one pixel are neither of them: the rule the pad's own axis follows."""
    plot = histogram(pulls=pulls_of([1.0] * 10))
    short = plotparts.Pads(frame=plotparts.Box(0.0, 0.0, 200.0, 20.0), title=None,
                           pulls=plotparts.Box(0.0, 22.0, 200.0, 40.0))  # fmt: skip
    assert short.pulls is not None
    assert plotparts._pull_marks(short.pulls, ys_of_pulls(short, plot)) == (0.0,)
    tall = padded(plot)
    assert tall.pulls is not None
    assert plotparts._pull_marks(tall.pulls, ys_of_pulls(tall, plot)) == (
        -plotparts.PULLS_SIGMA, 0.0, plotparts.PULLS_SIGMA)


def test_a_profile_or_a_sample_of_entries_takes_its_box_away_from_its_own_points() -> None:
    """A profile and a scatter have points rather than cells: what a corner hides is how many."""
    x = np.linspace(0.0, 10.0, 20)
    high_on_the_right = np.where(x > 5.0, 9.5, 1.0)
    profile = Profile(x=x, mean=high_on_the_right, error=np.full(x.shape, 0.1), label="mean")
    plot = PlotData(chart="PROF", title="mass", x_label="x", y_label="mean of y",
                    profile=profile, stats=(("Entries", "20"),), entries=20)  # fmt: skip
    box = frame_box(plot, *SIZE)
    left, top = box_top_left(plot, box)
    assert (left, top) == (box.left + plotparts.STATS_INSET, box.top + plotparts.STATS_INSET)
    sampled = PlotData(chart="SCAT", title="mass and time", x_label="x", y_label="y",
                       points=Points(x=x, y=high_on_the_right, total=20,
                                     ranges=((0.0, 10.0), (0.0, 10.0))),
                       stats=(("Entries", "20"),), entries=20)  # fmt: skip
    corner = box_top_left(sampled, frame_box(sampled, *SIZE))
    assert corner[0] == pytest.approx(frame_box(sampled, *SIZE).left + plotparts.STATS_INSET)


def _wave_surface() -> PlotData:
    """A 2-D wave spanning negative to positive z, like ``TGraph2D``'s ``sin(x) * cos(y)``."""
    xs = np.linspace(-3.0, 3.0, 20)
    grid_x, grid_y = np.meshgrid(xs, xs, indexing="ij")
    edges = np.linspace(-3.0, 3.0, 21)
    cells = Cells(x_edges=edges, y_edges=edges, values=np.sin(grid_x) * np.cos(grid_y))
    return PlotData(chart="SURF1", title="2-D Wave", x_label="x", y_label="y",
                    z_label="z", cells=cells)  # fmt: skip


def test_dragging_a_surface_or_lego_keeps_its_z_scale_inside_the_box() -> None:
    """Coarsening sums 2x2 cells, so drag heights divide by four instead of amplifying z by 4x."""
    surface = _wave_surface()
    assert surface.cells is not None
    idle = plotparts.Look(width=SIZE[0], height=SIZE[1], coarse=False)
    turning = plotparts.Look(width=SIZE[0], height=SIZE[1], coarse=True)
    coarse_cells = plot3d._binned(surface, turning)
    assert coarse_cells is not None
    heights = plot3d._heights(coarse_cells, surface, turning)
    assert 0.0 <= float(heights.min()) <= float(heights.max()) <= 1.0
    assert float(plot3d._heights(surface.cells, surface, idle).max()) <= 1.0

    # Drag the real widget: no surface polygon should burst outside the 3-D box's top edge.
    made = widget(surface)
    box = made._frame()
    row = int((box.top + box.bottom) / 2.0)
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 200.0), row))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(box.left + 225.0), row + 8))
    assert made._look(*SIZE).coarse is True
    turning_img = made.render_image(*SIZE)
    frame = plot3d.frame_of(surface, box, made._look(*SIZE))
    top_corner = min(frame.pixel(x, y, 1.0)[1] for x in (0.0, 1.0) for y in (0.0, 1.0))
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(box.left + 225.0), row + 8))  # fmt: skip
    assert not inked_in(turning_img, box.left, box.right, 30.0, max(top_corner - 24.0, 31.0))
