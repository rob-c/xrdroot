"""What a branch of objects is read into: members of one object, or the object made again.

A pointer may come null, for an object of the branch's class to be made -
which needs the class declared - or already pointing at one; the object
itself may be handed over instead of a pointer to it.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import Cell
from xrdroot.pyroot.trees.bind import _class, _member
from xrdroot.pyroot.trees.methods import _arguments
from xrdroot.tmva.dataset import Labels


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


class Point:  # declared as "BoundPoint": a macro elsewhere in the suite may declare a Point
    _cxx_layout_ = ("BoundPoint", (), (("fX", "double", "", ()), ("lambda", "int", "", ())))

    def __init__(self):
        self.fX, self.lambda_ = 0.0, 0


def test_each_member_is_read_into_its_attribute_or_its_coordinate():
    point = Point()
    member = _member(point, "lambda")
    member.put(4)
    assert (point.lambda_, member.get()) == (4, 4)
    vector = ROOT.Math.XYZTVector(1, 2, 3, 4)
    coordinate = _member(vector, "fCoordinates.fZ")
    coordinate.put(7)
    assert (coordinate.get(), vector.Pz(), vector.E()) == (7.0, 7.0, 4.0)


def test_an_object_handed_over_whole_is_filled_in_place():
    out = ROOT.TFile("p.root", "RECREATE")
    tree = ROOT.TTree("T", "points")
    point = Point()
    tree.Branch("p", Cell(point), 32000, 1)
    for i in range(3):
        point.fX, point.lambda_ = i * 1.5, i
        tree.Fill()
    tree.Write()
    out.Close()
    back = ROOT.TFile("p.root").Get("T")
    into = Point()
    back.SetBranchAddress("p", into)
    back.GetEntry(2)
    assert (into.fX, into.lambda_) == (3.0, 2)
    pointed = Cell(Point())
    back.SetBranchAddress("p", pointed)
    back.GetEntry(1)
    assert pointed.value.fX == 1.5
    with pytest.raises(UnsupportedFeatureError, match="no declaration of BoundPoint"):
        back.SetBranchAddress("p", Cell(None))


def test_a_whole_object_handed_over_itself_is_filled_where_it_is():
    out = ROOT.TFile("t.root", "RECREATE")
    tree = ROOT.TTree("T", "vectors")
    v = ROOT.TLorentzVector()
    tree.Branch("tlv", "TLorentzVector", v, 32000, 0)
    for i in range(2):
        v.SetPxPyPzE(i, 0, 0, 1)
        tree.Fill()
    assert tree.Draw("tlv.Px()", "", "goff") == 2  # read back between fills
    v.SetPxPyPzE(5, 0, 0, 1)
    tree.Fill()
    tree.Write()
    out.Close()
    back = ROOT.TFile("t.root").Get("T")
    into = ROOT.TLorentzVector()
    back.SetBranchAddress("tlv", into)
    back.GetEntry(2)
    assert into.Px() == 5.0


def test_a_class_no_one_declared_cannot_be_made():
    assert _class("ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> >") is (
        ROOT.Math.XYZTVector
    )
    with pytest.raises(UnsupportedFeatureError, match="run the macro that declares it"):
        _class("Nobody")


def test_a_method_is_called_with_the_numbers_and_strings_it_was_written_with():
    assert _arguments(" 3, 'x' , 2.5 ") == (3, "x", 2.5) and _arguments("") == ()


def test_a_list_of_labels_says_its_size_as_a_vector_does():
    assert Labels(["a", "b"]).size() == 2

def test_a_whole_object_branch_answers_with_the_object_the_pointer_holds():
    """``GetAddress()`` gives the pointer a macro set to ``SetAddress``, so what it is asked
    for is the object's own: ``ptr->at(0)``, ``ptr->size()``, ``ptr->Px()``."""
    from xrdroot.pyroot.trees.bind import _Whole

    held = _Whole(ROOT.std.vector["double"]([1.0, 2.0, 3.0]), "vector<double>")
    assert (held.at(1), held.size()) == (2.0, 3)
    with pytest.raises(AttributeError):
        held.no_such_member  # noqa: B018
    # Before ``address`` is set - what copying one does - asking for it says so, rather than
    # reading through the object it has not got yet.
    half = _Whole.__new__(_Whole)
    with pytest.raises(AttributeError, match="address"):
        half.address  # noqa: B018


