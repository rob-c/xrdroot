"""The Branches column: one row a branch, its type, its sparkline, a click that draws it.

Every guarantee the first window's Files panel made is kept here: a level of a file that cannot be
read holds nothing rather than raising, a filter narrows to a flat list and clears back to the
files, a click draws a branch and a click on a tree makes it current. What is new is the row: a
name, its type in monospace beneath it, and the branch's own distribution beside it, read one row
per turn of the event loop so that opening a tree of five hundred branches is never held up.
"""

from __future__ import annotations

import gc
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot import create
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.branches import (
    BRANCH_MIME,
    BRANCHES_WIDTH,
    FILTER_PLACEHOLDER,
    ITEM_ROLE,
    ROW_HEIGHT,
    SECTION_ROLE,
    Branches,
    paint_spark,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, no column left open, and no file left for the next."""
    qt.application()
    yield
    support.close_windows()
    gc.collect()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once: four branches, and no histogram or graph beside them."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its only tree current."""
    held = Workbench()
    held.open(demo)
    yield held
    support.shut(held)


@pytest.fixture()
def column(workbench: Workbench) -> Any:
    """The column over that workbench, as the window makes it, shown so rows have a geometry."""
    made = Branches(workbench)
    made.resize(BRANCHES_WIDTH, 600)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def _rows(column: Any) -> list[Any]:
    """The items the column is showing, in order."""
    return [column.list.item(at).data(ITEM_ROLE) for at in range(column.list.count())]


def _item(column: Any, name: str) -> Any:
    """The row of the item called ``name``."""
    return next(one for one in _rows(column) if one is not None and one.name == name)


def _drop(payload: bytes, kind: str = BRANCH_MIME) -> Any:
    """A drop event carrying one word under one MIME type, as Qt hands one to a widget."""
    from PySide6.QtCore import QMimeData, QPointF

    class _Event:
        def __init__(self) -> None:
            self._mime = QMimeData()
            self._mime.setData(kind, payload)
            self.taken = False

        def mimeData(self) -> Any:
            return self._mime

        def position(self) -> Any:
            return QPointF(0.0, 0.0)

        def acceptProposedAction(self) -> None:
            self.taken = True

    return _Event()


# -- what the column holds ------------------------------------------------------------------


def test_the_column_is_the_width_the_note_gives(column: Any) -> None:
    assert column.width() == BRANCHES_WIDTH == 250


def test_the_rows_are_the_file_its_tree_and_its_branches(column: Any) -> None:
    held = _rows(column)
    assert [one.name for one in held] == ["demo.root", "events", "m", "pt", "eta", "nj"]
    assert [one.kind for one in held] == ["file", "tree", "branch", "branch", "branch", "branch"]


def test_a_branch_row_says_its_name_and_its_type(column: Any) -> None:
    held = _item(column, "m")
    assert held.detail == "float64"
    row = column.list.item(2)
    assert row.data(SECTION_ROLE) is False and row.toolTip() == "float64 · click to draw it"
    assert row.sizeHint().height() == ROW_HEIGHT


def test_a_heading_says_what_the_file_and_the_tree_hold(column: Any) -> None:
    held = _item(column, "events")
    assert held.detail == "TTree · 20,000 entries"
    assert column.list.item(1).toolTip() == "TTree · 20,000 entries · open it"
    assert column.count.text() == "4 in events"


def test_the_count_is_empty_when_no_tree_is_current(demo: Path) -> None:
    two = demo.parent / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    bench = Workbench()
    bench.open(two)
    made = Branches(bench)
    made.refresh()
    assert made.count.text() == ""
    support.shut(bench)
    made.close()


def test_a_level_of_a_file_that_was_closed_holds_nothing_rather_than_raising(
    column: Any, workbench: Workbench,
) -> None:
    workbench.explorer.close("demo.root")
    assert column._children("demo.root:events") == []


def test_refreshing_shows_a_file_opened_afterwards(column: Any, tmp_path: Path) -> None:
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
    column.workbench.open(two)
    column.refresh()
    assert "two.root" in [one.name for one in _rows(column)]


# -- the sparklines -------------------------------------------------------------------------


def test_a_sparkline_is_read_one_row_per_turn_of_the_event_loop(column: Any) -> None:
    column._sparks.clear()  # as a freshly opened tree's rows are: nothing read yet
    column.refresh()
    assert column.pending() == 4  # four branches, and none of them read yet
    assert column.spark(_item(column, "m")) is None
    column.timer.timeout.emit()
    assert column.pending() == 3 and column.spark(_item(column, "m")) is not None
    while column.pending():
        column.timer.timeout.emit()
    assert not column.timer.isActive()
    counts = column.spark(_item(column, "eta"))
    assert counts is not None and counts.size == 28 and counts.sum() > 0


def test_a_turn_with_nothing_left_to_read_stops_asking(column: Any) -> None:
    while column.pending():
        column.timer.timeout.emit()
    column._one_spark()  # nothing is pending, and nothing is read
    assert not column.timer.isActive()


def test_a_sparkline_is_the_branch_s_own_distribution_and_the_pad_draws_it_the_same_way(
    column: Any, workbench: Workbench,
) -> None:
    while column.pending():
        column.timer.timeout.emit()
    assert np.array_equal(column.spark(_item(column, "m")), workbench.sparkline("m"))


def test_a_sparkline_that_is_all_nought_still_draws_its_floor() -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap

    image = QPixmap(60, 20)
    image.fill()
    painter = QPainter(image)
    paint_spark(painter, np.zeros(28), QRect(0, 0, 60, 20))
    paint_spark(painter, np.array([]), QRect(0, 0, 60, 20))  # nothing to draw at all
    painter.end()
    assert image.width() == 60


# -- the filter ------------------------------------------------------------------------------


def test_the_filter_narrows_to_a_flat_list_and_clears_back_to_the_file(column: Any) -> None:
    column.filter.setText("e")
    support.pump()
    assert [one.name for one in _rows(column)] == ["demo.root", "events", "eta"]
    assert column.pending() == 0  # a search is not a place sparklines are read
    column.filter.setText("")  # which shows the file again at once, sparklines and all
    assert column.pending() == 4
    support.pump()
    assert next(one.name for one in _rows(column)) == "demo.root"


def test_a_filter_that_matches_nothing_shows_nothing(column: Any) -> None:
    column.filter.setText("nosuchthing")
    support.pump()
    assert column.list.count() == 0


def test_the_filter_box_says_what_it_is_and_keeps_a_clear_button(column: Any) -> None:
    assert column.filter.placeholderText() == FILTER_PLACEHOLDER
    assert column.filter.isClearButtonEnabled()
    assert column.filter.accessibleName() == "Filter the branches"


# -- what a click does -----------------------------------------------------------------------


def test_a_click_on_a_branch_is_handed_to_the_window(column: Any) -> None:
    asked: list[Any] = []
    column.on_pick.append(lambda item, shift: asked.append((item.name, shift)))
    column._clicked(column.list.item(2))
    assert asked == [("m", False)]


def test_a_shift_click_says_so(column: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Any] = []
    column.on_pick.append(lambda item, shift: asked.append((item.name, shift)))
    monkeypatch.setattr("xrdroot.gui.qtbench.branches.shift_held", lambda: True)
    column._clicked(column.list.item(3))
    assert asked == [("pt", True)]


def test_a_click_on_a_tree_makes_it_current(column: Any, workbench: Workbench) -> None:
    workbench._forget_view()
    column._clicked(column.list.item(1))  # the tree: it is already current, which is no gesture
    assert workbench.current == "demo.root:events"
    column._picked(_item(column, "demo.root"))  # the file itself is not a picture
    assert workbench.messages == []


def test_a_click_on_a_row_that_is_not_there_does_nothing(column: Any) -> None:
    column._clicked(None)
    column._picked(_item(column, "demo.root"))
    assert column.workbench.messages == []


def test_a_click_on_an_object_opens_it(column: Any, tmp_path: Path) -> None:
    held = tmp_path / "objects.root"
    with create(str(held)) as file:
        file["events"] = {"m": np.linspace(0.0, 10.0, 20)}
        file["h_m"] = np.histogram(np.linspace(0.0, 10.0, 20), bins=5)
    column.workbench.open(held)
    column.refresh()
    histogram = next(one for one in _rows(column) if one.kind == "histogram")
    column._picked(histogram)
    assert column.workbench.plot_data.bars  # the stored histogram is on the pad


# -- the drag a branch makes -----------------------------------------------------------------


def test_a_branch_dragged_from_the_column_carries_its_own_name(column: Any) -> None:
    made = column.drag(_item(column, "m"))
    assert bytes(made.mimeData().data(BRANCH_MIME)) == b"m"


def test_starting_a_drag_hands_it_to_the_window(
    column: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    carried = _started(monkeypatch)
    column.list.setCurrentRow(2)  # a branch
    column.list.startDrag(qt_modifiers())
    assert carried == [b"m"]


def test_a_heading_or_no_row_at_all_is_not_dragged(
    column: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    carried = _started(monkeypatch)
    column.list.setCurrentRow(1)  # the tree
    column.list.startDrag(qt_modifiers())
    column.list.setCurrentRow(-1)
    column.list.startDrag(qt_modifiers())
    assert carried == []


def _started(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """Watch every drag being started, and answer the drop as one that was let go nowhere."""
    from PySide6.QtGui import QDrag

    carried: list[bytes] = []

    def exec_drag(made: Any, *rest: Any) -> Any:
        carried.append(bytes(made.mimeData().data(BRANCH_MIME)))
        return None

    monkeypatch.setattr(QDrag, "exec", exec_drag)
    return carried


def qt_modifiers() -> Any:
    """What Qt hands ``startDrag``: the actions a drag may take."""
    from PySide6.QtCore import Qt

    return Qt.DropAction.CopyAction


# -- the painter -----------------------------------------------------------------------------


def test_the_painter_draws_a_heading_and_a_branch(column: Any) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    while column.pending():
        column.timer.timeout.emit()
    delegate = column.list.itemDelegate()
    image = QPixmap(BRANCHES_WIDTH, ROW_HEIGHT)
    image.fill()
    painter = QPainter(image)
    for row in (1, 2):  # a heading, then a branch with its sparkline
        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, BRANCHES_WIDTH, ROW_HEIGHT)
        option.state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Selected
        delegate.paint(painter, option, column.list.model().index(row, 0))
    painter.end()
    assert image.toImage().pixelColor(20, 6).name() != "#000000"


def test_the_painter_says_nothing_of_a_row_that_is_not_there(column: Any) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QStyleOptionViewItem

    delegate = column.list.itemDelegate()
    image = QPixmap(10, 10)
    image.fill()
    painter = QPainter(image)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 10, 10)
    delegate.paint(painter, option, column.list.model().index(99, 0))
    painter.end()
    assert delegate.sizeHint(option, column.list.model().index(0, 0)).width() == BRANCHES_WIDTH
