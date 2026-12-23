"""Coverage tests for RNTuple serialisation and schema visitors.

Exercises the remaining lines and branches of ``xrdroot.pyroot.ntuple.serialize`` and
``xrdroot.pyroot.ntuple.visitors``, covering error paths, optional field and column
flags, header extensions, suppressed columns, page-list modes and schema formatting.
"""

from __future__ import annotations

import struct
from typing import Any, ClassVar

import numpy as np
import pytest
from pycxx.std.objects import array

from xrdroot.cppstd.cells import Cell, ItemRef
from xrdroot.cppstd.streams import cout, ostringstream
from xrdroot.pyroot.ntuple.descriptor import (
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
)
from xrdroot.pyroot.ntuple.model import ENTupleColumnType, RException
from xrdroot.pyroot.ntuple.serialize import (
    DeserializeAttributeSet,
    DeserializeEnvelope,
    DeserializeExtraTypeInfo,
    DeserializeFeatureFlags,
    DeserializeField,
    DeserializeFooter,
    DeserializeFrameHeader,
    DeserializeHeader,
    DeserializeLocator,
    DeserializePageList,
    DeserializePageListRaw,
    DeserializeSchemaDescription,
    DeserializeStreamerInfos,
    DeserializeString,
    EDescriptorDeserializeMode,
    EExtraTypeInfoIds,
    RClusterGroup,
    RClusterSummary,
    RContext,
    REnvelopeLink,
    SerializeAttributeSet,
    SerializeEnvelopePostscript,
    SerializeEnvelopePreamble,
    SerializeFeatureFlags,
    SerializeFooter,
    SerializeFramePostscript,
    SerializeHeader,
    SerializeInt16,
    SerializeInt64,
    SerializeListFramePreamble,
    SerializeLocator,
    SerializePageList,
    SerializeSchemaDescription,
    SerializeStreamerInfos,
    SerializeString,
    SerializeUInt16,
    SerializeUInt32,
    SerializeUInt64,
    SerializeXxHash3,
    _extra_type_info,
    _feature_flags,
    _Memory,
    _Out,
    _seal,
    kEnvelopeTypeFooter,
    kEnvelopeTypeHeader,
    kEnvelopeTypePageList,
    kSuppressedColumnMarker,
)
from xrdroot.pyroot.ntuple.serialize import RNTupleSerializer as S
from xrdroot.pyroot.ntuple.visitors import (
    RFieldVisitor,
    RPrepareVisitor,
    RPrintSchemaVisitor,
    accept,
    fit_string,
    type_trace_report,
)
from xrdroot.writer import WBuffer

PLAIN = ENTupleStructure.kPlain
COLLECTION = ENTupleStructure.kCollection
RECORD = ENTupleStructure.kRecord


# --- helpers for visitors --------------------------------------------------------------


class _StubField:
    """Minimal field stand-in for testing visitor traversal and type trace reports."""

    def __init__(
        self,
        name: str,
        type_name: str = "int",
        children: list[_StubField] | None = None,
        method: str = "VisitInt32Field",
        qualified: str | None = None,
    ) -> None:
        self._name = name
        self._type_name = type_name
        self._children = list(children or [])
        self._method = method
        self._qualified = name if qualified is None else qualified

    def GetFieldName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        return self._type_name

    def GetQualifiedFieldName(self) -> str:
        return self._qualified

    def GetSubFields(self) -> list[_StubField]:
        return list(self._children)

    def _child_fields(self) -> list[_StubField]:
        return list(self._children)

    def _visitor_method(self) -> str:
        return self._method


class _RecordingVisitor(RFieldVisitor):
    """Visitor recording every field dispatched to ``VisitField``."""

    def __init__(self) -> None:
        self.seen: list[Any] = []

    def VisitField(self, field: Any) -> None:
        self.seen.append(field)


# --- visitors.py tests -----------------------------------------------------------------


def test_fit_string_handles_non_positive_short_exact_and_truncated_widths() -> None:
    assert fit_string("abcdef", 0) == ""
    assert fit_string("abcdef", -3) == ""
    assert fit_string("abc", 3) == "abc"
    assert fit_string("abc", 5) == "abc"
    assert fit_string("abcdef", 2) == "ab"
    assert fit_string("abcdef", 3) == "abc"
    assert fit_string("abcdefgh", 6) == "abc..."


def test_field_visitor_dispatches_every_kind_to_visit_field() -> None:
    RFieldVisitor().VisitField("base")
    visitor = _RecordingVisitor()
    methods = [
        name
        for name in dir(RFieldVisitor)
        if name.startswith("Visit") and name != "VisitField"
    ]
    for method_name in methods:
        getattr(visitor, method_name)(method_name)
    assert visitor.seen == methods


def test_accept_prefers_a_named_visitor_method_and_falls_back_to_visit_field() -> None:
    calls: list[tuple[str, Any]] = []

    class _SelectiveVisitor(RFieldVisitor):
        def VisitField(self, field: Any) -> None:
            calls.append(("fallback", field.GetFieldName()))

        def VisitInt32Field(self, field: Any) -> None:
            calls.append(("int32", field.GetFieldName()))

    visitor = _SelectiveVisitor()
    accept(visitor, _StubField("x", method="VisitInt32Field"))
    accept(visitor, _StubField("y", method="VisitUnknownFutureField"))
    assert calls == [("int32", "x"), ("fallback", "y")]


def test_prepare_visitor_counts_fields_and_deepest_nesting_level() -> None:
    empty_prep = RPrepareVisitor()
    empty_prep.VisitFieldZero(_StubField("root", children=[]))
    assert empty_prep.GetDeepestLevel() == 1
    assert empty_prep.GetNumFields() == 0

    grandchild = _StubField("leaf", "float")
    child = _StubField("mid", "Mid", children=[grandchild])
    root = _StubField("zero", "", children=[_StubField("a", "int"), child])
    prep = RPrepareVisitor()
    prep.VisitFieldZero(root)
    assert prep.GetNumFields() == 3
    assert prep.GetDeepestLevel() == 2