def test_a_tree_carries_roots_status_bits_and_split_level_by_name():
    """``TTree::EStatusBits`` names the bits of a tree's status word - ``kOnlyFlushAtCluster``
    is the one a bulk-API branch sets - and ``kSplitCollectionOfPointers`` is the split
    level that splits a collection of pointers rather than the collection."""
    expect(
        (ROOT.TTree.kOnlyFlushAtCluster, 1 << 14),
        (ROOT.TTree.kEntriesReshuffled, 1 << 19),
        (ROOT.TTree.kForceRead, 1 << 11),
        (ROOT.TTree.kCircular, 1 << 12),
        (ROOT.TTree.kSplitCollectionOfPointers, 100),
    )
    tree = ROOT.TTree("bits", "a tree's own status word")
    tree.SetBit(ROOT.TTree.kOnlyFlushAtCluster)
    assert tree.TestBit(ROOT.TTree.kOnlyFlushAtCluster)
    assert not tree.TestBit(ROOT.TTree.kEntriesReshuffled)


WRITE_MODEL = """
class BindInner { public: BindInner(): a(0), b(0) {} int a; double b; };
class BindBase { public: BindBase(): m0(0) {} int m0; };
class BindOuter : public BindBase {
public:
   BindOuter(): x(0), inner() {}
   double x;
   BindInner inner;
};
void wb() {
   TFile f("bo.root", "RECREATE");
   TTree t("T", "outer");
   BindOuter *o = new BindOuter();
   t.Branch("o", &o, 32000, 99);  // split: one column a member
   o->m0 = 1; o->x = 0.5; o->inner.a = 3; o->inner.b = 1.5;
   t.Fill();
   t.Write();
}
"""


