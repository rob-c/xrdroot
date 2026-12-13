"""Tests for TTree/TChain indexing, MakeClass/MakeProxy, RNTuple depth, and RDF utilities."""

from __future__ import annotations

import array
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core.files import _decode_cutflow, _encode_cutflow
from xrdroot.pyroot.core.objects import get_ownership
from xrdroot.pyroot.rdf.treeutils import (
    CheckTypesAndPars,
    ColumnName2ColumnTypeName,
    ColumnNames_t,
    FindUnknownColumns,
    GetDatasetGlobalClusterBoundaries,
    Pair,
    RColumnRegister,
    SelectColumns,
    TypeName2TypeID,
    _chain_like_ranges,
    _ClusterRanges,
    _leaf_in_branch,
    _source_basket_starts,
    _source_cluster_ranges,
    _tree_cluster_ranges,
)
from xrdroot.pyroot.trees.core import _basket_starts, _cluster_boundaries
from xrdroot.pyroot.trees.selector import _branch_proxies, _flat_leaves, _proxies


def _write_simple_tree(path: Path, tname: str, col: str, vals: list[int]) -> None:
    f = ROOT.TFile(str(path), "RECREATE")
    t = ROOT.TTree(tname, "title")
    buf = array.array("i", [0])
    t.Branch(col, buf, f"{col}/I")
    for v in vals:
        buf[0] = v
        t.Fill()
    f.Write()
    f.Close()


def test_tree_index_and_chain_index_clone_best_match_and_properties(tmp_path: Path) -> None:
    f1 = tmp_path / "idx1.root"
    _write_simple_tree(f1, "t", "k", [10, 30, 20])
    chain = ROOT.TChain("t", "t")
    chain.Add(str(f1))
    assert chain.GetEntryNumberWithBestIndex(10) == -1
    assert chain.BuildIndex("k") == 3
    idx = chain.GetTreeIndex()
    assert isinstance(idx, ROOT.TChainIndex)
    assert (idx.ClassName(), idx.IsValid(), idx.GetTree() is chain) == ("TChainIndex", True, True)
    assert (
        idx.GetEntryNumberWithIndex(20),
        idx.GetEntryNumberWithBestIndex(20),
        idx.GetEntryNumberWithBestIndex(25),
        idx.GetEntryNumberWithBestIndex(5),
        chain.GetEntryNumberWithBestIndex(35),
    ) == (2, 2, 2, -1, 1)

    cloned = idx.Clone("copy")
    cloned.SetTree(chain)
    chain.SetTreeIndex(cloned)
    assert isinstance(cloned, ROOT.TChainIndex)
    assert chain.GetTreeIndex() is cloned


def test_chain_save_as_macro_and_friends_draw(tmp_path: Path) -> None:
    p1 = tmp_path / "c1.root"
    pf = tmp_path / "cf.root"
    _write_simple_tree(p1, "main_t", "x", [1, 2, 3])
    _write_simple_tree(pf, "fr_t", "y", [10, 20, 30])

    c = ROOT.TChain("main_t", "Chain title")
    c.AddFile(str(p1))
    c.AddFriend("fr_t", str(pf))
    c.SetMarkerStyle(7)
    c.SetMarkerColor(4)
    macro = tmp_path / "saved_chain.C"
    c.SaveAs(str(macro), "friend")
    text = macro.read_text(encoding="utf-8")
    assert 'AddFriend("fr_t"' in text and "SetMarkerStyle(7)" in text
    assert c.Draw("y:x", "", "goff") == 3

    plain_macro = tmp_path / "saved_no_friend.C"
    c.SaveAs(str(plain_macro), "")
    assert "AddFriend" not in plain_macro.read_text(encoding="utf-8")

    c_mem = ROOT.TChain("main_t", "t")
    c_mem.AddFile(str(p1))
    mem_fr = ROOT.TTree("mem_fr", "m")
    c_mem.AddFriend(mem_fr)
    assert c_mem._friend_macro_lines("friend") == []

    c_idx = ROOT.TChain("main_t", "t")
    c_idx.AddFile(str(p1))
    fr_idx = ROOT.TChain("fr_t", "fr")
    fr_idx.AddFile(str(pf))
    fr_idx.BuildIndex("y")
    c_idx.AddFriend(fr_idx)
    assert c_idx.Draw("x", "", "goff") == 3


