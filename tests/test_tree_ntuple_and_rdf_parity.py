"""Tests for TTree/TChain indexing, MakeClass/MakeProxy, RNTuple depth, and RDF utilities."""

from __future__ import annotations

import array
from pathlib import Path
from typing import Any

import numpy as np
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
from xrdroot.pyroot.trees.selector import (
    TBranchProxy,
    _branch_proxies,
    _flat_leaves,
    _friend_proxies,
    _proxies,
    _proxy_type,
    _whole_proxy,
)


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
    assert chain.BuildIndex("k") == 1  # a chain answers a flag, not a count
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
    f_decls, f_reads = _friend_proxies(tree)
    assert (
        any("Int_t x" in decl for decl, _ in members),
        left,
        any("struct _Friend_fr" in decl for decl in f_decls),
        ("fr.y", "fr.y") in f_reads,
    ) == (True, [], True, True)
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


def test_rdf_move_result_ptr_trivial_ds_and_from_numpy_refcount() -> None:
    import gc
    import sys

    res = ROOT.RDataFrame(2).Count()
    moved = ROOT.std.move(res)
    assert res == None and res.GetPtr() is None and not res.IsReady() and not bool(res)  # noqa: E711
    assert int(moved.GetValue()) == 2
    assert ROOT.std.move(42) == 42

    tds = ROOT.RDF.RTrivialDS(4, skipEvenEntries=True)
    assert list(ROOT.RDataFrame(tds).AsNumpy(["col0"])["col0"]) == [1, 3]
    assert list(ROOT.RDF.MakeTrivialDataFrame(3).AsNumpy(["col0"])["col0"]) == [0, 1, 2]

    arr = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    gc.collect()
    ref_before = sys.getrefcount(arr)
    df = ROOT.RDF.FromNumpy({"x": arr, "s": np.array(["a", "b", "c"])})
    mean = df.Mean("x")
    gc.collect()
    assert sys.getrefcount(arr) == ref_before + 1
    del df
    assert mean.GetValue() == 2.0
    del mean
    gc.collect()
    assert sys.getrefcount(arr) == ref_before


def test_rdf_lambda_return_type_inference() -> None:
    from xrdroot.pyroot.rdf.entrywise import _inferred_return_type, _literal_cxx_type

    assert (_literal_cxx_type(True), _literal_cxx_type(1), _literal_cxx_type(1.5)) == (
        "bool", "int", "double",
    )
    assert (_literal_cxx_type("a"), _literal_cxx_type(object())) == ("std::string", None)

    def _ret_int() -> int:
        return 7

    def _ret_char() -> int:
        return ord("c")

    def _ret_none(v: int) -> int:
        return v + 1

    assert (_inferred_return_type(_ret_int), _inferred_return_type(_ret_char)) == ("int", "char")
    assert _inferred_return_type(_ret_none) is None

    def _macro_dps(_slot: int, _info: Any) -> int:
        return 42

    def _macro_dps_none(_slot: int, info: Any) -> Any:
        return info.AsString()

    def _macro_redef() -> int:
        return ord("z")

    def _macro_redef_none() -> int:
        return int("1")

    for fn in (_macro_dps, _macro_dps_none, _macro_redef, _macro_redef_none):
        fn.__module__ = "__cint__"
    df_m = (
        ROOT.RDataFrame(1)
        .DefinePerSample("a", _macro_dps)
        .DefinePerSample("b", _macro_dps_none)
        .Define("c", _macro_redef)
        .Redefine("c", _macro_redef_none)
    )
    assert (df_m.GetColumnType("a"), df_m.GetColumnType("c")) == ("int", "std::string")


def test_a_frame_goes_through_the_entries_its_trees_list_names(tmp_path: Path) -> None:
    p1, p2 = tmp_path / "el1.root", tmp_path / "el2.root"
    _write_simple_tree(p1, "t", "e", [0, 1, 2, 3])
    _write_simple_tree(p2, "t", "e", [10, 11, 12, 13])

    f1 = ROOT.TFile(str(p1))
    t1 = f1.Get("t")
    el_single = ROOT.TEntryList("e1", "e1")
    t1.SetEntryList(el_single)
    el_single.Enter(0)
    el_single.Enter(3)
    assert sorted(ROOT.RDataFrame(t1).Take["int"]("e").GetValue()) == [0, 3]
    f1.Close()

    el1 = ROOT.TEntryList("e1", "e1", "t", str(p1))
    el1.Enter(1)
    el2 = ROOT.TEntryList("e2", "e2", "t", str(p2))
    el2.Enter(2)
    el_chain = ROOT.TEntryList()
    el_chain.Add(el1)
    el_chain.Add(el2)
    ch = ROOT.TChain("t")
    ch.Add(str(p1))
    ch.Add(str(p2))
    ch.SetEntryList(el_chain)
    assert sorted(ROOT.RDataFrame(ch).Take["int"]("e").GetValue()) == [1, 12]

    el_none = ROOT.TEntryList()
    el_none.AddSubList(ROOT.TEntryList("other", "other", "other", str(p1)))
    ch.SetEntryList(el_none)
    assert ch.GetEntryNumber(0) == -1
    assert list(ROOT.RDataFrame(ch).Take["int"]("e").GetValue()) == []
    el_none.AddSubList(el_other := ROOT.TEntryList("other", "other", "other", str(p2)))
    el_other.Enter(1)
    ch.SetEntryList(el_none)
    assert ch.GetEntryList() is None and ch.GetEntryNumber(0) == 0


