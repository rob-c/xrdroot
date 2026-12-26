"""``SetBranchAddress`` and ``GetEntry``: a tree read an entry at a time, as ``tree1.C`` reads.

A file is written with :mod:`xrdroot.pyroot.trees` and read back through
:func:`~xrdroot.pyroot.trees.wrap`, which is what ``TFile::Get`` hands back,
and every value read into an address is compared with what was filled.
"""

from __future__ import annotations

import ctypes
import pathlib
import weakref
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot
from xrdroot.pycint.runtime import store_reference
from xrdroot.pyroot import TClonesArray, TFile, TTreeReader, TTreeReaderArray, TTreeReaderValue
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import TTree, wrap
from xrdroot.pyroot.trees import batch as batching

ENTRIES = 30

#: A tree a file wrote as one ``Event`` object an entry, its ``P3`` split inside it.
SPLIT = pathlib.Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root"


class Cell:
    def __init__(self, value):
        self.value = value


def _filled() -> TTree:
    """The tree every test reads: numbers, a counted array, a vector, text, a leaf list."""
    px, n, arr = np.zeros(1, "f"), np.zeros(1, "i"), np.zeros(3, "d")
    v, s, rec = std.vector["int"](), std.string(), np.zeros(1, dtype=[("a", "i4"), ("b", "f8")])
    t = TTree("t", "for reading")
    t.Branch("px", px, "px/F")
    t.Branch("n", n, "n/I")
    t.Branch("arr", arr, "arr[n]/D")
    t.Branch("v", v)
    t.Branch("s", s)
    t.Branch("rec", rec, "a/I:b/D")
    for i in range(ENTRIES):
        px[0], n[0], arr[:] = i * 0.5, i % 4 if i % 4 < 4 else 0, [i, i + 1, i + 2]
        n[0] = min(n[0], 3)
        v.assign(range(i % 3))
        s.assign(f"e{i}")
        rec["a"], rec["b"] = i, -i
        t.Fill()
    return t


@pytest.fixture
def path(tmp_path):
    out = tmp_path / "read.root"
    with xrdroot.create(str(out)) as f:
        t = _filled()
        t.SetDirectory(f)
        t.Write()
    return str(out)


@pytest.fixture(params=["file", "memory"])
def tree(request, path):
    """The same tree read from its file, and while it is still being filled."""
    if request.param == "memory":
        yield _filled()
        return
    with xrdroot.open_root(path) as f:
        yield wrap(f["t"])


def test_get_entry_puts_each_entry_into_every_address_bound_to_a_branch(tree, monkeypatch):
    monkeypatch.setattr(batching, "STEP", 7)
    px, n, arr, v, s = ctypes.c_float(), Cell(0), np.zeros(3), std.vector["int"](), std.string()
    for name, address in [("px", px), ("n", n), ("arr", arr), ("v", v), ("s", s)]:
        assert tree.SetBranchAddress(name, address) == 0
    for i in range(tree.GetEntries()):
        assert tree.GetEntry(i) > 0
        count = min(i % 4, 3)
        assert px.value == i * 0.5 and n.value == count and tree.GetReadEntry() == i
        assert arr[:count].tolist() == [i, i + 1, i + 2][:count]
        assert list(v) == list(range(i % 3)) and str(s) == f"e{i}"
    assert tree.GetEntry(ENTRIES) == 0 and tree.GetEntry(-1) == 0


def test_get_event_is_root_s_other_name_for_get_entry(tree):
    """``TTree.h`` writes ``GetEvent`` as ``GetEntry`` itself, and macros call it by that name.

    roottest's ``datamodelevolution/misc/execReadOrderClass.cxx`` and ``readTree.C`` both read
    an entry with ``tree->GetEvent(0)``; ROOT's own header has ``Int_t GetEvent(Long64_t entry,
    Int_t getall = 0) { return GetEntry(entry, getall); }``.
    """
    n = Cell(0)
    assert tree.SetBranchAddress("n", n) == 0
    assert tree.GetEvent(3) == tree.GetEntry(3) > 0 and n.value == 3
    assert tree.GetEvent(ENTRIES) == 0


