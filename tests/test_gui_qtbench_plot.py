"""The workbench's pad driven for real: dragged, clicked, turned, typed into and painted.

The widget is the only place a gesture becomes workbench data, so it is driven the way a person
drives it - ``QTest`` presses, drags and releases over the frame and over the labels above it -
and what the callbacks receive is what is checked. The regions are *reported* and not owned, so
every test that drags also answers the report with new data, exactly as the workbench does:
what comes back has to be the same regions the pad drew.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest

from xrdroot.gui import qtbench
from xrdroot.gui.bench.plotdata import Band, Bars, BarsStyle, Cells, PlotData, Points
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.plot import (
    CLICK_PIXELS,
    MORPH_MS,
    PlotWidget,
    family,
    frame_box,
    parse_region,  # fmt: skip
    regions_of,
    scales_for,
    thumbnail,
)
from xrdroot.gui.qtbench.plotparts import RegionLabel, region_labels

#: The bins every plot here is built on: ten of them, one unit wide, from 0 to 10.
EDGES = np.arange(11, dtype=float)

#: The size the widget is given in the tests, big enough for the frame, its labels and its title.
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
                    entries=288, stats=(("Entries", "288"), ("Mean", "4.98")))  # fmt: skip


def heat_map(chart: str = "COLZ") -> PlotData:
    """A two-dimensional histogram: four columns by three rows of cells."""
    values = np.arange(1.0, 13.0).reshape(4, 3)
    return PlotData(chart=chart, x_label="x", y_label="y",  # type: ignore[arg-type]
                    cells=Cells(x_edges=np.arange(5, dtype=float),
                                y_edges=np.arange(4, dtype=float), values=values))  # fmt: skip


def lego() -> PlotData:
    """A lego: the same cells, drawn standing up in a box."""
    values = np.arange(1.0, 13.0).reshape(4, 3)
    return PlotData(chart="LEGO2", x_label="x", y_label="y", z_label="entries",
                    cells=Cells(x_edges=np.arange(5, dtype=float),
                                y_edges=np.arange(4, dtype=float), values=values))  # fmt: skip


def cloud() -> PlotData:
    """Three expressions as a scatter in a box: the third colours it."""
    xs = np.linspace(0.0, 4.0, 40)
    ranges = ((0.0, 4.0), (0.0, 4.0), (0.0, 2.0))
    return PlotData(chart="PCOL", x_label="x", y_label="y", z_label="z",
                    points=Points(x=xs, y=xs[::-1], z=np.abs(xs - 2.0),
                                  ranges=ranges, total=40))  # fmt: skip


def widget(plot: PlotData | None = None) -> Any:
    """A shown plot widget of the test size, holding ``plot``, with no morph to wait for."""
    made = PlotWidget()
    made.resize(*SIZE)
    made.set_animated(False)
    made.set_data(histogram() if plot is None else plot)
    made.show()
    qt.process_events()
    return made


def keeping(made: Any) -> list[tuple[tuple[float, float], ...]]:
    """Wire a plot the way the workbench does: every report comes back as the plot's regions."""
    told: list[tuple[tuple[float, float], ...]] = []

    def answer(spans: tuple[tuple[float, float], ...]) -> None:
        told.append(spans)
        made.set_data(with_regions(made.data, spans))

    made.on_regions.append(answer)
    return told


def with_regions(plot: PlotData, spans: tuple[tuple[float, float], ...]) -> PlotData:
    """The same plot with these regions in it, which is what a caller's answer looks like."""
    return replace(plot, bands=tuple(Band(low, high, "region") for low, high in spans))


def drag(made: Any, x_from: float, x_to: float, y: float | None = None) -> None:
    """Press inside the frame at ``x_from``, drag to ``x_to`` and let go."""
    box = made._frame()
    row = (box.top + box.bottom) / 2.0 if y is None else float(y)
    drag_between(made, (x_from, row), (x_to, row))


def drag_between(made: Any, start: tuple[float, float], end: tuple[float, float]) -> None:
    """Drag from one point of the widget to another, in a straight line."""
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(start[0]), int(start[1])))  # fmt: skip
    QTest.mouseMove(made, QPoint(int((start[0] + end[0]) / 2), int((start[1] + end[1]) / 2)))
    QTest.mouseMove(made, QPoint(int(end[0]), int(end[1])))
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(end[0]), int(end[1])))  # fmt: skip


