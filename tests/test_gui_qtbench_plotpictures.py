"""Every way of drawing, painted for real: the pad's colours where the data maps, and its furniture.

A picture is checkable without a person looking at it: a heat map's cell is kBird of its value, a
lego's tall column has kBird's top colour, a histogram is outlined in the data colour over a flat
fill, the pad is white and its frame black, and the minor ticks stand where the fifths of a major
step map. Each test drives the same painter the window uses and asks the pixels - through a few
pixels where a one-pixel line falls between them, because a pad's lines are antialiased and a
tick drawn across half a column is grey rather than black.
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest

from xrdroot.gui.bench.plotdata import (
    Band,
    Bars,
    BarsStyle,
    Cells,
    Curve,
    PlotData,
    Points,
    Profile,  # fmt: skip
)
from xrdroot.gui.bench.theme import PAPER, kbird
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import plot1d, plot2d, plot3d, plotparts
from xrdroot.gui.qtbench.plot import PlotWidget, frame_box, scales_for

#: The bins every one-dimensional picture here is built on: ten of them, one unit wide.
EDGES = np.arange(11, dtype=float)

#: The size every picture here is rendered at.
SIZE = (640, 420)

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
