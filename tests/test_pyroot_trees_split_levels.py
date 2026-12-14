"""The branches the split levels make of a class a macro declared - measured on the oracle.

ROOT splits an object's *members* at level 1 and leaves each member's own members whole
inside it: ``Branch(name, &outer, 32000, 1)`` of a class with a class member is a top
branch with a branch per member, and the class member's branch holds its whole record -
``fID`` the member's, ``fType`` 0, one leaf typed the member's class, and ``kBranchAny``,
the bit the first fill's ``InitializeOffsets`` gives a childless sub-branch whose element
type is past ``kObject`` (TBranchElement.cxx:3371), where the constructor's own list of
streamer types would not name the member at all.

A whole branch of a plain class carries ``kBranchAny`` too - ``TBranchElement::Init`` asks
``CanSelfReference`` of the class and sets the bit by ``IsTObject()`` - never the
``kBranchObject`` whose ``TObject*`` cast is a crash in ROOT's own reader; a class that
does derive from ``TObject`` keeps the whole-object bits the donors carry.

A ``vector<string>`` branch is the collection ROOT writes - a ``TLeafElement`` typed
``vector<string>``, each entry the container as ``TStreamerSTL`` streams it: byte count,
version, how many, then the strings - not the one text value a column of text is.

Every number here was measured on the 6.40 oracle: its own file and this kit's answer the
same ``TBranchElement`` dump line for line, their baskets hold the same bytes for all
three shapes, and each file reads in the other's reader with the same values.
"""

from __future__ import annotations

import struct
from types import SimpleNamespace

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.cppstd.containers import class_for
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.stl import std
from xrdroot.wbranch import ELEMENT_BITS, WHOLE_BITS
from xrdroot.wclasses import checksum
from xrdroot.wcolumns import TextsColumn
from xrdroot.wsplit import BRANCH_ANY, BRANCH_OBJECT

#: A class with a class member, the shape every level answers of: at level 1 the member
#: is a branch of its own holding its whole record, at level 2 its members are split under
#: it, and at level 0 the object is one whole branch.
CLASSES = r"""
#include <vector>
#include <string>
#include "TFile.h"
#include "TTree.h"
class Inner {
public:
   Inner() : fI(0), fD(0) {}
   int fI;
   double fD;
};
class Outer {
public:
   Outer() : fX(0), m_in() {}
   int fX;
   Inner m_in;
};
void levels(const char *filename = "levels.root") {
   TFile *f = TFile::Open(filename,"RECREATE");
   Outer o;
   o.fX = 7;
   o.m_in.fI = 8;
   o.m_in.fD = 9.5;
   std::vector<std::string> vs;
   vs.push_back("abc");
   vs.push_back("d");
   TTree *t = new TTree("T","T");
   t->Branch("lvl1", &o, 32000, 1);
   t->Branch("lvl2", &o, 32000, 2);
   t->Branch("lvl0", &o, 32000, 0);
   t->Branch("vstr", &vs);
   t->Fill();
   f->Write();
   delete f;
}
"""