def test_print_schema_visitor_formats_a_schema_box_with_custom_frame_and_width() -> None:
    default_printer = RPrintSchemaVisitor()
    assert default_printer.fOutput is cout

    stream = ostringstream()
    printer = RPrintSchemaVisitor(stream, ord("#"), 50, 2, 3)
    printer.SetFrameSymbol("*")
    printer.SetWidth(60)
    printer.SetDeepestLevel(2)
    printer.SetNumFields(10)
    printer.VisitFieldZero(_StubField("zero", "", children=[]))
    nested = _StubField("outer", "Outer", children=[_StubField("px", "float")])
    printer.VisitFieldZero(_StubField("zero", "", children=[nested]))
    printer.VisitField(_StubField("direct", "double"))
    rendered = stream.str()
    assert "Field 1" in rendered
    assert "Field 1.1" in rendered
    assert "px (float)" in rendered
    assert "direct (double)" in rendered


class _StubFieldDesc:
    """Minimal field descriptor for ``type_trace_report`` tests."""

    def __init__(
        self,
        fid: int,
        name: str,
        type_name: str,
        version: int = 0,
        checksum: int | None = None,
    ) -> None:
        self._id = fid
        self._name = name
        self._type_name = type_name
        self._version = version
        self._checksum = checksum

    def GetLogicalId(self) -> int:
        return self._id

    def GetFieldName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        return self._type_name

    def GetTypeVersion(self) -> int:
        return self._version

    def GetTypeChecksum(self) -> int | None:
        return self._checksum


class _StubDescriptor:
    """Minimal descriptor providing field lookup for ``type_trace_report``."""

    def __init__(
        self,
        fields: dict[int, _StubFieldDesc],
        links: dict[tuple[str, int], int],
    ) -> None:
        self._fields = fields
        self._links = links

    def GetFieldZeroId(self) -> int:
        return 0

    def FindFieldId(self, name: str, parent: int = 0) -> int:
        from xrdroot.pyroot.ntuple.views import kInvalidDescriptorId

        return self._links.get((name, parent), kInvalidDescriptorId)

    def GetFieldDescriptor(self, fid: int) -> _StubFieldDesc:
        return self._fields[fid]


def test_type_trace_report_lists_nested_versions_checksums_and_missing_fields() -> None:
    desc = _StubDescriptor(
        {
            1: _StubFieldDesc(1, "outer", "Outer"),
            2: _StubFieldDesc(2, "inner", "Inner", version=3, checksum=4242),
        },
        {("outer", 0): 1, ("inner", 1): 2},
    )

    full = type_trace_report(_StubField("inner", "InnerMem", qualified="outer.inner"), desc)
    assert "outer [Outer] (id: 1)" in full
    assert "  inner [InnerMem, type version: 3, type checksum: 4242] (id: 2)" in full

    blank_type = type_trace_report(_StubField("inner", "", qualified="outer.inner"), desc)
    assert "  inner [Inner, type version: 3, type checksum: 4242] (id: 2)" in blank_type

    missing_top = type_trace_report(_StubField("missing", "int", qualified="missing"), desc)
    assert "missing" not in missing_top

    missing_child = type_trace_report(_StubField("nope", "int", qualified="outer.nope"), desc)
    assert "outer [int] (id: 1)" in missing_child
    assert "nope" not in missing_child


# --- descriptor builders for serialize.py ---------------------------------------------


def _empty_reader_builder(name: str = "ntpl") -> RNTupleDescriptorBuilder:
    """Descriptor builder without field zero, ready for ``DeserializeHeader``."""
    builder = RNTupleDescriptorBuilder()
    builder.SetVersionForWriting()
    builder.SetNTuple(name, "")
    return builder


def _schema_reader_builder() -> RNTupleDescriptorBuilder:
    """Descriptor builder with ``kZeroFieldId`` field zero for schema deserialisation."""
    from xrdroot.pyroot.ntuple.serialize import kZeroFieldId

    builder = _empty_reader_builder()
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(kZeroFieldId)
        .FieldName("")
        .Structure(RECORD)
        .MakeDescriptor()
        .Unwrap()
    )
    return builder


def _new_builder(name: str = "ntpl") -> RNTupleDescriptorBuilder:
    builder = RNTupleDescriptorBuilder()
    builder.SetVersionForWriting()
    builder.SetNTuple(name, "")
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(0)
        .FieldName("")
        .Structure(RECORD)
        .MakeDescriptor()
        .Unwrap()
    )
    return builder


