"""A tree and a chain must expose the same nested C++ values after a snapshot."""

import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def _trees():
    ROOT.gInterpreter.Declare("""
    struct Hit31 {
        float x;
        friend bool operator==(const Hit31 &a, const Hit31 &b) { return a.x == b.x; }
    };
    struct Event31 { std::vector<Hit31> hits; };
    void writeHits31(const char *file, int run) {
        TFile out(file, "RECREATE");
        TTree t("t", "t");
        Hit31 hit{3.f};
        Event31 event;
        event.hits.emplace_back(hit);
        event.hits.emplace_back(Hit31{4.f});
        std::vector<float> weights{1.f, 3.f};
        int count = 2;
        float x[3] = {4.f, 7.f, 10.f};
        t.Branch("run", &run);
        t.Branch("hit", &hit);
        t.Branch("event", &event);
        t.Branch("hits", &event.hits);
        t.Branch("w", &weights);
        t.Branch("n", &count);
        t.Branch("x", x, "x[n]/F");
        t.Fill();
        t.Write();
    }
    """)
    ROOT.writeHits31("a.root", 1)
    ROOT.writeHits31("b.root", 2)


def _options(rvec):
    return ROOT.RDF.RSnapshotOptions(
        outputFormat=ROOT.RDF.ESnapshotOutputFormat.kRNTuple, vector2RVec=rvec
    )


@pytest.mark.parametrize("rvec", [True, False])
def test_a_chain_snapshots_records_vectors_and_the_count_leaf_once(rvec):
    _trees()
    frame = ROOT.RDataFrame("t", ["a.root", "b.root"])
    fields = ["run", "hit", "event", "hits", "w", "x"]
    result = frame.Snapshot("nt", "result.root", fields, _options(rvec))
    assert list(result.Take["int"]("run").GetValue()) == [1, 2]
    assert list(result.Take["int"]("n").GetValue()) == [2, 2]
    assert result.Take["Hit31"]("hit").GetValue().front() == ROOT.Hit31(3.)
    rows = result.Take["ROOT::RVec<Hit31>"]("event.hits").GetValue()
    assert rows.size() == 2 and rows.front().back().x == 4.
    assert list(result.Take["ROOT::RVecF"]("x").GetValue()[1]) == [4., 7.]
    _check_schema(rvec)
    result.close()
    frame.close()


def _check_schema(rvec):
    with ROOT.RNTupleReader.Open("nt", "result.root") as reader:
        assert reader.GetView["ROOT::RVec<Hit31>"]("hits")(0)[1].x == 4.
        desc = reader.GetDescriptor()
        fields = desc.GetTopLevelFields()
        assert ROOT.std.distance(fields.begin(), fields.end()) == 7
        names = {f.GetFieldName(): f.GetTypeName() for f in desc.GetTopLevelFields()}
        vector = "ROOT::VecOps::RVec" if rvec else "std::vector"
        assert names["x"] == "ROOT::VecOps::RVec<float>"
        assert names["w"] == f"{vector}<float>"
        assert names["hits"] == f"{vector}<Hit31>"
        _check_children(desc)


def _check_children(desc):
    hits = desc.FindFieldId("hits", desc.FindFieldId("event"))
    assert hits == desc.FindFieldId("event.hits") != desc.FindFieldId("hits")
    assert desc.GetFieldDescriptor(hits).GetTypeName() == "std::vector<Hit31>"
    assert desc.FindFieldId("absent.hits") == ROOT.kInvalidDescriptorId
    with pytest.raises(IndexError, match="logical id"):
        desc.GetFieldDescriptor(ROOT.kInvalidDescriptorId)


def test_a_filtered_snapshot_keeps_explicit_counters_and_cpp_scalar_widths():
    _trees()
    ROOT.gInterpreter.Declare("""
    auto wide31 = [] { return std::uint64_t(10); };
    auto sum31 = [](float &total, const Hit31 &hit) { total += hit.x; };
    auto total31 = [](float &total, float x) { total += x; };
    auto add31 = [](float a, float b) { return a + b; };
    """)
    frame = ROOT.RDataFrame("t", ["a.root", "b.root"]).Filter("run > 1")
    result = frame.Define("wide", ROOT.wide31).Snapshot(
        "nt", "one.root", ["n", "x", "hit", "wide"], _options(False)
    )
    assert result.Count().GetValue() == 1
    assert result.Aggregate(ROOT.sum31, ROOT.add31, "hit").GetValue() == 3.
    assert result.Aggregate(ROOT.total31, ROOT.add31, "hit.x", 2.).GetValue() == 5.
    with ROOT.RNTupleReader.Open("nt", "one.root") as reader:
        desc = reader.GetDescriptor()
        assert desc.GetFieldDescriptor(desc.FindFieldId("wide")).GetTypeName() == "std::uint64_t"
    result.close()
    frame.close()


