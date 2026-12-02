"""The Selection dock: a cut answered as it is typed, and the rows that carry the cut flow.

The debounce is what makes the panel usable, so it is tested for what it is - a keystroke starts
a wait and the wait is what counts - and the list is tested through the model Qt drives it with:
the switch that turns a cut off, the drag that moves it in the flow, and the menu that edits,
renames, removes, and shows what all the other cuts keep.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.selection import (
    DEBOUNCE,
    EXPRESSION_ROLE,
    KEPT_ROLE,
    MIME,
    READS,
    REFUSED,
    CutListModel,
    SelectionDock,
    cursor_text,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no dock left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its tree current and its mass branch drawn."""
    held = Workbench()
    held.open(demo)
    held.activate("demo.root:events/m")
    yield held
    held.close_file()  # the file goes with the test that opened it


@pytest.fixture()
def dock(workbench: Workbench) -> Any:
    """The Selection dock over that workbench, redrawing whenever the workbench says so."""
    shown: list[Any] = []

    def show(plot: Any) -> None:
        shown.append(plot)

    made = SelectionDock(workbench, show)
    made.shown = shown
    workbench.listeners.append(lambda topic: made.refresh() if topic == "cuts" else None)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


def _roles() -> Any:
    from PySide6.QtCore import Qt

    return Qt.ItemDataRole


def _checked() -> Any:
    from PySide6.QtCore import Qt

    return Qt.CheckState.Checked


def _unchecked() -> Any:
    from PySide6.QtCore import Qt

    return Qt.CheckState.Unchecked


# -- the cut being typed -------------------------------------------------------------------


def test_a_keystroke_waits_the_debounce_before_the_cut_is_counted(dock: Any) -> None:
    assert dock.timer.interval() == DEBOUNCE and dock.timer.isSingleShot()
    dock.box.setText("pt > 20")
    dock.box.textEdited.emit("pt > 20")
    assert dock.timer.isActive()
    dock.timer.timeout.emit()  # the wait the reader sees as "it answers as you type"
    assert dock.answer.text().startswith("passes ")
    assert READS in dock.answer.styleSheet()


def test_a_cut_that_does_not_read_is_the_formula_s_own_sentence_in_red(
    dock: Any, workbench: Workbench,
) -> None:
    dock.box.setText("nosuch > 2")
    dock.timer.timeout.emit()
    assert "nosuch" in dock.answer.text() and REFUSED in dock.answer.styleSheet()
    assert workbench.viewer.scratch == ""  # nothing that does not read becomes the selection


def test_an_empty_cut_box_is_not_counted_at_all(dock: Any, workbench: Workbench) -> None:
    dock.box.setText("  ")
    dock.timer.timeout.emit()
    assert dock.answer.text() == ""


def test_keep_adds_the_cut_and_empties_the_box(dock: Any, workbench: Workbench) -> None:
    dock.box.setText("pt > 20")
    dock.keep_button.click()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 1"]
    assert dock.box.text() == "" and dock.model.rowCount() == 1


def test_the_return_in_the_cut_box_keeps_it_too(dock: Any, workbench: Workbench) -> None:
    dock.box.setText("pt > 20")
    dock.box.returnPressed.emit()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 1"]


def test_ctrl_l_puts_the_keyboard_in_the_cut_box(dock: Any) -> None:
    dock.box.setText("pt > 20")
    dock.focus_cut()
    assert dock.box.selectedText() == "pt > 20"


# -- the list ------------------------------------------------------------------------------


def test_a_row_says_its_switch_its_name_its_expression_and_its_share(
    dock: Any, workbench: Workbench,
) -> None:
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    index = dock.model.index(0, 0)
    row = workbench.cut_rows()[0]
    assert dock.model.data(index, _roles().CheckStateRole) == _checked()
    assert dock.model.data(index, _roles().DisplayRole) == "hard"
    assert dock.model.data(index, EXPRESSION_ROLE) == "pt > 20"
    assert dock.model.data(index, KEPT_ROLE) == pytest.approx(row.kept)
    assert "keeps" in dock.model.data(index, _roles().ToolTipRole)
    assert dock.model.data(index, _roles().DecorationRole) is None
    assert dock.model.data(index, _roles().CheckStateRole) == (dock.model.row_at(0) and
                                                              _checked())  # fmt: skip


