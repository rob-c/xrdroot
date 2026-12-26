"""Persistence across file boundaries and the model identities used for typed reads."""

from __future__ import annotations

import gc
import weakref
from array import array
from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot import interp, open_root
from xrdroot import pyroot as ROOT
from xrdroot.buffer import Buffer
from xrdroot.cppstd.cells import Cell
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


def test_a_dead_cleanup_proxy_is_removed_without_being_dereferenced():
    cleanups = ROOT.gROOT.GetListOfCleanups()
    chain = ROOT.TChain("gone")
    proxy = chain._cleanup_proxy
    del chain
    gc.collect()
    assert cleanups.Remove(proxy) is None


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


def test_frozen_model_clones_share_tokens_but_have_their_own_identity():
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("pt")
    assert model.Clone().GetSchemaId() != model.GetSchemaId()
    model.Freeze()
    clone = model.Clone()
    assert clone.GetSchemaId() == model.GetSchemaId()
    assert clone.GetModelId() != model.GetModelId()
    token = clone.GetToken("pt")
    entry = model.CreateBareEntry()
    assert entry.HasField("pt") and not entry.HasField("eta")
    assert entry.GetTypeName(token) == "float"
    assert entry.GetPtr(token) is None


def test_a_raw_entry_reads_its_bound_storage_and_refuses_wrong_types_and_models():
    model = ROOT.RNTupleModel.Create()
    pt = model.MakeField["float"]("pt")
    model.Freeze()
    clone = model.Clone()
    token = clone.GetToken("pt")
    entry = model.CreateBareEntry()
    with ROOT.RNTupleWriter.Recreate(model, "events", "entries.root") as writer:
        with pytest.raises(ROOT.RException, match="unbound"):
            writer.Fill(entry)
        with pytest.raises(ROOT.RException, match="mismatch"):
            writer.Fill(clone.CreateEntry())
        assert writer.GetNEntries() == 0
        entry.BindRawPtr(token, pt)
        assert entry.GetPtr["void"](token).get() is pt
        with pytest.raises(ROOT.RException, match="incompatible"):
            entry.GetPtr["double"]("pt")
        with pytest.raises(ROOT.RException, match="invalid token"):
            entry.GetPtr(ROOT.RFieldToken())
        entry.EmplaceNewValue(token)
        assert entry.GetPtr(token) is not pt
        raw = writer.CreateRawPtrWriteEntry()
        assert raw.GetModelId() == model.GetModelId()
        assert raw.GetSchemaId() == entry.GetSchemaId()
        pt.value = 10.0
        raw.BindRawPtr("pt", pt)
        writer.Fill(raw)
    with ROOT.RNTupleReader.Open("/events", "entries.root") as reader:
        with pytest.raises(ROOT.RException, match="mismatch"):
            reader.LoadEntry(0, entry)
        reader.LoadEntry(0)
        assert reader.GetModel().GetDefaultEntry().GetPtr("pt").value == 10


def test_unfreezing_a_model_invalidates_its_previous_tokens():
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("pt")
    model.Freeze()
    token = model.GetToken("pt")
    with pytest.raises(ROOT.RException, match="frozen"):
        model.SetDescription("changed")
    model.Unfreeze()
    with pytest.raises(ROOT.RException, match="invalid token"):
        model.GetDefaultEntry().GetPtr(token)
    model.Unfreeze()
    bare = ROOT.RNTupleModel.CreateBare()
    assert bare.IsBare()
    bare.Freeze()
    bare.Unfreeze()


def test_read_callbacks_and_registered_members_share_the_loaded_record():
    ROOT.gInterpreter.Declare("""
        struct MeasuredHit { float pos = 1.5; };
        struct MeasuredEvent { MeasuredHit hit; };
    """)
    model = ROOT.RNTupleModel.Create()
    event = model.MakeField["MeasuredEvent"]("event")
    with ROOT.RNTupleWriter.Recreate(model, "events", "events.root") as writer:
        writer.Fill()
        event.hit.pos = 2.5
        writer.Fill()
    seen = []
    field = model.GetField("event")
    field.AddReadCallback(lambda obj: seen.append(obj.hit.pos))
    field.AddReadCallback(lambda obj: setattr(obj.hit, "pos", obj.hit.pos + 1))
    model.RegisterSubfield("event.hit")
    model.RegisterSubfield("event.hit.pos")
    with pytest.raises(ROOT.RException, match="cannot register top-level field"):
        model.RegisterSubfield("event")
    with pytest.raises(ROOT.RException, match="registered subfields"):
        ROOT.RNTupleWriter.Recreate(model, "data", "invalid.root")
    assert not Path("invalid.root").exists()
    with pytest.raises(ROOT.RException, match="already registered"):
        model.RegisterSubfield("event.hit.pos")
    model.Freeze()
    frozen = ROOT.RNTupleModel.Create()
    frozen.MakeField["MeasuredEvent"]("event")
    frozen.Freeze()
    with pytest.raises(ROOT.RException, match="frozen"):
        frozen.RegisterSubfield("event.hit")
    with ROOT.RNTupleReader.Open(model, "events", "events.root") as reader:
        entry = reader.CreateEntry()
        pos = entry.GetToken("event.hit.pos")
        assert entry.HasField("event.hit")
        entry[pos] = 3.25
        assert entry["event.hit.pos"] == entry.GetPtr("event").hit.pos == 3.25
        for index in reader:
            reader.LoadEntry(index, entry)
            assert entry.GetPtr(pos).value == 2.5 + index
            assert entry.GetPtr("event.hit") is entry.GetPtr("event").hit
        with pytest.raises(ROOT.RException, match="null pointer"):
            entry.BindValue(pos, None)
    assert seen == [1.5, 2.5]
    bare = ROOT.RNTupleModel.CreateBare()
    bare.MakeField["MeasuredHit"]("hit")
    bare.RegisterSubfield("hit.pos")
    assert bare.CreateEntry().GetPtr("hit.pos").value == 1.5