def test_rntuple_nested_vector_field_memory_estimate_and_commit_dataset(tmp_path: Path) -> None:
    from xrdroot.pyroot.ntuple.fields import FieldType, field_type
    from xrdroot.pyroot.ntuple.model import _column_count

    rec_ft = FieldType("Rec", None, False, members=(("a", field_type("int")),))
    assert _column_count(rec_ft) == 1
    model = ROOT.RNTupleModel.CreateBare()
    model.MakeField["int"]("i")
    model.MakeField["std::vector<std::vector<float>>"]("vv")
    model.MakeField["std::string"]("s")
    model.MakeField["std::array<float, 2>"]("ar")
    copied = ROOT.RField["float"](ROOT.RField["float"]("pt", description="pT"))
    assert (copied.GetFieldName(), copied.GetDescription()) == ("pt", "pT")

    opts = ROOT.RNTupleWriteOptions()
    opts.SetInitialUnzippedPageSize(16)
    opts.SetMaxUnzippedPageSize(100)
    opts.SetApproxZippedClusterSize(1000)
    assert (opts.GetInitialUnzippedPageSize(), opts.GetPageBufferBudget()) == (16, 0)
    assert model.EstimateWriteMemoryUsage(opts) == 7 * 100 + 7 * 16 + 3 * 1000
    opts.SetPageBufferBudget(500)
    opts.SetUseImplicitMT(ROOT.RNTupleWriteOptions.EImplicitMT.kOff)
    assert model.EstimateWriteMemoryUsage(opts) == 500 + 7 * 16 + 1000
    opts.SetUseBufferedWrite(False)
    assert model.EstimateWriteMemoryUsage(opts) == 500

    p = tmp_path / "commit_ds.root"
    m2 = ROOT.RNTupleModel.Create()
    ptr = m2.MakeField["float"]("x")
    writer = ROOT.RNTupleWriter.Recreate(m2, "nt", str(p))
    ptr.value = 2.5
    writer.Fill()
    writer.CommitDataset()
    assert ROOT.RNTupleReader.Open("nt", str(p)).GetNEntries() == 1


def test_selector_get_selector_abort_and_interpreted_tformula(tmp_path: Path) -> None:
    from xrdroot.pycxx.runtime.namespace import DECLARED
    from xrdroot.pyroot.trees.copying import _subset_columns
    from xrdroot.pyroot.trees.leaflist import parse as parse_leaflist

    class _FakeBacking:
        def readable(self) -> list[str]:
            return ["a[4]", "a", "bad.col"]

        def __getitem__(self, label: str) -> object:
            return object()

    assert _subset_columns(_FakeBacking()) == {"a[4]": "a"}
    assert [leaf.name for leaf in parse_leaflist("X/F:Y/F:3A")] == ["X", "Y", "3A"]

    p1, p2 = tmp_path / "ab1.root", tmp_path / "ab2.root"
    _write_simple_tree(p1, "T1", "x", [1, 2, 3])
    _write_simple_tree(p2, "T2", "x", [4, 5, 6])
    ch = ROOT.TChain("T")
    ch.Add(f"{p1}/T1")
    ch.Add(f"{p2}/T2")

    class _AbortSel(ROOT.TSelector):
        def __init__(self) -> None:
            super().__init__()
            self.label = ROOT.TString("init")
            self.seen: list[tuple[int, int]] = []

        def Version(self) -> int:
            return 2

        def Process(self, entry: int) -> bool:
            tn = self.fTree.GetTreeNumber()
            self.seen.append((tn, entry))
            if tn == 0 and entry == 0:
                self.Abort("skip T1", ROOT.TSelector.kAbortFile)
            elif tn == 1 and entry == 1:
                self.Abort("stop all", ROOT.TSelector.kAbortProcess)
            return True

    sel = _AbortSel()
    sel.label = "assigned"
    assert type(sel.label) is str and sel.label == "assigned"  # Python's own attribute
    sel.SetStatus(7)
    assert sel.GetStatus() == 7
    sel.Abort("noop", ROOT.TSelector.kContinue)
    # ROOT's loop steps on once more past a file it leaves, so the next one's first is missed
    assert ch.Process(sel) == -1 and sel.seen == [(0, 0), (1, 1)]

    macro = tmp_path / "MyQuickSel.C"
    macro.write_text(
        "#include <TSelector.h>\n"
        "class MyQuickSel : public TSelector {\n"
        "public:\n"
        "  int n = 0;\n"
        "  MyQuickSel(TTree* = 0) {}\n"
        "  Int_t Version() const override { return 2; }\n"
        "  Bool_t Process(Long64_t) override { n++; return true; }\n"
        "};\n",
        encoding="utf-8",
    )
    loaded = ROOT.TSelector.GetSelector(f"{macro}+O")
    assert ch.Process(loaded, "", 2, 0) == 0 and loaded.n == 2

    class _OldSel(ROOT.TSelector):
        """Of no version, so ROOT asks it ``ProcessCut`` and not ``Process``."""

        seen = 0

        def Process(self, entry: int) -> bool:
            self.seen += 1
            return True

    old = _OldSel()
    old.SetStatus(7)
    assert ch.Process(old, "", 2, 0) == 7 and old.seen == 0

    class _Cls:
        @staticmethod
        def calc(a: float, b: float) -> float:
            return a * b

    DECLARED["__test_free_fn"] = lambda a, b, c: a + b + c
    DECLARED["__test_cls"] = _Cls
    try:
        f1 = ROOT.TFormula("fi1", "__test_free_fn(x, y, z)")
        f2 = ROOT.TFormula("fi2", "__test_cls::calc(x, y)")
        assert f1.Eval(3, 4.5, -10) == -2.5 and f2.Eval(3, 5) == 15.0
        with pytest.raises(ValueError, match="not a function"):
            ROOT.TFormula("fbad", "nonexistent_fn_xyz(x)")
    finally:
        DECLARED.pop("__test_free_fn", None)
        DECLARED.pop("__test_cls", None)


def test_tchain_url_and_tree_spec_splitting() -> None:
    from xrdroot.pyroot.trees.chain import _normalise_remote, _split

    assert _normalise_remote("://") == "://"
    assert _normalise_remote("root://h//a//b.root") == "root://h//a/b.root"
    assert _normalise_remote("root://h/a//b.root") == "root://h/a/b.root"
    assert _split("a.root?#tr", "def") == ("a.root", "tr")
    assert _split("root://h//a//f.root?q=1&#tr", "def") == ("root://h//a/f.root?q=1&", "tr")
    assert _split("root://h//f.root//sub/tr", "def") == ("root://h//f.root", "sub/tr")
    assert _split("local.root/sub/tr", "def") == ("local.root", "sub/tr")
    assert _split("root://h//f.root", "def") == ("root://h//f.root", "def")


