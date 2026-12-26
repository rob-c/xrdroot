"""Friends, indices, entry lists and copies: ``tree109_friend.C`` to ``tree112_copy.C``.

The parent tree has ``Run``, ``Event`` and ``x``; the friend is a copy of
some of its entries, indexed by ``Run`` and ``Event``, and reading the
parent must find in the friend the entry with the same two numbers.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.trees import TChain, TEntryList, TTree, hooks, wrap

ENTRIES = 40


def _parent() -> TTree:
    run, event, x = np.zeros(1, "i"), np.zeros(1, "i"), np.zeros(1, "f")
    t = TTree("T", "test friend trees")
    t.Branch("Run", run, "Run/I")
    t.Branch("Event", event, "Event/I")
    t.Branch("x", x, "x/F")
    for i in range(ENTRIES):
        run[0], event[0], x[0] = 1 + i // 20, i, i * 0.25
        t.Fill()
    return t


def _write(tmp_path, tree, name):
    path = tmp_path / f"{name}.root"
    with xrdroot.create(str(path)) as f:
        tree.SetDirectory(f)
        tree.Write()
    return str(path)


def test_copy_tree_keeps_what_the_cut_keeps_and_an_index_finds_each_again():
    parent = _parent()
    friend = parent.CopyTree("x < 5 && Event % 2 == 0")
    friend.SetName("TF")
    assert friend.GetEntries() == 10 and friend.BuildIndex("Run", "Event") == 10
    assert friend.GetEntryNumberWithIndex(1, 8) == 4 and friend.GetEntryNumberWithIndex(1, 7) == -1
    fx = np.zeros(1, "f")
    friend.SetBranchAddress("x", fx)
    assert friend.GetEntryWithIndex(1, 8) > 0 and fx[0] == 2.0
    assert friend.GetEntryWithIndex(2, 99) == -1
    assert parent.GetEntryNumberWithIndex(1, 1) == -1


def test_a_friend_with_an_index_is_read_at_the_entry_whose_numbers_match():
    parent = _parent()
    friend = parent.CopyTree("Event % 3 == 0")
    friend.BuildIndex("Run", "Event")
    x, fx, fevent = np.zeros(1, "f"), np.zeros(1, "f"), np.zeros(1, "i")
    parent.SetBranchAddress("x", x)
    friend.SetBranchAddress("x", fx)
    friend.SetBranchAddress("Event", fevent)
    assert parent.AddFriend(friend, "TF") is friend
    matched = 0
    for i in range(ENTRIES):
        parent.GetEntry(i)
        matched += bool(fevent[0] == i and fx[0] == x[0])
    assert matched == 14
    assert parent.GetListOfFriends()[0] is friend and parent.GetFriend("TF") is friend
    assert parent.GetFriend("nobody") is None
    parent.RemoveFriend(friend)
    assert parent.GetListOfFriends().GetEntries() == 0


def test_an_index_of_a_number_rather_than_a_branch_keys_on_the_number():
    parent = _parent()
    friend = parent.CloneTree()
    friend.BuildIndex("Event")
    fevent = np.zeros(1, "i")
    friend.SetBranchAddress("Event", fevent)
    parent.AddFriend(friend)
    parent.GetEntry(7)
    assert fevent[0] == 7
    other = parent.CloneTree()
    other.BuildIndex("Run", "Event")
    other._index.major = "2"
    parent.AddFriend(other, "o")
    oevent = np.zeros(1, "i")
    other.SetBranchAddress("Event", oevent)
    parent.GetEntry(25)
    assert oevent[0] == 25
    other._index.major = "Event * 1"
    parent.GetEntry(3)
    assert oevent[0] == 25  # an index value of no branch is the entry, which matches nothing


def _renamed(rows) -> TTree:
    """A friend of the same rows whose index names two branches the parent has not.

    ``rows`` is the order the friend fills them in, so a row read in step with the parent lands
    on a row of another number and an index-driven read lands on the one that matches.
    """
    run2, event2, half = np.zeros(1, "i"), np.zeros(1, "i"), np.zeros(1, "f")
    tree = TTree("Tw", "a friend whose index names branches the parent has not")
    tree.Branch("Run2", run2, "Run2/I")
    tree.Branch("Event2", event2, "Event2/I")
    tree.Branch("half", half, "half/F")
    for number in rows:
        run2[0], event2[0], half[0] = 1 + number // 20, number, number * 0.5
        tree.Fill()
    return tree


def test_an_index_of_names_the_parent_lacks_says_so_once_for_that_parent(capsys):
    """``TTreeIndex::IsValidFor`` compiles both names on the parent, once for that parent.

    A name the parent has neither as a branch nor as an alias is said so in
    ``TTreeFormula::Compile``'s words, and the index is then not valid for it, so its friend is
    read in step with the parent - its entry of the parent's number.
    """
    parent = _parent()
    friend = _renamed(range(ENTRIES - 1, -1, -1))
    friend.BuildIndex("Run2", "Event2")
    parent.AddFriend(friend)
    said = capsys.readouterr().err
    assert said.count('Bad numerical expression : "Run2"') == 1
    assert said.count('Bad numerical expression : "Event2"') == 1
    index = friend.GetTreeIndex()
    parent.GetEntry(7)
    assert index.IsValidFor(parent) is False
    assert capsys.readouterr().err == ""  # asked again, and nothing said again
    assert index.GetEntryNumberFriend(parent) == 7


def test_a_friend_indexed_on_what_the_parent_lacks_is_read_in_step_to_its_end(capsys):
    """Read in step, a shorter friend answers ``-2`` past its end and its own entry before it.

    ``GetEntryNumberFriend`` is ``-2`` where the entry of the parent's number is past the
    friend's end, which a drawn row then has no value for, so the friend stops the drawing.
    """
    parent = _parent()
    shorter = _renamed(range(0, ENTRIES, 4))
    shorter.BuildIndex("Run2", "Event2")
    parent.AddFriend(shorter, "S")
    parent.GetEntry(ENTRIES - 1)
    assert shorter.GetTreeIndex().GetEntryNumberFriend(parent) == -2
    parent.GetEntry(3)
    assert shorter.GetTreeIndex().GetEntryNumberFriend(parent) == 3
    drawn = parent.Draw("S.half", "", "goff")
    assert drawn == 10  # the friend read in step to its end, and no row after it
    assert list(parent.GetV1()[:drawn]) == [number * 0.5 for number in range(0, ENTRIES, 4)]
    capsys.readouterr()
    assert parent.Scan("Event:S.half", "", "", 12) == 12
    assert "*       11 *        11 *           *" in capsys.readouterr().out


def test_a_rebuilt_index_finds_the_rows_the_parent_s_new_aliases_name():
    """A new index compiles the two names again, so aliases set on the parent now answer them.

    That is ``execMissingParentValue.C``: the first scan reads the friend in step, the index is
    built again over the aliased names, and the second scan is correlated.
    """
    parent = _parent()
    friend = _renamed(range(ENTRIES - 1, -1, -1))
    friend.BuildIndex("Run2", "Event2")
    parent.AddFriend(friend)
    parent.SetAlias("Run2", "Run")
    parent.SetAlias("Event2", "Event")
    friend.BuildIndex("Run2", "Event2")
    assert friend.GetTreeIndex().IsValidFor(parent) is True
    parent.SetBranchAddress("half", np.zeros(1, "f"))
    parent.GetEntry(7)
    assert friend.GetTreeIndex().GetEntryNumberFriend(parent) == ENTRIES - 1 - 7
    drawn = parent.Draw("Tw.half", "", "goff")
    assert drawn == ENTRIES
    assert list(parent.GetV1()[:drawn]) == [number * 0.5 for number in range(ENTRIES)]


def test_a_friend_of_as_many_entries_is_drawn_beside_the_tree(tmp_path):
    parent = _parent()
    weights = TTree("W", "")
    w = np.zeros(1)
    weights.Branch("w", w, "w/D")
    for i in range(ENTRIES):
        w[0] = i
        weights.Fill()
    parent.AddFriend(weights)
    assert parent.Draw("W.w", "x > 9", "goff") == 3
    with xrdroot.open_root(_write(tmp_path, _parent(), "parent")) as f:
        written = wrap(f["T"])
        opened = written.AddFriend("W", _write(tmp_path, weights, "weights"))
        assert written.Draw("w", "w < 10", "goff") == 10
        opened._xrd._source.close()  # the friend's file, opened for it, as ROOT opens it
    with xrdroot.open_root(_write(tmp_path, _parent(), "again")) as f:
        with xrdroot.open_root(str(tmp_path / "weights.root")) as g:
            by_alias = wrap(f["T"])
            by_alias.AddFriend("ww=W", g)
            assert by_alias.GetFriend("ww").GetEntries() == ENTRIES


def test_draw_to_an_entry_list_keeps_the_entries_the_selection_keeps():
    parent = _parent()
    assert parent.Draw(">>elist", "Event % 5 == 0", "entrylist") == 8
    elist = hooks.registry()["elist"]
    assert (isinstance(elist, TEntryList), elist.GetN(), elist.GetTreeName()) == (True, 8, "T")
    assert (parent.Draw(">>+elist", "Event == 1"), elist.GetN()) == (1, 9)
    assert parent.Draw(">>fresh", "Event < 30", "", 10, 5) == 10


def test_set_entry_list_makes_a_loop_a_draw_and_a_scan_go_through_its_entries_alone():
    parent = _parent()
    parent.Draw(">>elist", "Event % 5 == 0 || Event == 1", "entrylist")
    elist = hooks.registry()["elist"]
    parent.SetEntryList(elist)
    assert (parent.GetEntryList(), parent.GetEntryNumber(2)) == (elist, 5)
    assert [int(event.Event) for event in parent] == [0, 1, 5, 10, 15, 20, 25, 30, 35]
    assert (parent.Draw("x", "", "goff"), parent.Draw(">>sub", "Event > 20")) == (9, 3)
    assert (list(hooks.registry()["sub"]), parent.Scan("Event", "Event > 20")) == ([25, 30, 35], 3)
    parent.SetEntryList(None)
    assert parent.Draw("x", "", "goff") == ENTRIES


def test_a_null_entry_list_puts_a_tree_back_to_every_entry():
    parent = _parent()
    parent.Draw(">>elist", "Event % 5 == 0", "entrylist")
    parent.SetEntryList(hooks.registry()["elist"])
    assert parent.Draw("x", "", "goff") == 8
    parent.SetEntryList(0)  # a macro's `tree->SetEntryList(0)`: the null pointer is no list
    assert parent.GetEntryList() is None
    assert parent.Draw("x", "", "goff") == ENTRIES


def test_an_entry_list_keeps_its_entries_once_each_and_in_order(capsys):
    elist = TEntryList("e", "some entries")
    assert elist.Enter(5) and elist.Enter(2) and not elist.Enter(5)
    assert list(elist) == [2, 5] and len(elist) == 2 and elist.Contains(2) == 1
    assert elist.GetEntry(1) == 5 and elist.GetEntry(9) == -1 and "2 entries" in repr(elist)
    assert elist.Next() == 2 and elist.Next() == 5 and elist.Next() == -1
    assert elist.Remove(2) and not elist.Remove(2)
    other = TEntryList("o", "", _parent())
    other.Enter(7)
    elist.Add(other)
    elist.SetTree("T")
    elist.Print("all")
    assert capsys.readouterr().out == "T  2\n5\n7\n"
    elist.SetTree(_parent())
    assert other.GetTreeName() == "T"
    elist.Reset()
    assert elist.GetN() == 0


def test_clone_tree_of_nothing_then_fill_copies_the_entries_the_loop_picks():
    parent = _parent()
    parent.SetBranchStatus("*", 0)
    parent.SetBranchStatus("Event", 1)
    parent.SetBranchStatus("x", 1)
    clone = parent.CloneTree(0)
    assert [b.GetName() for b in clone.GetListOfBranches()] == ["Event", "x"]
    for i in range(ENTRIES):
        parent.GetEntry(i)
        if parent.x > 8:
            clone.Fill()
    assert clone.GetEntries() == 7 and clone.Draw("Event", "Event > 35", "goff") == 4
    bound = np.zeros(1, "f")
    parent.SetBranchAddress("x", bound)
    parent.GetEntry(0)
    bound[0] = 99.0
    clone.Fill()
    assert clone.GetEntries("x == 99") == 1
    assert parent.CloneTree(5).GetEntries() == 5 and parent.CloneTree().GetEntries() == ENTRIES


def test_a_clone_filled_before_its_source_read_anything_copies_what_the_source_declared():
    """ROOT's ``CloneTree`` hands the clone the source branch's address, so a clone filled
    before its source has read an entry copies what the source declared - ``execbref.C``
    fills a clone of a tree that was never filled at all - and once an entry has been read
    the entry is the source of truth."""
    parent = _parent()
    parent.SetBranchAddress("x", np.zeros(1, "f"))
    clone = parent.CloneTree(0)
    clone.Fill()
    assert clone.GetEntries() == 1
    assert clone.Draw("Event", "Event == 39", "goff") == 1
    assert clone.Draw("x", "x == 0", "goff") == 1  # the clone's own address, not the parent's entry


def test_a_clone_takes_counters_vectors_and_text_with_what_they_count(tmp_path):
    from xrdroot.pyroot.stl import std

    n, a, v, s = np.zeros(1, "i"), np.zeros(3), std.vector["float"](), std.string()
    t = TTree("t", "")
    t.Branch("n", n, "n/I")
    t.Branch("a", a, "a[n]/D")
    t.Branch("v", v)
    t.Branch("s", s)
    for i in range(4):
        n[0], a[:] = i % 3, i
        v.assign([i] * i)
        s.assign(str(i))
        t.Fill()
    t.SetBranchStatus("n", 0)
    copy = t.CopyTree("n > 0")
    assert copy.GetEntries() == 2
    with xrdroot.open_root(_write(tmp_path, copy, "copy")) as f:
        read = wrap(f["t"])
        got = read._xrd.arrays()
        assert got["s"] == ["1", "2"] and [list(r) for r in got["v"]] == [[1.0], [2.0, 2.0]]
        assert [list(r) for r in got["a"]] == [[1.0], [2.0, 2.0]]
        assert read.CloneTree().GetEntries() == 2


def test_a_clone_filled_entry_by_entry_reads_arrays_from_what_the_source_read(capsys):
    n, a = np.zeros(1, "i"), np.zeros(3)
    t = TTree("t", "")
    t.Branch("n", n, "n/I")
    t.Branch("a", a, "a[n]/D")
    for i in range(3):
        n[0], a[:] = i, [i, i, i]
        t.Fill()
    clone = t.CloneTree(0)
    for i in range(3):
        t.GetEntry(i)
        clone.Fill()
    assert [list(row) for row in clone._xrd.arrays()["a"]] == [[], [1.0], [2.0, 2.0]]
    empty = TEntryList("none")
    empty.Print("all")
    empty.Print()
    assert capsys.readouterr().out == "  0\n  0\n"


def test_an_entry_list_of_several_trees_keeps_a_sub_list_for_each():
    first, second = TTree("t1", ""), TTree("t2", "")
    entries = TEntryList()
    assert entries.GetLists() is None
    for entry, tree in ((0, first), (2, first), (6, second), (8, second)):
        entries.Enter(entry, tree)
    assert entries.GetLists().GetEntries() == 2 and entries.GetN() == 4
    assert [entries.GetEntry(i) for i in range(5)] == [0, 2, 6, 8, -1]
    assert entries.GetTreeName() == "PyROOT/t1" and entries.GetEntryList("PyROOT/t2").GetN() == 2
    assert list(entries) == [0, 2, 6, 8] and entries.GetEntryAndTree(9) == (-1, -1)


def test_entries_entered_by_tree_name_go_in_a_sub_list_of_that_name():
    named = TEntryList()
    named.Enter(5, "x", "")
    named.Enter(1, "y", "f.root")
    assert [sub.GetFileName() for sub in named.GetLists()] == ["", "f.root"]
    assert named.GetEntryList("y", "f.root").GetEntry(0) == 1
    assert named.GetEntryList("z") is None and TEntryList().GetEntryList("") is not None
    merged = TEntryList()
    merged.Add(named)
    assert merged.GetN() == 2 and merged.GetLists().GetEntries() == 2


def test_an_entry_list_keeps_ranges_without_counting_them_out():
    entries = TEntryList("r", "", "t", "f.root")
    assert (entries.GetTreeName(), entries.GetFileName()) == ("t", "f.root")
    assert entries.EnterRange(0, 2**33) == 2**33 and entries.GetN() == 2**33
    assert entries.GetEntry(2**32 + 7) == 2**32 + 7 and entries.Remove(5)
    assert entries.GetEntry(5) == 6 and entries.Contains(5) == 0 and entries.Contains(4) == 1
    assert entries.Remove(0) and entries.GetEntry(0) == 1 and entries.GetEntryAndTree(0) == (1, -1)


def test_an_entry_list_enters_a_stepped_range_and_is_renamed_and_reset():
    stepped = TEntryList()
    assert stepped.EnterRange(0, 10, None, 3) == 4 and list(stepped) == [0, 3, 6, 9]
    assert stepped.EnterRange(5, 5) == 0 and stepped.GetN() == 4
    stepped.SetTreeName("s")
    stepped.SetFileName("g.root")
    stepped.SetTree("u", "h.root")
    assert (stepped.GetTreeName(), stepped.GetFileName()) == ("u", "h.root")
    stepped.Reset()
    assert stepped.GetN() == 0 and list(stepped) == []


def _donor_of_whole_objects():
    """ROOT 6.40's ``object-branches-6.40.root``, which ``object_branches.C`` wrote."""
    import pathlib

    return xrdroot.open_root(str(pathlib.Path(__file__).parent / "data" /
                                  "object-branches-6.40.root"))  # fmt: skip


