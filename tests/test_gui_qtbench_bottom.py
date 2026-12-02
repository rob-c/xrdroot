"""The bottom dock: the rows a page at a time, the macro coloured, the steps and the messages.

The table is the one panel whose cost could matter - a million passing entries - so paging it is
tested for what it promises: a page is read when it is asked for and not before, and what is not
scrolled to is not read. The macro tab's highlighter is tested on the four things a macro is made
of, and the Messages badge on what a reader has and has not seen.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import qtbenchsupport as support
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.bottom import (
    _RULES,
    COMMENT_INK,
    KEYWORD_INK,
    PAGE,
    BottomDock,
    RowsModel,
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
    """The bottom dock over that workbench, redrawing whenever the workbench says so."""
    made = BottomDock(workbench)
    made.refresh("rows")
    made.refresh("macro")
    workbench.listeners.append(made.refresh)
    made.resize(600, 220)
    made.show()
    support.pump()
    yield made
    made.close()
    support.pump()


def _roles() -> Any:
    from PySide6.QtCore import Qt

    return Qt.ItemDataRole


# -- the rows ------------------------------------------------------------------------------


def test_the_rows_are_read_a_page_at_a_time(dock: Any) -> None:
    model = dock.model
    assert model.rowCount() == PAGE  # the first page, and nothing past it
    assert model.canFetchMore()
    model.fetchMore()
    assert model.rowCount() == 2 * PAGE


def test_a_row_says_the_branch_its_value_and_the_branch_s_number(dock: Any) -> None:
    model = dock.model
    assert model.columnCount() == 4
    assert model.data(model.index(0, 0), _roles().DisplayRole) is not None
    assert model.data(model.index(0, 0), _roles().ToolTipRole) is None
    assert model.data(model.index(PAGE + 5, 0), _roles().DisplayRole) is None
    assert model.data(model.index(0, 9), _roles().DisplayRole) is None


def test_the_table_s_headers_are_the_branches_and_the_entry_numbers(dock: Any) -> None:
    model = dock.model
    assert model.headerData(0, _horizontal(), _roles().DisplayRole) == "m"
    assert model.headerData(2, _horizontal(), _roles().DisplayRole) == "eta"
    assert model.headerData(0, _vertical(), _roles().DisplayRole) == "1"
    assert model.headerData(0, _horizontal(), _roles().ToolTipRole) is None
    assert model.headerData(9, _horizontal(), _roles().DisplayRole) is None


def test_a_page_past_the_last_row_reads_nothing(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtCore import QModelIndex

    workbench.try_cut("pt > 150")  # a handful of entries, so one page holds all of them
    workbench.keep("very hard")
    model = dock.model
    model.reload()
    read = model.rowCount()
    assert 0 < read < PAGE and model.canFetchMore() is False
    model.fetchMore()  # there is nothing left to read, and nothing is added
    model.fetchMore(QModelIndex())
    model.fetchMore(model.index(0, 0))  # a row is not a page: there is nothing under it
    assert model.rowCount() == read


def _horizontal() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Horizontal


def _vertical() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Vertical


def test_a_new_tree_starts_the_table_again(workbench: Workbench) -> None:
    model = RowsModel(workbench)
    model.reload()
    assert model.rowCount() == PAGE
    workbench.try_cut("pt > 20")
    workbench.keep("hard")
    model.reload()
    assert model.rowCount() == PAGE
    assert model.data(model.index(0, 0), _roles().DisplayRole) is not None


# -- the macro -----------------------------------------------------------------------------

#: A macro line with one of each thing the highlighter knows: a comment, a string, a word and a
#: number.
LINE = '  if (x > 12) { h->SetTitle("mass"); }  // the peak'


def test_the_highlighter_finds_a_comment_a_string_a_word_and_a_number() -> None:
    found = [(one.lastgroup, one.group()) for one in _RULES.finditer(LINE)]
    assert ("keyword", "if") in found and ("number", "12") in found
    assert ("string", '"mass"') in found and ("comment", "// the peak") in found


def test_a_macro_tab_colours_its_lines(dock: Any) -> None:
    highlighter = dock.highlighter
    assert set(highlighter._formats) == {"comment", "string", "keyword", "number"}
    assert highlighter._formats["comment"].foreground().color().name() == COMMENT_INK
    assert highlighter._formats["keyword"].foreground().color().name() == KEYWORD_INK
    assert highlighter._formats["keyword"].fontWeight() > highlighter._formats[
        "number"].fontWeight()  # fmt: skip
    assert highlighter.document() is dock.macro.document()


def test_the_macro_is_read_only_and_written_in_a_fixed_font(dock: Any) -> None:
    assert dock.macro.isReadOnly()
    assert "void" in dock.macro.toPlainText()
    assert dock.macro.font().styleHint() is not None


def test_copy_puts_the_macro_on_the_clipboard(dock: Any, workbench: Workbench) -> None:
    from PySide6.QtWidgets import QApplication

    dock.copy_button.click()
    assert QApplication.clipboard().text() == workbench.macro()


def test_export_writes_the_macro_where_the_dialog_says(
    dock: Any, workbench: Workbench, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = tmp_path / "macro.C"
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: (str(written), ""))  # fmt: skip
    dock.export_button.click()
    assert written.exists()
    assert any("wrote the macro" in one for one in workbench.messages)


def test_an_export_the_reader_cancels_writes_nothing(
    dock: Any, workbench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getSaveFileName",
                        lambda *args, **rest: ("", ""))  # fmt: skip
    dock.export_button.click()
    assert workbench.messages == []


# -- the steps -----------------------------------------------------------------------------


def test_the_steps_are_listed_and_one_can_be_removed(dock: Any, workbench: Workbench) -> None:
    dock.workbench.activate("demo.root:events/m")
    workbench.show("m", record=True)
    assert dock.steps.count() == 1
    dock.steps.setCurrentRow(0)
    dock.remove_button.click()
    assert workbench.steps() == [] and dock.steps.count() == 0


def test_removing_with_no_step_in_front_does_nothing(
    dock: Any, workbench: Workbench,
) -> None:
    dock.steps.clearSelection()
    dock.remove_button.click()
    assert workbench.messages == []


# -- the messages --------------------------------------------------------------------------


def test_the_messages_tab_counts_what_has_not_been_seen_and_clears_when_it_is_opened(
    dock: Any, workbench: Workbench,
) -> None:
    assert dock.tabs.tabText(3) == "Messages"
    workbench.say("a sentence")
    assert dock.messages.count() == 1
    assert dock.tabs.tabText(3) == "Messages (1)"
    workbench.say("another")
    assert dock.tabs.tabText(3) == "Messages (2)"
    dock.tabs.setCurrentIndex(3)
    assert dock.tabs.tabText(3) == "Messages"  # seen
    dock.tabs.setCurrentIndex(0)
    workbench.say("a third")
    assert dock.tabs.tabText(3) == "Messages (1)"


def test_a_topic_the_dock_has_no_tab_for_is_not_its_to_draw(dock: Any) -> None:
    dock.refresh("plot")  # the plot changing says nothing about the macro
    dock.refresh("rows")
    assert dock.model.rowCount() == PAGE


def test_a_row_of_a_tree_that_has_grown_shorter_says_nothing(
    dock: Any, workbench: Workbench,
) -> None:
    model = dock.model
    stale = model.index(PAGE - 1, 0)  # a row the view is holding while the selection changes
    workbench.try_cut("pt > 1000")
    workbench.keep("very hard")
    model.reload()
    assert model.rowCount() < PAGE
    assert model.data(stale, _roles().DisplayRole) is None
