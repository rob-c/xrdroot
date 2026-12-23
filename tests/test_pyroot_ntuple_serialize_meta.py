"""A whole header, footer and page list, and the descriptors they are made from.

ROOT's unit test writes a descriptor it built by hand into the bytes of a file's metadata
and reads it back, and asks the descriptor layer what each piece refuses; this asks the
same of the same functions, so that a schema, a cluster or a group that stops being ROOT's
is caught here as well as there. `ntuple_serialize`'s own cases are the byte-level ones.
"""

from __future__ import annotations

import numpy
import pytest
from pycxx.std.objects import array

from xrdroot.pyroot.ntuple.descriptor import (
    ENTupleStructure,
    RClusterDescriptor,
    RClusterDescriptorBuilder,
    RClusterGroupDescriptorBuilder,
    RColumnDescriptorBuilder,
    RExtraTypeInfoDescriptorBuilder,
    RFieldDescriptorBuilder,
    RNTupleDescriptorBuilder,
    RNTupleLocator,
)
from xrdroot.pyroot.ntuple.model import ENTupleColumnType, RException
from xrdroot.pyroot.ntuple.serialize import EDescriptorDeserializeMode
from xrdroot.pyroot.ntuple.serialize import RNTupleSerializer as S
from xrdroot.pyroot.ntuple.views import kInvalidDescriptorId

PLAIN, RECORD = ENTupleStructure.kPlain, ENTupleStructure.kRecord


def a_builder(name="ntpl"):
    """A descriptor builder that writes this library's format version, as ROOT's tests do."""
    builder = RNTupleDescriptorBuilder()
    builder.SetVersionForWriting()
    builder.SetNTuple(name, "")
    return builder


def a_zero_field(builder):
    """The field every RNTuple has: the record nothing holds, which a header does not hold."""
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(0)
        .FieldName("")
        .Structure(RECORD)
        .MakeDescriptor()
        .Unwrap()
    )
    return builder


def a_column(builder, logical, physical, field, bits, kind, index=0, rep=0):
    """One column of a field, as a macro adds it to a descriptor it builds by hand."""
    return builder.AddColumn(
        RColumnDescriptorBuilder()
        .LogicalColumnId(logical)
        .PhysicalColumnId(physical)
        .FieldId(field)
        .BitsOnStorage(bits)
        .Type(kind)
        .Index(index)
        .RepresentationIndex(rep)
        .MakeDescriptor()
        .Unwrap()
    )


def a_page_range(physical, *pages):
    """``RClusterDescriptor::RPageRange``: one column's pages, each (elements, position[, sum])."""
    pages_ = RPageRangeBuilder(physical)
    for page in pages:
        pages_.Add(*page)
    return pages_.range


# --- the descriptor a header is written from -------------------------------------------


class RPageRangeBuilder:
    """The pages of one column in one cluster, as a test that builds a descriptor makes them."""

    def __init__(self, physical):
        self.range = RClusterDescriptor.RPageRange()
        self.range.SetPhysicalColumnId(physical)

    def Add(self, elements, position, checksum=False):
        info = RClusterDescriptor.RPageInfo()
        info.SetNElements(elements)
        info.GetLocator().SetPosition(position)
        info.SetHasChecksum(checksum)
        self.range.GetPageInfos().emplace_back(info)
        return self


def test_a_header_of_an_empty_schema_is_written_and_read_back():
    builder = a_zero_field(a_builder())
    desc = builder.MoveDescriptor()
    counted = S.SerializeHeader(None, desc).Unwrap()
    assert counted.GetHeaderSize() > 0
    buffer = numpy.zeros(counted.GetHeaderSize(), dtype=numpy.uint8)
    written = S.SerializeHeader(buffer, desc).Unwrap()
    assert written.GetHeaderSize() == counted.GetHeaderSize()
    assert written.GetHeaderXxHash3() != 0

    reader = a_builder("ntpl")
    assert S.DeserializeHeader(buffer, written.GetHeaderSize(), reader)
    back = reader.MoveDescriptor()
    assert back.GetName() == "ntpl"
    assert back.GetNFields() == 1


