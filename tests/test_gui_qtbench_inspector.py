"""The inspector: the cut being typed, the cards of the cuts kept, and the studies under them.

Every guarantee the first window's selection panel made is kept here and moved to a card: the
debounced answer as a cut is typed, its refusal in red, *Keep* and Return, a card per cut with its
switch, its expression, what it keeps and the way to remove it, a drag that moves a cut in the
flow, and the menu that edits, renames, removes and shows what every other cut keeps. What is new
is that the cut's own count is on the card in words and as a bar.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.inspector import (
    CUT_HINT,
    CUT_PLACEHOLDER,
    DEBOUNCE,
    INSPECTOR_WIDTH,
    MIME,
    READS,
    REFUSED,
    START_DISTANCE,
    Card,
    Cards,
    Inspector,
    cursor_text,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no inspector left open for the next test."""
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
    support.shut(held)


@pytest.fixture()
def shown(workbench: Workbench) -> list[Any]:
    """The plots the inspector handed to the pad without booking them - what *N-1* shows."""
    return []


@pytest.fixture()
def inspector(workbench: Workbench, shown: list[Any]) -> Any:
    """The inspector over that workbench, redrawing whenever the workbench says so."""
    made = Inspector(workbench, shown.append, lambda: workbench.plot_data)
    workbench.listeners.append(lambda topic: made.refresh() if topic == "cuts" else None)
    made.resize(INSPECTOR_WIDTH, 900)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def _kept(workbench: Workbench, *cuts: str) -> None:
    """Keep one cut per expression, as a reader would."""
    for at, expression in enumerate(cuts, start=1):
        workbench.try_cut(expression)
        workbench.keep(f"cut {at}")


# -- the cut being typed ---------------------------------------------------------------------


def test_the_box_waits_the_debounce_before_the_cut_is_counted(inspector: Any) -> None:
    assert inspector.timer.interval() == DEBOUNCE and inspector.timer.isSingleShot()
    inspector.box.setText("pt > 20")
    inspector.box.textEdited.emit("pt > 20")
    assert inspector.timer.isActive()
    inspector.timer.timeout.emit()  # the wait the reader sees as "it answers as you type"
    assert inspector.answer.text().startswith("passes ")
    assert inspector.answer.text().endswith("· Return keeps it")
    assert READS in inspector.answer.styleSheet()


def test_a_cut_that_does_not_read_is_the_formula_s_own_sentence_in_red(
    inspector: Any, workbench: Workbench,
) -> None:
    inspector.box.setText("nosuch > 2")
    inspector.timer.timeout.emit()
    assert "nosuch" in inspector.answer.text() and REFUSED in inspector.answer.styleSheet()
    assert workbench.viewer.scratch == ""  # nothing that does not read becomes the selection


def test_an_empty_cut_box_is_not_counted_at_all(inspector: Any, workbench: Workbench) -> None:
    inspector.box.setText("  ")
    inspector.timer.timeout.emit()
    assert inspector.answer.text() == ""


def test_the_box_says_what_to_type_and_what_return_does(inspector: Any) -> None:
    assert inspector.box.placeholderText() == CUT_PLACEHOLDER
    assert inspector.hint.text() == CUT_HINT
    assert inspector.box.accessibleName() == "Try a cut"
    assert inspector.keep_button.accessibleName() == "Keep the cut"


# -- keeping one -----------------------------------------------------------------------------


def test_keep_adds_the_cut_and_empties_the_box(inspector: Any, workbench: Workbench) -> None:
    inspector.box.setText("pt > 20")
    inspector.keep_button.click()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 1"]
    assert inspector.box.text() == "" and len(inspector.cards) == 1


def test_the_return_in_the_cut_box_keeps_it_too(inspector: Any, workbench: Workbench) -> None:
    inspector.box.setText("pt > 20")
    inspector.box.returnPressed.emit()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 1"]


def test_ctrl_l_puts_the_keyboard_in_the_cut_box(inspector: Any) -> None:
    inspector.box.setText("pt > 20")
    inspector.focus_cut()
    assert inspector.box.selectedText() == "pt > 20"


# -- the cards -------------------------------------------------------------------------------