def test_a_leaf_list_branch_reads_into_the_members_of_what_it_is_given(tree):
    rec = np.zeros(1, dtype=[("a", "i4"), ("b", "f8")])
    one = Cell(0.0)
    if tree.GetBranch("rec") is not None:  # a file has its leaves as branches of their own
        assert tree.SetBranchAddress("rec", rec) == 0
        tree.GetEntry(4)
        assert rec["a"][0] == 4 and rec["b"][0] == -4
    assert tree.SetBranchAddress("b", one) == 0
    tree.GetEntry(5)
    assert one.value == -5


def test_an_address_holding_an_array_is_filled_where_it_is(tree):
    held = Cell(np.zeros(3))
    before = held.value
    text = bytearray(8)
    tree.SetBranchAddress("arr", held)
    tree.SetBranchAddress("s", text)
    tree.GetEntry(3)
    assert held.value is before and before.tolist() == [3, 4, 5]
    assert bytes(text).startswith(b"e3\0")


def test_an_address_of_another_type_than_the_branch_is_refused_as_root_refuses_it(tree, capsys):
    """-2, ``kMismatch``: PyROOT's ``SetBranchAddress`` asks the C++ template for the type the
    buffer holds, and ROOT's check says the leaf needs another."""
    assert tree.SetBranchAddress("px", np.zeros(1, "d")) == -2
    assert ("The pointer type given \"Double_t\" (8) does not correspond to the type needed "
            "\"Float_t\" (5) by the branch: px") in capsys.readouterr().err  # fmt: skip
    assert tree.SetBranchAddress("px", np.zeros(1, "f")) == 0
    from array import array

    assert tree.SetBranchAddress("arr", array("f", [0.0])) == -2
    # A char* is taken as a cast, as ROOT's own check takes it.
    assert tree.SetBranchAddress("px", np.zeros(1, "b")) == 0
    tree.SetBranchAddress("px", np.zeros(1, "f"))


def test_a_char_array_branch_is_read_as_roots_char_array(tmp_path):
    """``tree.label.as_string()``: cppyy hands a ``char[n]`` back as a proxy, not a ``str``."""
    from xrdroot.cppstd.buffers import CharBuffer

    label = CharBuffer(10)
    t = TTree("t", "")
    t.Branch("label", label, "label[10]/C")
    for text in ("one", "onetwo"):
        label[:] = 0
        label[: len(text)] = np.frombuffer(text.encode(), dtype=np.int8)
        t.Fill()
    with xrdroot.create(str(tmp_path / "c.root")) as f:
        t.SetDirectory(f)
        t.Write()
    opened = xrdroot.open_root(str(tmp_path / "c.root"))
    back = wrap(opened["t"])
    seen = []
    for entry in (0, 1):
        back.GetEntry(entry)
        seen.append((back.label.as_string(), str(back.label), back.label[0]))
    assert seen == [("one", "one", ord("o")), ("onetwo", "onetwo", ord("o"))]
    assert (len(back.label), back.label[9], back.label[10]) == (10, 0, 0)  # char[10]
    assert repr(back.label) == "<char[10] 'onetwo'>"
    assert back.GetEntry(0) > 0 and back.label.as_string() == "one"
    opened.close()


def test_an_address_too_small_for_an_entry_is_refused_with_both_sizes(tree):
    tree.SetBranchAddress("arr", np.zeros(1))
    with pytest.raises(ValueError, match="holds 3 values and the array it is read into has room"):
        tree.GetEntry(3)


def test_an_unknown_branch_is_reported_as_root_reports_it(tree, capsys):
    assert tree.SetBranchAddress("nothing", np.zeros(1)) == -5
    assert (
        "Error in <TTree::SetBranchAddress>: unknown branch -> nothing" in capsys.readouterr().err
    )