def test_event_list_set_operations_and_sorting() -> None:
    ev1 = ROOT.TEventList("ev1", "first")
    ev1.Enter(5)
    ev1.Enter(2)
    ev1.Enter(5)
    assert (len(ev1), ev1.GetN(), list(ev1)) == (2, 2, [5, 2])
    assert (ev1.Contains(2), ev1.Contains(9), ev1.GetEntry(0), ev1.GetEntry(99)) == (
        True, False, 5, -1,
    )
    assert (ev1.GetIndex(2), ev1.GetIndex(99)) == (1, -1)
    ev1.Sort()
    ev2 = ROOT.TEventList("ev2", "second")
    ev2.Enter(5)
    ev2.Enter(8)
    ev1.Add(ev2)
    assert list(ev1) == [2, 5, 8]
    ev1.Intersect(ev2)
    ev1.Subtract(ROOT.TEventList("empty", ""))
    ev1.SetReapplyCut(True)
    assert (list(ev1), ev1.GetReapplyCut()) == ([5, 8], True)
    ev1.Reset()
    assert ev1.GetN() == 0


def test_event_list_directory_ownership() -> None:
    ev1 = ROOT.TEventList("ev1", "first")
    mem = ROOT.TMemFile("ev_dir.root", "RECREATE")
    assert ev1.GetDirectory() is None
    ev1.SetDirectory(mem)
    assert (ev1.GetDirectory() is mem, get_ownership(ev1)) == (True, False)
    ev1.SetDirectory(object())
    ev1.SetDirectory(None)
    assert (ev1.GetDirectory(), get_ownership(ev1)) == (None, True)
    mem.Close()


def test_cluster_iterator_and_prefetch_over_snapshotted_and_empty_trees(tmp_path: Path) -> None:
    empty = ROOT.TTree("empty", "e")
    empty.SetClusterPrefetch(True)
    it0 = empty.GetClusterIterator(0)
    assert it0.Next() == 0 and it0.GetStartEntry() == 0 and it0.GetNextEntry() == 0
    assert _basket_starts(object()) == []

    p = tmp_path / "clustered.root"
    opts = ROOT.RDF.RSnapshotOptions()
    opts.fAutoFlush = 25
    ROOT.RDataFrame(75).Define("i", "rdfentry_").Snapshot("t", str(p), ["i"], opts)
    f = ROOT.TFile(str(p))
    tree = f.Get("t")
    it = tree.GetClusterIterator(20)
    starts = []
    while (entry := it.Next()) < 75:
        starts.append((entry, it.GetNextEntry()))
    assert starts == [(25, 50), (50, 75)]
    f.Close()

    class _MemTree:
        _source = None
        _auto_flush = 10

    assert _cluster_boundaries(_MemTree(), 25) == [0, 10, 20]
    _MemTree._auto_flush = 0
    assert _cluster_boundaries(_MemTree(), 25) == [0]


def test_make_class_and_upgraded_make_proxy_for_split_and_friend_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    p = tmp_path / "mc.root"
    pf = tmp_path / "mc_fr.root"
    _write_simple_tree(p, "t", "x", [1, 2])
    _write_simple_tree(pf, "fr", "y", [3, 4])
    f = ROOT.TFile(str(p))
    ff = ROOT.TFile(str(pf))
    tree = f.Get("t")
    tree.AddFriend("fr", str(pf))
    tree.AddFriend("fr_open=fr", ff)
    assert tree.MakeClass("MyReader") == 0
    assert (tmp_path / "MyReader.h").is_file() and (tmp_path / "MyReader.C").is_file()
    assert "Int_t x;" in (tmp_path / "MyReader.h").read_text(encoding="utf-8")

    members, left = _proxies(tree)
    assert any("fr_y" in decl for decl, _ in members) and left == []
    ff.Close()
    f.Close()

    class _FakeLeaf:
        def __init__(self, name: str, typename: str, col: str) -> None:
            self.name, self.typename, self.column = name, typename, col

    class _FakeBranch:
        def __init__(self, name: str, leaves: list[Any], children: list[Any] = ()) -> None:
            self.name = name
            self.classname = ""
            self.leaves = leaves
            self.children = list(children)

    leaf_a = _FakeLeaf("a", "Int_t", "s.a")
    leaf_b = _FakeLeaf("b", "Double_t", "s.b")
    leaf_bad = _FakeLeaf("u", "Unknown", "u")
    split_br = _FakeBranch("s", [], [_FakeBranch("s.a", [leaf_a]), _FakeBranch("s.b", [leaf_b])])
    multi_br = _FakeBranch("m", [leaf_a, leaf_b])
    bad_br = _FakeBranch("bad", [leaf_bad])
    assert len(_flat_leaves([split_br, bad_br])) == 2
    assert len(_branch_proxies(split_br)[0]) == 2
    assert len(_branch_proxies(multi_br)[0]) == 2
    assert _branch_proxies(bad_br) == ([], ["bad"])