def _described_packed():
    """A declaration of ``Packed``, a macro class, described as the donor file describes it."""
    from xrdroot.streamers import read_infos
    from xrdroot.wbranch import DeclaredWhole, Described

    with _donor_of_whole_objects() as f:
        infos = dict(read_infos(f._source))
    checksum, version, _elements = infos["Packed"]
    described = tuple(Described(name, one[1], one[0], one[2]) for name, one in infos.items())
    return DeclaredWhole("Packed", checksum, version, described, split=0)


def _written_whole_objects(tmp_path, entries):
    """A file whose one branch is a whole object per entry, as ROOT streams an unsplit one."""
    path = tmp_path / "whole.root"
    with xrdroot.create(str(path)) as out:
        out.tree("t", {"p": _described_packed()}).extend({"p": entries})
    return str(path)


def test_a_clone_copies_a_branch_of_whole_objects_as_the_bytes_it_holds(tmp_path):
    """ROOT's fast clone moves such a branch's baskets across without reading them.

    The clone's file must therefore carry the description the source file gave,
    because no class in this process need be the one the branch holds.
    """
    path = _written_whole_objects(tmp_path, [b"one", b"two"])
    with xrdroot.open_root(path) as f:
        parent = wrap(f["t"])
        clone = parent.CloneTree(-1, "fast")
        assert clone.GetEntries() == 2
        assert clone._store.columns() == {"p": [b"one", b"two"]}
        assert "Packed" in repr(clone._store.slots["p"])
        with pytest.raises(ValueError, match="has read none yet"):
            parent.CloneTree(0).Fill()
        parent.GetEntry(1)
        clone.Fill()
        assert clone._store.columns()["p"] == [b"one", b"two", b"two"]