def test_empty_inner_vectors_do_not_hide_extrema_of_other_rows():
    empty = ROOT.RVecF()
    assert ROOT.VecOps.Max([ROOT.VecOps.Max(empty), -4.]) == -4.
    assert ROOT.VecOps.Min([ROOT.VecOps.Min(empty), 4.]) == 4.
    assert ROOT.VecOps.Max(empty, 10.) == 10.


def test_anonymous_collections_expose_typed_members_and_size_columns():
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RVectorField.CreateUntyped("w", ROOT.RField["float"]("_0")))
    item = ROOT.RRecordField("_0", [ROOT.RField["float"]("pt")])
    model.AddField(ROOT.RVectorField.CreateUntyped("tracks", item))
    projection = ROOT.RFieldBase.Create("pts", "ROOT::RVec<float>").Unwrap()
    model.AddProjectedField(projection, lambda key: "tracks" if key == "pts" else "tracks._0.pt")
    writer = ROOT.RNTupleWriter.Recreate(model, "n", "tracks.root")
    entry = writer.GetModel().GetDefaultEntry()
    entry.GetPtr("tracks").append({"pt": 3.})
    entry.GetPtr("w").append(9.)
    writer.Fill()
    writer.CommitDataset()
    source = ROOT.RDF.RNTupleDS("n", "tracks.root")
    assert not source.HasColumn("tracks")
    assert source.HasColumn("R_rdf_sizeof_tracks.pt")
    assert str(source.GetTypeName("w")) == "ROOT::VecOps::RVec<float>"
    assert str(source.GetTypeName("tracks.pt")) == str(source.GetTypeName("pts"))
    frame = ROOT.RDF.FromRNTuple("n", "tracks.root")
    assert list(frame.Take["ROOT::RVecF"]("pts").GetValue().front()) == [3.]
    source.close()
    frame.close()


def test_a_fixed_array_assignment_updates_the_model_storage_without_resizing():
    ROOT.gInterpreter.Declare("""
    void arrays31() {
        auto model = ROOT::RNTupleModel::Create();
        auto xs = model->MakeField<std::array<int, 3>>("xs");
        auto ws = model->MakeField<std::array<ROOT::RVecF, 2>>("ws");
        auto writer = ROOT::RNTupleWriter::Recreate(std::move(model), "n", "arrays.root");
        *xs = {7, 8, 9};
        *ws = {ROOT::RVecF{2.f}, ROOT::RVecF{1.f, 3.f}};
        writer->Fill();
    }
    """)
    ROOT.arrays31()
    frame = ROOT.RDF.FromRNTuple("n", "arrays.root")
    assert list(frame.Take["ROOT::RVecI"]("xs").GetValue().front()) == [7, 8, 9]
    assert list(frame.Take["ROOT::RVecULL"]("#ws").GetValue()[0]) == [1, 2]
    assert list(frame.Take["ROOT::RVec<ROOT::RVecF>"]("ws").GetValue()[0][1]) == [1., 3.]
    assert frame.Take("xs").GetValue().tolist() == [[7, 8, 9]]
    frame.close()
    held = ROOT.std.array["int", 3]([1, 2, 3])
    with pytest.raises(ValueError, match="3 elements"):
        held._assign([1])
    assert list(held) == [1, 2, 3]


def _events():
    _trees()
    frame = ROOT.RDataFrame("t", "a.root")
    result = frame.Snapshot("n", "events.root", ["hit", "run", "w"], _options(False))
    frame.close()
    return result


