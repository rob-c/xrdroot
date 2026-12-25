"""Read a persistent layout through its different entry points."""

from array import array
from pathlib import Path

import pytest

import pyntuple
from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot import pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.cppstd.objects import Pair
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.diags import CheckDiagsRAII
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.ntuple.importer import _nested_type, _Plan, _Record
from xrdroot.pyroot.trees.objects import _branch_object, _tuple_kind
from xrdroot.session import gROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    opened = set(gROOT.files)
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


@pytest.mark.parametrize("split", [0, 99])
def test_a_tuple_has_the_same_members_in_the_dictionary_and_the_file(split):
    name = "tuple<int,float,bool>"
    reflected = ROOT.TClass.GetClass(name).GetListOfDataMembers()
    assert [(m.GetName(), m.GetTypeName()) for m in reflected] == [
        ("_0", "int"), ("_1", "float"), ("_2", "bool")
    ]
    with ROOT.TFile("data.root", "RECREATE"):
        tree = ROOT.TTree("t", "")
        record = Cell((5, 6., True), ctype="std::" + name)
        tree.Branch("tup", record, 32000, split)
        tree.Branch("point", Cell(Pair(2, 1.5), "pair<int,double>"), 32000, split)
        tree.Fill()
        record.value = (8, -2.5, False)
        tree.Fill()
        tree.Write()
    with open_root("data.root") as source:
        branch = source["t"]["tup"]
        assert branch.record.classname == name
        assert branch.record.element[2] == 2752985728  # Measured with ROOT 6.40.04.
        assert branch.array()[1] == {"_0": 8, "_1": -2.5, "_2": False}
    with ROOT.TFile("data.root") as source:
        tree = source.Get("t")
        tree.GetEntry(0)
        assert tree.tup == (5, 6., True)
    ROOT.Experimental.RNTupleImporter.Create("data.root", "t", "nt.root").Import()
    nt = pyntuple.open("nt.root")
    assert list(nt["tup"].array()) == [(5, 6., True), (8, -2.5, False)]
    assert list(nt["point"].array()) == [(2, 1.5), (2, 1.5)]


def test_a_translated_macro_writes_a_tuple_and_allocates_a_typed_object():
    run_source("""
        struct SampleProduct { int id; };
        void saveProduct() {
            TFile f("macro.root", "RECREATE");
            TTree tree("t", "");
            SampleProduct *hit = nullptr;
            tree.Branch("hit", &hit);
            hit->id = 8;
            auto point = new std::tuple<int,float,bool>{3, 1.0, true};
            tree.Branch("point", &point);
            tree.Fill();
            tree.Write();
        }
    """, "saveProduct.C")
    with open_root("macro.root") as f:
        assert f["t"]["hit"].array()[0] == {"id": 8}
        assert f["t"]["point"].array()[0] == {"_0": 3, "_1": 1., "_2": True}


def test_an_unknown_tuple_element_or_pointer_has_no_invented_layout():
    assert _tuple_kind("tuple<string>", 0) is None
    assert _branch_object(Cell(None, ctype="UnknownProduct*")) is None
    assert _nested_type(None, "Recursive", frozenset({"Recursive"})) is None


def test_a_typed_null_pointer_receives_the_derived_object_and_imports_its_base():
    ROOT.gInterpreter.Declare("""
        struct RunDataBase { int n; };
        struct RunDataItem : RunDataBase { float x; std::vector<float> v; };
    """)
    with ROOT.TFile("items.root", "RECREATE"):
        tree = ROOT.TTree("t", "")
        pointer = Cell(None, ctype="RunDataItem*")
        tree.Branch("item", pointer)
        pointer.value.n = 4
        pointer.value.x = 9
        pointer.value.v.push_back(8)
        tree.Fill()
        tree.Write()
    with open_root("items.root") as f:
        plan = _Plan(f["t"], False)
        values = plan.batch(f["t"].arrays(["item"]))
        assert values["item"][0][":_0"] == {"n": 4}
    ROOT.Experimental.RNTupleImporter.Create("items.root", "t", "nt.root").Import()
    row = pyntuple.open("nt.root")["item"].array()[0]
    assert row["RunDataBase"] == {"n": 4}
    assert row["x"] == 9 and list(row["v"]) == [8]


