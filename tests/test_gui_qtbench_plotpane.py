"""The plot pane: the welcome page, the boxes that say what to draw, and the bar a drag lights.

The pane holds no state of its own beyond what a box was given, so the tests check both halves
of that: that a gesture is one workbench call, and that a redraw puts the workbench's own answer
back into the boxes - which is what makes an undo visible rather than merely effective.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.plotpane import AUTOMATIC, PlotPane


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no window left open for the next test."""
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
    held.close_file()  # the file goes with the test that opened it


@pytest.fixture()
def pane(workbench: Workbench) -> Any:
    """The centre of the window over that workbench, shown so that its widgets have a size."""
    made = PlotPane(workbench)
    workbench.listeners.append(lambda _topic: made.refresh())  # what the window does for it
    made.resize(*support.PANE_SIZE)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


# -- the welcome page ----------------------------------------------------------------------


def test_the_welcome_page_is_the_centre_until_a_tree_is_current(workbench: Workbench) -> None:
    workbench.close_file()
    pane = PlotPane(workbench)
    pane.refresh()
    assert pane.stack.currentIndex() == 0
    assert pane.open_button.text() == "Open a ROOT file…"
    assert pane.demo_button.text() == "Open the demo file"


def test_the_welcome_page_offers_the_three_gestures_in_order(pane: Any) -> None:
    from xrdroot.gui.qtbench.plotpane import STEPS

    assert STEPS == ("1. Click a branch to see it.",
                     "2. Drag across the plot to cut or fit.",
                     "3. Watch the ROOT macro write itself below.")


def test_the_welcome_page_asks_for_a_file_a_demo_or_a_recent_one(pane: Any) -> None:
    asked: list[str] = []
    pane.on_open.append(lambda: asked.append("open"))
    pane.on_demo.append(lambda: asked.append("demo"))
    pane.on_path.append(lambda path: asked.append(path))
    pane.open_button.click()
    pane.demo_button.click()
    pane.recent_label.linkActivated.emit("/tmp/data.root")
    assert asked == ["open", "demo", "/tmp/data.root"]


def test_the_recent_files_are_links_and_an_empty_list_says_so(pane: Any) -> None:
    pane.show_recent([])
    assert pane.recent_label.text() == "no file has been opened here yet"
    pane.show_recent(["/data/one.root", "/data/two.root"])
    assert 'href="/data/one.root"' in pane.recent_label.text()
    assert "two.root" in pane.recent_label.text()


# -- the boxes -----------------------------------------------------------------------------


def test_the_binning_boxes_say_automatic_until_something_is_typed(pane: Any) -> None:
    assert pane.bins.placeholderText() == AUTOMATIC
    assert pane.low.placeholderText() == AUTOMATIC and pane.high.placeholderText() == AUTOMATIC


def test_the_expression_box_completes_the_branches_of_the_tree(
    pane: Any, workbench: Workbench,
) -> None:
    workbench.activate("demo.root:events/m")
    pane.expression.editTextChanged.emit("p")
    assert "pt" in pane.completer.model().stringList()
    pane.expression.editTextChanged.emit("TMath::L")
    assert "TMath::Log" in pane.completer.model().stringList()


def test_plot_draws_what_the_boxes_say_and_records_it(pane: Any, workbench: Workbench) -> None:
    pane.expression.setCurrentText("m")
    pane.bins.setText("20")
    pane.low.setText("0")
    pane.high.setText("10")
    pane.plot_button.click()
    assert len(pane.plot.data.bars[-1].values) == 20
    assert workbench.binning == (20, 0.0, 10.0)
    assert workbench.steps() == ["plot m"]  # the button is the gesture that records
    assert pane.bins.text() == "20" and pane.low.text() == "0"


def test_the_return_in_the_expression_box_draws_too(pane: Any, workbench: Workbench) -> None:
    pane.expression.setCurrentText("pt")
    pane.expression.lineEdit().returnPressed.emit()
    assert workbench.expression == "pt" and workbench.steps() == ["plot pt"]


def test_a_binning_that_is_not_a_number_is_a_sentence_not_a_plot(
    pane: Any, workbench: Workbench,
) -> None:
    pane.expression.setCurrentText("m")
    pane.bins.setText("many")
    pane.plot_button.click()
    assert "'many' is not one" in workbench.messages[-1]  # the sentence, not a traceback
    assert workbench.steps() == []