def test_tchain_globbing_expand_glob_and_plugin_manager(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "dir.root").mkdir()
    p1 = sub / "f1.root"
    ROOT.RDataFrame(2).Define("x", "1").Snapshot("t", str(p1))

    ch = ROOT.TChain("t")
    assert bool(ch.GetListOfFiles()) is True
    assert ch.GetListOfFiles().GetEntries() == 0
    assert ch.Add(str(tmp_path / "missing_dir" / "*.root")) == 0
    assert ch.Add("root://host//dir/*.root") == 1
    assert ch.Add(str(sub / "*.root")) == 1
    monkeypatch.chdir(sub)
    ch2 = ROOT.TChain("t")
    assert ch2.Add("*.root") == 1
    assert str(p1.resolve()) in ch2.GetListOfFiles()[0].GetTitle()
    assert ROOT.Internal.TreeUtils.ExpandGlob(str(sub / "*.root")) == [str(p1)]
    with pytest.raises(RuntimeError, match="could not open directory"):
        ROOT.Internal.TreeUtils.ExpandGlob(str(tmp_path / "no_such_dir" / "*.root"))


def test_plugin_manager_and_tclass_empty_lookups() -> None:
    pm = ROOT.gROOT.GetPluginManager()
    assert pm is ROOT.gROOT.GetPluginManager()
    handler = pm.FindHandler("TFile", "root://")
    assert handler is not None
    assert handler.GetClass() == ""
    assert ROOT.TClass.GetClass("") is None
    assert ROOT.TClass.GetClass(None) is None
    assert ROOT.TClass.GetClass("TTree") is not None
    assert not hasattr(ROOT.Internal, "NoSuchInternalAttr")


def test_tchain_subtree_friend_set_branch_address(tmp_path: Path) -> None:
    p1, p2 = tmp_path / "main.root", tmp_path / "fr.root"
    ROOT.RDataFrame(2).Define("a", "rdfentry_ + 1").Snapshot("t", str(p1))
    ROOT.RDataFrame(2).Define("b", "rdfentry_ + 10").Snapshot("t", str(p2))

    ch = ROOT.TChain("t")
    ch.Add(str(p1))
    ch.LoadTree(0)
    sub = ch.GetTree()
    f2 = ROOT.TFile(str(p2))
    sub.AddFriend(f2.Get("t"), "fr")
    va = array.array("Q", [0])
    vb = array.array("Q", [0])
    results = (
        ch.GetTree() is sub,
        ch.SetBranchAddress("a", va),
        ch.SetBranchAddress("b", vb),
        ch.SetBranchAddress("no_such_branch", va) < 0,
    )
    ch.GetEntry(1)
    assert (results, va[0], vb[0]) == ((True, 0, 0, True), 2, 11)
    f2.Close()


def test_ttree_player_scan_redirect_and_ifstream_rdbuf(tmp_path: Path) -> None:
    p1 = tmp_path / "scan_main.root"
    ROOT.RDataFrame(2).Define("a", "rdfentry_ + 1").Snapshot("t", str(p1))
    ch = ROOT.TChain("t")
    ch.Add(str(p1))
    player = ch.GetPlayer()
    out_txt = tmp_path / "scan.txt"
    player.SetScanRedirect(True)
    player.SetScanFileName(str(out_txt))
    state = (player is ch.GetPlayer(), player.GetScanRedirect(), player.GetScanFileName())
    n_redir = ch.Scan("a")
    player.SetScanRedirect(False)
    n_plain = ch.Scan("a")
    text = out_txt.read_text(encoding="utf-8")
    stream = ROOT.std.ifstream(str(out_txt))
    assert (state, n_redir, n_plain, "==>" not in text, "2" in text) == (
        (True, True, str(out_txt)), 2, 2, True, True,
    )
    assert (stream.rdbuf(), stream.rdbuf()) == (text, "")