def test_a_vector_of_records_converts_each_base_inside_each_entry():
    base = _Record("Base", (("x", "float"),), (1, 42))
    items = _Record("Item", ((":_0", base),), (1, 10), True)
    assert items.entries([[], [{"Base": {"x": 2}}]]) == [[], [{":_0": {"x": 2}}]]


def _part(path, keys, indexed):
    with ROOT.TFile(path, "RECREATE"):
        tree = ROOT.TTree("t", "")
        key = array("i", [0])
        tree.Branch("k", key, "k/I")
        for key[0] in keys:
            tree.Fill()
        if indexed:
            tree.BuildIndex("k")
        tree.Write()
        tree.Reset()
        assert tree.GetTreeIndex() is None


def _chain(first=True, second=False):
    _part("one.root", [3, 4], first)
    _part("two.root", [1, 2], second)
    chain = ROOT.TChain("t")
    chain.Add("one.root")
    chain.Add("two.root")
    return chain


def test_empty_files_do_not_break_the_order_of_chain_keys():
    _part("full.root", [1], False)
    _part("empty.root", [], False)
    chain = ROOT.TChain("t")
    chain.Add("empty.root")
    chain.Add("full.root")
    assert chain.BuildIndex("k") == 1
    assert chain.GetTreeIndex().ClassName() == "TChainIndex"
    chain.Reset()


def _check_partial_clone(chain):
    copy = chain.CloneTree(2)
    assert copy.GetTreeIndex().GetTree() is copy
    assert copy.GetEntryNumberWithIndex(1) == -1
    assert copy.GetEntryNumberWithIndex(3) == 0


def test_an_unordered_chain_rebuilds_an_index_even_after_attaching_the_friend(capsys):
    chain = _chain()
    _part("main.root", [1, 2, 3, 4], False)
    parent = ROOT.TChain("t")
    parent.Add("main.root")
    parent.AddFriend(chain, "f")
    # ROOT answers a chain with a flag - could an index be built? - never a count.
    assert chain.BuildIndex("k") == 1
    assert "switching to TTreeIndex" in capsys.readouterr().err
    assert chain.GetTreeIndex().ClassName() == "TTreeIndex"
    assert chain.GetEntryNumberWithBestIndex(1) == 2
    _check_partial_clone(chain)
    parent.Scan("k:f.k")
    assert "*        0 *         1 *         1 *" in capsys.readouterr().out
    parent.Reset()
    chain.Merge("all.root", "fast")
    chain.Reset()
    assert chain.GetTreeIndex() is None
    with ROOT.TFile("all.root") as merged:
        assert merged.Get("t").GetEntryNumberWithIndex(2) == 3


@pytest.mark.parametrize(("option", "count"), [
    ("fast", 4), ("dropindex", 0), ("noindex", 0), ("AsIsIndex", 2)
])
def test_merging_an_incomplete_index_honours_the_requested_policy(option, count, capsys):
    chain = _chain()
    chain.Merge("merged.root", option)
    chain.Reset()
    with ROOT.TFile("merged.root") as f:
        friend = f.Get("t")
        index = friend.GetTreeIndex()
        assert (index.GetN() if index else 0) == count
        if option == "AsIsIndex":
            _part("main.root", [1, 3], False)
            parent = ROOT.TChain("t")
            parent.Add("main.root")
            parent.AddFriend(friend, "f")
            parent.Scan("k:f.k")
            parent.Reset()
            out = capsys.readouterr().out
            assert "*        0 *         1 *           *" in out
            assert "*        1 *         3 *         3 *" in out


@pytest.mark.parametrize("indexed", [False, True])
def test_dropindex_keeps_a_complete_index_and_leaves_unindexed_trees_alone(indexed):
    chain = _chain(indexed, indexed)
    chain.Merge("merged.root", "dropindex")
    chain.Reset()
    with ROOT.TFile("merged.root") as f:
        index = f.Get("t").GetTreeIndex()
        assert (index.GetN() if index else 0) == (4 if indexed else 0)