def test_rntuple_field_validation_model_accessors_and_composite_fields() -> None:
    model = ROOT.RNTupleModel.Create()
    with pytest.raises(ROOT.RException, match="name cannot be empty string") as exc_empty:
        model.MakeField["float"]("")
    assert "empty" in exc_empty.value.what()
    with pytest.raises(ROOT.RException, match=r"cannot contain character '\.'"):
        model.MakeField["float"]("a.b")
    with pytest.raises(ROOT.RException, match="invalid field"):
        model.GetConstField("")

    model.MakeField["float"]("pt", "momentum")
    f_pt = model.GetMutableField("pt")
    assert f_pt.GetFieldDescription() == "momentum"
    f_pt.SetColumnRepresentatives([[ROOT.ENTupleColumnType.kReal32]])
    assert f_pt.GetColumnRepresentatives() == [[ROOT.ENTupleColumnType.kReal32]]

    model.MakeField["std::vector<float>"]("vs")
    assert model.GetConstField("vs._0").GetQualifiedFieldName() == "vs._0"
    with pytest.raises(ROOT.RException, match="invalid field"):
        model.GetConstField("vs.missing")
    with pytest.raises(ROOT.RException, match="invalid field"):
        model.GetConstField("nope")
    with pytest.raises(ROOT.RException, match="already exists"):
        model.AddField(ROOT.RField["float"]("pt"))
    assert model.GetMutableFieldZero().GetQualifiedFieldName() == ""
    model.Freeze()
    assert model.GetConstFieldZero().GetFieldName() == ""
    with pytest.raises(ROOT.RException, match="frozen model"):
        model.AddField(ROOT.RField["float"]("late"))
    with pytest.raises(ROOT.RException, match="frozen model"):
        model.GetMutableField("pt")
    with pytest.raises(ROOT.RException, match="frozen model"):
        model.GetMutableFieldZero()


def test_rntuple_typed_fields_enforce_subfield_names_and_uniqueness() -> None:
    good0 = ROOT.RField["char"]("_0")
    good1 = ROOT.RField["char"]("_1")
    bad = ROOT.RField["char"]("x")

    assert ROOT.RAtomicField("a", good0).GetFieldName() == "a"
    assert ROOT.RArrayField("ar", good0, 2).GetFieldName() == "ar"
    assert ROOT.RSetField("s", ROOT.RSetField.ESetType.kSet, good0).GetFieldName() == "s"
    pair = ROOT.RPairField("p", [good0, good1])
    assert pair.GetFieldName() == "p"
    pair_zero = ROOT.RPairField("_0", [good0, good1])
    assert ROOT.RMapField("m", ROOT.RMapField.EMapType.kMap, pair_zero).GetFieldName() == "m"

    with pytest.raises(ROOT.RException, match="invalid subfield name"):
        ROOT.RVectorField("v", bad)
    with pytest.raises(ROOT.RException, match="invalid subfield name"):
        ROOT.RTupleField("t", [good0, bad])

    zero = ROOT.RFieldZero()
    zero.Attach(ROOT.RField["char"]("c"))
    assert len(zero.GetSubFields()) == 1
    with pytest.raises(ROOT.RException, match="duplicate field name"):
        zero.Attach(ROOT.RField["char"]("c"))

    rec = ROOT.RRecordField("r", [ROOT.RField["char"]("u")])
    assert rec.GetFieldName() == "r"
    with pytest.raises(ROOT.RException, match="duplicate field name"):
        ROOT.RRecordField("r2", [ROOT.RField["char"]("u"), ROOT.RField["char"]("u")])


