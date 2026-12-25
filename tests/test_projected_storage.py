"""Read split classes and collection projections through their public ROOT interfaces."""

from array import array

import pytest

from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot import pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pyroot.core.declared import _unwrap_unique_ptrs
from xrdroot.pyroot.ntuple import RException


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def test_split_clones_keep_their_dynamic_class_when_bound_through_a_base_pointer():
    ROOT.gInterpreter.Declare("""
    struct IndexBaseHit : public TObject { int x; };
    struct IndexHit : public IndexBaseHit { int y; };
    struct IndexGroup : public TObject { TClonesArray *hits = nullptr; };
    struct IndexBaseEvent : public TObject { IndexGroup group; };
    struct IndexSubEvent : public IndexBaseEvent { int run; };
    """)
    event = ROOT.IndexSubEvent()
    event.run = 23
    event.group.hits = ROOT.TClonesArray("IndexHit")
    hit = ROOT.IndexHit()
    hit.x, hit.y = -5, 8
    event.group.hits.AddAt(hit, 0)
    tree = ROOT.TTree("events", "events")
    tree.Branch("event.", event)
    tree.Fill()
    bound = Cell(None, "IndexBaseEvent")
    tree.SetBranchAddress("event.", bound)
    tree.GetEntry(0)
    assert isinstance(bound.value, ROOT.IndexSubEvent)
    assert bound.value.run == 23
    hits = bound.value.group.hits
    assert hits.GetLast() == 0 and isinstance(hits.At(0), ROOT.IndexHit)
    assert (hits.At(0).x, hits.At(0).y) == (-5, 8)
    tree.GetEntry(0)
    assert bound.value.group.hits is hits and hits.GetLast() == 0


def test_reflection_and_persistence_agree_on_nested_smart_pointers():
    """The oracle keeps the ``unique_ptr`` inside the type another one holds - ``Entry`` is not
    reached through two smart pointers, only through the standard containers - and writes two
    closing brackets apart even where nothing was rewritten."""
    given = "vector<unique_ptr<list<unique_ptr<const Entry>>>>"
    assert ROOT.TClassEdit.GetNameForIO(given) == "vector<list<unique_ptr<const Entry> >*>"
    assert _unwrap_unique_ptrs(given) == ROOT.TClassEdit.GetNameForIO(given)
    for written, read in [("unique_ptr<unique_ptr<const Entry> >", "unique_ptr<const Entry>*"),
                          ("vector<list<unique_ptr<const Entry> > >",
                           "vector<list<const Entry*> >"),
                          ("vector<list<int>>", "vector<list<int> >")]:  # fmt: skip
        assert ROOT.TClassEdit.GetNameForIO(written) == read
    assert ROOT.Internal.GetRenormalizedTypeName("size_t") == "std::uint64_t"
    assert ROOT.Internal.GetRenormalizedTypeName("ROOT::RVecI") == (
        "ROOT::VecOps::RVec<std::int32_t>"
    )
    assert ROOT.Internal.GetRenormalizedTypeName("vector<ROOT::RVecI>") == (
        "std::vector<ROOT::VecOps::RVec<std::int32_t>>"
    )


def test_an_index_can_delay_sorting_until_all_blocks_are_appended():
    first = ROOT.TTreeIndex("m", "n", [(5, 4), (5, 2)])
    second = ROOT.TTreeIndex("m", "n", [(3, 4), (3, 2)])
    first.Append(second, True)
    assert first.GetIndex().tolist() == [1, 0, 3, 2]
    clone = first.Clone()
    first.Append(None)
    assert first.GetIndex().tolist() == [3, 2, 1, 0]
    assert first.GetIndexValues().tolist() == [3, 3, 5, 5]
    assert first.GetIndexValuesMinor().tolist() == [2, 4, 2, 4]
    assert first.GetEntryNumberWithIndex(3, 2) == 3
    assert clone.GetIndex().tolist() == [1, 0, 3, 2]
    clone.Append(None, True)
    copy = ROOT.TTreeIndex("m", "n").Clone()
    copy.Append(first)
    assert copy.GetIndex().tolist() == [3, 2, 1, 0]
    assert ROOT.TChainIndex().GetN() == 0


def test_a_chain_index_counts_ranges_and_an_ntuple_source_requires_an_ntuple():
    chain = ROOT.TChain("t")
    for i in range(2):
        path = f"part{i}.root"
        with ROOT.TFile(path, "RECREATE"):
            tree = ROOT.TTree("t", "t")
            x = array("i", [2 * i])
            tree.Branch("x", x, "x/I")
            tree.Fill()
            x[0] += 1
            tree.Fill()
            tree.Write()
        chain.Add(path)
    assert chain.BuildIndex("x") == 1  # a chain answers a flag, not a count
    assert chain.GetTreeIndex().GetN() == 2
    chain.Reset()
    with pytest.raises(RuntimeError, match="not an RNTuple"):
        ROOT.RDF.RNTupleDS("t", "part0.root")


