"""Persistent objects have the same contents through a tree, a chain and a frame."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.merging.objects import merge_nd
from xrdroot.pycint.library import build_dictionary, loading
from xrdroot.pyroot.core import reflection
from xrdroot.pyroot.ntuple.importer import _Plan
from xrdroot.pyroot.rdf.entrywise import _counted_function
from xrdroot.session import gROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    opened = set(gROOT.files)
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


def _write_histograms(index):
    with ROOT.TFile(f"part{index}.root", "RECREATE"):
        stack = ROOT.THStack("stack", "histograms")
        stack.SetMinimum(-1)
        stack.SetMaximum(7)
        hist = ROOT.TH1D("same", "shared", 2, 0, 2)
        hist.Fill(0.5)
        stack.Add(hist, "hist")
        if index:
            extra = ROOT.TH1D("another", "", 2, 0, 2)
            extra.Fill(1.5)
            stack.Add(extra, "e")
        stack.Write()
        sparse = ROOT.THnSparseF("s", "sparse", 2, [4, 3], [0., 0.], [4., 3.])
        sparse.Sumw2()
        sparse.Fill(0.5, 1.5, 2.)
        sparse.Write()


def test_a_file_merge_adds_sparse_bins_and_stack_members_by_name():
    merger = ROOT.TFileMerger()
    merger.OutputFile("combined.root")
    for i in range(2):
        _write_histograms(i)
        assert merger.AddFile(ROOT.TString.Format("part%d.root", i))
    assert merger.Merge()
    with ROOT.TFile("combined.root") as merged:
        stack = merged.Get("stack")
        assert [h.GetName() for h in stack.GetHists()] == ["same", "another"]
        assert stack.GetHists().At(0).GetBinContent(1) == 2
        assert stack._options == ["hist", "e"]
        assert stack._extremes == [-1, 7]
        sparse = merged.Get("s")
        assert sparse.GetBinContent([1, 2]) == 4
        assert sparse.GetBinError(0) == pytest.approx(np.sqrt(8))


def test_incompatible_bin_counts_do_not_change_the_first_histogram():
    first = ROOT.THnSparseF("s", "", 1, [4], [0.], [4.])
    second = ROOT.THnSparseF("t", "", 1, [5], [0.], [5.])
    with pytest.raises(ValueError, match="bin counts"):
        merge_nd(first._xrd, second._xrd)
    assert first.GetEntries() == 0


def _graphs(i):
    with ROOT.TFile(f"graph{i}.root", "RECREATE"):
        tree = ROOT.TTree("events", "")
        value = np.array([i], np.int32)
        graph = ROOT.TGraphErrors()
        tree.Branch("x", value, "x/I")
        tree.Branch("g", graph)
        graph.SetPoint(0, i, 5 + i)
        graph.SetPointError(0, 1, 2)
        tree.Fill()
        tree.Write()


def test_slot_readers_follow_entries_in_different_files_independently():
    _graphs(1)
    _graphs(2)
    source = ROOT.Internal.RDF.RRootDS("events", "graph*.root")
    assert list(source.GetColumnNames()) == ["x", "g"]
    assert source.GetNFiles() == 2
    source.SetNSlots(2)
    with pytest.raises(AssertionError, match="slots"):
        source.SetNSlots(1)
    readers = source.GetColumnReaders["int"]("x")
    with pytest.raises(RuntimeError, match="Int_t"):
        source.GetColumnReaders["double"]("x")
    source.Initialize()
    source.SetEntry(1, 0)
    source.SetEntry(0, 1)
    assert [r.value for r in readers] == [2, 1]
    assert source.GetColumnReaders["TGraphErrors"]("g")[0].value.GetPointY(0) == 7
    frame = ROOT.RDataFrame(source)
    assert frame.GetColumnType("g") == "TGraphErrors"
    frame.Snapshot("copy", "snap.root", ["g"], ["RECREATE"])
    frame.close()
    source.close()
    with ROOT.TFile("snap.root") as file:
        tree = file.Get("copy")
        assert [entry.g.GetErrorY(0) for entry in tree] == [2, 2]
    chain = ROOT.TChain("events")
    chain.Add("graph*.root")
    held = ROOT.TGraphErrors()
    chain.SetBranchAddress("g", held)
    chain.GetEntry(1)
    assert held.GetPointY(0) == 7
    chain.ResetBranchAddresses()
    chain.Reset()


def test_a_translated_lambda_returns_a_distinct_graph_each_time(monkeypatch):
    graph = ROOT.TGraph()
    monkeypatch.setattr("xrdroot.pyroot.rdf.entrywise.is_macros", lambda fn: True)
    get = _counted_function(lambda: graph)
    graph.SetPoint(0, 2, 3)
    first = get()
    graph.SetPoint(1, 3, 4)
    assert first.GetN() == 1 and get().GetN() == 2


def test_numeric_results_share_a_single_event_loop_when_used_in_expressions():
    frame = ROOT.RDataFrame(9)
    left, right = frame.Count(), frame.Count()
    assert not left.IsReady()
    assert left + right == 18 and 2 + left == 11
    assert left - 2 == 7 and 11 - left == 2
    assert left * 2 == 18 and 3 * left == 27
    assert left / 2 == 4.5 and 18 / left == 2
    assert frame.GetNRuns() == 1


def test_integral_results_can_be_divided_with_a_remainder():
    frame = ROOT.RDataFrame(9)
    left = frame.Count()
    assert left % 2 == 1 and 20 % left == 2
    assert left // 2 == 4 and 18 // left == 2
    assert frame.GetNRuns() == 1


def _write_leaves():
    with ROOT.TFile("in.root", "RECREATE"):
        tree = ROOT.TTree("events", "")
        count = np.array([1], np.int32)
        points = np.array([1, 2], np.int32)
        samples = np.array([2., 3.], np.float32)
        tree.Branch("point", points, "x/I:y/I")
        tree.Branch("hit.n", count, "hit.n/I")
        tree.Branch("hit.pt", samples, "hit.pt[hit.n]/F")
        tree.Branch("label", "one", "label/C")
        tree.Fill()
        count[0] = 2
        points[0] = 7
        tree.SetBranchAddress("label", "two")
        tree.Fill()
        tree.Write()


def test_an_import_keeps_record_members_and_flattens_collection_indices():
    _write_leaves()
    importer = ROOT.Experimental.RNTupleImporter.Create("in.root", "events", "out.root")
    with pytest.raises(ROOT.RException, match="SetConvertDots"):
        importer.Import()
    importer.SetConvertDotsInBranchNames(True)
    importer.SetMaxEntries(-1)
    importer.Import()
    with ROOT.RNTupleReader.Open("events", "out.root") as reader:
        assert reader.GetView["int"]("point.x")(1) == 7
        assert reader.GetView["std::string"]("label")(1) == "two"
        assert reader.GetView["ROOT::RNTupleCardinality<std::uint32_t>"]("hit_n")(1) == 2
        view = reader.GetCollectionView("_collection0")
        assert view(0) == 1 and view(1) == 2
        assert list(view.GetCollectionRange(1)) == [
            ROOT.RNTupleLocalIndex(0, 1),
            ROOT.RNTupleLocalIndex(0, 2),
        ]
        assert view.GetView["float"]("_0.hit_pt")(2) == 3


def test_a_record_cannot_have_two_members_with_the_same_converted_name(monkeypatch):
    leaf = SimpleNamespace(name="x")
    branch = SimpleNamespace(leaf=leaf, record=SimpleNamespace(name="pair", leaves=[leaf, leaf]))
    tree = SimpleNamespace(branches={"x": branch})
    monkeypatch.setattr("xrdroot.pyroot.ntuple.importer._named_leaves",
                        lambda *args: [("x", None, "int")] * 2)
    with pytest.raises(ROOT.RException, match="duplicate"):
        _Plan(tree, True)


def test_a_forward_declaration_can_gain_members_and_two_dictionary_providers():
    ROOT.gInterpreter.Declare("class PendingRow;")
    cls = ROOT.TClass.GetClass("PendingRow")
    assert cls.GetState() == ROOT.TClass.kForwardDeclared
    members = cls.GetListOfDataMembers(False)
    assert not members.GetEntries()
    ROOT.gInterpreter.Declare("class PendingRow { public: int id; };")
    members.Load()
    assert cls.GetState() == ROOT.TClass.kInterpreted
    assert members.At(0).GetName() == "id"
    for provider in ("lib1", "lib2"):
        reflection.note_generated_dictionary("PendingRow", provider)
    reflection.remove_provider("lib1")
    assert cls.GetState() == ROOT.TClass.kLoaded
    reflection.remove_provider("lib2")
    assert cls.GetState() == ROOT.TClass.kInterpreted


def test_only_a_class_selection_through_a_typedef_loads_its_target():
    header, link = Path("items.h"), Path("link.h")
    header.write_text("struct Item26 {}; using Alias26 = Item26;\nstruct Unselected26 {};\n")
    link.write_text(
        "#pragma link C++ class Alias26+;\n#pragma link C++ typedef Alias26;\n"
        "#pragma link C++ class Alias26+;\n"
    )
    build_dictionary("Items26", [header], linkdef=link)
    assert ROOT.gSystem.Load("./libItems26") == 0
    assert ROOT.TClass.GetClass("Item26").GetState() == ROOT.TClass.kLoaded
    assert ROOT.TClass.GetClass("Unselected26").GetState() == ROOT.TClass.kForwardDeclared
    assert loading.LOADED
    ROOT.gROOT.ProcessLine('#include "items.h"')
    assert ROOT.TClass.GetClass("Unselected26").GetState() == ROOT.TClass.kInterpreted
    ROOT.gSystem.Unload("./libItems26")


def test_a_statistic_keeps_its_running_moments_in_a_key_and_a_snapshot():
    stat = ROOT.TStatistic("energy")
    stat.Fill(3., 2.)
    stat.Fill(6.)
    with ROOT.TFile("key.root", "RECREATE") as file:
        file.WriteObject(stat, "key")
    with ROOT.TFile("key.root") as file:
        value = file.Get("key")
        assert value.GetName() == "energy"
        assert value.GetN() == 2 and value.GetMean() == 4.
        assert value.GetRMS() == stat.GetRMS()
    frame = ROOT.RDataFrame(2).Define("s", lambda: stat)
    result = frame.Snapshot("events", "stats.root", ["s"])
    assert result.GetColumnType("s") == "TStatistic"
    assert [item.GetMean() for item in result.Take["TStatistic"]("s").GetValue()] == [4., 4.]
    result.close()


def test_a_histogram_column_uses_the_tree_streamer_for_its_concrete_class():
    hist = ROOT.TH1F("h", "hist", 3, 0, 3)
    hist.Fill(1.5)
    result = ROOT.RDataFrame(1).Define("h", lambda: hist).Snapshot("t", "hist.root", ["h"])
    assert result.GetColumnType("h") == "TH1F"
    assert result.Take["TH1F"]("h").GetValue()[0].GetBinContent(2) == 1
    result.close()


@pytest.mark.parametrize("convert", [True, False])
def test_a_lazy_snapshot_remembers_the_requested_vector_class(convert):
    opts = ROOT.RDF.RSnapshotOptions()
    opts.fLazy = True
    opts.fVector2RVec = convert
    frame = ROOT.RDataFrame(2).Define("v", lambda: ROOT.VecOps.RVec["int"]([1, 2]))
    result = frame.Snapshot("t", "rows.root", ["v"], opts)
    result.GetValue().close()
    with ROOT.TFile("rows.root") as file:
        branch = file.Get("t").GetBranch("v")
        assert branch.GetClassName() == ("ROOT::VecOps::RVec<int>" if convert else "vector<int>")
