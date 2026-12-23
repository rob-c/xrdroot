"""Coverage tests for RNTuple tools, merging, metrics, pages, processor and compressions."""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.merging.ntuples import FILTER, STRICT, UNION, NtupleMerge, NtupleMergeRefusal
from xrdroot.merging.objects import add_nd
from xrdroot.pyroot.core.compressions import R__getCompressionAlgorithm, RCompressionSetting
from xrdroot.pyroot.ntuple import (
    ENTupleColumnType,
    ENTupleMergingMode,
    RNTupleExporter,
    RNTupleInspector,
    RNTupleMerger,
    RNTupleOpenSpec,
    RNTupleProcessor,
)
from xrdroot.pyroot.ntuple import importer as ntuple_importer
from xrdroot.pyroot.ntuple.importer import (
    ToString,
    _added_field,
    _column_field_type,
    _compared_field,
    _dot_summary,
    _exported_pages,
    _held_by_cluster,
    _per_entry,
    _record,
    _root_column_type,
    _written,
    element_size,
)
from xrdroot.pyroot.ntuple.metrics import (
    Detail,
    RNTupleAtomicCounter,
    RNTupleAtomicTimer,
    RNTupleCalcPerf,
    RNTupleMetrics,
    RNTuplePlainCounter,
    RNTuplePlainTimer,
    RNTupleTickCounter,
)
from xrdroot.pyroot.ntuple.pages import (
    RClusterDescriptorBuilder,
    RClusterGroupDescriptorBuilder,
    RColumnElementBase,
    RPageSink,
)
from xrdroot.rntuple.writer import CollectionSpec


def _write_raw_ntuple(path: Path, fields: dict[str, Any], rows: dict[str, Any]) -> None:
    """Write a small RNTuple directly through ``xrdroot.create``."""
    with xrdroot.create(str(path)) as out:
        ntuple = out.rntuple("ntpl", fields)
        ntuple.extend(rows)