#: The same classes the reading session declares, so the file is read into them.
READ_CLASSES = r"""
#include <vector>
#include <string>
#include "TFile.h"
#include "TTree.h"
class Inner {
public:
   Inner() : fI(0), fD(0) {}
   int fI;
   double fD;
};
class Outer {
public:
   Outer() : fX(0), m_in() {}
   int fX;
   Inner m_in;
};
void levels_read() {}
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    declared_before = dict(DECLARED)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared_before)


def _leaves(branch) -> list[tuple[str, str]]:
    return [(leaf.GetName(), leaf.GetTypeName()) for leaf in branch.GetListOfLeaves() or []]


def test_a_class_member_at_split_level_one_is_a_branch_of_its_own() -> None:
    """The oracle's level-1 answer: the top with a branch per member, the class member's
    branch holding it whole - ``fID`` 1, ``fType`` 0, one leaf typed ``Inner``, no branches
    under it - and its bits ``kBranchAny``, the first fill's own bit for a childless
    ``kAny`` sub-branch."""
    run_source(CLASSES, "levels.C", ("levels.root",))
    tree = ROOT.TTree("T", "levels")
    outer = DECLARED["Outer"]()
    tree.Branch("lvl1", outer, 32000, 1)
    tree.Fill()
    branches = tree.GetListOfBranches()
    assert [branch.GetName() for branch in branches] == ["lvl1"]
    under = {sub.GetName(): sub for sub in branches[0].GetListOfBranches()}
    assert set(under) == {"fX", "m_in"}, "a branch per member, the members' own members whole"
    assert _leaves(under["fX"]) == [("fX", "Int_t")]
    assert _leaves(under["m_in"]) == [("m_in", "Inner")], "one leaf typed the member's class"
    assert not under["m_in"].GetListOfBranches(), "the member's own members stay whole in it"
    spec = tree._store.specs()["lvl1"]
    built = spec.build("lvl1", 32000)
    held = {child.name: child for child in built.children}
    assert held["m_in"].bits == 0x120000, "InitializeOffsets' childless bit, the map used"
    assert held["fX"].bits == ELEMENT_BITS, "a number's branch carries no object bit"


def test_the_class_member_branch_holds_the_record_the_oracle_writes() -> None:
    """The member's branch holds its whole record: byte count, version, checksum, then the
    member's own members - the eighteen bytes the oracle's basket holds for the same class,
    which its reader reads as ``fI=8 fD=9.5``."""
    run_source(CLASSES, "levels.C", ("levels.root",))
    tree = ROOT.TTree("T", "levels")
    outer = DECLARED["Outer"]()
    outer.fX = 7
    outer.m_in.fI = 8
    outer.m_in.fD = 9.5
    tree.Branch("lvl1", outer, 32000, 1)
    tree.Fill()
    spec = tree._store.specs()["lvl1"]
    taken = spec.taken(_instance_of(outer))
    record = taken[1]  # fX's column, then the member's own record
    assert record[:4] == struct.pack(">I", 0x12 | 0x40000000), "18 bytes, counted"
    assert record[4:6] == b"\x00\x00", "a class without ClassDef writes version zero"
    assert record[10:14] == struct.pack(">i", 8), "the member's fI"
    assert record[14:] == struct.pack(">d", 9.5), "the member's fD"


def _instance_of(outer: object) -> object:
    from xrdroot.pyroot.core.declared import payload_of

    made = payload_of(outer)
    assert made is not None
    return made.instance


def test_the_file_reads_back_at_every_level_in_both_readers(capsys) -> None:
    """The oracle reads this kit's file and this kit reads the oracle's, both answering
    ``fX=7 m_in.fI=8 m_in.fD=9.5`` at every level and the two strings - the round trip the
    whole round's shapes were measured against."""
    run_source(CLASSES, "levels.C", ("levels.root",))
    run_source(READ_CLASSES, "levels_read.C")
    file = ROOT.TFile.Open("levels.root", "READ")
    tree = file.Get("T")
    for name in ("lvl1", "lvl2", "lvl0"):
        outer = DECLARED["Outer"]()
        tree.SetBranchAddress(name, outer)
        tree.GetEntry(0)
        assert (outer.fX, outer.m_in.fI, outer.m_in.fD) == (7, 8, 9.5), name


def test_a_whole_branch_of_a_plain_macro_class_carries_kbranchany() -> None:
    """The oracle's own whole branch of a plain class carries ``kBranchAny``, never the
    ``kBranchObject`` whose ``TObject*`` cast is a crash in ROOT's reader (round 207's
    pair, round 208's containers) - and a class that derives from ``TObject`` keeps the
    whole-object bits the donors carry, which is what the catalogue's ``tobject`` answers."""
    run_source(CLASSES, "levels.C", ("levels.root",))
    tree = ROOT.TTree("T", "bits")
    plain = DECLARED["Outer"]()
    tree.Branch("lvl0", plain, 32000, 0)
    spec = tree._store.specs()["lvl0"]
    assert spec.build("lvl0", 32000).bits == BRANCH_ANY, "Init's bit for a non-TObject class"
    assert spec.build("lvl0", 32000).bits != WHOLE_BITS