def test_a_header_keeps_a_projected_fields_alias_and_the_column_it_reads():
    builder = a_zero_field(a_builder())
    for field_id, name in ((42, "pt"), (24, "ptAlias")):
        builder.AddField(
            RFieldDescriptorBuilder()
            .FieldId(field_id)
            .FieldName(name)
            .Structure(PLAIN)
            .MakeDescriptor()
            .Unwrap()
        )
    builder.AddFieldLink(0, 42)
    builder.AddFieldLink(0, 24)
    builder.AddFieldProjection(42, 24)
    a_column(builder, 23, 23, 42, 32, ENTupleColumnType.kReal32)
    a_column(builder, 100, 23, 24, 32, ENTupleColumnType.kReal32)

    desc = builder.MoveDescriptor()
    size = S.SerializeHeader(None, desc).Unwrap().GetHeaderSize()
    buffer = numpy.zeros(size, dtype=numpy.uint8)
    context = S.SerializeHeader(buffer, desc).Unwrap()
    reader = a_builder("ntpl")
    assert S.DeserializeHeader(buffer, context.GetHeaderSize(), reader)

    back = reader.MoveDescriptor()
    alias = back.FindFieldId("ptAlias")
    column = back.FindLogicalColumnId(alias, 0, 0)
    assert back.GetColumnDescriptor(column).IsAliasColumn()
    plain = back.FindFieldId("pt")
    assert back.FindLogicalColumnId(plain, 0, 0) == back.GetColumnDescriptor(column).GetPhysicalId()
    assert back.GetFieldDescriptor(alias).IsProjectedField()
    assert back.GetFieldDescriptor(alias).GetProjectionSourceId() == plain
    assert not back.GetFieldDescriptor(plain).IsProjectedField()


def test_a_field_structure_this_format_does_not_write_is_refused():
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder().FieldId(7).FieldName("odd").Structure(6).MakeDescriptor().Unwrap()
    )
    builder.AddFieldLink(0, 7)
    with pytest.raises(RException, match="unexpected field structure type"):
        S.SerializeHeader(None, builder.MoveDescriptor())


def test_a_column_of_a_type_this_format_has_not_is_refused_in_a_header():
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(7)
        .FieldName("odd")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 7)
    a_column(builder, 3, 3, 7, 32, 0x99)
    with pytest.raises(RException, match="unexpected column type"):
        S.SerializeHeader(None, builder.MoveDescriptor())


def test_a_feature_flag_no_header_can_hold_is_refused():
    builder = a_zero_field(a_builder())
    builder.SetFeature(63)
    with pytest.raises(RException, match="out of bounds"):
        S.SerializeHeader(None, builder.MoveDescriptor())


def test_a_feature_flag_on_a_word_boundary_is_refused_by_the_descriptor():
    builder = a_zero_field(a_builder())
    with pytest.raises(RException, match="invalid feature flag: 64"):
        builder.SetFeature(64)


def test_the_feature_flags_of_a_descriptor_are_words_with_the_bit_its_number_names():
    builder = a_zero_field(a_builder())
    builder.SetFeature(1)
    builder.SetFeature(70)
    assert builder.MoveDescriptor().GetFeatureFlags() == [2, 0 | (1 << 6)]


# --- a footer, its groups and its attribute sets ---------------------------------------


def a_descriptor_with_one_cluster():
    """A descriptor with one field, one column, one cluster of 100 entries and a group."""
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(42)
        .FieldName("tag")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 42)
    a_column(builder, 17, 17, 42, 16, ENTupleColumnType.kInt16)

    cluster = RClusterDescriptorBuilder()
    cluster.ClusterId(84).FirstEntryIndex(0).NEntries(100)
    assert cluster.CommitColumnRange(17, 0, 100, a_page_range(17, (40, 7000, True), (60, 8000)))
    builder.AddCluster(cluster.MoveDescriptor().Unwrap())

    group = RClusterGroupDescriptorBuilder()
    locator = RNTupleLocator()
    locator.SetPosition(1337)
    locator.SetNBytesOnStorage(42)
    group.ClusterGroupId(256).PageListLength(137).PageListLocator(locator).NClusters(1).EntrySpan(
        100
    )
    builder.AddClusterGroup(group.MoveDescriptor().Unwrap())
    return builder


def a_descriptor_with_one_group_summary():
    """The same descriptor without its cluster's details: what a header and a footer hold."""
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(42)
        .FieldName("tag")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 42)
    a_column(builder, 17, 17, 42, 16, ENTupleColumnType.kInt16)
    group = RClusterGroupDescriptorBuilder()
    locator = RNTupleLocator()
    locator.SetPosition(1337)
    locator.SetNBytesOnStorage(42)
    group.ClusterGroupId(256).PageListLength(137).PageListLocator(locator).NClusters(1).EntrySpan(
        100
    )
    builder.AddClusterGroup(group.MoveDescriptor().Unwrap())
    return builder