def _add_column(
    builder: RNTupleDescriptorBuilder,
    logical: int,
    physical: int,
    field: int,
    bits: int,
    kind: int,
    *,
    index: int = 0,
    rep: int = 0,
) -> None:
    builder.AddColumn(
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


def _page_range(physical: int, *pages: tuple[int, int]) -> Any:
    prange = RClusterDescriptor.RPageRange()
    prange.SetPhysicalColumnId(physical)
    for count, pos in pages:
        info = RClusterDescriptor.RPageInfo()
        info.SetNElements(count)
        info.GetLocator().SetPosition(pos)
        prange.GetPageInfos().emplace_back(info)
    return prange


def _seal_envelope(kind: int, payload: bytes) -> bytes:
    """Wrap ``payload`` inside a valid checksummed envelope of type ``kind``."""
    raw = bytearray(8 + len(payload) + 8)
    SerializeEnvelopePreamble(kind, raw)
    raw[8 : 8 + len(payload)] = payload
    SerializeEnvelopePostscript(raw, 8 + len(payload)).Unwrap()
    return bytes(raw)


def _record_frame(body: bytes) -> bytes:
    """Wrap ``body`` inside a positive-length record frame."""
    return struct.pack("<q", 8 + len(body)) + body


def _list_frame(items: list[bytes]) -> bytes:
    """Wrap ``items`` inside a negative-length list frame."""
    joined = b"".join(items)
    return struct.pack("<qI", -(12 + len(joined)), len(items)) + joined


# --- _Memory and _Out tests ------------------------------------------------------------


def test_memory_rejects_unknown_struct_field_types_and_bad_pointers() -> None:
    class _UnsupportedStruct:
        _cxx_layout_ = ("Bad", (), (("label", "std::string", "", ()),))
        _cxx_offsets_: ClassVar[dict[str, int]] = {"label": 0}
        _cxx_size_ = 8

        def __init__(self) -> None:
            self.label = "oops"

    with pytest.raises(RException, match="not something"):
        _Memory(_UnsupportedStruct())

    buf = array("unsigned char", 4)
    with pytest.raises(RException, match="pointer"):
        _Memory(ItemRef(buf, -1))
    with pytest.raises(RException, match="pointer"):
        _Memory(ItemRef(buf, 5))
    with pytest.raises(RException, match="not into text or a number"):
        _Memory("abc")
    with pytest.raises(RException, match="not memory"):
        _Memory(object())


def test_memory_read_write_whole_and_short_frame_closing() -> None:
    with pytest.raises(RException, match="too short buffer"):
        _Memory(b"abcd").read(0, 4, bufsize=2)
    with pytest.raises(RException, match="too short buffer"):
        _Memory(None).read(0, 2)
    with pytest.raises(RException, match="too short buffer"):
        _Memory(b"ab").read(0, 4)
    with pytest.raises(RException, match="wrote 4 bytes into a buffer of 2"):
        _Memory(bytearray(2)).write(0, b"abcd")

    assert _Memory(None).whole() == b""
    assert _Memory(b"xy").whole() == b"xy"

    out = _Out(bytearray(16))
    with pytest.raises(RException, match="frame too short"):
        out.close(0)
    out.u64(0)
    with pytest.raises(RException, match="frame too short"):
        out.close(0, listed=True)


# --- primitive, string and xxhash3 tests ----------------------------------------------


def test_integer_serialisers_round_trip_sixteen_thirty_two_and_sixty_four_bits() -> None:
    buf = bytearray(8)
    cell = Cell(0, "long long")
    cases = [
        (SerializeInt16, S.DeserializeInt16, -1234, 2),
        (SerializeUInt16, S.DeserializeUInt16, 54321, 2),
        (SerializeUInt32, S.DeserializeUInt32, 0xCAFEBABE, 4),
        (SerializeInt64, S.DeserializeInt64, -987654321012, 8),
        (SerializeUInt64, S.DeserializeUInt64, 0x1122334455667788, 8),
    ]
    for ser, deser, expected, width in cases:
        assert ser(expected, buf) == width
        assert deser(buf, cell) == width
        assert cell.value == expected


def test_deserialize_string_assigns_to_strings_and_ignores_plain_objects() -> None:
    buf = bytearray(16)
    SerializeString("hello", buf)

    assigned: list[str] = []

    class _Assignable:
        def assign(self, text: str) -> None:
            assigned.append(text)

    assert DeserializeString(buf, 16, _Assignable()).Unwrap() == 9
    assert assigned == ["hello"]
    assert DeserializeString(buf, 16, object()).Unwrap() == 9


def test_serialize_xxhash3_writes_checksum_with_three_or_four_arguments() -> None:
    payload = b"abcd1234"
    out3 = bytearray(8)
    assert SerializeXxHash3(payload, len(payload), out3) == 8

    out4 = bytearray(8)
    hashed = Cell(0, "std::uint64_t")
    assert SerializeXxHash3(payload, len(payload), hashed, out4) == 8
    assert out3 == out4
    assert hashed.value == struct.unpack("<Q", out4)[0]


# --- envelope, frame and feature flag tests -------------------------------------------


def test_envelope_postscript_and_deserialiser_check_size_bounds() -> None:
    buf = bytearray(24)
    assert not SerializeEnvelopePostscript(buf, 4)
    assert not SerializeEnvelopePostscript(buf, 1 << 48)

    hashed = Cell(99, "std::uint64_t")
    assert SerializeEnvelopePostscript(None, 16, hashed).Unwrap() == 8
    assert hashed.value == 0
    assert SerializeEnvelopePostscript(None, 16).Unwrap() == 8

    bad = bytearray(16)
    struct.pack_into("<Q", bad, 0, (8 << 16) | 1)
    res = DeserializeEnvelope(bad, 16, 1)
    assert not res and "too short" in res.GetError().GetReport()


def test_frame_postscript_and_header_check_null_and_short_list_frames() -> None:
    assert SerializeFramePostscript(None, 16).Unwrap() == 0

    buf = bytearray(16)
    SerializeListFramePreamble(2, buf)
    with pytest.raises(RException, match="frame too short"):
        SerializeFramePostscript(buf, 10)

    size = Cell(0, "size_t")
    assert not DeserializeFrameHeader(buf, 10, size)

    corrupt = bytearray(struct.pack("<q", 4) + b"\x00" * 8)
    res = DeserializeFrameHeader(corrupt, 16, size)
    assert not res and "corrupt frame size" in res.GetError().GetReport()


def test_feature_flags_handle_empty_lists_and_containers_without_clear() -> None:
    buf = bytearray(8)
    assert SerializeFeatureFlags([], buf).Unwrap() == 8
    assert bytes(buf) == b"\x00" * 8

    out = _Out(bytearray(8))
    _feature_flags([], out)
    assert out.pos == 8

    class _AppendOnly:
        def __init__(self) -> None:
            self.items: list[int] = []

        def append(self, val: int) -> None:
            self.items.append(val)

    target = _AppendOnly()
    assert DeserializeFeatureFlags(buf, 8, target).Unwrap() == 8
    assert target.items == [0]


# --- locator, envelope link, summary and group tests ----------------------------------


def test_locator_serialiser_and_deserialiser_handle_errors_and_wide_daos() -> None:
    unserializable = RNTupleLocator()
    unserializable.SetType(RNTupleLocator.kTypeUnknown)
    with pytest.raises(RException, match="not serializable"):
        SerializeLocator(unserializable, None)

    unknown_kind = RNTupleLocator()
    unknown_kind.SetType(1)
    with pytest.raises(RException, match="unknown type"):
        SerializeLocator(unknown_kind, None)

    class _BadDaosLocator(RNTupleLocator):
        class _Pos:
            def __getitem__(self, _key: Any) -> Any:
                return lambda: 123

        GetPosition = _Pos()  # type: ignore[assignment]

    bad_daos = _BadDaosLocator()
    bad_daos.SetType(RNTupleLocator.kTypeDAOS)
    with pytest.raises(RException, match="DAOS locator"):
        SerializeLocator(bad_daos, None)

    wide = RNTupleLocator()
    wide.SetType(RNTupleLocator.kTypeDAOS)
    wide.SetNBytesOnStorage(2**32 + 5)
    wide.SetPosition(RNTupleLocatorObject64(777))
    buf = bytearray(20)
    assert SerializeLocator(wide, buf).Unwrap() == 20

    read = RNTupleLocator()
    assert not DeserializeLocator(buf, 2, read)
    assert not DeserializeLocator(buf, 10, read)
    assert DeserializeLocator(buf, 20, read).Unwrap() == 20
    assert read.GetNBytesOnStorage() == 2**32 + 5
    assert read.GetPosition["ROOT::RNTupleLocatorObject64"]().GetLocation() == 777

    bad_daos_payload = bytearray(struct.pack("<i", -((0x02 << 24) | 12)) + b"\x00" * 8)
    res = DeserializeLocator(bad_daos_payload, len(bad_daos_payload), read)
    assert not res and "invalid DAOS locator payload size" in res.GetError().GetReport()


def test_envelope_link_summary_and_group_reprs_and_short_frame_errors() -> None:
    assert repr(REnvelopeLink()).startswith("<REnvelopeLink")
    assert repr(RClusterSummary()).startswith("<RClusterSummary")
    assert repr(RClusterGroup()).startswith("<RClusterGroup")

    assert not S.DeserializeEnvelopeLink(b"\x00" * 10, 10, REnvelopeLink())

    short_summary = _record_frame(b"\x00" * 8)
    assert not S.DeserializeClusterSummary(short_summary, len(short_summary), RClusterSummary())

    short_group = _record_frame(b"\x00" * 12)
    assert not S.DeserializeClusterGroup(short_group, len(short_group), RClusterGroup())

    bad_link_group = _record_frame(b"\x00" * 22)
    assert not S.DeserializeClusterGroup(bad_link_group, len(bad_link_group), RClusterGroup())


# --- RContext, _seal, field/column flags, extensions and extra type info --------------


def test_context_maps_and_retrieves_ids() -> None:
    ctx = RContext()
    assert (ctx.MapFieldId(10), ctx.MapFieldId(10)) == (0, 0)
    assert (ctx.MapPhysicalColumnId(20), ctx.MapClusterId(30), ctx.MapClusterGroupId(40)) == (
        0,
        0,
        0,
    )
    assert (ctx.GetOnDiskClusterId(30), ctx.GetOnDiskClusterGroupId(40)) == (0, 0)
    assert (ctx.GetMemFieldId(0), ctx.GetMemColumnId(0)) == (10, 20)


def test_schema_description_and_seal_enforce_bounds() -> None:
    empty_desc = _new_builder().MoveDescriptor()
    ctx = RContext()
    ctx.MapSchema(empty_desc, for_header_extension=True)
    assert SerializeSchemaDescription(None, empty_desc, ctx).Unwrap() > 0

    with pytest.raises(RException, match="envelope size too small"):
        _seal(_Out(bytearray(32)), 4)
    with pytest.raises(RException, match="envelope size too big"):
        _seal(_Out(bytearray(32)), 1 << 48)


def test_field_and_column_optional_flags_round_trip_through_header() -> None:
    builder = _new_builder()
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(1)
        .FieldName("soa")
        .TypeName("SoA")
        .Structure(COLLECTION)
        .NRepetitions(4)
        .TypeChecksum(0xABCDEF01)
        .IsSoACollection(True)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(2)
        .FieldName("child")
        .TypeName("float")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 1)
    builder.AddFieldLink(1, 2)
    col0 = (
        RColumnDescriptorBuilder()
        .LogicalColumnId(0)
        .PhysicalColumnId(0)
        .FieldId(2)
        .BitsOnStorage(32)
        .Type(ENTupleColumnType.kReal32)
        .Index(0)
        .RepresentationIndex(0)
        .FirstElementIndex(10)
        .SetSuppressedDeferred()
        .ValueRange(-2.5, 3.5)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddColumn(col0)
    _add_column(builder, 1, 1, 2, 32, ENTupleColumnType.kReal32, index=1, rep=0)
    _add_column(builder, 2, 2, 2, 16, ENTupleColumnType.kReal16, index=0, rep=1)

    desc = builder.MoveDescriptor()
    size = SerializeHeader(None, desc).Unwrap().GetHeaderSize()
    buf = np.zeros(size, dtype=np.uint8)
    SerializeHeader(buf, desc).Unwrap()

    reader = _empty_reader_builder()
    assert DeserializeHeader(buf, size, reader)
    back = reader.MoveDescriptor()
    soa = back.GetFieldDescriptor(back.FindFieldId("soa"))
    assert soa.GetNRepetitions() == 4
    assert soa.GetTypeChecksum() == 0xABCDEF01
    assert soa.IsSoACollection()

    child_id = back.FindFieldId("child", soa.GetId())
    c0 = back.GetColumnDescriptor(back.FindLogicalColumnId(child_id, 0, 0))
    assert c0.IsDeferredColumn() and c0.IsSuppressedDeferredColumn()
    assert c0.GetFirstElementIndex() == 10
    assert c0.GetValueRange() == (-2.5, 3.5)


def _build_extended_descriptor() -> Any:
    """Build a descriptor with regular fields, projections, header extension and extra info."""
    builder = _new_builder()
    for fid, name in ((1, "pt"), (2, "ptA")):
        builder.AddField(
            RFieldDescriptorBuilder()
            .FieldId(fid)
            .FieldName(name)
            .Structure(PLAIN)
            .MakeDescriptor()
            .Unwrap()
        )
        builder.AddFieldLink(0, fid)
    builder.AddFieldProjection(1, 2)
    _add_column(builder, 0, 0, 1, 32, ENTupleColumnType.kReal32, index=0, rep=0)
    _add_column(builder, 1, 0, 2, 32, ENTupleColumnType.kReal32, index=0, rep=0)

    builder.BeginHeaderExtension()
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(3)
        .FieldName("ext")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 3)
    _add_column(builder, 2, 2, 3, 32, ENTupleColumnType.kInt32, index=0, rep=0)
    _add_column(builder, 3, 3, 1, 16, ENTupleColumnType.kReal16, index=0, rep=1)
    _add_column(builder, 4, 3, 2, 16, ENTupleColumnType.kReal16, index=0, rep=1)
    builder.AddExtraTypeInfo(
        RExtraTypeInfoDescriptorBuilder()
        .ContentId(EExtraTypeInfoIds.kStreamerInfo)
        .TypeVersion(2)
        .TypeName("Demo")
        .Content("payload")
        .MoveDescriptor()
        .Unwrap()
    )
    return builder.MoveDescriptor()