def test_a_branch_switched_off_is_not_read_and_is_read_again_when_on(tree):
    px, n = np.zeros(1, "f"), np.zeros(1, "i")
    tree.SetBranchAddress("px", px)
    tree.SetBranchAddress("n", n)
    tree.SetBranchStatus("*", 0)
    tree.SetBranchStatus("px", 1)
    assert tree.GetBranchStatus("px") and not tree.GetBranchStatus("n")
    tree.GetEntry(2)
    assert px[0] == 1.0 and n[0] == 0
    tree.ResetBranchAddress(tree.GetBranch("px"))
    tree.ResetBranchAddress("n")
    tree.GetEntry(3)
    assert px[0] == 1.0
    tree.SetBranchAddress("px", px)
    tree.ResetBranchAddresses()
    tree.GetEntry(4)
    assert px[0] == 1.0


def test_a_branch_switched_off_and_on_through_the_branch_itself_agrees_with_its_tree(tree):
    """``TBranch::SetStatus`` and ``GetStatus``: ROOT keeps one bit per branch, and
    ``TTree::SetBranchStatus`` walks the branches it matches setting it - so the two
    spellings of a branch being off must not disagree, which is what ``tree/readspeed``
    relies on when it switches ``*`` off and then the branches it was asked for on."""
    px, branch = np.zeros(1, "f"), tree.GetBranch("px")
    tree.SetBranchAddress("px", px)
    assert branch.GetStatus() and tree.GetBranchStatus("px")
    tree.SetBranchStatus("*", 0)
    assert not branch.GetStatus()
    branch.SetStatus(1)
    assert branch.GetStatus() and tree.GetBranchStatus("px")
    branch.SetStatus(False)
    assert not branch.GetStatus() and not tree.GetBranchStatus("px")
    tree.SetBranchStatus("*", 1)
    assert branch.GetStatus()


def test_pyroot_reads_a_branch_as_an_attribute_and_walks_the_tree_entry_by_entry(tree):
    seen = [(event.px, event.n, list(event.v), event.s) for event in tree]
    assert len(seen) == ENTRIES and seen[5] == (2.5, 1, [0, 1], "e5")
    assert list(tree.v) == [0, 1] and tree.arr.tolist() == [29]
    assert isinstance(tree.v, std.vector["int"]) or tree.GetBranch("nv") is not None
    assert tree.GetLineColor() == 1
    tree.SetLineColor(4)
    assert tree.GetLineColor() == 4
    with pytest.raises(AttributeError, match=r"xrdroot\.pyroot's does not"):
        tree.NotAMethod  # noqa: B018
    with pytest.raises(AttributeError):
        tree._private  # noqa: B018


def test_a_leaf_answers_roots_questions_about_itself_and_its_value(tree):
    leaf = tree.GetLeaf("arr")
    assert (leaf.GetTypeName(), leaf.GetLeafCount().GetName()) == ("Double_t", "n")
    assert (leaf.GetValue(), leaf.GetLenStatic(), leaf.IsUnsigned()) == (0.0, 1, False)
    tree.GetEntry(6)
    assert (leaf.GetLen(), leaf.GetNdata(), leaf.GetValue(1)) == (2, 2, 7.0)
    assert (leaf.GetValue(5), leaf.GetValueLong64()) == (0.0, 6)
    assert leaf.GetValuePointer().tolist() == [6.0, 7.0]
    assert leaf.GetBranch().GetName() == "arr"
    assert "Double_t" in repr(leaf)
    assert tree.GetLeaf("px").GetLeafCount() is None
    assert (tree.GetLeaf("s").GetValue(), tree.GetLeaf("s").GetLen()) == (2.0, 1)


@pytest.fixture
def named_clones_tree() -> Any:
    """A tree with a ``TClonesArray`` of ROOT's own ``TNamed`` beside a leaf of its own."""
    tree = TTree("t", "leaves")
    tree.Branch("arr", TClonesArray("TNamed", 2))
    tree.Branch("n", np.zeros(1, "i4"), "n/I")
    tree.Fill()
    return tree


