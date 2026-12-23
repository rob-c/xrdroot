"""File operations keep the schema even when a collection has no entries."""

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import create, merge, open_root
from xrdroot.rntuple.writer import (
    ArraySpec,
    CollectionSpec,
    LowPrecisionSpec,
    RecordSpec,
    VariantSpec,
)


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _list(path, cls):
    held = ROOT.TList()
    hist = cls("h", "counts", 4, 0, 4)
    hist.Fill(1.0)
    held.Add(hist)
    nested = ROOT.TList()
    nested.Add(ROOT.TObjString(path), "option")
    held.Add(nested)
    with ROOT.TFile(path, "RECREATE") as out:
        out.WriteObject(held, "data")


def test_nested_lists_merge_histograms_and_retain_the_link_options():
    _list("a.root", ROOT.TH1F)
    _list("b.root", ROOT.TH1F)
    merge("merged.root", ["a.root", "b.root"])
    with ROOT.TFile("merged.root") as source:
        data = source.Get("data")
        assert data.GetSize() == 2
        assert data[0].GetBinContent(2) == 2
        assert [str(item) for item in data[1]] == ["a.root", "b.root"]
        assert [data[1].option_of(item) for item in data[1]] == ["option", "option"]


def test_incompatible_list_members_are_reported_at_their_position():
    _list("a.root", ROOT.TH1F)
    _list("b.root", ROOT.TH1D)
    with pytest.raises(ValueError, match="list member 0"):
        merge("merged.root", ["a.root", "b.root"])


def test_a_histogram_retains_its_statistics_box_outside_the_canvas():
    from xrdroot.pyroot.graphics import hook

    hook.install()
    canvas = ROOT.TCanvas("c", "stats")
    hist = ROOT.TH1F("h", "counts", 4, 0, 4)
    hist.Fill(1.0)
    hist.Draw()
    canvas.Update()
    lines = hist.GetListOfFunctions().FindObject("stats").GetListOfLines()
    lines.Add(ROOT.TText(0, 0, "sample"))
    with ROOT.TFile("stats.root", "RECREATE") as out:
        out.WriteObject(hist, "h")
    assert len(hist._xrd.functions) == 0
    with ROOT.TFile("stats.root") as reader:
        restored = reader.Get("h")
        box = restored.GetListOfFunctions().FindObject("stats")
        assert box.GetParent() is restored
        assert box.GetLine(0).GetTitle() == "h"
        assert box.GetLine(box.GetSize() - 1).GetTitle() == "sample"
    with open_root("stats.root") as source:
        assert [item.classname for item in source["h"].functions] == ["TPaveStats"]


def test_a_chain_offsets_local_entries_after_fast_basket_copy():
    for path in ("one.root", "two.root"):
        with create(path) as out:
            out.write("t", {"x": np.arange(3), "y": np.arange(3.0)})
    merge("pair.root", ["one.root", "two.root"])
    chain = ROOT.TChain("t")
    chain.Add("pair.root")
    chain.Add("two.root")
    assert chain.LoadTree(7) == 1
    assert chain.GetTree().GetChainEntryNumber(1) == 1
    assert chain.GetChainEntryNumber(1) == 7
    assert chain.GetEntry(7) > 0 and chain.x == 1 and chain.y == 1.0
    chain.Reset()


@pytest.mark.parametrize(
    ("types", "width", "offset"),
    [
        ("char,short", 4, 2),
        ("int,double", 16, 8),
        ("int,string", 32, 8),
        ("pair<int,int>,double", 16, 8),
    ],
)
def test_pair_members_agree_with_the_registered_streamer(types, width, offset):
    cls = ROOT.TClass.GetClass(f"pair<{types}>")
    info = cls.GetStreamerInfo()
    assert info.GetSize() == cls.GetClassSize() == width
    assert cls.GetDataMember("second").GetOffset() == info.GetElement(1).GetOffset() == offset
    assert ROOT.gROOT.GetListOfStreamerInfo().At(info.GetNumber()) is info
    assert info.GetNumber() == info.GetNumber()
    other = ROOT.TClass.GetClass("pair<int,int>").GetStreamerInfo()
    assert other.GetNumber() != info.GetNumber() and other.GetNumber() == other.GetNumber()


def test_an_incomplete_pair_cannot_supply_a_size():
    assert ROOT.TClass("pair<int>").Size() == 0
    assert ROOT.TClass("pair<short,UnknownClass>").Size() == 24