def test_typed_callbacks_restore_records_and_share_rvec_elements_within_one_loop():
    frame = _events()
    ROOT.gInterpreter.Declare("""
    auto pick31 = [](const Hit31 &hit) { return hit.x; };
    auto adjust31 = [](ROOT::RVecF &w) { w[1] += 4; return w; };
    auto sumWeights31 = [](const ROOT::RVec<double> &w) { return w[0] + w[1]; };
    auto size31 = [](const std::vector<float> &w) { return w.size(); };
    auto identity31 = [](auto x) { return x; };
    """)
    assert frame.Define("p", ROOT.pick31, ["hit"]).Sum("p").GetValue() == 3
    assert frame.Define("s", ROOT.sumWeights31, ["w"]).Sum("s").GetValue() == 4
    assert frame.Define("k", ROOT.size31, ["w"]).Sum("k").GetValue() == 2
    assert frame.Define("id", ROOT.identity31, ["run"]).Sum("id").GetValue() == 1
    changed = frame.Define("v", ROOT.adjust31, ["w"])
    assert changed.Sum("v").GetValue() == 8
    assert frame.Sum("w").GetValue() == 4
    expr = "ROOT::Internal::RDF::TypeID2TypeName(typeid(w))"
    result = frame.Define("kind", expr).Take["std::string"]("kind").GetValue()
    assert str(result.front()) == "ROOT::VecOps::RVec<float>"
    frame.close()


def test_ntuple_callbacks_check_element_types_and_integer_range():
    from xrdroot.pyroot.ntuple import RException

    frame = _events()
    ROOT.gInterpreter.Declare("""
    auto valid31 = [](std::int16_t x) { return x > 0; };
    auto invalid31 = [](const std::vector<std::uint64_t> &w) { return w.size(); };
    auto small31 = [](std::int8_t x) { return x > 0; };
    """)
    assert frame.Filter(ROOT.valid31, ["run"]).Count().GetValue() == 1
    with pytest.raises(RuntimeError, match="invalid type"):
        frame.Define("invalid", ROOT.invalid31, ["w"]).Count().GetValue()
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["int"]("x")
    writer = ROOT.RNTupleWriter.Recreate(model, "n", "wide.root")
    x.value = 128
    writer.Fill()
    writer.CommitDataset()
    wide = ROOT.RDataFrame("n", "wide.root")
    with pytest.raises(RException, match="integer overflow"):
        wide.Filter(ROOT.small31, ["x"]).Count().GetValue()
    wide.close()
    frame.close()


def test_a_typed_callback_can_use_physical_and_new_columns_together():
    frame = _events()
    ROOT.gInterpreter.Declare("""
    auto constant31 = [] { return 2; };
    auto sumBoth31 = [](float x, int n) { return x + n; };
    auto addValues31 = [](float total, float x) { return total + x; };
    """)
    node = frame.Define("extra", ROOT.constant31)
    summed = node.Define("plus", ROOT.sumBoth31, ["hit.x", "extra"])
    assert summed.Aggregate(ROOT.addValues31, ROOT.addValues31, "plus", 0.).GetValue() == 5.
    assert frame.Take("hit").GetValue() == [{"x": 3.}]
    frame.close()


def test_a_cern_split_vector_reads_as_records_in_the_importer_and_dataframe():
    # CERN ROOT 6.40.04 with rootcling dictionaries. The vector's two members
    # occupy independent baskets. The first event is empty, the second holds two hits.
    from pathlib import Path

    ROOT.gInterpreter.Declare("""
    struct SplitSample31 { float value; int code; };
    struct SplitRun31 { std::vector<SplitSample31> samples; };
    """)
    path = str(Path(__file__).parent / "data/split-samples-6.40.root")
    ROOT.Experimental.RNTupleImporter.Create(path, "t", "imported.root").Import()
    frame = ROOT.RDataFrame("t", path)
    snapshot = frame.Snapshot("t", "snapshot.root", "", _options(False))
    assert snapshot.GetColumnType("run") == "SplitRun31"
    assert snapshot.Sum("sample.value").GetValue() == 14
    assert snapshot.Sum("value").GetValue() == 8
    snapshot.close()
    frame.close()
    for output in ("imported.root", "snapshot.root"):
        with ROOT.RNTupleReader.Open("t", output) as reader:
            view = reader.GetView["ROOT::RVec<SplitSample31>"]("run.samples")
            assert view(0).empty()
            assert [(p.value, p.code) for p in view(1)] == [(7., 2), (2.5, 3)]


def test_a_redefined_parent_does_not_hide_independently_readable_subbranches():
    _trees()
    frame = ROOT.RDataFrame("t", "a.root")
    result = frame.Redefine("hit", "run + 4").Snapshot(
        "t", "redefined.root", "", _options(False)
    )
    assert result.Sum("hit").GetValue() == 5
    assert result.Sum("hit_x").GetValue() == 3
    result.close()
    frame.close()