def test_log_y_is_the_workbench_s_own_scale(pane: Any, workbench: Workbench) -> None:
    pane.expression.setCurrentText("m")
    pane.plot_button.click()
    pane.log_y.setChecked(True)
    assert workbench.log_y is True
    assert pane.plot.data.log_y is True


def test_a_double_click_shows_the_whole_axis_again(pane: Any, workbench: Workbench) -> None:
    pane.expression.setCurrentText("m")
    pane.bins.setText("10")
    pane.plot_button.click()
    start, end = support.frame_middle(pane.plot, 4.5, 5.5)
    support.drag(pane.plot, start, end)
    pane.zoom_button.click()
    assert workbench.binning[0] == 10
    pane.plot.on_reset[0]()  # what a double click calls
    assert workbench.binning == (None, None, None)
    assert pane.bins.text() == "" and pane.low.text() == ""


def test_a_double_click_with_nothing_drawn_draws_nothing(pane: Any, workbench: Workbench) -> None:
    pane.plot.on_reset[0]()
    assert workbench.messages == []


# -- the selection bar ---------------------------------------------------------------------


def test_the_bar_is_shown_only_while_a_range_is_selected(pane: Any, workbench: Workbench) -> None:
    pane.expression.setCurrentText("m")
    pane.plot_button.click()
    assert pane.bar.isVisible() is False
    start, end = support.frame_middle(pane.plot, 4.5, 5.5)
    support.drag(pane.plot, start, end)
    assert pane.bar.isVisible() and workbench.selection is not None
    pane.plot.on_escape[0]()  # what Escape in the plot calls
    assert pane.bar.isVisible() is False


def test_fit_and_side_bands_are_what_the_study_panel_means(pane: Any) -> None:
    asked: list[str] = []
    pane.on_fit.append(lambda: asked.append("fit"))
    pane.on_sideband.append(lambda: asked.append("bands"))
    pane.fit_button.click()
    pane.sideband_button.click()
    assert asked == ["fit", "bands"]


def test_a_plot_the_workbench_hands_over_is_shown_without_being_booked(
    pane: Any, workbench: Workbench,
) -> None:
    from xrdroot.gui.bench.plotdata import PlotData

    pane.display(PlotData(title="the others", entries=3))
    assert pane.plot.data.title == "the others"
    assert workbench.steps() == []


def test_the_picture_is_the_plot_at_the_size_it_is_on_screen(pane: Any) -> None:
    picture = pane.picture()
    assert picture.width() == pane.plot.width() and picture.height() == pane.plot.height()


def test_the_hover_sentence_becomes_the_pane_s_tooltip(pane: Any, workbench: Workbench) -> None:

    workbench.activate("demo.root:events/m")
    pane.refresh()
    start, _end = support.frame_middle(pane.plot, 4.5, 5.5)
    event = _moving(start)
    pane.plot.mouseMoveEvent(event)
    # the pad writes ROOT's own sentence for a bin: its two edges, then its content and error
    assert re.fullmatch(r"[-\d,.e+]+ \u2013 [-\d,.e+]+:  [-\d,.e+]+ \u00b1 [-\d,.e+]+",
                        pane.toolTip())  # fmt: skip


def _moving(where: Any) -> Any:
    """A mouse-move event at a point, as Qt would hand one to a widget."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(QEvent.Type.MouseMove, QPointF(where), QPointF(where),
                       Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                       Qt.KeyboardModifier.NoModifier)


def test_an_expression_that_drew_something_is_kept_in_the_box(pane: Any) -> None:
    pane.expression.setCurrentText("m")
    pane.plot_button.click()
    assert pane.expression.findText("m") >= 0  # one arrow key away the second time
    pane.plot_button.click()
    assert pane.expression.count() == 1  # and kept once, however often it is drawn
    pane.expression.setCurrentText("nosuchbranch")
    pane.plot_button.click()
    assert pane.expression.findText("nosuchbranch") < 0  # a refusal is not worth keeping


def test_the_log_box_follows_the_workbench_when_the_menu_sets_the_scale(
    pane: Any, workbench: Workbench,
) -> None:
    workbench.set_log_y(True)  # the View menu's own entry, which the box has to show
    assert pane.log_y.isChecked()
    workbench.set_log_y(False)
    assert pane.log_y.isChecked() is False