def _write_pyroot_ints(
    path: Path, entries: int = 3, compression: int = 0, name: str = "ntuple"
) -> None:
    """Write a single-field ``std::int32_t`` RNTuple and close its writer cleanly."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField["std::int32_t"]("int")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(compression)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), name, str(path), options)
    for entry in range(entries):
        held.value = entry
        writer.Fill()
    writer.reset()


def _write_clustered_two_fields(path: Path) -> None:
    """Write a 4-cluster RNTuple with two integer fields, one entry per cluster."""
    model = ROOT.RNTupleModel.Create()
    first = model.MakeField["std::int32_t"]("a")
    second = model.MakeField["std::int32_t"]("b")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", str(path))
    for i in range(4):
        first.value = i
        second.value = i + 10
        writer.Fill()
        writer.CommitCluster()
    writer.reset()


def _write_two_representations(path: Path) -> None:
    """Write a float field alternating between two column representations across clusters."""
    model = ROOT.RNTupleModel.Create()
    field = ROOT.RFieldBase.Create("px", "float").Unwrap()
    field.SetColumnRepresentatives(
        [[ENTupleColumnType.kReal32], [ENTupleColumnType.kReal16]]
    )
    model.AddField(field)
    px = model.GetDefaultEntry().GetPtr["float"]("px")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", str(path))
    for value, live in ((1.0, 0), (2.0, 1), (3.0, 0)):
        ROOT.Internal.RFieldRepresentationModifier.SetPrimaryColumnRepresentation(
            writer.GetModel().GetConstField("px"), live
        )
        px._value = value
        writer.Fill()
        writer.CommitCluster()
    writer.reset()


def _write_rich_inspector_ntuple(path: Path) -> None:
    """Write an RNTuple with a scalar, vector, description, projection and late column."""
    model = ROOT.RNTupleModel.Create()
    i_field = ROOT.RFieldBase.Create("i", "std::int32_t").Unwrap()
    i_field.SetDescription("event counter")
    model.AddField(i_field)
    model.MakeField["std::vector<float>"]("v")
    proj = ROOT.RFieldBase.Create("i_alias", "std::int32_t").Unwrap()
    model.AddProjectedField(proj, lambda name: "i")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(0)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", str(path), options)
    i_ptr = writer.GetModel().GetDefaultEntry().GetPtr["std::int32_t"]("i")
    v_ptr = writer.GetModel().GetDefaultEntry().GetPtr["std::vector<float>"]("v")
    for n in range(3):
        i_ptr.value = n
        v_ptr.clear()
        v_ptr.push_back(float(n))
        writer.Fill()
    writer.CommitCluster()
    updater = writer.CreateModelUpdater()
    updater.BeginUpdate()
    updater.AddField(ROOT.RFieldBase.Create("late", "float").Unwrap())
    updater.CommitUpdate()
    late_ptr = writer.GetModel().GetDefaultEntry().GetPtr["float"]("late")
    for n in range(3, 5):
        i_ptr.value = n
        v_ptr.clear()
        v_ptr.push_back(float(n))
        late_ptr.value = float(n)
        writer.Fill()
    writer.reset()


# --- merging/ntuples.py ------------------------------------------------------


def test_ntuple_merge_refuses_missing_and_extra_fields_by_mode(tmp_path: Path) -> None:
    """Filter refuses missing fields and Strict refuses extra fields with ROOT's listing."""
    p1, p2 = tmp_path / "one.root", tmp_path / "two.root"
    _write_raw_ntuple(p1, {"a": np.int32}, {"a": np.array([1, 2], np.int32)})
    _write_raw_ntuple(
        p2, {"a": np.int32, "b": np.int32},
        {"a": np.array([3], np.int32), "b": np.array([4], np.int32)},
    )
    with xrdroot.open_root(str(p1)) as f1, xrdroot.open_root(str(p2)) as f2:
        with xrdroot.create(str(tmp_path / "out_strict.root")) as out:
            merger = NtupleMerge(out, "ntpl", f1["ntpl"], mode=STRICT)
            merger.add(f1["ntpl"], "one")
            with pytest.raises(NtupleMergeRefusal, match="extra fields"):
                merger.add(f2["ntpl"], "two")
        with xrdroot.create(str(tmp_path / "out_filter.root")) as out:
            merger = NtupleMerge(out, "ntpl", f2["ntpl"], mode=FILTER)
            merger.add(f2["ntpl"], "two")
            with pytest.raises(NtupleMergeRefusal, match="missing the following fields"):
                merger.add(f1["ntpl"], "one")


def test_ntuple_merge_union_widens_and_fills_numeric_and_string_defaults(tmp_path: Path) -> None:
    """Union merges widen late fields and supply zero/empty defaults for absent columns."""
    p1, p2, p3 = tmp_path / "u1.root", tmp_path / "u2.root", tmp_path / "u3.root"
    _write_raw_ntuple(
        p1, {"a": np.int32, "s": "std::string"},
        {"a": np.array([1], np.int32), "s": ["hi"]},
    )
    _write_raw_ntuple(
        p2, {"a": np.int32, "b": np.float64},
        {"a": np.array([2], np.int32), "b": np.array([3.5], np.float64)},
    )
    _write_raw_ntuple(p3, {"s": "std::string"}, {"s": ["bye"]})
    out_path = tmp_path / "union.root"
    with (
        xrdroot.open_root(str(p1)) as f1,
        xrdroot.open_root(str(p2)) as f2,
        xrdroot.open_root(str(p3)) as f3,
    ):
        with xrdroot.create(str(out_path)) as out:
            merger = NtupleMerge(out, "ntpl", f1["ntpl"], mode=UNION)
            merger.add(f1["ntpl"], "u1")
            merger.add(f2["ntpl"], "u2")
            merger.add(f3["ntpl"], "u3")
            merger.finish()
    with xrdroot.open_root(str(out_path)) as merged:
        nt = merged["ntpl"]
        assert list(nt["a"].array()) == [1, 2, 0]
        assert list(nt["s"].array()) == ["hi", "", "bye"]