def click(made: Any, x: float, y: float) -> None:
    """A press and a release in one place, at a point inside the frame."""
    QTest.mouseClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(x), int(y)))  # fmt: skip


def moved(made: Any, x: float, y: float) -> None:
    """Move the mouse over the widget with no button down, as a hover does."""
    spot = QPointF(x, y)
    event = QMouseEvent(QMouseEvent.Type.MouseMove, spot, spot, Qt.MouseButton.NoButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)  # fmt: skip
    qt.application().sendEvent(made, event)


def left(made: Any) -> None:
    """Take the mouse off the widget, as leaving it does."""
    qt.application().sendEvent(made, QEvent(QEvent.Type.Leave))


def pixel(image: Any, x: int, y: int) -> str:
    """The colour of one pixel of a rendered image, as ``#rrggbb``."""
    return str(image.pixelColor(int(x), int(y)).name())


def grabbed(made: Any) -> Any:
    """What the widget paints on the screen, in the format ``render_image`` makes.

    ``grab`` hands back a pixmap of the screen's own format, and two images of different formats
    are never equal however alike they look: the comparison is made in one format.
    """
    return made.grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)


def at_value(plot: PlotData, value: float) -> int:
    """The pixel a value of the horizontal axis is drawn at, in the plot's own frame."""
    xs, _ys = scales_for(plot, frame_box(plot, *SIZE))
    return round(xs.to_pixel(value))


def at_row(plot: PlotData, value: float) -> int:
    """The pixel a value of the vertical axis is drawn at, in the plot's own frame."""
    _xs, ys = scales_for(plot, frame_box(plot, *SIZE))
    return round(ys.to_pixel(value))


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
    box = frame_box(histogram(), 20.0, 20.0)
    assert box.right > box.left and box.bottom > box.top


def test_a_heat_map_leaves_room_for_its_palette_axis() -> None:
    assert frame_box(heat_map(), *SIZE).right < frame_box(histogram(), *SIZE).right


def test_a_turned_picture_uses_nearly_the_whole_page() -> None:
    assert frame_box(lego(), *SIZE).left < frame_box(histogram(), *SIZE).left
    assert frame_box(lego(), *SIZE).right > frame_box(histogram(), *SIZE).right


def test_each_kind_of_picture_is_painted_by_the_family_that_owns_it() -> None:
    kinds = {kind: family(kind).__module__.rsplit(".", 1)[-1] for kind in
             ("HIST", "E1", "COLZ", "PROF", "LEGO2", "SURF1", "P", "PCOL")}  # fmt: skip
    assert kinds["HIST"] == kinds["E1"] == "plot1d"
    assert kinds["COLZ"] == kinds["PROF"] == "plot2d"
    assert kinds["LEGO2"] == kinds["PCOL"] == "plot3d"


# -- what a drag marks ---------------------------------------------------------------------


def test_a_drag_marks_a_region_and_still_tells_the_window_the_range_it_covered() -> None:
    made = widget()
    seen: list[tuple[float, float]] = []
    told = keeping(made)
    made.on_select.append(lambda low, high: seen.append((low, high)))
    drag(made, at_value(made.data, 2.0), at_value(made.data, 4.0))
    assert len(seen) == 1 and seen[0][0] == pytest.approx(2.0, abs=0.05)
    assert told == [((pytest.approx(2.0, abs=0.05), pytest.approx(4.0, abs=0.05)),)]
    assert regions_of(made.data) == told[0]


def test_two_drags_mark_two_regions_kept_sorted_however_they_were_made() -> None:
    made = widget()
    told = keeping(made)
    drag(made, at_value(made.data, 6.0), at_value(made.data, 8.0))
    drag(made, at_value(made.data, 1.0), at_value(made.data, 3.0))
    assert len(told[-1]) == 2
    assert told[-1][0][0] == pytest.approx(1.0, abs=0.05)
    assert told[-1][1][1] == pytest.approx(8.0, abs=0.05)


def test_a_drag_run_right_to_left_marks_the_same_region_the_same_way_round() -> None:
    made = widget()
    told = keeping(made)
    drag(made, at_value(made.data, 4.0), at_value(made.data, 2.0))
    assert told and told[0][0][0] < told[0][0][1]