def test_an_empty_first_input_preserves_the_nested_field_schema():
    fields = {
        "hits": CollectionSpec("std::vector<Hit>", RecordSpec("Hit", [("x", np.int32)], (2, 17))),
        "point": ArraySpec("std::array<double,2>", np.float64, 2),
        "weight": LowPrecisionSpec.half(),
        "choice": VariantSpec(np.int32, np.int32),
    }
    for path in ("empty.root", "filled.root"):
        with create(path) as out:
            table = out.rntuple("events", fields)
            if path == "filled.root":
                table.extend(
                    {
                        "hits": [[], [{"x": 4}]],
                        "point": [[1, 2], [3, 4]],
                        "weight": [0.5, 0.25],
                        "choice": [(1, 3), (0, 3)],
                    }
                )
    merge("merged.root", ["empty.root", "filled.root"])
    with open_root("merged.root") as source, open_root("filled.root") as original:
        table = source["events"]
        assert table.cxx_types() == original["events"].cxx_types()
        assert table["hits"].node.item.field.checksum == 17
        assert table["hits"].array() == [[], [{"x": 4}]]
        assert np.array_equal(table["point"].array(), [[1, 2], [3, 4]])
        assert table["choice"].array(tagged=True) == [(1, 3), (0, 3)]
        assert table["weight"].array().tolist() == [0.5, 0.25]
        assert table._store.schema.columns[-4].bits == 16


def test_same_named_records_of_different_shapes_are_not_interchangeable():
    for path, field in [("first.root", "x"), ("second.root", "y")]:
        with create(path) as out:
            out.rntuple("data", {"hit": RecordSpec("Hit", [(field, np.int32)])})
    with pytest.raises(ValueError, match="hit differ"):
        merge("merged.root", ["first.root", "second.root"])


def test_merging_native_streamed_data_needs_no_local_class_declaration():
    path = str(Path(__file__).parent / "data" / "streamed-event-6.40.root")
    merge("merged.root", [path, path])
    with open_root("merged.root") as out, open_root(path) as source:
        table, original = out["ntpl"], source["ntpl"]
        assert table._store.schema.extra_type_info == original._store.schema.extra_type_info
        assert table["event"].array() == original["event"].array() * 2


def test_dataframe_reads_a_streamed_class_through_its_dictionary_after_merging(monkeypatch):
    ROOT.gInterpreter.Declare("struct Pulse36 { int height = 6; };")
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RStreamerField("pulse", "Pulse36"))
    with ROOT.RNTupleWriter.Recreate(model, "events", "a.root") as out:
        out.Fill()
    merge("merged.root", ["a.root", "a.root"])
    frame = ROOT.RDF.FromRNTuple("events", "merged.root")
    pulses = frame.Take["Pulse36"]("pulse").GetValue()
    assert [row.height for row in pulses] == [6, 6]
    from xrdroot.pyroot.core import messages

    ROOT.gInterpreter.Declare("auto pulseHeight = [](const auto &p) { return p.height; };")
    assert frame.Define("x", ROOT.pulseHeight, ["pulse"]).Sum("x").GetValue() == 12
    monkeypatch.setattr(messages, "PYROOT_SCRIPT", True)
    assert frame.Define("x", lambda p: p.height, ["pulse"]).Sum("x").GetValue() == 12
    frame.close()


def _fixture(pattern):
    return str(next((Path(__file__).parent / "data" / "rntuple").glob(pattern + "*.root")))


def test_inherited_records_and_stl_products_keep_their_member_names():
    inheritance = _fixture("test_class_inheritance")
    containers = _fixture("test_stl_containers")
    merge("base.root", [inheritance, inheritance])
    merge("products.root", [containers, containers])
    with open_root("base.root") as source:
        child = source["rntpl"]["grandchild"].array(1, 2)[0]
        assert child["Child"]["BaseA"]["base_a1"] == 1
    with open_root("products.root") as source:
        table = source[source.keys()[0]]
        assert table["vector_tuple_int32_string"].array()[6] == [(1, "one"), (2, "two")]
        assert table["vector_variant_int64_string"].array()[7] == ["one", 2, 3]


def test_projected_columns_keep_the_same_source_as_their_cardinality():
    muons = _fixture("Run2012BC")
    merge("muons.root", [muons, muons])
    with open_root("muons.root") as source:
        table = source["Events"]
        assert len(table) == 2000
        assert table["Muon_pt"].node.field.source == table["_collection0"].node.field.id
        assert np.array_equal(table["nMuon"].array(), table["Muon_pt"].array().lengths())