def test_ntuple_merge_union_refuses_default_for_unsupported_collection_type(
    tmp_path: Path,
) -> None:
    """Union merge refuses inventing defaults for a missing non-scalar, non-string field."""
    p1, p2 = tmp_path / "c1.root", tmp_path / "c2.root"
    _write_raw_ntuple(
        p1, {"v": CollectionSpec("std::vector<int>", np.int32)}, {"v": [[1, 2]]}
    )
    _write_raw_ntuple(p2, {"a": np.int32}, {"a": np.array([5], np.int32)})
    with xrdroot.open_root(str(p1)) as f1, xrdroot.open_root(str(p2)) as f2:
        with xrdroot.create(str(tmp_path / "c_out.root")) as out:
            merger = NtupleMerge(out, "ntpl", f1["ntpl"], mode=UNION)
            merger.add(f1["ntpl"], "c1")
            with pytest.raises(UnsupportedFeatureError, match="default value"):
                merger.add(f2["ntpl"], "c2")


def test_ntuple_merge_widens_before_first_write_when_initial_source_differs(
    tmp_path: Path,
) -> None:
    """Widening before ``written`` is created updates types without touching a writer yet."""
    p1, p2 = tmp_path / "w1.root", tmp_path / "w2.root"
    _write_raw_ntuple(p1, {"a": np.int32}, {"a": np.array([1], np.int32)})
    _write_raw_ntuple(
        p2, {"a": np.int32, "b": np.int32},
        {"a": np.array([2], np.int32), "b": np.array([3], np.int32)},
    )
    with xrdroot.open_root(str(p1)) as f1, xrdroot.open_root(str(p2)) as f2:
        with xrdroot.create(str(tmp_path / "w_out.root")) as out:
            merger = NtupleMerge(out, "ntpl", f1["ntpl"], mode=UNION)
            merger.add(f2["ntpl"], "w2")
            assert set(merger.types) == {"a", "b"}


# --- merging/objects.py ------------------------------------------------------


def test_add_nd_enables_errors_skips_sparse_zeros_and_handles_no_errors() -> None:
    """``add_nd`` enables errors on demand, skips zero sparse bins and adds without errors."""
    bins, lows, highs = [2, 2], [0.0, 0.0], [2.0, 2.0]
    plain_a = ROOT.THnD("a", "a", 2, bins, lows, highs)
    plain_b = ROOT.THnD("b", "b", 2, bins, lows, highs)
    plain_b.Fill(0.5, 0.5, 2.0)
    add_nd(plain_a._xrd, plain_b._xrd, 1.0)
    assert not plain_a._xrd.errors
    assert plain_a.GetEntries() == pytest.approx(1.0)

    with_err = ROOT.THnD("e", "e", 2, bins, lows, highs)
    with_err.Sumw2()
    with_err.Fill(0.5, 0.5, 3.0)
    add_nd(plain_a._xrd, with_err._xrd, 1.0)
    assert plain_a._xrd.errors

    sparse = ROOT.THnSparseD("s", "s", 2, bins, lows, highs)
    dense_zero = ROOT.THnD("z", "z", 2, bins, lows, highs)
    dense_zero.Fill(0.5, 0.5, 1.0)
    add_nd(sparse._xrd, dense_zero._xrd, 1.0)
    assert sparse.GetNbins() == 1


# --- pyroot/core/compressions.py ---------------------------------------------


def test_get_compression_algorithm_reads_str_cell_and_sequence_buffers() -> None:
    """``R__getCompressionAlgorithm`` accepts str, cell-like ``.value`` and plain sequences."""
    assert R__getCompressionAlgorithm("ZL" + "\x00" * 7, 9) == RCompressionSetting.EAlgorithm.kZLIB
    cell = SimpleNamespace(value=list(b"ZS" + b"\x00" * 7))
    assert R__getCompressionAlgorithm(cell, 9) == RCompressionSetting.EAlgorithm.kZSTD
    seq = list(b"L4" + b"\x00" * 7)
    assert R__getCompressionAlgorithm(seq, 9) == RCompressionSetting.EAlgorithm.kLZ4


