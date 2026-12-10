"""A tree written to its file as it is filled is handed its newest entries alone.

``TTree::Fill`` sends baskets out as they fill, so once a fill has come to the
autoflush the tree in the file is given each entry as it comes. Those entries'
columns are joined from the rows they were filled in - not, at every entry, from
every row since the first, which made a fill of many long vectors quadratic
(roottest's ``testIMT`` wrote for half an hour what ROOT writes in seconds).
"""

from __future__ import annotations

import numpy as np

from xrdroot.file import open_root
from xrdroot.pyroot import TFile, TTree, std
from xrdroot.pyroot.trees.store import _newest


def _branches(tree: TTree, number: np.ndarray, values: object) -> None:
    tree.Branch("n", number, "n/I")
    tree.Branch("v", values)


def _fill(tree: TTree, entries: range, number: np.ndarray, values) -> None:
    for at in entries:
        number[0] = at
        values.clear()
        for each in range(at % 3):
            values.push_back(at * 10 + each)
        tree.Fill()


def _vectors(entries: int) -> list[list[int]]:
    return [[at * 10 + each for each in range(at % 3)] for at in range(entries)]


def test_entries_copied_in_and_entries_filled_after_them_reach_the_file_in_order(tmp_path):
    """Three entries copied in as columns and two filled bring the fill to its autoflush of
    five: the tree in the file is given all five, joined from the two lots, then each entry
    after them alone."""
    number, values = np.zeros(1, np.int32), std.vector["int"]()
    source = TTree("source", "kept in memory")
    _branches(source, number, values)
    _fill(source, range(3), number, values)
    path = str(tmp_path / "copied.root")
    made = TFile(path, "recreate")
    tree = TTree("t", "fed as it is filled")
    _branches(tree, number, values)
    tree.SetAutoFlush(5)
    assert tree.CopyEntries(source) == 3
    _fill(tree, range(3, 12), number, values)
    tree.Write()
    made.Close()
    with open_root(path) as opened:
        read = opened["t"].arrays()
    assert read["n"].tolist() == list(range(12))
    assert [list(row) for row in read["v"]] == _vectors(12)


def test_a_leaf_list_fed_as_it_is_filled_is_a_row_of_its_newest_leaves(tmp_path):
    """``a/D:b/D`` is one column of rows; fed an entry at a time it is made of each leaf's
    newest values, and what is read back is every entry in order."""
    pair, number = np.zeros(2), np.zeros(1, np.int32)
    path = str(tmp_path / "pairs.root")
    made = TFile(path, "recreate")
    tree = TTree("t", "fed as it is filled")
    tree.Branch("pair", pair, "a/D:b/D")
    tree.Branch("n", number, "n/I")
    tree.SetAutoFlush(4)
    for at in range(10):
        pair[:] = (at + 0.5, -at)
        number[0] = at
        tree.Fill()
    tree.Write()
    made.Close()
    with open_root(path) as opened:
        read = opened["t"].arrays()
    assert read["pair.a"].tolist() == [at + 0.5 for at in range(10)]
    assert read["pair.b"].tolist() == [-at for at in range(10)]
    assert read["n"].tolist() == list(range(10))


def test_a_slot_that_cannot_say_where_its_newest_rows_are_is_asked_for_them_all():
    """A slot of objects keeps no rows to walk back through: its whole columns are made,
    and the last rows taken of each. Told no number, any slot gives every row."""

    class Whole:
        def columns(self):
            return {"a": np.arange(5), "b": np.arange(5) * 2.0}

    newest = _newest(Whole(), 2)
    assert {key: found.tolist() for key, found in newest.items()} == {"a": [3, 4], "b": [6.0, 8.0]}
    assert _newest(Whole(), None)["a"].tolist() == [0, 1, 2, 3, 4]
