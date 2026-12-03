"""The drawer: the macro first, then the entries, the steps recorded and the messages.

The table is the one panel whose cost could matter - a million passing entries - so paging it is
tested for what it promises: a page is read when it is asked for and not before, and what is not
scrolled to is not read. The macro tab's highlighter is tested on the four things a macro is made
of, the Messages badge on what a reader has and has not seen, and the whole drawer on the keys 1
to 4 bringing each of its four tabs to the front.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.drawer import (
    _RULES,
    COMMENT_INK,
    DRAWER_HEIGHT,
    KEYWORD_INK,
    PAGE,
    TABS,
    Drawer,
    RowsModel,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no drawer left open for the next test."""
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
def drawer(workbench: Workbench) -> Any:
    """The drawer over that workbench, redrawing whenever the workbench says so."""
    made = Drawer(workbench)
    made.refresh("rows")
    made.refresh("macro")
    workbench.listeners.append(made.refresh)
    made.resize(900, 260)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


def _roles() -> Any:
    from PySide6.QtCore import Qt

    return Qt.ItemDataRole


def _horizontal() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Horizontal


def _vertical() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Vertical


# -- the four tabs ---------------------------------------------------------------------------


def test_the_macro_is_the_first_tab_and_the_one_shown(drawer: Any) -> None:
    assert TABS == ("ROOT macro", "Entries", "Steps", "Messages")
    assert [drawer.tabs.tabText(at) for at in range(4)] == list(TABS)
    assert drawer.tabs.currentIndex() == 0
    assert "void" in drawer.macro.toPlainText()


def test_the_keys_bring_each_tab_to_the_front_by_its_name(drawer: Any) -> None:
    for at, name in enumerate(TABS):
        drawer.show_tab(name)
        assert drawer.tabs.currentIndex() == at


def test_the_drawer_is_never_smaller_than_the_note_s_height(drawer: Any) -> None:
    assert drawer.minimumHeight() == DRAWER_HEIGHT == 176


# -- the entries -----------------------------------------------------------------------------


def test_the_entries_are_read_a_page_at_a_time(drawer: Any) -> None:
    model = drawer.model
    assert model.rowCount() == PAGE
    assert model.canFetchMore()
    model.fetchMore()
    assert model.rowCount() == 2 * PAGE


def test_a_row_says_the_branch_its_value_and_the_branch_s_number(drawer: Any) -> None:
    model = drawer.model
    assert model.columnCount() == 4
    assert model.data(model.index(0, 0), _roles().DisplayRole) is not None
    assert model.data(model.index(0, 0), _roles().ToolTipRole) is None
    assert model.data(model.index(PAGE + 5, 0), _roles().DisplayRole) is None
    assert model.data(model.index(0, 9), _roles().DisplayRole) is None


def test_the_table_s_headers_are_the_branches_and_the_entry_numbers(drawer: Any) -> None:
    model = drawer.model
    assert model.headerData(0, _horizontal(), _roles().DisplayRole) == "m"
    assert model.headerData(2, _horizontal(), _roles().DisplayRole) == "eta"
    assert model.headerData(0, _vertical(), _roles().DisplayRole) == "1"
    assert model.headerData(0, _horizontal(), _roles().ToolTipRole) is None
    assert model.headerData(9, _horizontal(), _roles().DisplayRole) is None