def a_cluster_of_one_hundred_entries():
    """One cluster of 100 entries over the column the group's descriptor declares."""
    cluster = RClusterDescriptorBuilder()
    cluster.ClusterId(84).FirstEntryIndex(0).NEntries(100)
    assert cluster.CommitColumnRange(17, 0, 505, a_page_range(17, (40, 7000, True), (60, 8000)))
    return cluster.MoveDescriptor().Unwrap()


def a_written_file(desc):
    """A descriptor written as a file writes it: its header, its page list and its footer."""
    context = S.SerializeHeader(None, desc).Unwrap()
    header = numpy.zeros(context.GetHeaderSize(), dtype=numpy.uint8)
    context = S.SerializeHeader(header, desc).Unwrap()
    clusters = [context.MapClusterId(cluster.GetId()) for cluster in desc.GetClusterIterable()]
    assert len(clusters) == desc.GetNClusters()
    context.MapClusterGroupId(256)
    size = S.SerializePageList(None, desc, clusters, context).Unwrap()
    pages = numpy.zeros(size, dtype=numpy.uint8)
    assert S.SerializePageList(pages, desc, clusters, context).Unwrap() == size
    size = S.SerializeFooter(None, desc, context).Unwrap()
    footer = numpy.zeros(size, dtype=numpy.uint8)
    assert S.SerializeFooter(footer, desc, context).Unwrap() == size
    return context, header, pages, footer


def _check_cluster_group(back):
    """Verify the deserialised cluster group summary before its page list is loaded."""
    assert back.GetNClusterGroups() == 1
    group = back.GetClusterGroupDescriptor(0)
    assert (group.GetMinEntry(), group.GetEntrySpan(), group.GetNClusters()) == (0, 100, 1)
    assert group.GetPageListLength() == 137
    assert group.GetPageListLocator().GetPosition["std::uint64_t"]() == 1337
    assert group.GetPageListLocator().GetNBytesOnStorage() == 42
    assert back.GetNClusters() == 1
    assert back.GetNActiveClusters() == 0


def _check_cluster_window(cluster):
    """Verify the deserialised cluster bounds and column range metadata."""
    assert (cluster.GetFirstEntryIndex(), cluster.GetNEntries()) == (0, 100)
    assert cluster.GetNBytesOnStorage() == 0
    assert cluster.GetColumnRangeIterable().size() == 1
    assert cluster.GetColumnRangeIterable().begin().GetPhysicalColumnId() == 0
    window = cluster.GetColumnRange(0)
    assert (window.GetNElements(), window.GetFirstElementIndex()) == (100, 0)


def _check_page_infos(infos):
    """Verify the page counts, storage positions and checksum flags of a page range."""
    assert len(infos) == 2
    assert (infos[0].GetNElements(), infos[0].GetLocator().GetPosition["std::uint64_t"]()) == (
        40,
        7000,
    )
    assert infos[0].HasChecksum()
    assert (infos[1].GetNElements(), infos[1].GetLocator().GetPosition["std::uint64_t"]()) == (
        60,
        8000,
    )
    assert not infos[1].HasChecksum()


def test_a_footer_keeps_its_cluster_group_and_the_page_list_it_describes():
    desc = a_descriptor_with_one_cluster().MoveDescriptor()
    context, header, pages, footer = a_written_file(desc)

    reader = a_builder("ntpl")
    assert S.DeserializeHeader(header, context.GetHeaderSize(), reader)
    assert S.DeserializeFooter(footer, len(footer), reader)
    back = reader.MoveDescriptor()
    _check_cluster_group(back)

    assert S.DeserializePageList(pages, len(pages), 0, back, EDescriptorDeserializeMode.kForReading)
    assert back.GetNActiveClusters() == 1
    cluster = back.GetClusterDescriptor(0)
    _check_cluster_window(cluster)
    _check_page_infos(cluster.GetPageRange(0).Clone().GetPageInfos())


