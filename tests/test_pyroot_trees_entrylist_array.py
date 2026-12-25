"""An array entry list: the elements of each entry a cut over a collection kept.

``TTree::Draw(">>list", cut, "entrylistarray")`` makes a ``TEntryListArray``, and ROOT's
``roottest/root/tree/entrylist`` test checks it by drawing the cut with the list cleared and
then with the list set: both must draw the same values, not merely the same entries. A cut
over a collection's elements throws some of them away and keeps the entry, so a plain
``TEntryList`` - a list of entries - would draw back elements the cut had dropped.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.trees import TChain, TEntryList, TEntryListArray, TTree, hooks, wrap

#: The tree of fixed-size slices the reader keeps a count branch for, as ROOT writes it.
DATA = Path(__file__).parent / "data"

#: Four entries of a collection of doubles, two of them with nothing in them at all.
ROWS = [[1.0, 2.0], [3.0], [], [-1.0, -2.0, 5.0]]


def _filled(name: str, rows: list[list[float]]) -> TTree:
    """A tree of one ``vector<double>`` branch, filled row by row."""
    tree = TTree(name, "")
    held = ROOT.std.vector("double")()
    tree.Branch("x", held)
    for row in rows:
        held.clear()
        for value in row:
            held.push_back(value)
        tree.Fill()
    return tree


def _drawn(tree: TTree) -> list[float]:
    """The values the last ``goff`` draw put in the tree's own buffers."""
    return [float(value) for value in np.asarray(tree.GetV1())[: tree.GetSelectedRows()]]


def _written(tmp_path: Path, name: str, rows: list[list[float]]) -> str:
    path = tmp_path / f"{name}.root"
    with xrdroot.create(str(path)) as f:
        tree = _filled("T", rows)
        tree.SetDirectory(f)
        tree.Write()
    return str(path)


def test_an_array_entry_list_draws_back_only_the_elements_the_cut_kept():
    tree = _filled("T", ROWS)
    kept = tree.Draw("x", "x > 0", "goff")
    assert tree.Draw(">>kept", "x > 0", "entrylistarray") == 3
    elist = hooks.registry()["kept"]
    assert isinstance(elist, TEntryListArray) and elist.GetN() == 3
    assert [list(inside) for inside in elist._subentries.values()] == [[0, 1], [0], [2]]
    tree.SetEntryList(elist)
    assert (tree.Draw("x", "", "goff"), _drawn(tree)) == (kept, [1.0, 2.0, 3.0, 5.0])
    tree.SetEntryList(0)
    assert tree.Draw("x", "", "goff") == 6


def test_a_plain_entry_list_of_the_same_cut_keeps_whole_entries():
    tree = _filled("T", ROWS)
    assert tree.Draw(">>whole", "x > 0", "entrylist") == 3
    elist = hooks.registry()["whole"]
    assert type(elist) is TEntryList and elist._subentries == {}
    tree.SetEntryList(elist)
    assert (tree.Draw("x", "", "goff"), _drawn(tree)) == (
        6,
        [1.0, 2.0, 3.0, -1.0, -2.0, 5.0],
    )


def test_an_array_entry_list_of_a_cut_over_numbers_lists_whole_entries():
    parent = TTree("N", "")
    event = np.zeros(1, "i")
    parent.Branch("Event", event, "Event/I")
    for i in range(10):
        event[0] = i
        parent.Fill()
    assert parent.Draw(">>even", "Event % 2 == 0", "entrylistarray") == 5
    elist = hooks.registry()["even"]
    assert (isinstance(elist, TEntryListArray), elist.GetN(), elist._subentries) == (True, 5, {})


def test_drawing_into_an_array_entry_list_again_adds_the_elements_it_keeps():
    tree = _filled("T", ROWS)
    tree.Draw(">>more", "x > 2", "entrylistarray")
    elist = hooks.registry()["more"]
    assert (tree.Draw(">>+more", "x < 0", "entrylistarray"), elist.GetN()) == (1, 2)
    assert [list(inside) for inside in elist._subentries.values()] == [[0], [0, 1, 2]]
    tree.SetEntryList(elist)
    assert (tree.Draw("x", "", "goff"), _drawn(tree)) == (4, [3.0, -1.0, -2.0, 5.0])