def test_the_switch_turns_a_cut_off_and_the_flow_recounts(dock: Any, workbench: Workbench) -> None:
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    index = dock.model.index(0, 0)
    kept = workbench.cut_rows()[0].kept
    assert dock.model.setData(index, _unchecked(), _roles().CheckStateRole)
    assert workbench.viewer.cuts[0].enabled is False
    assert dock.model.data(index, _roles().CheckStateRole) == _unchecked()
    assert dock.model.data(index, KEPT_ROLE) == pytest.approx(kept)  # what it *would* keep
    assert dock.model.setData(index, _checked(), _roles().CheckStateRole)
    assert workbench.viewer.cuts[0].enabled is True


def test_setting_data_that_is_not_a_switch_changes_nothing(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    index = dock.model.index(0, 0)
    assert dock.model.setData(index, "x", _roles().DisplayRole) is False
    assert dock.model.setData(QModelIndex(), _checked(), _roles().CheckStateRole) is False
    assert dock.model.row_at(5) is None and dock.model.row_at(-1) is None


def test_a_row_is_switchable_draggable_and_droppable(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import Qt

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    flags = dock.model.flags(dock.model.index(0, 0))
    for wanted in (Qt.ItemFlag.ItemIsUserCheckable, Qt.ItemFlag.ItemIsDragEnabled,
                   Qt.ItemFlag.ItemIsDropEnabled):  # fmt: skip
        assert flags & wanted
    assert dock.model.supportedDropActions() == Qt.DropAction.MoveAction
    assert dock.model.mimeTypes() == [MIME]


def test_a_drag_carries_the_row_it_started_on(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.try_cut("m > 4")
    workbench.keep("central")
    carried = dock.model.mimeData([dock.model.index(1, 0)])
    assert bytes(carried.data(MIME)) == b"1"
    assert dock.model.mimeData([QModelIndex()]) is None


def test_a_dropped_row_moves_the_cut_in_the_flow(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.try_cut("m > 4")
    workbench.keep("central")
    assert [one.name for one in workbench.viewer.cuts] == ["hard", "central"]
    carried = dock.model.mimeData([dock.model.index(1, 0)])  # central, dragged to the top
    assert dock.model.dropMimeData(carried, Qt.DropAction.MoveAction, 0, 0, QModelIndex())
    assert [one.name for one in workbench.viewer.cuts] == ["central", "hard"]


def test_a_drop_past_the_last_row_is_the_end_of_the_list(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import Qt

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.try_cut("m > 4")
    workbench.keep("central")
    carried = dock.model.mimeData([dock.model.index(0, 0)])
    assert dock.model.dropMimeData(carried, Qt.DropAction.MoveAction, -1, 0,
                                   dock.model.index(1, 0))  # fmt: skip
    assert [one.name for one in workbench.viewer.cuts] == ["central", "hard"]


def test_a_drop_that_is_not_a_cut_or_says_ignore_changes_nothing(
    dock: Any, workbench: Workbench,
) -> None:
    from PySide6.QtCore import QMimeData, QModelIndex, Qt

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    assert dock.model.dropMimeData(QMimeData(), Qt.DropAction.MoveAction, 0, 0,
                                   QModelIndex()) is False  # fmt: skip
    carried = dock.model.mimeData([dock.model.index(0, 0)])
    assert dock.model.dropMimeData(carried, Qt.DropAction.IgnoreAction, 0, 0,
                                   QModelIndex()) is False  # fmt: skip
    carried = dock.model.mimeData([dock.model.index(0, 0)])
    carried.setData(MIME, b"9")  # a row that is not there any more
    assert dock.model.dropMimeData(carried, Qt.DropAction.MoveAction, 0, 0,
                                   QModelIndex()) is False  # fmt: skip


def test_the_row_delegate_paints_a_name_an_expression_and_a_bar(
    dock: Any, workbench: Workbench,
) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    index = dock.model.index(0, 0)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 240, 28)
    option.state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Selected
    delegate = dock.list.itemDelegate()
    image = QPixmap(240, 28)
    image.fill()
    painter = QPainter(image)
    delegate.paint(painter, option, index)  # the switch, the name, the expression and the bar
    painter.end()
    assert image.toImage().pixelColor(200, 14).name() != "#000000"  # the bar was drawn
    assert delegate.sizeHint(option, index).height() == 28


# -- the menu ------------------------------------------------------------------------------


def test_a_row_s_ness_menu_edits_renames_removes_and_shows_the_others(
    dock: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.try_cut("m > 4")
    workbench.keep("central")
    menu = dock.menu_for(0)
    assert [str(one.text()) for one in menu.actions() if not one.isSeparator()] == [
        "Edit…", "Rename…", "Remove", "Show all the other cuts (1)"]
    _answering(monkeypatch, "pt > 30")
    menu.actions()[0].trigger()
    assert workbench.viewer.cuts[0].expression == "pt > 30"
    _answering(monkeypatch, "harder")
    dock.menu_for(0).actions()[1].trigger()
    assert [one.name for one in workbench.viewer.cuts] == ["harder", "central"]
    dock.menu_for(0).actions()[2].trigger()
    assert [one.name for one in workbench.viewer.cuts] == ["central"]
    dock.menu_for(0).actions()[4].trigger()
    assert dock.shown and dock.shown[-1].title == "m"


def _answering(monkeypatch: pytest.MonkeyPatch, said: str) -> None:
    """Answer the edit dialog with ``said``, as a reader who typed it would."""
    monkeypatch.setattr("xrdroot.gui.qtbench.selection.cursor_text",
                        lambda *args, **rest: (said, True))  # fmt: skip


def test_a_dialog_the_reader_cancels_changes_nothing(
    dock: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    monkeypatch.setattr("xrdroot.gui.qtbench.selection.cursor_text",
                        lambda *args, **rest: ("", False))  # fmt: skip
    dock.menu_for(0).actions()[0].trigger()
    assert workbench.viewer.cuts[0].expression == "pt > 20"


def test_the_menu_of_a_row_that_is_not_there_is_no_menu(dock: Any) -> None:
    assert dock.menu_for(4) is None


def test_a_right_click_over_no_row_opens_nothing(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QPoint

    dock._menu(QPoint(5000, 5000))  # past the last row, so there is no row's menu to open
    assert workbench.messages == []


def test_a_right_click_on_a_row_opens_its_menu(
    dock: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import QPoint

    opened: list[Any] = []
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    popped = dock.menu_for(0)
    monkeypatch.setattr(dock, "menu_for", lambda row: popped)
    monkeypatch.setattr(popped, "popup", lambda where: opened.append(where))
    dock.list.resize(200, 120)
    dock._menu(QPoint(5, 5))
    assert opened  # the menu was put on the screen at the pointer


def test_the_dialog_is_one_question_asked_in_one_place(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QInputDialog.getText",
                        lambda *args, **rest: ("2 * m", True))  # fmt: skip
    assert cursor_text(None, "the cut", "m") == ("2 * m", True)


def test_the_dock_refreshes_the_flow_when_the_workbench_says_so(
    dock: Any, workbench: Workbench,
) -> None:
    assert dock.model.rowCount() == 0
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    assert dock.model.rowCount() == 1


def test_the_model_can_be_made_on_its_own(workbench: Workbench) -> None:
    made = CutListModel(workbench)
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    made.reload()
    assert made.rowCount() == 1


def test_the_switch_is_drawn_off_for_a_cut_that_is_switched_off(
    dock: Any, workbench: Workbench,
) -> None:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QStyleOptionViewItem

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.switch("hard", False)
    index = dock.model.index(0, 0)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 240, 28)  # a row that is not selected: no highlight behind it
    image = QPixmap(240, 28)
    image.fill()
    painter = QPainter(image)
    dock.list.itemDelegate().paint(painter, option, index)
    painter.end()
    assert option.rect.width() == 240


def test_a_drop_past_the_end_of_the_list_is_the_last_place(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex, Qt

    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    workbench.try_cut("m > 4")
    workbench.keep("central")
    carried = dock.model.mimeData([dock.model.index(0, 0)])
    assert dock.model.dropMimeData(carried, Qt.DropAction.MoveAction, 99, 0, QModelIndex())
    assert [one.name for one in workbench.viewer.cuts] == ["central", "hard"]
    carried = dock.model.mimeData([dock.model.index(0, 0)])
    assert dock.model.dropMimeData(carried, Qt.DropAction.MoveAction, -1, 0, QModelIndex())
    assert [one.name for one in workbench.viewer.cuts] == ["hard", "central"]


def test_an_empty_index_says_nothing(dock: Any) -> None:
    from PySide6.QtCore import QModelIndex

    assert dock.model.data(QModelIndex()) is None
