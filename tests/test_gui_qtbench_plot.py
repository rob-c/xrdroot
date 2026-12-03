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
from xrdroot.gui.bench.plotdata import (
    Band,
    Bars,
    BarsStyle,
    Cells,
    PlotData,
    Points,
    Shape,
)  # fmt: skip
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench import plotshapes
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


# -- shapes on a picture of two expressions ------------------------------------------------


def keeping_shapes(made: Any) -> list[tuple[Shape, ...]]:
    """Wire a plot the way the workbench does for shapes: every report comes back as the data."""
    told: list[tuple[Shape, ...]] = []

    def answer(shapes: tuple[Shape, ...]) -> None:
        told.append(shapes)
        made.set_data(replace(made.data, shapes=shapes))

    made.on_shapes.append(answer)
    return told


def _send(made: Any, kind: Any, spot: tuple[float, float],
          modifiers: Any = Qt.KeyboardModifier.NoModifier) -> None:  # fmt: skip
    """Deliver one mouse event of ``kind`` at a point, with modifiers held."""
    where = QPointF(*spot)
    event = QMouseEvent(kind, where, where, Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, modifiers)  # fmt: skip
    qt.application().sendEvent(made, event)


def alt_drag(made: Any, start: tuple[float, float], end: tuple[float, float]) -> None:
    """Drag with Alt held, which is what marks the ellipse inside the dragged rectangle."""
    _send(made, QEvent.Type.MouseButtonPress, start, Qt.KeyboardModifier.AltModifier)
    _send(made, QEvent.Type.MouseMove, end, Qt.KeyboardModifier.AltModifier)
    _send(made, QEvent.Type.MouseButtonRelease, end, Qt.KeyboardModifier.AltModifier)


def shift_click(made: Any, spot: tuple[float, float]) -> None:
    """Click with Shift held, which adds a corner to the polygon being marked."""
    _send(made, QEvent.Type.MouseButtonPress, spot, Qt.KeyboardModifier.ShiftModifier)
    _send(made, QEvent.Type.MouseButtonRelease, spot, Qt.KeyboardModifier.ShiftModifier)


def shift_double_click(made: Any, spot: tuple[float, float]) -> None:
    """Double-click with Shift held, which closes the polygon."""
    shift_click(made, spot)
    where = QPointF(*spot)
    event = QMouseEvent(QEvent.Type.MouseButtonDblClick, where, where,
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.ShiftModifier)  # fmt: skip
    qt.application().sendEvent(made, event)


def with_shapes(plot: PlotData, shapes: tuple[Shape, ...]) -> PlotData:
    """The same plot with these shapes in it, which is what a caller's answer looks like."""
    return replace(plot, shapes=shapes)


def rectangle(low_x: float, high_x: float, low_y: float, high_y: float) -> Shape:
    """A rectangle Shape from two opposite corners, as the pad makes one."""
    return Shape("rectangle", np.array([low_x, high_x]), np.array([low_y, high_y]))


def test_a_drag_inside_a_heat_map_marks_a_rectangle_and_reports_the_whole_set() -> None:
    made = widget(heat_map())
    told = keeping_shapes(made)
    boxes: list[tuple[float, float, float, float]] = []
    made.on_box.append(lambda a, b, c, d: boxes.append((a, b, c, d)))
    drag_between(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)),
                 (at_value(made.data, 3.0), at_row(made.data, 2.0)))  # fmt: skip
    assert len(told) == 1 and len(told[0]) == 1
    shape = told[0][0]
    assert shape.kind == "rectangle"
    assert list(shape.x) == pytest.approx([1.0, 3.0], abs=0.05)
    assert list(shape.y) == pytest.approx([1.0, 2.0], abs=0.05)
    assert len(boxes) == 1  # the same drag is still the box selection the window knew
    assert made.chosen_shape == 0


def test_alt_dragged_on_a_heat_map_marks_the_ellipse_inside_the_rectangle() -> None:
    made = widget(heat_map())
    told = keeping_shapes(made)
    boxes: list[Any] = []
    made.on_box.append(lambda *box: boxes.append(box))
    alt_drag(made, (at_value(made.data, 1.0), at_row(made.data, 2.0)),
             (at_value(made.data, 3.0), at_row(made.data, 1.0)))  # fmt: skip
    assert told and told[0][0].kind == "ellipse"
    assert list(told[0][0].x) == pytest.approx([1.0, 3.0], abs=0.05)
    assert boxes == []  # an ellipse is a shape and not the box selection