def test_a_clone_of_a_read_tree_fills_only_once_its_source_has_read_an_entry(tmp_path):
    """A clone copies the *address* its source's branches were declared with, so for a tree read
    from a file it has none until the source reads: ROOT's ``execbref`` is the other way round,
    and a fill before any ``GetEntry`` has no entry to copy and says so."""
    path = _write(tmp_path, _parent(), "read")
    with xrdroot.open_root(path) as f:
        source = wrap(f["T"])
        clone = source.CloneTree(0)
        with pytest.raises(ValueError, match="has read none yet"):
            clone.Fill()
        source.GetEntry(2)
        clone.Fill()
        assert clone._store.columns()["Event"] == [2]


def test_a_copy_tree_of_whole_objects_keeps_the_entries_the_cut_keeps(tmp_path):
    entries = [b"one", b"two", b"three"]
    with xrdroot.open_root(_written_whole_objects(tmp_path, entries)) as f:
        copy = wrap(f["t"]).CopyTree("Entry$ % 2 == 0")
        assert copy.GetEntries() == 2
        assert copy._store.columns() == {"p": [b"one", b"three"]}
    with xrdroot.open_root(_write(tmp_path, copy, "cut")) as f:
        assert f["t"].keys() == ["p"]


def test_a_clone_of_a_branch_whose_class_streams_itself_says_what_to_do(tmp_path):
    """A class ROOT streams with its own streamer is not one this clone can rewrite."""
    import io

    from xrdroot import create
    from xrdroot.errors import UnsupportedFeatureError
    from xrdroot.pyroot.trees import copying
    from xrdroot.wbranch import Whole

    assert copying._infos(object()) == {}
    buf = io.BytesIO()
    with create(buf) as out:
        spec = Whole("TLorentzVector", custom=True, split=0)
        out.tree("t", {"v": spec}).extend({"v": [bytes(44), bytes(44)]})
    with xrdroot.open_root(io.BytesIO(buf.getvalue())) as f:
        with pytest.raises(UnsupportedFeatureError, match="ROOT streams itself"):
            wrap(f["t"]).CloneTree(-1, "fast")