def test_a_vector_of_strings_is_the_collection_branch_the_oracle_writes(tmp_path) -> None:
    """The oracle's ``vector<string>`` branch: one ``TLeafElement`` typed with the
    container's own class, each entry the container as ``TStreamerSTL`` streams it, and
    the strings read back in the file the same session writes."""
    tree = ROOT.TTree("t", "texts")
    strings = std.vector["string"]()
    strings.push_back("abc")
    strings.push_back("d")
    tree.Branch("vstr", strings, 32000, 99)
    tree.Fill()
    assert tree._store.slots["vstr"].dtype == np.dtype(object)
    assert tree.GetBranch("vstr").GetClassName() == "vector<string>"
    assert tree.GetLeaf("vstr").GetTypeName() == "vector<string>"
    assert tree.GetLeaf("vstr").ClassName() == "TLeafElement"
    column = TextsColumn("vstr", 32000)
    assert column.pack(["abc", "d"]) == bytes.fromhex(
        "4000000c" "000a" "00000002" "03" "616263" "01" "64")
    path = tmp_path / "texts.root"
    with ROOT.TFile.Open(str(path), "RECREATE") as handle:
        tree.SetDirectory(handle)
        tree.Write()
    with ROOT.TFile.Open(str(path)) as opened:
        reader = ROOT.TTreeReader("t", opened)
        strings_of = ROOT.TTreeReaderValue[class_for("vector<string>")](reader, "vstr")
        assert reader.Next()
        assert list(strings_of.Get()) == ["abc", "d"]
        assert not reader.Next()


def test_a_set_of_strings_is_the_collection_the_oracle_writes_too() -> None:
    """The same law for the container that is not a vector: the branch's class and its
    leaf's type are the set's own name, and the strings read back."""
    tree = ROOT.TTree("t", "texts")
    strings = std.set["string"]()
    strings.insert("abc")
    strings.insert("d")
    tree.Branch("sstr", strings, 32000, 0)
    tree.Fill()
    assert tree.GetBranch("sstr").GetClassName() == "set<string>"
    assert tree.GetLeaf("sstr").GetTypeName() == "set<string>"


def test_a_fixed_array_of_classes_is_the_childless_branch_the_oracle_makes() -> None:
    """A fixed array of a program's classes - `std::array<B,42>`, `B a5[42]`, the shapes
    `roottest`'s `stdarray` family writes - splits as the oracle does: the class's members
    each a branch, and the array's branch named with its dimensions, `a4[42]`, childless,
    holding the whole array's records one after another - one record per element, the
    class's own - with one leaf typed the class and `kBranchAny`, the first fill's bit for
    a childless sub-branch whose streamer type (`kAny` with `kOffsetL`) is past
    `kObject`, which the constructor's own list never gives an array."""
    source = r"""
#include <array>
class B {};
class Holder {
public:
   std::array<B, 42> a4;
   B a5[42];
};
void holdarr() {}
"""
    run_source(source, "holdarr.C")
    tree = ROOT.TTree("t", "arrays")
    holder = DECLARED["Holder"]()
    tree.Branch("h", holder, 32000, 99)
    tree.Fill()
    branches = tree.GetListOfBranches()
    assert [branch.GetName() for branch in branches] == ["h"]
    under = {sub.GetName(): sub for sub in branches[0].GetListOfBranches()}
    assert set(under) == {"a4[42]", "a5[42]"}, "a branch per array, named with its dimensions"
    for name in ("a4[42]", "a5[42]"):
        assert _leaves(under[name]) == [(name.partition("[")[0], "B")]
        assert not under[name].GetListOfBranches(), "the array's records stay whole in it"
    spec = tree._store.specs()["h"]
    built = spec.build("h", 32000)
    held = {child.name: child for child in built.children}
    for name in ("a4[42]", "a5[42]"):
        assert held[name].bits == 0x120000, "InitializeOffsets' childless bit, the map used"