def test_a_clones_array_branch_lists_a_leaf_for_its_count_and_one_per_member(
    named_clones_tree: Any,
) -> None:
    """A branch of a ``TClonesArray`` has no leaf of its own: its count leaf is ``arr_``, and
    every member of the class it holds is a leaf under it, as ROOT's leaf list shows them.
    """
    names = [
        (leaf.GetName(), str(leaf.GetFullName())) for leaf in named_clones_tree.GetListOfLeaves()
    ]
    assert names == [
        ("arr_", "arr_"),
        ("arr.fUniqueID", "arr.fUniqueID"),
        ("arr.fBits", "arr.fBits"),
        ("arr.fName", "arr.fName"),
        ("arr.fTitle", "arr.fTitle"),
        ("n", "n.n"),
    ]


def test_a_branchs_own_name_is_no_leafs_and_a_leaf_answers_its_own_and_its_whole_name(
    named_clones_tree: Any,
) -> None:
    """ROOT's ``TTree::GetLeafImpl`` with no branch named compares a leaf's own name and its
    full name - the branches above it and its own - and nothing else, which is why
    ``execLeafFullName`` reads ``t.GetLeaf("arr")`` and expects nothing for a branch ``arr``
    holding ``arr_`` and ``arr.fUniqueID``; a branch's path is what ``GetBranch`` answers, and
    the leaf it names is ``t.GetLeaf("arr_")`` or ``t.GetLeaf("arr/arr_")``.
    """
    assert named_clones_tree.GetLeaf("arr") is None
    assert named_clones_tree.GetLeaf("nothing") is None
    assert named_clones_tree.GetLeaf("nothing/n") is None
    assert named_clones_tree.GetLeaf("arr/n") is None
    assert named_clones_tree.GetLeaf("arr/fName") is None
    assert named_clones_tree.GetLeaf("arr_").ClassName() == "TLeafElement"
    assert named_clones_tree.GetLeaf("arr/arr_").GetName() == "arr_"
    assert str(named_clones_tree.GetLeaf("n").GetFullName()) == "n.n"
    assert str(named_clones_tree.GetLeaf("n/n").GetFullName()) == "n.n"



def test_a_tree_finds_its_leaves_by_name_or_by_branch_and_name(tree):
    names = [branch.GetName() for branch in tree.GetListOfBranches()]
    assert names in (
        ["px", "n", "arr", "v", "s", "rec"],
        ["px", "n", "arr", "v", "s", "a", "b"],
    )
    assert tree.GetLeaf("nothing") is None
    assert tree.GetLeaf("px", "px").GetName() == "px"
    assert tree.GetLeaf("nothing", "px") is None
    assert len(tree.GetListOfLeaves()) >= 7
    assert tree.GetBranch("nothing") is None


def test_a_branch_answers_roots_questions_about_itself_and_reads_alone(tree):
    branch = tree.GetBranch("px")
    assert (branch.GetEntries(), branch.GetTree(), branch.GetMother()) == (ENTRIES, tree, branch)
    assert (branch.GetListOfBranches().GetEntries(), branch.GetClassName()) == (0, "")
    assert min(branch.GetBasketSize(), branch.GetTotBytes() + 1, branch.GetZipBytes() + 1) > 0
    tree.GetEntry(6)
    assert (branch.GetWriteBasket() >= 0, branch.GetReadEntry()) == (True, 6)
    assert "TBranch" in repr(branch)
    px = np.zeros(1, "f")
    branch.SetAddress(px)
    assert branch.GetAddress() is not None
    assert branch.GetEntry(8) > 0
    assert px[0] == 4.0


def test_a_vector_branch_says_the_class_it_holds(path):
    t = _filled()
    assert t.GetBranch("v").GetClassName() == "vector<int>"
    assert t.GetBranch("v").ClassName() == "TBranchElement"
    assert t.GetLeaf("v").ClassName() == "TLeafElement"


