"""Targeted coverage tests for RNTuple attributes, browsing, join tables and descriptors."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.ntuple.attributes import (
    UNCOMMITTED,
    RNTupleAttrError,
    RNTupleAttrPendingRange,
)
from xrdroot.pyroot.ntuple.browsing import BrowseRNTuple, RNTuple
from xrdroot.pyroot.ntuple.descriptor import (
    CloneDescriptorSchema,
    ENTupleStructure,
    RClusterDescriptor,
    RClusterDescriptorBuilder,
    RClusterGroupDescriptorBuilder,
    RColumnDescriptorBuilder,
    RExtraTypeInfoDescriptorBuilder,
    RFieldDescriptorBuilder,
    RNTupleAttrSetDescriptorBuilder,
    RNTupleDescriptorBuilder,
    RNTupleLocator,
    RNTupleLocatorObject64,
    _add_alias,
    _BuiltField,
    _Range,
    _synthetic_pages,
    kInvalidNTupleIndex,
)
from xrdroot.pyroot.ntuple.join import RNTupleJoinTable
from xrdroot.pyroot.ntuple.model import (
    RException,
    RField,
    RNTupleModel,
    RStreamerField,
    _RValueError,
)
from xrdroot.pyroot.ntuple.reading import RNTupleReader, RPageSourceFile
from xrdroot.pyroot.ntuple.views import kInvalidDescriptorId


def _make_field(
    field_id: int,
    name: str = "",
    parent: int = kInvalidDescriptorId,
    structure: int = ENTupleStructure.kPlain,
    type_name: str = "std::int32_t",
) -> Any:
    """Build a valid field descriptor with the requested id, name and parent."""
    builder = RFieldDescriptorBuilder()
    builder.FieldId(field_id).FieldName(name).Structure(structure).TypeName(type_name)
    if parent != kInvalidDescriptorId:
        builder.ParentId(parent)
    return builder.MakeDescriptor().Unwrap()


def _make_column(
    logical: int,
    physical: int,
    field_id: int,
    index: int = 0,
    rep: int = 0,
    col_type: int = 12,
    bits: int = 32,
    first: int = 0,
) -> Any:
    """Build a valid column descriptor with explicit placement and storage width."""
    builder = RColumnDescriptorBuilder()
    builder.LogicalColumnId(logical).PhysicalColumnId(physical).FieldId(field_id)
    builder.Index(index).RepresentationIndex(rep).Type(col_type).BitsOnStorage(bits)
    builder.FirstElementIndex(first)
    return builder.MakeDescriptor().Unwrap()


def _base_builder() -> RNTupleDescriptorBuilder:
    """A versioned descriptor builder containing field zero and one integer field."""
    builder = RNTupleDescriptorBuilder()
    builder.SetVersionForWriting().SetNTuple("ntpl", "desc")
    builder.AddField(_make_field(0, "", structure=ENTupleStructure.kRecord, type_name=""))
    builder.AddField(_make_field(1, "x", parent=0))
    builder.AddFieldLink(0, 1).ThrowOnError()
    return builder


def _write_simple_ntuple(path: Path, description: str = "desc") -> None:
    """Write a two-entry RNTuple with integer fields and a float field."""
    model = RNTupleModel.Create()
    model.SetDescription(description)
    run = model.MakeField["std::int32_t"]("run")
    event = model.MakeField["std::int32_t"]("event")
    val = model.MakeField["float"]("val")
    with ROOT.RNTupleWriter.Recreate(model, "ntpl", str(path)) as writer:
        run[0], event[0], val[0] = 1, 10, 1.5
        writer.Fill()
        run[0], event[0], val[0] = 1, 20, 2.5
        writer.Fill()


# ---------------------------------------------------------------------------
# attributes.py
# ---------------------------------------------------------------------------


def test_pending_range_taken_and_abandoned_warns_only_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    taken = RNTupleAttrPendingRange(0, object())
    taken._taken()
    assert not taken.IsValid()
    taken.__del__()
    assert capsys.readouterr().err == ""

    dropped = RNTupleAttrPendingRange(0, object())
    dropped.__del__()
    assert UNCOMMITTED in capsys.readouterr().err
    dropped._abandoned()
    assert capsys.readouterr().err == ""


def test_attribute_writer_refuses_projected_and_streamer_models(tmp_path: Path) -> None:
    main = RNTupleModel.Create()
    main.MakeField["int"]("x")
    with ROOT.RNTupleWriter.Recreate(main, "ntpl", str(tmp_path / "refuse.root")) as writer:
        projected = RNTupleModel.Create()
        projected.MakeField["int"]("a")
        projected.AddProjectedField(RField["int"]("b"), lambda _name: "a").ThrowOnError()
        with pytest.raises(RNTupleAttrError, match="projected fields"):
            writer.CreateAttributeSet(projected, "Proj")

        streamed = RNTupleModel.Create()
        streamed.AddField(RStreamerField("obj", "TNamed"))
        with pytest.raises(RNTupleAttrError, match="Streamer field"):
            writer.CreateAttributeSet(streamed, "Streamed")


def test_closing_writer_warns_for_uncommitted_attribute_ranges(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main = RNTupleModel.Create()
    main.MakeField["int"]("x")
    writer = ROOT.RNTupleWriter.Recreate(main, "ntpl", str(tmp_path / "pending.root"))
    runs = RNTupleModel.Create()
    runs.MakeField["int"]("run")
    attrs = writer.CreateAttributeSet(runs, "Runs")
    pending = attrs.BeginRange()
    writer.Fill()
    writer._destruct()
    assert UNCOMMITTED in capsys.readouterr().err
    pending._taken()


def test_attribute_entry_iterable_repr_and_unfiltered_query(tmp_path: Path) -> None:
    path = tmp_path / "attrs.root"
    main = RNTupleModel.Create()
    main.MakeField["int"]("x")
    with ROOT.RNTupleWriter.Recreate(main, "ntpl", str(path)) as writer:
        runs = RNTupleModel.Create()
        run = runs.MakeField["int"]("run")
        attrs = writer.CreateAttributeSet(runs, "Runs")
        pending = attrs.BeginRange()
        writer.Fill()
        run[0] = 7
        attrs.CommitRange(pending)
    reader = RNTupleReader.Open("ntpl", str(path))
    attr_reader = reader.OpenAttributeSet("Runs")
    all_entries = attr_reader.GetAttributes()
    assert repr(all_entries) == "<range of 1 attribute entries>"
    assert list(all_entries) == [0]
    assert list(attr_reader.GetAttributes(0)) == [0]
    assert list(attr_reader.GetAttributesContainingRange(1, 1)) == []


# ---------------------------------------------------------------------------
# browsing.py
# ---------------------------------------------------------------------------


def test_rntuple_anchor_exposes_class_repr_contains_description_model_and_version(
    tmp_path: Path,
) -> None:
    path = tmp_path / "browse.root"
    _write_simple_ntuple(path, description="sample")
    tfile = ROOT.TFile.Open(str(path))
    try:
        anchor = tfile.Get("ntpl")
        assert RNTuple.Class().GetName() == "ROOT::RNTuple"
        assert "ntpl" in repr(anchor)
        assert "run" in anchor and 123 not in anchor
        assert anchor.GetDescription() == "sample"
        assert anchor.GetModel().GetFieldNames() == ["run", "event", "val"]
        assert RNTuple.GetCurrentVersion() > 0
        assert len(anchor) == 2 and anchor.name == "ntpl"
    finally:
        tfile.Close()
    blank = RNTuple.__new__(RNTuple)
    with pytest.raises(AttributeError):
        _ = blank._ntuple


def test_browse_rntuple_adds_anchor_and_top_level_fields(tmp_path: Path) -> None:
    path = tmp_path / "browser.root"
    _write_simple_ntuple(path)
    seen: list[tuple[Any, str, int]] = []

    class _Browser:
        def Add(self, obj: Any, name: str, check: int) -> None:
            seen.append((obj, name, check))

    tfile = ROOT.TFile.Open(str(path))
    try:
        anchor = tfile.Get("ntpl")
        BrowseRNTuple(anchor, _Browser())
    finally:
        tfile.Close()
    assert [name for _obj, name, _chk in seen] == ["ntpl", "run", "event", "val"]


# ---------------------------------------------------------------------------
# join.py
# ---------------------------------------------------------------------------


def test_join_table_indexes_page_source_and_reader_keys(tmp_path: Path) -> None:
    path = tmp_path / "join.root"
    _write_simple_ntuple(path)

    class _Cell:
        def __init__(self, value: int) -> None:
            self.value = value

    table = RNTupleJoinTable.Create(["run", "event"])
    assert repr(table) == "<RNTupleJoinTable on run, event>"
    source = RPageSourceFile.Create("ntpl", str(path))
    table.Add(source)
    assert table.GetEntryIndex([1, 10]) == 0
    assert table.GetEntryIndex([_Cell(1), _Cell(20)]) == 1
    assert table.GetEntryIndex([9, 99]) == kInvalidNTupleIndex

    direct = RNTupleJoinTable.Create(["run"])
    direct.Add(RNTupleReader.Open("ntpl", str(path)))
    assert direct.GetEntryIndex([1]) == 0


def test_join_table_refuses_missing_non_integral_and_wrong_key_count(tmp_path: Path) -> None:
    path = tmp_path / "join_bad.root"
    _write_simple_ntuple(path)
    reader = RNTupleReader.Open("ntpl", str(path))
    with pytest.raises(RException, match="not in the RNTuple"):
        RNTupleJoinTable.Create(["missing"]).Add(reader)
    with pytest.raises(RException, match="only integral types are allowed"):
        RNTupleJoinTable.Create(["val"]).Add(reader)
    table = RNTupleJoinTable.Create(["run"])
    with pytest.raises(RException, match="number of value pointers must match"):
        table.GetEntryIndex([1, 2])


# ---------------------------------------------------------------------------
# descriptor.py — locators, attribute sets, ranges, fields, columns
# ---------------------------------------------------------------------------


def test_locator_object64_and_locator_conversions_hash_and_repr() -> None:
    obj = RNTupleLocatorObject64(0x1FF)
    assert obj == RNTupleLocatorObject64(0x1FF) and obj != 0x1FF
    assert repr(obj) == "<RNTupleLocatorObject64 511>"

    loc = RNTupleLocator()
    loc.SetPosition(42)
    assert loc.GetPosition["ROOT::RNTupleLocatorObject64"]() == RNTupleLocatorObject64(42)
    loc.SetPosition(obj)
    assert loc.GetPosition["std::uint8_t"]() == 0xFF
    assert loc.GetPosition["ROOT::RNTupleLocatorObject64"]() == obj
    assert isinstance(hash(loc), int) and "RNTupleLocator" in repr(loc)


def test_attr_set_descriptor_builder_refusals_unwrap_hash_and_repr() -> None:
    builder = RNTupleAttrSetDescriptorBuilder()
    assert not builder.MoveDescriptor()
    builder.Name("Runs")
    assert not builder.MoveDescriptor()
    builder.AnchorLength(16)
    bad_loc = RNTupleLocator()
    bad_loc.SetType(RNTupleLocator.kTypeUnknown)
    builder.AnchorLocator(bad_loc)
    assert not builder.MoveDescriptor()

    builder.AnchorLocator(RNTupleLocator())
    assert builder.Unwrap().GetName() == "Runs"
    built = builder.MoveDescriptor().Unwrap()
    assert (built == "other") is False
    assert isinstance(hash(built), int) and "Runs" in repr(built)


def test_descriptor_iterator_position_private_attribute_and_range_repr() -> None:
    field = _make_field(1, "x", parent=0)
    span = _Range([field])
    assert repr(span) == "<range of 1 descriptors>"
    assert span[0] is field and span.end()._position == 1
    it = span.begin()
    assert it._position == 0 and it.GetFieldName() == "x"
    with pytest.raises(AttributeError):
        _ = it._private


def test_built_field_equality_repr_and_from_field_builder() -> None:
    field = _make_field(1, "x", parent=0)
    field.links.append(2)
    assert field.GetLinkIds() == [2]
    assert (field == "other") is False and field == field.Clone()
    assert "RFieldDescriptor" in repr(field)

    from_real = RFieldDescriptorBuilder.FromField(RField["int"]("a"))
    from_real.FieldId(1).NRepetitions(3).TypeChecksum(None).TypeChecksum(9).IsSoACollection(False)
    assert from_real.Unwrap().GetNRepetitions() == 3

    class _MinimalField:
        GetFieldName = lambda self: "m"  # noqa: E731
        GetDescription = lambda self: ""  # noqa: E731
        GetTypeName = lambda self: "int"  # noqa: E731
        GetTypeAlias = lambda self: ""  # noqa: E731
        GetStructure = lambda self: ENTupleStructure.kPlain  # noqa: E731

    assert RFieldDescriptorBuilder.FromField(_MinimalField()).Unwrap().GetFieldVersion() == 0


def test_field_descriptor_builder_refusals_and_invalid_names() -> None:
    assert not RFieldDescriptorBuilder().MakeDescriptor()
    assert not RFieldDescriptorBuilder().FieldId(1).MakeDescriptor()
    soa_bad = RFieldDescriptorBuilder().FieldId(1).Structure(ENTupleStructure.kPlain)
    assert not soa_bad.IsSoACollection(True).MakeDescriptor()

    for bad_name in ("a.b", "a\nb", ""):
        builder = RFieldDescriptorBuilder().FieldId(1).ParentId(0)
        builder.Structure(ENTupleStructure.kPlain).FieldName(bad_name)
        assert not builder.MakeDescriptor()


def test_column_descriptor_builder_getters_suppressed_and_refusals() -> None:
    assert not RColumnDescriptorBuilder().MakeDescriptor()
    assert not RColumnDescriptorBuilder().LogicalColumnId(0).MakeDescriptor()
    assert not RColumnDescriptorBuilder().LogicalColumnId(0).PhysicalColumnId(0).MakeDescriptor()
    bad_bits = RColumnDescriptorBuilder().LogicalColumnId(0).PhysicalColumnId(0).FieldId(1)
    assert not bad_bits.Type(12).BitsOnStorage(7).MakeDescriptor()

    col_b = RColumnDescriptorBuilder().LogicalColumnId(2).PhysicalColumnId(2).FieldId(1)
    col_b.Index(0).Type(12).BitsOnStorage(32).FirstElementIndex(5).SetSuppressedDeferred()
    col_b.ValueRange(0.0, 1.0)
    assert (col_b.GetLogicalId(), col_b.GetPhysicalId(), col_b.GetIndex()) == (2, 2, 0)
    assert (col_b.GetType(), col_b.GetValueRange()) == (12, (0.0, 1.0))
    assert "RColumnDescriptor" in repr(col_b.Unwrap())


# ---------------------------------------------------------------------------
# descriptor.py — clusters, deferred columns, suppressed representations
# ---------------------------------------------------------------------------


def test_cluster_range_page_info_and_page_range_helpers() -> None:
    cr = RClusterDescriptor.RColumnRange(0, 1, 2)
    cr.SetPhysicalColumnId(3)
    cr.IncrementFirstElementIndex(4)
    cr.SetCompressionSettings(101)
    assert (cr.GetPhysicalColumnId(), cr.GetFirstElementIndex()) == (3, 5)
    assert (cr == "other") is False

    info = RClusterDescriptor.RPageInfo(2)
    info.SetLocator(RNTupleLocator())
    assert (info == "other") is False

    pr1 = RClusterDescriptor.RPageRange(3, [info])
    pr2 = RClusterDescriptor.RPageRange(3, [info])
    assert (pr1 == "other") is False and pr1 == pr2


def test_cluster_builder_extended_columns_deferred_and_synthetic_pages() -> None:
    plain_desc = _base_builder().MoveDescriptor()
    cb_plain = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(4)
    assert cb_plain.AddExtendedColumnRanges(plain_desc) is cb_plain
    assert cb_plain.Unwrap().GetId() == 0

    builder = _base_builder()
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0))
    builder.BeginHeaderExtension()
    builder.AddField(_make_field(2, "rec", parent=0, structure=ENTupleStructure.kRecord))
    builder.AddFieldLink(0, 2).ThrowOnError()
    builder.AddField(_make_field(3, "sub", parent=2))
    builder.AddFieldLink(2, 3).ThrowOnError()
    builder.AddColumn(_make_column(1, 1, 3, index=0, rep=0, first=10))
    sup_col = RColumnDescriptorBuilder().LogicalColumnId(2).PhysicalColumnId(2).FieldId(3)
    sup_col.Index(0).RepresentationIndex(1).Type(12).BitsOnStorage(32).FirstElementIndex(10)
    builder.AddColumn(sup_col.SetSuppressedDeferred().MakeDescriptor().Unwrap()).ThrowOnError()
    desc = builder.MoveDescriptor()

    cb = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(4)
    cb.MarkSuppressedColumnRange(0).ThrowOnError()
    cb.AddExtendedColumnRanges(desc)
    assert cb.GetColumnRange(1).GetNElements() == 4
    assert cb.GetColumnRange(2).GetNElements() == 4 and cb.GetColumnRange(2).IsSuppressed()

    neg_range = RClusterDescriptor.RColumnRange(1, 0, -1)
    with pytest.raises(_RValueError, match="shrink RPageRange"):
        _synthetic_pages(RClusterDescriptor, 1, neg_range, 32)


def test_suppressed_column_commit_skips_other_index_missing_and_suppressed() -> None:
    builder = _base_builder()
    # Cardinality 2 (index 0 and 1), 3 representations (rep 0, 1, 2).
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0)).ThrowOnError()
    builder.AddColumn(_make_column(1, 1, 1, index=1, rep=0)).ThrowOnError()
    builder.AddColumn(_make_column(2, 2, 1, index=0, rep=1)).ThrowOnError()
    builder.AddColumn(_make_column(3, 3, 1, index=1, rep=1)).ThrowOnError()
    builder.AddColumn(_make_column(4, 4, 1, index=0, rep=2)).ThrowOnError()
    builder.AddColumn(_make_column(5, 5, 1, index=1, rep=2)).ThrowOnError()
    desc = builder.MoveDescriptor()

    cb = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(3)
    pages1 = RClusterDescriptor.RPageRange(1, [RClusterDescriptor.RPageInfo(3)])
    cb.CommitColumnRange(1, 0, None, pages1).ThrowOnError()
    cb.MarkSuppressedColumnRange(2).ThrowOnError()
    cb.MarkSuppressedColumnRange(4).ThrowOnError()
    # col 0 missing (hits absent continue), col 1 wrong index (hits index continue),
    # col 4 suppressed (hits suppressed continue) -> fails to find non-suppressed rep.
    assert not cb.CommitSuppressedColumnRanges(desc)

    pages0 = RClusterDescriptor.RPageRange(0, [RClusterDescriptor.RPageInfo(3)])
    cb.CommitColumnRange(0, 0, None, pages0).ThrowOnError()
    assert cb.CommitSuppressedColumnRanges(desc)


# ---------------------------------------------------------------------------
# descriptor.py — cluster groups, extra type infos, header extension
# ---------------------------------------------------------------------------


def test_cluster_group_unwrap_and_extra_type_info_descriptor() -> None:
    gb = RClusterGroupDescriptorBuilder().ClusterGroupId(7)
    assert gb.Unwrap().GetId() == 7

    eb = RExtraTypeInfoDescriptorBuilder().ContentId(1).TypeVersion(2).TypeName("T").Content("c")
    assert eb.Unwrap().GetTypeName() == "T"
    info1 = eb.MoveDescriptor().Unwrap()
    info2 = (
        RExtraTypeInfoDescriptorBuilder()
        .ContentId(1)
        .TypeVersion(2)
        .TypeName("T")
        .Content("c")
        .MoveDescriptor()
        .Unwrap()
    )
    assert (info1.GetContentId(), info1.GetTypeVersion()) == (1, 2)
    assert (info1.GetTypeName(), info1.GetContent()) == ("T", "c")
    assert (info1 == "other") is False and info1 == info2


def test_header_extension_tracks_extended_fields_columns_and_top_most() -> None:
    builder = _base_builder()
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0)).ThrowOnError()
    builder.BeginHeaderExtension()
    builder.AddField(_make_field(2, "ext", parent=0, structure=ENTupleStructure.kRecord))
    builder.AddFieldLink(0, 2).ThrowOnError()
    builder.AddField(_make_field(3, "leaf", parent=2))
    builder.AddFieldLink(2, 3).ThrowOnError()
    builder.AddColumn(_make_column(1, 1, 3, index=0, rep=0)).ThrowOnError()
    builder.AddColumn(_make_column(2, 2, 1, index=0, rep=1)).ThrowOnError()
    builder.AddColumn(_make_column(3, 0, 1, index=0, rep=2)).ThrowOnError()
    desc = builder.MoveDescriptor()

    ext = desc.GetHeaderExtension()
    assert ext is not None
    assert (ext.GetNFields(), ext.GetNLogicalColumns(), ext.GetNPhysicalColumns()) == (2, 3, 2)
    assert ext.GetExtendedColumnRepresentations() == [2, 3]
    assert ext.ContainsField(2) and ext.ContainsExtendedColumnRepresentation(2)
    assert ext.GetTopMostFields(desc) == [2]


# ---------------------------------------------------------------------------
# descriptor.py — descriptor builder validations and alias shifting
# ---------------------------------------------------------------------------


def test_descriptor_builder_version_sizes_and_link_refusals() -> None:
    with pytest.raises(_RValueError, match="unsupported RNTuple epoch"):
        RNTupleDescriptorBuilder().SetVersion(2, 0, 0, 0)

    builder = _base_builder()
    builder.SetOnDiskHeaderSize(64).AddToOnDiskFooterSize(32)
    builder.AddField(_make_field(2, "y"))
    assert not builder.AddFieldLink(99, 1)
    assert not builder.AddFieldLink(0, 99)
    assert not builder.AddFieldLink(1, 0)
    assert not builder.AddFieldLink(2, 1)
    assert not builder.AddFieldLink(2, 2)

    desc = builder.MoveDescriptor()
    assert (desc.GetOnDiskHeaderSize(), desc.GetOnDiskFooterSize()) == (64, 32)
    assert desc.GetVersion() > 0


def test_descriptor_builder_projection_refusals() -> None:
    builder = _base_builder()
    builder.AddField(_make_field(2, "p1", parent=0))
    builder.AddField(_make_field(3, "p2", parent=0))
    assert not builder.AddFieldProjection(99, 2)
    assert not builder.AddFieldProjection(1, 99)
    assert not builder.AddFieldProjection(1, 0)
    assert not builder.AddFieldProjection(1, 1)
    builder.AddFieldProjection(1, 2).ThrowOnError()
    assert not builder.AddFieldProjection(2, 3)
    assert not builder.AddFieldProjection(3, 2)


def test_descriptor_builder_column_refusals() -> None:
    builder = _base_builder()
    assert not builder.AddColumn(_make_column(0, 0, 99))
    assert not builder.AddColumn(_make_column(1, 0, 1))
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0)).ThrowOnError()
    assert not builder.AddColumn(_make_column(1, 0, 1, index=0, rep=0))
    assert not builder.AddColumn(_make_column(1, 1, 1, index=2, rep=0))
    assert not builder.AddColumn(_make_column(1, 1, 1, index=0, rep=2))
    builder.AddColumn(_make_column(1, 1, 1, index=0, rep=1)).ThrowOnError()
    assert not builder.AddColumn(_make_column(2, 2, 1, index=1, rep=1))


def test_descriptor_builder_cluster_clash_shift_aliases_and_validation() -> None:
    empty = RNTupleDescriptorBuilder()
    empty.ShiftAliasColumns(5)
    assert not empty.EnsureValidDescriptor()
    empty.SetVersionForWriting().SetNTuple("bad.name")
    assert not empty.EnsureValidDescriptor()

    builder = _base_builder()
    builder.AddField(_make_field(2, "alias_f", parent=0))
    builder.AddFieldLink(0, 2).ThrowOnError()
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0)).ThrowOnError()
    builder.AddColumn(_make_column(1, 0, 2, index=0, rep=0)).ThrowOnError()
    builder.ShiftAliasColumns(3)
    assert builder.GetDescriptor().GetFieldDescriptor(2).GetLogicalColumnIds() == [4]

    c0 = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(1).MoveDescriptor()
    builder.AddCluster(c0.Unwrap())
    c0_dup = (
        RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(1).NEntries(1).MoveDescriptor()
    )
    with pytest.raises(_RValueError, match="cluster id clash"):
        builder.AddCluster(c0_dup.Unwrap())


# ---------------------------------------------------------------------------
# descriptor.py — CloneDescriptorSchema and _BuiltDescriptor queries
# ---------------------------------------------------------------------------


def test_clone_descriptor_schema_copies_aliases_and_header_extension(tmp_path: Path) -> None:
    proj_path = tmp_path / "proj.root"
    model = RNTupleModel.Create()
    x = model.MakeField["std::int32_t"]("x")
    model.AddProjectedField(RField["std::int32_t"]("px"), lambda _name: "x").ThrowOnError()
    with ROOT.RNTupleWriter.Recreate(model, "ntpl", str(proj_path)) as writer:
        x[0] = 5
        writer.Fill()
    proj_desc = RNTupleReader.Open("ntpl", str(proj_path)).GetDescriptor()
    cloned_proj = CloneDescriptorSchema(proj_desc)
    assert cloned_proj.GetName() == "ntpl" and cloned_proj.GetHeaderExtension() is None
    assert cloned_proj.GetNLogicalColumns() > cloned_proj.GetNPhysicalColumns()

    _add_alias(RNTupleDescriptorBuilder(), [], 99, 1)

    ext_file = Path("tests/data/rntuple/test_extension_columns_rntuple_v1-0-0-0.root")
    ext_desc = RNTupleReader.Open("ntuple", str(ext_file)).GetDescriptor()
    cloned_ext = CloneDescriptorSchema(ext_desc)
    assert cloned_ext.GetHeaderExtension() is not None


def test_built_descriptor_queries_clusters_features_and_sorting() -> None:
    builder = _base_builder()
    builder.AddField(_make_field(2, "y", parent=0))
    builder.AddFieldLink(0, 2).ThrowOnError()
    builder.AddColumn(_make_column(0, 0, 1, index=0, rep=0)).ThrowOnError()
    c0 = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(2).MoveDescriptor()
    builder.AddCluster(c0.Unwrap())
    g0 = RClusterGroupDescriptorBuilder().ClusterGroupId(0).NClusters(1).MoveDescriptor().Unwrap()
    builder.AddClusterGroup(g0)
    desc = builder.MoveDescriptor()

    with pytest.raises(_RValueError, match="no cluster group"):
        desc.GetClusterGroupDescriptor(99)
    assert len(desc.GetClusterGroupIterable()) == 1
    assert not desc.AddClusterGroupDetails(0, [desc.GetClusterDescriptor(0)])
    assert desc.FindLogicalColumnId(99, 0) == kInvalidDescriptorId
    assert desc.FindLogicalColumnId(1, 0, 5) == kInvalidDescriptorId
    with pytest.raises(_RValueError, match="no field"):
        desc.GetFieldDescriptor(99)
    with pytest.raises(_RValueError, match="no column"):
        desc.GetColumnDescriptor(99)
    sorted_ids = [f.GetId() for f in desc.GetTopLevelFields(lambda a, b: a > b)]
    assert sorted_ids == [2, 1]
    assert len(desc.GetColumnIterable()) == 1 and len(desc.GetColumnIterable(99)) == 0

    desc._features.add(64)
    with pytest.raises(_RValueError, match="invalid feature flag"):
        desc.GetFeatureFlags()


def test_built_descriptor_type_normalisation_next_cluster_find_field_and_eq() -> None:
    builder = _base_builder()
    builder.SetVersion(1, 0, 0, 0)
    c0 = RClusterDescriptorBuilder().ClusterId(0).FirstEntryIndex(0).NEntries(2).MoveDescriptor()
    c1 = RClusterDescriptorBuilder().ClusterId(1).FirstEntryIndex(2).NEntries(2).MoveDescriptor()
    builder.AddCluster(c0.Unwrap()).AddCluster(c1.Unwrap())
    desc = builder.MoveDescriptor()

    tpl = _BuiltField()
    tpl.type = "Foo<Bar<int> >"
    assert desc.GetTypeNameForComparison(tpl) == "Foo<Bar<std::int32_t>>"
    newer = _base_builder().SetVersion(1, 0, 0, 1).MoveDescriptor()
    assert newer.GetTypeNameForComparison(tpl) == "Foo<Bar<int> >"

    assert desc.FindNextClusterId(99) == kInvalidNTupleIndex
    assert desc.FindNextClusterId(0) == 1
    assert desc.FindNextClusterId(1) == kInvalidNTupleIndex
    with pytest.raises(KeyError, match="no cluster"):
        desc.GetClusterDescriptor(99)
    assert desc.FindFieldId("x", parent=99) == kInvalidDescriptorId
    assert (desc == "other") is False and desc == desc.Clone()