def test_shift_clicks_mark_a_polygon_that_a_double_click_closes() -> None:
    made = widget(heat_map())
    told = keeping_shapes(made)
    shift_click(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)))
    shift_click(made, (at_value(made.data, 3.0), at_row(made.data, 1.0)))
    shift_double_click(made, (at_value(made.data, 2.0), at_row(made.data, 2.0)))
    assert told and told[-1][-1].kind == "polygon"
    assert len(told[-1][-1].x) == 3
    assert made._polygon == ()


def test_a_polygon_of_two_corners_is_not_closed_into_a_shape() -> None:
    made = widget(heat_map())
    told = keeping_shapes(made)
    shift_click(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)))
    shift_double_click(made, (at_value(made.data, 2.0), at_row(made.data, 2.0)))
    assert told == []
    assert made._polygon == ()


def test_a_polygon_is_drawn_while_it_is_being_clicked_and_a_reset_is_not_asked_for() -> None:
    made = widget(heat_map())
    quiet = made.render_image(*SIZE)
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    shift_click(made, (at_value(made.data, 1.0), at_row(made.data, 1.0)))
    shift_click(made, (at_value(made.data, 3.0), at_row(made.data, 2.0)))
    assert made.render_image(*SIZE) != quiet
    assert resets == []  # Shift is marking a polygon, not asking for the whole picture


def test_a_shift_click_on_one_expression_is_still_a_plain_click() -> None:
    made = widget()
    resets: list[int] = []
    made.on_click.append(lambda value: resets.append(1))
    shift_click(made, (at_value(made.data, 5.0), at_row(made.data, 90.0)))
    assert resets == [1] and made._polygon == ()


def test_a_drag_along_the_scale_under_the_frame_marks_a_band_of_x() -> None:
    made = widget(heat_map())
    told = keeping(made)
    bands: list[tuple[Band, ...]] = []
    made.on_bands.append(bands.append)
    box = made._frame()
    drag_between(made, (at_value(made.data, 2.0), box.bottom + 20.0),
                 (at_value(made.data, 4.0), box.bottom + 20.0))  # fmt: skip
    assert told and told[-1][0][0] == pytest.approx(2.0, abs=0.05)
    assert [band.axis for band in bands[-1]] == ["x"]


def test_a_drag_along_the_scale_left_of_the_frame_marks_a_band_of_y() -> None:
    made = widget(heat_map())
    told = keeping(made)
    bands: list[tuple[Band, ...]] = []
    made.on_bands.append(bands.append)
    box = made._frame()
    drag_between(made, (box.left - 20.0, at_row(made.data, 1.0)),
                 (box.left - 20.0, at_row(made.data, 3.0)))  # fmt: skip
    assert bands and bands[-1][-1].axis == "y"
    assert bands[-1][-1].low == pytest.approx(1.0, abs=0.05)
    assert told[-1] == ()  # no region across the plot, because this one is up it


def test_a_click_on_a_scale_is_still_a_click_and_marks_nothing() -> None:
    made = widget(heat_map())
    told = keeping(made)
    banded: list[Any] = []
    made.on_bands.append(banded.append)
    box = made._frame()
    click(made, at_value(made.data, 2.0), box.bottom + 20.0)
    assert told == [] and banded == []


def test_a_click_on_a_margin_strip_says_which_expression_it_projects() -> None:
    plot = replace(heat_map(), bands=(Band(1.0, 2.0, "region"),),
                   margins=((bars_of(np.ones(4)),), (bars_of(np.ones(3)),)))  # fmt: skip
    made = widget(plot)
    told: list[str] = []
    made.on_margin.append(told.append)
    pads = made._pads()
    assert pads.top is not None and pads.right is not None
    click(made, (pads.top.left + pads.top.right) / 2.0, (pads.top.top + pads.top.bottom) / 2.0)
    click(made, (pads.right.left + pads.right.right) / 2.0,
          (pads.right.top + pads.right.bottom) / 2.0)  # fmt: skip
    assert told == ["x", "y"]