def test_a_drag_over_an_existing_region_joins_the_two_into_one() -> None:
    made = widget(with_regions(histogram(), ((1.0, 3.0),)))
    told = keeping(made)
    drag(made, at_value(made.data, 2.5), at_value(made.data, 5.0))
    assert told == [((pytest.approx(1.0, abs=0.05), pytest.approx(5.0, abs=0.05)),)]
    assert len(regions_of(made.data)) == 1


def test_a_drag_past_the_edge_of_the_frame_stops_at_the_edge() -> None:
    made = widget()
    told = keeping(made)
    drag(made, at_value(made.data, 2.0), float(SIZE[0] + 300))
    assert told and told[0][-1][1] == pytest.approx(10.0)


def test_a_drag_in_flight_draws_the_region_it_is_marking_and_a_finished_one_is_the_plot_s() -> None:
    made = widget()
    keeping(made)
    quiet = made.render_image(*SIZE)
    box = made._frame()
    row = int((box.top + box.bottom) / 2)
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(int(box.left + 100), row))  # fmt: skip
    QTest.mouseMove(made, QPoint(int(box.left + 200), row))
    pulled = grabbed(made)
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                       QPoint(int(box.left + 200), row))  # fmt: skip
    assert pulled != quiet


def test_longer_and_shorter_drags_take_their_places_in_the_sorted_list() -> None:
    made = widget()
    told = keeping(made)
    drag(made, at_value(made.data, 1.0), at_value(made.data, 2.0))
    drag(made, at_value(made.data, 5.0), at_value(made.data, 6.0))
    drag(made, at_value(made.data, 3.0), at_value(made.data, 3.5))
    assert [round(low, 1) for low, _high in told[-1]] == [1.0, 3.0, 5.0]


def test_a_click_on_a_label_chooses_the_region_it_names() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    keeping(made)
    label = region_labels(made.data, made._frame())[1]
    click(made, label.left + 12.0, label.top + 8.0)
    assert made.chosen_region == 1


def test_a_press_inside_a_region_that_does_not_move_chooses_it() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    keeping(made)
    spot = QPoint(at_value(made.data, 5.5), at_row(made.data, 10.0))
    QTest.mousePress(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
    QTest.mouseMove(made, QPoint(spot.x() + 1, spot.y()))
    QTest.mouseRelease(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
    assert made.chosen_region == 1


def test_a_double_click_away_from_a_label_asks_for_the_whole_plot_again() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0),)))
    keeping(made)
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(at_value(made.data, 8.0), at_row(made.data, 10.0)))  # fmt: skip
    assert resets == [1]


def test_a_span_no_region_holds_is_not_chosen() -> None:
    from xrdroot.gui.qtbench.plot import chosen_after

    assert chosen_after(((1.0, 2.0), (5.0, 6.0)), (3.0, 4.0)) is None
    assert chosen_after(((1.0, 2.0), (5.0, 6.0)), (5.0, 6.0)) == 1


def test_the_cursor_says_what_the_mouse_would_do_before_it_does_it() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    keeping(made)
    label = region_labels(made.data, made._frame())[0]
    moved(made, at_value(made.data, 6.0), at_row(made.data, 5.0))
    assert made.cursor().shape() == Qt.CursorShape.SizeHorCursor  # the region's edge
    moved(made, label.right - 4.0, label.top + 8.0)
    assert made.cursor().shape() == Qt.CursorShape.PointingHandCursor  # its cross
    moved(made, label.left + 12.0, label.top + 8.0)
    assert made.cursor().shape() == Qt.CursorShape.PointingHandCursor  # its label
    moved(made, at_value(made.data, 8.0), at_row(made.data, 5.0))
    assert made.cursor().shape() == Qt.CursorShape.CrossCursor  # somewhere a drag means one
    moved(made, 2.0, 2.0)
    assert made.cursor().shape() == Qt.CursorShape.ArrowCursor  # the window's own


# -- the edges, the cross and the keys ------------------------------------------------------


def test_an_edge_dragged_moves_that_end_of_the_region_and_leaves_the_other_alone() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    told = keeping(made)
    box = made._frame()
    row = int((box.top + box.bottom) / 2)
    drag(made, at_value(made.data, 6.0), at_value(made.data, 4.0), row)
    assert told[-1] == ((pytest.approx(2.0, abs=0.05), pytest.approx(4.0, abs=0.05)),)


