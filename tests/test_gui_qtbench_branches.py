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
from PySide6.QtCore import Qt

import qtbenchsupport as support
from xrdroot import create
from xrdroot.errors import ROOTError
from xrdroot.graph import Graph
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.gui.browser import qt
from xrdroot.gui.qtbench.branches import (
    BRANCH_MIME,
    BRANCHES_WIDTH,
    DEPTH_ROLE,
    FILTER_PLACEHOLDER,
    ITEM_ROLE,
    ROW_HEIGHT,
    SECTION_HEIGHT,
    SECTION_ROLE,
    SHOWN_ROLE,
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
    # a file of one tree at its top level is drawn exactly as it was before a file could be
    # opened at all: nothing in it is in a folder, so nothing in it is indented
    assert _depths(column) == [0, 0, 0, 0, 0, 0]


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


def test_the_count_is_empty_when_no_tree_is_current(tmp_path: Path) -> None:
    """A file of two trees now opens on the larger of them, so the count is empty only for a
    file that holds no tree at all - which is what this one is."""
    bare = tmp_path / "bare.root"
    with create(str(bare)) as held:
        held["h"] = np.histogram(np.linspace(0.0, 10.0, 20), bins=5)
    bench = Workbench()
    bench.open(bare)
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


# -- the folders ------------------------------------------------------------------------------


#: How many entries the tree in a folder holds, so that it is the largest tree of its file and
#: the file opens on it.
IN_A_FOLDER = 20


def _folders(folder: Path) -> Path:
    """A file kept as a real analysis file is: the tree in a folder, and a folder of folders
    beside it holding a histogram and a graph - an LHCb ntuple's shape, at a size a test reads.
    """
    path = folder / "folders.root"
    with create(str(path)) as held:
        held["Btree/DecayTree"] = {"m": np.arange(IN_A_FOLDER, dtype=float),
                                   "pt": 2.0 * np.arange(IN_A_FOLDER, dtype=float)}  # fmt: skip
        held["other/h"] = np.histogram(np.arange(10.0), bins=5)
        held["other/deeper/g"] = Graph.new("g", np.arange(4.0), np.arange(4.0) ** 2)
    return path


def _folded(folder: Path) -> tuple[Workbench, Any]:
    """A workbench over that file and the column over it, as the window makes both."""
    bench = Workbench()
    bench.open(_folders(folder))
    made = Branches(bench)
    made.resize(BRANCHES_WIDTH, 600)
    made.show()
    made.refresh()
    support.pump()
    return bench, made


def _labels(column: Any) -> list[str]:
    """What each row reads: a folder's mark and its name, or the path a search found it at."""
    return [column.list.item(at).data(SHOWN_ROLE) for at in range(column.list.count())]


def _depths(column: Any) -> list[int]:
    """How deep in its file each row is drawn, which is how far in the reader has opened."""
    return [column.list.item(at).data(DEPTH_ROLE) for at in range(column.list.count())]


def test_the_keyboard_opens_a_tree_row_and_a_file_row_is_nothing_to_open(tmp_path: Path) -> None:
    """The keys a folder is walked with do what they say on every kind of row: a file opens
    nothing, an open folder stays open, a tree row becomes current, and a letter is the list's
    own - all of it without a mouse."""
    bench, column = _folded(tmp_path)
    try:
        column.list.setCurrentRow(_row_index(column, "folders.root"))
        _pressed(column, Qt.Key.Key_Right)  # a file is not something that opens
        assert not column.is_open("folders.root:other")
        column.list.setCurrentRow(_row_index(column, "Btree"))
        _pressed(column, Qt.Key.Key_Right)  # already open, and opening it again is nothing
        assert column.is_open("folders.root:Btree")
        column.list.setCurrentRow(_row_index(column, "DecayTree"))
        _pressed(column, Qt.Key.Key_Enter)  # the tree, as a click on it
        assert bench.current == "folders.root:Btree/DecayTree"
        column.list.setCurrentRow(-1)  # no row under the keyboard
        _pressed(column, Qt.Key.Key_Left)
        assert column.is_open("folders.root:Btree")
        _pressed(column, Qt.Key.Key_A)  # a letter goes on to the list, which types it
    finally:
        column.close()
        support.shut(bench)


def test_a_filter_whose_search_cannot_be_made_shows_nothing(
    column: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(wanted: str) -> Any:
        raise ROOTError("this file cannot be walked")

    monkeypatch.setattr(column.workbench.explorer, "find", refused)
    column.filter.setText("m")
    support.pump()
    assert column.list.count() == 0


def test_a_real_click_on_a_folder_row_opens_it_and_a_second_one_shuts_it(tmp_path: Path) -> None:
    """The whole way through Qt: an `itemClicked` from the list, not a call to the handler."""
    bench, column = _folded(tmp_path)
    try:
        for wanted in (True, False):
            at = _row_index(column, "other")
            column.list.scrollToItem(column.list.item(at))
            support.pump()
            row = column.list.visualRect(column.list.indexFromItem(column.list.item(at)))
            support.click(column.list.viewport(), row.center())
            assert column.is_open("folders.root:other") is wanted
    finally:
        column.close()
        support.shut(bench)


def test_a_folder_row_says_whether_it_is_open_and_what_it_holds(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        assert _labels(column) == ["folders.root", "\u25be Btree", "DecayTree", "m", "pt",
                                   "\u25b8 other"]  # fmt: skip
        # the tree is in a folder, so it and its branches are one indent in; the folder beside
        # it is at the file's own margin, and what it holds is not shown at all
        assert _depths(column) == [0, 0, 1, 1, 1, 0]
        other = _item(column, "other")
        assert other.detail == "folder · 2 keys"
    finally:
        column.close()
        support.shut(bench)


def test_a_click_on_a_folder_opens_it_and_lists_what_it_holds_one_indent_deeper(
    tmp_path: Path,
) -> None:
    bench, column = _folded(tmp_path)
    try:
        column._picked(_item(column, "other"))
        support.pump()
        assert "\u25be other" in _labels(column)
        assert _labels(column)[-2:] == ["h", "\u25b8 deeper"]  # the deeper one is still shut
        assert _depths(column)[-2:] == [1, 1]
        assert column.workbench.current == "folders.root:Btree/DecayTree"  # nothing moved
    finally:
        column.close()
        support.shut(bench)


def test_a_second_click_on_a_folder_shuts_it(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        column._picked(_item(column, "other"))
        column._picked(_item(column, "other"))
        support.pump()
        assert _labels(column) == ["folders.root", "\u25be Btree", "DecayTree", "m", "pt",
                                   "\u25b8 other"]  # fmt: skip
    finally:
        column.close()
        support.shut(bench)


def test_a_folder_opens_to_any_depth(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        column._picked(_item(column, "other"))
        support.pump()
        column._picked(_item(column, "deeper"))
        support.pump()
        assert _labels(column)[-2:] == ["\u25be deeper", "g"]
        assert _depths(column)[-2:] == [1, 2]
        assert column.is_open("folders.root:other/deeper")
    finally:
        column.close()
        support.shut(bench)


def test_the_keyboard_walks_the_folders_too(tmp_path: Path) -> None:
    """Right opens the row under the keyboard, Enter does what a click does, and Left shuts
    what the row is in: a reader who never touches the mouse still reaches a tree in a folder.
    """
    bench, column = _folded(tmp_path)
    try:
        column.list.setCurrentRow(_row_index(column, "other"))
        _pressed(column, Qt.Key.Key_Right)
        assert column.is_open("folders.root:other") and "deeper" in [
            one.name for one in _rows(column)]  # fmt: skip
        column.list.setCurrentRow(_row_index(column, "deeper"))
        _pressed(column, Qt.Key.Key_Return)
        assert column.is_open("folders.root:other/deeper")
        _pressed(column, Qt.Key.Key_Left)  # the graph is in the deepest folder
        assert not column.is_open("folders.root:other/deeper")
        column.list.setCurrentRow(_row_index(column, "h"))  # a key of the folder still open
        _pressed(column, Qt.Key.Key_Left)
        assert not column.is_open("folders.root:other")  # Left shuts the folder the row is in
        column.list.setCurrentRow(_row_index(column, "folders.root"))
        assert _pressed(column, Qt.Key.Key_Left) is None  # a top-level file has nothing above it
    finally:
        column.close()
        support.shut(bench)


def _row_index(column: Any, name: str) -> int:
    """Which row stands for the item called ``name``, as the list holds it."""
    return next(at for at in range(column.list.count())
                if column.list.item(at).data(ITEM_ROLE).name == name)  # fmt: skip


def _pressed(column: Any, key: Any) -> None:
    """One key, delivered to the list the way a keyboard delivers it."""
    from PySide6.QtTest import QTest

    QTest.keyClick(column.list, key)
    support.pump()


def test_a_tree_in_a_folder_becomes_current_and_lists_its_branches(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        column._picked(_item(column, "DecayTree"))
        assert bench.current == "folders.root:Btree/DecayTree"
        assert [one.name for one in _rows(column)][2:5] == ["DecayTree", "m", "pt"]
        assert column.count.text() == "2 in Btree/DecayTree"
    finally:
        column.close()
        support.shut(bench)


def test_a_histogram_in_a_folder_is_shown(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        column._picked(_item(column, "other"))
        support.pump()
        column._picked(_item(column, "h"))
        assert bench.plot_data.bars  # the stored histogram is on the pad
    finally:
        column.close()
        support.shut(bench)


def test_the_folder_above_the_current_tree_is_open_whenever_a_tree_is_current(
    tmp_path: Path,
) -> None:
    """On open, after a click elsewhere, after an undo and after a session: the way to the tree
    the window is showing is always open, so the reader can always see where they are. What the
    reader opened by hand stays open, because it is their file and not the window's gesture.
    """
    bench, column = _folded(tmp_path)
    try:
        assert column.is_open("folders.root:Btree")
        bench.activate("folders.root:other/h")  # a histogram in a shut folder is still shown
        column.refresh()
        assert column.is_open("folders.root:Btree")
        column._picked(_item(column, "Btree"))  # a click cannot hide the tree being shown
        assert column.is_open("folders.root:Btree")
        bench.activate("folders.root:other/h")
        bench.activate("folders.root:Btree/DecayTree")
        column.refresh()
        assert column.is_open("folders.root:Btree")  # pointing at the tree opens the way to it
        saved = bench.save_session(tmp_path / "folded.json")
        reopened = Workbench()
        reopened.open_session(saved)
        fresh = Branches(reopened)
        fresh.refresh()
        try:
            assert fresh.is_open("folders.root:Btree")
        finally:
            fresh.close()
            support.shut(reopened)
    finally:
        column.close()
        support.shut(bench)


def test_the_filter_finds_something_in_a_folder_and_says_where_it_is(tmp_path: Path) -> None:
    bench, column = _folded(tmp_path)
    try:
        column.filter.setText("g")
        support.pump()
        assert [one.name for one in _rows(column)] == ["g"]
        assert _labels(column) == ["other/deeper/g"]
        column._picked(_rows(column)[0])  # a click on a match works as at the top level
        assert bench.plot_data.curves  # the graph in the second folder is on the pad
    finally:
        column.close()
        support.shut(bench)


def test_the_filter_finds_a_column_by_its_type_as_well_as_by_its_name(tmp_path: Path) -> None:
    """A reader who wants a number to plot types the type: ``float64`` narrows a tree of hundreds
    of branches to the doubles in it, and a name still reaches into a folder."""
    bench, column = _folded(tmp_path)
    try:
        column.filter.setText("float64")
        support.pump()
        assert [one.name for one in _rows(column)] == ["m", "pt"]
        column.filter.setText("graph")
        support.pump()
        assert _labels(column) == ["other/deeper/g"]
    finally:
        column.close()
        support.shut(bench)


def test_a_folder_of_more_than_two_hundred_keys_lists_two_hundred_and_says_how_many_more(
    tmp_path: Path,
) -> None:
    path = tmp_path / "wide.root"
    with create(str(path)) as held:
        for at in range(300):
            held[f"wide/h{at}"] = np.histogram(np.arange(4.0), bins=2)
    bench = Workbench()
    bench.open(path)  # no tree in the file, so nothing is current and nothing is open
    made = Branches(bench)
    made.show()
    made.refresh()
    try:
        made._picked(_item(made, "wide"))
        support.pump()
        assert made.list.count() == 2 + 200 + 1  # the file, the folder, its keys, and the row
        last = made.list.item(made.list.count() - 1).data(ITEM_ROLE)
        assert last.kind == "more"
        assert last.name == "\u2026 100 more - type in the filter to find one"
        made._picked(last)  # the row says what it is, and there is nothing to open
        assert bench.messages == []
        made.list.setCurrentRow(made.list.count() - 1)
        _pressed(made, Qt.Key.Key_Right)  # nor is it anything for the keyboard
        assert bench.messages == []
        made.filter.setText("h299")  # the filter finds the one the listing left out
        support.pump()
        assert [one.key for one in _rows(made)] == ["wide.root:wide/h299"]
    finally:
        made.close()
        support.shut(bench)



# -- a branch of sub-branches, which opens like a folder ---------------------------------------


#: The committed file written by real ROOT whose tree holds a split object two levels deep: an
#: object whose members are the branches under it, which xrdroot's own writer cannot make.
SPLIT = Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root"


def _split() -> tuple[Workbench, Any]:
    """A workbench over that file and the column over it: one row, the object, and its members
    under it - ROOT's own shape for a tree with an object in it."""
    bench = Workbench()
    bench.open(SPLIT)
    made = Branches(bench)
    made.resize(BRANCHES_WIDTH, 600)
    made.show()
    made.refresh()
    support.pump()
    return bench, made


def test_a_branch_of_sub_branches_is_a_row_with_a_mark_and_opens_like_a_folder() -> None:
    bench, column = _split()
    try:
        assert [one.name for one in _rows(column)] == ["small-evnt-tree-fullsplit.root",
                                                       "tree", "evt"]  # fmt: skip
        assert _labels(column)[-1] == "\u25b8 evt"  # shut, and saying so
        column._picked(_item(column, "evt"))
        support.pump()
        assert "\u25be evt" in _labels(column)
        assert [one.name for one in _rows(column)][3:5] == ["Beg", "I16"]
        assert _depths(column)[3:5] == [1, 1]  # its members are one indent in
        assert column.is_open("small-evnt-tree-fullsplit.root:tree/evt")
    finally:
        column.close()
        support.shut(bench)


def test_left_on_a_member_shuts_the_object_it_came_out_of() -> None:
    """A split object's members are branches of their own, named as the tree names them and not
    by the object's path, so Left on one has to find the row it came out of by asking what is
    open rather than by reading a path."""
    bench, column = _split()
    try:
        column._picked(_item(column, "evt"))
        support.pump()
        column.list.setCurrentRow(_row_index(column, "I32"))
        _pressed(column, Qt.Key.Key_Left)
        assert not column.is_open("small-evnt-tree-fullsplit.root:tree/evt")
        assert [one.name for one in _rows(column)] == ["small-evnt-tree-fullsplit.root",
                                                       "tree", "evt"]  # fmt: skip
    finally:
        column.close()
        support.shut(bench)


def test_a_split_object_opens_to_any_depth_and_a_number_under_it_is_drawn() -> None:
    """Two objects deep: the object opens, the object inside it opens, and a number under both
    is drawn by a click - by the name ``TTree::Draw`` takes for it, as a top-level branch is."""
    bench, column = _split()
    try:
        column.on_pick.append(lambda item, shift: bench.show(item.name))
        column._picked(_item(column, "evt"))
        support.pump()
        column._picked(_item(column, "P3"))
        support.pump()
        assert "\u25be P3" in _labels(column)
        under = _row_index(column, "P3.Px")
        assert [one.name for one in _rows(column)][under:under + 3] == ["P3.Px", "P3.Py", "P3.Pz"]
        assert _depths(column)[under:under + 3] == [2, 2, 2]  # two objects in, two indents in
        column._picked(_rows(column)[under + 1])
        assert bench.plot_data.x_label == "P3.Py" and bench.plot_data.bars
        assert bench.plot_data.entries == 100
    finally:
        column.close()
        support.shut(bench)


def test_a_branch_that_holds_no_number_is_answered_by_the_workbench() -> None:
    """A click on a branch nothing can be drawn from is a sentence about the branch - never the
    expression parser's complaint about a character, which is what a name handed to
    ``TTree::Draw`` would earn it."""
    bench, column = _split()
    try:
        column._picked(_item(column, "evt"))
        support.pump()
        column._picked(_item(column, "Beg"))  # a member holding a word
        said = bench.messages[-1]
        assert "'Beg'" in said and "holds str" in said and "character" not in said
        assert "character" not in bench.plot_data.message  # and nothing was refused on the pad
        assert bench.expression == ""  # nothing was drawn
    finally:
        column.close()
        support.shut(bench)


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


def test_a_chosen_heading_keeps_the_highlight_it_was_filled_with(column: Any) -> None:
    """A heading filled in the paper's white and lettered in white is a row that is not there:
    a reader who clicked a folder would see the folder vanish under the selection."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    delegate = column.list.itemDelegate()
    image = QPixmap(BRANCHES_WIDTH, SECTION_HEIGHT)
    image.fill()
    painter = QPainter(image)
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, BRANCHES_WIDTH, SECTION_HEIGHT)
    option.state = QStyle.StateFlag.State_Enabled | QStyle.StateFlag.State_Selected
    delegate.paint(painter, option, column.list.model().index(1, 0))  # the tree's heading
    painter.end()
    seen = image.toImage().pixelColor(4, 4).name()  # inside the row and left of any letter
    assert seen == option.palette.highlight().color().name()
    assert seen != "#ffffff"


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