def test_a_tree_with_no_entries_of_its_own_reads_as_far_as_its_friend_does(tmp_path):
    # ROOT's treeformula/event mode 4 is exactly this: a TTree made only to hold a friend.
    # ROOT reports 0 entries for it and its Draw walks the friend's - verified with 6.40.04.
    path = _write(tmp_path, _parent(), "parent")
    base = TTree("T", "Base of friendship")
    base.AddFriend("T", path)
    assert base.GetEntries() == 0  # ROOT says 0 too, though the draw reads the friend's
    assert base.Draw("x", "", "goff") == ENTRIES
    assert list(base.GetV1())[:3] == [0.0, 0.25, 0.5]
    assert base.GetBranch("x") is not None  # a friend's, which ROOT's GetBranch finds


def test_a_friend_shorter_than_its_tree_is_a_warning_not_a_refusal(capsys):
    # ROOT warns "FriendElement ... has less entries ... than its parent Tree" and reads on:
    # bindings/distrdf's own test builds a 9-entry parent with a 3-entry friend. A friend with
    # an index may be shorter without a word - its entries are found by key, not by position.
    short, occasional = _three_entries(), _four_entries()
    assert occasional.AddFriend(short, "s") is short
    assert "Warning in <TTree::AddFriend>: FriendElement s in file" in capsys.readouterr().err
    assert len(occasional.GetListOfFriends()) == 1
    longer = _parent()
    assert occasional.AddFriend(longer, "big") is longer  # a longer friend says nothing
    assert capsys.readouterr().err == ""