def _build_nested_extension_descriptor() -> Any:
    """Build a descriptor where an extension child sits under an earlier regular parent."""
    builder = _new_builder()
    for fid, name, kind in ((1, "parent", RECORD), (2, "sibling", PLAIN)):
        builder.AddField(
            RFieldDescriptorBuilder()
            .FieldId(fid)
            .FieldName(name)
            .Structure(kind)
            .MakeDescriptor()
            .Unwrap()
        )
        builder.AddFieldLink(0, fid)
    _add_column(builder, 0, 0, 2, 32, ENTupleColumnType.kReal32)
    builder.BeginHeaderExtension()
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(3)
        .FieldName("sub")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(1, 3)
    _add_column(builder, 1, 1, 3, 32, ENTupleColumnType.kInt32)
    return builder.MoveDescriptor()


def test_header_extension_extra_representations_and_extra_type_info_round_trip() -> None:
    desc = _build_extended_descriptor()
    hsize = SerializeHeader(None, desc).Unwrap().GetHeaderSize()
    header = np.zeros(hsize, dtype=np.uint8)
    ctx = SerializeHeader(header, desc).Unwrap()

    ctx.MapSchema(desc, for_header_extension=True)
    fsize = SerializeFooter(None, desc, ctx).Unwrap()
    footer = np.zeros(fsize, dtype=np.uint8)
    assert SerializeFooter(footer, desc, ctx).Unwrap() == fsize

    reader = _empty_reader_builder()
    assert DeserializeHeader(header, hsize, reader)
    assert DeserializeFooter(footer, fsize, reader)
    back = reader.MoveDescriptor()
    assert back.GetNExtraTypeInfos() == 1

    # Sizing a header whose extension child appears ahead of a sibling skips that field.
    assert SerializeHeader(None, _build_nested_extension_descriptor()).Unwrap().GetHeaderSize() > 0

    bad_info = (
        RExtraTypeInfoDescriptorBuilder()
        .ContentId(EExtraTypeInfoIds.kMax)
        .TypeName("Bad")
        .Content("")
        .MoveDescriptor()
        .Unwrap()
    )
    with pytest.raises(RException, match="unexpected extra type info id"):
        _extra_type_info(bad_info, _Out(None))


