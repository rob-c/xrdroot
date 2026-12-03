"""The pad pane: the three wells, the four switches, and the region line under the pad.

The pane holds no state of its own beyond what a switch is set to, so the tests check both halves
of that: that a gesture is one workbench call, and that a redraw puts the workbench's own answer
back into the wells and the switches - which is what makes an undo visible rather than merely
effective. Every guarantee the first window's plot pane made is kept here, with a drag that marks
a region where it used to drag a range, and the two-axis rectangle beside it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.branches import BRANCH_MIME
from xrdroot.gui.qtbench.padpane import NONE, SWITCHES, WELLS, PadPane


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no pane left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its tree current and nothing drawn."""
    held = Workbench()
    held.open(demo)
    yield held
    support.shut(held)


@pytest.fixture()
def pane(workbench: Workbench) -> Any:
    """The pane over that workbench, redrawing whenever the workbench says so."""
    made = PadPane(workbench)
    workbench.listeners.append(lambda topic: made.refresh() if topic == "plot" else None)
    made.resize(900, 620)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def _well(pane: Any, axis: str) -> Any:
    """One well's combo box."""
    return pane.wells[axis]


def _drop(payload: bytes, kind: str = BRANCH_MIME) -> Any:
    """A drop event carrying one word under one MIME type, as Qt hands one to a widget."""
    from PySide6.QtCore import QMimeData

    class _Event:
        def __init__(self) -> None:
            self._mime = QMimeData()
            self._mime.setData(kind, payload)
            self.taken = False

        def mimeData(self) -> Any:
            return self._mime

        def acceptProposedAction(self) -> None:
            self.taken = True

    return _Event()


# -- the wells -------------------------------------------------------------------------------


def test_every_well_lists_the_branches_of_the_current_tree(pane: Any) -> None:
    assert list(pane.wells) == list(WELLS) == ["X", "Y", "Z"]
    for axis in WELLS:
        names = [_well(pane, axis).itemText(at) for at in range(_well(pane, axis).count())]
        assert names == [NONE, "m", "pt", "eta", "nj"]
        assert _well(pane, axis).accessibleName() == f"{axis} axis"


def test_a_well_that_holds_nothing_is_the_em_dash(pane: Any, workbench: Workbench) -> None:
    assert pane._axes() == ("", "", "")
    assert workbench.expression == ""


