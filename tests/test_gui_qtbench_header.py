"""The header: the file, the tree, the Draw box and the four buttons.

The Draw box is the one place an expression is typed, so what is checked is the promise it makes:
``TTree::Draw``'s own argument, completed from the tree, drawn on Return, recorded as a step, and
put back by an undo. The buttons are checked for being one workbench call each and nothing else.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

import qtbenchsupport as support
from xrdroot import create
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.header import HEADER_HEIGHT, NO_TREE, PLACEHOLDER, Header


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no header left open for the next test."""
    qt.application()
    yield
    support.close_windows()


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return support.demo_file(tmp_path_factory.mktemp("demo"))


@pytest.fixture()
def workbench(demo: Path) -> Workbench:
    """A workbench over the demo file, its only tree current and nothing drawn."""
    held = Workbench()
    held.open(demo)
    yield held
    held.close_file()


@pytest.fixture()
def header(workbench: Workbench) -> Any:
    """The header over that workbench, redrawing whenever the workbench says so."""
    made = Header(workbench)
    workbench.listeners.append(lambda _topic: made.refresh())
    made.resize(1200, HEADER_HEIGHT)
    made.show()
    made.refresh()
    support.pump()
    yield made
    made.close()
    support.pump()


def test_the_header_is_the_height_the_note_gives(header: Any) -> None:
    assert header.height() == HEADER_HEIGHT == 48


def test_the_crumb_says_the_file_and_the_tree(header: Any) -> None:
    assert header.file_name.text() == "demo.root"
    assert header.tree_name.text() == "events"


def test_the_crumb_says_so_when_no_tree_is_current(demo: Path) -> None:
    """A file of two trees used to leave none current and the crumb empty; it now opens on the
    larger of them, so the file that has no tree to name is one holding only a histogram."""
    bare = demo.parent / "crumb-bare.root"
    with create(str(bare)) as held:
        held["h"] = np.histogram(np.linspace(0.0, 10.0, 20), bins=5)
    held_bench = Workbench()
    held_bench.open(bare)
    made = Header(held_bench)
    made.refresh()
    assert made.tree_name.text() == NO_TREE and made.file_name.text() == ""
    held_bench.close_file("crumb-bare.root")
    made.close()


def test_the_draw_box_is_root_s_own_argument_with_a_placeholder(header: Any) -> None:
    assert header.draw.lineEdit().placeholderText() == PLACEHOLDER
    assert header.draw.accessibleName() == "Draw"
    assert "TTree::Draw" in header.draw.toolTip()


def test_a_typed_expression_draws_when_return_is_pressed(header: Any, workbench: Workbench) -> None:
    header.draw.setCurrentText("m")
    assert header.pressed() is True
    assert workbench.axes == ("m",) and workbench.steps() == ["plot m"]


def test_two_expressions_are_drawn_as_the_draw_box_writes_them(
    header: Any, workbench: Workbench,
) -> None:
    header.draw.setCurrentText("pt:m")
    assert header.pressed() is True
    assert workbench.axes == ("m", "pt")  # ROOT's order: z:y:x, so m is across
    assert workbench.chart == "COLZ"


def test_the_return_key_in_the_box_is_the_same_gesture(header: Any, workbench: Workbench) -> None:
    header.draw.setCurrentText("pt")
    header.draw.lineEdit().returnPressed.emit()
    assert workbench.expression == "pt" and workbench.steps() == ["plot pt"]


def test_an_empty_box_draws_nothing(header: Any, workbench: Workbench) -> None:
    header.draw.setCurrentText("   ")
    assert header.pressed() is False
    assert workbench.steps() == [] and workbench.messages == []


def test_an_expression_that_drew_joins_the_box_and_one_that_did_not_does_not(
    header: Any,
) -> None:
    header.draw.setCurrentText("m")
    header.pressed()
    header.pressed()
    assert header.draw.findText("m") >= 0 and header.draw.count() == 1
    header.draw.setCurrentText("nosuchbranch")
    header.pressed()
    assert header.draw.findText("nosuchbranch") < 0


def test_the_box_completes_the_branches_and_the_maths_functions(header: Any) -> None:
    header.draw.editTextChanged.emit("p")
    assert "pt" in header.completer.model().stringList()
    header.draw.editTextChanged.emit("TMath::L")
    assert "TMath::Log" in header.completer.model().stringList()


def test_the_four_buttons_are_plain_names_and_tooltips(header: Any) -> None:
    for button in (header.undo, header.redo, header.save_pass, header.export):
        assert button.accessibleName() and button.toolTip()
    said = [header.undo.text(), header.redo.text(), header.save_pass.text(), header.export.text()]
    assert said == ["Undo", "Redo", "Save pass…", "Export ROOT macro…"]
    assert header.export.objectName() == "primary"


def test_each_button_asks_the_window_and_does_nothing_itself(
    header: Any, workbench: Workbench,
) -> None:  # fmt: skip
    told: list[str] = []
    header.undo.setEnabled(True)
    header.redo.setEnabled(True)
    header.on_undo.append(lambda: told.append("undo"))
    header.on_redo.append(lambda: told.append("redo"))
    header.on_save_pass.append(lambda: told.append("pass"))
    header.on_export.append(lambda: told.append("export"))
    for button in (header.undo, header.redo, header.save_pass, header.export):
        button.click()
    assert told == ["undo", "redo", "pass", "export"]
    assert workbench.messages == []


def test_undo_and_redo_are_greyed_until_there_is_something_to_do(
    header: Any, workbench: Workbench,
) -> None:
    assert header.undo.isEnabled() is False and header.redo.isEnabled() is False
    workbench.show("m", record=True)
    assert header.undo.isEnabled() is True
    workbench.undo()
    assert header.redo.isEnabled() is True


def test_a_redraw_puts_the_workbench_s_own_expression_back_in_the_box(
    header: Any, workbench: Workbench,
) -> None:
    workbench.show("pt", record=True)
    assert header.draw.currentText() == "pt"
    workbench.undo()
    header.refresh()
    assert header.draw.currentText() == ""


def test_the_keyboard_goes_to_the_box_and_what_is_there_is_selected(header: Any) -> None:
    header.draw.setCurrentText("pt:m")
    header.focus_draw()
    assert header.draw.lineEdit().selectedText() == "pt:m"