def test_deserialize_extra_type_info_reads_record_directly() -> None:
    info = (
        RExtraTypeInfoDescriptorBuilder()
        .ContentId(EExtraTypeInfoIds.kStreamerInfo)
        .TypeVersion(7)
        .TypeName("MyClass")
        .Content("bytes")
        .MoveDescriptor()
        .Unwrap()
    )
    buf = bytearray(64)
    written = _extra_type_info(info, _Out(buf))
    target = RExtraTypeInfoDescriptorBuilder()
    assert DeserializeExtraTypeInfo(buf, written, target).Unwrap() == written
    read = target.MoveDescriptor().Unwrap()
    assert (read.GetTypeVersion(), read.GetTypeName(), read.GetContent()) == (
        7,
        "MyClass",
        "bytes",
    )


# --- deserialisation error paths -------------------------------------------------------


def test_left_and_frame_bounds_refuse_truncated_frames_and_strings() -> None:
    with pytest.raises(RException, match="frame too short"):
        DeserializeField(b"\x00\x00\x00\x00", 4, RFieldDescriptorBuilder())

    short_record = _record_frame(b"\x00\x00")
    with pytest.raises(RException, match="frame too short"):
        DeserializeField(short_record, len(short_record), RFieldDescriptorBuilder())

    # Valid preamble up to string length, then string length larger than frame body.
    bad_str_body = struct.pack("<IIIHHI", 0, 0, 0, 0x00, 0, 99) + b"ab"
    bad_str_frame = _record_frame(bad_str_body)
    with pytest.raises(RException, match="string buffer too short"):
        DeserializeField(bad_str_frame, len(bad_str_frame), RFieldDescriptorBuilder())