# --- pyroot/core/merging.py --------------------------------------------------


def test_file_merger_reports_false_when_merge_raises_value_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``TFileMerger.Merge`` catches ``ValueError`` and returns ``False`` with ROOT's error."""
    f1_path, f2_path, out_path = tmp_path / "m1.root", tmp_path / "m2.root", tmp_path / "mo.root"
    with ROOT.TFile.Open(str(f1_path), "RECREATE") as f1:
        ROOT.TH1D("h", "h", 5, 0.0, 5.0).Write()
        f1.Write()
    with ROOT.TFile.Open(str(f2_path), "RECREATE") as f2:
        ROOT.TH1D("h", "h", 10, 0.0, 5.0).Write()
        f2.Write()
    merger = ROOT.TFileMerger()
    merger.OutputFile(str(out_path))
    merger.AddFile(str(f1_path))
    merger.AddFile(str(f2_path))
    assert merger.Merge() is False
    assert "error during merge of your ROOT files" in capsys.readouterr().err


# --- pyroot/ntuple/processor.py ----------------------------------------------


def test_processor_open_spec_repr_and_iterator_protocol(tmp_path: Path) -> None:
    """``RNTupleOpenSpec`` formats its repr and processor iterators support int, != and +=."""
    path = tmp_path / "proc.root"
    _write_pyroot_ints(path, entries=2, name="ntpl")
    spec = RNTupleOpenSpec("ntpl", str(path))
    assert "RNTupleOpenSpec" in repr(spec)
    processor = RNTupleProcessor.Create(spec)
    start, stop = processor.begin(), processor.end()
    assert start != stop
    assert int(start) == 0
    stop += 1
    assert stop == processor.end()


# --- pyroot/ntuple/pages.py --------------------------------------------------


def test_column_element_packs_and_unpacks_multibyte_numpy_arrays() -> None:
    """Multi-byte NumPy arrays are viewed as raw bytes during ``Pack`` and ``Unpack``."""
    element = RColumnElementBase.Generate(ENTupleColumnType.kSplitReal64)
    src = np.array([1.25, -3.5], dtype=np.float64)
    packed = np.zeros(2, dtype=np.float64)
    element.Pack(packed, src, 2)
    restored = np.zeros(2, dtype=np.float64)
    element.Unpack(restored, packed, 2)
    assert np.allclose(restored, src)


def test_cluster_and_group_descriptor_builders_return_configured_values() -> None:
    """``RClusterDescriptorBuilder`` and ``RClusterGroupDescriptorBuilder`` expose all fields."""
    cluster = (
        RClusterDescriptorBuilder()
        .ClusterId(3)
        .FirstEntryIndex(10)
        .NEntries(5)
        .MoveDescriptor()
        .Unwrap()
    )
    assert (cluster.GetId(), cluster.GetFirstEntryIndex(), cluster.GetNEntries()) == (3, 10, 5)
    group = (
        RClusterGroupDescriptorBuilder()
        .ClusterGroupId(1)
        .MinEntry(10)
        .EntrySpan(20)
        .NClusters(2)
        .AddSortedClusters([3, 4])
        .MoveDescriptor()
        .Unwrap()
    )
    assert group.GetClusterIds() == [3, 4]
    assert (group.GetMinEntry(), group.GetEntrySpan(), group.GetNClusters()) == (10, 20, 2)


# --- pyroot/ntuple/metrics.py ------------------------------------------------


def test_plain_and_atomic_counters_follow_enabled_state() -> None:
    """Plain, atomic and tick counters honour enable/disable semantics."""
    plain = RNTuplePlainCounter("p", "u", "plain")
    assert "RNTuplePerfCounter" in repr(plain)
    plain.Enable()
    plain.Disable()
    assert not plain.IsEnabled()
    plain.Inc()
    assert plain.XAdd(4) == 1
    plain.SetValue(7)
    assert plain.GetValue() == 7

    atomic = RNTupleAtomicCounter("a", "ns", "atomic")
    atomic.Inc()
    assert (atomic.XAdd(5), atomic.GetValue()) == (0, 0)
    atomic.Enable()
    atomic.Inc()
    assert atomic.XAdd(3) == 1
    atomic.SetValue(10)
    assert atomic.GetValue() == 10
    assert RNTupleTickCounter["std::chrono::nanoseconds"] is RNTupleTickCounter