def test_a_branch_of_a_class_is_the_tbranch_element_root_makes_of_one():
    t = _filled()
    branch = t.GetBranch("v")
    element = xrdroot.pyroot.TBranchElement
    assert (type(branch).__name__, branch.ClassName()) == ("TBranchElement", "TBranchElement")
    assert branch.InheritsFrom(element.Class())
    assert not branch.InheritsFrom(xrdroot.pyroot.TBranchObject.Class())
    assert element.Class().GetName() == "TBranchElement"
    assert t.GetBranch("px").ClassName() == "TBranch"


def test_a_friends_branch_is_found_by_the_tree_that_has_the_friend():
    friend = _filled()
    px = np.zeros(1, "f")
    parent = TTree("parent", "with a friend")
    parent.Branch("px", px, "px/F")
    for value in range(ENTRIES):
        px[0] = value
        parent.Fill()
    parent.AddFriend(friend, "f")
    assert parent.GetBranch("px").ClassName() == "TBranch"  # its own
    # a friend's, which ROOT's own GetBranch looks in too
    assert parent.GetBranch("v").GetClassName() == "vector<int>"
    assert parent.GetBranch("no_such_branch") is None


def test_load_tree_and_get_tree_are_the_tree_itself_for_a_tree(tree):
    assert tree.LoadTree(3) == 3 and tree.LoadTree(ENTRIES) == -2
    assert tree.GetTree() is tree and tree.GetTreeNumber() == 0
    assert tree.GetEntryNumber(4) == 4 and tree.GetEntryNumber(ENTRIES) == -1
    assert tree.GetEntries("n > 2") == 7 and tree.GetEntriesFast() == ENTRIES
    assert "entries" in repr(tree) and tree._xrd is not None


def test_a_tree_s_lists_answer_as_a_tobjarray_does():
    branches = _filled().GetListOfBranches()
    assert branches.GetEntries() == branches.GetEntriesFast() == branches.GetSize() == 6
    assert (
        branches.GetLast() == 5 and branches.At(9) is None and branches.UncheckedAt(0) is not None
    )
    assert branches.First().GetName() == "px" and branches.Last().GetName() == "rec"
    assert branches.FindObject("nothing") is None


def test_the_members_of_an_object_are_filled_by_a_leaf_list_branch():
    class Event:
        a, b = 0, 0.0

    event = Event()
    t = _filled()
    t.SetBranchAddress("rec", event)
    t.GetEntry(3)
    assert (event.a, event.b) == (3, -3.0)


def test_addresses_of_every_kind_are_read_for_a_counted_or_fixed_leaf(tmp_path):
    from xrdroot.pyroot.trees.addresses import View, address_of
    from xrdroot.pyroot.trees.store import Slot

    n, held, fixed = np.zeros(1, "i"), Cell(np.zeros(4)), (ctypes.c_float * 3)()
    t = TTree("t", "")
    t.Branch("n", n, "n/I")
    t.Branch("x", held, "x[n]/D")
    t.Branch("f", fixed, "f[3]/F")
    n[0], held.value[:], fixed[1] = 2, [1, 2, 3, 4], 5.0
    t.Fill()
    got = t._xrd.arrays()
    assert list(got["x"][0]) == [1.0, 2.0] and got["f"].tolist() == [[0.0, 5.0, 0.0]]
    view = View(np.zeros(2))
    assert address_of(view) is view
    assert "Slot 'n' of Int_t (scalar)" in repr(Slot("n", "n", "i", view))


def test_a_leaf_of_a_class_this_does_not_name_is_called_by_its_class():
    from types import SimpleNamespace

    from xrdroot.pyroot.trees.layout import _typename

    assert _typename(SimpleNamespace(classname="TLeafX", unsigned=False)) == "TLeafX"
    assert _typename(SimpleNamespace(classname="TLeafI", unsigned=True)) == "UInt_t"


def test_a_friend_without_an_index_is_read_at_the_same_entry():
    parent, friend = _filled(), _filled()
    px = np.zeros(1, "f")
    friend.SetBranchAddress("px", px)
    parent.AddFriend(friend, "f")
    parent.GetEntry(7)
    assert px[0] == 3.5


