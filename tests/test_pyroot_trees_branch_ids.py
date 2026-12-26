"""What a branch's identifier, a leaf's full name and a leaf's address answer.

Four names ROOT's own tree tests use, and what they answer:

* ``TBranchElement::GetID`` - ``fID``, the streamer element of the class a branch was split
  from. ``roottest/root/io/ignoretobject`` prints ``name: br1.fX id: 1`` for a member of a
  class deriving from ``TObject``, and looks the element's name and type up by that number.
* ``TBranch::BackFill`` - re-read the entry the tree is on into the branch's address, and
  answer the bytes. ``roottest/root/tree/cache/assertTooSmall.C`` back-fills every branch of
  an entry it read, to hand the cluster its data.
* ``TLeafElement::GetFullName`` - ``branch.leaf``, or the branch alone for a leaf of an
  object. ``roottest/root/tree/branches/execLeafFullName.cxx`` prints it for every leaf of a
  split object and a collection.
* ``TLeaf::SetAddress`` - point one leaf of a leaf list at a caller's own variable.
  ``roottest/root/tree/leaves/runarraysize.C`` does ``br1->GetLeaf("njets")->SetAddress(
  &JETS1.njets)`` and then reads entries into that struct.

Every value here is the number ROOT's own program prints: the ids are counted with the base
class first, and a leaf's full name joins the branch's name to the leaf's exactly as ROOT's
two ``GetFullName``s do.
"""

from __future__ import annotations

import ctypes

import numpy as np
import pytest

import xrdroot
from pyrootsupport import expect, fresh
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot import TTree
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import wrap

#: Entries of the tree the reading tests are given, and of the one they read back.
ENTRIES = 4

#: The class ``ignoretobject`` splits: a base class the branch ``br1.TObject`` stands for,
#: then three members, whose elements ROOT numbers 1, 2 and 3.
ID_CLASSES = r"""
#include "TObject.h"
class A : public TObject {
public:
   A() : fX(0), fY(0), fZ(0) {}
   int fX;
   int fY;
   int fZ;
};
void identifiers() {}
"""

#: A class with a container member and a string member: what a leaf of an object is named by.
MEMBER_CLASSES = r"""
#include <string>
#include <vector>
class Outer {
public:
   Outer() : fV(), fS() {}
   std::vector<int> fV;
   std::string fS;
};
void members() {}
"""

#: The class ``execLeafFullName`` splits: a member whose branch is one ``TClonesArray``, whose
#: one leaf is the count and is named after the branch with an underscore.
CLONES_CLASSES = r"""
#include "TClonesArray.h"
#include "TObject.h"
class Hit : public TObject {
public:
   Hit() : fX(0) {}
   int fX;
};
class Evt {
public:
   Evt() : fArr("Hit", 4) {}
   TClonesArray fArr;
};
void clones() {}
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    declared_before = dict(DECLARED)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared_before)


def _counting() -> np.ndarray:
    """A record a leaf list splits: a count, and an array it counts."""
    return np.zeros(1, dtype=[("njets", "i4"), ("et", "f4", (3,))])


@pytest.fixture
def read_tree():
    """A tree written, and read back through the file, as ``TFile::Get`` hands one over."""
    px, n, vec = np.zeros(1, "f"), np.zeros(1, "i"), std.vector["int"]()
    tree = TTree("t", "read")
    tree.Branch("px", px, "px/F")
    tree.Branch("n", n, "n/I")
    tree.Branch("v", vec)
    for i in range(ENTRIES):
        px[0], n[0] = i * 0.5, i
        vec.assign(range(i))
        tree.Fill()
    with xrdroot.create("read.root") as handle:
        tree.SetDirectory(handle)
        tree.Write()
    with xrdroot.open_root("read.root") as handle:
        yield wrap(handle["t"])


def test_a_branch_answers_the_identifier_the_class_gave_its_member() -> None:
    """The oracle's ``name: br1.fX id: 1``: ROOT numbers a class's streamer elements with
    its base class's first, so the first member of a class deriving from ``TObject`` is 1 -
    and the branch of the base itself is 0, the object's own element."""
    run_source(ID_CLASSES, "identifiers.C")
    tree = TTree("t", "identifiers")
    tree.Branch("br1.", DECLARED["A"]())
    tree.Fill()
    under = {sub.GetName(): sub.GetID() for sub in tree.GetBranch("br1.").GetListOfBranches()}
    expect(
        (under.get("br1.TObject"), 0),
        (under.get("br1.fX"), 1),
        (under.get("br1.fY"), 2),
        (under.get("br1.fZ"), 3),
        (tree.GetBranch("br1.").GetID(), -2),
    )


