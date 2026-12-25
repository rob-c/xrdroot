"""Unit tests for TFile/TTree write-side & streamers, RNTuple arrays/evolution, and RDF snapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot import ROOT
from xrdroot.pyroot.ntuple.fields import _fixed_array, _record_value, field_type
from xrdroot.pyroot.ntuple.reading import _load, _load_record
from xrdroot.pyroot.rdf.objects import DeclaredObjects, kinds
from xrdroot.pyroot.trees.objects import PairObject, PairWhole, _complex_kind, _pair_field
from xrdroot.rdf.values import Objects, from_column, objects_from
from xrdroot.rntuple.writer import ArraySpec


def _declare_point() -> type:
    """Declare a minimal C++ struct with ``_cxx_layout_`` for RDF/RNTuple tests."""
    ROOT.gInterpreter.Declare(
        """
        struct XrdTestRec {
            int fX = 7;
            float fY = 2.5f;
        };
        struct XrdTestArrRec {
            int fId = 0;
            std::array<float, 2> fVals;
        };
        """
    )
    return DECLARED["XrdTestRec"]


# -- TFile / TMemFile / TFileMerger / StreamerInfo ---------------------------------------------


def test_tfile_streamer_info_list_for_write_read_and_update(tmp_path: Path) -> None:
    path = str(tmp_path / "si.root")
    with ROOT.TFile(path, "RECREATE") as out:
        line = ROOT.TLine(0.0, 0.0, 1.0, 1.0)
        out.WriteTObject(line)
        infos_w = out.GetStreamerInfoList()
        assert infos_w.GetSize() > 0
        # Inject a carried entry to verify the carried loop and duplicate suppression.
        out._writing._carried[("CarriedDummy", 1)] = b""
        infos_w2 = out.GetStreamerInfoList()
        names_w = [infos_w2.At(i).GetName() for i in range(infos_w2.GetSize())]
        assert "CarriedDummy" in names_w
        out._writing._carried.pop(("CarriedDummy", 1))
    with ROOT.TFile(path, "READ") as inp:
        assert inp.Get("TLine") is not None
        infos_r = inp.GetStreamerInfoList()
        assert infos_r.GetSize() > 0
    with ROOT.TFile(path, "UPDATE") as upd:
        upd.WriteTObject(ROOT.TLine(0.0, 0.0, 2.0, 2.0))
        upd._writing._carried[("TLine", 1)] = b""
        upd._writing._carried[("OnlyCarried", 2)] = b""
        infos_u = upd.GetStreamerInfoList()
        names_u = [infos_u.At(i).GetName() for i in range(infos_u.GetSize())]
        assert "TLine" in names_u
        assert "OnlyCarried" in names_u
        upd._writing._carried.clear()


def test_tfile_streamer_info_list_handles_unreadable_source(tmp_path: Path) -> None:
    path = str(tmp_path / "bad_si.root")
    with ROOT.TFile(path, "RECREATE"):
        ROOT.TH1D("h", "h", 2, 0, 1).Write()
    with ROOT.TFile(path, "READ") as inp:
        saved = inp._reading._source
        inp._reading._source = None
        try:
            infos = inp.GetStreamerInfoList()
            assert infos.GetSize() == 0
        finally:
            inp._reading._source = saved


def test_a_file_in_memory_is_copied_out_and_merged_as_it_is_when_added(tmp_path: Path) -> None:
    mem = ROOT.TMemFile("mem.root", "RECREATE")
    h = ROOT.TH1D("h", "h", 4, 0, 4)
    h.Fill(1.5)
    h.Write()
    mem.Write()
    buf_full = bytearray(mem.GetSize())
    assert mem.CopyTo(buf_full) == mem.GetSize()
    buf_part = bytearray(mem.GetSize())
    assert mem.CopyTo(buf_part, 16) == 16
    assert buf_part[:16] == buf_full[:16]

    out_path = str(tmp_path / "merged.root")
    merger = ROOT.TFileMerger(False, False)
    assert merger.OutputFile(out_path, True, 0)
    assert merger.AddFile(mem)
    mem.Close()
    assert merger.Merge()
    with ROOT.TFile(out_path) as merged:
        assert merged.Get("h").GetEntries() == 1


# -- TTree / TBranch / TLeaf / TChain / TTreeIndex / std::complex ------------------------------


def test_tree_branch_file_and_make_class(tmp_path: Path) -> None:
    path = str(tmp_path / "tr.root")
    with ROOT.TFile(path, "RECREATE") as out:
        t = ROOT.TTree("t", "t")
        x = np.array([0.0], dtype=np.float64)
        br = t.Branch("x", x, "x/D")
        br.SetFile(out)
        assert (br.GetFileName(), br.GetFile() is out) == ("", True)  # ROOT empties the name
        br.SetFile("side.root")
        assert (br.GetFileName(), br.GetMakeClass()) == ("side.root", 0)
        for val in (3.0, -2.0, 9.5):
            x[0] = val
            t.Fill()
        t.Write()

    with ROOT.TFile(path, "READ") as inp:
        t = inp.Get("t")
        assert (t.GetNbranches(), t.GetMakeClass()) == (1, 0)
        t.SetMakeClass(1)
        assert t.GetMakeClass() == 1
        t._destruct()
        assert t.GetMakeClass() == 0


def test_leaf_extrema_and_chain_file(tmp_path: Path) -> None:
    path = str(tmp_path / "extrema.root")
    with ROOT.TFile(path, "RECREATE"):
        t = ROOT.TTree("t", "t")
        x = np.array([0.0], dtype=np.float64)
        t.Branch("x", x, "x/D")
        for val in (3.0, -2.0, 9.5):
            x[0] = val
            t.Fill()
        t.Write()

    with ROOT.TFile(path, "READ") as inp:
        leaf = inp.Get("t").GetLeaf("x")
        assert (leaf.GetMinimum(), leaf.GetMaximum()) == (-2.0, 9.5)

    assert ROOT.TChain("t").GetFile() is None
    chain = ROOT.TChain("t")
    chain.Add(path)
    # ROOT opens a chain's first file to answer, though no entry has been asked for.
    assert chain.GetFile() is not None
    assert ROOT.TChain("t").GetFile() is None  # of no files
    assert chain.GetFile().GetName() == path  # ROOT opens the first one to answer
    chain.GetEntry(0)
    assert chain.GetFile().GetName() == path
    chain._destruct()
    chain._xrd.close()


def test_leaf_extrema_on_empty_tree(tmp_path: Path) -> None:
    path = str(tmp_path / "empty.root")
    with ROOT.TFile(path, "RECREATE"):
        t = ROOT.TTree("e", "e")
        x = np.array([0.0], dtype=np.float64)
        t.Branch("x", x, "x/D")
        t.Write()
    with ROOT.TFile(path, "READ") as inp:
        leaf = inp.Get("e").GetLeaf("x")
        assert leaf.GetMinimum() == 0
        assert leaf.GetMaximum() == 0


def _write_indexed_tree(path: str) -> None:
    with ROOT.TFile(path, "RECREATE"):
        src = ROOT.TTree("src", "src")
        a = np.array([0], dtype=np.int32)
        b = np.array([0], dtype=np.int32)
        src.Branch("a", a, "a/I")
        src.Branch("b", b, "b/I")
        for i in range(4):
            a[0], b[0] = i, i * 10
            src.Fill()
        src.Write()


def test_tree_index_getters_and_print(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = str(tmp_path / "idx.root")
    _write_indexed_tree(path)
    with ROOT.TFile(path, "READ") as inp:
        src = inp.Get("src")
        assert src.GetTreeIndex() is None
        src.BuildIndex("a", "b")
        idx = src.GetTreeIndex()
        assert (idx.GetMajorName(), idx.GetMinorName(), idx.GetN(), idx.ClassName()) == (
            "a",
            "b",
            4,
            "TTreeIndex",
        )
        idx.Print()
        idx.Print("all")
        captured = capsys.readouterr().out
        # ROOT prints its own table: the tree it indexes, then the serial, major and minor
        # columns, and with "all" the number of the entry each key was read from too.
        assert "*    Index of Tree: src/src" in captured
        assert "  serial :                a :                b\n" in captured
        assert "       1 :                1 :               10\n" in captured
        assert "       1 :                1 :               10 :                1\n" in captured


def test_tree_copy_entries(tmp_path: Path) -> None:
    path = str(tmp_path / "copy.root")
    _write_indexed_tree(path)
    with ROOT.TFile(path, "READ") as inp:
        src = inp.Get("src")
        dest = ROOT.TTree("dest", "dest")
        assert (dest.CopyEntries(src, 0), dest.CopyEntries(src, 2), dest.CopyEntries(src)) == (
            0,
            2,
            4,
        )
        assert dest.GetEntries() == 6
        src.SetBranchStatus("*", 0)
        assert ROOT.TTree("empty", "empty").CopyEntries(src, 2) == 0


def test_complex_branch_kinds_and_pair_field(tmp_path: Path) -> None:
    c_val = ROOT.std.complex["float"](1.5, -2.5)
    assert isinstance(_complex_kind(c_val, 1), PairObject)
    assert isinstance(_complex_kind(c_val, 0), PairWhole)
    assert _complex_kind(42, 1) is None

    class _BadComplex:
        __cpp_name__ = "complex<NotANumber>"

    assert _complex_kind(_BadComplex(), 1) is None

    assert _pair_field(c_val, "_real") == pytest.approx(1.5)
    assert _pair_field(c_val, "_imag") == pytest.approx(-2.5)
    py_c = complex(3.0, 4.0)
    assert (_pair_field(py_c, "_real"), _pair_field(py_c, "_imag")) == (3.0, 4.0)
    pair = ROOT.std.pair["int", "int"](11, 22)
    assert (_pair_field(pair, "first"), _pair_field(pair, "second")) == (11, 22)

    path = str(tmp_path / "cx.root")
    with ROOT.TFile(path, "RECREATE"):
        t = ROOT.TTree("tc", "tc")
        z_split = ROOT.std.complex["double"](2.0, 3.0)
        z_whole = ROOT.std.complex["double"](4.0, 5.0)
        t.Branch("zs", z_split, 32000, 1)
        t.Branch("zw", z_whole, 32000, 0)
        t.Fill()
        t.Write()
    with ROOT.TFile(path, "READ") as inp:
        assert inp.Get("tc").GetEntries() == 1


# -- RNTuple std::array<T, N> and schema evolution ---------------------------------------------


def test_rntuple_fixed_array_parsing_and_metadata() -> None:
    assert _fixed_array("array<float, 3>") == ("float", 3)
    assert _fixed_array("array<float>") is None
    assert _fixed_array("array<float, N>") is None
    assert _fixed_array("vector<float>") is None

    f3 = field_type("std::array<float, 3>")
    assert f3.array and not f3.collection
    assert f3.width == 12
    assert isinstance(f3.spec, ArraySpec)

    s2 = field_type("std::array<std::string, 2>")
    assert s2.array and s2.width is None
    assert len(s2.holder()) == 2


def test_rntuple_fixed_array_roundtrip_scalars_and_records(tmp_path: Path) -> None:
    _declare_point()
    path = str(tmp_path / "arr.root")
    model = ROOT.RNTupleModel.Create()
    floats = model.MakeField["std::array<float, 3>"]("floats")
    recs = model.MakeField["std::array<XrdTestRec, 2>"]("recs")
    nested = model.MakeField["XrdTestArrRec"]("nested")
    with ROOT.RNTupleWriter.Recreate(model, "nt", path) as writer:
        floats[0], floats[1], floats[2] = 1.0, 2.5, 4.0
        recs[0].fX, recs[0].fY = 10, 1.5
        recs[1].fX, recs[1].fY = 20, 3.5
        nested.fId = 99
        nested.fVals[0], nested.fVals[1] = 6.0, 7.0
        writer.Fill()

    with ROOT.RNTupleReader.Open("nt", path) as reader:
        entry = reader.CreateEntry()
        reader.LoadEntry(0, entry)
        assert list(entry["floats"]) == pytest.approx([1.0, 2.5, 4.0])
        assert entry["recs"][1].fX == 20
        assert list(entry["nested"].fVals) == pytest.approx([6.0, 7.0])
        view = reader.GetView["std::array<float, 3>"]("floats")
        assert list(view(0)) == pytest.approx([1.0, 2.5, 4.0])


def test_rntuple_schema_evolution_and_collection_load() -> None:
    rec_cls = _declare_point()
    rec_kind = field_type("XrdTestRec")
    # Older file row only has fX, missing fY -> fY keeps C++ default (2.5).
    evolved = _record_value(rec_kind, {"fX": 42})
    assert evolved.fX == 42
    assert evolved.fY == pytest.approx(2.5)

    holder = rec_cls()
    _load_record(holder, {"fX": 13}, rec_kind)
    assert holder.fX == 13
    assert holder.fY == pytest.approx(2.5)

    set_kind = field_type("std::set<int>")
    set_holder = set_kind.holder()
    _load(set_holder, [3, 1, 2], set_kind)
    assert list(set_holder) == [1, 2, 3]


# -- RDataFrame DeclaredObjects, Snapshot subdirectories, and Reduce ---------------------------


def test_rdf_declared_objects_values_and_snapshot_subdirs(tmp_path: Path) -> None:
    rec_cls = _declare_point()
    kind = kinds("XrdTestRec")
    assert isinstance(kind, DeclaredObjects)
    assert kind.column_type() == "XrdTestRec"
    lazy_kind = DeclaredObjects("XrdTestRec")
    assert lazy_kind._target_cls() is rec_cls

    a, b = rec_cls(), rec_cls()
    a.fX, b.fX = 3, 5
    rebuilt_rows = kind.read([{"fX": 9, "fY": 1.0}, b])
    assert rebuilt_rows[0].fX == 9 and rebuilt_rows[1] is b

    obj_arr = np.empty(2, dtype=object)
    obj_arr[0], obj_arr[1] = a, b
    wrapped_arr = objects_from(obj_arr)
    wrapped_list = objects_from([a, b])
    assert isinstance(wrapped_arr, Objects) and isinstance(wrapped_list, Objects)
    assert objects_from(np.empty(0, dtype=object)) is None
    assert objects_from([1, 2]) is None
    assert objects_from(42) is None

    val = from_column("r", wrapped_arr)
    assert val.offsets is None and len(val.data) == 2


def test_rdf_snapshot_subdir_and_reduce_forms(tmp_path: Path) -> None:
    rec_cls = _declare_point()
    out_path = str(tmp_path / "snap.root")
    df = ROOT.RDataFrame(3)

    def make_obj_array(n: Any) -> Any:
        arr = np.empty(len(n), dtype=object)
        for i in range(len(n)):
            arr[i] = rec_cls()
        return arr

    df2 = (
        df.Define("x", "int(rdfentry_) + 1")
        .Define("r", lambda n: [rec_cls() for _ in n], ["x"])
        .Define("ra", make_obj_array, ["x"])
    )
    df2.Snapshot("dir/sub/tree", out_path, ["x", "r", "ra"])

    with ROOT.TFile(out_path, "READ") as inp:
        tree = inp.Get("dir/sub/tree")
        assert tree is not None and tree.GetEntries() == 3

    df_read = ROOT.RDataFrame("dir/sub/tree", out_path, ["x"])
    r_list = df_read.Reduce(lambda acc, v: acc + v, ["x"], 0)
    r_default = df_read.Reduce(lambda acc, v: acc * v, "", 1)
    r_obj = df_read.Reduce(lambda acc, v: acc + v.fX, ["r"], 0)
    assert (r_list.GetValue(), r_default.GetValue(), r_obj.GetValue()) == (6, 6, 21)