def _model():
    ROOT.gInterpreter.Declare("struct MeasuredPoint { float pt; };")
    model = ROOT.RNTupleModel.Create()
    model.MakeField["std::vector<MeasuredPoint>"]("points")
    model.MakeField["int"]("run")
    count = ROOT.RField["ROOT::RNTupleCardinality<std::uint32_t>"]("n")
    assert model.AddProjectedField(count, lambda _: "points").IsValid()
    model.AddProjectedField(ROOT.RField["int"]("copy"), lambda _: "run")
    model.AddProjectedField(ROOT.RField["vector<float>"]("pts"),
                            lambda name: "points" if name == "pts" else "points._0.pt")
    return model


def test_invalid_projections_do_not_change_the_model():
    model = _model()
    assert model.GetFieldNames() == ["points", "run"]
    clone = model.Clone()
    clone.reset()
    assert not clone.GetFieldNames()
    with pytest.raises(ValueError, match="already exists"):
        model.MakeField["int"]("n")
    with pytest.raises(RException, match="cardinality"):
        model.AddProjectedField(ROOT.RField("bad", "ROOT::RNTupleCardinality<unsigned int>"),
                                lambda _: "run")
    with pytest.raises(RException, match="match"):
        model.AddProjectedField(ROOT.RField["float"]("bad"), lambda _: "run")
    with pytest.raises(RException, match="within"):
        model.AddProjectedField(ROOT.RField["vector<float>"]("bad"), lambda _: "points")
    model.Freeze()
    with pytest.raises(RException, match="frozen"):
        model.AddProjectedField(ROOT.RField["int"]("late"), lambda _: "run")


def _write():
    model = _model()
    points = model.GetDefaultEntry().GetPtr("points")
    run = model.GetDefaultEntry().GetPtr("run")
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "in.root")
    run.value = 11
    writer.Fill()
    writer.FlushCluster()
    pt = ROOT.MeasuredPoint()
    pt.pt = 2.5
    points.push_back(pt)
    run.value = 12
    writer.Fill()
    writer.CommitDataset()


def test_a_source_reads_projected_columns_on_independent_slots():
    _write()
    source = ROOT.RDF.RNTupleDS("events", ["in.root", "in.root"])
    assert source.GetNFiles() == 2
    assert str(source.GetTypeName("points.pt")) == "ROOT::VecOps::RVec<float>"
    assert str(source.GetTypeName("n")) == "std::uint32_t"
    with pytest.raises(RuntimeError, match="no column"):
        source.GetTypeName("missing")
    source.SetNSlots(2)
    readers = source.GetColumnReaders["int"]("copy")
    source.Initialize()
    source.SetEntry(1, 3)
    assert readers[1].value == 12 and readers[0].value == 11
    source.close()


def test_scalar_vector_and_cardinality_projections_survive_a_snapshot():
    _write()
    frame = ROOT.RDF.FromRNTuple("events", "in.root")
    assert frame.GetColumnNames() == ["copy", "n", "points", "points.pt", "pts", "run"]
    assert frame.Sum("#points").GetValue() == 1
    assert frame.GetColumnType("n") == "std::uint32_t"
    assert frame.Define("c", "#points + 1").Sum("c").GetValue() == 3
    opts = ROOT.RDF.RSnapshotOptions(outputFormat=ROOT.RDF.ESnapshotOutputFormat.kRNTuple)
    result = frame.Snapshot("events", "out.root", "", opts)
    assert result.GetValue() is result.GetPtr() is result and result.IsReady()
    names = result.GetColumnNames()
    names.push_back("extra")
    assert "extra" not in result.GetColumnNames()
    assert result.GetColumnNames() == frame.GetColumnNames()
    result.close()
    frame.close()
    _check_stored_columns()


def _check_stored_columns():
    with open_root("out.root") as f:
        nt = f["events"]
        assert nt["points"].array() == [[], [{"pt": 2.5}]]
        assert nt["pts"].array().content.tolist() == [2.5]
        assert nt["n"].array().tolist() == [0, 1]
        assert nt["copy"].array().tolist() == [11, 12]


def test_snapshot_warnings_follow_the_format_and_the_last_lazy_booking(capsys):
    _write()
    frame = ROOT.RDataFrame("events", "in.root")
    frame.Snapshot("tree", "out.root", ["run"]).close()
    assert "default Snapshot output data format" in capsys.readouterr().err
    tree_opts = ROOT.RDF.RSnapshotOptions(outputFormat=ROOT.RDF.ESnapshotOutputFormat.kTTree)
    frame.Snapshot("t", "explicit.root", ["run"], tree_opts).close()
    assert not capsys.readouterr().err
    opts = ROOT.RDF.RSnapshotOptions(outputFormat=ROOT.RDF.ESnapshotOutputFormat.kRNTuple,
                                    lazy=True, autoFlush=1)
    result = frame.Snapshot("nt", "lazy.root", ["run"], opts)
    assert "TTree-specific fAutoFlush" in capsys.readouterr().err
    alias = ROOT.RDF.RResultPtr(result)
    del result
    assert not capsys.readouterr().err
    del alias
    assert "never triggered" in capsys.readouterr().err
    frame.close()