def test_a_branch_of_plain_numbers_answers_the_identifier_of_a_branch_with_no_element() -> None:
    """``TBranch``'s own answer: a branch that stands for no streamer element at all - a leaf
    list's, or one collection's - is -1, which is what ROOT's ``TBranch::GetID`` returns for
    every branch that is not a ``TBranchElement``."""
    tree = TTree("t", "plain")
    tree.Branch("jets", _counting(), "njets/I:et[njets]/F")
    tree.Branch("v", std.vector["int"]())
    expect((tree.GetBranch("jets").GetID(), -1), (tree.GetBranch("v").GetID(), -1))


def test_a_leaf_answers_its_full_name_with_the_branch_it_belongs_to() -> None:
    """``TLeaf::GetFullName``: a leaf list's leaves are ``branch.leaf``, so ``jets.njets`` and
    ``jets.et`` for the one branch - the names ``execGetBranch`` prints."""
    tree = TTree("t", "names")
    branch = tree.Branch("jets", _counting(), "njets/I:et[njets]/F")
    named = {leaf.GetName(): leaf.GetFullName() for leaf in branch.GetListOfLeaves()}
    expect((named.get("njets"), "jets.njets"), (named.get("et"), "jets.et"))


def test_a_branch_named_with_a_trailing_dot_takes_the_leaf_name_straight_after_it() -> None:
    """A branch whose own name ends in a dot - one a macro makes as ``Branch("jets.", &jets)``
    - has the leaf's own name put straight after it: no dot is doubled."""
    tree = TTree("t", "names")
    branch = tree.Branch("jets.", _counting(), "njets/I:et[njets]/F")
    named = {leaf.GetName(): leaf.GetFullName() for leaf in branch.GetListOfLeaves()}
    expect((named.get("njets"), "jets.njets"), (named.get("et"), "jets.et"))


def test_the_leaf_of_a_top_level_collection_answers_the_count_name_of_its_branch() -> None:
    """``TLeafElement::GetFullName`` for a branch of ``fType`` 4: the collection's one leaf is
    the count, which ROOT names ``branch_`` - ``vec_`` in the branch ``vec``."""
    tree = TTree("t", "names")
    branch = tree.Branch("vec", std.vector["int"]())
    expect(([leaf.GetFullName() for leaf in branch.GetListOfLeaves()], ["vec_"]))


def test_the_leaf_of_a_clones_array_answers_the_count_name_its_branch_carries() -> None:
    """``execLeafFullName``'s ``arr_``: a branch of a ``TClonesArray`` has one leaf, the count,
    which ROOT names after the branch it counts with an underscore - ``evt.fArr_`` for the
    member's own branch ``evt.fArr``."""
    run_source(CLONES_CLASSES, "clones.C")
    tree = TTree("t", "names")
    top = tree.Branch("evt.", DECLARED["Evt"]())
    tree.Fill()
    named = {
        sub.GetName(): [leaf.GetFullName() for leaf in sub.GetListOfLeaves()]
        for sub in top.GetListOfBranches()
    }
    expect((named.get("evt.fArr"), ["evt.fArr_"]))


def test_a_leaf_of_an_object_answers_the_branch_it_stands_for() -> None:
    """A leaf of a split object is named after its branch already, so ROOT answers the
    branch's own name: ``o.fV_`` for the container member - the underscore the collection
    adds - and ``o.fS`` for the string, which is no collection at all."""
    run_source(MEMBER_CLASSES, "members.C")
    tree = TTree("t", "names")
    top = tree.Branch("o.", DECLARED["Outer"]())
    tree.Fill()
    named = {
        sub.GetName(): [leaf.GetFullName() for leaf in sub.GetListOfLeaves()]
        for sub in top.GetListOfBranches()
    }
    expect((named.get("o.fV"), ["o.fV_"]), (named.get("o.fS"), ["o.fS"]))


def test_a_branch_answers_its_own_name_as_its_full_name() -> None:
    """``TBranch::GetFullName``: whatever path a branch is reached by is already its name, so
    ``execGetBranch`` prints the same words for an ordinary branch's ``GetName`` and its
    ``GetFullName`` - and a branch a macro named with its trailing dot keeps that dot.
    """
    tree = TTree("t", "names")
    tree.Branch("jets", _counting(), "njets/I:et[njets]/F")
    tree.Branch("jets.", _counting(), "njets/I:et[njets]/F")
    tree.Branch("v", std.vector["int"]())
    found = [tree.GetBranch(name).GetFullName() for name in ("jets", "jets.", "v")]
    expect((found, ["jets", "jets.", "v"]))