def test_show_prints_where_a_vector_is_as_root_does(capsys):
    t = _filled()
    t.Show(2)
    shown = capsys.readouterr().out.splitlines()
    assert any(line.startswith(" v               = (vector<int>*)0x") for line in shown)


def test_a_pointer_to_a_branch_handed_to_set_branch_address_is_given_the_branch() -> None:
    t, px, branch = _filled(), np.zeros(1, "f"), Cell(None)
    assert t.SetBranchAddress("px", px, branch) == 0
    assert branch.value.GetName() == "px"
    branch.value.GetEntry(4)
    assert px[0] == 2.0


def test_a_char_array_address_is_written_into_and_a_string_too_long_refused(tmp_path):
    """``TreeHelper.h``'s ``char s[10]`` is a ``CharBuffer``: a branch of ``[10]/C`` reads
    back into it, and text that would not fit is refused rather than overrun."""
    from xrdroot.cppstd.buffers import CharBuffer
    from xrdroot.pyroot.trees.addresses import address_of

    label = CharBuffer(4)
    held = address_of(label)
    held.put("abc")
    assert (str(label), list(label)) == ("abc", [97, 98, 99, 0])
    with pytest.raises(IndexError, match=r"writing 5 bytes into a char\[4\]"):
        held.put("abcd")
    assert repr(held.get()) == "'abc'"
    # A std::string is written through its assign, and a bytearray in place.
    assert address_of(bytearray(8)).holder[0] == 0


def test_a_member_of_an_empty_split_collection_reads_as_no_values():
    """ROOT writes no bytes at all for an entry whose collection holds no objects.

    The basket's offsets say such a row starts at the same place it ends, which
    with the marker byte a row usually begins with is a start past its end: no
    values, where a row of negative length would misplace every row after it.
    """
    from xrdroot.cxx import Prim
    from xrdroot.interp import Rows
    from xrdroot.tree import Branch, Jagged

    class _Basket:
        #: One object's two values, then another's one, each behind its marker byte.
        data = bytes.fromhex("01 00000001 00000002 01 00000003")

        def starts(self, low, high, offset):
            return np.array([0, 0, 9])[low:high]

        def ends(self, low, high):
            return np.array([0, 9, 14])[low:high]

    class _Branch:
        leaf = type("leaf", (), {"offset": 0})()
        column = Rows(Prim("int32", "i", 4), header=1, counted=False)

        def _spans(self, start, stop):
            return [(0, start, stop)]

        def basket(self, index):
            return _Basket()

    rows = Branch._rows(_Branch(), _Branch.column, 0, 3)
    assert isinstance(rows, Jagged)
    assert [list(row) for row in rows] == [[], [1, 2], [3]]


def test_a_counted_leaf_list_reads_the_memory_of_a_std_array_address(tmp_path) -> None:
    """``Branch("arr", &values, "arr[n]/I")`` hands ROOT a pointer to the container's own
    buffer, which it reads as ``n`` ints: the leaf list says what the leaf is, and the
    container being a ``std::array`` says only where the numbers are. ROOT-10397's own
    shape - a length per entry falling to nothing - is what a reader has to follow."""
    values, n = std.array["int", 6]([[0, 1, 2, 3, 4, 5]]), Cell(6)
    counts = [6, 0, 3]
    with TFile(str(tmp_path / "counted.root"), "RECREATE"):
        made = TTree("t", "counted")
        made.Branch("n", n, "n/I")
        made.Branch("arr", values, "arr[n]/I")
        for count in counts:
            n.value = count
            values[0:6] = [1, 2, 3, 4, 5, 6]
            made.Fill()
        made.Write()
    with TFile.Open(str(tmp_path / "counted.root")) as handle:
        tree = handle.Get("t")
        reader = TTreeReader(tree)
        read = TTreeReaderArray["int"](reader, "arr")
        seen = []
        while reader.Next():
            seen.append(list(read))
        assert seen == [[1, 2, 3, 4, 5, 6], [], [1, 2, 3]]