def test_a_split_branch_dresses_nested_and_base_members_of_its_object(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A split branch's read fills the class members of the object it is bound to: a member
    that is a class of its own becomes an instance of that class, not the dict the columns
    arrive as, and the base's column lands in the base's own attribute (01/test3)."""
    run_source(WRITE_MODEL, "wb.C")
    read = """
class BindInner { public: BindInner(): a(0), b(0) {} int a; double b; };
class BindBase { public: BindBase(): m0(0) {} int m0; };
class BindOuter : public BindBase {
public:
   BindOuter(): x(0), inner() {}
   double x;
   BindInner inner;
};
void rb() {
   TFile *g = TFile::Open("bo.root");
   TTree *u = (TTree*)g->Get("T");
   BindOuter *r = new BindOuter();
   u->SetBranchAddress("o", &r);
   u->GetEntry(0);
   cout << r->m0 << " " << r->x << " " << r->inner.a << " " << r->inner.b << endl;
}
"""
    run_source(read, "rb.C")
    assert capsys.readouterr().out.strip().endswith("1 0.5 3 1.5")


def test_a_split_branch_answers_the_class_the_reader_asked_for_by_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A branch whose file says one class is read into the class the reader asked for when
    both carry the same members under different names - the whole of ROOT's
    data-model-evolution: ``ClassAIns`` in the file, ``ClassAIns2`` at the address."""
    run_source(WRITE_MODEL, "wb.C")
    renamed = """
class BindInner { public: BindInner(): a(0), b(0) {} int a; double b; };
class BindBase { public: BindBase(): m0(0) {} int m0; };
class RenamedOuter : public BindBase {
public:
   RenamedOuter(): x(0), inner() {}
   double x;
   BindInner inner;
};
void rn() {
   TFile *g = TFile::Open("bo.root");
   TTree *u = (TTree*)g->Get("T");
   RenamedOuter *r = new RenamedOuter();
   u->SetBranchAddress("o", &r);
   u->GetEntry(0);
   cout << r->m0 << " " << r->x << " " << r->inner.a << " " << r->inner.b << endl;
}
"""
    run_source(renamed, "rn.C")
    assert capsys.readouterr().out.strip().endswith("1 0.5 3 1.5")


def test_a_genvector_leaf_a_split_branch_prefixed_keeps_its_last_part_answer():
    """A column prefixed with the branch's name still names its member by its last part -
    the same answer an engine object always gave - so a leaf of a vector under a split
    branch of a wider object binds to the coordinate it says."""
    vector = ROOT.Math.XYZTVector(1, 2, 3, 4)
    inside = _member(vector, "v.fCoordinates.fY")
    inside.put(9)
    assert (inside.get(), vector.Py()) == (9.0, 9.0)


def test_a_column_prefixed_with_its_branchs_name_names_the_member_after_it():
    """A branch's file spells a split column with the branch's own name first - ``TestA.m_c``
    - so the binding takes the member from after the prefix it knows the branch by."""
    point = Point()
    prefixed = _member(point, "p.lambda", branch="p")
    prefixed.put(5)
    assert (point.lambda_, prefixed.get()) == (5, 5)


def test_a_class_a_macro_declared_is_found_by_its_name(capsys: pytest.CaptureFixture[str]) -> None:
    """A session-declared class answers its name - the lookup a split branch's class and a
    requested class both go through."""
    run_source(WRITE_MODEL, "wb.C")
    assert _class("BindOuter") is not None
    assert isinstance(_class("BindOuter")(), object)


def test_a_leaf_of_a_member_left_a_row_lands_in_the_row_itself():
    """A member whose class the session does not declare stays the row its column read - a
    mapping - and a leaf of that member lands in the row's own key, where a reader that
    hands the row on finds it."""
    from types import SimpleNamespace

    holder = SimpleNamespace(m={"a": 0})  # the member's own column read a row
    leaf = _member(holder, "m.a", members={"m": "NobodyDeclared"}, bases=())
    leaf.put(29)
    assert (holder.m, leaf.get()) == ({"a": 29}, 29)
    empty = SimpleNamespace(m=None)  # the member's column never arrived
    missing = _member(empty, "m.a", members={"m": "NobodyDeclared"}, bases=())
    missing.put(1)  # nothing to land in, and no crash
    assert missing.get() is None


def test_a_base_classs_column_answers_nothing_read_back():
    """A base named as a column of its own is write-only: its members land on the object,
    and reading the column itself answers nothing, as a whole record's nested base row
    does."""
    from types import SimpleNamespace

    column = _member(SimpleNamespace(), "BindBase", members=None, bases=("BindBase",))
    assert column.get() is None


CLONES_MODEL = """
class BindHit : public TObject {
public:
   BindHit() : fNumber(0) { fTimes[0] = 0; fTimes[1] = 0; }
   int fNumber;
   int fTimes[2];
};
class BindHits : public TObject {
public:
   BindHits() { fHits = new TClonesArray("BindHit", 4); }
   TClonesArray *fHits;
};
class BindEvent : public TObject {
public:
   BindEvent() : fTime(0) {}
   void Clear() { fHits.fHits->Clear(); }
   int fTime;
   BindHits fHits;
};
void wcl() {
   TFile f("clones.root", "RECREATE");
   TTree t("T", "an event of hits");
   BindEvent *e = new BindEvent();
   t.Branch("e", &e, 32000, 99);
   for (int at = 0; at < 2; at++) {
      e->fTime = at;
      for (int i = 0; i <= at; i++) {
         BindHit *hit = new ((*e->fHits.fHits)[i]) BindHit();
         hit->fNumber = 10 * at + i;
         hit->fTimes[0] = at;
         hit->fTimes[1] = i;
      }
      t.Fill();
      e->Clear();
   }
   t.Write();
}
"""

READ_CLONES = """
class BindHit : public TObject {
public:
   BindHit() : fNumber(0) { fTimes[0] = 0; fTimes[1] = 0; }
   int fNumber;
   int fTimes[2];
};
class BindHits : public TObject {
public:
   BindHits() { fHits = new TClonesArray("BindHit", 4); }
   TClonesArray *fHits;
};
class BindEvent : public TObject {
public:
   BindEvent() : fTime(0) {}
   void Clear() { fHits.fHits->Clear(); }
   int fTime;
   BindHits fHits;
};
void rcl() {
   TFile *g = TFile::Open("clones.root");
   TTree *u = (TTree*)g->Get("T");
   BindEvent *e = new BindEvent();
   u->SetBranchAddress("e", &e);
   u->GetEntry(1);
   e->Clear();
   cout << e->fHits.fHits->GetEntries() << endl;
   u->GetEntry(1);
   TClonesArray *hits = e->fHits.fHits;
   BindHit *first = (BindHit*)hits->At(0);
   cout << hits->GetEntries() << " " << first->fNumber << " " << first->fTimes[1] << endl;
}
"""


def test_a_member_of_a_member_that_holds_a_clones_array_is_the_array_it_made(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A collection ROOT splits inside a member of a member - ``BindEvent::fHits`` is a
    ``BindHits`` whose ``fHits`` is a ``TClonesArray`` - reads back as the array the
    member's constructor made, filled from the columns under it: the row of columns the
    reader hands over is not the array itself, so ``Clear`` is the array's and the objects
    are the class's, with the fixed array's two numbers in them (tree131)."""
    run_source(CLONES_MODEL, "wcl.C")
    run_source(READ_CLONES, "rcl.C")
    assert capsys.readouterr().out.strip().endswith("0\n2 10 0")


def test_a_fixed_array_members_column_is_named_for_its_dimensions() -> None:
    """``fTimes[2]`` is the branch's name for ``fTimes``, which is the member's: the object's
    row takes the two numbers the branch gave it."""
    from xrdroot.pyroot.trees.rebuild import _by_base, _plan

    class Hit:
        _cxx_layout_ = ("BoundHit", (), (("fNumber", "int", "", ()), ("fTimes", "int", "", (2,))))

        def __init__(self) -> None:
            self.fNumber, self.fTimes = 0, [0, 0]

    row = {"fNumber": 3, "fTimes[2]": [7, 8]}
    assert _by_base(_plan(Hit, tuple(row)), row) == {
        "fNumber": 3,
        "fTimes": [7, 8],
    }
    bare = {"fNumber": 3}
    assert _by_base(_plan(Hit, tuple(bare)), bare) == bare  # the column the entry never held


#: ROOT's own helper of its SetBranchAddress tests, renamed: a class whose one member is a fixed
#: array, on a branch of its own, filled twice.
ARRAY_MEMBER = """
class BoundArray {
public:
   double foo[2];
   BoundArray() { foo[0] = 0; foo[1] = 0; }
   virtual ~BoundArray() {}
};
void WriteBoundArray() {
   TFile f("ba.root", "RECREATE");
   TTree t("T", "a class with an array member");
   BoundArray held;
   t.Branch("clarrmember", &held);
   for (int i = 0; i < 2; ++i) {
      held.foo[0] = i;
      held.foo[1] = i + 1;
      t.Fill();
   }
   f.Write();
}
"""


def test_a_fixed_array_member_is_bound_by_its_name_and_not_its_branch_s_dimensions() -> None:
    """ROOT names the branch of ``double foo[2]`` ``foo[2]``, and the member the numbers are
    read into is ``foo`` - alone, or under the name of the branch that was split."""
    from types import SimpleNamespace

    held = SimpleNamespace(foo=[0.0, 0.0])
    _member(held, "foo[2]").put([1.0, 2.0])
    assert vars(held) == {"foo": [1.0, 2.0]}
    _member(held, "c.foo[2]", branch="c").put([3.0, 4.0])
    assert vars(held) == {"foo": [3.0, 4.0]}


def test_a_branch_of_a_class_with_an_array_member_is_read_into_the_object_bound() -> None:
    """ROOT's issue 6468, as its PyROOT test asks it: ``SetBranchAddress`` given the object,
    each entry's two numbers in its array - of a tree and of a chain of the file twice."""
    ROOT.gInterpreter.Declare(ARRAY_MEMBER)
    ROOT.WriteBoundArray()
    file = ROOT.TFile("ba.root")
    chain = ROOT.TChain("T")
    chain.Add("ba.root")
    chain.Add("ba.root")
    for source in (file.Get("T"), chain):
        held = ROOT.BoundArray()
        source.SetBranchAddress("clarrmember", held)
        source.GetEntry(0)
        assert list(held.foo) == [0.0, 1.0]
        source.GetEntry(1)
        assert list(held.foo) == [1.0, 2.0]