@pytest.mark.parametrize(("chunk", "counts"), [(2, [2, 1, 0]), (-1, [3, 0])])
def test_csv_reports_chunks_and_a_single_multiline_diagnostic_at_execution(chunk, counts,
                                                                         monkeypatch, capsys):
    Path("a.csv").write_text("x,n\n1,\n2,3\n3,4\n")
    monkeypatch.setenv("ROOTDEBUG", "1")
    frame = ROOT.RDF.FromCSV("a.csv", linesChunkSize=chunk)
    assert not capsys.readouterr().err
    check = CheckDiagsRAII(2000, "RCsvDS", 'Column "n" of type Long64_t', False)
    try:
        assert frame.Sum("x").GetValue() == 6
        assert check.expected[0].seen == 1
    finally:
        check.close()
    lines = capsys.readouterr().err.splitlines()
    assert [line.split(", ")[-1] for line in lines] == [f"{n} lines read" for n in counts]


def test_fixed_arrays_use_byte_offsets_even_when_a_struct_repeats_a_leaf_name():
    run_source("""
        void arraysProduct() {
            TFile f("arrays.root", "RECREATE");
            TTree t("events", "");
            int id = 7;
            char bytes[4] = {'A', 0, 'B', 'C'};
            struct {
                int id = 2;
                int pos[2] = {3, 5};
                int last = 11;
            } track;
            t.Branch("id", &id, "id/I");
            t.Branch("bytes", bytes, "bytes[4]/B");
            t.Branch("track", &track, "id/I:pos[2]/I:last/I");
            t.Fill();
            t.Write();
        }
    """, "arraysProduct.C")
    with open_root("arrays.root") as f:
        tree = f["events"]
        assert tree["id"].array().tolist() == [7]
        assert tree["track.id"].array().tolist() == [2]
        assert tree["track.pos"].array().tolist() == [[3, 5]]
        assert tree["track.last"].array().tolist() == [11]
        assert tree["bytes"].array().tolist() == [[65, 0, 66, 67]]
    ROOT.Experimental.RNTupleImporter.Create("arrays.root", "events", "nt.root").Import()
    with ROOT.RNTupleReader.Open("events", "nt.root") as reader:
        assert list(reader.GetView["std::array<int,2>"]("track.pos")(0)) == [3, 5]
        chars = reader.GetView["std::array<char,4>"]("bytes")(0)
        assert list(chars) == ["A", "\0", "B", "C"]
        assert list(map(ord, chars)) == [65, 0, 66, 67]


def test_nested_object_vectors_share_one_header_across_all_parents():
    run_source("""
        struct ProductHit { int id; };
        struct ProductTrack { std::vector<ProductHit> hits; };
        struct ProductEvent { std::vector<ProductTrack> tracks; };
        void nestedProduct() {
            TFile f("nested.root", "RECREATE");
            TTree t("events", "");
            ProductEvent e;
            t.Branch("data", &e, 32000, 1);
            ProductTrack track;
            e.tracks.emplace_back(track);
            ProductHit hit;
            hit.id = 4;
            track.hits.emplace_back(hit);
            hit.id = 9;
            track.hits.emplace_back(hit);
            e.tracks.emplace_back(track);
            t.Fill();
            e.tracks.clear();
            t.Fill();
            t.Write();
        }
    """, "nestedProduct.C")
    check = ROOT.TTree("check", "")
    check.Branch("data", DECLARED["ProductEvent"](), 32000, 1)
    check.Fill()
    branch = check._store.specs()["data"].build("data", 32000)
    # ROOT 6.40.04 resets this branch's object map before each entry.
    assert branch.children[0].bits == 0x120000
    with open_root("nested.root") as f:
        tree = f["events"]
        assert not tree.unreadable
        assert list(tree["data"].array()) == [
            {"tracks": [{"hits": []}, {"hits": [{"id": 4}, {"id": 9}]}]},
            {"tracks": []},
        ]
    ROOT.Experimental.RNTupleImporter.Create("nested.root", "events", "nt.root").Import()
    record = pyntuple.open("nt.root")["data"].array()
    assert record[0]["tracks"][1]["hits"][1]["id"] == 9
    assert len(record[1]["tracks"]) == 0