def test_rdf_slot_stack_loop_manager_and_std_set_insert(monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    s = ROOT.std.set["int"]()
    r1 = s.insert(7)
    r2 = s.insert(7)
    assert (r1.second, r2.second, len(s)) == (True, False, 1)

    stack = ROOT.Internal.RSlotStack(1)
    raii = ROOT.Internal.RSlotStackRAII(stack)
    assert raii.fSlot == 0
    got: list[int] = []

    def _waiter() -> None:
        got.append(stack.GetSlot())

    th = threading.Thread(target=_waiter)
    th.start()
    raii._destruct()
    raii._destruct()
    th.join(timeout=2.0)
    assert got == [0]
    stack.ReturnSlot(0)
    with pytest.raises(RuntimeError, match="full RSlotStack"):
        stack.ReturnSlot(0)

    lm_empty = ROOT.Detail.RDF.RLoopManager()
    assert lm_empty.GetLoopManagerUnchecked() is lm_empty
    with pytest.raises(RuntimeError, match="invalid event loop"):
        lm_empty.Run()

    t = ROOT.TTree("t", "t")
    lm = ROOT.Detail.RDF.RLoopManager(t)
    lm.ToJitExec("int __w3_ok = 1;")
    lm.Run()
    lm.ToJitExec("this is not valid c++ @@@")
    with pytest.raises(RuntimeError, match="Failed to JIT code"):
        lm.Run()

    from xrdroot.pyroot.core import troot

    monkeypatch.setattr(troot, "_translator", lambda _name: None)
    lm.ToJitExec("ignored")
    lm.Run()


def test_rdf_friends_snapshot_chain_and_persisted_ffriends(tmp_path: Path) -> None:
    p1, p2, p3 = tmp_path / "f1.root", tmp_path / "f2.root", tmp_path / "f3.root"
    ROOT.RDataFrame(2).Define("x", "1").Snapshot("t", str(p1))
    ROOT.RDataFrame(2).Define("y", "2").Define("z", "3").Snapshot("t2", str(p2))
    ROOT.RDataFrame(2).Define("z", "4").Snapshot("t3", str(p3))

    # Friend chain bare unique column, colliding main column, and ambiguous bare column
    c1, c2, c3, c4 = ROOT.TChain("t"), ROOT.TChain("t2"), ROOT.TChain("t3"), ROOT.TChain("t")
    c1.Add(str(p1))
    c2.Add(str(p2))
    c3.Add(str(p3))
    c4.Add(str(p1))
    c1.AddFriend(c2)
    c1.AddFriend(c3)
    c1.AddFriend(c4, "dup")
    df_c = ROOT.RDataFrame(c1)
    assert int(df_c.Max("x").GetValue()) == 1
    assert int(df_c.Max("y").GetValue()) == 2
    # A bare name two friends have is the first one's, as ROOT 6.40.04 reads it.
    assert (df_c.Max("t2.z").GetValue(), df_c.Max("z").GetValue()) == (3, 3)

    # Snapshot with friends (unique column + colliding column renamed alias_col)
    f1, f2, f1b = ROOT.TFile(str(p1)), ROOT.TFile(str(p2)), ROOT.TFile(str(p1))
    t1 = f1.Get("t")
    t1.AddFriend(f2.Get("t2"), "t2")
    t1.AddFriend(f1b.Get("t"), "dup")
    out_snap = tmp_path / "snap.root"
    snapped = ROOT.RDataFrame(t1).Snapshot("t", str(out_snap))
    assert sorted(snapped.GetColumnNames()) == ["dup_x", "x", "y", "z"]
    f1.Close()
    f2.Close()
    f1b.Close()

    # Persisted fFriends: 0-branch tree with same-file + external-file friends, plus empty tree
    p_auto = tmp_path / "auto_friends.root"
    fa = ROOT.TFile(str(p_auto), "RECREATE")
    t_empty = ROOT.TTree("empty", "empty")
    assert t_empty.Write() > 0  # as ROOT 6.40.04 writes one, key and all
    ta = ROOT.TTree("t1", "t1")
    tb = ROOT.TTree("t2", "t2")
    val = array.array("i", [42])
    tb.Branch("x", val, "x/I")
    ta.Fill()
    ta.Fill()
    tb.Fill()
    tb.Fill()
    ta.AddFriend(tb)
    ta.AddFriend("ext=t2", str(p2))
    ta.Write()
    tb.Write()
    fa.Close()

    assert int(ROOT.RDataFrame("t1", str(p_auto)).Max("t2.x").GetValue()) == 42
    assert int(ROOT.RDataFrame("t1", str(p_auto)).Max("ext.y").GetValue()) == 2
    from xrdroot.chain import Chain

    ch_raw = Chain("t1", [str(p_auto)])
    assert "t2.x" in ch_raw and 123 not in ch_raw and "missing" not in ch_raw
    assert ch_raw.friends and ch_raw["t2.x"].array().tolist() == [42, 42]
    with pytest.raises(KeyError):
        _ = ch_raw["missing"]
    ch_raw.close()


def test_a_chain_keeps_the_first_files_type_and_refuses_the_entry_it_cannot_give(
    tmp_path: Path,
) -> None:
    """A column the second file does not have keeps the first file's type, as
    ``TChain::GetLeaf`` answers it, and the read of an entry the second file holds is what
    refuses."""
    p1, p_nob = tmp_path / "f1.root", tmp_path / "no_branch.root"
    ROOT.RDataFrame(2).Define("x", "1").Snapshot("t", str(p1))
    ROOT.RDataFrame(1).Define("other", "1").Snapshot("t", str(p_nob))
    from xrdroot.chain import Chain

    ch_miss = Chain("t", [str(p1), str(p_nob)])
    assert ch_miss["x"].typename == "int32"
    with pytest.raises(KeyError):
        _ = ch_miss["x"].array(0, 3)
    ch_miss.close()


def test_tfile_options_uuid_recursive_mkdir_and_decode_name_cycle(tmp_path: Path) -> None:
    p = tmp_path / "opts.root"
    ROOT.gEnv.SetValue("TFile.v630forwardCompatibility", 1)
    try:
        fw = ROOT.TFile(str(p), "RECREATE")
        c_dir = fw.mkdir("a/b/c", "leaf title")
        titles = (
            c_dir.GetTitle(),
            c_dir.GetMotherDir().GetTitle(),
            c_dir.GetMotherDir().GetMotherDir().GetTitle(),
        )
        u1 = fw.GetUUID()
        uuid_ok = (u1 is fw.GetUUID(), u1.AsString()[14] == "4")
        bit_ok = fw.TestBit(ROOT.TFile.k630forwardCompatibility)
        fw.Close()
    finally:
        ROOT.gEnv.SetValue("TFile.v630forwardCompatibility", 0)

    fr = ROOT.TFile.Open(str(p), "READ_WITHOUT_GLOBALREGISTRATION")
    not_listed = ROOT.gROOT.GetListOfFiles().FindObject(str(p)) is None
    fr.Close()
    assert (titles, uuid_ok, bit_ok, not_listed) == (
        ("leaf title", "b", "a"), (True, True), True, True,
    )

    from pycxx.std.cells import Cell

    buf = bytearray(8)
    cyc = Cell(0)
    ROOT.TDirectory.DecodeNameCycle("obj;32000", buf, cyc, 8)
    c1 = cyc.value
    ROOT.TDirectory.DecodeNameCycle("obj;33000", buf, cyc, 0)
    c2 = cyc.value
    small = bytearray(2)
    ROOT.TDirectory.DecodeNameCycle("abcd;bad", small, cyc, 3)
    c3 = cyc.value
    ROOT.TDirectory.DecodeNameCycle("plain", object(), object())
    assert (c1, c2, c3, bytes(small)) == (32000, 0, 0, b"ab")


def test_directory_get_object_checks_requested_pointer_class(tmp_path: Path) -> None:
    from pycxx.std.cells import Cell

    p = tmp_path / "getobj.root"
    f = ROOT.TFile.Open(str(p), "RECREATE")
    sub = f.mkdir("a").mkdir("b")
    sub.cd()
    ROOT.TNamed("a", "payload").Write()
    f.Close()

    fr = ROOT.TFile.Open(str(p))
    wrong = Cell(None, ctype="TDirectory*")
    right = Cell(None, ctype="TNamed*")
    voidp = Cell(None, ctype="void*")
    unknown = Cell(None, ctype="NoSuchClassXYZ*")
    fr.GetObject("a/b/a", wrong)
    fr.GetObject("a/b/a", right)
    fr.GetObject("a/b/a", voidp)
    fr.GetObject("a/b/a", unknown)
    got = (
        wrong.value is None, right.value.GetTitle(),
        voidp.value is not None, unknown.value is not None,
    )
    assert got == (True, "payload", True, True)
    fr.Close()


def test_tmemfile_external_live_buffer_zero_copy_and_copy_to_itemref() -> None:
    from pycxx.std.cells import ItemRef

    from xrdroot.pyroot.core.files import _external_bytes, _unwrap_external

    def _make_buf(title: str) -> Any:
        mf = ROOT.TMemFile("m.root", "RECREATE", "", 0)
        mf.WriteTObject(ROOT.TNamed("name", title))
        mf.Write()
        vec = ROOT.std.vector["char"](mf.GetSize())
        mf.CopyTo(ItemRef(vec, 0), len(vec))
        mf.Close()
        return vec

    class _Shared:
        def __init__(self, target: Any) -> None:
            self._t = target

        def get(self) -> Any:
            return self._t

    v1 = _make_buf("first title!")
    v2 = _make_buf("other title!")
    ro = ROOT.TMemFile("ro.root", _Shared(v1))
    t1 = ro.Get("name").GetTitle()
    for i, b in enumerate(_external_bytes(v2)):
        v1[i] = b - 256 if b > 127 else b
    t2 = ro.Get("name").GetTitle()
    wret = ro.WriteTObject(ROOT.TNamed("x", "y"))

    raw_bytes = _external_bytes(v2)
    ro_b = ROOT.TMemFile("rob.root", raw_bytes)
    t3 = ro_b.Get("name").GetTitle()

    view_str = ROOT.TMemFile.ZeroCopyView_t("Hello!", 7)
    raw = ROOT.TMemFile("raw.bin?filetype=raw", view_str)
    out = ROOT.std.vector["char"](raw.GetSize())
    copied = raw.CopyTo(ItemRef(out, 0))
    view_b = ROOT.TMemFile.ZeroCopyView_t(b"abc", 3)
    raw_b = ROOT.TMemFile("b.bin?filetype=raw", view_b)
    ba = bytearray(4)
    nb = raw_b.CopyTo(ba, 2)
    raw_get = raw.Get("none")
    for mf in (ro, ro_b, raw, raw_b):
        mf.Close()
    assert (t1, t2, t3, wret, copied, raw.fBlockList.fBuffer, nb, bytes(ba[:2]), raw_get) == (
        "first title!", "other title!", "other title!", 0, 7, "Hello!", 2, b"ab", None,
    )
    assert (_unwrap_external(123), _external_bytes(b"abcd", 2), _external_bytes([65, 66], 1)) == (
        (None, None, None), b"ab", b"A",
    )
    bad = ROOT.TMemFile("bad.root", 123)
    assert bad.IsZombie()


def test_tchain_deferred_friend_address_empty_notify_and_collection_notify(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    p_main, p_fr, p_empty = tmp_path / "m.root", tmp_path / "f.root", tmp_path / "e.root"
    ROOT.RDataFrame(2).Define("m", "rdfentry_ + 1").Snapshot("tm", str(p_main))
    ROOT.RDataFrame(2).Define("f", "rdfentry_ + 10").Snapshot("tf", str(p_fr))
    fe = ROOT.TFile(str(p_empty), "RECREATE")
    te = ROOT.TTree("tm", "tm")
    dummy = array.array("q", [0])
    te.Branch("m", dummy, "m/L")
    te.Write()
    fe.Close()

    # Empty friend TChain deferred SetBranchAddress + late Add + Scan
    fm = ROOT.TFile(str(p_main))
    tm = fm.Get("tm")
    fc = ROOT.TChain("tf")
    tm.AddFriend(fc)
    vm, vf, vmiss = array.array("Q", [0]), array.array("Q", [0]), array.array("Q", [0])
    rets = (
        tm.SetBranchAddress("m", vm),
        tm.SetBranchAddress("f", vf),
        tm.SetBranchAddress("nope", vmiss),
    )
    fc.Add(str(p_fr))
    tm.GetEntry(1)
    scanned = tm.Scan("m:f")
    fm.Close()
    assert (rets, vm[0], vf[0], scanned) == ((0, 5, 5), 2, 11, 2)

    # TChain::SetBranchAddress error uses TChain class name + TTree/TChain Notify & TList.Add(None)
    seen: list[int] = []

    class _Notified:
        def Notify(self) -> bool:
            seen.append(ch.GetTree().GetEntries())
            return True

    ch = ROOT.TChain("tm")
    ch.Add(str(p_empty))
    ch.Add(str(p_main))
    ch.Add(str(p_empty))
    capsys.readouterr()
    miss_ret = ch.SetBranchAddress("wrong", vm)
    err_text = capsys.readouterr().err
    ch.SetNotify(_Notified())
    ch.LoadTree(-1)
    for e in range(3):
        ch.LoadTree(e)
    ch_plain = ROOT.TChain("tm")
    ch_plain.Add(str(p_empty))
    ch_plain.LoadTree(0)
    ch_jump = ROOT.TChain("tm")
    ch_jump.Add(str(p_main))
    ch_jump.Add(str(p_main))
    ch_jump.SetNotify(_Notified())
    ch_jump.LoadTree(2)
    assert (miss_ret < 0, "Error in <TChain::SetBranchAddress>" in err_text, seen[:3]) == (
        True, True, [0, 2, 0],
    )

    tl, arr = ROOT.TList(), ROOT.TObjArray()
    fired: list[int] = []

    class _N:
        def __init__(self, k: int) -> None:
            self.k = k

        def Notify(self) -> bool:
            fired.append(self.k)
            return True

    tl.Add(_N(1))
    tl.Add(None)
    tl.Add(object())
    arr.Add(_N(2))
    t0 = ROOT.TTree("t0", "t0")
    t0.LoadTree(0)
    t0.SetNotify(tl)
    t0.LoadTree(0)
    t0.SetNotify(arr)
    t0.LoadTree(0)
    assert fired == [1, 2]


def _int_tree(name: str, col: str, count: int, offset: int = 0) -> Any:
    import array

    tree = ROOT.TTree(name, name)
    buf = array.array("i", [0])
    tree.Branch(col, buf, f"{col}/I")
    for i in range(count):
        buf[0] = i + offset
        tree.Fill()
    return tree


def test_circular_and_transitive_friends_lookup_status_and_index(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b, c = _int_tree("a", "va", 2), _int_tree("b", "vb", 2, 10), _int_tree("c", "vc", 2, 20)
    a.GetListOfFriends().ls()
    b.AddFriend(c, "fc")
    a.AddFriend(b, "fb")
    b.AddFriend(a, "fa")
    a.AddFriend(a, "self_a")
    a.GetListOfFriends().ls()
    a.GetEntry(1)
    assert (a.FindBranch("fb.vb") is not None, a.FindBranch("missing_xyz")) == (True, None)
    assert (a.GetLeaf("fb.vb") is not None, a.GetLeaf("missing_xyz")) == (True, None)
    a.SetBranchStatus("fb.vb", 0)
    a.SetBranchStatus("va", 1)

    short, tall = _int_tree("short", "vs", 2), _int_tree("tall", "vt", 4, 30)
    short.AddFriend(tall, "ft")
    tall.AddFriend(short, "fs")
    assert (short.LoadTree(3), short.LoadTree(9)) == (3, -2)
    extra = _int_tree("extra", "ve", 5)
    extra.AddFriend(short, "fshort")

    a.BuildIndex("va", "0")
    b.BuildIndex("vb", "0")
    a.LoadTree(1)
    assert (
        a.GetTreeIndex().GetEntryNumberFriend(a),
        b.GetTreeIndex().GetEntryNumberFriend(a),
    ) == (1, 1)
    a.Scan("a.va:fb.vb:fc.vc", "", "", 2)
    capsys.readouterr()


def test_zombie_friends_chain_status_memory_lookup_and_unnamed_aliases(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    p1 = tmp_path / "f1.root"
    ROOT.RDataFrame(2).Define("x", "int(rdfentry_)").Snapshot("t1", str(p1))

    a, tall = _int_tree("a2", "va", 2), _int_tree("tall2", "vt", 4)
    z = a.AddFriend("no_tree", str(tmp_path / "does_not_exist.root"))
    assert (z.IsZombie(), z.GetTree(), z.GetName()) == (True, None, "no_tree")
    assert "does_not_exist.root" in z.GetTitle()

    ch_empty = ROOT.TChain()
    ch_empty.AddFriend(tall, "ft")
    ch_empty.SetBranchStatus("ft.vt", 1)
    assert (ch_empty.GetReadCache(), ch_empty.LoadTree(2), ch_empty.LoadTree(9)) == (None, 2, -2)
    ch_empty.GetStatus().Clear()
    ch_empty.GetStatus().Delete()

    ch_named = ROOT.TChain("named_chain")
    ch_named.Add(str(p1) + "/t1")
    ch_main = ROOT.TChain("main_chain")
    ch_main.Add(str(p1) + "/t1")
    assert ch_main.AddFriend("named_chain") is ch_named
    mem = ROOT.TMemFile("mem_lookup.root", "RECREATE")
    b_mem = _int_tree("b_mem", "vb", 2)
    assert ch_main.AddFriend("b_mem") is b_mem
    mem.Close()
    assert ch_main.AddFriend("no_such_mem_tree", "").IsZombie()
    f_open = ROOT.TFile.Open(str(p1), "READ")
    assert ch_main.AddFriend("t1", f_open) is not None
    f_open.Close()

    unnamed = _int_tree("", "u", 1)
    assert unnamed._selection_aliases() is None
    capsys.readouterr()


def test_aclic_load_warns_when_script_was_already_loaded_interpreted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from xrdroot.pycint import execute

    fresh = tmp_path / "aclic_fresh_demo.C"
    fresh.write_text("int aclic_fresh_demo_fn() { return 3; }\n", encoding="utf-8")
    execute.load(f"{fresh}+")
    assert "already been loaded" not in capsys.readouterr().err
    macro = tmp_path / "aclic_warn_demo.C"
    macro.write_text("int aclic_warn_demo_fn() { return 7; }\n", encoding="utf-8")
    execute.load(str(macro))
    capsys.readouterr()
    execute.load(f"{macro}+")
    assert "script has already been loaded in interpreted mode" in capsys.readouterr().err


def test_doxygen_block_transient_force_write_info_and_branch_element_offsets(
    tmp_path: Path,
) -> None:
    from xrdroot.pycint import execute
    from xrdroot.pyroot.trees.branches import TBranchElement
    from xrdroot.pyroot.trees.core import BranchInfo

    hdr = tmp_path / "doxy_hdr.h"
    hdr.write_text(
        "class DoxyBlk {\npublic:\n  Int_t a; /*!<! tr1 */\n  Int_t b; /**<! tr2 */\n};\n",
        encoding="utf-8",
    )
    main_c = tmp_path / "run_doxy.C"
    main_c.write_text('#include "doxy_hdr.h"\nint run_doxy() { return 0; }\n', encoding="utf-8")
    assert execute.run_program([main_c]) == 0
    cls = ROOT.TClass.GetClass("DoxyBlk")
    members = {m.GetName(): m.IsPersistent() for m in cls.GetListOfDataMembers()}
    assert members == {"a": False, "b": False}

    out_path = tmp_path / "comp_info.root"
    f = ROOT.TFile.Open(str(out_path), "RECREATE")
    f.SetCompressionAlgorithm(4)
    assert f.GetCompressionAlgorithm() == 4
    sinfo = cls.GetStreamerInfo()
    sinfo.ForceWriteInfo(f)
    sinfo.ForceWriteInfo(None)
    t = ROOT.TTree("t", "t")
    val = array.array("i", [42])
    t.Branch("x", val, "x/I")
    t.Fill()
    leaf = t.GetLeaf("x")
    assert leaf.GetLenType() == 4
    be_top = TBranchElement(t, BranchInfo("top", "top", "TBranchElement", [], 1, 0, 0, 1, 32000, 1))
    be_sub = TBranchElement(t, BranchInfo("a.b", "a.b", "TBranchElement", [], 1, 0, 0, 1, 32000, 1))
    assert (be_top.GetEvent(0) >= 0, be_top.GetBranchOffset(), be_sub.GetBranchOffset()) == (
        True, [], [],
    )
    f.Write()
    f.Close()


def test_ttreecache_on_written_tree_and_ntuple_clone_fill(tmp_path: Path) -> None:
    p = tmp_path / "cache_nt.root"
    f = ROOT.TFile.Open(str(p), "RECREATE")
    nt = ROOT.TNtuple("nt", "nt", "a:b:c")
    for i in range(6):
        nt.Fill(float(i), float(2 * i), float(3 * i))
    f.Write()
    nt.AddBranchToCache("*")
    nt.StopCacheLearningPhase()
    nt.SetCacheEntryRange(2, 4)
    nt.GetEntry(0)
    nt.GetEntry(3)
    nt.GetEntry(5)
    cache = f.GetCacheRead(nt)
    got = (cache is not None, cache.GetNoCacheReadCalls(), nt.GetZipBytes() >= 0)
    assert got == (True, 2, True)
    f.Close()

    fr = ROOT.TFile.Open(str(p))
    nt_r = fr.Get("nt")
    f_out = ROOT.TFile.Open(str(tmp_path / "cloned_nt.root"), "RECREATE")
    cloned = nt_r.CloneTree(0)
    cloned.SetDirectory(f_out)
    cloned.Fill(-1.0, -2.0, -3.0)
    empty = np.array([], dtype="f")
    cloned._fill_columns((empty, empty, empty))
    assert cloned.GetEntries() == 1
    f_out.Close()
    fr.Close()

    mem_only = ROOT.TTree("mem_only", "mem_only")
    mem_only.SetDirectory(None)
    assert mem_only._read_cache() is None


def test_tchain_write_subdir_split_and_friend_status_and_print(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = tmp_path / "subdir.root"
    sub.mkdir()
    p1 = sub / "data1.root"
    p2 = sub / "data2.root"
    ROOT.RDataFrame(2).Define("a", "rdfentry_ + 1").Snapshot("t", str(p1))
    ROOT.RDataFrame(2).Define("b", "rdfentry_ + 10").Snapshot("t2", str(p2))

    ch1 = ROOT.TChain("t")
    ch2 = ROOT.TChain("t2_mem")
    assert ch1.Add(str(p1)) == 1
    assert ch2.Add(str(p2) + "/t2") == 1
    assert ROOT.TChain.kBigNumber == ROOT.TTree.kMaxEntries

    ch1.GetListOfFriends().Print()
    empty_out = capsys.readouterr().out
    assert "size=0" in empty_out
    assert ch1.AddFriend("t2_mem", "t2_mem") is ch2
    ch1.GetListOfFriends().Print()
    nonempty_out = capsys.readouterr().out
    assert ("size=1" in nonempty_out, "OBJ: TFriendElement\tt2_mem" in nonempty_out) == (True, True)
    assert ch1.AddFriend("no_such_same", "no_such_same").IsZombie()

    ch1.SetBranchStatus("b", 0)
    off_st = ch1.GetBranchStatus("b")
    ch1.SetBranchStatus("b", 1)
    on_st = ch1.GetBranchStatus("b")
    assert (off_st, on_st) == (False, True)
    assert (ch1.Write(), ROOT.TChain("").Write()) == (1, 0)


def test_ttree_reader_iterators_and_branch_dot_leaf_lookup(tmp_path: Path) -> None:
    p = tmp_path / "reader_it.root"
    f = ROOT.TFile.Open(str(p), "RECREATE")
    t = ROOT.TTree("t", "t")
    buf = array.array("i", [0])
    t.Branch("Tag", buf, "fTag/I")
    for val in (11, 22, 33):
        buf[0] = val
        t.Fill()
    f.Write()
    f.Close()

    fr = ROOT.TFile.Open(str(p))
    r = ROOT.TTreeReader("t", fr)
    it = r.begin()
    end = r.end()
    it2 = it + 1
    it2 += 1
    # ROOT's end() is the spent iterator -1, not the entry count, so a walk reaches it by
    # stepping past the last entry rather than by counting to it.
    checks = (it == r.begin(), it != end, it + 3 == end, it._deref(), it2._deref())
    v = ROOT.TTreeReaderValue["int"](r, "Tag.fTag")
    assert r.Next()
    assert (checks, int(v.Get()[0])) == ((True, True, True, 0, 2), 11)
    fr.Close()


def _write_two_branch_tree(path: Path) -> None:
    f = ROOT.TFile(str(path), "RECREATE")
    t = ROOT.TTree("t", "t")
    ba, bb = array.array("i", [0]), array.array("i", [0])
    t.Branch("a", ba, "a/I")
    t.Branch("b", bb, "b/I")
    t.SetAutoFlush(2)
    for i in range(6):
        ba[0], bb[0] = i, i * 10
        t.Fill()
    f.Write()
    f.Close()


def test_ttree_cache_miss_cache_read_buffer_and_file_stats(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    p = tmp_path / "cache_miss.root"
    _write_two_branch_tree(p)
    ba = array.array("i", [0])

    fr = ROOT.TFile(str(p))
    tr = fr.Get("t")
    tr.PrintCacheStats()
    seek = tr.GetBranch("a").GetBasketSeek(0)
    assert (
        seek > 0,
        tr.GetBranch("a").GetBasketSeek(99),
        ROOT.TTree("mem", "mem").GetBranch("x"),
    ) == (True, 0, None)

    tr.SetCacheSize(1_000_000)
    cache = fr.GetCacheRead(tr)
    before = (cache.GetOptimizeMisses(), cache.GetMissEfficiency(), cache.GetMissEfficiencyRel())
    cache.SetOptimizeMisses(True)
    tr.SetBranchStatus("*", 0)
    tr.SetBranchStatus("a", 1)
    tr.SetBranchAddress("a", ba)
    tr.GetEntry(0)
    tr.GetEntry(1)
    tr.GetEntry(3)
    tr.PrintCacheStats()
    out = capsys.readouterr().out
    assert (
        before,
        cache.GetOptimizeMisses(),
        cache.GetMissEfficiency() > 0.0,
        cache.GetMissEfficiencyRel(),
        "TreeCache" in out,
        fr.GetReadCalls() >= 1,
        fr.GetBytesRead() >= 0,
        fr.GetBytesReadExtra(),
    ) == ((False, 0.0, 0.0), True, True, 1.0, True, True, True, 0)

    cache._prefetch_entry(0)
    buf = bytearray(8)
    read_results = (
        cache.ReadBuffer(buf, seek, 8),
        cache.ReadBuffer(None, seek, 4),
        cache.ReadBuffer(buf, 999_999_999, 4),
    )
    cache.SetOptimizeMisses(False)
    assert (read_results, cache.GetOptimizeMisses()) == ((1, 1, 0), False)
    fr.Close()


def test_ttree_cache_edge_branches_and_chain_prefetch(tmp_path: Path) -> None:
    p1, p2 = tmp_path / "ch1.root", tmp_path / "ch2.root"
    _write_simple_tree(p1, "t", "x", [1, 2, 3])
    _write_simple_tree(p2, "t", "x", [4, 5, 6])

    detached = ROOT.TTreeCache()
    detached.SetOptimizeMisses(True)
    assert detached._cluster_index(0) == 0
    detached._record_miss_cache(0)
    detached._prefetch_entry(0)

    mem = ROOT.TTree("mem", "mem")
    bx = array.array("i", [0])
    br = mem.Branch("x", bx, "x/I")
    assert br.GetBasketSeek(0) == 0
    bx[0] = 1
    mem.Fill()
    mcache = ROOT.TTreeCache(mem, 1024)
    mcache.SetOptimizeMisses(True)
    assert mcache._cluster_index(0) == 0
    mem.SetBranchStatus("*", 0)
    mcache._record_miss_cache(0)
    assert mcache.GetMissEfficiency() == 0.0

    ch = ROOT.TChain("t")
    ch.Add(str(p1))
    ch.Add(str(p2))
    ch.SetCacheSize(100_000)
    ch.GetEntry(0)
    ch.GetEntry(4)
    ch_cache = ch._cache
    assert ch_cache is not None
    ch_cache._installed = [(object(), ch_cache._installed[0][1])]
    ch_cache._prefetch_entry(4)


def test_tfile_cache_stats_and_read_tobject(tmp_path: Path) -> None:
    p1 = tmp_path / "rt.root"
    _write_simple_tree(p1, "t", "x", [1, 2, 3])
    f = ROOT.TFile(str(p1))
    f._cache_read = type("_FakeCache", (), {"_reads": type("_R", (), {"calls": 2, "bytes": 8})()})()
    assert f.GetReadCalls() == 2
    f._cache_reads.append((None, type("_NoReads", (), {})()))
    f._cache_reads.append((None, f._cache_read))
    assert (f.GetReadCalls(), f.GetBytesRead()) == (2, 8)
    dst = ROOT.TTree("dst", "dst")
    assert f.ReadTObject(dst, "missing_key") == 0
    assert f.ReadTObject(object(), "t") == 1
    assert f.ReadTObject(dst, "t") == 1
    assert dst.GetEntries() == 3
    f.Close()


def test_tree_proxy_scalars_arrays_friends_and_cutfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    p = TBranchProxy(7)
    assert (int(p), float(p), bool(p), p.__index__()) == (7, 7.0, True, 7)

    class _ArrLeaf:
        name = "arr"
        typename = "Float_t"
        size = 3
        counter = None

    class _ArrBranch:
        classname = ""
        leaves = (_ArrLeaf(),)

    assert _proxy_type(_ArrBranch()) == "std::vector<Float_t>"

    p1, p2 = tmp_path / "main.root", tmp_path / "fr.root"
    _write_simple_tree(p1, "t", "x", [10, 20])
    _write_simple_tree(p2, "fr", "y", [30, 40])
    f1, f2 = ROOT.TFile(str(p1)), ROOT.TFile(str(p2))
    t1, t2 = f1.Get("t"), f2.Get("fr")
    t1.AddFriend(t2, "fr")
    t1.AddFriend(ROOT.TTree("empty_fr", "empty_fr"), "empty_fr")
    t1.GetEntry(1)
    assert int(t1._proxy_value("fr.y")) == 40
    with pytest.raises(KeyError):
        t1._proxy_value("ghost.y")

    (tmp_path / "act.C").write_text("double act() { return x; }\n", encoding="utf-8")
    (tmp_path / "cut.C").write_text("bool cut() { return fr.y > 0; }\n", encoding="utf-8")
    _whole_proxy(t1, "WholeWithCut", "act.C", "cut.C", "")
    text = (tmp_path / "WholeWithCut.h").read_text(encoding="utf-8")
    assert '#include "cut.C"' in text and "if (cut()) act()" in text
    assert "fReader.SetLocalEntry(entry);" in text
    f1.Close()
    f2.Close()


def _write_rntuple_file(path: Path, vals: list[float]) -> None:
    model = ROOT.RNTupleModel.Create()
    v = model.MakeField["double"]("v")
    opts = ROOT.RNTupleWriteOptions()
    opts.SetCompression(101)
    writer = ROOT.RNTupleWriter.Recreate(model, "nt", str(path), opts)
    for x in vals:
        v[0] = x
        writer.Fill()
    del writer


def test_rntuple_on_disk_pages_and_hadd_default_ntuple_comp(tmp_path: Path) -> None:
    from xrdroot.merging import merge

    p1, p2, out = tmp_path / "n1.root", tmp_path / "n2.root", tmp_path / "merged.root"
    _write_rntuple_file(p1, [1.0, 2.0, 3.0])
    _write_rntuple_file(p2, [4.0, 5.0])

    merge(str(out), [str(p1), str(p2)], compression=101, ntuple_compression=505, force=True)
    f = ROOT.TFile(str(out))
    assert f.GetCompressionSettings() == 101
    f.Close()

    src = ROOT.Internal.RPageSourceFile("nt", str(out), ROOT.RNTupleReadOptions())
    src.Attach()
    desc = src.GetSharedDescriptorGuard()
    clusters = desc.GetClusterIterable()
    cols = desc.GetColumnIterable()
    assert (len(clusters), clusters[0].GetId()) == (1, 0)
    assert (cols[0].GetLogicalId(), cols[0].GetPhysicalId()) == (0, 0)
    comp = clusters[0].GetColumnRange(0).GetCompressionSettings()
    assert comp is not None
    assert (comp.has_value(), comp.value()) == (True, 505)

    pool = ROOT.Internal.RClusterPool(src)
    loaded = pool.GetCluster(0, [0])
    page = loaded.GetOnDiskPage(ROOT.Internal.ROnDiskPage.Key(0, 0))
    assert page is not None
    assert page.GetSize() == len(page.GetAddress())
    assert loaded.GetOnDiskPage(ROOT.Internal.ROnDiskPage.Key(0, 999)) is None
    src.Close()


def test_r_get_compression_algorithm_and_internal_getattr() -> None:
    ealgo = ROOT.RCompressionSetting.EAlgorithm
    raw_arr = np.frombuffer(b"ZL" + b"\x00" * 7, dtype=np.int8)
    assert (
        ROOT.R__getCompressionAlgorithm(b"ZS" + b"\x00" * 7, 9),
        ROOT.R__getCompressionAlgorithm(b"X", 1),
        ROOT.R__getCompressionAlgorithm(b"??\x00", 3),
        ROOT.R__getCompressionAlgorithm(raw_arr, 9),
    ) == (ealgo.kZSTD, ealgo.kUseGlobal, ealgo.kUseGlobal, ealgo.kZLIB)
    with pytest.raises(AttributeError):
        _ = ROOT.Internal.NoSuchInternalClass
