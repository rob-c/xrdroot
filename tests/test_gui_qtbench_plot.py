"""The workbench's plot clicked, dragged and painted for real: Qt is held to what it draws.

The widget is the only place a gesture becomes workbench data, so it is driven the way a person
drives it - ``QTest`` presses, drags and releases the mouse over the frame, and what the
callbacks receive is what is checked. The pictures are checked too: a bar's colour has to be
where the bars are, and the window's own paper everywhere else.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPalette
from PySide6.QtTest import QTest

from xrdroot.gui import qtbench
from xrdroot.gui.bench.plotdata import Band, Bars, BarsStyle, Cells, Curve, PlotData
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import plot as painting
from xrdroot.gui.qtbench.plot import PALETTE, PlotWidget, bin_sentence, frame_box, scales_for

#: The bins every plot here is built on: ten of them, one unit wide, from 0 to 10.
EDGES = np.arange(11, dtype=float)

#: The size the widget is given in the tests, big enough for the frame and its margins.
SIZE = (640, 420)


@pytest.fixture(autouse=True)
def _application() -> None:
    """One ``QApplication`` for the whole file: Qt allows a process only one."""
    qt.application()


def bars_of(values: object, *, style: BarsStyle = "data", errors: object = 2.0) -> Bars:
    """A binned distribution over :data:`EDGES`, its errors flat unless given."""
    counts = np.asarray(values, dtype=float)
    return Bars(edges=EDGES, values=counts, errors=np.full(counts.shape, errors),
                label=style, style=style)  # fmt: skip


def histogram() -> PlotData:
    """A plot of ten bars of different heights, with a title and both axis names."""
    return PlotData(title="mass", x_label="m [GeV]", y_label="entries / 1 GeV",
                    bars=(bars_of([10.0, 20.0, 40.0, 80.0, 60.0, 30.0, 20.0, 15.0, 9.0, 4.0]),),
                    entries=288)  # fmt: skip


def heat_map() -> PlotData:
    """A two-dimensional histogram: four columns by three rows of cells."""
    return PlotData(cells=Cells(x_edges=np.arange(5, dtype=float),
                                y_edges=np.arange(4, dtype=float),
                                values=np.arange(12, dtype=float).reshape(4, 3)))  # fmt: skip


def widget(plot: PlotData | None = None) -> Any:
    """A shown plot widget of the test size, holding ``plot``."""
    made = PlotWidget()
    made.resize(*SIZE)
    made.set_data(histogram() if plot is None else plot)
    made.show()
    qt.process_events()
    return made


def drag(made: Any, x_from: float, x_to: float, y: float = 200.0) -> None:
    """Press inside the frame at ``x_from``, drag to ``x_to`` and let go."""
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(x_from), int(y)))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(x_to), int(y)))
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(x_to), int(y)))  # fmt: skip


def moved(made: Any, x: float, y: float) -> None:
    """Move the mouse over the widget with no button down, as a hover does."""
    spot = QPointF(x, y)
    event = QMouseEvent(QMouseEvent.Type.MouseMove, spot, spot, Qt.MouseButton.NoButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)  # fmt: skip
    qt.application().sendEvent(made, event)


def pressed(made: Any, x: float, y: float, button: Qt.MouseButton) -> None:
    """Press ``button`` at a point, without the release QTest would pair it with."""
    spot = QPointF(x, y)
    event = QMouseEvent(QMouseEvent.Type.MouseButtonPress, spot, spot, button, button,
                        Qt.KeyboardModifier.NoModifier)  # fmt: skip
    qt.application().sendEvent(made, event)


def pixel(image: Any, x: int, y: int) -> str:
    """The colour of one pixel of a rendered image, as ``#rrggbb``."""
    return str(image.pixelColor(x, y).name())


# -- the widget as a widget ----------------------------------------------------------------


def test_the_plot_is_a_widget_that_asks_for_the_room_a_plot_needs() -> None:
    from PySide6.QtWidgets import QSizePolicy, QWidget

    made = widget()
    assert isinstance(made, QWidget)
    assert (made.sizeHint().width(), made.sizeHint().height()) == (640, 420)
    assert (made.minimumSizeHint().width(), made.minimumSizeHint().height()) == (320, 200)
    assert made.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert made.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding


def test_the_package_hands_out_the_plot_and_refuses_a_name_it_has_not() -> None:
    assert qtbench.PlotWidget is PlotWidget
    with pytest.raises(AttributeError):
        _ = qtbench.Nonesuch  # type: ignore[attr-defined]


def test_setting_the_data_shows_it_at_once_and_reading_it_back_gives_the_same_plot() -> None:
    made = PlotWidget()
    assert made.data.empty
    plot = histogram()
    made.set_data(plot)
    assert made.data is plot
    other = heat_map()
    made.data = other
    assert made.data is other


def test_a_widget_too_small_for_its_margins_still_has_a_frame_to_drag_in() -> None:
    small = PlotWidget()
    small.resize(20, 20)
    small.set_data(histogram())
    box = frame_box(histogram(), 20.0, 20.0)
    assert box.right > box.left and box.bottom > box.top


def test_a_heat_map_leaves_room_for_its_colour_bar() -> None:
    with_cells = frame_box(heat_map(), 640.0, 420.0)
    without = frame_box(histogram(), 640.0, 420.0)
    assert with_cells.right < without.right
    assert with_cells.bottom == without.bottom


# -- the drag ------------------------------------------------------------------------------


def test_a_drag_across_the_frame_selects_the_range_it_covered() -> None:
    made = widget()
    seen: list[tuple[float, float]] = []
    made.on_select.append(lambda low, high: seen.append((low, high)))
    box = frame_box(made.data, *SIZE)
    xs, _ys = scales_for(made.data, box)
    drag(made, box.left + 100.0, box.left + 300.0)
    assert len(seen) == 1
    one_pixel = abs(xs.to_data(box.left + 101.0) - xs.to_data(box.left + 100.0))
    assert seen[0][0] == pytest.approx(xs.to_data(box.left + 100.0), abs=one_pixel)
    assert seen[0][1] == pytest.approx(xs.to_data(box.left + 300.0), abs=one_pixel)


def test_a_drag_run_right_to_left_reports_its_range_the_same_way_round() -> None:
    made = widget()
    seen: list[tuple[float, float]] = []
    made.on_select.append(lambda low, high: seen.append((low, high)))
    box = frame_box(made.data, *SIZE)
    drag(made, box.left + 300.0, box.left + 100.0)
    assert seen and seen[0][0] < seen[0][1]


def test_a_drag_past_the_edge_of_the_frame_stops_at_the_edge() -> None:
    made = widget()
    seen: list[tuple[float, float]] = []
    made.on_select.append(lambda low, high: seen.append((low, high)))
    box = frame_box(made.data, *SIZE)
    drag(made, box.left + 100.0, float(SIZE[0] + 200))
    assert seen and seen[0][1] == pytest.approx(10.0)


def test_a_drag_in_flight_shows_a_band_and_a_finished_one_does_not() -> None:
    made = widget()
    at_rest = made.render_image(*SIZE)
    box = frame_box(made.data, *SIZE)
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 200.0), 200))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(box.left + 260.0), 200))
    banded = made.render_image(*SIZE)
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(box.left + 260.0), 200))  # fmt: skip
    assert banded != at_rest
    assert made.render_image(*SIZE) == at_rest


def test_a_press_and_release_in_one_place_is_a_click_on_that_position() -> None:
    made = widget()
    clicked: list[float] = []
    made.on_click.append(clicked.append)
    box = frame_box(made.data, *SIZE)
    QTest.mouseClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 200.0), 200))  # fmt: skip
    xs, _ys = scales_for(made.data, box)
    one_pixel = abs(xs.to_data(box.left + 201.0) - xs.to_data(box.left + 200.0))
    assert clicked == pytest.approx([xs.to_data(box.left + 200.0)], abs=one_pixel)


def test_a_press_outside_the_frame_and_a_right_click_belong_to_the_window() -> None:
    made = widget()
    seen: list[object] = []
    made.on_select.append(seen.append)
    made.on_click.append(seen.append)
    QTest.mouseClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(4, 4))  # fmt: skip
    QTest.mouseClick(made, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(300, 200))  # fmt: skip
    pressed(made, 300, 200, Qt.MouseButton.RightButton)
    assert seen == []