def test_a_footer_of_another_header_is_refused():
    desc = a_descriptor_with_one_cluster().MoveDescriptor()
    context, header, _, footer = a_written_file(desc)
    other = a_zero_field(a_builder("other")).MoveDescriptor()
    builder = a_builder("ntpl")
    assert S.DeserializeHeader(header, context.GetHeaderSize(), builder)
    elsewhere = S.SerializeHeader(None, other).Unwrap()
    builder.SetOnDiskHeaderXxHash3(elsewhere.GetHeaderXxHash3() + 1)
    with pytest.raises(RException, match="XxHash-3 mismatch between header and footer"):
        S.DeserializeFooter(footer, len(footer), builder).Unwrap()


def test_a_page_list_of_another_header_is_refused():
    desc = a_descriptor_with_one_cluster().MoveDescriptor()
    context, header, pages, _ = a_written_file(desc)
    other = S.SerializeHeader(None, a_zero_field(a_builder("other")).MoveDescriptor()).Unwrap()
    reader = a_builder("ntpl")
    assert S.DeserializeHeader(header, context.GetHeaderSize(), reader)
    reader.SetOnDiskHeaderXxHash3(other.GetHeaderXxHash3() + 1)
    with pytest.raises(RException, match="XxHash-3 mismatch between header and page list"):
        S.DeserializePageList(pages, len(pages), 0, reader.GetDescriptor(),
                              EDescriptorDeserializeMode.kForReading).Unwrap()  # fmt: skip


def test_a_footer_that_asks_for_a_format_feature_this_reader_has_not_is_refused():
    envelope = array("unsigned char", 32)
    S.SerializeEnvelopePreamble(2, envelope)
    S.SerializeFeatureFlags([2], envelope[8:])
    S.SerializeEnvelopePostscript(envelope, 24).Unwrap()
    builder = a_builder()
    builder.SetOnDiskHeaderXxHash3(0)
    with pytest.raises(RException, match="unsupported format feature: 1"):
        S.DeserializeFooter(envelope, 32, builder).Unwrap()


def test_an_attribute_set_is_its_version_its_anchor_and_its_name():
    locator = RNTupleLocator()
    locator.SetPosition(128)
    builder = RNTupleAttrSetDescriptorBuilderForTest()
    builder.SchemaVersion(1, 0).AnchorLength(1024).AnchorLocator(locator).Name("AttrSetName")
    written = builder.MoveDescriptor().Unwrap()
    size = S.SerializeAttributeSet(written, None).Unwrap()
    buffer = numpy.zeros(size, dtype=numpy.uint8)
    assert S.SerializeAttributeSet(written, buffer).Unwrap() == size

    read = RNTupleAttrSetDescriptorBuilderForTest()
    assert S.DeserializeAttributeSet(buffer, size, read)
    assert written == read.MoveDescriptor().Unwrap()


def RNTupleAttrSetDescriptorBuilderForTest():
    from xrdroot.pyroot.ntuple.descriptor import RNTupleAttrSetDescriptorBuilder

    return RNTupleAttrSetDescriptorBuilder()


def test_an_attribute_set_frame_too_short_for_its_version_is_refused():
    header = array("unsigned char", 16)
    S.SerializeRecordFramePreamble(header)
    S.SerializeUInt32(1, header[8:])
    S.SerializeFramePostscript(header, 12).Unwrap()
    with pytest.raises(RException, match="record frame too short"):
        S.DeserializeAttributeSet(header, 16, RNTupleAttrSetDescriptorBuilderForTest()).Unwrap()


def test_a_footer_that_links_attribute_sets_announces_them_on_writing_and_reading(capsys):
    builder = a_zero_field(a_builder())
    locator = RNTupleLocator()
    locator.SetPosition(1)
    builder.AddAttributeSet(
        RNTupleAttrSetDescriptorBuilderForTest()
        .SchemaVersion(1, 0)
        .AnchorLength(16)
        .AnchorLocator(locator)
        .Name("attrs")
        .MoveDescriptor()
        .Unwrap()
    )
    desc = builder.MoveDescriptor()
    assert desc.GetNAttributeSets() == 1
    S.SerializeFooter(None, desc, S.SerializeHeader(None, desc).Unwrap()).Unwrap()
    assert "Attributes are experimental" in capsys.readouterr().err


# --- clusters made by hand -------------------------------------------------------------


def test_a_cluster_refuses_a_page_range_of_another_column():
    refused = RClusterDescriptorBuilder().CommitColumnRange(1, 0, 0, a_page_range(2))
    assert not refused
    assert "column ID mismatch" in refused.GetError().GetReport()