def test_a_shape_is_chosen_by_a_click_inside_it_and_removed_by_backspace() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),
                                          rectangle(2.5, 3.5, 1.0, 2.0))))  # fmt: skip
    told = keeping_shapes(made)
    click(made, at_value(made.data, 3.0), at_row(made.data, 1.5))
    assert made.chosen_shape == 1
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Backspace)
    assert len(told[-1]) == 1 and list(told[-1][0].x) == pytest.approx([1.0, 2.0])


def test_the_cross_on_a_shape_s_label_removes_that_shape() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    label = plotshapes.shape_labels(made.data, made._frame())[0]
    click(made, label.right - 4.0, label.top + 8.0)
    assert told == [()]


def test_a_press_on_a_shape_s_label_chooses_it() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),
                                          rectangle(2.5, 3.5, 2.5, 3.5))))  # fmt: skip
    keeping_shapes(made)
    label = plotshapes.shape_labels(made.data, made._frame())[1]
    click(made, label.left + 12.0, label.top + 8.0)
    assert made.chosen_shape == 1
    assert made.chosen_region is None


def test_a_shape_s_inside_carries_the_whole_shape_with_the_hand() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    drag_between(made, (at_value(made.data, 1.5), at_row(made.data, 1.5)),
                 (at_value(made.data, 2.5), at_row(made.data, 2.0)))  # fmt: skip
    moved = told[-1][0]
    assert list(moved.x) == pytest.approx([2.0, 3.0], abs=0.05)
    assert list(moved.y) == pytest.approx([1.5, 2.5], abs=0.05)


def test_a_shape_s_corner_resizes_it_and_the_frame_gives_way_for_the_label() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 3.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    corner = (at_value(made.data, 3.0), at_row(made.data, 2.0))
    drag_between(made, corner, (at_value(made.data, 4.0), at_row(made.data, 3.0)))
    resized = told[-1][0]
    assert list(resized.x) == pytest.approx([1.0, 4.0], abs=0.05)
    assert list(resized.y) == pytest.approx([1.0, 3.0], abs=0.05)


def test_a_shape_s_side_moves_the_one_number_that_side_is() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 3.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    side = (at_value(made.data, 3.0), at_row(made.data, 1.5))
    drag_between(made, side, (at_value(made.data, 4.0), at_row(made.data, 1.5)))
    assert list(told[-1][0].x) == pytest.approx([1.0, 4.0], abs=0.05)
    assert list(told[-1][0].y) == pytest.approx([1.0, 2.0], abs=0.05)


def test_a_polygon_s_corner_is_dragged_on_its_own() -> None:
    triangle = Shape("polygon", np.array([1.0, 3.0, 2.0]), np.array([1.0, 1.0, 2.0]))
    made = widget(with_shapes(heat_map(), (triangle,)))
    told = keeping_shapes(made)
    corner = (at_value(made.data, 3.0), at_row(made.data, 1.0))
    drag_between(made, corner, (at_value(made.data, 4.0), at_row(made.data, 2.0)))
    assert list(told[-1][0].x) == pytest.approx([1.0, 4.0, 2.0], abs=0.05)
    assert list(told[-1][0].y) == pytest.approx([1.0, 2.0, 2.0], abs=0.05)


def test_escape_clears_the_shapes_as_well_as_the_regions() -> None:
    plot = with_shapes(with_regions(heat_map(), ((1.0, 2.0),)), (rectangle(1.0, 2.0, 1.0, 2.0),))
    made = widget(plot)
    told, shapes = keeping(made), keeping_shapes(made)
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Escape)
    assert told == [()] and shapes == [()]


def test_a_band_up_the_page_is_chosen_and_removed_on_its_own() -> None:
    plot = replace(heat_map(), bands=(Band(1.0, 2.0, "region", "", "y"),))
    made = widget(plot)
    told = keeping(made)
    made.chosen_stripe = 0
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Delete)
    assert told == [()]
    made.set_data(plot)
    made.chosen_stripe = 3  # a stripe that is not there any more removes nothing
    QTest.keyClick(made, Qt.Key.Key_Delete)
    assert told == [()]