def _truncated_feature_envelope(kind: int) -> bytes:
    """Build a valid 20-byte envelope whose first 8 bytes after preamble set bit 63."""
    for seed in range(256):
        env = _seal_envelope(kind, struct.pack("<I", seed))
        if env[15] & 0x80:
            return env
    raise AssertionError("no 4-byte payload produced a checksum with bit 31 set")


def test_deserialize_header_and_footer_propagate_envelope_and_feature_errors() -> None:
    builder = _empty_reader_builder()
    assert not DeserializeHeader(b"\x00" * 4, 4, builder)
    assert not DeserializeFooter(b"\x00" * 4, 4, builder)

    # First 8 bytes after preamble have continuation bit set, leaving only 4 bytes (< 8).
    bad_header = _truncated_feature_envelope(kEnvelopeTypeHeader)
    assert not DeserializeHeader(bad_header, len(bad_header), builder)

    bad_footer = _truncated_feature_envelope(kEnvelopeTypeFooter)
    assert not DeserializeFooter(bad_footer, len(bad_footer), builder)


def _footer_bytes(header_hash: int, ext_frame: bytes, groups: bytes, attrs: bytes = b"") -> bytes:
    """Assemble a checksummed footer envelope from its raw frame sections."""
    payload = struct.pack("<QQ", 0, header_hash) + ext_frame + groups + attrs
    return _seal_envelope(kEnvelopeTypeFooter, payload)


def test_deserialize_footer_handles_empty_extension_legacy_format_and_errors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    builder = _new_builder()
    builder.SetOnDiskHeaderXxHash3(0x1234)

    # Empty extension record frame (end == start) and no attribute-set list (legacy footer).
    legacy = _footer_bytes(0x1234, _record_frame(b""), _list_frame([]))
    assert DeserializeFooter(legacy, len(legacy), builder)

    # Bad schema inside extension (field with invalid parent link).
    bad_field = _record_frame(
        struct.pack("<IIIHH", 0, 0, 999, 0x00, 0) + b"\x01\x00\x00\x00a" + b"\x00" * 12
    )
    bad_ext = _record_frame(_list_frame([bad_field]) + _list_frame([]) * 3)
    f_bad_ext = _footer_bytes(0x1234, bad_ext, _list_frame([]))
    assert not DeserializeFooter(f_bad_ext, len(f_bad_ext), builder)

    # Bad cluster group inside groups list.
    f_bad_grp = _footer_bytes(0x1234, _record_frame(b""), _list_frame([_record_frame(b"\x00" * 8)]))
    assert not DeserializeFooter(f_bad_grp, len(f_bad_grp), builder)

    # Valid attribute set and malformed attribute set in footer.
    loc = RNTupleLocator()
    loc.SetPosition(64)
    attr_set = (
        RNTupleAttrSetDescriptorBuilder()
        .SchemaVersion(1, 0)
        .AnchorLength(32)
        .AnchorLocator(loc)
        .Name("set1")
        .MoveDescriptor()
        .Unwrap()
    )
    abuf = bytearray(64)
    alen = SerializeAttributeSet(attr_set, abuf).Unwrap()
    f_good_attr = _footer_bytes(
        0x1234, _record_frame(b""), _list_frame([]), _list_frame([bytes(abuf[:alen])])
    )
    assert DeserializeFooter(f_good_attr, len(f_good_attr), builder)
    assert "Attributes are experimental" in capsys.readouterr().err

    f_bad_attr = _footer_bytes(
        0x1234, _record_frame(b""), _list_frame([]), _list_frame([_record_frame(b"\x00" * 4)])
    )
    assert not DeserializeFooter(f_bad_attr, len(f_bad_attr), builder)

    # Attribute set record with 8-byte header/anchor and 0 bytes left for locator.
    trunc_attr = _record_frame(struct.pack("<HHI", 1, 0, 16))
    assert not DeserializeAttributeSet(
        trunc_attr, len(trunc_attr), RNTupleAttrSetDescriptorBuilder()
    )


def _field_frame(
    parent: int,
    name: str,
    *,
    structure: int = 0x00,
    flags: int = 0,
    extra: bytes = b"",
) -> bytes:
    """Build a single raw field record frame for schema-error tests."""
    name_bytes = name.encode("utf-8")
    body = (
        struct.pack("<IIIHH", 0, 0, parent, structure, flags)
        + struct.pack("<I", len(name_bytes))
        + name_bytes
        + b"\x00" * 12
        + extra
    )
    return _record_frame(body)


def _column_frame(col_type: int, bits: int, field_id: int, rep: int = 0) -> bytes:
    """Build a single raw column record frame for schema-error tests."""
    return _record_frame(struct.pack("<HHIHH", col_type, bits, field_id, 0, rep))