def test_a_split_branch_answers_the_dotted_path_it_is_reached_by() -> None:
    """A sub-branch of a split object is printed by its whole path - ``execGetBranch``'s
    ``branch full name: p.f`` - which is the name the tree hands it out under, while ROOT's
    short name for it is the member alone.
    """
    run_source(MEMBER_CLASSES, "members.C")
    tree = TTree("t", "names")
    top = tree.Branch("o.", DECLARED["Outer"]())
    tree.Fill()
    named = {sub.GetName(): sub.GetFullName() for sub in top.GetListOfBranches()}
    expect((named.get("o.fV"), "o.fV"), (named.get("o.fS"), "o.fS"))


def test_back_fill_reads_the_entry_the_tree_is_on_into_the_branch_address(read_tree) -> None:
    """``TBranch::BackFill`` fills the address from the entry the tree read, and answers its
    bytes: the four of one float, over an address something else has overwritten since."""
    px = ctypes.c_float()
    read_tree.SetBranchAddress("px", px)
    read_tree.GetEntry(2)
    px.value = -1.0
    expect((read_tree.GetBranch("px").BackFill(), 4), (float(px.value), 1.0))


def test_back_fill_of_a_branch_with_no_address_fills_nothing(read_tree) -> None:
    """A branch nothing bound an address to has nowhere to fill, so it answers 0 - as ROOT's
    ``BackFill`` does for a branch whose ``fAddress`` is null."""
    read_tree.GetEntry(1)
    expect((read_tree.GetBranch("n").GetAddress(), None), (read_tree.GetBranch("n").BackFill(), 0))


def test_back_fill_of_a_branch_still_being_filled_answers_nothing() -> None:
    """A tree being filled has read no entry, and ROOT's ``BackFill`` asks ``fReadEntry``
    first: nothing comes back even though the address is there."""
    px = np.zeros(1, "f")
    tree = TTree("t", "filling")
    tree.Branch("px", px, "px/F")
    px[0] = 3.0
    tree.Fill()
    bound = ctypes.c_float()
    tree.SetBranchAddress("px", bound)
    expect((tree.GetReadEntry(), -1), (tree.GetBranch("px").BackFill(), 0))


def test_a_leaf_set_at_a_variable_fills_it_when_an_entry_is_read(read_tree) -> None:
    """``leaf->SetAddress(&jets.njets)``, as ``runarraysize`` re-points a leaf list's leaves:
    after it, an entry read fills the caller's own variable, and no other leaf of the branch
    has to be bound for it."""
    n = ctypes.c_int()
    read_tree.GetBranch("n").GetLeaf("n").SetAddress(n)
    read_tree.GetEntry(3)
    expect((n.value, 3))


def test_a_leaf_set_at_no_address_leaves_the_tree_unbound(read_tree) -> None:
    """ROOT's null address binds nothing; reading an entry then leaves the caller's own
    variables alone, which is what ``SetBranchAddress(0)`` asks for."""
    n = ctypes.c_int()
    read_tree.GetBranch("n").GetLeaf("n").SetAddress(None)
    read_tree.GetEntry(3)
    expect((read_tree.GetBranch("n").GetAddress(), None), (n.value, 0))


#: The pair ``execGetBranch`` builds: an object of one member beside a plain branch of that
#: member's own name, so ``x`` reaches two different leaves of the tree.
SPLIT_CLASSES = r"""
class Int {
public:
   Int() : x(0) {}
   int x;
};
void split() {}
"""


@pytest.fixture
def split_tree():
    """``execGetBranch``'s tree: an object branch ``i`` split into ``i.x`` beside a plain ``x``."""
    run_source(SPLIT_CLASSES, "split.C")
    tree = TTree("t", "split")
    held = DECLARED["Int"]()
    held.x = -1
    tree.Branch("i", held)
    tree.Branch("x", np.full(1, 1, "i4"), "x/I")
    tree.Fill()
    return tree


def test_a_member_branch_keeps_the_member_as_its_short_name_and_the_path_as_its_full_one(
    split_tree,
) -> None:
    """``execGetBranch``'s table: the sub-branch of ``i`` is named ``x`` and reached as ``i.x``,
    while the tree's own branch of that name is both ``x``. ROOT prints ``x`` and ``i.x``."""
    named = {
        sub.GetFullName(): (sub.GetName(), sub.GetFullName())
        for sub in split_tree.GetBranch("i").GetListOfBranches()
    }
    expect((named.get("i.x"), ("x", "i.x")))