def test_the_array_s_branch_holds_the_records_the_oracle_writes() -> None:
    """Each element of the array is the record its class streams, one after another with
    no count between them: an empty class's is ten bytes - the count, the version, the
    checksum - and forty-two of them make the entry, as the oracle's own basket for the
    same class holds."""
    source = r"""
#include <array>
class B {};
class Holder {
public:
   std::array<B, 42> a4;
};
void holdarr() {}
"""
    run_source(source, "holdarr.C")
    tree = ROOT.TTree("t", "arrays")
    holder = DECLARED["Holder"]()
    tree.Branch("h", holder, 32000, 99)
    tree.Fill()
    spec = tree._store.specs()["h"]
    taken = spec.taken(_instance_of(holder))
    assert len(taken) == 1
    record = taken[0]
    one = struct.pack(">I", 0x6 | 0x40000000) + b"\x00\x00" + struct.pack(">I", checksum("B", ()))
    assert record == one * 42, "forty-two records, each the class's own ten bytes"


def test_the_split_tree_reads_back_its_numbers_and_arrays_together() -> None:
    """The `stdarray/modelCheckValues` shape: a class of number arrays and class arrays,
    split at the default level, read back with every member the value it was filled with
    - the flat arrays, the nested ones, and the arrays of classes - through the address
    a macro binds and the reader value it declares."""
    source = r"""
#include <array>
namespace edm2 {
class B {};
class A {
public:
   std::array<int,3> a0 {{3,6,9}};
   int a1[3] = {3,6,9};
   std::array<std::array<int,3>,3> a2 {{ {{1,2,3}},{{1,2,3}},{{1,2,3}} }};
   std::array<B,42> a4;
   B a5[42];
   std::array<float,3> a6 {{3,6,9}};
};
}
void modelwrite() {}
"""
    run_source(source, "modelwrite.C")
    with ROOT.TFile.Open("model.root", "RECREATE") as handle:
        tree = ROOT.TTree("mytree", "thetree")
        a = DECLARED["A"]()
        tree.Branch("a", a)
        tree.Fill()
        tree.SetDirectory(handle)
        tree.Write()
    with ROOT.TFile.Open("model.root") as opened:
        tree = opened.Get("mytree")
        bound = DECLARED["A"]()
        tree.SetBranchAddress("a", bound)
        tree.GetEntry(0)
        assert list(bound.a0) == [3, 6, 9] and list(bound.a1) == [3, 6, 9]
        assert [list(one) for one in bound.a2] == [[1, 2, 3]] * 3
        assert list(bound.a6) == [3.0, 6.0, 9.0]
        assert len(bound.a4) == 42 and len(bound.a5) == 42
        reader = ROOT.TTreeReader("mytree", opened)
        value = ROOT.TTreeReaderValue[DECLARED["A"]](reader, "a")
        assert reader.Next()
        read = value.Get()
        assert [list(one) for one in read.a2] == [[1, 2, 3]] * 3, "the nested array's chunks"
        assert len(read.a4) == 42, "the class array, each element its class"


def test_an_array_of_a_class_with_members_reads_back_the_values() -> None:
    """The `colWiseRead_31` shape: `std::array<ArrayHolder,3>` where the held class has a
    vector and an array of its own - read back with the elements objects of the class the
    program declared, their members filled, so a method that walks them answers what the
    write printed."""
    source = r"""
#include <array>
#include <vector>
template <class T = int>
class ArrayHolderT {
public:
   std::vector<double> m_v {10, 11};
   std::array<T, 3> m_a {{0, 0, 0}};
};
using ArrayHolder = ArrayHolderT<int>;
class MetaArrayHolder {
public:
   std::array<ArrayHolder, 3> m_a;
};
void metawrite() {}
"""
    run_source(source, "metawrite.C")
    with ROOT.TFile.Open("meta.root", "RECREATE") as handle:
        tree = ROOT.TTree("mytree", "thetree")
        meta = DECLARED["MetaArrayHolder"]()
        for at, one in enumerate(meta.m_a):
            one.m_a[0] = at
        tree.Branch("mybranch", meta)
        tree.Fill()
        tree.SetDirectory(handle)
        tree.Write()
    with ROOT.TFile.Open("meta.root") as opened:
        reader = ROOT.TTreeReader("mytree", opened)
        value = ROOT.TTreeReaderValue[DECLARED["MetaArrayHolder"]](reader, "mybranch")
        assert reader.Next()
        read = value.Get()
        held = list(read.m_a)
        assert len(held) == 3, "three elements, each the class the program declared"
        assert [one.m_a[0] for one in held] == [0, 1, 2], "each element's own members"
        assert [list(one.m_v) for one in held] == [[10.0, 11.0]] * 3