def test_calc_perf_counter_handles_missing_valid_and_invalid_outcomes() -> None:
    """``RNTupleCalcPerf`` returns ``nan`` without a callable or on failure, else its float."""
    no_calc = RNTupleCalcPerf("nc", "", "none")
    assert np.isnan(no_calc.GetValue())
    ok_calc = RNTupleCalcPerf(
        "ok", "", "ok", None, lambda _m: SimpleNamespace(first=True, second=2.5)
    )
    bad_calc = RNTupleCalcPerf(
        "no", "", "no", None, lambda _m: SimpleNamespace(first=False, second=0)
    )
    assert ok_calc.GetValue() == 2.5
    assert np.isnan(bad_calc.GetValue())


def test_plain_and_atomic_timers_record_and_clean_up_in_flight() -> None:
    """Plain and atomic timers record elapsed time on destruction and skip when disabled."""
    disabled = RNTupleAtomicCounter("d", "ns", "disabled")
    t_off = RNTuplePlainTimer(disabled)
    t_off._destruct()
    assert disabled.GetValue() == 0

    wall = RNTupleAtomicCounter("w", "ns", "wall")
    cpu = RNTupleAtomicCounter("c", "ns", "cpu")
    wall.Enable()
    cpu.Enable()
    t_on = RNTuplePlainTimer(wall)
    assert wall.GetValue() >= 0
    t_on._destruct()
    t_on._destruct()
    t_detached = RNTuplePlainTimer(wall)
    wall._in_flight.clear()
    t_detached._destruct()
    del t_on, t_detached

    at_one = RNTupleAtomicTimer(wall)
    at_one._destruct()
    del at_one
    at_both = RNTupleAtomicTimer(wall, cpu)
    at_both._destruct()
    del at_both
    assert wall.GetValue() >= 0 and cpu.GetValue() >= 0


def test_metrics_counter_makers_observation_and_detail_namespace() -> None:
    """``RNTupleMetrics`` creates typed counters, observes sets and ``Detail`` guards names."""
    metrics = RNTupleMetrics("root")
    child_before = RNTupleMetrics("sub1")
    metrics.ObserveMetrics(child_before)
    c1 = metrics.MakeCounter("plain", "", "default plain")
    assert isinstance(c1, RNTuplePlainCounter)
    metrics.Enable()
    c2 = metrics.MakeCounter["ROOT::Experimental::Detail::RNTupleAtomicCounter *"]("at", "", "d")
    assert isinstance(c2, RNTupleAtomicCounter) and c2.IsEnabled()
    child_after = RNTupleMetrics("sub2")
    metrics.ObserveMetrics(child_after)
    assert child_after.IsEnabled()
    with pytest.raises(UnsupportedFeatureError, match="NoSuchCounter"):
        metrics.MakeCounter["NoSuchCounter"]("x", "", "y")

    assert "ROOT::Experimental::Detail" in repr(Detail)
    with pytest.raises(AttributeError):
        _ = Detail.__no_such_dunder__
    with pytest.raises(UnsupportedFeatureError, match="NoSuchThing"):
        _ = Detail.NoSuchThing