def test_get_branch_answers_a_top_branch_by_its_name_and_no_member_by_its_path(
    split_tree,
) -> None:
    """ROOT's ``TTree::GetBranch`` asks every branch for a *name*, so ``i.x`` - a member's path
    and not the member's name, which is ``x`` - answers nothing, while ``x`` answers the branch
    the tree itself made of that name. A macro reaches a member by the path through
    ``SearchBranchWithCompositeName``, which the reader and ``SetBranchAddress`` both try."""
    top = split_tree.GetBranch("x")
    expect(
        (split_tree.GetBranch("i.x"), None),
        (top.GetName(), "x"),
        (top.GetFullName(), "x"),
        (top.GetListOfLeaves()[0].GetTitle(), "x/I"),
    )


def test_a_leaf_of_a_member_branch_answers_the_whole_path_to_it(split_tree) -> None:
    """The leaf of the member is ``x`` too, so ROOT answers the branch's path for it - ``i.x``
    - and the leaf of the top branch joins the two names it has, ``x.x``."""
    beneath = split_tree.GetBranch("i").GetListOfBranches()
    member = beneath.FindObject("x").GetListOfLeaves()[0]
    top = split_tree.GetBranch("x").GetListOfLeaves()[0]
    expect(
        (member.GetName(), "x"),
        (member.GetFullName(), "i.x"),
        (top.GetName(), "x"),
        (top.GetFullName(), "x.x"),
    )


def test_a_reader_of_a_dotted_name_reads_a_top_branch_before_a_split_members_path() -> None:
    """A tree with branch ``v`` and leaf ``a`` beside a split ``w`` whose member is also
    ``v.a`` reads ``v.a`` from branch ``v``, as ROOT's composite-name search does before
    the whole name is tried as a path."""
    run_source(
        "struct Inner { int a; Inner() : a(0) {} };\n"
        "struct Outer { int b; Inner v; Outer() : b(0), v() {} };\n"
        "void dotted() {}",
        "dotted.C",
    )
    tree = TTree("t", "dotted")
    inner = DECLARED["Inner"]()
    inner.a = 64
    tree.Branch("v", inner, "a/I")
    outer = DECLARED["Outer"]()
    outer.v.a = 132
    tree.Branch("w", outer)
    tree.Fill()
    from xrdroot.pyroot.trees.reader import TTreeReader, TTreeReaderValue

    reader = TTreeReader(tree)
    value = TTreeReaderValue(reader, "v.a")
    reader.Next()
    expect((int(value.Get().value), 64))


def test_a_reader_of_a_dotted_name_binds_the_branch_the_path_names(split_tree) -> None:
    """``TTreeReaderValue<int> rix(r, "i.x")`` reads the member and ``rxx(r, "x.x")`` the branch
    at the top of the tree, which is the pair ``execGetBranch`` sets up: a member's short name
    alone would answer the top branch of that name, and the path answers the member."""
    from xrdroot.pyroot.trees.reader import TTreeReader, TTreeReaderValue

    reader = TTreeReader(split_tree)
    member, top = TTreeReaderValue(reader, "i.x"), TTreeReaderValue(reader, "x.x")
    reader.Next()
    expect(
        (member.GetLeaf().GetFullName(), "i.x"),
        (top.GetLeaf().GetFullName(), "x.x"),
        (int(member.Get().value), -1),
        (int(top.Get().value), 1),
    )


def test_a_full_name_is_the_t_string_root_declares_and_not_a_plain_string(split_tree) -> None:
    """``TBranch.h`` and ``TLeaf.h`` both declare ``TString GetFullName() const``, so a macro
    prints ``leaf->GetFullName().Data()`` - ``execLeafFullName`` does, once a leaf. A ``str``
    has no ``Data`` and the macro died on it; the ``TString`` compares equal to its text, which
    is what every caller here wants of it."""
    from xrdroot.pyroot.core.strings import TString

    beneath = split_tree.GetBranch("i").GetListOfBranches()
    leaf = beneath.FindObject("x").GetListOfLeaves()[0]
    branch = leaf.GetBranch()
    assert branch is not None
    expect(
        (isinstance(leaf.GetFullName(), TString), True),
        (isinstance(branch.GetFullName(), TString), True),
        (leaf.GetFullName().Data(), "i.x"),
        (branch.GetFullName().Data(), "i.x"),
    )