def _three_entries():
    """A tree of three entries, shorter than the one it is read beside."""
    short = TTree("S", "shorter")
    px = np.zeros(1, "f")
    short.Branch("px", px, "px/F")
    for i in range(3):
        px[0] = i
        short.Fill()
    return short


def _four_entries():
    """A tree of four entries, to be given a shorter friend."""
    occasional = TTree("O", "one with four")
    py = np.zeros(1, "f")
    occasional.Branch("py", py, "py/F")
    for i in range(4):
        py[0] = i
        occasional.Fill()
    return occasional


class _CountingTree:
    """A tree whose entries hold a member's values, as much of one as a count needs."""

    def __init__(self, values: Any) -> None:
        self._addresses: dict[str, Any] = {}
        self.values = values

    def _current(self, column: str) -> Any:
        return self.values


class _SlotOfAColumn:
    """As much of a slot as a made-up count reads: its name, its counter, its column."""

    def __init__(self, name: str, counter: str | None, column: str, tree: Any) -> None:
        self.name = name
        self.counter = counter
        self.source = column
        self.address = type("address", (), {"tree": tree})()


def test_a_count_whose_leaf_the_tree_lacks_is_read_as_how_many_values_a_member_holds():
    """ROOT's count of a split collection is a branch of its own, with no leaf to copy.

    The store still has to be told what type that count is written as and what
    each entry's is, so the clone takes both from the collection's first member.
    """
    from xrdroot.pyroot.trees import copying
    from xrdroot.tree import Jagged

    tree = _CountingTree([1, 2])
    slots = [
        _SlotOfAColumn("c.x", "c_", "c.x", tree),
        _SlotOfAColumn("c.y", "c_", "c.y", tree),
        _SlotOfAColumn("n", "n_", "n", tree),
        _SlotOfAColumn("n_", None, "n_", tree),  # a counter with a leaf is copied as one
    ]
    counted = copying._count_slots(slots)
    assert [slot.name for slot in counted] == ["c_"]
    slot = counted[0]
    assert (slot.code, slot.source, slot.title) == ("I", "c.x", "c_")
    rows = Jagged(np.array([1.0, 2.0, 3.0]), np.array([0, 1, 1, 3]))
    assert list(slot.taken({"c.x": rows})) == [1, 0, 2]
    listed = slot.taken({"c.x": [np.array([1.0, 2.0]), np.array([3.0])]})
    assert (list(listed), str(listed.dtype)) == ([2, 1], "int32")
    assert copying._count_slots([_SlotOfAColumn("n_", None, "n_", tree)]) == []
    with pytest.raises(ValueError, match="no slot of this clone reads 'gone'"):
        copying._tree_of(slots, "gone")


def test_a_count_read_off_the_entry_last_read_holds_one_value_for_one_string():
    """A string member is one object however long it is; a row of them is one each."""
    from xrdroot.pyroot.trees import copying

    assert copying.CountOf(_CountingTree(np.array([4.0, 5.0])), "c.x").get() == 2
    assert copying.CountOf(_CountingTree("abc"), "c.x").get() == 1
    assert copying.CountOf(_CountingTree(b"ab"), "c.x").get() == 1
    assert copying.CountOf(_CountingTree(7.0), "c.x").get() == 1
    copying.CountOf(_CountingTree(7.0), "c.x").put(3.0)  # a clone's leaves are the other tree's


def _friend_of(parent: TTree, cut: str) -> TTree:
    friend = parent.CopyTree(cut)
    friend.SetName("TF")
    friend.BuildIndex("Run", "Event")
    return friend


def test_an_index_is_written_with_its_tree_and_found_again_when_it_is_read(tmp_path, capsys):
    """``TF->BuildIndex(...); TF->Write()``, as ``tree109_friend.C`` writes it: the file keeps
    the ``TTreeIndex``, sorted by its values, and the tree read back finds entries by it - and
    prints the tree's name and title over its table, ``roottest/root/tree/cloning``'s
    ``index.ref`` heads its own ``tree/with index``."""
    parent = _parent()
    friend = parent.CopyTree("Event % 3 == 0")
    friend.SetName("TF")
    reversed_events = friend.CopyTree("")
    friend.BuildIndex("Run", "-Event")  # sorted, the entries come back last first
    path = _write(tmp_path, friend, "indexed")
    with xrdroot.open_root(path) as f:
        record = f["TF"].index
        read = wrap(f["TF"])
        assert (record.major, record.minor, len(record.entries)) == ("Run", "-Event", 14)
        assert list(record.entries[:3]) == [6, 5, 4] and list(record.minors[:2]) == [-18, -15]
        assert read.GetEntryNumberWithIndex(1, -9) == 3
        assert "TVirtualIndex" in f._source.streamers()  # described as ROOT describes it
        read.GetTreeIndex().Print()
        assert "*    Index of Tree: TF/test friend trees" in capsys.readouterr().out
    assert wrap(xrdroot.open_root(_write(tmp_path, reversed_events, "plain"))["TF"])._index is None


def test_a_draw_reading_a_shorter_friend_with_an_index_draws_the_entries_it_matches(tmp_path):
    parent = _parent()
    friend = _friend_of(parent, "Event % 4 == 0")
    with xrdroot.open_root(_write(tmp_path, friend, "friend")) as f:
        parent.AddFriend(wrap(f["TF"]), "TF")
        assert parent.Draw("x:TF.x", "", "goff") == 10
        assert list(parent.GetV2()[:3]) == [0.0, 1.0, 2.0] and list(parent.GetV1()[:3]) == [
            0.0, 1.0, 2.0]  # fmt: skip
        assert parent.Draw("x", "TF.Event > 30", "goff") == 2
        assert parent.Draw("x", "", "goff") == ENTRIES  # the friend not read: every entry