def test_deserialize_schema_description_propagates_field_column_and_alias_errors() -> None:
    empty = _list_frame([])

    # Field with empty name and non-zero parent fails MakeDescriptor.
    bad_name = _list_frame([_field_frame(0, "")]) + empty * 3
    assert not DeserializeSchemaDescription(bad_name, len(bad_name), _schema_reader_builder())

    # Field whose parent does not exist fails AddFieldLink.
    bad_parent = _list_frame([_field_frame(999, "orphan")]) + empty * 3
    assert not DeserializeSchemaDescription(bad_parent, len(bad_parent), _schema_reader_builder())

    # Projected field whose source does not exist fails AddFieldProjection.
    bad_proj = (
        _list_frame([_field_frame(0, "alias", flags=0x02, extra=struct.pack("<I", 999))])
        + empty * 3
    )
    assert not DeserializeSchemaDescription(bad_proj, len(bad_proj), _schema_reader_builder())

    # Column with invalid bit width for kReal32 fails MakeDescriptor.
    valid_field = _list_frame([_field_frame(0, "x")])
    bad_bits = valid_field + _list_frame([_column_frame(0x0C, 16, 0)]) + empty * 2
    assert not DeserializeSchemaDescription(bad_bits, len(bad_bits), _schema_reader_builder())

    # Column with out-of-bounds representation index fails AddColumn.
    bad_col_rep = valid_field + _list_frame([_column_frame(0x0C, 32, 0, rep=2)]) + empty * 2
    assert not DeserializeSchemaDescription(
        bad_col_rep, len(bad_col_rep), _schema_reader_builder()
    )

    # Alias column referencing rep=1 on a field lacking rep=0 fails AddColumn.
    two_fields = _list_frame([_field_frame(0, "x"), _field_frame(1, "y")])
    two_reps = _list_frame(
        [_column_frame(0x0C, 32, 0, rep=0), _column_frame(0x0B, 16, 0, rep=1)]
    )
    bad_alias = (
        two_fields
        + two_reps
        + _list_frame([_record_frame(struct.pack("<II", 1, 1))])
        + empty
    )
    assert not DeserializeSchemaDescription(bad_alias, len(bad_alias), _schema_reader_builder())


# --- page list serialisation, modes and error paths -----------------------------------


def _build_two_group_suppressed_descriptor() -> Any:
    """Descriptor with 2 representations (one suppressed) and 2 cluster groups."""
    builder = _new_builder()
    builder.AddField(
        RFieldDescriptorBuilder()
        .FieldId(7)
        .FieldName("v")
        .Structure(PLAIN)
        .MakeDescriptor()
        .Unwrap()
    )
    builder.AddFieldLink(0, 7)
    _add_column(builder, 0, 0, 7, 32, ENTupleColumnType.kReal32, index=0, rep=0)
    _add_column(builder, 1, 1, 7, 16, ENTupleColumnType.kReal16, index=0, rep=1)

    for cid, first in ((10, 0), (11, 5)):
        cl = RClusterDescriptorBuilder()
        cl.ClusterId(cid).FirstEntryIndex(first).NEntries(5)
        cl.CommitColumnRange(0, first, 0, _page_range(0, (5, 100 + cid)))
        cl.MarkSuppressedColumnRange(1)
        builder.AddCluster(cl.MoveDescriptor().Unwrap())

    for gid, entry in ((100, 0), (101, 5)):
        loc = RNTupleLocator()
        loc.SetPosition(1000 + gid)
        loc.SetNBytesOnStorage(64)
        grp = (
            RClusterGroupDescriptorBuilder()
            .ClusterGroupId(gid)
            .PageListLength(64)
            .PageListLocator(loc)
            .MinEntry(entry)
            .EntrySpan(5)
            .NClusters(1)
            .MoveDescriptor()
            .Unwrap()
        )
        builder.AddClusterGroup(grp)
    return builder.MoveDescriptor()


def test_page_list_round_trips_suppressed_columns_multiple_groups_and_modes() -> None:
    desc = _build_two_group_suppressed_descriptor()
    hsize = SerializeHeader(None, desc).Unwrap().GetHeaderSize()
    header = np.zeros(hsize, dtype=np.uint8)
    ctx = SerializeHeader(header, desc).Unwrap()
    c0, c1 = ctx.MapClusterId(10), ctx.MapClusterId(11)
    ctx.MapClusterGroupId(100)
    ctx.MapClusterGroupId(101)

    p0_size = SerializePageList(None, desc, [c0], ctx).Unwrap()
    p0 = np.zeros(p0_size, dtype=np.uint8)
    assert SerializePageList(p0, desc, [c0], ctx).Unwrap() == p0_size

    p1_size = SerializePageList(None, desc, [c1], ctx).Unwrap()
    p1 = np.zeros(p1_size, dtype=np.uint8)
    assert SerializePageList(p1, desc, [c1], ctx).Unwrap() == p1_size

    fsize = SerializeFooter(None, desc, ctx).Unwrap()
    footer = np.zeros(fsize, dtype=np.uint8)
    SerializeFooter(footer, desc, ctx).Unwrap()

    reader = _empty_reader_builder()
    DeserializeHeader(header, hsize, reader).Unwrap()
    DeserializeFooter(footer, fsize, reader).Unwrap()
    back = reader.MoveDescriptor()

    assert DeserializePageList(p0, p0_size, 0, back, EDescriptorDeserializeMode.kRaw)
    assert DeserializePageList(p1, p1_size, 1, back, EDescriptorDeserializeMode.kForWriting)
    # Adding details for an already-populated group returns an error RResult.
    assert not DeserializePageList(p0, p0_size, 0, back, EDescriptorDeserializeMode.kRaw)


def _page_list_envelope(header_hash: int, summaries: bytes, ranges: bytes) -> bytes:
    """Wrap raw cluster summaries and page ranges in a valid page-list envelope."""
    payload = struct.pack("<Q", header_hash) + summaries + ranges
    return _seal_envelope(kEnvelopeTypePageList, payload)


