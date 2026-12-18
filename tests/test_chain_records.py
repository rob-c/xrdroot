"""Persistence across file boundaries and the model identities used for typed reads."""

from __future__ import annotations

import gc
import weakref
from array import array

import pytest

from pyrootsupport import fresh
from xrdroot import interp, open_root
from xrdroot import pyroot as ROOT
from xrdroot.buffer import Buffer
from xrdroot.pyroot.core import declared
from xrdroot.session import gROOT
from xrdroot.writer import WBuffer
from xrdroot.wtree import CHAIN_UNKNOWN


@pytest.fixture(autouse=True)
def _session(tmp_path):
    opened = set(gROOT.files)
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


def test_chains_keep_deferred_inputs_and_file_specific_tree_names_without_opening_them():
    chain = ROOT.TChain("events", "data")
    chain.AddFile("missing.root", 42, "first")
    chain.AddFile("still-missing.root", -1, "dir/second")
    with ROOT.TFile("index.root", "RECREATE") as out:
        assert chain.Write("index") == 1
        assert out.Get("index").GetNtrees() == 2
        assert ROOT.TChain("empty").Write() == 1
    with open_root("index.root") as raw:
        assert list(raw["index"]["fTreeOffset"]) == [0, 42, CHAIN_UNKNOWN]
    with ROOT.TFile("index.root") as source:
        assert source.Get("empty").GetNtrees() == 0
        copy = source.Get("index")
        assert (copy.GetName(), copy.GetTitle()) == ("events", "data")
        assert [(e.GetName(), e.GetTitle(), e.GetEntries()) for e in copy.GetListOfFiles()] == [
            ("first", "missing.root", 42),
            ("dir/second", "still-missing.root", ROOT.TTree.kMaxEntries),
        ]
        assert copy._source is None


def test_a_stored_chain_reads_its_original_files_and_remembers_disabled_branches():
    chain = ROOT.TChain("events")
    for i in range(2):
        path = f"run{i}.root"
        with ROOT.TFile(path, "RECREATE"):
            tree = ROOT.TTree("events", "")
            value = array("i", [i])
            tree.Branch("run", value, "run/I")
            tree.Branch("other", value, "other/I")
            tree.Fill()
            tree.Write()
        chain.Add(path)
    chain.SetBranchStatus("other", False)
    with ROOT.TFile("index.root", "RECREATE") as out:
        out.WriteObject(chain, "events")
    chain._destruct()
    with ROOT.TFile("index.root") as source:
        copy = source.Get("events")
        assert not copy.GetBranchStatus("other")
        assert [row.run for row in copy] == [0, 1]
        copy._destruct()


def test_the_cleanup_list_does_not_own_chains_even_after_a_lookup_by_name():
    cleanups = ROOT.gROOT.GetListOfCleanups()
    chain = ROOT.TChain("forgotten")
    assert cleanups.FindObject(chain) == chain
    assert cleanups.FindObject("forgotten") == chain
    saved = weakref.ref(chain)
    del chain
    gc.collect()
    assert saved() is None
    assert cleanups.FindObject("forgotten") is None
    another = ROOT.TChain("another")
    cleanups.Remove(another._cleanup_proxy)
    another._destruct()
    assert not cleanups.Contains(another)


def test_declared_nested_pointer_collections_round_trip_nulls_empty_rows_and_values():
    ROOT.gInterpreter.Declare("""
        struct RowItem { int value = 7; };
        struct RowTable { std::vector<std::vector<std::unique_ptr<RowItem>>> rows; };
    """)
    table = ROOT.RowTable()
    table.rows.emplace_back()
    row = table.rows[0]
    row.push_back(ROOT.RowItem())
    row.push_back(None)
    table.rows.emplace_back()
    with ROOT.TFile("rows.root", "RECREATE") as out:
        out.WriteObject(table, "rows")
    with ROOT.TFile("rows.root") as file:
        rows = file.Get("rows").rows
        assert rows[0][0].value == 7
        assert rows[0][1] is None and len(rows[1]) == 0
        unknown = declared.parse_type("NotACollection<int>")
        assert declared._new_collection(unknown) is None
        assert declared._refilled([1, 2], unknown, None) == [1, 2]


def test_nested_pointer_rows_may_carry_their_own_byte_count_or_only_a_size():
    with ROOT.TFile("objects.root", "RECREATE"):
        ROOT.TNamed("tag", "").Write()
    with open_root("objects.root") as file:
        source = file._source
        read = interp._nested_containers("vector<vector<TObject*>>", source, ())
        buf = WBuffer(0)
        start = buf.start(1)
        buf.i32(2)
        inner = buf.start(1)
        buf.i32(1)
        buf.u32(0)
        buf.end(inner)
        buf.i32(0)
        buf.end(start)
        assert read(Buffer(buf.data), {}) == [[None], []]
        deep = interp._pointer_items("vector<vector<TObject*>>", source, ())
        assert deep(Buffer(b"\0\0\0\1\0\0\0\0"), 1) == [[None]]
        assert interp._pointer_items("vector<vector<TObject>>", source, ()) is None


def test_autoparse_visits_even_nested_template_arguments(monkeypatch):
    names = []

    def load(name):
        names.append(name)
        return int(name == "MyClass")

    monkeypatch.setattr(ROOT.gInterpreter, "AutoLoad", load)
    assert ROOT.gInterpreter.AutoParse("map<int,vector<MyClass*> >") == 1
    assert names == ["map<int,vector<MyClass*> >", "int", "vector<MyClass*>", "MyClass"]
    assert ROOT.TClass.kLatestCheckSum == 8


def test_typed_histogram_bookings_keep_weights_and_update_shared_targets_during_run_graphs():
    axis = ROOT.Experimental.RRegularAxis(2, (0.0, 2.0))
    frame = ROOT.RDataFrame(2).Define("x", "rdfentry_ + 0.5").Define("w", "2.0")
    typed = frame.Hist["RBinWithError", "double", "double"]([axis], ["x"], "w")
    weighted = frame.Hist(2, (0.0, 2.0), "x", "w")
    target = ROOT.Experimental.RHist["double"](axis)
    first = frame.Hist["double"](target, ["x"])
    other = ROOT.RDataFrame(1).Define("x", "0.5")
    second = other.Hist(target, ["x"])
    with pytest.raises(ValueError, match="expected 1, got 2"):
        frame.Hist(target, ["x", "w"])
    assert target.GetNEntries() == 0
    assert ROOT.RDF.RunGraphs([first, second]) == 2
    assert target.GetNEntries() == 3
    assert first.GetSharedPtr() is second.GetSharedPtr() is target
    assert target.GetNEntries() == 3
    for hist in (typed, weighted):
        content = hist.GetBinContent(1)
        assert (content.fSum, content.fSum2) == (2, 4)


def test_a_frame_registers_each_input_trees_layouts_only_once(monkeypatch):
    from xrdroot import rdf

    with ROOT.TFile("source.root", "RECREATE"):
        tree = ROOT.TTree("events", "")
        tree.Branch("x", array("i", [1]), "x/I")
        tree.Fill()
        tree.Write()
    seen = []
    monkeypatch.setattr(rdf._plugins, "lookup_loaded", lambda point: seen.append)
    with open_root("source.root") as file:
        source = file["events"]
        assert rdf._TreeColumns(source).names == ["x"]
        assert rdf._TreeColumns(source).names == ["x"]
        assert seen == [source]
