"""A branch of a container names the container it was declared as - never the vector.

ROOT's own file says ``list<double>`` for a ``std::list`` branch, in the branch's class and
its leaf's type alike (measured on the 6.40 oracle), and its ``TClass`` spaces a closing
bracket that follows another; the records this kit writes say the same, and every reader
that asked "is this a ``vector``?" by the spelling now asks the question it meant.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.containers import class_for
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees import TTree
from xrdroot.wbranch import ELEMENT_BITS, WHOLE_BITS

#: What the oracle's own file answers for each container's branch: its class and its leaf's
#: type, one spelling, no space before a bracket that closes nothing nested.
HONEST = {
    "myvec": "vector<double>",
    "mylist": "list<double>",
    "myset": "set<double>",
    "mydeque": "deque<double>",
}


def _filled() -> TTree:
    """A tree of one whole branch per container, one entry holding one value in each."""
    held = {"myvec": std.vector["double"](), "mylist": std.list["double"](),
            "myset": std.set["double"](), "mydeque": std.deque["double"]()}
    tree = TTree("t", "containers")
    for name, one in held.items():
        tree.Branch(name, one, 32000, 0)
    for name, one in held.items():
        give = one.push_back if hasattr(one, "push_back") else one.insert
        give({"myvec": 1.5, "mylist": 2.5, "myset": 3.5, "mydeque": 4.5}[name])
    tree.Fill()
    return tree


def test_a_branchs_record_names_the_container_it_was_declared_as(tmp_path) -> None:
    """The branch's class and its leaf's type are the container's own name, in the tree
    being filled and in the file read back - the record was never the vector ROOT writes
    most, which is what a reader that trusted the spelling would have believed."""
    tree = _filled()
    for branch in tree.GetListOfBranches():
        spelled = HONEST[branch.GetName()]
        assert branch.GetClassName() == spelled, branch.GetName()
        assert branch.GetLeaf(branch.GetName()).GetTypeName() == spelled, branch.GetName()
    path = tmp_path / "names.root"
    with ROOT.TFile.Open(str(path), "RECREATE") as handle:
        tree.SetDirectory(handle)
        tree.Write()
    back = ROOT.TFile(str(path)).Get("t")
    for name, spelled in HONEST.items():
        assert back.GetBranch(name).GetClassName() == spelled, name
        assert back.GetLeaf(name).GetTypeName() == spelled, name


NULL_POINTER = r"""
#include <list>
#include <TFile.h>
#include <TTree.h>
void nullp() {
   std::list<double> l; l.push_back(2.5); l.push_back(20.5);
   TFile f("nullp.root", "RECREATE");
   TTree t("T", "");
   t.Branch("mylist", &l, 32000, 0);
   t.Fill();
   t.Write();
   f.Close();
   TFile *g = TFile::Open("nullp.root");
   TTree *u = (TTree*)g->Get("T");
   std::list<double> *pl = 0;  // a null pointer: the branch makes the list to fill
   u->SetBranchAddress("mylist", &pl);
   u->GetEntry(0); cout << "e0:"; for (double x : *pl) cout << " " << x;
   cout << " (" << pl->size() << " of them)" << endl;
}
"""


def test_a_null_container_pointer_is_made_the_container_the_leaf_names(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A null container pointer bound to a container's branch is given the container the
    leaf names - a list for a list branch, which each entry is read into, where it was
    once given a vector whatever the branch held."""
    from xrdroot.pycint.execute import run_source

    monkeypatch.chdir(tmp_path)  # the macro writes nullp.root where it runs
    run_source(NULL_POINTER, "nullp.C")
    out = capsys.readouterr()
    assert out.out.strip().endswith("e0: 2.5 20.5 (2 of them)")
    assert "unknown branch" not in out.err


def test_a_whole_branch_of_a_container_carries_the_bits_a_collection_carries() -> None:
    """A whole branch of a map carries the bits ROOT gives a collection - the ``kBranchAny``
    its own reader needs - not the ``kBranchObject`` a whole object branch carries, whose
    cast to ``TObject*`` is the segfault round 207 found in ROOT's reader reading a
    container it is not given a compiled proxy for (W0-309's crash)."""
    tree = TTree("t", "bits")
    m = std.map["int", "double"]()
    tree.Branch("mymap", m, 32000, 0)
    hist = ROOT.TH1F("h", "h", 10, 0.0, 1.0)
    tree.Branch("myhist", hist, 32000, 0)
    held = std.list["double"]()
    tree.Branch("mylist", held, 32000, 0)
    specs = tree._store.specs()
    bits = {name: spec.build(name, 32000).bits for name, spec in specs.items()}
    assert bits["mymap"] == ELEMENT_BITS, "a whole map branch is a collection's"
    assert bits["mylist"] == ELEMENT_BITS
    assert bits["myhist"] == WHOLE_BITS, "a whole histogram branch is an object's"


def test_a_nested_collections_branch_names_its_own_outer_container(tmp_path) -> None:
    """A collection of collections is written whole under its own name - a list of vectors
    as ``list<vector<double> >``, the outer bracket spaced as ROOT spaces one - and a
    vector of lists is one now too, which no kind claimed when only a vector's spelling
    was: whatever holds the values, the record names the container it is."""
    path = tmp_path / "nested.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = TTree("t", "nested")
        outer = std.list[std.vector["double"]]()
        outer.push_back(std.vector["double"]([1.5, 2.5]))
        tree.Branch("lv", outer, 32000, 0)
        inside = std.vector[std.list["double"]]()
        inside.push_back(std.list["double"]([3.5, 4.5]))
        tree.Branch("vl", inside, 32000, 0)
        tree.Fill()
        assert tree.GetBranch("lv").GetClassName() == "list<vector<double> >"
        assert tree.GetBranch("vl").GetClassName() == "vector<list<double> >"
        tree.Write()

    with ROOT.TFile.Open(str(path)) as opened:
        reader = ROOT.TTreeReader("t", opened)
        lists = ROOT.TTreeReaderValue[class_for("list<vector<double> >")](reader, "lv")
        vectors = ROOT.TTreeReaderValue[class_for("vector<list<double> >")](reader, "vl")
        assert reader.Next()
        held = lists.__deref__()
        assert [list(one) for one in held] == [[1.5, 2.5]], held
        rows = vectors.__deref__()
        assert [list(one) for one in rows] == [[3.5, 4.5]], rows


def test_a_nested_brackets_leaf_keeps_the_space_roots_name_carries(tmp_path) -> None:
    """A container whose element ends in a bracket keeps the space between the closing
    brackets - ``vector<complex<double> >``, the spelling ROOT's own files carry and this
    writer already wrote for a complex - and a set of pairs, named by its own class as
    round 204 made it, is spaced now too: ``set<pair<int,double> >``, the spelling
    ``TClass::GetName`` normalizes whatever the C++ wrote."""
    path = tmp_path / "nested.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = TTree("t", "nested brackets")
        held = std.vector["complex<double>"]()
        tree.Branch("vc", held, 32000, 0)
        pairs = std.set[std.pair["int", "double"]]()
        tree.Branch("sp", pairs, 32000, 0)
        tree.Write()
    back = ROOT.TFile(str(path)).Get("t")
    assert back.GetBranch("vc").GetClassName() == "vector<complex<double> >"
    assert back.GetLeaf("vc").GetTypeName() == "vector<complex<double> >"
    assert back.GetBranch("sp").GetClassName() == "set<pair<int,double> >"
    assert back.GetLeaf("sp").GetTypeName() == "set<pair<int,double> >"