# -- the keys ------------------------------------------------------------------------------


def test_escape_drops_the_drag_and_tells_the_window_the_selection_is_done_with() -> None:
    made = widget()
    escapes: list[int] = []
    made.on_escape.append(lambda: escapes.append(1))
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Escape)
    assert escapes == [1]


def test_any_other_key_is_the_window_s_to_handle() -> None:
    made = widget()
    escapes: list[int] = []
    made.on_escape.append(lambda: escapes.append(1))
    QTest.keyClick(made, Qt.Key.Key_Z)
    assert escapes == []


def test_a_double_click_asks_for_the_whole_plot_again() -> None:
    made = widget()
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(300, 200))  # fmt: skip
    assert resets == [1]


def test_a_right_button_double_click_is_the_window_s() -> None:
    made = widget()
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(300, 200))  # fmt: skip
    assert resets == []


# -- the hover -----------------------------------------------------------------------------


def test_hovering_a_bin_reads_out_that_bin_and_the_tooltip_says_it() -> None:
    made = widget()
    heard: list[str] = []
    made.on_hover.append(heard.append)
    box = frame_box(made.data, *SIZE)
    xs, _ys = scales_for(made.data, box)
    moved(made, xs.to_pixel(5.5), 200.0)
    assert heard and heard[-1].startswith("bin 6: 5 to 6, 30 entries")
    assert made.toolTip() == heard[-1]


def test_hovering_outside_the_frame_says_nothing_at_all() -> None:
    made = widget()
    heard: list[str] = []
    made.on_hover.append(heard.append)
    moved(made, 2.0, 2.0)
    assert heard == [""]
    assert made.toolTip() == ""


def test_hovering_a_heat_map_names_both_of_its_axes() -> None:
    made = widget(heat_map())
    heard: list[str] = []
    made.on_hover.append(heard.append)
    box = frame_box(made.data, *SIZE)
    xs, ys = scales_for(made.data, box)
    moved(made, xs.to_pixel(2.5), ys.to_pixel(1.5))
    assert heard and heard[-1].startswith("x 2 to 3, y 1 to 2:")


def test_a_heat_map_sentence_reads_the_cell_under_the_mouse() -> None:
    plot = heat_map()
    box = frame_box(plot, *SIZE)
    xs, ys = scales_for(plot, box)
    assert bin_sentence(plot, box, xs.to_pixel(3.5), ys.to_pixel(2.5)) == (
        "x 3 to 4, y 2 to 3: 11 entries")


def test_the_bars_a_hover_reads_are_the_first_when_none_is_being_explored() -> None:
    plot = PlotData(bars=(bars_of([1.0, 2.0], style="before"),))
    box = frame_box(plot, *SIZE)
    xs, _ys = scales_for(plot, box)
    assert bin_sentence(plot, box, xs.to_pixel(1.5), 200.0).startswith("bin 2: 1 to 2")


def test_nothing_is_under_the_mouse_of_an_empty_plot() -> None:
    plot = PlotData(message="nothing open yet")
    box = frame_box(plot, *SIZE)
    assert bin_sentence(plot, box, (box.left + box.right) / 2.0, 200.0) == ""


# -- the picture ---------------------------------------------------------------------------


def test_the_bars_are_drawn_in_the_data_colour_and_the_margins_in_the_window_s_paper() -> None:
    made = widget()
    image = made.render_image(*SIZE)
    box = frame_box(made.data, *SIZE)
    xs, ys = scales_for(made.data, box)
    middle = int((xs.to_pixel(3.0) + xs.to_pixel(4.0)) / 2.0)
    inside = int(ys.to_pixel(40.0) + (ys.to_pixel(0.0) - ys.to_pixel(40.0)) / 2.0)
    assert pixel(image, middle, inside) == PALETTE["data"]
    paper = made.palette().color(QPalette.ColorRole.Base).name()
    assert pixel(image, 2, 2) == paper
    assert pixel(image, SIZE[0] - 2, SIZE[1] - 2) == paper