def test_an_index_of_the_first_version_has_no_minor_values():
    from xrdroot.buffer import Buffer
    from xrdroot.objects import read_tree_index
    from xrdroot.writer import WBuffer

    buf = WBuffer()
    record = buf.start(1)
    base = buf.start(1)
    buf.named("", "")
    buf.end(base)
    buf.string("Event")
    buf.string("0")
    buf.i64(2)
    buf.raw(np.asarray([3, 5, 1, 0], dtype=">i8").tobytes())
    buf.end(record)
    read = read_tree_index(Buffer(bytes(buf.data)))
    assert (list(read.majors), list(read.minors), list(read.entries)) == ([3, 5], [0, 0], [1, 0])


def _friends_of(tmp_path, entries: int, counted: bool):
    """A chain of one tree, its friend a chain of two files of the same tree's name."""
    tree = _parent()
    main = _write(tmp_path, tree, "main")
    names = []
    for index in range(2):
        friend = _parent_of_friend(entries)
        names.append(_write(tmp_path, friend, f"friend{index}"))
    chain = TChain("T")
    chain.Add(main)
    friend_chain = TChain("T")
    for path in names:
        friend_chain.Add(f"{path}?#T", entries if counted else -1)
    chain.AddFriend(friend_chain)
    return chain, names


def _parent_of_friend(entries: int):
    """The same tree, holding only its first ``entries`` entries."""
    run, event, x = np.zeros(1, "i"), np.zeros(1, "i"), np.zeros(1, "f")
    t = TTree("T", "friend")
    t.Branch("Run", run, "Run/I")
    t.Branch("Event", event, "Event/I")
    t.Branch("x", x, "x/F")
    for i in range(entries):
        run[0], event[0], x[0] = 1 + i // 20, i, i * 0.25
        t.Fill()
    return t


def test_a_trees_friends_are_described_by_name_files_and_entries(tmp_path):
    """``ROOT::Internal::TreeUtils::GetFriendInfo``: what a distributed RDataFrame sends."""
    chain, names = _friends_of(tmp_path, 3, counted=True)
    info = ROOT.Internal.TreeUtils.GetFriendInfo(chain, True)
    assert info.fFriendNames.size() == 1
    assert (info.fFriendNames[0].first, info.fFriendNames[0].second) == ("T", "T")
    assert list(info.fFriendFileNames[0]) == names
    assert list(info.fFriendChainSubNames[0]) == ["T", "T"]
    assert list(info.fNEntriesPerTreePerFriend[0]) == [3, 3]
    told_nothing = ROOT.Internal.TreeUtils.GetFriendInfo(chain, False)
    assert list(told_nothing.fNEntriesPerTreePerFriend[0]) == [ROOT.TTree.kMaxEntries] * 2
    assert bool(info) and not bool(ROOT.TreeUtils.RFriendInfo())


def test_a_friend_that_is_a_tree_is_described_by_its_file_alone(tmp_path):
    """A ``TTree`` friend has no files of its own in a chain and no trees inside them."""
    holder, _ = _friends_of(tmp_path, 3, counted=True)
    del holder
    opened = ROOT.TFile(_write(tmp_path, _parent(), "single"))
    plain = opened.Get("T")
    tiny = _write(tmp_path, _parent_of_friend(5), "tiny")
    friend_file = ROOT.TFile(tiny)
    plain.AddFriend(friend_file.Get("T"))
    info = ROOT.Internal.TreeUtils.GetFriendInfo(plain, True)
    assert list(info.fFriendFileNames[0]) == [tiny]  # a tree answers the file it was read from
    assert list(info.fFriendChainSubNames[0]) == []
    assert list(info.fNEntriesPerTreePerFriend[0]) == [5]
    friend_file.Close()
    opened.Close()


def test_dropping_a_chain_and_its_friend_closes_the_files_it_opened(tmp_path):
    """``~TChain`` closes the files a chain read, including those of its friend chain."""
    import gc
    import warnings

    main = _write(tmp_path, _parent(), "main")
    friend = _write(tmp_path, _parent_of_friend(3), "friend")

    def build() -> None:
        chain, other = TChain("T"), TChain("T")
        chain.Add(main)
        other.Add(friend)
        assert other.BuildIndex("Run", "Event") > 0
        chain.AddFriend(other)
        opened = [link for each in (chain, other) for link in each._source._links]
        assert sum(link.file is not None for link in opened) == 2

    build()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ResourceWarning)
        gc.collect()
    assert not [w for w in caught if issubclass(w.category, ResourceWarning)]


def test_the_chains_a_friend_description_makes_answer_its_files_and_entries(tmp_path):
    """``MakeFriends``: each friend becomes the chain reading its own files, in order."""
    chain, names = _friends_of(tmp_path, 3, counted=True)
    info = ROOT.Internal.TreeUtils.GetFriendInfo(chain, True)
    friends = ROOT.Internal.TreeUtils.MakeFriends(info)
    assert friends.size() == 1
    assert friends[0].GetEntriesFast() == 6
    listed = friends[0].GetListOfFiles()
    assert (listed.GetEntries(), [each.GetTitle() for each in listed]) == (2, names)
    assert [each.GetName() for each in listed] == ["T", "T"]