def test_page_pools_and_reader_metrics_pin_evict_and_count_reads(tmp_path: Path) -> None:
    """``_PagePools`` handles pinning, eviction, re-unsealing and out-of-range lookups."""
    path = tmp_path / "pools.root"
    _write_clustered_two_fields(path)
    reader = ROOT.RNTupleReader.Open("ntpl", str(path))
    try:
        reader.EnableMetrics()
        rm = reader._metrics
        pools = rm.page_pools()

        pools.pin(0)
        pools.pin(0)
        pools.unpin(0)
        pools.load_entry(0, [0])
        pools.load_entry(0, [0, 1])
        pools.load_entry(999, [0])
        pools.load_entry(0, [99])
        pools.load_entry(2, [0, 1])
        pools.unpin(0)
        pools.load_entry(3, [0, 1])
        pools._release((99, 0, 0))

        rm.load_entry(0, ["a", "a"])
        rm.load_entry(0, [])
        rm.reach("a", 999)
        assert rm.reading("a", lambda: 42) == 42
        assert rm.values["nPageRead"] > 0
    finally:
        reader._close()

    rich_path = tmp_path / "late_metrics.root"
    _write_rich_inspector_ntuple(rich_path)
    late_reader = ROOT.RNTupleReader.Open("ntpl", str(rich_path))
    try:
        late_reader.EnableMetrics()
        assert late_reader._metrics.reading("late", lambda: 7) == 7
    finally:
        late_reader._close()


# --- pyroot/ntuple/importer.py -----------------------------------------------


def test_record_handles_nested_scalar_vectors_and_element_size_fallback() -> None:
    """``_record`` recognises nested scalar vectors and ``element_size`` falls back on bits."""
    branch = SimpleNamespace(record=SimpleNamespace(classname="std::vector<std::vector<float>>"))
    rec = _record(branch)
    assert rec.cxx == "float" and rec.depth == 2
    assert element_size(999, bits=16) == 2


def test_inspector_covers_subfields_aliases_and_field_queries(tmp_path: Path) -> None:
    """``RNTupleInspector`` inspects columns, field trees, regex filters and dot output."""
    path = tmp_path / "rich.root"
    _write_rich_inspector_ntuple(path)
    inspector = RNTupleInspector.Create("ntpl", str(path))
    col0 = inspector.GetColumnInspector(0)
    assert (col0.GetDescriptor().GetPhysicalId(), col0.GetElementSize()) == (0, 4)
    with pytest.raises(ROOT.RException):
        inspector.GetColumnInspector(999)

    ft_by_name = inspector.GetFieldTreeInspector("v")
    ft_by_id = inspector.GetFieldTreeInspector(ft_by_name.GetDescriptor().GetId())
    assert ft_by_id.GetDescriptor().GetFieldName() == "v"
    assert ft_by_id.GetCompressedSize() > 0 and ft_by_id.GetUncompressedSize() > 0
    with pytest.raises(ROOT.RException):
        inspector.GetFieldTreeInspector(999)

    assert (
        inspector.GetFieldCountByType("float", subfields=True),
        inspector.GetFieldCountByType("float", subfields=False),
        len(inspector.GetFieldsByName(".*", subfields=False)),
    ) == (2, 1, 4)

    out = io.StringIO()
    inspector.PrintFieldTreeAsDot(inspector.GetFieldTreeInspector("i").GetDescriptor(), out)
    assert "event counter" in out.getvalue() and not out.getvalue().endswith("}")

    inspector._note_compression(None, 0)
    with pytest.raises(ROOT.RException, match="mismatch"):
        inspector._note_compression(505, 0)

    versioned = SimpleNamespace(
        GetFieldName=lambda: "x", GetTypeName=lambda: "int", GetId=lambda: 1,
        GetFieldDescription=lambda: "", GetFieldVersion=lambda: 2,
    )
    assert "Version: </b>2" in _dot_summary(versioned)