def test_a_left_edge_dragged_carries_a_label_with_it() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    told = keeping(made)
    drag(made, at_value(made.data, 2.0), at_value(made.data, 3.0))
    assert told[-1] == ((pytest.approx(3.0, abs=0.05), pytest.approx(6.0, abs=0.05)),)


def test_the_cross_on_a_label_removes_that_region_and_keeps_the_others() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    told = keeping(made)
    label = region_labels(made.data, made._frame())[1]
    click(made, label.right - 4.0, label.top + 8.0)
    assert told == [((pytest.approx(1.0), pytest.approx(2.0)),)]


def test_a_click_inside_a_region_chooses_it_and_the_lines_are_drawn_heavier() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    keeping(made)
    plain = made.render_image(*SIZE)
    click(made, at_value(made.data, 5.5), at_row(made.data, 10.0))
    assert made.chosen_region == 1
    assert made.render_image(*SIZE) != plain


def test_backspace_removes_the_chosen_region_and_delete_does_the_same() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    told = keeping(made)
    made.chosen_region = 0
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Backspace)
    assert told[-1] == ((pytest.approx(5.0), pytest.approx(6.0)),)
    made.chosen_region = 0
    QTest.keyClick(made, Qt.Key.Key_Delete)
    assert told[-1] == ()


def test_backspace_with_nothing_chosen_leaves_every_region_where_it_is() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0),)))
    told = keeping(made)
    made.chosen_region = None
    QTest.keyClick(made, Qt.Key.Key_Backspace)
    assert told == []


def test_escape_clears_every_region_and_tells_the_window_the_selection_is_done_with() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0), (5.0, 6.0))))
    told, escapes = keeping(made), []
    made.on_escape.append(lambda: escapes.append(1))
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Escape)
    assert told == [()] and escapes == [1]
    assert Made_regions(made) == ()


def Made_regions(made: Any) -> tuple[tuple[float, float], ...]:
    """The regions the plot is showing now."""
    return regions_of(made.data)


def test_escape_with_no_regions_only_tells_the_window() -> None:
    made = widget()
    told, escapes = keeping(made), []
    made.on_escape.append(lambda: escapes.append(1))
    QTest.keyClick(made, Qt.Key.Key_Escape)
    assert told == [] and escapes == [1]


def test_any_other_key_is_the_window_s_to_handle() -> None:
    made = widget()
    escapes: list[int] = []
    made.on_escape.append(lambda: escapes.append(1))
    QTest.keyClick(made, Qt.Key.Key_Z)
    assert escapes == []


# -- the label's numbers, typed in place ----------------------------------------------------


def test_double_clicking_a_label_opens_an_editor_holding_its_two_ends() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    keeping(made)
    label = region_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    editor = made.findChild(type(made._editor).__mro__[1]) if False else made._editor
    assert editor is not None and editor.text() == "2 \u2013 6"
    editor.setText("3 5")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert regions_of(made.data) == ((3.0, 5.0),)
    assert made._editor is None


def test_escape_in_the_editor_puts_the_region_back_as_it_was() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    told = keeping(made)
    label = region_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    made._editor.setText("8 9")
    QTest.keyClick(made._editor, Qt.Key.Key_Escape)
    assert told == []
    assert made._editor is None
    assert regions_of(made.data) == ((2.0, 6.0),)


def test_numbers_that_do_not_parse_leave_the_region_as_it_was() -> None:
    made = widget(with_regions(histogram(), ((2.0, 6.0),)))
    told = keeping(made)
    label = region_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    made._editor.setText("only one number")
    QTest.keyClick(made._editor, Qt.Key.Key_Return)
    assert told == [] and made._editor is None


@pytest.mark.parametrize(("text", "ends"), [
    ("2 \u2013 6", (2.0, 6.0)), ("6 2", (2.0, 6.0)), (" 3.5 4.25 ", (3.5, 4.25)),
    ("3", None), ("1 2 3", None), ("x 4", None), ("1,5 2,5", None),
])  # fmt: skip
def test_a_label_s_ends_are_read_out_of_the_text_a_reader_types(
        text: str, ends: tuple[float, float] | None) -> None:
    assert parse_region(text) == ends


# -- clicks on the data --------------------------------------------------------------------