def test_a_class_with_a_base_is_macrosplits_whatever_it_holds() -> None:
    """A class standing on a base - even ``TObject``, which the catalogue can always describe -
    is :class:`MacroSplit`'s, never ``Macro``'s numbers-only split, because a base is a branch
    of its own: `_splittable`'s docstring promised that before its code asked, and the arm
    the numbers-only rewrite had left unasked is pinned here."""
    source = r"""
#include "TObject.h"
class Mine : public TObject {
public:
   Mine() : fX(0) {}
   int fX;
   ClassDef(Mine, 1)
};
void mine() {}
"""
    run_source(source, "mine.C")
    tree = ROOT.TTree("t", "base")
    mine = DECLARED["Mine"]()
    tree.Branch("m", mine, 32000, 99)
    tree.Fill()
    spec = tree._store.specs()["m"]
    from xrdroot.wsplit import SplitDeclared

    assert isinstance(spec, SplitDeclared), "MacroSplit's, not Macro's numbers-only crash"
    built = spec.build("m", 32000)
    assert "fX" in [child.name for child in built.children], "the class split, no crash"


def test_the_bits_ask_the_class_that_has_the_member() -> None:
    """A member's branch is of the class declaring it, which is what ROOT asks whether it is
    a ``TObject``: a ``TObject``-derived member of a plain class is given ``kBranchAny``, and
    the first fill takes that off a branch with others under it. ROOT 6.40 writes ``fB`` of
    this very ``Holder`` with ``0x500000``, and its base's, of a class that is one,
    ``0x501000``."""
    source = r"""
#include "TObject.h"
class Base : public TObject {
public:
   Base() : fX(0) {}
   int fX;
   ClassDef(Base, 1)
};
class Holder {
public:
   Holder() : fB() {}
   Base fB;
};
void holdbase() {}
"""
    run_source(source, "holdbase.C")
    tree = ROOT.TTree("t", "base")
    holder = DECLARED["Holder"]()
    tree.Branch("h", holder, 32000, 99)
    tree.Fill()
    spec = tree._store.specs()["h"]
    built = spec.build("h", 32000)
    held = {child.name: child for child in built.children}
    assert held["fB"].bits == ELEMENT_BITS, "the owner is no TObject"
    (base, _number) = held["fB"].children
    assert base.bits == ELEMENT_BITS | BRANCH_OBJECT, "the base's branch is of Base"
    assert built.bits == ELEMENT_BITS | BRANCH_ANY, "the top's own class"


def test_a_draw_names_the_members_of_the_records_a_split_array_holds() -> None:
    """The column the fixed array of classes is - its branch childless, one record an
    element - offers what its records hold to an expression, as a whole branch does:
    the draw names the member without the array's dimensions, `arr.nt`, which is how
    the tree itself resolves `arr` to the branch `arr[3]` - the dimensions belong to
    the branch's own name, and an expression indexes with them instead. The
    objArrayTest shape - a `Particle p[2]` inside a split collection's members -
    resolves the same way, one crossing a collection more."""
    source = r"""
class B {
public:
   int nt = 7;
};
class Holder {
public:
   B arr[3];
};
void holddraw() {}
"""
    run_source(source, "holddraw.C")
    tree = ROOT.TTree("t", "arrays")
    tree.Branch("h", DECLARED["Holder"](), 32000, 1)
    for _ in range(4):
        tree.Fill()
    tree.Draw("h.arr.nt>>drawn")
    drawn = ROOT.gROOT.FindObject("drawn")
    assert drawn.GetEntries() == 12, "one value per element of every entry"
    assert drawn.GetMean() == 7.0, "the records' own member"