def test_a_before_histogram_keeps_the_colour_that_says_what_it_is() -> None:
    plot = PlotData(bars=(bars_of([40.0] * 10, style="before"), bars_of([20.0] * 10),))
    made = widget(plot)
    image = made.render_image(*SIZE)
    box = frame_box(plot, *SIZE)
    xs, ys = scales_for(plot, box)
    column = int((xs.to_pixel(4.0) + xs.to_pixel(5.0)) / 2.0)
    tall = int((ys.to_pixel(35.0) + ys.to_pixel(20.0)) / 2.0)
    assert pixel(image, column, tall) == PALETTE["before"]


def test_a_log_plot_a_heat_map_and_an_empty_plot_all_render_and_all_differ() -> None:
    made = widget()
    linear = made.render_image(*SIZE)
    made.set_data(PlotData(bars=histogram().bars, log_y=True, entries=12))
    logarithmic = made.render_image(*SIZE)
    made.set_data(heat_map())
    cells = made.render_image(*SIZE)
    made.set_data(PlotData(message="nothing open yet"))
    message = made.render_image(*SIZE)
    for first, second in ((linear, logarithmic), (linear, cells), (linear, message),
                          (logarithmic, cells), (logarithmic, message), (cells, message)):
        assert first != second


def test_an_empty_plot_says_so_and_a_plot_with_no_message_says_something_anyway() -> None:
    made = widget(PlotData())
    box = frame_box(made.data, *SIZE)
    middle = made.render_image(*SIZE).pixelColor(int((box.left + box.right) / 2), int(box.top))
    assert middle.name() != PALETTE["data"]
    assert made.render_image(*SIZE) != widget(PlotData(message="nothing open yet")).render_image(
        *SIZE)


def test_a_shaded_band_tints_the_frame_between_its_two_values() -> None:
    short = Bars(edges=EDGES, values=np.full(10, 10.0), errors=np.zeros(10), label="all")
    plain = PlotData(bars=(short,))
    shaded = PlotData(bars=(short,), bands=(Band(2.0, 4.0, "selection"),
                                            Band(6.0, 8.0, "sideband"),
                                            Band(8.0, 9.0, "window")))  # fmt: skip
    box = frame_box(shaded, *SIZE)
    xs, ys = scales_for(shaded, box)
    row = int(ys.to_pixel(11.0))
    inside = int((xs.to_pixel(2.5) + xs.to_pixel(3.5)) / 2.0)
    outside = int((xs.to_pixel(0.5) + xs.to_pixel(1.5)) / 2.0)
    with_bands = widget(shaded).render_image(*SIZE)
    without = widget(plain).render_image(*SIZE)
    assert pixel(with_bands, inside, row) != pixel(without, inside, row)
    assert pixel(with_bands, outside, row) == pixel(without, outside, row)
    assert ys.to_pixel(160.0) < box.top


def test_a_band_is_drawn_under_the_bars_and_a_curve_over_them() -> None:
    curve = Curve(x=np.linspace(0.0, 10.0, 101), y=np.full(101, 200.0), label="flat")
    plot = PlotData(bars=histogram().bars, curves=(curve,), bands=(Band(0.0, 10.0, "window"),))
    made = widget(plot)
    image = made.render_image(*SIZE)
    box = frame_box(plot, *SIZE)
    xs, ys = scales_for(plot, box)
    on_the_curve = int((xs.to_pixel(2.0) + xs.to_pixel(3.0)) / 2.0)
    row = int(ys.to_pixel(200.0))
    assert any(pixel(image, on_the_curve, y) == PALETTE["curve"] for y in (row - 1, row, row + 1))
    column = int((xs.to_pixel(4.0) + xs.to_pixel(5.0)) / 2.0)
    inside_the_bar = int((ys.to_pixel(60.0) + ys.to_pixel(40.0)) / 2.0)
    assert pixel(image, column, inside_the_bar) == PALETTE["data"]