def test_deserialize_page_list_reports_short_mismatched_and_corrupt_entries() -> None:
    desc = _new_builder().MoveDescriptor()
    hhash = desc.GetOnDiskHeaderXxHash3()

    assert not DeserializePageListRaw(b"\x00" * 4, 4, 0, desc)

    # Valid 16-byte envelope has 0 payload bytes, leaving no room for the header hash.
    tiny = _seal_envelope(kEnvelopeTypePageList, b"")
    res_tiny = DeserializePageListRaw(tiny, len(tiny), 0, desc)
    assert not res_tiny and "page list too short" in res_tiny.GetError().GetReport()

    # Corrupt cluster summary fails _cluster_summaries.
    bad_sum = _page_list_envelope(hhash, _list_frame([_record_frame(b"\x00" * 8)]), _list_frame([]))
    assert not DeserializePageListRaw(bad_sum, len(bad_sum), 0, desc)

    # Summary count != page-range count.
    one_sum = _record_frame(struct.pack("<QQB", 0, 5, 0))
    mismatch = _page_list_envelope(hhash, _list_frame([one_sum]), _list_frame([]))
    assert not DeserializePageListRaw(mismatch, len(mismatch), 0, desc)

    # Truncated page locator inside a column's page list.
    bad_page_col = _list_frame([struct.pack("<i", 1) + b"\x00"])
    bad_page = _page_list_envelope(
        hhash, _list_frame([one_sum]), _list_frame([_list_frame([bad_page_col])])
    )
    assert not DeserializePageListRaw(bad_page, len(bad_page), 0, desc)

    # Suppressed marker (negative offset) with non-empty page list.
    good_page = struct.pack("<iIQ", 5, 16, 128)
    non_empty_suppressed = _list_frame([good_page]) + struct.pack("<q", kSuppressedColumnMarker)
    # Put the negative offset inside the column frame (not after it):
    col_body = struct.pack("<qI", -(12 + len(good_page) + 8), 1) + good_page + struct.pack(
        "<q", kSuppressedColumnMarker
    )
    bad_sup = _page_list_envelope(
        hhash, _list_frame([one_sum]), _list_frame([_list_frame([col_body])])
    )
    res_sup = DeserializePageListRaw(bad_sup, len(bad_sup), 0, desc)
    assert not res_sup and "unexpected non-empty page list" in res_sup.GetError().GetReport()
    del non_empty_suppressed


def test_deserialize_page_list_propagates_suppressed_column_commit_failure() -> None:
    builder = _new_builder()
    builder.AddField(
        RFieldDescriptorBuilder().FieldId(1).FieldName("x").Structure(PLAIN).MakeDescriptor().Unwrap()
    )
    builder.AddFieldLink(0, 1)
    _add_column(builder, 0, 0, 1, 32, ENTupleColumnType.kReal32)
    cl = RClusterDescriptorBuilder()
    cl.ClusterId(0).FirstEntryIndex(0).NEntries(4)
    cl.MarkSuppressedColumnRange(0)
    builder.AddCluster(cl.MoveDescriptor().Unwrap())
    loc = RNTupleLocator()
    loc.SetPosition(128)
    builder.AddClusterGroup(
        RClusterGroupDescriptorBuilder()
        .ClusterGroupId(0)
        .PageListLength(32)
        .PageListLocator(loc)
        .NClusters(1)
        .EntrySpan(4)
        .MoveDescriptor()
        .Unwrap()
    )
    desc = builder.MoveDescriptor()
    ctx = SerializeHeader(None, desc).Unwrap()
    header = np.zeros(ctx.GetHeaderSize(), dtype=np.uint8)
    ctx = SerializeHeader(header, desc).Unwrap()
    cid = ctx.MapClusterId(0)
    ctx.MapClusterGroupId(0)
    psize = SerializePageList(None, desc, [cid], ctx).Unwrap()
    pages = np.zeros(psize, dtype=np.uint8)
    SerializePageList(pages, desc, [cid], ctx).Unwrap()
    fsize = SerializeFooter(None, desc, ctx).Unwrap()
    footer = np.zeros(fsize, dtype=np.uint8)
    SerializeFooter(footer, desc, ctx).Unwrap()

    reader = _empty_reader_builder()
    DeserializeHeader(header, len(header), reader).Unwrap()
    DeserializeFooter(footer, fsize, reader).Unwrap()
    back = reader.MoveDescriptor()

    res = DeserializePageList(pages, psize, 0, back, EDescriptorDeserializeMode.kForReading)
    assert not res and "cannot find non-suppressed column" in res.GetError().GetReport()


# --- streamer infos error paths -------------------------------------------------------


def test_streamer_info_serialisation_refuses_missing_layout_and_malformed_streams() -> None:
    class _NoLayoutInfo:
        _layout = None

        def GetName(self) -> str:
            return "Empty"

    with pytest.raises(RException, match="lays no class out"):
        SerializeStreamerInfos([(1, _NoLayoutInfo())])

    with pytest.raises(RException, match="no length is said ahead"):
        DeserializeStreamerInfos(struct.pack(">II", 0x00000008, 0xFFFFFFFF))

    with pytest.raises(RException, match="no class is named"):
        DeserializeStreamerInfos(struct.pack(">II", 0x40000008, 0x12345678))

    with pytest.raises(RException, match="not held in a TList"):
        DeserializeStreamerInfos(struct.pack(">II", 0x40000010, 0xFFFFFFFF) + b"TObjArray\x00")

    # A valid TList holding a TNamed rather than a TStreamerInfo.
    buf = WBuffer(14)
    buf.backrefs = True
    idx = buf.start(5)
    buf.tobject()
    buf.string("")
    buf.i32(1)
    tag = buf.tag("TNamed")
    buf.named("item", "title")
    buf.end(tag)
    buf.u8(0)
    buf.end(idx)
    inner = bytes(buf.data)
    head = struct.pack(">I", 0x40000000 | (4 + 6 + len(inner)))
    stream = head + b"\xff\xff\xff\xffTList\x00" + inner
    with pytest.raises(RException, match="holding a TNamed is not read"):
        DeserializeStreamerInfos(stream)