def test_the_height_of_the_cuts_is_the_height_of_the_card_it_now_holds(
    inspector: Any, workbench: Workbench,
) -> None:  # fmt: skip
    """A card is in the panel's height the moment it is made, and not one layout pass later.

    The card is made when the cut is kept, and the panel's height is fixed from the page's size
    hint in the same breath - a page whose new card nobody has shown yet reports a hint without
    it, so the panel used to keep the height it had *before* the card and draw the card cut in
    half by the Fit heading under it. A reader who has kept a cut could not read what it says.
    """
    assert len(inspector.cards) == 0
    assert inspector.scroll.height() == min(inspector.inner.sizeHint().height(),
                                           inspector._cuts_cap())  # fmt: skip
    empty = inspector.scroll.height()
    _kept(workbench, "pt > 20")
    assert len(inspector.cards) == 1
    assert inspector.scroll.height() > empty  # the room the card needs is taken for it
    assert inspector.scroll.height() == min(inspector.inner.sizeHint().height(),
                                           inspector._cuts_cap())  # fmt: skip
    card = inspector.cards[0]
    assert card.geometry().bottom() <= inspector.scroll.viewport().height()  # so it stands whole


def test_a_card_is_a_switch_a_name_an_expression_a_count_and_a_remove(
    inspector: Any, workbench: Workbench,
) -> None:
    _kept(workbench, "pt > 20")
    card = inspector.cards[0]
    row = workbench.cut_rows()[0]
    assert card.switch.isChecked() is True
    assert card.switch.accessibleName() == "the switch of cut 1"
    assert card.name.text() == "cut 1"
    assert card.expression.text() == "pt > 20"
    assert card.count.text() == (f"{row.passed:,} pass · keeps {row.kept:.1%} of what reaches "
                                 f"it · {row.of_total:.1%} of all")  # fmt: skip
    assert card.bar.value() == round(row.kept * 1000)
    assert card.remove.accessibleName() == "remove cut 1"
    assert card.objectName() == "card"


def test_the_switch_turns_a_cut_off_and_the_pad_redraws(
    inspector: Any, workbench: Workbench,
) -> None:
    _kept(workbench, "pt > 20")
    assert len(workbench.plot_data.bars) == 2  # before the cut, and what passes
    inspector.cards[0].switch.setChecked(False)
    support.pump()
    assert workbench.viewer.cuts[0].enabled is False
    assert len(workbench.plot_data.bars) == 1
    inspector.cards[0].switch.setChecked(True)
    support.pump()
    assert workbench.viewer.cuts[0].enabled is True


def test_the_remove_button_takes_the_cut_out_of_the_flow(
    inspector: Any, workbench: Workbench,
) -> None:
    _kept(workbench, "pt > 20", "m > 4")
    inspector.cards[0].remove.click()
    support.pump()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 2"]
    assert len(inspector.cards) == 1