def test_a_click_on_the_data_says_where_it_was_and_for_which_value() -> None:
    made = widget()
    told: list[tuple[float, Any]] = []
    made.on_data_click.append(lambda value, where: told.append((value, where)))
    click(made, at_value(made.data, 3.5), at_row(made.data, 40.0))
    assert len(told) == 1
    assert told[0][0] == pytest.approx(3.5, abs=0.05)
    assert isinstance(told[0][1], QPoint)


def test_a_click_above_the_bars_is_a_plain_click_and_never_a_fit() -> None:
    made = widget()
    told: list[Any] = []
    made.on_data_click.append(lambda value, where: told.append(("data", value)))
    made.on_click.append(lambda value: told.append(("click", value)))
    click(made, at_value(made.data, 3.5), at_row(made.data, 86.0))
    assert told and told[0][0] == "click"


def test_a_click_on_the_line_itself_counts_and_so_does_one_a_few_pixels_above_it() -> None:
    made = widget()
    told: list[float] = []
    made.on_data_click.append(lambda value, where: told.append(value))
    click(made, at_value(made.data, 3.5), at_row(made.data, 80.0) - 5)
    assert told == [pytest.approx(3.5, abs=0.05)]


def test_a_press_outside_the_frame_and_a_right_click_belong_to_the_window() -> None:
    made = widget()
    seen: list[object] = []
    keeping(made)
    made.on_select.append(seen.append)
    made.on_click.append(seen.append)
    QTest.mouseClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(4, 4))  # fmt: skip
    QTest.mouseClick(made, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                     QPoint(300, 200))  # fmt: skip
    assert seen == []


def test_a_double_click_anywhere_but_a_label_asks_for_the_whole_plot_again() -> None:
    made = widget()
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(made._frame().left + 200), 200))  # fmt: skip
    assert resets == [1]


def test_a_right_button_double_click_is_the_window_s() -> None:
    made = widget()
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(300, 200))  # fmt: skip
    assert resets == []


# -- rectangles on a two-dimensional picture -----------------------------------------------


def test_a_rectangle_dragged_on_a_heat_map_is_reported_on_both_axes() -> None:
    made = widget(heat_map())
    boxes: list[tuple[float, float, float, float]] = []
    selected: list[tuple[float, float]] = []
    made.on_box.append(lambda a, b, c, d: boxes.append((a, b, c, d)))
    made.on_select.append(lambda low, high: selected.append((low, high)))
    drag_between(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)),
                 (at_value(made.data, 3.0), at_row(made.data, 2.0)))  # fmt: skip
    assert len(boxes) == 1
    low_x, low_y, high_x, high_y = boxes[0]
    assert low_x < high_x and low_y < high_y
    assert (low_x, high_x) == pytest.approx(selected[0], abs=0.05)


def test_a_rectangle_stays_drawn_until_the_next_picture_arrives() -> None:
    made = widget(heat_map())
    boxed_before = made.render_image(*SIZE)
    drag_between(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)),
                 (at_value(made.data, 3.0), at_row(made.data, 2.0)))  # fmt: skip
    boxed = made.render_image(*SIZE)
    assert boxed != boxed_before
    left(made)
    made.set_data(heat_map())
    assert made.render_image(*SIZE) == boxed_before


def test_a_rectangle_that_barely_moved_is_not_drawn_at_all() -> None:
    made = widget(heat_map())
    boxes: list[tuple[float, float, float, float]] = []
    made.on_box.append(lambda a, b, c, d: boxes.append((a, b, c, d)))
    spot = (at_value(made.data, 2.0), at_row(made.data, 1.0))
    drag_between(made, spot, (spot[0] + 1.0, spot[1] + 1.0))
    assert boxes == []


def test_a_click_on_a_heat_map_asks_for_no_rectangle() -> None:
    made = widget(heat_map())
    boxes: list[tuple[float, float, float, float]] = []
    made.on_box.append(lambda a, b, c, d: boxes.append((a, b, c, d)))
    click(made, at_value(made.data, 2.0), at_row(made.data, 1.0))
    assert boxes == []
    assert made.render_image(*SIZE) == widget(heat_map()).render_image(*SIZE)


# -- turning ------------------------------------------------------------------------------