def test_a_cluster_refuses_one_column_twice():
    builder = RClusterDescriptorBuilder()
    assert builder.CommitColumnRange(1, 0, 0, a_page_range(1, (1, 0)))
    assert not builder.CommitColumnRange(1, 0, 0, a_page_range(1))
    assert not builder.MarkSuppressedColumnRange(1)


def test_a_cluster_without_an_id_or_entries_is_refused():
    builder = RClusterDescriptorBuilder()
    builder.NEntries(1)
    with pytest.raises(RException, match="unset cluster ID"):
        builder.MoveDescriptor().Unwrap()
    builder.ClusterId(1).NEntries(0)
    with pytest.raises(RException, match="empty cluster"):
        builder.MoveDescriptor().Unwrap()


def test_a_cluster_with_pages_and_no_window_for_them_is_refused():
    builder = RClusterDescriptorBuilder()
    builder.ClusterId(1).FirstEntryIndex(0).NEntries(1)
    assert builder.CommitColumnRange(1, 0, 0, a_page_range(1, (1, 0)))
    builder._cluster._ranges.clear()
    with pytest.raises(RException, match="missing column range"):
        builder.MoveDescriptor().Unwrap()


def test_a_suppressed_column_takes_the_window_of_the_other_representation():
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(7)
        .FieldName("v")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 7)
    a_column(builder, 0, 0, 7, 32, ENTupleColumnType.kReal32)
    a_column(builder, 1, 1, 7, 16, ENTupleColumnType.kReal16, rep=1)
    desc = builder.GetDescriptor()

    cluster = RClusterDescriptorBuilder()
    cluster.ClusterId(1).FirstEntryIndex(0).NEntries(4)
    assert cluster.CommitColumnRange(0, 0, 505, a_page_range(0, (4, 0)))
    assert cluster.MarkSuppressedColumnRange(1)
    assert cluster.CommitSuppressedColumnRanges(desc)
    assert cluster.GetColumnRange(1).IsSuppressed()
    assert cluster.GetColumnRange(1).GetNElements() == 4


def test_a_suppressed_column_with_no_other_representation_is_refused():
    builder = a_zero_field(a_builder())
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(7)
        .FieldName("v")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 7)
    a_column(builder, 0, 0, 7, 32, ENTupleColumnType.kReal32)
    cluster = RClusterDescriptorBuilder()
    cluster.ClusterId(1).FirstEntryIndex(0).NEntries(4)
    assert cluster.MarkSuppressedColumnRange(0)
    with pytest.raises(RException, match="cannot find non-suppressed column"):
        cluster.CommitSuppressedColumnRanges(builder.GetDescriptor()).Unwrap()


def test_a_cluster_group_needs_as_many_clusters_as_it_announces():
    builder = RClusterGroupDescriptorBuilder()
    builder.ClusterGroupId(1).NClusters(2)
    with pytest.raises(RException, match="mismatch of number of clusters"):
        builder.AddSortedClusters([1])


def test_a_cluster_group_without_an_id_is_refused():
    with pytest.raises(RException, match="unset cluster group ID"):
        RClusterGroupDescriptorBuilder().MoveDescriptor().Unwrap()


def test_extra_type_information_needs_a_kind_this_format_has():
    builder = RExtraTypeInfoDescriptorBuilder()
    with pytest.raises(RException, match="invalid extra type info content id"):
        builder.MoveDescriptor()


def test_a_descriptor_refuses_the_same_extra_type_information_twice():
    builder = a_builder()
    info = RExtraTypeInfoDescriptorBuilder().ContentId(1).Content("xyz").MoveDescriptor().Unwrap()
    assert builder.AddExtraTypeInfo(info)
    assert not builder.AddExtraTypeInfo(info)


def test_a_descriptor_refuses_a_cluster_or_a_group_it_already_holds():
    builder = a_builder()
    group = (
        RClusterGroupDescriptorBuilder().ClusterGroupId(1).NClusters(0).MoveDescriptor().Unwrap()
    )
    builder.AddClusterGroup(group)
    with pytest.raises(RException, match="cluster group id clash"):
        builder.AddClusterGroup(group)


def test_a_page_list_of_a_group_a_descriptor_does_not_hold_is_refused():
    desc = a_descriptor_with_one_group_summary().MoveDescriptor()
    assert not desc.AddClusterGroupDetails(7, [])