def test_inspector_page_size_distribution_covers_all_overloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``GetPageSizeDistribution`` handles None, encoding lists, id lists and bare ints."""
    path = tmp_path / "dist.root"
    _write_rich_inspector_ntuple(path)
    inspector = RNTupleInspector.Create("ntpl", str(path))

    assert inspector.GetPageSizeDistribution().GetNhists() >= 1
    assert inspector.GetPageSizeDistribution([ENTupleColumnType.kInt32, ENTupleColumnType.kReal32])
    assert inspector.GetPageSizeDistribution([ENTupleColumnType.kInt32, ENTupleColumnType.kReal64])
    assert (
        inspector.GetPageSizeDistribution([0]).GetTitle(),
        inspector.GetPageSizeDistribution([0, 1]).GetTitle(),
        inspector.GetPageSizeDistribution(0, "h", "Custom").GetTitle(),
    ) == ("Page size distribution", "Page size distribution", "Custom")
    assert inspector.GetPageSizeDistribution(ENTupleColumnType.kInt32).Integral() > 0

    real64 = int(ENTupleColumnType.kReal64)
    monkeypatch.setattr(ntuple_importer, "_column_type", lambda: None)
    assert (
        inspector.GetPageSizeDistribution(0).Integral() > 0,
        inspector.GetPageSizeDistribution(real64).Integral() == 0,
    ) == (True, True)


def test_inspector_handles_empty_columns_and_suppressed_ranges(tmp_path: Path) -> None:
    """Empty RNTuples report nan/inf factors, empty histograms and suppressed columns skip."""
    path = tmp_path / "empty_col.root"
    _write_pyroot_ints(path, entries=0, name="ntpl")
    inspector = RNTupleInspector.Create("ntpl", str(path))
    assert np.isnan(inspector.GetCompressionFactor())
    inspector._uncompressed = 8
    assert np.isinf(inspector.GetCompressionFactor())
    assert inspector.GetPageSizeDistribution([0]).GetEntries() == 0
    assert inspector.GetPageSizeDistribution().GetNhists() == 0
    csv_out = io.StringIO()
    inspector.PrintColumnTypeInfo(ROOT.Experimental.ENTupleInspectorPrintFormat.kCSV, csv_out)
    assert ",1.000," in csv_out.getvalue()

    suppressed_range = SimpleNamespace(IsSuppressed=lambda: True)
    fake_cluster = SimpleNamespace(
        ContainsColumn=lambda _n: True,
        GetColumnRange=lambda _n: suppressed_range,
    )
    alias_col = SimpleNamespace(IsAliasColumn=lambda: True)
    fake_col = SimpleNamespace(
        IsAliasColumn=lambda: False, GetPhysicalId=lambda: 0,
        GetType=lambda: int(ENTupleColumnType.kInt32), GetBitsOnStorage=lambda: 32,
    )
    fake_desc = SimpleNamespace(
        GetClusterIterable=lambda: [fake_cluster],
        GetColumnIterable=lambda *_a: [alias_col, fake_col],
        GetTopLevelFields=lambda: [],
    )
    assert RNTupleInspector(fake_desc).GetColumnCount() == 1
    assert _exported_pages(None, fake_desc, fake_cluster, 0, None) == []


def test_merger_deferred_attach_errors_and_schema_helpers(tmp_path: Path) -> None:
    """Merger defers attach failures and schema helpers handle arrays, strings and records."""
    assert ToString(ENTupleMergingMode.kStrict) == "Strict"
    p1 = tmp_path / "good.root"
    _write_pyroot_ints(p1, entries=2, name="ntpl")
    sink = ROOT.RPageSinkFile("ntpl", str(tmp_path / "out.root"), ROOT.RNTupleWriteOptions())
    good = ROOT.Internal.RPageSource.Create("ntpl", str(p1))
    def _fail_attach() -> None:
        raise ROOT.RException("cannot open source")

    missing = SimpleNamespace(Attach=_fail_attach)
    try:
        with pytest.raises(ROOT.RException, match="cannot open source"):
            RNTupleMerger(sink).Merge([good, missing])
    finally:
        good.Close()
        if sink._writer is not None:
            sink._writer.reset()

    bare_sink = RPageSink("", ROOT.RNTupleWriteOptions())
    with pytest.raises(UnsupportedFeatureError, match="RPageSinkFile"):
        _added_field(bare_sink, "x", "int")
    with pytest.raises(UnsupportedFeatureError, match="RPageSinkFile"):
        _written(bare_sink, prototype=None)

    unknown_schema = SimpleNamespace(columns=[SimpleNamespace(type=9999)])
    assert _root_column_type(unknown_schema, 0) == ENTupleColumnType.kUnknown

    model = ROOT.RNTupleModel.Create()
    model.MakeField["std::string"]("s")
    model.MakeField["std::array<std::array<float, 2>, 3>"]("grid")
    writer = ROOT.RNTupleWriter.Recreate(
        ROOT.std.move(model), "ntpl", str(tmp_path / "nested.root")
    )
    schema = writer._sink.ntuple._schema
    assert _per_entry(schema, 0, schema.fields[0].columns[0][1]) is None
    leaf_id = next(f.id for f in schema.fields if f.type == "float")
    assert _per_entry(schema, leaf_id, schema.fields[leaf_id].columns[0][0]) == 6
    writer.reset()

    reader = ROOT.RNTupleReader.Open("ntpl", str(tmp_path / "nested.root"))
    try:
        desc = reader.GetDescriptor()
        assert _column_field_type(desc, 0) == "std::string"
        fake_entries = SimpleNamespace(_cluster=SimpleNamespace(columns=[]))
        assert _held_by_cluster(fake_entries, desc, 0) is None
    finally:
        reader._close()


def _field_stub(name: str, kind: str, links: list[int]) -> SimpleNamespace:
    return SimpleNamespace(
        GetFieldName=lambda: name, GetTypeName=lambda: kind, GetLinkIds=lambda: links
    )


def test_merger_compares_record_children_and_merges_two_representations(tmp_path: Path) -> None:
    """``_compared_field`` checks child counts/types and merger handles suppressed reps."""
    leaf_i = _field_stub("a", "int", [])
    leaf_f = _field_stub("a", "float", [])
    rec1 = _field_stub("r", "", [1])
    rec2 = _field_stub("r", "", [1, 2])
    d_i = SimpleNamespace(GetFieldDescriptor=lambda _i: leaf_i)
    d_f = SimpleNamespace(GetFieldDescriptor=lambda _i: leaf_f)
    assert "different number of children" in (_compared_field(rec1, rec2, d_i, d_f) or "")
    assert "type incompatible" in (_compared_field(rec1, rec1, d_i, d_f) or "")
    assert _compared_field(rec1, rec1, d_i, d_i) is None

    two_path = tmp_path / "two_reps.root"
    _write_two_representations(two_path)
    out_path = tmp_path / "two_merged.root"
    sink = ROOT.RPageSinkFile("ntpl", str(out_path), ROOT.RNTupleWriteOptions())
    src = ROOT.Internal.RPageSource.Create("ntpl", str(two_path))
    try:
        assert bool(RNTupleMerger(sink).Merge([src])) is True
    finally:
        src.Close()

    rich_path = tmp_path / "proj_src.root"
    _write_rich_inspector_ntuple(rich_path)
    proj_out = tmp_path / "proj_out.root"
    sink2 = ROOT.RPageSinkFile("ntpl", str(proj_out), ROOT.RNTupleWriteOptions())
    src2 = ROOT.Internal.RPageSource.Create("ntpl", str(rich_path))
    try:
        assert bool(RNTupleMerger(sink2).Merge([src2])) is True
    finally:
        src2.Close()


def test_exporter_without_progress_bar_writes_pages_quietly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Clearing ``kShowProgressBar`` suppresses the stderr progress line on export."""
    path = tmp_path / "exp.root"
    _write_pyroot_ints(path, entries=2, name="ntpl")
    out_dir = tmp_path / "dumped"
    out_dir.mkdir()
    opts = RNTupleExporter.RPagesOptions()
    opts.fOutputPath = str(out_dir)
    opts.fFlags = 0
    src = ROOT.Internal.RPageSource.Create("ntpl", str(path))
    try:
        res = RNTupleExporter.ExportPages(src, opts)
        assert len(res.fExportedFileNames) == 1
        assert capsys.readouterr().err == ""
    finally:
        src.Close()