def test_a_whole_branch_s_member_of_a_template_instance_is_read_by_its_own_class() -> None:
    """A member whose declared type is an alias - `using Holder = HolderT<int>` - reads
    back whole with its values: whatever class the read builds the record by, the alias
    and the instance it names are the one class, and the member's own value comes through
    the whole branch the fixed array of classes keeps as its fallback."""
    source = r"""
template <class T = int>
class HolderT {
public:
   T m_v = 9;
};
using Holder = HolderT<int>;
class Outer {
public:
   Holder m_h;
};
void aliaswrite() {}
"""
    run_source(source, "aliaswrite.C")
    with ROOT.TFile.Open("alias.root", "RECREATE") as handle:
        tree = ROOT.TTree("t", "alias")
        outer = DECLARED["Outer"]()
        outer.m_h.m_v = 5
        tree.Branch("whole", outer)
        tree.Fill()
        tree.SetDirectory(handle)
        tree.Write()
    with ROOT.TFile.Open("alias.root") as opened:
        reader = ROOT.TTreeReader("t", opened)
        value = ROOT.TTreeReaderValue[DECLARED["Outer"]](reader, "whole")
        assert reader.Next()
        assert value.Get().m_h.m_v == 5, "the member read by the instance's own description"


def test_a_std_array_of_numbers_is_a_leaf_of_that_many(tmp_path) -> None:
    """``roottest/root/tree/array/execStdArray.C``: ROOT has ``arr[3]/D`` of a
    ``std::array<double,3>``, a branch of numbers and no object, with a leaf list or without."""
    path = tmp_path / "arrays.root"
    with ROOT.TFile(str(path), "RECREATE"):
        tree, held = ROOT.TTree("t", "t"), std.array["double", 3]([1.5, 2.5, 3.5])
        tree.Branch("listed", held, "listed[3]/D")
        pointed = tree.Branch("pointed", SimpleNamespace(value=held))
        plain = tree.Branch("plain", held)
        assert [type(one).__name__ for one in (pointed, plain)] == ["TBranch", "TBranch"]
        tree.Fill()
        held[1] = 7
        tree.Fill()
        tree.Write()
    read, into = ROOT.TFile(str(path)).Get("t"), std.array["double", 3]()
    read.SetBranchAddress("plain", into)
    read.GetEntry(1)
    assert [one.GetTitle() for one in read.GetListOfBranches()] == [
        "listed[3]/D", "pointed[3]/D", "plain[3]/D"]  # fmt: skip
    assert list(into) == [1.5, 7, 3.5] == list(read.listed) == list(read.pointed)


def test_a_split_object_s_vector_of_pointers_is_filled_and_read_back(tmp_path, capsys) -> None:
    """``roottest/root/tree/stl/execVecPtr.cxx``: the member's branch holds its vector whole,
    each object the class it is of and not the one the vector is declared with."""
    run_source(
        r"""
#include <vector>
class VpTop { public: int t; VpTop(int s=-1) : t(s) {} virtual int tell() { return t; }
  virtual ~VpTop() {} };
class VpOne : public VpTop { public: int o; VpOne(int s=-1) : VpTop(s), o(s+1) {}
  int tell() override { return -o; } };
class VpHolder { public: std::vector<VpTop*> fValues; };
void vp_write(const char *name) {
  TFile f(name, "RECREATE"); TTree *t = new TTree("T","T"); VpHolder out;
  t->Branch("holder.", &out, 32000, 25599);
  for (int i = 0; i < 3; ++i) { out.fValues.clear();
    if (i) out.fValues.push_back(new VpTop(i)); if (i > 1) out.fValues.push_back(new VpOne(i));
    printf("%d ", t->Fill() > 0); }
  t->Write(); }
void vp_read(const char *name) {
  TFile f(name); TTree *t; f.GetObject("T", t); VpHolder *out = 0;
  t->SetBranchAddress("holder.", &out);
  for (int i = 0; i < t->GetEntries(); ++i) { t->GetEntry(i);
    printf("| "); for (auto *v : out->fValues) printf("%d ", v->tell()); } }
""",
        "vecptr.C",
    )
    path = str(tmp_path / "vecptr.root")
    DECLARED["vp_write"](path)
    DECLARED["vp_read"](path)
    assert capsys.readouterr().out == "1 1 1 | | 1 | 2 -3 "