def test_a_group_takes_a_page_list_once_and_only_of_its_own_clusters():
    desc = a_descriptor_with_one_group_summary().MoveDescriptor()
    cluster = a_cluster_of_one_hundred_entries()
    assert not desc.AddClusterGroupDetails(256, [cluster, cluster])
    assert not desc.AddClusterGroupDetails(7, [cluster])
    assert desc.AddClusterGroupDetails(256, [cluster])
    assert desc.GetClusterGroupDescriptor(256).HasClusterDetails()
    assert not desc.AddClusterGroupDetails(256, [cluster])


def test_a_descriptor_answers_which_cluster_holds_an_element_of_a_column():
    desc = a_descriptor_with_one_group_summary().MoveDescriptor()
    cluster = a_cluster_of_one_hundred_entries()
    assert desc.AddClusterGroupDetails(256, [cluster])
    assert desc.FindClusterId(17, 50) == 84
    assert desc.FindClusterId(17, 100) == kInvalidDescriptorId
    assert desc.FindClusterId(99, 0) == kInvalidDescriptorId


def test_a_descriptor_with_no_group_finds_no_cluster():
    desc = a_zero_field(a_builder()).MoveDescriptor()
    assert desc.FindClusterId(0, 0) == kInvalidDescriptorId
    assert desc.GetNClusterGroups() == 0


def test_a_descriptors_clone_holds_what_it_held_and_reads_on_its_own():
    desc = a_descriptor_with_one_cluster().MoveDescriptor()
    clone = desc.Clone()
    assert clone.GetName() == desc.GetName()
    assert clone.GetNClusters() == desc.GetNClusters()
    assert clone.GetNClusterGroups() == 1
    assert clone.GetClusterGroupDescriptor(256).GetPageListLength() == 137
    assert clone.GetNFields() == desc.GetNFields()
    assert clone.GetNPhysicalColumns() == desc.GetNPhysicalColumns()
    assert clone.GetNEntries() == desc.GetNEntries()
    assert clone.FindFieldId("tag") == desc.FindFieldId("tag")


def test_a_groups_ids_are_the_clusters_its_page_list_brought_in_entry_order():
    desc = a_descriptor_with_one_group_summary().MoveDescriptor()
    cluster = a_cluster_of_one_hundred_entries()
    assert desc.AddClusterGroupDetails(256, [cluster])
    group = desc.GetClusterGroupDescriptor(256)
    assert group.GetClusterIds() == [84]
    assert group.Clone().GetClusterIds() == [84]
    assert group.CloneSummary().GetClusterIds() == []
    assert desc.GetClusterIterable().size() == 1
    assert desc.GetNClusters() == 1


def _check_descriptor_reprs():
    """Verify the human-readable representation prefixes of descriptor classes."""
    assert repr(RClusterDescriptor.RColumnRange()).startswith("<RColumnRange")
    assert repr(RClusterDescriptor.RPageInfo()).startswith("<RPageInfo")
    assert repr(RClusterDescriptor.RPageRange()).startswith("<RPageRange")
    assert repr(RClusterDescriptor()).startswith("<RClusterDescriptor")
    assert repr(
        RClusterGroupDescriptorBuilder().ClusterGroupId(1).MoveDescriptor().Unwrap()
    ).startswith("<RClusterGroupDescriptor")
    assert repr(
        RExtraTypeInfoDescriptorBuilder().ContentId(1).MoveDescriptor().Unwrap()
    ).startswith("<RExtraTypeInfoDescriptor")


def test_a_window_of_a_column_compares_as_root_compares_one():
    assert RClusterDescriptor.RColumnRange(0, 0, 1, [], True) == RClusterDescriptor.RColumnRange(
        0, 0, 1, None, True
    )
    assert RClusterDescriptor.RColumnRange(0, 0, 1, [], True) != RClusterDescriptor.RColumnRange(
        0, 0, 1, 505, True
    )
    assert RClusterDescriptor.RColumnRange(0, 1, 2, 505).Contains(2)
    assert not RClusterDescriptor.RColumnRange(0, 1, 2, 505).Contains(3)
    assert RClusterDescriptor.RPageInfo(1, RNTupleLocator(), True) == RClusterDescriptor.RPageInfo(
        1, RNTupleLocator(), True
    )
    _check_descriptor_reprs()