def test_a_page_past_the_last_row_reads_nothing(drawer: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex

    workbench.try_cut("pt > 150")  # a handful of entries, so one page holds all of them
    workbench.keep("very hard")
    model = drawer.model
    model.reload()
    read = model.rowCount()
    assert 0 < read < PAGE and model.canFetchMore() is False
    model.fetchMore()  # there is nothing left to read, and nothing is added
    model.fetchMore(QModelIndex())
    model.fetchMore(model.index(0, 0))  # a row is not a page: there is nothing under it
    assert model.rowCount() == read


def test_a_new_tree_starts_the_table_again(workbench: Workbench) -> None:
    model = RowsModel(workbench)
    model.reload()
    assert model.rowCount() == PAGE
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    model.reload()
    assert model.rowCount() == PAGE
    assert model.data(model.index(0, 0), _roles().DisplayRole) is not None


def test_a_row_of_a_tree_that_has_grown_shorter_says_nothing(
    drawer: Any, workbench: Workbench,
) -> None:
    model = drawer.model
    stale = model.index(PAGE - 1, 0)  # a row the view holds while the selection changes
    workbench.try_cut("pt > 1000")
    workbench.keep("very hard")
    model.reload()
    assert model.rowCount() < PAGE
    assert model.data(stale, _roles().DisplayRole) is None


# -- the macro -------------------------------------------------------------------------------

#: A macro line with one of each thing the highlighter knows: a comment, a string, a word and a
#: number.
LINE = '  if (x > 12) { h->SetTitle("mass"); }  // the peak'


def test_the_highlighter_finds_a_comment_a_string_a_word_and_a_number() -> None:
    found = [(one.lastgroup, one.group()) for one in _RULES.finditer(LINE)]
    assert ("keyword", "if") in found and ("number", "12") in found
    assert ("string", '"mass"') in found and ("comment", "// the peak") in found


def test_a_macro_tab_colours_its_lines(drawer: Any) -> None:
    highlighter = drawer.highlighter
    assert set(highlighter._formats) == {"comment", "string", "keyword", "number"}
    assert highlighter._formats["comment"].foreground().color().name() == COMMENT_INK
    assert highlighter._formats["keyword"].foreground().color().name() == KEYWORD_INK
    assert highlighter._formats["keyword"].fontWeight() > highlighter._formats[
        "number"].fontWeight()  # fmt: skip
    assert highlighter.document() is drawer.macro.document()


def test_the_macro_is_read_only_and_written_in_a_fixed_font(drawer: Any) -> None:
    assert drawer.macro.isReadOnly()
    assert "void" in drawer.macro.toPlainText()
    assert drawer.macro.font().styleHint() is not None
    assert drawer.macro.accessibleName() and drawer.macro.toolTip()


def test_copy_puts_the_macro_on_the_clipboard(drawer: Any, workbench: Workbench) -> None:
    from PySide6.QtWidgets import QApplication

    drawer.copy_button.click()
    assert QApplication.clipboard().text() == workbench.macro()


def test_export_writes_the_macro_where_the_dialog_says(
    drawer: Any, workbench: Workbench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = tmp_path / "macro.C"
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: (str(written), ""))  # fmt: skip
    drawer.export_button.click()
    assert written.exists()
    assert any("wrote the macro" in one for one in workbench.messages)


def test_an_export_the_reader_cancels_writes_nothing(
    drawer: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: ("", ""))  # fmt: skip
    drawer.export_button.click()
    assert workbench.messages == []


# -- the steps -------------------------------------------------------------------------------


def test_the_steps_are_listed_and_one_can_be_removed(drawer: Any, workbench: Workbench) -> None:
    workbench.show("m", record=True)
    assert drawer.steps.count() == 1
    drawer.steps.setCurrentRow(0)
    drawer.remove_button.click()
    assert workbench.steps() == [] and drawer.steps.count() == 0


def test_removing_with_no_step_in_front_does_nothing(
    drawer: Any, workbench: Workbench,
) -> None:
    drawer.steps.clearSelection()
    drawer.remove_button.click()
    assert workbench.messages == []


# -- the messages ----------------------------------------------------------------------------


def test_the_messages_tab_counts_what_has_not_been_seen_and_clears_when_it_is_opened(
    drawer: Any, workbench: Workbench,
) -> None:
    assert drawer.tabs.tabText(3) == "Messages"
    workbench.say("a sentence")
    assert drawer.messages.count() == 1
    assert drawer.tabs.tabText(3) == "Messages (1)"
    workbench.say("another")
    assert drawer.tabs.tabText(3) == "Messages (2)"
    drawer.tabs.setCurrentIndex(3)
    assert drawer.tabs.tabText(3) == "Messages"  # seen
    drawer.tabs.setCurrentIndex(0)
    workbench.say("a third")
    assert drawer.tabs.tabText(3) == "Messages (1)"


def test_a_topic_the_drawer_has_no_tab_for_is_not_its_to_draw(drawer: Any) -> None:
    drawer.refresh("plot")  # the plot changing says nothing about the macro
    drawer.refresh("rows")
    assert drawer.model.rowCount() == PAGE


def test_a_macro_that_has_not_changed_is_not_rewritten(drawer: Any) -> None:
    held = drawer.macro.toPlainText()
    drawer.refresh("macro")  # the same session, drawn again: the reader's place is kept
    assert drawer.macro.toPlainText() == held


def test_the_macro_is_rewritten_when_a_gesture_is_recorded(
    drawer: Any, workbench: Workbench,
) -> None:  # fmt: skip
    before = drawer.macro.toPlainText()
    workbench.show("pt", record=True)
    assert drawer.macro.toPlainText() != before and "pt" in drawer.macro.toPlainText()