def test_a_cut_that_is_switched_off_is_drawn_off(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20")
    workbench.switch("cut 1", False)
    assert inspector.cards[0].switch.isChecked() is False


def test_the_cards_are_in_the_order_the_flow_reads_in(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20", "m > 4")
    assert [card.name.text() for card in inspector.cards] == ["cut 1", "cut 2"]


def test_the_inspector_is_the_width_the_note_gives(inspector: Any) -> None:
    assert inspector.width() == INSPECTOR_WIDTH == 372


# -- the menu --------------------------------------------------------------------------------


def test_a_card_s_menu_edits_renames_removes_and_shows_the_others(
    inspector: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch, shown: list[Any],
) -> None:
    _kept(workbench, "pt > 20", "m > 4")
    menu = inspector.menu_for("cut 1")
    assert [str(one.text()) for one in menu.actions() if not one.isSeparator()] == [
        "Edit…", "Rename…", "Remove", "Show all the other cuts (1)"]
    _answering(monkeypatch, "pt > 30")
    menu.actions()[0].trigger()
    assert workbench.viewer.cuts[0].expression == "pt > 30"
    _answering(monkeypatch, "harder")
    inspector.menu_for("cut 1").actions()[1].trigger()
    assert [one.name for one in workbench.viewer.cuts] == ["harder", "cut 2"]
    inspector.menu_for("harder").actions()[2].trigger()
    assert [one.name for one in workbench.viewer.cuts] == ["cut 2"]
    inspector.menu_for("cut 2").actions()[4].trigger()
    assert shown and shown[-1].title == "m"


def _answering(monkeypatch: pytest.MonkeyPatch, said: str) -> None:
    """Answer the edit dialog with ``said``, as a reader who typed it would."""
    monkeypatch.setattr("xrdroot.gui.qtbench.inspector.cursor_text",
                        lambda *args, **rest: (said, True))  # fmt: skip


def test_a_dialog_the_reader_cancels_changes_nothing(
    inspector: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _kept(workbench, "pt > 20")
    monkeypatch.setattr("xrdroot.gui.qtbench.inspector.cursor_text",
                        lambda *args, **rest: ("", False))  # fmt: skip
    inspector.menu_for("cut 1").actions()[0].trigger()
    assert workbench.viewer.cuts[0].expression == "pt > 20"


def test_the_menu_of_a_cut_that_is_not_there_is_no_menu(inspector: Any) -> None:
    assert inspector.menu_for("nosuch cut") is None


def test_the_dialog_is_one_question_asked_in_one_place(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QInputDialog.getText",
                        lambda *args, **rest: ("2 * m", True))  # fmt: skip
    assert cursor_text(None, "the cut", "m") == ("2 * m", True)


# -- moving a card in the flow -----------------------------------------------------------------


def test_a_card_dropped_in_the_flow_moves_its_cut(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20", "m > 4")
    inspector.moved("cut 2", 0)
    assert [one.name for one in workbench.viewer.cuts] == ["cut 2", "cut 1"]


def test_a_drop_that_names_no_cut_changes_nothing(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20")
    inspector.moved("", 0)
    assert len(workbench.viewer.cuts) == 1


def test_the_card_area_takes_a_dropped_cut(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20", "m > 4")
    inspector.area.dropEvent(_drop(b"cut 2"))
    assert [one.name for one in workbench.viewer.cuts] == ["cut 2", "cut 1"]


def test_the_card_area_takes_nothing_that_is_not_a_cut(
    inspector: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, "pt > 20")
    straight = _drop(b"cut 1", kind="text/plain")
    inspector.area.dragEnterEvent(straight)
    inspector.area.dropEvent(straight)
    assert straight.taken is False and len(workbench.viewer.cuts) == 1
    welcome = _drop(b"cut 1")
    inspector.area.dragEnterEvent(welcome)
    inspector.area.dragMoveEvent(welcome)
    assert welcome.taken


def test_the_place_a_card_lands_is_the_place_it_was_dropped(
    inspector: Any, workbench: Workbench,
) -> None:  # fmt: skip
    _kept(workbench, "pt > 20", "m > 4")
    support.pump()
    bottom = inspector.cards[-1].geometry().bottom() + 40
    assert inspector.area._landing(bottom) == 2
    assert inspector.area._landing(0.0) == 0


def test_a_card_dragged_far_enough_starts_a_drag(
    inspector: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _kept(workbench, "pt > 20")
    card = inspector.cards[0]
    carried = _dragged(monkeypatch)
    card.mousePressEvent(_press(0, 0))
    card.mouseMoveEvent(_move(START_DISTANCE + 1, 0))
    assert carried == [b"cut 1"]


def test_a_press_that_has_not_travelled_is_not_a_drag(
    inspector: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _kept(workbench, "pt > 20")
    card = inspector.cards[0]
    carried = _dragged(monkeypatch)
    card.mouseMoveEvent(_move(START_DISTANCE + 1, 0))  # no press first: nothing to drag
    card.mousePressEvent(_press(0, 0))
    card.mouseMoveEvent(_move(1, 0))  # too short to mean a drag
    card.mousePressEvent(_right_press())
    assert carried == []


def test_a_card_s_drag_carries_its_cut_s_name(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20")
    made = inspector.cards[0].drag()
    assert bytes(made.mimeData().data(MIME)) == b"cut 1"


def _dragged(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """Watch every drag being started, and answer it as one that was let go nowhere."""
    from PySide6.QtGui import QDrag

    carried: list[bytes] = []

    def exec_drag(made: Any, *rest: Any) -> Any:
        carried.append(bytes(made.mimeData().data(MIME)))
        return None

    monkeypatch.setattr(QDrag, "exec", exec_drag)
    return carried


def _press(x: float, y: float) -> Any:
    """A press of the left button on a card, as Qt hands one over."""
    return _mouse("press", x, y)


def _right_press() -> Any:
    """A press of the right button, which does not begin a drag."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(0, 0), QPointF(0, 0),
                       Qt.MouseButton.RightButton, Qt.MouseButton.RightButton,
                       Qt.KeyboardModifier.NoModifier)  # fmt: skip


def _move(x: float, y: float) -> Any:
    """A mouse move on a card."""
    return _mouse("move", x, y)


def _mouse(kind: str, x: float, y: float) -> Any:
    """A mouse event of one kind at a point."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    held = QEvent.Type.MouseMove if kind == "move" else QEvent.Type.MouseButtonPress
    buttons = Qt.MouseButton.NoButton if kind == "move" else Qt.MouseButton.LeftButton
    return QMouseEvent(held, QPointF(x, y), QPointF(x, y), Qt.MouseButton.LeftButton, buttons,
                       Qt.KeyboardModifier.NoModifier)  # fmt: skip


def _drop(payload: bytes, kind: str = MIME) -> Any:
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


# -- the explorer under the cards -------------------------------------------------------------


def test_an_explorer_with_nothing_fitted_shows_no_card(inspector: Any) -> None:
    assert inspector.explorer.card.isVisible() is False


def test_a_fit_kept_from_a_tile_shows_its_row_in_the_card(
    inspector: Any, workbench: Workbench,
) -> None:  # fmt: skip
    inspector.explored()
    inspector.explorer.timer.timeout.emit()
    while inspector.explorer.pending():
        inspector.explorer.painter.timeout.emit()
    tile = next(one for one in inspector.explorer.tiles if one.attempt.ok)
    inspector.explorer.kept(tile.attempt)
    inspector.explored()
    assert inspector.explorer.card_parts["rows"].rowCount() > 0
    assert inspector.explorer.card.isVisible()


def test_the_inspector_fits_again_when_the_workbench_says_the_plot_moved(
    inspector: Any, workbench: Workbench,
) -> None:  # fmt: skip
    inspector.explored()
    inspector.explorer.timer.timeout.emit()
    assert inspector.explorer.attempts()
    workbench.show("pt")  # another expression is another picture, and another set of fits
    inspector.explored()
    assert inspector.explorer.timer.isActive()  # a refit is queued, and no tile is kept
    inspector.explorer.timer.timeout.emit()
    assert inspector.explorer.attempts()


def test_keep_with_an_empty_box_keeps_nothing(inspector: Any, workbench: Workbench) -> None:
    inspector.keep_button.click()
    assert workbench.viewer.cuts == []
    assert "there is no cut to keep" in workbench.messages[-1]


def test_a_right_click_on_a_card_opens_its_menu(
    inspector: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtCore import QPoint

    _kept(workbench, "pt > 20")
    popped: list[Any] = []
    menu = inspector.menu_for("cut 1")
    monkeypatch.setattr(inspector, "menu_for", lambda name: menu)
    monkeypatch.setattr(menu, "popup", lambda where: popped.append(where))
    inspector.cards[0]._menu(QPoint(2, 2))
    assert popped  # the menu was put on the screen at the pointer
    monkeypatch.setattr(inspector, "menu_for", lambda name: None)
    inspector.cards[0]._menu(QPoint(2, 2))  # a card whose cut has gone offers no menu


def test_a_card_made_on_its_own_paints_and_answers(inspector: Any, workbench: Workbench) -> None:
    _kept(workbench, "pt > 20")
    made = Card(inspector, workbench.cut_rows()[0])
    assert made.name.text() == "cut 1"
    made.close()


def test_the_area_can_be_made_on_its_own() -> None:
    class _Owner:
        cards: ClassVar[list[Any]] = []

        def moved(self, name: str, index: int) -> None:
            self.told = (name, index)

    owner = _Owner()
    made = Cards(owner)
    made.dropEvent(_drop(b"cut 1"))
    assert owner.told == ("cut 1", 0)
    made.close()