def test_an_array_entry_list_copies_a_plain_one_and_can_be_cloned():
    tree = _filled("T", ROWS)
    tree.Draw(">>plain", "x > 0", "entrylist")
    plain = hooks.registry()["plain"]
    copied = TEntryListArray(plain)
    assert (type(copied).__name__, copied.GetN(), copied.GetName()) == (
        "TEntryListArray",
        3,
        "plain",
    )
    tree.SetEntryList(copied)
    assert tree.Draw("x", "", "goff") == 6
    tree.SetEntryList(0)
    tree.Draw(">>array", "x > 0", "entrylistarray")
    clone = hooks.registry()["array"].Clone("clone")
    assert (type(clone).__name__, clone.GetN(), clone.GetName()) == ("TEntryListArray", 3, "clone")
    assert [list(inside) for inside in clone._subentries.values()] == [[0, 1], [0], [2]]
    clone.Reset()
    assert (clone.GetN(), clone._subentries) == (0, {})


def test_an_array_entry_list_copied_from_a_plain_one_carries_its_sub_lists():
    started = TEntryListArray("started", "", "T", "a.root")
    first, second = TEntryList("", "", "T", "a.root"), TEntryList("", "", "T", "b.root")
    first.Enter(4)
    second.Enter(7)
    started.AddSubList(first)
    started.AddSubList(second)
    copied = TEntryListArray(started)
    assert [type(sub).__name__ for sub in copied._lists] == ["TEntryListArray"] * 2
    assert (copied.GetN(), [sub.GetN() for sub in copied._lists]) == (2, [1, 1])
    assert copied._lists[1].GetFileName() == "b.root"


def test_an_array_entry_list_added_to_another_merges_the_elements_of_each_entry():
    tree = _filled("T", ROWS)
    tree.Draw(">>left", "x > 2", "entrylistarray")
    tree.Draw(">>right", "x < 0", "entrylistarray")
    left, right = hooks.registry()["left"], hooks.registry()["right"]
    assert [list(left._subentries[entry]) for entry in sorted(left._subentries)] == [[0], [2]]
    left.Add(right)
    assert [list(left._subentries[entry]) for entry in sorted(left._subentries)] == [
        [0],
        [0, 1, 2],
    ]
    left.Add(left)
    assert [list(left._subentries[entry]) for entry in sorted(left._subentries)] == [
        [0],
        [0, 1, 2],
    ]


def test_a_chain_records_the_elements_each_of_its_files_keeps(tmp_path):
    first = _written(tmp_path, "one", [[1.0, 2.0], [3.0]])
    second = _written(tmp_path, "two", [[], [-4.0, 5.0]])
    chain = TChain("T")
    chain.Add(first)
    chain.Add(second)
    cut = chain.Draw("x", "x > 0", "goff")
    assert (chain.Draw(">>elements", "x > 0", "entrylistarray"), cut) == (3, 4)
    elist = hooks.registry()["elements"]
    assert [sorted(sub._subentries) for sub in elist._lists] == [[0, 1], [1]]
    chain.SetEntryList(elist)
    assert (chain.Draw("x", "", "goff"), _drawn(chain)) == (cut, [1.0, 2.0, 3.0, 5.0])


def test_an_array_entry_list_of_no_entry_at_all_lists_nothing():
    tree = TTree("E", "")
    tree.Branch("x", ROOT.std.vector("double")())
    assert tree.Draw(">>none", "x > 0", "entrylistarray") == 0
    assert hooks.registry()["none"].GetN() == 0


def test_drawing_an_array_list_through_an_array_list_is_refused():
    tree = _filled("T", ROWS)
    tree.Draw(">>outer", "x > 0", "entrylistarray")
    tree.SetEntryList(hooks.registry()["outer"])
    with pytest.raises(UnsupportedFeatureError, match="numbered in different views"):
        tree.Draw(">>inner", "x > 0", "entrylistarray")