def test_a_write_through_a_value_reader_s_pointer_is_part_of_its_entry(tmp_path) -> None:
    """``(*v)--`` and ``*v = x`` write the entry ROOT's proxy read into memory, and the
    next ``*v`` hands that memory back until ``Next()`` loads the next entry over it.
    mp104's f77 fix-up decrements ``(*fIk)`` once per entry and reads the decremented
    value right after, so a read that re-fetched the stored entry instead would hand the
    original number back and push a one-based index into a zero-based array."""
    with TFile(str(tmp_path / "plain.root"), "RECREATE"):
        made = TTree("t", "plain")
        number = np.zeros(1, "i")
        made.Branch("ik", number, "ik/I")
        for value in (3, 4):
            number[0] = value
            made.Fill()
        made.Write()
    with TFile.Open(str(tmp_path / "plain.root")) as handle:
        reader = TTreeReader(handle.Get("t"))
        ik = TTreeReaderValue["int"](reader, "ik")
        assert reader.Next()
        assert ik.__deref__() == 3
        store_reference(1, ik.Get(), lambda left, right: left - right, True)
        assert ik.__deref__() == 2
        ik.Get().value = 7
        assert ik.__deref__() == 7
        assert reader.Next()
        assert ik.__deref__() == 4


def test_dropping_a_file_with_a_split_object_closes_its_source() -> None:
    """A split object's branches point back at its group, so no cycle may keep the file."""
    opened = xrdroot.open_root(str(SPLIT))
    source = opened._source
    reference = weakref.ref(source)
    assert opened.tree("tree").num_entries == 100
    del source, opened
    assert reference() is None


def test_a_whole_objects_member_types_are_the_files_streamer_information() -> None:
    """``Scan("*")`` names a member ``evt.Px`` only when something has a dictionary of the
    class of it, and the branch cannot say which those are: a ``TBranchElement`` holding an
    object whole carries one ``TLeafElement`` whose type is the object's, no member's. So the
    types come from the streamer information the file describes the class with, which is where
    the ``P3`` inside ``evt`` - a class nothing has a dictionary of - is told apart from the
    ``short`` beside it.
    """
    from xrdroot.pyroot.trees.player import _member_types

    with xrdroot.open_root(str(SPLIT)) as f:
        evt = f["tree"].branches["evt"]
        assert evt.typename == "dict"  # the branch's own type says nothing of a member
        types = _member_types(evt)
    assert types["I16"] == "short" and types["StlVecStr"] == "vector<string>"
    assert types["P3"] == "P3"
    assert types["SliceF64"] == "double*"


def test_a_branch_of_a_tree_no_file_has_streamed_yet_offers_no_types() -> None:
    """A tree still being filled has no streamer information behind its branches, so every
    member of an object it holds is scanned - a guess that left one out would lose a column
    ROOT prints."""
    from xrdroot.pyroot.trees.player import _member_types

    assert _member_types(SimpleNamespace()) == {}


def test_a_leaf_list_may_repeat_a_leaf_name_of_another_branch(tmp_path) -> None:
    """ROOT-10397: ``Branch("z", &z, "n/I:z[n]/F")`` beside ``Branch("n", &n, "n/I")`` is a
    branch whose own leaves are ``n`` and ``z``; a leaf listed this way belongs to its branch,
    so its column is ``z.n`` and the tree's ``n`` is another column, not a clash. The array a
    reader takes from it is ``z.z``, counted by the branch's own ``n``."""
    rec = np.zeros(1, dtype=[("n", "i4"), ("z", "f4", (10,))])
    n = np.zeros(1, "i4")
    with TFile(str(tmp_path / "clash.root"), "RECREATE"):
        made = TTree("t", "t")
        made.Branch("n", n, "n/I")
        made.Branch("rec", rec, "n/I:z[n]/F")
        for count in (7, 3):
            n[0], rec["n"][0] = count, count
            rec["z"][0][:count] = np.arange(count, dtype="f4")
            made.Fill()
        made.Write()
    with TFile.Open(str(tmp_path / "clash.root")) as handle:
        tree = handle.Get("t")
        # The branch's own leaves are named after it, which is the column a reader asks for.
        assert {leaf.GetName() for leaf in tree.GetListOfLeaves()} == {"n", "rec.n", "rec.z"}
        reader = TTreeReader(tree)
        arr = TTreeReaderArray["float"](reader, "rec.z")
        seen = []
        while reader.Next():
            seen.append([float(one) for one in arr])
        assert seen == [[0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0], [0.0, 1.0, 2.0]]