def test_nullable_fields_and_maps_survive_a_copy():
    pair = RecordSpec("std::pair<std::int32_t,double>", [("_0", np.int32), ("_1", float)])
    specs = {
        "maybe": CollectionSpec("std::optional<double>", float),
        "pairs": CollectionSpec("std::map<std::int32_t,double>", pair),
    }
    with create("source.root") as out:
        out.rntuple("t", specs).extend({"maybe": [None, 1.5], "pairs": [{3: 0.25}, {}]})
    merge("merged.root", ["source.root"])
    with open_root("merged.root") as source:
        assert source["t"]["maybe"].array() == [None, 1.5]
        assert source["t"]["pairs"].array() == [{3: 0.25}, {}]


def test_an_unreadable_atomic_field_is_refused_before_it_can_lose_its_wrapper(monkeypatch):
    from pyntuple.fields import ENCODINGS
    from xrdroot.errors import UnsupportedFeatureError

    # Simulate a reader that does not know the representation of the wrapped value.
    with open_root(_fixture("test_atomic_bitset")) as source:
        code = source["ntuple"]._store.schema.columns[0].type
    monkeypatch.delitem(ENCODINGS, code)
    with pytest.raises(UnsupportedFeatureError, match="std::atomic"):
        merge("merged.root", [_fixture("test_atomic_bitset")])
    # WritableFile.abandon truncates a local output to its original empty state.
    assert Path("merged.root").read_bytes() == b""


def test_an_object_array_keeps_its_empty_slots_instead_of_list_options():
    array = ROOT.TObjArray()
    array.AddAtAndExpand(ROOT.TNamed("n", "value"), 2)
    with ROOT.TFile("array.root", "RECREATE") as out:
        out.WriteObject(array, "a")
    with open_root("array.root") as source:
        assert source["a"][:2] == [None, None]


def test_repeated_list_entries_point_to_the_same_object_after_merging():
    held = ROOT.TList()
    item = ROOT.TNamed("shared", "title")
    held.Add(item)
    held.Add(item)
    with ROOT.TFile("shared.root", "RECREATE") as out:
        out.WriteObject(held, "list")
    merge("merged.root", ["shared.root", "shared.root"])
    with ROOT.TFile("merged.root") as source:
        entries = source.Get("list")
        assert entries.GetSize() == 4
        assert entries[0] is entries[1] and entries[2] is entries[3]
        assert entries[0] is not entries[2]


def test_native_atomic_and_bitset_fields_keep_their_storage_across_merges():
    path = _fixture("test_atomic_bitset")
    merge("merged.root", [path, path])
    with open_root(path) as original, open_root("merged.root") as source:
        table = source["ntuple"]
        assert table.cxx_types() == original["ntuple"].cxx_types()
        assert table["atomic_int"].array().tolist() == [1, 2, 3] * 2
        bits = original["ntuple"]["bitset"].array().tolist()
        assert table["bitset"].array().tolist() == bits * 2
    with ROOT.RNTupleReader.Open("ntuple", "merged.root") as reader:
        view = reader.GetView["std::atomic<int>"]("atomic_int")
        assert [view(i).load() for i in range(6)] == [1, 2, 3] * 2


def test_an_atomic_field_updates_a_bound_pointer_and_snapshots_each_value():
    model = ROOT.RNTupleModel.Create()
    count = model.MakeField["std::atomic<int>"]("count")
    entry = model.GetDefaultEntry()
    assert model.GetConstField("count._0").GetTypeName() == "std::int32_t"
    with ROOT.RNTupleWriter.Recreate(model, "events", "counts.root") as writer:
        count.store(-7)
        writer.Fill()
        entry["count"] = 11
        writer.Fill()
    with ROOT.RNTupleReader.Open("events", "counts.root") as reader:
        ptr = reader.GetModel().GetDefaultEntry().GetPtr["std::atomic<int>"]("count")
        reader.LoadEntry(0)
        assert ptr.load() == -7
        reader.LoadEntry(1)
        assert ptr.load() == reader.GetView("count")(1).load() == 11
    with pytest.raises(ROOT.RException, match="atomic"):
        ROOT.RNTupleModel.Create().MakeField["std::atomic<std::string>"]("invalid")
