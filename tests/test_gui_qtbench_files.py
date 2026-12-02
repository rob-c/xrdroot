"""The Files dock: a level read only when it is opened, a click that draws, a filter that finds.

The model is what Qt asks, so the tests ask it what Qt would: how many rows a level has before
and after it is fetched, what a cell says under each role, what the parent of a branch is - and
they check the one promise the panel makes, that a file of a thousand keys is one row until
somebody looks inside it.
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
from xrdroot.gui.qtbench.files import (
    HEADINGS,
    KEY_ROLE,
    KIND_ICONS,
    FilesDock,
    FilesModel,
)


@pytest.fixture(autouse=True)
def _windows_closed() -> Any:
    """One application for the process, and no dock left open for the next test."""
    qt.application()
    yield
    support.close_windows()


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
    held.close_file()  # the file goes with the test that opened it


@pytest.fixture()
def dock(workbench: Workbench) -> Any:
    """The Files dock over that workbench, as the window makes it."""
    made = FilesDock(workbench)
    made.refresh()
    yield made
    made.close()
    support.pump()


def _horizontal() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Horizontal


def _vertical() -> Any:
    from PySide6.QtCore import Qt

    return Qt.Orientation.Vertical


def _roles() -> Any:
    from PySide6.QtCore import Qt

    return Qt.ItemDataRole


# -- what the model says ------------------------------------------------------------------


def test_a_file_is_one_row_until_its_keys_are_asked_for(workbench: Workbench) -> None:
    model = FilesModel(workbench)  # a model of its own, which no view has expanded
    assert model.rowCount() == 1 and model.hasChildren()
    index = model.index(0, 0)
    assert model.data(index, _roles().DisplayRole) == "demo.root"
    assert model.rowCount(index) == 0  # nothing has been looked inside it yet
    assert model.canFetchMore(index)
    model.fetchMore(index)
    assert model.rowCount(index) == 1
    assert model.canFetchMore(index) is False


def test_a_branch_reports_its_type_its_tree_and_that_it_draws(dock: Any) -> None:
    model = dock.model
    index = support.index_of(model, support.DEMO_MASS)
    assert model.data(index, _roles().DisplayRole) == "m"
    assert "click to draw it" in model.data(index, _roles().ToolTipRole)
    assert model.data(index, KEY_ROLE) == support.DEMO_MASS
    assert model.data(model.index(index.row(), 1, index.parent()),
                      _roles().DisplayRole) == "float64"  # fmt: skip
    assert model.hasChildren(index) is False


def test_a_level_two_down_is_reached_by_its_parent(dock: Any) -> None:
    model = dock.model
    index = support.index_of(model, support.DEMO_MASS)
    above = model.parent(index)
    assert model.data(above, _roles().DisplayRole) == "events"
    assert model.data(model.parent(above), _roles().DisplayRole) == "demo.root"
    assert model.parent(model.parent(above)).isValid() is False
    assert model.rowCount(index) == 0  # a branch holds nothing, so it has no rows to show


def test_the_two_column_headings_and_no_row_numbers(dock: Any) -> None:
    model = dock.model
    assert model.columnCount() == len(HEADINGS) == 2
    assert model.headerData(0, _horizontal(), _roles().DisplayRole) == "Name"
    assert model.headerData(5, _horizontal(), _roles().DisplayRole) is None
    assert model.headerData(0, _horizontal(), _roles().ToolTipRole) is None  # only a display
    assert model.headerData(0, _vertical(), _roles().DisplayRole) is None  # no row numbers


def test_a_row_is_selectable_and_nothing_else(dock: Any) -> None:
    from PySide6.QtCore import Qt

    flags = dock.model.flags(dock.model.index(0, 0))
    assert flags & Qt.ItemFlag.ItemIsEnabled and flags & Qt.ItemFlag.ItemIsSelectable
    assert not flags & Qt.ItemFlag.ItemIsEditable


def test_the_first_column_carries_the_picture_of_the_kind(dock: Any) -> None:
    from PySide6.QtCore import Qt

    model = dock.model
    index = support.index_of(model, support.DEMO_MASS)
    assert model.data(index, Qt.ItemDataRole.DecorationRole) is not None
    assert model.data(index, Qt.ItemDataRole.TextAlignmentRole) is None
    assert model.data(model.index(0, 1), Qt.ItemDataRole.DisplayRole) == "ROOT file · 1 key"
    assert model.data(model.index(5, 0), 0) is None  # a row that is not there


def test_every_kind_a_file_holds_has_a_picture() -> None:
    assert set(KIND_ICONS) == {"file", "directory", "tree", "branch", "histogram", "graph",
                              "object"}  # fmt: skip


def test_a_level_of_a_file_that_was_closed_holds_nothing_rather_than_raising(
    workbench: Workbench, dock: Any,
) -> None:
    model = dock.model
    index = support.index_of(model, "demo.root:events")
    workbench.explorer.close("demo.root")
    model.fetchMore(index)  # the level is gone: nothing is read and nothing raises
    assert model.rowCount(index) == 0


def test_the_empty_index_is_no_item(dock: Any) -> None:
    from PySide6.QtCore import QModelIndex

    model = dock.model
    assert model.item_at(QModelIndex()) is None
    assert model.parent(QModelIndex()).isValid() is False
    assert model.index(99, 0).isValid() is False
    model.fetchMore(QModelIndex())  # the files themselves are not a level to open
    assert model.canFetchMore(QModelIndex()) is False


def test_a_level_is_read_once_and_a_second_ask_holds_what_was_read(dock: Any) -> None:
    model = dock.model
    tree = support.index_of(model, "demo.root:events")
    model.fetchMore(tree)
    read = model.rowCount(tree)
    model.fetchMore(tree)  # the level is already read, so the file is not read again
    assert model.rowCount(tree) == read
    assert model.rowCount(model.index(0, 1, tree)) == 0  # a second column has no rows of its own


def test_a_row_that_holds_nothing_is_not_opened_again(dock: Any) -> None:
    model = dock.model
    branch = support.index_of(model, support.DEMO_MASS)
    model.fetchMore(branch)  # a leaf has no level, so there is nothing to read
    assert model.rowCount(branch) == 0


# -- the filter box -----------------------------------------------------------------------


def test_the_filter_shows_the_matches_flat_and_the_files_again_when_cleared(dock: Any) -> None:
    dock.filter.setText("e")
    support.pump()
    model = dock.model
    assert model.canFetchMore() is False  # a flat list, not a tree to open
    names = [model.data(model.index(row, 0)) for row in range(model.rowCount())]
    assert names == ["demo.root", "events", "eta"]  # the file is a match by name too
    assert model.hasChildren(model.index(0, 0)) is False
    assert model.rowCount(model.index(0, 0)) == 0  # a match holds nothing inside it here
    dock.filter.setText("")
    support.pump()
    assert model.rowCount() == 1


def test_a_filter_that_matches_nothing_shows_nothing(dock: Any) -> None:
    dock.filter.setText("nosuchthing")
    support.pump()
    assert dock.model.rowCount() == 0


# -- what a click does --------------------------------------------------------------------


def test_single_click_draws_a_branch_and_double_click_opens_a_tree(
    dock: Any, workbench: Workbench,
) -> None:
    branch = support.index_of(dock.model, support.DEMO_MASS)
    dock._clicked(branch)
    assert workbench.expression == "m"
    workbench._forget_view()
    dock._doubled(support.index_of(dock.model, "demo.root:events"))
    dock._doubled(branch)  # a branch is drawn, not opened: a double click on it changes nothing
    assert workbench.current == "demo.root:events"


def test_a_click_on_something_that_is_not_drawn_does_nothing(
    tmp_path: Path, dock: Any,
) -> None:
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    dock.workbench.open(two)
    dock.refresh()
    root = dock.model.index(0, 0)
    dock._clicked(root)  # the file itself is not a picture
    dock._clicked(dock.model.index(1, 0))
    assert dock.workbench.expression == ""


def test_refreshing_the_dock_shows_a_file_opened_afterwards(dock: Any, tmp_path: Path) -> None:
    two = tmp_path / "two.root"
    with create(str(two)) as held:
        held["first"] = {"m": np.linspace(0.0, 10.0, 20)}
        held["second"] = {"m": np.linspace(0.0, 5.0, 10)}
    dock.workbench.open(two)
    dock.refresh()
    assert dock.model.rowCount() == 2


def test_the_dock_is_a_filter_box_over_a_tree(dock: Any) -> None:
    assert dock.filter.placeholderText() == "filter…"
    assert dock.view.model() is dock.model
    assert dock.view.isHeaderHidden() is False