def test_filling_the_x_well_draws_that_branch_and_records_it(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _well(pane, "X").setCurrentIndex(_well(pane, "X").findText("m"))
    pane._well_chosen("X")
    assert workbench.expression == "m" and workbench.steps() == ["plot m"]


def test_choosing_a_branch_fills_x_and_leaves_the_other_wells(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    pane.choose_x("pt")
    pane.choose_x("eta")
    assert pane._axes() == ("eta", "", "") and workbench.expression == "eta"


def test_a_shift_click_adds_the_next_free_axis(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    pane.add_axis("pt")
    assert workbench.axes == ("m", "pt") and pane._axes() == ("m", "pt", "")
    pane.add_axis("eta")
    assert workbench.axes == ("m", "pt", "eta")
    pane.add_axis("nj")  # every well is full, so the node is the one that gives way
    assert workbench.axes == ("m", "nj", "eta")


def test_a_branch_already_across_is_not_added_again(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    pane.add_axis("m")
    assert workbench.axes == ("m",)  # and nothing was drawn a second time


def test_a_well_can_be_emptied_and_the_picture_drawn_without_it(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    pane.add_axis("pt")
    pane._emptied("Y")
    assert pane._axes() == ("m", "", "") and workbench.axes == ("m",)


def test_a_branch_dropped_on_a_well_fills_it(pane: Any, workbench: Workbench) -> None:
    dropped = _drop(b"eta")
    _well(pane, "X").dropEvent(dropped)
    assert dropped.taken and pane._axes() == ("eta", "", "")
    assert workbench.axes == ("eta",)


def test_a_branch_dropped_on_the_up_axis_of_nothing_is_refused_in_a_sentence(
    pane: Any, workbench: Workbench,
) -> None:
    pane._wells_showing()
    _well(pane, "Y").dropEvent(_drop(b"eta"))
    assert workbench.axes == () and workbench.messages[-1]


def test_a_well_is_welcome_to_a_branch_and_to_nothing_else(pane: Any) -> None:
    branch = _drop(b"eta")
    _well(pane, "Y").dragEnterEvent(branch)
    _well(pane, "Y").dragMoveEvent(branch)
    assert branch.taken
    other = _drop(b"eta", kind="text/plain")
    other.taken = False
    _well(pane, "Z").dragEnterEvent(other)
    _well(pane, "Z").dropEvent(other)
    assert other.taken is False and pane._axes() == ("", "", "")


def test_a_branch_the_tree_does_not_name_can_still_be_dropped_on_a_well(
    pane: Any, workbench: Workbench,
) -> None:
    _well(pane, "X").dropEvent(_drop(b"sqrt(m)"))
    assert pane._axes() == ("sqrt(m)", "", "")


# -- the switches ----------------------------------------------------------------------------


def test_the_four_switches_are_the_note_s_own(pane: Any) -> None:
    assert [label for _key, label, _tip in SWITCHES] == ["Log y", "Grid", "Stats", "Before cuts"]
    for _key, label, tooltip in SWITCHES:
        assert pane.switches[_key].accessibleName() == label
        assert pane.switches[_key].toolTip() == tooltip
    assert pane.switches["stats"].isChecked()


def test_log_y_is_the_workbench_s_own_scale(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    pane.switches["log_y"].setChecked(True)
    assert workbench.log_y is True and pane.plot.data.log_y is True


def test_the_log_box_follows_the_menu_when_the_menu_sets_the_scale(
    pane: Any, workbench: Workbench,
) -> None:
    workbench.set_log_y(True)
    assert pane.switches["log_y"].isChecked()
    workbench.set_log_y(False)
    assert pane.switches["log_y"].isChecked() is False


def test_grid_and_stats_are_the_pad_s_own_options(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    pane.switches["grid"].setChecked(True)
    pane.switches["stats"].setChecked(False)
    assert pane.plot._grid is True and pane.plot._stats is False
    assert workbench.steps() == ["plot m"]  # a way of painting is not a step of the macro


def test_before_cuts_takes_the_before_histogram_off_the_pad(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    pane.choose_x("m")
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    assert [bars.style for bars in pane.plot.data.bars] == ["before", "data"]
    pane.switches["before"].setChecked(False)
    assert [bars.style for bars in pane.plot.data.bars] == ["data"]
    pane.switches["before"].setChecked(True)
    assert [bars.style for bars in pane.plot.data.bars] == ["before", "data"]


# -- a drag marks a region -------------------------------------------------------------------


def _region(pane: Any, low: float = 4.5, high: float = 5.5) -> None:
    """Drag across the pad, as a hand marks a region: there is no mode to be in first."""
    start, end = support.frame_middle(pane.plot, low, high)
    support.drag(pane.plot, start, end)


def test_a_drag_across_the_pad_marks_a_region_on_the_expression(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    pane.choose_x("m")
    _region(pane)
    assert [one.name for one in workbench.regions] == ["band 1"]
    assert workbench.regions[0].low == pytest.approx(4.5, abs=0.05)
    assert workbench.selection is None  # a drag is a region, and no longer a range


def test_a_second_drag_marks_a_second_and_the_line_says_what_both_hold(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    pane.choose_x("m")
    _region(pane, 4.0, 4.4)
    _region(pane, 5.6, 6.0)
    assert len(workbench.regions) == 2
    assert pane.regionline.isVisible()
    assert pane.regionline.count.text().startswith("2 regions · ")
    assert pane.regionline.cut.text() == workbench.region_cut
    assert "m" in pane.regionline.cut.text() and "||" in pane.regionline.cut.text()


def test_the_region_line_stands_under_the_pad(pane: Any) -> None:
    down = pane.layout()
    assert down.itemAt(down.count() - 1).widget() is pane.regionline
    assert pane.regionline.parent() is pane


def test_the_line_s_four_buttons_are_the_workbench_s_own_gestures(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    _region(pane, 4.0, 4.4)
    _region(pane, 5.6, 6.0)
    pane.regionline.buttons["only"].click()
    assert [one.name for one in workbench.viewer.cuts] == ["m regions"]
    pane.regionline.buttons["clear"].click()
    assert workbench.regions == ()


def test_escape_in_the_pad_takes_every_region_off(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    _region(pane)
    assert workbench.regions
    pane.plot.on_escape[0]()  # what Escape in the pad calls
    assert workbench.regions == () and pane.regionline.isVisible() is False


def test_a_region_belongs_to_its_expression_and_not_to_the_picture(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    _region(pane)
    pane.choose_x("pt")
    assert workbench.regions == () and pane.regionline.isVisible() is False
    pane.choose_x("m")
    assert [one.name for one in workbench.regions] == ["band 1"]  # still there, and drawn
    assert pane.regionline.isVisible()


def test_a_drag_reads_its_count_and_its_cut_before_the_button_is_let_go(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """The line under the pad follows the edge as it moves, and the drag stays one step.

    A reader dragging a band is looking at the numbers it stands for, so the count and the cut
    are read while the mouse moves - from the bars already drawn and from the same cut the
    workbench writes - and nothing is marked, recorded or replayed until the button is released.
    """
    pane.choose_x("m")
    support.pump()
    start, end = support.frame_middle(pane.plot, 4.0, 6.0)
    macro, steps = workbench.macro(), len(workbench.viewer.session.steps)
    points = [*[_at(pane.plot, value, start.y()) for value in (4.6, 5.2, 5.8)], end]
    reads = _dragged(pane, start, points)
    assert len(set(reads)) == len(points)  # four movements, four readings
    assert all(count.startswith("1 region · ") for count, _cut in reads)
    assert "m &&" in reads[-1][1]  # the cut is the one the band now stands for
    assert reads[-1][1] != reads[0][1]  # and it moved with the hand, not once at the end
    assert workbench.regions == ()  # nothing is marked while the button is down
    assert workbench.macro() == macro  # nor replayed: the macro is the same line for line
    assert len(workbench.viewer.session.steps) == steps  # nor is a step added
    QTest.mouseRelease(pane.plot, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)


def test_the_drag_is_marked_once_and_only_when_the_button_is_let_go(
    pane: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """One drag is one region, one undo entry and the cut the line was already showing."""
    pane.choose_x("m")
    support.pump()
    start, end = support.frame_middle(pane.plot, 4.0, 6.0)
    points = [_at(pane.plot, value, start.y()) for value in (4.6, 5.2, 6.0)]
    reads = _dragged(pane, start, points)
    QTest.mouseRelease(pane.plot, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    support.pump()  # fmt: skip
    assert [one.name for one in workbench.regions] == ["band 1"]
    assert pane.regionline.cut.text() == reads[-1][1]
    assert pane.regionline.cut.text() == workbench.region_cut
    workbench.undo()  # the drag is one entry on the undo stack, and one is all it is
    assert workbench.regions == ()


def test_the_note_about_a_bin_goes_when_the_mouse_leaves_the_pad(pane: Any) -> None:
    """A note left behind names a bin that is not under the mouse any more."""
    pane.choose_x("m")
    support.pump()
    start, _end = support.frame_middle(pane.plot, 4.5, 5.5)
    pane.plot.mouseMoveEvent(_moving(start))
    assert pane.toolTip() and pane.plot.toolTip()
    pane.plot.leaveEvent(_left())
    assert pane.toolTip() == "" and pane.plot.toolTip() == ""


def test_the_note_goes_when_the_menu_over_the_pad_opens(pane: Any) -> None:
    """A click that opens a menu takes the pad's note with it: the menu is where the eye is."""
    told: list[float] = []
    pane.on_data_click.append(lambda x, where: told.append(x))
    pane.choose_x("m")
    support.pump()
    pane.plot.mouseMoveEvent(_moving(support.on_the_data(pane.plot, 5.0)))
    assert pane.toolTip()
    support.click(pane.plot, support.on_the_data(pane.plot, 5.0))
    assert told and pane.toolTip() == "" and pane.plot.toolTip() == ""


def test_a_click_on_the_data_is_the_explorer_s_menu(pane: Any, workbench: Workbench) -> None:
    told: list[tuple[float, Any]] = []
    pane.on_data_click.append(lambda x, where: told.append((x, where)))
    pane.choose_x("m")
    support.pump()
    support.click(pane.plot, support.on_the_data(pane.plot, 5.0))
    assert len(told) == 1 and told[0][0] == pytest.approx(5.0, abs=0.2)


def test_the_background_fit_on_the_line_is_the_explorer_s_gesture(pane: Any) -> None:
    asked: list[str] = []
    pane.regionline.on_fit.append(lambda: asked.append("fitted"))
    pane.regionline.buttons["background"].click()
    assert asked == ["fitted"]


def test_a_rectangle_on_two_expressions_is_the_box_selection(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    pane.add_axis("pt")
    support.drag(pane.plot, _corner(pane, 4.0, 10.0), _corner(pane, 6.0, 30.0))
    assert workbench.box_selection is not None
    assert workbench.box_selection.across[0] == pytest.approx(4.0, abs=0.1)


def test_a_rectangle_the_pad_no_longer_has_is_not_a_selection(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    pane._boxed(None)  # what a redraw in the middle of a drag leaves of a rectangle
    assert workbench.box_selection is None


def _corner(pane: Any, across: float, up: float) -> Any:
    """The point on the pad where two data values meet."""
    from PySide6.QtCore import QPoint

    from xrdroot.gui.qtbench.plot import frame_box, scales_for

    box = frame_box(pane.plot.data, pane.plot.width(), pane.plot.height())
    xs, ys = scales_for(pane.plot.data, box)
    return QPoint(round(xs.to_pixel(across)), round(ys.to_pixel(up)))


def test_drawing_another_expression_lets_the_selection_go(
    pane: Any, workbench: Workbench,
) -> None:
    pane.choose_x("m")
    workbench.select(4.5, 5.5)
    assert workbench.selection is not None
    pane.choose_x("pt")  # a range belongs to the expression it was dragged on
    assert workbench.selection is None and workbench.expression == "pt"

# -- what a redraw shows, and what a study hands over ----------------------------------------


def test_a_double_click_shows_the_whole_axis_again(pane: Any, workbench: Workbench) -> None:
    pane.choose_x("m")
    _region(pane)
    pane.regionline.buttons["zoom"].click()
    assert workbench.binning[0] is not None
    pane.plot.on_reset[0]()  # what a double click calls
    assert workbench.binning == (None, None, None)


def test_a_double_click_with_nothing_drawn_draws_nothing(pane: Any, workbench: Workbench) -> None:
    pane.plot.on_reset[0]()
    assert workbench.messages == []


def test_a_plot_the_workbench_hands_over_is_shown_without_being_booked(
    pane: Any, workbench: Workbench,
) -> None:
    from xrdroot.gui.bench.plotdata import PlotData

    pane.display(PlotData(title="the others", entries=3))
    assert pane.plot.data.title == "the others"
    assert workbench.steps() == []


def test_the_picture_is_the_pad_at_the_size_it_is_on_screen(pane: Any) -> None:
    picture = pane.picture()
    assert picture.width() == pane.plot.width() and picture.height() == pane.plot.height()


def test_the_hover_sentence_becomes_the_pane_s_tooltip(pane: Any) -> None:
    import re

    pane.choose_x("m")
    support.pump()
    start, _end = support.frame_middle(pane.plot, 4.5, 5.5)
    pane.plot.mouseMoveEvent(_moving(start))
    assert re.fullmatch(r"[-\d,.e+]+ \u2013 [-\d,.e+]+:  [-\d,.e+]+ \u00b1 [-\d,.e+]+",
                        pane.toolTip())  # fmt: skip


def _moving(where: Any) -> Any:
    """A mouse-move event at a point, as Qt would hand one to a widget."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(QEvent.Type.MouseMove, QPointF(where), QPointF(where),
                       Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                       Qt.KeyboardModifier.NoModifier)  # fmt: skip


def _left() -> Any:
    """The event Qt hands a widget when the mouse goes off it."""
    from PySide6.QtCore import QEvent

    return QEvent(QEvent.Type.Leave)


def _at(plot: Any, value: float, down: float) -> Any:
    """The point on the pad at a value of the horizontal axis, at the height given."""
    from PySide6.QtCore import QPoint

    from xrdroot.gui.qtbench.plot import frame_box, scales_for

    box = frame_box(plot.data, plot.width(), plot.height())
    xs, _ys = scales_for(plot.data, box)
    return QPoint(round(xs.to_pixel(value)), round(down))


def _dragged(pane: Any, start: Any, points: list[Any]) -> list[tuple[str, str]]:
    """Press at ``start``, move through ``points``, and read the line after each movement."""
    QTest.mousePress(pane.plot, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    reads: list[tuple[str, str]] = []
    for where in points:
        QTest.mouseMove(pane.plot, where)
        reads.append((pane.regionline.count.text(), pane.regionline.cut.text()))
    return reads


def test_the_pane_says_what_a_click_and_a_drag_do(pane: Any) -> None:
    assert "drag" in pane.plot.toolTip() and pane.plot.accessibleName() == "The pad"