def test_invalid_names_types_and_locations_are_rejected_before_writing():
    model = ROOT.RNTupleModel.Create()
    with pytest.raises(ROOT.RException, match="null"):
        model.AddField(None)
    with pytest.raises(ROOT.RException, match="cannot contain"):
        ROOT.RFieldBase.Create("not.allowed", "float")
    with pytest.raises(ROOT.RException, match="empty RNTuple"):
        ROOT.RNTupleWriter.Recreate(model, "", "invalid.root")
    with pytest.raises(ROOT.RException, match="empty storage"):
        ROOT.RNTupleReader.Open("events", "")
    with pytest.raises(ROOT.RException, match="cannot contain"):
        ROOT.RNTupleWriter.Recreate(model, "a/b", "invalid.root")
    assert not Path("invalid.root").exists()
    model.MakeField["float"]("a")
    other = model.MakeField["double"]("b")
    with pytest.raises(ROOT.RException, match="incompatible"):
        model.GetDefaultEntry().BindRawPtr("a", other)
    with ROOT.RNTupleWriter.Recreate([("std::byte", "flag")], "events", "flags.root") as writer:
        entry = writer.CreateEntry()
        flag = entry.GetPtr["std::byte"]("flag")
        flag.value = 255
        assert flag.c_str() == "255"
        writer.Fill(entry)
    with pytest.raises(KeyError):
        ROOT.RNTupleReader.Open("other", "flags.root")
    with ROOT.RNTupleReader.Open("events", "flags.root") as reader:
        assert reader.GetView("flag")(0) == 255


def test_page_merging_cannot_be_requested_without_checksums():
    options = ROOT.RNTupleWriteOptions()
    options.SetEnableSamePageMerging(False)
    assert options.GetEnablePageChecksums()
    options.SetEnableSamePageMerging(True)
    options.SetEnablePageChecksums(False)
    assert not options.GetEnableSamePageMerging()
    with pytest.raises(ROOT.RException, match="requires page checksums"):
        options.SetEnableSamePageMerging(True)
    options.SetEnablePageChecksums(True)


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


def test_an_entry_can_outlive_its_model_and_read_into_an_external_numeric_cell():
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("x").value = 1.5
    with ROOT.RNTupleWriter.Recreate(model, "data", "points.root") as writer:
        writer.Fill()
    with ROOT.RNTupleReader.Open("data", "points.root") as reader:
        entry = reader.CreateEntry()
        with pytest.raises(ROOT.RException, match="incompatible"):
            entry.BindRawPtr("x", Cell(0.0, "double"))
        with pytest.raises(ROOT.RException, match="null"):
            entry.BindValue("x", None)
        ptr = Cell(0.0, "float")
        entry.BindRawPtr("x", ptr)
        reader.LoadEntry(0, entry)
        assert ptr.value == 1.5
    token = model.GetToken("x")
    independent = model.CreateEntry()
    model.reset()
    assert independent.GetPtr(token).value == 0.0


def test_object_creation_checks_the_requested_type_and_tracks_void_pointer_ownership(capsys):
    field = ROOT.RField["int"]("number")
    integer = field.CreateObject["int"]()
    assert integer.value == 0
    integer.value = 5
    assert integer.get().value == 5
    integer._destruct()
    vector = ROOT.RField["std::vector<float>"]("points").CreateObject()
    assert vector.value is vector.get()
    vector.value = ROOT.std.vector["float"]([2.5])
    assert vector.size() == 1
    vector._destruct()
    assert field.CreateObject().value == 0
    with pytest.raises(ROOT.RException, match="Cannot create"):
        field.CreateObject["double"]()
    pointer = field.CreateObject["void"]()
    obj = pointer.get()
    assert pointer.release() is obj and pointer.get() is None
    pointer._destruct()
    assert not capsys.readouterr().err
    field.CreateObject["void"]()._destruct()
    assert "possibly leaking" in capsys.readouterr().err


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