def test_a_view_through_an_array_list_keeps_the_numbers_beside_each_collection():
    tree = TTree("T", "")
    held, number = ROOT.std.vector("double")(), np.zeros(1, "i")
    tree.Branch("x", held)
    tree.Branch("n", number, "n/I")
    for index, row in enumerate(ROWS):
        held.clear()
        for value in row:
            held.push_back(value)
        number[0] = index
        tree.Fill()
    tree.Draw(">>sub", "x > 0", "entrylistarray")
    tree.SetEntryList(hooks.registry()["sub"])
    arrays = tree._view("x").arrays(["x", "n"])
    assert [list(row) for row in arrays["x"]] == [[1.0, 2.0], [3.0], [5.0]]
    assert list(arrays["n"]) == [0, 1, 3]


def test_a_view_through_an_array_list_keeps_a_written_file_s_count_of_each_slice():
    with xrdroot.open_root(str(DATA / "chain.flat.1.root")) as source:
        tree = wrap(source["tree"])
        kept = tree.Draw("SliI32", "SliI32 > -4", "goff")
        assert tree.Draw(">>slices", "SliI32 > -4", "entrylistarray") == 3
        tree.SetEntryList(hooks.registry()["slices"])
        arrays = tree._view("SliI32").arrays(["SliI32", "I32"])
    assert [list(row) for row in arrays["SliI32"]] == [[-1], [-2, -2], [-3, -3, -3]]
    assert len(arrays["I32"]) == 3
    assert sum(len(row) for row in arrays["SliI32"]) == kept


def test_a_chain_list_that_leaves_a_file_out_says_what_the_files_it_names_kept(tmp_path):
    first = _written(tmp_path, "one", [[1.0, 2.0], [3.0]])
    chain = TChain("T")
    chain.Add(first)
    chain.Add(_written(tmp_path, "two", [[], [-4.0, 5.0]]))
    elist = TEntryList()
    elist.AddSubList(TEntryList("", "", "T", first))
    elist._lists[0].Enter(1)
    elist._lists[0]._subentries[1] = np.asarray([0], dtype=np.int64)
    chain.SetEntryList(elist)
    assert [None if inside is None else list(inside) for inside in chain._listed_elements()] == [
        [0]
    ]


def test_subtracting_a_list_drops_the_entries_it_holds_of_the_same_tree():
    """``Subtract`` is a set difference over the entries, not a shorter list.

    ``TEntryList::Subtract`` removes the entries ``elist`` holds from this list, and leaves it
    alone when the other list belongs to another tree - which is why the same tree name and
    file name are compared, not merely the tree's name.
    """
    kept, dropped = TEntryList("kept", "", "T", "one.root"), TEntryList("drop", "", "T", "one.root")
    for entry in (0, 1, 2, 3, 9, 10, 11, 20):
        kept.Enter(entry)
    for entry in (1, 2, 10, 99):
        dropped.Enter(entry)

    kept.Subtract(dropped)
    assert [kept.GetEntry(i) for i in range(kept.GetN())] == [0, 3, 9, 11, 20]

    kept.Subtract(TEntryList("elsewhere", "", "T", "other.root"))
    kept.Subtract(TEntryList("empty", "", "T", "one.root"))
    assert (kept.GetN(), kept.GetEntry(0)) == (5, 0)

    kept.Subtract(kept)
    assert (kept.GetN(), kept.GetEntry(0)) == (0, -1)
    kept.Subtract(dropped)  # an empty list holds nothing to drop
    assert kept.GetN() == 0


def test_subtracting_from_a_list_of_sub_lists_asks_each_of_them():
    """A list of whole trees has no entries of its own: ROOT hands ``Subtract`` to each sub-list."""
    total = TEntryList("all", "")
    for path, entries in (("one.root", (5, 6, 7)), ("two.root", (1, 2))):
        sub = TEntryList("", "", "T", path)
        for entry in entries:
            sub.Enter(entry)
        total.AddSubList(sub)
    dropped = TEntryList("drop", "", "T", "one.root")
    dropped.Enter(6)

    total.Subtract(dropped)
    assert [sub.GetN() for sub in total._lists] == [2, 2]
    assert (total.GetN(), total.GetEntry(0), total.GetEntry(2)) == (4, 5, 1)
    alone = TEntryList("alone", "", "T", "one.root")
    for entry in (5, 6, 7, 9):
        alone.Enter(entry)
    alone.Subtract(total)  # a list of whole trees lends the one sub-list of this tree
    assert [alone.GetEntry(i) for i in range(alone.GetN())] == [6, 9]