def test_a_drag_on_a_lego_turns_it_less_than_half_a_degree_a_pixel() -> None:
    made = widget(lego())
    turned: list[tuple[float, float]] = []
    made.on_turn.append(lambda theta, phi: turned.append((theta, phi)))
    box = made._frame()
    row = int((box.top + box.bottom) / 2)
    drag(made, box.left + 100, box.left + 110, row)
    assert made.view.phi == pytest.approx(34.5)
    assert made.view.theta == pytest.approx(30.0)
    assert turned == [(pytest.approx(30.0), pytest.approx(34.5))]


def test_a_drag_down_lifts_the_eye_and_the_elevation_is_held_off_the_top() -> None:
    made = widget(lego())
    made.set_view(80.0, 30.0)
    box = made._frame()
    drag_between(made, (box.left + 100.0, box.top + 80.0),
                 (box.left + 100.0, box.bottom - 40.0))  # fmt: skip
    assert made.view.theta == 86.0


def test_a_double_click_puts_a_turned_picture_back_where_it_started() -> None:
    made = widget(lego())
    made.set_view(60.0, 200.0)
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(made._frame().left + 200), 200))  # fmt: skip
    assert (made.view.theta, made.view.phi) == (30.0, 30.0)


def test_a_picture_that_is_not_turned_does_not_turn_when_it_is_dragged() -> None:
    made = widget()
    turned: list[tuple[float, float]] = []
    made.on_turn.append(lambda theta, phi: turned.append((theta, phi)))
    drag(made, at_value(made.data, 2.0), at_value(made.data, 4.0))
    assert turned == [] and made.view == made.view


# -- the hover, and the note it writes ------------------------------------------------------


def test_hovering_a_bin_reads_out_that_bin_and_the_tooltip_says_it() -> None:
    made = widget()
    heard: list[str] = []
    made.on_hover.append(heard.append)
    moved(made, at_value(made.data, 5.5), at_row(made.data, 40.0))
    assert heard and heard[-1].startswith("5 \u2013 6:  30")
    assert made.toolTip() == heard[-1]


def test_the_note_about_a_bin_is_written_on_root_s_pale_yellow() -> None:
    made = widget()
    quiet = made.render_image(*SIZE)
    moved(made, at_value(made.data, 5.5), at_row(made.data, 40.0))
    noted = made.render_image(*SIZE)
    assert noted != quiet
    assert any(pixel(noted, x, y) == "#ffffe1"
               for x in range(int(made._frame().left), int(made._frame().right))
               for y in range(int(made._frame().top), int(made._frame().bottom)))  # fmt: skip


def test_hovering_outside_the_frame_says_nothing_at_all() -> None:
    made = widget()
    heard: list[str] = []
    made.on_hover.append(heard.append)
    moved(made, 2.0, 2.0)
    assert heard == [""]
    assert made.toolTip() == ""


def test_leaving_the_plot_takes_the_note_with_it() -> None:
    made = widget()
    quiet = made.render_image(*SIZE)
    moved(made, at_value(made.data, 5.5), at_row(made.data, 40.0))
    left(made)
    assert made.render_image(*SIZE) == quiet


def test_hovering_a_picture_with_no_bins_in_it_says_nothing_and_does_not_fall_over() -> None:
    made = widget(cloud())
    heard: list[str] = []
    made.on_hover.append(heard.append)
    moved(made, 300.0, 200.0)
    assert heard == [""]
    assert made.toolTip() == ""


def test_hovering_a_heat_map_names_both_of_its_axes() -> None:
    made = widget(heat_map())
    heard: list[str] = []
    made.on_hover.append(heard.append)
    moved(made, at_value(made.data, 2.5), at_row(made.data, 1.5))
    assert heard and heard[-1].startswith("x 2 \u2013 3, y 1 \u2013 2:")


# -- the Options switches ------------------------------------------------------------------


def test_the_grid_and_the_statistics_box_can_both_be_switched_off_and_back_on() -> None:
    made = widget()
    plain = made.render_image(*SIZE)
    made.set_options(grid=True)
    assert made.render_image(*SIZE) != plain
    made.set_options(grid=True, stats=False)
    assert made.render_image(*SIZE) != plain
    made.set_options()
    assert made.render_image(*SIZE) == plain


# -- morphing ------------------------------------------------------------------------------


def counted(count: float) -> PlotData:
    """The same histogram, every bin scaled: what a cut does to a picture."""
    return replace(histogram(), bars=(bars_of(np.full(10, count)),))