def test_a_friend_description_makes_one_chain_for_a_list_of_pairs(tmp_path):
    """ROOT's other ``AddFriend`` form adds every pair to one friend, in the order given."""
    names = [_write(tmp_path, _parent_of_friend(3), f"pair{index}") for index in range(2)]
    info = ROOT.TreeUtils.RFriendInfo()
    info.AddFriend([("T", path) for path in names], "", ROOT.std.vector["long long"](2, 3))
    friends = ROOT.Internal.TreeUtils.MakeFriends(info)
    assert friends.size() == info.fFriendNames.size() == 1
    assert list(info.fFriendFileNames[0]) == names
    assert friends[0].GetEntriesFast() == 6
    told_nothing = ROOT.TreeUtils.RFriendInfo()
    told_nothing.AddFriend([("T", names[0])])
    unknown = ROOT.Internal.TreeUtils.MakeFriends(told_nothing)[0]
    assert unknown.GetEntriesFast() == ROOT.TTree.kMaxEntries  # nothing said how many


def test_a_friend_named_and_filed_alone_carries_the_entries_it_was_told(tmp_path) -> None:
    """``AddFriend(name, file, alias, entries)``: ROOT's first overload, one friend at a time."""
    first = _write(tmp_path, _parent_of_friend(3), "one")
    info = ROOT.TreeUtils.RFriendInfo()
    info.AddFriend("T", first)
    assert list(info.fNEntriesPerTreePerFriend[0]) == [ROOT.TTree.kMaxEntries]  # fmt: skip
    info.AddFriend("T", first, "mine", 3)
    assert info.fFriendNames[1].second == "mine"
    assert list(info.fNEntriesPerTreePerFriend[1]) == [3]
    info.AddFriend("T", [], "empty")  # nothing to add: no friend joins the description
    assert info.fFriendNames.size() == 2
    assert ROOT.Internal.TreeUtils.MakeFriends(info).size() == 2


def test_a_friend_description_takes_a_name_that_is_not_a_list_of_pairs(tmp_path) -> None:
    """A tree's name and a file's name, as ROOT's ``std::string`` gives them, are not pairs."""
    from pycxx.std.containers import string

    path = _write(tmp_path, _parent_of_friend(2), "named")
    info = ROOT.TreeUtils.RFriendInfo()
    info.AddFriend(string("T"), string(path), "", 2)
    assert list(info.fFriendFileNames[0]) == [path]
    assert ROOT.Internal.TreeUtils.MakeFriends(info)[0].GetEntriesFast() == 2
    entries = ROOT.std.vector["long long"](2, 2)
    info.AddFriend(["one-file-with-no-tree", "another/such"], "", entries)


def test_a_description_s_vectors_say_their_size_and_their_ends() -> None:
    info = ROOT.TreeUtils.RFriendInfo()
    vector = info.fFriendFileNames
    assert (vector.size(), vector.empty(), bool(info)) == (0, True, False)
    vector.push_back(ROOT.TreeUtils.RFriendInfo().fFriendNames)
    assert (vector.size(), vector.empty(), vector.at(0) is vector[0]) == (1, False, True)
    assert (vector.front(), vector.back()) == (vector[0], vector[0])


def _written_whole_objects_beside_a_number(tmp_path):
    """A file whose tree holds a whole object per entry beside a number, as gh20033's does."""
    path = tmp_path / "whole-beside-a-number.root"
    with xrdroot.create(str(path)) as out:
        out.tree("t", {"p": _described_packed(), "x": int}).extend(
            {"p": [b"one", b"two", b"three"], "x": np.arange(3, dtype="i4")}
        )
    return str(path)


def test_a_scan_of_a_chain_reads_the_columns_beside_a_whole_object(tmp_path):
    """A view of a chain's entries holds the numbers and text a tree of values has.

    ROOT's ``Scan`` reads the tree it is given; this one makes a view of the entries first,
    and the object column beside ``x`` is a class's bytes and not a column a tree of values
    can hold. So the view carries ``x`` alone and the scan is read from it - where writing
    the view at all used to fail on the column nothing could express, which is what every
    case of gh20033's ``Scan("step4tree.value")`` - a tree that also holds ``genEvent`` -
    hit.
    """
    whole = _written_whole_objects_beside_a_number(tmp_path)
    weights = TTree("W", "")
    w = np.zeros(3)
    weights.Branch("w", w, "w/D")
    for i in range(3):
        w[0] = i
        weights.Fill()
    with xrdroot.open_root(whole):
        chain = TChain("t")
        chain.Add(whole)
        chain.AddFriend(weights)
        assert chain.Scan("x", "", "", 3) == 3
        assert chain.Scan("w") == 3


def _chain_of_two_files(tmp_path):
    """A chain of two files of the same tree, its entries split across them."""
    paths = []
    for part, (first, last) in enumerate(((0, 20), (20, 40))):
        tree = TTree("T", "a chain of two files")
        run, event, x = np.zeros(1, "i"), np.zeros(1, "i"), np.zeros(1, "f")
        tree.Branch("Run", run, "Run/I")
        tree.Branch("Event", event, "Event/I")
        tree.Branch("x", x, "x/F")
        for i in range(first, last):
            run[0], event[0], x[0] = 1 + i // 20, i, i * 0.25
            tree.Fill()
        paths.append(_write(tmp_path, tree, f"part{part}"))
    chain = TChain("T")
    for path in paths:
        chain.Add(path)
    return chain


def _weights_of(entries: int) -> TTree:
    """A friend tree of one branch, its values far from any of the parent's."""
    weights = TTree("W", "")
    w = np.zeros(1)
    weights.Branch("w", w, "w/D")
    for i in range(entries):
        w[0] = 1000 + i
        weights.Fill()
    return weights


def test_a_friend_a_chain_is_given_is_read_at_the_entries_of_every_file(tmp_path):
    """ROOT gives ``TChain::AddFriend`` to the chain, not to the tree of whichever file is
    open, so the friend's column is there for the entries of every file of it."""
    chain = _chain_of_two_files(tmp_path)
    weights = _weights_of(ENTRIES)
    assert chain.AddFriend(weights, "W") is weights
    assert chain.GetFriend("W") is weights and "W" in chain._source.friends
    read = chain._source.arrays(["Event", "W.w"])
    assert read["Event"].tolist() == list(range(ENTRIES))
    assert read["W.w"].tolist() == [1000 + i for i in range(ENTRIES)]
    assert chain.Draw("W.w", "W.w > 1010", "goff") == ENTRIES - 11