def test_dropping_the_baskets_lets_the_next_read_fetch_them_again(path) -> None:
    """``roottest/root/tree/basket/basket`` scans three entries, calls ``DropBaskets`` and scans
    the same entries again, which answers the same values out of baskets read once more."""
    with xrdroot.open_root(path) as f:
        tree = wrap(f["t"])
        assert tree.GetEntry(3) > 0
        assert tree.GetBranch("px").GetListOfBaskets().At(0) is not None
        tree.DropBaskets()
        assert tree.GetBranch("px").GetListOfBaskets().At(0) is None
        px = ctypes.c_float()
        assert tree.SetBranchAddress("px", px) == 0
        assert tree.GetEntry(3) > 0 and px.value == 1.5


def test_a_tree_read_from_a_file_answers_the_cache_it_reads_through(tmp_path) -> None:
    """``roottest/root/tree/reader/numberBranchesRead`` asks a tree for its read cache -
    ``TTree::GetReadCache(f, kTRUE)`` makes one of ROOT's default size - and a cache belongs
    to one tree, so a file's other tree is answered with none."""
    with xrdroot.create(str(tmp_path / "two.root")) as f:
        for name in ("t", "u"):
            made = _filled()
            made.SetName(name)
            made.SetDirectory(f)
            made.Write()
    with TFile.Open(str(tmp_path / "two.root")) as handle:
        tree, other = handle.Get("t"), handle.Get("u")
        assert tree.GetReadCache() is None and tree.GetReadCache(handle) is None
        made = tree.GetReadCache(handle, True)
        assert made is not None and made.GetTree() is tree
        assert tree.GetReadCache(handle) is made and tree.GetReadCache() is made
        assert other.GetReadCache(handle) is None


def test_a_friend_answers_the_tree_it_was_added_to() -> None:
    """``roottest/root/tree/interpreted/friends`` asks a friend for its parent tree - ROOT's
    ``TFriendElement::GetParentTree`` - and reads that tree's name and branches."""
    parent, friend = _filled(), _filled()
    assert parent.GetParentTree() is None
    parent.AddFriend(friend)
    assert friend.GetParentTree() is parent
    other = _filled()
    other.AddFriend(friend)
    assert friend.GetParentTree() is other  # the last tree to take it, as the last element would
    assert parent.AddFriend("nowhere.root/none") is not None  # a zombie friend has no parent


def test_a_tree_only_filled_so_far_is_still_scanned_by_the_branches_it_has(capsys) -> None:
    """``Scan()`` with no expression names every branch of the tree, and a tree that has been
    filled but written nowhere is scanned from what it holds, not from a file it does not have:
    roottest's ``runsimple.C`` scans a just-filled tree twice - before and after
    ``ResetBranchAddresses`` - so reading the file side of it unguarded is a crash, not a scan.
    """
    made = TTree("t", "simple tree")
    number = np.zeros(1, "i")
    made.Branch("ik", number, "ik/I")
    for value in (3, 4):
        number[0] = value
        made.Fill()
    assert made.Scan() == 2
    printed = capsys.readouterr().out
    # ROOT titles a column with its formula's leaf name, which qualifies a plain branch with the
    # leaf it carries: "ik.ik", as runsimple's own reference prints "value.val" for "value".
    assert "*    Row   *     ik.ik *" in printed
    assert "*        1 *         4 *" in printed