def test_rntuple_importer_live_tree_inspector_and_merger(tmp_path: Path) -> None:
    src_path = tmp_path / "src_tree.root"
    _write_simple_tree(src_path, "tree", "x", [1, 2, 3])
    f = ROOT.TFile(str(src_path))
    live_tree = f.Get("tree")

    out1 = tmp_path / "imp1.root"
    imp = ROOT.Experimental.RNTupleImporter.Create(live_tree, str(out1))
    imp.SetIsQuiet(True)
    imp.Import()
    with pytest.raises(ROOT.RException, match="already contains"):
        imp.Import()
    imp_other = ROOT.Experimental.RNTupleImporter.Create(live_tree, str(out1))
    imp_other.SetNTupleName("tree_other")
    imp_other.SetIsQuiet(True)
    imp_other.Import()
    f.Close()

    insp = ROOT.Experimental.RNTupleInspector.Create("tree", str(out1))
    assert insp.GetFieldCount() == 1 and insp.GetColumnCount() == 1
    assert insp.GetCompressedSize() > 0 and insp.GetCompressionFactor() >= 1.0
    desc = insp.GetDescriptor()
    fdesc = desc.GetTopLevelFields()[0]
    assert fdesc.GetFieldName() == "x" and fdesc.GetFieldDescription() == ""
    assert fdesc.GetLogicalId() >= 0
    insp.PrintColumnTypeInfo()

    empty_src = tmp_path / "empty_tree.root"
    _write_simple_tree(empty_src, "empty_t", "x", [])
    empty_nt = tmp_path / "empty_nt.root"
    emp_imp = ROOT.Experimental.RNTupleImporter.Create(str(empty_src), "empty_t", str(empty_nt))
    emp_imp.SetIsQuiet(True)
    emp_imp.Import()

    merged_path = tmp_path / "merged.root"
    opts = ROOT.Experimental.RNTupleMergeOptions()
    merger = ROOT.Experimental.RNTupleMerger(str(merged_path))
    merger.Merge([("empty_t", str(empty_nt)), ("tree", str(out1))], options=opts)
    reader = ROOT.RNTupleReader.Open("empty_t", str(merged_path))
    assert reader.GetNEntries() == 3
    with pytest.raises(ROOT.RException, match="at least one source"):
        merger.Merge([])


def test_cutflow_report_file_roundtrip_and_asnumpy_objects(tmp_path: Path) -> None:
    assert _encode_cutflow(object(), "x") is None
    assert _decode_cutflow(ROOT.TNamed("n", "plain")) is None

    df = ROOT.RDataFrame(6).Filter("rdfentry_ > 2", "gt2")
    rep = df.Report()
    out = tmp_path / "rep.root"
    f = ROOT.TFile(str(out), "RECREATE")
    f.WriteObject(rep.GetPtr(), "report")
    f.Close()

    f2 = ROOT.TFile(str(out))
    restored = f2.Get("report")
    assert restored["gt2"].GetPass() == 3 and restored["gt2"].GetAll() == 6
    f2.Close()

    arr_cls = ROOT.std.array["unsigned int, 3"]
    assert "array<unsigned int,3>" in str(arr_cls)
    df_arr = ROOT.RDataFrame(3).Define("a", "std::array<unsigned int, 3>({1, 2, 3})")
    npy = df_arr.AsNumpy()
    assert npy["a"].size == 3 and "array<unsigned int,3>" in str(type(npy["a"][0]))

    ROOT.gInterpreter.Declare('TH1F mk_h_parity(int i) { return TH1F("h", "h", 4, 0, 1); }')
    npy_h = ROOT.RDataFrame(3).Define("h", "mk_h_parity(rdfentry_)").AsNumpy()
    assert npy_h["h"].size == 3 and "TH1F" in str(type(npy_h["h"][0]))


def test_internal_rdf_column_selection_and_validation() -> None:
    assert (ColumnNames_t(["a", "b"]).size(), ColumnNames_t("a", "b", "c").size()) == (2, 3)
    CheckTypesAndPars(2, 2)
    with pytest.raises(RuntimeError):
        CheckTypesAndPars(2, 3)

    assert list(SelectColumns(2, ["x", "y"], [])) == ["x", "y"]
    assert list(SelectColumns(2, [], ["a", "b", "c"])) == ["a", "b"]
    with pytest.raises(RuntimeError):
        SelectColumns(2, ["x"], [])
    with pytest.raises(RuntimeError):
        SelectColumns(3, [], ["a"])


