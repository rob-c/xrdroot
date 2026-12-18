"""A class layout follows its data from a file through a chain and a frame."""

from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest

from pyrootsupport import fresh
from xrdroot import UnsupportedFeatureError, open_root
from xrdroot import pyroot as ROOT
from xrdroot.pyroot.core import reflection
from xrdroot.pyroot.ntuple.fields import field_type
from xrdroot.pyroot.ntuple.importer import _member_type, _stamp
from xrdroot.pyroot.rdf.objects import kinds
from xrdroot.pyroot.rdf.readers import UNBOUNDED
from xrdroot.session import gROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    opened = set(gROOT.files)
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


def test_pairs_are_written_as_single_objects_and_restore_nested_values():
    inner = ROOT.std.pair["double", "double"](2.5, 3.5)
    pair = ROOT.std.pair["int", "pair<double,double>"](10, inner)
    with ROOT.TFile("pairs.root", "RECREATE") as file:
        file.WriteObject(pair, "point")
        pair.second.first = 5.5
        file.WriteObject(pair, "point")
    with ROOT.TFile("pairs.root") as file:
        assert tuple(file.Get("point;1").second) == (2.5, 3.5)
        assert file.Get("point").first == 10
        assert tuple(file.Get("point").second) == (5.5, 3.5)


def test_pair_streamers_can_be_written_before_any_object_exists():
    cls = ROOT.TClass.GetClass("std::pair<int,double>")
    info = cls.GetStreamerInfo()
    assert [el.GetName() for el in info.GetElements()] == ["first", "second"]
    assert ROOT.TClass("pair<int>").GetStreamerInfo() is None
    assert ROOT.TClass("pair<NoSuchType,double>").GetStreamerInfo() is None
    with ROOT.TFile("layout.root", "RECREATE") as file:
        info.ForceWriteInfo(file, True)
    with open_root("layout.root") as file:
        assert list(file._source.streamers()["pair<int,double>"]) == ["first", "second"]
    with ROOT.TFile("layout.root") as file, ROOT.TFile("carry.root", "RECREATE") as copy:
        file.GetStreamerInfoList().FindObject("pair<int,double>").ForceWriteInfo(copy, True)
    with open_root("carry.root") as file:
        assert list(file._source.streamers()["pair<int,double>"]) == ["first", "second"]


def test_a_builtin_class_can_be_written_to_the_streamer_list_without_an_instance():
    with ROOT.TFile("builtins.root", "RECREATE") as file:
        ROOT.TClass.GetClass("TNamed").GetStreamerInfo().ForceWriteInfo(file)
    with open_root("builtins.root") as file:
        assert "fName" in file._source.streamers()["TNamed"]


def test_a_file_only_class_reports_its_member_types_and_base_classes(monkeypatch):
    info = ROOT.TClass.GetClass("pair<int,double>").GetStreamerInfo()
    checksum, version, fields = info._layout
    base = ("TStreamerBase", "HeldBase", "", 0, 0, 0, 0, (0,) * 5, "BASE", ())
    monkeypatch.setitem(reflection.FILE_INFOS, "HeldPoint", [(checksum, version, (base, *fields))])
    cls = ROOT.TClassRef("HeldPoint").GetClass()
    assert [m.GetName() for m in cls.GetListOfDataMembers()] == ["first", "second"]
    assert [b.GetName() for b in cls.GetListOfBases()] == ["HeldBase"]


def test_pairs_tuples_and_vectors_preserve_order_across_ntuple_entries():
    model = ROOT.RNTupleModel.Create()
    pair = model.MakeField["std::pair<int,std::string>"]("p")
    triple = model.MakeField["std::tuple<int,double,std::pair<int,int>>"]("t")
    model.MakeField["std::vector<std::pair<int,std::string>>"]("v")
    entry = model.GetDefaultEntry()
    assert triple.value[:2] == (0, 0.0)
    with ROOT.RNTupleWriter.Recreate(model, "events", "products.root") as writer:
        entry["p"] = (42, "testing")
        entry["t"] = (4, 3.5, (5, 9))
        entry["v"] = [(6, "six"), (9, "nine")]
        writer.Fill()
        pair.first = 43
        entry["v"] = []
        writer.Fill()
    with ROOT.RNTupleReader.Open("events", "products.root") as reader:
        assert tuple(reader.GetView("p")(0)) == (42, "testing")
        assert tuple(reader.GetView("t")(0)[2]) == (5, 9)
        assert reader.GetView("v")(0)[1].second == "nine"
        reader.LoadEntry(1)
        restored = reader.GetModel().GetDefaultEntry()
        assert restored["p"].first == 43 and restored["t"][0] == 4
        assert len(restored["v"]) == 0
    with pytest.raises(UnsupportedFeatureError):
        field_type("std::pair<int>")