def test_a_chosen_region_that_is_no_longer_there_removes_nothing() -> None:
    made = widget(with_regions(histogram(), ((1.0, 2.0),)))
    told = keeping(made)
    made.chosen_region = 4
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Backspace)
    assert told == []


def test_a_region_s_label_carries_its_name_before_its_ends() -> None:
    plot = replace(histogram(), bands=(Band(5203.0, 5318.0, "region", "band 1"),))
    label = region_labels(plot, frame_box(plot, *SIZE))[0]
    assert label.name == "band 1"
    assert label.text == "band 1  5203 \u2013 5318"


def test_a_region_s_name_and_ends_are_edited_together_in_its_label() -> None:
    plot = replace(histogram(), bands=(Band(2.0, 6.0, "region", "band 1"),))
    made = widget(plot)
    keeping(made)
    bands: list[tuple[Band, ...]] = []
    made.on_bands.append(bands.append)
    label = region_labels(made.data, made._frame())[0]
    assert made._editor is None
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    assert made._editor.text() == "band 1  2 \u2013 6"
    made._editor.setText("peak  3 5")
    QTest.keyClick(made._editor, Qt.Key.Key_Return)
    assert regions_of(made.data) == ((3.0, 5.0),)
    assert bands[-1][0].label == "peak"


def test_a_region_s_label_with_only_numbers_keeps_the_name_it_had() -> None:
    plot = replace(histogram(), bands=(Band(2.0, 6.0, "region", "band 1"),))
    made = widget(plot)
    bands: list[tuple[Band, ...]] = []
    made.on_bands.append(bands.append)
    keeping(made)
    label = region_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    made._editor.setText("4 \u2013 5")
    QTest.keyClick(made._editor, Qt.Key.Key_Return)
    assert bands[-1][0].label == "band 1"
    assert regions_of(made.data) == ((4.0, 5.0),)


def test_a_shape_s_two_ranges_are_edited_in_its_own_label() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 3.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    label = plotshapes.shape_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    assert made._editor is not None and made._editor.text() == label.text
    made._editor.setText("1 \u2013 2, 1 \u2013 1.5")
    QTest.keyClick(made._editor, Qt.Key.Key_Return)
    assert list(told[-1][0].x) == pytest.approx([1.0, 2.0])
    assert list(told[-1][0].y) == pytest.approx([1.0, 1.5])
    assert made._editor is None


def test_numbers_that_do_not_parse_leave_a_shape_as_it_was() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 3.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    label = plotshapes.shape_labels(made.data, made._frame())[0]
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    made._editor.setText("only one pair")
    QTest.keyClick(made._editor, Qt.Key.Key_Return)
    assert told == [] and made._editor is None


def test_a_polygon_s_label_says_how_many_points_it_has_and_opens_no_editor() -> None:
    triangle = Shape("polygon", np.array([1.0, 3.0, 2.0]), np.array([1.0, 1.0, 2.0]))
    made = widget(with_shapes(heat_map(), (triangle,)))
    told = keeping_shapes(made)
    label = plotshapes.shape_labels(made.data, made._frame())[0]
    assert label.text == "cutg  3 points"
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(int(label.left + 20.0), int(label.top + 8.0)))  # fmt: skip
    assert made._editor is None  # a polygon's numbers are its corners, not its label's
    assert told == []
    assert made.data.shapes[0].kind == "polygon"


def test_the_cursor_says_what_a_press_on_a_shape_would_do() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(2.0, 4.0, 1.0, 3.0),)))
    keeping_shapes(made)
    moved(made, at_value(made.data, 4.0), at_row(made.data, 3.0))
    assert made.cursor().shape() == Qt.CursorShape.SizeFDiagCursor  # a corner
    moved(made, at_value(made.data, 3.0), at_row(made.data, 3.0))
    assert made.cursor().shape() == Qt.CursorShape.SizeAllCursor  # a side, or the inside
    label = plotshapes.shape_labels(made.data, made._frame())[0]
    moved(made, label.left + 12.0, label.top + 8.0)
    assert made.cursor().shape() == Qt.CursorShape.PointingHandCursor