def test_internal_rdf_type_deduction_and_unknown_columns() -> None:
    t = ROOT.TTree("t", "t")
    buf = array.array("i", [1, 2])
    cnt = array.array("i", [2])
    t.Branch("cnt", cnt, "cnt/I")
    t.Branch("a", buf, "a[2]/I")
    t.Branch("va", buf, "v[cnt]/I")
    t.Branch("s", buf, "x/I:y/I")
    assert (
        str(ColumnName2ColumnTypeName("cnt", t)),
        str(ColumnName2ColumnTypeName("va.v", t)),
        str(ColumnName2ColumnTypeName("a.a", t)),
        str(ColumnName2ColumnTypeName("a", t, vector2rvec=False)),
    ) == ("Int_t", "ROOT::VecOps::RVec<Int_t>", "ROOT::VecOps::RVec<Int_t>", "Int_t*")
    assert (_leaf_in_branch(None, "x"), _leaf_in_branch(t.GetBranch("s"), "missing")) == (
        None, None,
    )
    with pytest.raises(RuntimeError):
        ColumnName2ColumnTypeName("missing", t)

    class _FakeDS:
        def GetTypeName(self, col: str) -> str:
            return f"ds_{col}"

    assert str(ColumnName2ColumnTypeName("z", None, _FakeDS())) == "ds_z"

    t2 = ROOT.TTree("t2", "t2")
    t2.Branch("k", cnt, "k/I")
    t.AddFriend(t2)
    t2.AddFriend(t)
    lm = ROOT.Detail.RDF.RLoopManager(t, [])
    reg = RColumnRegister(lm)
    reg.AddAlias("al", "a")
    cols = lm.GetDataSource().GetColumnNames()
    assert list(FindUnknownColumns(["a", "al", "s.x", "k", "nope"], reg, cols)) == ["nope"]
    assert (TypeName2TypeID("float").name(), ROOT.Internal.RDF.TypeName2TypeID("float").name()) == (
        "f", "f",
    )


def test_cluster_boundary_helpers_handle_trees_and_ntuples(tmp_path: Path) -> None:
    p = tmp_path / "cl_df.root"
    opts = ROOT.RDF.RSnapshotOptions()
    opts.fAutoFlush = 20
    ROOT.RDataFrame(40).Define("i", "rdfentry_").Snapshot("t", str(p), ["i"], opts)
    bounds = GetDatasetGlobalClusterBoundaries(ROOT.RDataFrame("t", str(p)))
    assert (bounds.size(), bounds.empty(), bounds.front().first, bounds.back().second) == (
        2, False, 0, 40,
    )

    p_nt = tmp_path / "cl_nt.root"
    nt_opts = ROOT.RDF.RSnapshotOptions()
    nt_opts.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    ROOT.RDataFrame(10).Define("i", "rdfentry_").Snapshot("nt", str(p_nt), ["i"], nt_opts)
    b_nt = GetDatasetGlobalClusterBoundaries(ROOT.RDF.FromRNTuple("nt", str(p_nt)))
    assert b_nt.size() >= 1 and b_nt.back().second == 10


def test_cluster_boundary_helpers_handle_edge_sources() -> None:
    assert (_tree_cluster_ranges([]), _tree_cluster_ranges([1, 2, 3])) == ([], [(0, 3)])
    assert (_source_basket_starts(object()), _source_cluster_ranges([1, 2, 3])) == ([], [(0, 3)])

    class _FakeCluster:
        first_entry = 0

    class _FakeNT:
        clusters = (_FakeCluster(),)

        def __len__(self) -> int:
            return 5

    class _WrapNT:
        _ntuple = _FakeNT()

    class _WrapMany:
        _sources = (_WrapNT(), ())

    assert _source_cluster_ranges(_WrapMany()) == [(0, 5)]
    assert _chain_like_ranges([[1, 2], [3]]) == [(0, 2), (2, 3)]
    assert _ClusterRanges([Pair(0, 1)]).size() == 1
    assert not hasattr(ROOT.Detail.RDF, "NoSuchDetailSymbol")
    assert not hasattr(ROOT.Internal.RDF, "NoSuchInternalSymbol")

    from xrdroot.pyroot.rdf.entrywise import _column

    packed = _column([ROOT.std.vector["int"]([1, 2]), ROOT.std.vector["int"]([3])])
    assert [row.tolist() for row in packed] == [[1, 2], [3]]