def _records(path="tracks.root", name="events"):
    ROOT.gInterpreter.Declare("""
        struct SlotHit { float pos = 0; int id = 1; };
        struct SlotTrack { SlotHit track; std::string label; std::vector<int> hits; };
    """)
    vector = ROOT.std.vector["SlotHit"]()
    obj = ROOT.SlotTrack()
    obj.label = "charm"
    with ROOT.TFile(path, "RECREATE"):
        tree = ROOT.TTree(name, "")
        tree.Branch("v", vector)
        tree.Branch("hit", obj.track, 32000, 0)
        tree.Branch("whole", obj, 32000, 0)
        tree.Branch("split", obj)
        for i in range(3):
            obj.track.pos = i
            obj.hits.push_back(i)
            vector.push_back(obj.track)
            tree.Fill()
        tree.Write()


def test_whole_branch_members_are_addressable_through_trees_and_across_chain_boundaries():
    _records()
    with open_root("tracks.root") as file:
        tree = file["events"]
        col = tree["v.pos"]
        assert len(col) == 3
        assert col.pick(np.array([2, 0])).tolist() == [[0, 1, 2], [0]]
        assert col.array(0, 0).tolist() == []
        assert tree["hit.pos"].array(entries=[2, 0]).dtype == np.float32
    chain = ROOT.TChain("events")
    chain.Add("tracks.root")
    chain.Add("tracks.root")
    with chain._backing() as backing:
        assert backing["v.pos"].array(2, 4).tolist() == [[0, 1, 2], [0]]


def test_scalar_vector_and_nested_members_are_projected_from_unsplit_records():
    _records()
    with open_root("tracks.root") as file:
        tree = file["events"]
        assert "v.missing" not in tree and "whole.missing" not in tree
        assert "missing" not in tree
        assert "whole.track" not in tree
        assert tree["whole.label"].array() == ["charm"] * 3
        assert tree["whole.hits"].array().tolist() == [[0], [0, 1], [0, 1, 2]]
        assert tree["whole.track.pos"].array().tolist() == [0, 1, 2]
        assert tree["whole.pos"].array().tolist() == [0, 1, 2]


def test_ambiguous_and_recursive_record_layouts_are_refused():
    _records()
    with open_root("tracks.root") as file:
        source = file["events"]["v"]._source
        with pytest.raises(UnsupportedFeatureError, match="unique stored layout"):
            _stamp(source, "Unknown")
        array = SimpleNamespace(name="positions", typename="float", dims=(2,), count=None)
        with pytest.raises(UnsupportedFeatureError, match="SlotHit::positions"):
            _member_type(source, array, "SlotHit", frozenset())
        with pytest.raises(UnsupportedFeatureError, match="SlotTrack::track"):
            _member_type(source, source.streamers()["SlotTrack"]["track"], "SlotTrack",
                         frozenset(["SlotHit"]))


def test_vectors_of_declared_objects_survive_snapshots_and_serialisation():
    _records()
    frame = ROOT.RDataFrame("events", "tracks.root")
    assert frame.GetColumnType("v") == "ROOT::VecOps::RVec<SlotHit>"
    assert frame.GetColumnType("v.pos") == "ROOT::VecOps::RVec<Float_t>"
    assert frame.Sum("hit.pos").GetValue() == 3
    items = frame.AsNumpy(["v"])["v"]
    adapter = kinds("vector<SlotHit>")
    assert adapter.unpack(adapter.pack(items))[2][1].pos == 1
    snap = frame.Snapshot("copy", "copy.root", ["v"])
    assert snap.Count().GetValue() == 3
    assert snap.AsNumpy(["v.pos"])["v.pos"][2].tolist() == [0, 1, 2]
    snap.close()
    frame.close()


def test_a_chain_imports_record_vectors_and_nested_split_records_once_per_entry():
    _records()
    chain = ROOT.TChain("events")
    chain.Add("tracks.root")
    chain.Add("tracks.root")
    with chain._backing():
        ROOT.Experimental.RNTupleImporter.Create(chain, "out.root").Import()
    frame = ROOT.RDF.FromRNTuple("events", "out.root")
    assert frame.GetNFiles() == 1
    assert list(frame.GetDatasetTopLevelFieldNames()) == ["hit", "split", "v", "whole"]
    assert frame.Sum("whole.track.pos").GetValue() == 6
    assert frame.Sum("split.track.pos").GetValue() == 6
    assert frame.AsNumpy(["whole.label"])["whole.label"].tolist() == ["charm"] * 6
    frame.close()
    with ROOT.RNTupleReader.Open("events", "out.root") as reader:
        assert reader.GetView("v")(2)[2].pos == 2
        assert list(reader.GetView("whole")(5).hits) == [0, 1, 2]


def test_dataset_names_separate_the_original_tree_from_its_split_members_and_definitions():
    _records()
    frame = ROOT.RDataFrame("events", "tracks.root").Define("copy", "track.pos")
    assert list(frame.GetDatasetTopLevelFieldNames()) == ["hit", "split", "v", "whole"]
    assert "split.track.pos" in frame.GetColumnNames()
    assert frame.Sum("split.track.pos").GetValue() == frame.Sum("copy").GetValue() == 3
    frame.close()
    with ROOT.TFile("tracks.root") as file:
        source = ROOT.RDataFrame(file.Get("events"))
        assert "split.track" in source.GetColumnNames()
        assert source.Sum("split.hits").GetValue() == 4