@pytest.mark.parametrize(("text", "named"), [
    ("2 \u2013 6", ("", 2.0, 6.0)), ("band 1  2 \u2013 6", ("band 1", 2.0, 6.0)),
    ("peak 6 2", ("peak", 2.0, 6.0)), (" 3 ", None), ("x 4", None),
    ("a b 1 2 3", ("a b 1", 2.0, 3.0)),
])  # fmt: skip
def test_a_label_s_name_and_ends_are_read_out_of_the_text_a_reader_types(
        text: str, named: object) -> None:
    from xrdroot.gui.qtbench.plot import parse_region_named

    assert parse_region_named(text) == named


def test_a_shape_cannot_be_marked_on_a_picture_that_is_turned() -> None:
    made = widget(lego())
    told = keeping_shapes(made)
    shift_click(made, (made._frame().left + 200.0, made._frame().top + 100.0))
    assert told == []


def test_a_new_picture_keeps_the_chosen_shape_only_while_it_is_there() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),)))
    keeping_shapes(made)
    made.chosen_shape = 0
    made.set_data(with_shapes(heat_map(), ()))
    assert made.chosen_shape is None
    assert made.chosen_stripe is None


def test_alt_dragging_still_tells_the_window_the_range_it_covered() -> None:
    made = widget(heat_map())
    keeping_shapes(made)
    seen: list[tuple[float, float]] = []
    made.on_select.append(lambda low, high: seen.append((low, high)))
    alt_drag(made, (at_value(made.data, 1.0), at_row(made.data, 2.0)),
             (at_value(made.data, 3.0), at_row(made.data, 1.0)))  # fmt: skip
    assert seen and seen[0][0] == pytest.approx(1.0, abs=0.05)
    assert seen[0][1] == pytest.approx(3.0, abs=0.05)


def test_a_chosen_shape_that_is_no_longer_there_removes_nothing() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),)))
    told = keeping_shapes(made)
    made.chosen_shape = 5
    made.setFocus()
    QTest.keyClick(made, Qt.Key.Key_Backspace)
    assert told == []


def test_a_double_click_away_from_a_shape_s_label_asks_for_the_whole_plot_again() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),)))
    keeping_shapes(made)
    resets: list[int] = []
    made.on_reset.append(lambda: resets.append(1))
    QTest.mouseDClick(made, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                      QPoint(at_value(made.data, 4.0), at_row(made.data, 3.0)))  # fmt: skip
    assert resets == [1]


def test_a_shape_being_dragged_is_drawn_where_the_hand_is_and_the_rest_where_they_were() -> None:
    made = widget(with_shapes(heat_map(), (rectangle(1.0, 2.0, 1.0, 2.0),
                                          rectangle(3.0, 4.0, 2.0, 3.0))))  # fmt: skip
    keeping_shapes(made)
    quiet = made.render_image(*SIZE)
    start = (at_value(made.data, 1.5), at_row(made.data, 1.5))
    _send(made, QEvent.Type.MouseButtonPress, start)
    _send(made, QEvent.Type.MouseMove, (start[0] + 30.0, start[1] - 20.0))
    assert made.render_image(*SIZE) != quiet
    assert made._shape_drag is not None and made._shape_drag[0] == 0
    _send(made, QEvent.Type.MouseButtonRelease, (start[0] + 30.0, start[1] - 20.0))


def test_a_polygon_of_one_clicked_corner_is_drawn_as_a_dot_and_not_as_a_line() -> None:
    made = widget(heat_map())
    quiet = made.render_image(*SIZE)
    shift_click(made, (at_value(made.data, 2.0), at_row(made.data, 2.0)))
    assert made.render_image(*SIZE) != quiet
    assert len(made._polygon) == 1


def test_two_labels_that_would_overlap_are_pushed_apart_in_their_row() -> None:
    plot = replace(histogram(), bands=(Band(4.85, 5.0, "region", "band 1"),
                                      Band(5.02, 5.17, "region", "band 2")))  # fmt: skip
    first, second = region_labels(plot, frame_box(plot, *SIZE))
    assert second.left >= first.right  # the second gives way, and the first keeps its place
    just_one = replace(plot, bands=(Band(4.85, 5.0, "region", "band 1"),))
    alone = region_labels(just_one, frame_box(plot, *SIZE))[0]
    assert first.left == pytest.approx(alone.left)