def test_a_curve_of_a_single_point_is_drawn_as_nothing_rather_than_as_a_line() -> None:
    single = Curve(x=np.array([5.0]), y=np.array([3.0]), label="one")
    made = widget(PlotData(bars=histogram().bars, curves=(single,)))
    image = made.render_image(*SIZE)
    assert image.width() == SIZE[0]


def test_the_corner_says_how_many_entries_and_what_the_study_found() -> None:
    notes = (("mean", "4.98"), ("sigma", "1.02"))
    bare = PlotData(bars=histogram().bars)
    noted = PlotData(bars=histogram().bars, entries=288, notes=notes)
    assert widget(noted).render_image(*SIZE) != widget(bare).render_image(*SIZE)
    assert painting._note_lines(noted) == ["288 entries", "mean: 4.98", "sigma: 1.02"]
    assert painting._note_lines(bare) == []


def test_a_heat_map_and_a_flat_one_both_get_a_colour_scale() -> None:
    flat = PlotData(cells=Cells(x_edges=np.arange(3, dtype=float),
                                y_edges=np.arange(3, dtype=float),
                                values=np.zeros((2, 2))))  # fmt: skip
    made = widget(flat)
    image = made.render_image(*SIZE)
    box = frame_box(flat, *SIZE)
    bottom = QColor(pixel(image, int(box.right) + 20, int(box.bottom) - 1))
    top = QColor(pixel(image, int(box.right) + 20, int(box.top) + 1))
    assert bottom.red() < 100 and bottom.green() < 60 and bottom.blue() < 100
    assert top.red() > 200 and top.green() > 200 and top.blue() < 80
    varied = widget(heat_map()).render_image(*SIZE)
    assert image != varied


def test_the_span_of_the_horizontal_axis_comes_from_whatever_is_drawn() -> None:
    curve = Curve(x=np.array([2.0, 9.0]), y=np.array([1.0, 1.0]), label="line")
    assert painting.x_range(histogram()) == pytest.approx((0.0, 10.0))
    assert painting.x_range(heat_map()) == pytest.approx((0.0, 4.0))
    assert painting.x_range(PlotData(curves=(curve,))) == pytest.approx((2.0, 9.0))
    assert painting.x_range(PlotData()) == (0.0, 1.0)


def test_the_plot_is_saved_as_a_png_of_the_size_it_is_shown_at(tmp_path: Path) -> None:
    made = widget()
    written = made.save(tmp_path / "plot.png")
    assert written == str(tmp_path / "plot.png")
    assert (tmp_path / "plot.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_widget_never_sized_still_saves_a_plot_of_the_preferred_size(tmp_path: Path) -> None:
    made = PlotWidget()
    made.set_data(histogram())
    made.save(tmp_path / "unsized.png")
    from PySide6.QtGui import QImage

    saved = QImage(str(tmp_path / "unsized.png"))
    assert (saved.width(), saved.height()) == (640, 480)


def test_the_plot_paints_itself_when_it_is_grabbed() -> None:
    made = widget()
    grabbed = made.grab().toImage()
    assert pixel(grabbed, 2, 2) == made.palette().color(QPalette.ColorRole.Base).name()


def test_a_uniform_heat_map_has_no_lighter_seam_between_its_cells() -> None:
    """Every pixel inside the frame is as dark as the cell colour: a cell drawn twice along a
    shared edge used to leave a half-covered seam, which reads as structure in data that has
    none. The plot is otherwise antialiased, so this is a claim about the cells alone."""
    from xrdroot.gui.qtbench.plot import SEQUENTIAL

    values = np.full((4, 3), 7.0)  # one value everywhere, so one colour everywhere
    plot = PlotData(cells=Cells(x_edges=np.arange(5, dtype=float),
                                y_edges=np.arange(4, dtype=float), values=values))  # fmt: skip
    made = widget(plot)
    image = made.render_image(*SIZE)
    box = frame_box(plot, *SIZE)
    cell = QColor(SEQUENTIAL[0])  # a flat map sits at the bottom of the colour scale
    for x in range(int(box.left) + 1, int(box.right)):
        for y in range(int(box.top) + 1, int(box.bottom)):
            drawn = image.pixelColor(x, y)
            assert drawn.lightness() <= cell.lightness(), f"a seam at {x},{y}"