def test_interpreter_values_hold_objects_for_typed_tree_branches():
    ROOT.gInterpreter.Declare("struct SlotEvent { int id{42}; };")
    ROOT.gInterpreter.ProcessLine("SlotEvent slotEvent{};")
    handle = ROOT.gInterpreter.MakeInterpreterValue()
    assert ROOT.gInterpreter.Evaluate("slotEvent", handle)
    assert handle.GetAsPointer().id == 42


def test_descriptions_count_files_without_counting_an_in_memory_tree():
    _records()
    frame = ROOT.RDataFrame("events", ["tracks.root", "tracks.root"])
    assert frame.Describe().GetNFiles() == 2
    frame.close()
    tree = ROOT.TTree("events", "")
    assert ROOT.RDataFrame(tree).GetNFiles() == 0
    assert ROOT.RDataFrame(1).GetNFiles() == 0
    with ROOT.TFile("tracks.root") as file:
        assert ROOT.RDataFrame(file.Get("events")).GetNFiles() == 1
    chain = ROOT.TChain("events")
    chain.AddFile("tracks.root")
    _records("other.root", "tree")
    chain.AddFile("other.root", -1, "tree")
    frame = ROOT.RDataFrame(chain)
    assert frame.GetNFiles() == 2
    frame.close()


def test_a_counter_source_uses_slot_local_rows_and_rejects_the_wrong_type():
    source = ROOT.RDF.RTrivialDS(5, True)
    source.SetNSlots(2)
    reader = source.GetColumnReaders(1, "col0", "unsigned long long")
    source.Initialize()
    assert [tuple(r) for r in source.GetEntryRanges()] == [(0, 3), (3, 5)]
    assert source.GetEntryRanges().empty()
    assert source.SetEntry(1, 3) and not source.SetEntry(0, 0)
    assert reader.TryGet["ULong64_t"](0) == 3
    with pytest.raises(RuntimeError, match="not ULong64_t"):
        source.GetColumnReaders(1, "col0", "float")
    with pytest.raises(ValueError, match="at least one"):
        source.SetNSlots(0)
    with pytest.raises(IndexError, match="Slot"):
        source.InitSlot(2, 0)
    with pytest.raises(NotImplementedError):
        ROOT.RDF.RDataSource().Initialize()
    assert ROOT.RDF.MakeTrivialDataFrame().Range(3).Sum("col0").GetValue() == 3
    with pytest.raises(UnsupportedFeatureError, match="initial Range"):
        ROOT.RDF.RTrivialDS()._xrd.spans(0, UNBOUNDED, 10, 1)


def test_csv_sources_read_chunks_and_restart_without_reusing_the_previous_slots(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("name,n\none,1\ntwo,2\nthree,3\n")
    opts = ROOT.RDF.RCsvDS.ROptions()
    opts.fLinesChunkSize = 2
    opts.fComment = ord("#")
    src = ROOT.RDF.RCsvDS(str(path), opts)
    src.SetNSlots(2)
    assert [str(n) for n in src.GetColumnNames()] == ["name", "n"]
    assert src.GetNFiles() == 1
    assert ROOT.RDataFrame(src).GetNFiles() == 1
    reader = src.GetColumnReaders(0, "name", "std::string")
    src.Initialize()
    assert src.GetEntryRanges().size() == 2
    assert src.GetEntryRanges().size() == 1
    assert src.SetEntry(0, 2) and reader.TryGet(2) == "three"
    src.Initialize()
    assert reader.TryGet(0) == "one"
    with pytest.raises(RuntimeError, match="column type"):
        src.GetColumnReaders(0, "n", "double")
    with pytest.raises(RuntimeError, match="no column"):
        src.GetTypeName("missing")


def test_lazy_columns_retain_types_before_running_and_check_their_sizes():
    frame = ROOT.RDataFrame(3).Define("x", "1.")
    taken = frame.Take["double"]("x")
    source = ROOT.RDF.RLazyDS["double"](("x", taken))
    assert source.GetTypeName("x") == "double" and not taken.IsReady()
    reader = source.GetColumnReaders(0, "x", "double")
    source.Initialize()
    assert taken.IsReady() and reader.TryGet(0) == 1
    assert ROOT.RDF.RLazyDS(("x", [2.5])).GetTypeName("x") == "double"
    with pytest.raises(RuntimeError, match="same length"):
        ROOT.RDF.RLazyDS(("x", [1]), ("y", [2, 3])).Initialize()


def test_sqlite_advances_one_row_at_a_time_with_independent_slot_readers():
    db = sqlite3.connect("input.sqlite")
    db.execute("CREATE TABLE data(n INTEGER)")
    db.executemany("INSERT INTO data VALUES (?)", [(5,), (7,)])
    db.commit()
    db.close()
    source = ROOT.RDF.RSqliteDS("input.sqlite", "SELECT n FROM data")
    source.SetNSlots(1)
    source.SetNSlots(2)
    source.Initialize()
    assert tuple(source.GetEntryRanges()[0]) == (0, 1)
    assert tuple(source.GetEntryRanges()[0]) == (1, 2)
    assert source.GetColumnReaders(0, "n", "Long64_t").TryGet(1) == 7