def test_a_friends_bare_branch_is_read_when_only_one_friend_has_that_name(tmp_path):
    """A friend's own branch is readable by its own name, as a tree's formula finds one by
    the leaf it holds, and the friend's file records nothing of the chain's friendship."""
    chain = _chain_of_two_files(tmp_path)
    weights = _weights_of(ENTRIES)
    chain.AddFriend(weights)
    assert chain._source.arrays(["w"])["w"].tolist() == [1000 + i for i in range(ENTRIES)]
    assert chain._source._beside_friend("nobody") is None


def test_a_branch_of_a_chain_answers_what_the_first_files_branch_is_made_of(tmp_path):
    """A friend's branch is asked of the first file, which is what says of what a column is
    made - the chain's own branch of that name being no file's."""
    chain = _chain_of_two_files(tmp_path)
    weights = _weights_of(ENTRIES)
    chain.AddFriend(weights, "W")
    branch = chain._source["W.w"]
    assert branch.record is not None and branch.length == 1


def _keyed() -> TTree:
    """A tree of three runs and events, the second and third sorting into one another."""
    run, event = np.zeros(1, "l"), np.zeros(1, "l")
    t = TTree("ix", "index keys")
    t.Branch("run", run, "run/l")
    t.Branch("event", event, "event/l")
    for pair in ((5, 4), (5, 2), (6, 1)):
        run[0], event[0] = pair
        t.Fill()
    return t


def test_an_index_asked_for_by_its_tree_reads_the_two_names_off_the_tree_itself():
    """``TTreeIndex(tree, majorname, minorname)`` is the form a macro writes, and the tree is
    what the values are read from there - nobody hands the index a list of keys."""
    t = _keyed()
    index = ROOT.TTreeIndex(t, "run", "event")
    assert (index.GetMajorName(), index.GetMinorName(), index.GetN()) == ("run", "event", 3)
    assert index.GetIndex().tolist() == [1, 0, 2]
    assert index.GetTree() is t


def test_a_branch_of_arrays_is_indexed_by_the_first_element_of_each_array():
    """ROOT reads ``BuildIndex("otherNumbers")`` as ``otherNumbers[0]``, and an entry whose
    array holds nothing keys by zero rather than dropping out of the index."""
    from xrdroot.pyroot.trees.friends import _integers

    assert _integers(np.asarray([[6996, 3500], [-2, 3498]])) == [6996, -2]
    assert _integers(np.asarray([[], [9]], dtype=object)) == [0, 9]

    event, numbers = np.zeros(1, "l"), np.zeros(3, "i")
    t = TTree("arrays", "a branch of arrays")
    t.Branch("event", event, "event/l")
    t.Branch("numbers", numbers, "numbers[3]/I")
    for i, row in enumerate(([0, 3500, 7000], [-2, 3498, 6998])):
        event[0] = i
        numbers[:] = row
        t.Fill()
    assert t.BuildIndex("numbers", "event") == 2
    assert t.GetEntryNumberWithIndex(0, 0) == 0
    assert t.GetEntryNumberWithIndex(-2, 1) == 1


def _duplicated(pairs: list[tuple[int, int]]) -> TTree:
    """A tree of ``pairs`` as ``run`` and ``event``, indexed by both."""
    run, event = np.zeros(1, "l"), np.zeros(1, "l")
    t = TTree("dupe", "duplicate keys")
    t.Branch("run", run, "run/l")
    t.Branch("event", event, "event/l")
    for pair in pairs:
        run[0], event[0] = pair
        t.Fill()
    return t


def test_two_entries_sharing_one_key_are_reported_once_the_way_root_reports_them(capsys):
    """ROOT names the later entry of the two that share a key, then says it looks for no
    other duplicate unless ``gDebug`` is raised - both written to stderr, as ROOT writes them."""
    _duplicated([(5, 0), (5, 1), (5, 1)]).BuildIndex("run", "event")
    said = capsys.readouterr().err
    assert (
        "Error in <TTreeIndex::TTreeIndex>: In entry 2, a duplicate key was found value at "
        "(run, event) = (5, 1)" in said
    )
    assert (
        "Warning in <TTreeIndex::TTreeIndex>: Further potential duplicates won't be checked, "
        "use gDebug >= 1 to check all." in said
    )


def test_a_raised_g_debug_makes_the_index_name_every_duplicate_and_no_warning(capsys, monkeypatch):
    """``gDebug`` of one asks the index to check every entry, which ROOT does in place of the
    warning that it stopped looking."""
    from xrdroot.pyroot.core import troot

    monkeypatch.setattr(troot, "gDebug", 1)
    _duplicated([(5, 0), (5, 1), (5, 1), (7, 7), (7, 7)]).BuildIndex("run", "event")
    said = capsys.readouterr().err
    assert said.count("a duplicate key was found value at") == 2
    assert "Further potential duplicates" not in said


def test_an_index_with_neither_keys_nor_a_tree_prints_a_table_with_no_tree_name(capsys):
    """A macro keeps an index before it builds one, and ROOT's table still has its title line
    and its three columns then - only an index with keys has anything to list."""
    index = ROOT.TTreeIndex("m", "n")
    index.Print()
    out = capsys.readouterr().out
    assert "*    Index of Tree: \n" in out
    assert "  serial :                m :                n\n" in out


def test_build_index_takes_root_6_40_s_two_wider_comparison_flags():
    """ROOT 6.40 grew ``BuildIndex(major, minor, majorgroup, minorgroup)``; the flags choose a
    wider comparison of the key values, which whole numbers of any width already have."""
    assert _keyed().BuildIndex("run", "event", True, True) == 3