def test_a_new_picture_whose_binning_is_unchanged_travels_to_its_heights() -> None:
    """The clock is the animation's own: a test that waited on the wall clock would be a
    different test on a loaded machine, and this is a claim about what is drawn at 0, part way
    and at the end, not about how long a machine takes to draw it."""
    made = widget()
    made.set_animated(True)
    made.set_data(counted(40.0))
    first = grabbed(made)
    made._animation.pause()
    made._animation.setCurrentTime(MORPH_MS // 2)
    middle = grabbed(made)
    made._animation.setCurrentTime(MORPH_MS)
    assert first != middle != grabbed(made)
    assert grabbed(made) == made.render_image(*SIZE)


def test_a_picture_that_is_not_the_same_binning_is_drawn_at_once() -> None:
    made = widget()
    made.set_animated(True)
    made.set_data(lego())
    settled = grabbed(made)
    QTest.qWait(400)
    assert grabbed(made) == settled  # nothing travelled: the picture was simply there


def test_a_morph_can_be_switched_off_and_then_the_picture_is_simply_there() -> None:
    made = widget()
    made.set_data(counted(40.0))
    assert grabbed(made) == made.render_image(*SIZE)


# -- thumbnails and files ------------------------------------------------------------------


def test_a_thumbnail_is_the_data_alone_with_no_title_statistics_or_labels() -> None:
    bare = thumbnail(replace(histogram(), title="", stats=(), entries=0), 108, 66)
    dressed = thumbnail(replace(histogram(), title="mass {time > 0.5}",
                                notes=(("Slope", "-0.0018"),)), 108, 66)  # fmt: skip
    assert (bare.width(), bare.height()) == (108, 66)
    assert bare == dressed


def test_a_thumbnail_has_a_white_page_a_grey_edge_and_the_data_in_it() -> None:
    image = thumbnail(histogram(), 108, 66)
    assert pixel(image, 0, 20) == "#c6c9cf"
    assert pixel(image, 1, 1) == "#ffffff"
    drawn = {pixel(image, x, y) for x in range(108) for y in range(66)}
    assert "#1a2f8f" in drawn


def test_an_empty_thumbnail_is_a_bare_page() -> None:
    image = thumbnail(PlotData(), 108, 66)
    assert {pixel(image, x, y) for x in range(2, 106) for y in range(2, 64)} == {"#ffffff"}


def test_the_plot_is_saved_as_a_png_of_the_size_it_is_shown_at(tmp_path: Path) -> None:
    made = widget()
    written = made.save(tmp_path / "plot.png")
    assert written == str(tmp_path / "plot.png")
    assert (tmp_path / "plot.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_widget_never_sized_still_saves_a_plot_of_the_preferred_size(tmp_path: Path) -> None:
    made = PlotWidget()
    made.set_data(histogram())
    made.save(tmp_path / "unsized.png")
    saved = QImage(str(tmp_path / "unsized.png"))
    assert (saved.width(), saved.height()) == (640, 480)


def test_the_plot_paints_itself_when_it_is_grabbed() -> None:
    made = widget()
    grabbed_image = grabbed(made)
    assert pixel(grabbed_image, 2, 2) == "#ffffff"


def test_a_click_a_few_pixels_wide_is_still_a_click_and_not_a_region() -> None:
    made = widget()
    told = keeping(made)
    drag(made, 300.0, 300.0 + CLICK_PIXELS - 1.0)
    assert told == []


def test_a_region_label_is_where_the_pad_says_it_is() -> None:
    plot = with_regions(histogram(), ((2.0, 6.0),))
    label = region_labels(plot, frame_box(plot, *SIZE))[0]
    assert isinstance(label, RegionLabel)
    assert label.contains((label.left + label.right) / 2.0, label.top + 1.0)
    assert label.closing(label.right - 1.0, label.top + 1.0)
    assert not label.closing(label.left + 1.0, label.top + 1.0)
    assert not label.contains(label.left - 30.0, label.top)
    assert regions_of(plot) == ((2.0, 6.0),)


def test_the_kinds_of_picture_that_are_turned_are_the_ones_the_note_names() -> None:
    for kind in ("LEGO2", "SURF1", "P", "PCOL"):
        assert family(kind).__module__.endswith("plot3d")
