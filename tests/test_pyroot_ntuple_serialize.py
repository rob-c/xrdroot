"""The bytes of an RNTuple's metadata: each piece of ROOT's format serialised on its own.

ROOT's own unit test (`tree/ntuple/test/ntuple_serialize.cxx`) asks the serialiser for every
piece byte by byte; this asks the same questions of the same functions, in the same order, so
that a piece that stops being ROOT's is caught here as well as there.
"""

from __future__ import annotations

import struct
from typing import ClassVar

import numpy
import pytest
from pycxx.std.objects import array

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.ntuple.descriptor import RNTupleLocator, RNTupleLocatorObject64
from xrdroot.pyroot.ntuple.model import RException
from xrdroot.pyroot.ntuple.serialize import (
    EExtraTypeInfoIds,
    RByteSwap,
    RClusterGroup,
    RClusterSummary,
    REnvelopeLink,
)
from xrdroot.pyroot.ntuple.serialize import (
    RNTupleSerializer as S,
)


def test_a_number_is_written_little_endian_and_read_back():
    buffer = array("unsigned char", 4)
    assert S.SerializeInt32(42, buffer) == 4
    assert bytes(memoryview(buffer).cast("B")) == struct.pack("<i", 42)
    value = ROOT_cell(0, "int")
    assert S.DeserializeInt32(buffer, value) == 4
    assert value.value == 42


def ROOT_cell(value, ctype):
    """The cell the translator makes of a macro's number, which a reference reaches."""
    from xrdroot.cppstd.cells import Cell

    return Cell(value, ctype)


def test_a_number_that_is_only_sized_is_not_written():
    assert S.SerializeUInt64(7, None) == 8
    assert S.SerializeString("abc", None) == 7


def test_a_string_is_its_length_and_then_its_bytes():
    buffer = array("unsigned char", 8)
    assert S.SerializeString("xyz", buffer) == 7
    assert bytes(memoryview(buffer).cast("B"))[:7] == b"\x03\x00\x00\x00xyz"
    assert S.SerializeString("", None) == 4


def test_a_string_asked_for_more_than_its_buffer_holds_is_refused():
    buffer = array("unsigned char", 8)
    S.SerializeString("xyz", buffer)
    s = ROOT_cell("", "string")
    assert not S.DeserializeString(None, 0, s)
    assert not S.DeserializeString(buffer, 6, s)
    assert S.DeserializeString(buffer, 8, s).Unwrap() == 7
    assert s.value == "xyz"


def test_a_column_type_is_a_sixteen_bit_number_a_file_numbers_its_own_way():
    buffer = array("unsigned char", 2)
    assert S.SerializeColumnType(ROOT.ENTupleColumnType.kBit, buffer).Unwrap() == 2
    assert struct.unpack("<H", bytes(memoryview(buffer).cast("B")))[0] == 0x00
    assert S.SerializeColumnType(ROOT.ENTupleColumnType.kReal32Quant, buffer).Unwrap() == 2
    assert struct.unpack("<H", bytes(memoryview(buffer).cast("B")))[0] == 0x1D


def test_a_column_type_this_format_has_not_is_refused_in_root_s_words():
    with pytest.raises(RException, match="unexpected column type"):
        S.SerializeColumnType(ROOT.ENTupleColumnType.kUnknown, array("unsigned char", 2))


def test_a_column_type_a_file_holds_but_this_roo_does_not_know_reads_as_unknown():
    buffer = array("unsigned char", 2)
    S.SerializeUInt16(0x99, buffer)
    kind = ROOT_cell(0, "int")
    assert S.DeserializeColumnType(buffer, kind).Unwrap() == 2
    assert kind.value == ROOT.ENTupleColumnType.kUnknown


def test_a_fields_structure_has_its_own_numbers_and_its_own_refusal():
    buffer = array("unsigned char", 2)
    assert S.SerializeFieldStructure(ROOT.ENTupleStructure.kRecord, buffer).Unwrap() == 2
    assert struct.unpack("<H", bytes(memoryview(buffer).cast("B")))[0] == 0x02
    with pytest.raises(RException, match="unexpected field structure"):
        S.SerializeFieldStructure(ROOT.ENTupleStructure.kInvalid, buffer)
    structure = ROOT_cell(0, "int")
    S.SerializeUInt16(5000, buffer)
    S.DeserializeFieldStructure(buffer, structure).Unwrap()
    assert structure.value == ROOT.ENTupleStructure.kUnknown


def test_the_only_extra_type_information_a_file_holds_is_a_classes_streamer_info():
    buffer = array("unsigned char", 4)
    with pytest.raises(RException, match="unexpected extra type info"):
        S.SerializeExtraTypeInfoId(EExtraTypeInfoIds.kInvalid, buffer)
    assert S.SerializeExtraTypeInfoId(EExtraTypeInfoIds.kStreamerInfo, buffer).Unwrap() == 4
    held = ROOT_cell(EExtraTypeInfoIds.kStreamerInfo, "int")
    S.SerializeUInt32(5000, buffer)
    S.DeserializeExtraTypeInfoId(buffer, held).Unwrap()
    assert held.value == EExtraTypeInfoIds.kInvalid


def test_an_envelope_declares_its_type_and_its_length_and_is_sealed_with_its_checksum():
    envelope = array("unsigned char", 24)
    assert S.SerializeEnvelopePostscript(envelope, 16).Unwrap() == 8
    word = struct.unpack("<Q", bytes(memoryview(envelope).cast("B"))[:8])[0]
    assert word & 0xFFFF == 0
    assert word >> 16 == 24
    assert S.DeserializeEnvelope(envelope, 24, 0).Unwrap() == 8


def test_an_envelope_of_another_kind_or_a_damaged_one_is_refused_in_root_s_words():
    envelope = array("unsigned char", 24)
    S.SerializeEnvelopePostscript(envelope, 16).Unwrap()
    with pytest.raises(RException, match="envelope type mismatch"):
        S.DeserializeEnvelope(envelope, 24, 138).Unwrap()
    with pytest.raises(RException, match="envelope buffer size too small"):
        S.DeserializeEnvelope(envelope, 23, 0).Unwrap()
    with pytest.raises(RException, match="too short"):
        S.DeserializeEnvelope(None, 0, 0).Unwrap()
    S.SerializeEnvelopePostscript(envelope, 16).Unwrap()
    envelope[23] = envelope[23] ^ 0xFF
    with pytest.raises(RException, match="XxHash-3"):
        S.DeserializeEnvelope(envelope, 24, 0).Unwrap()


def test_a_record_frame_declares_a_positive_length_and_a_list_a_negative_one():
    buffer = array("unsigned char", 14)
    assert S.SerializeRecordFramePreamble(buffer) == 8
    assert S.SerializeFramePostscript(buffer, 10).Unwrap() == 0
    size, nitems = ROOT_cell(0, "size_t"), ROOT_cell(0, "int")
    assert S.DeserializeFrameHeader(buffer, 10, size, nitems).Unwrap() == 8
    assert (size.value, nitems.value) == (10, 1)

    assert S.SerializeListFramePreamble(2, buffer) == 12
    assert S.SerializeFramePostscript(buffer, 14).Unwrap() == 0
    assert S.DeserializeFrameHeader(buffer, 14, size, nitems).Unwrap() == 12
    assert (size.value, nitems.value) == (14, 2)


def test_a_frame_shorter_than_its_preamble_is_refused_in_root_s_words():
    buffer = array("unsigned char", 14)
    S.SerializeRecordFramePreamble(buffer)
    with pytest.raises(RException, match="frame too short"):
        S.SerializeFramePostscript(buffer, 7).Unwrap()
    with pytest.raises(RException, match="too short"):
        S.DeserializeFrameHeader(buffer, 7, ROOT_cell(0, "size_t")).Unwrap()


def test_a_long_frame_is_a_length_no_count_of_bytes_can_overflow():
    size = 1024 * 1024 * 1024
    buffer = array("char", size + 12)
    buffer[12] = ord("x")
    assert S.SerializeListFramePreamble(2, buffer) == 12
    assert S.SerializeFramePostscript(buffer, size + 12).Unwrap() == 0
    frame = ROOT_cell(0, "size_t")
    assert S.DeserializeFrameHeader(buffer, size + 12, frame).Unwrap() == 12
    assert frame.value == size + 12
    assert buffer[12] == ord("x")


def test_feature_flags_are_words_with_a_top_bit_saying_another_follows():
    buffer = array("unsigned char", 16)
    flags = [0]
    assert S.SerializeFeatureFlags(flags, buffer).Unwrap() == 8
    held = ROOT_cell([], "vector")
    assert S.DeserializeFeatureFlags(buffer, 8, held).Unwrap() == 8
    assert held.value == [0]

    flags.append(2)
    assert S.SerializeFeatureFlags(flags, buffer).Unwrap() == 16
    first = struct.unpack("<Q", bytes(memoryview(buffer).cast("B"))[:8])[0]
    assert first >> 63 == 1
    assert S.DeserializeFeatureFlags(buffer, 16, held).Unwrap() == 16
    # ROOT masks the top bit out of every word it reads: flag 0 of the first word is a
    # feature the format has, and the marker that another word follows is not a flag.
    assert held.value == [0, 2]


def test_a_feature_flag_no_reader_can_ignore_is_refused():
    with pytest.raises(RException, match="out of bounds"):
        S.SerializeFeatureFlags([1, -2], array("unsigned char", 16)).Unwrap()
    with pytest.raises(RException, match="too short"):
        S.DeserializeFeatureFlags(None, 0, []).Unwrap()
    with pytest.raises(RException, match="too short"):
        S.DeserializeFeatureFlags(array("unsigned char", 16), 4, []).Unwrap()


def test_a_locator_of_a_small_block_is_its_size_and_where_it_lies():
    buffer = array("unsigned char", 20)
    locator = RNTupleLocator()
    locator.SetPosition(1)
    locator.SetNBytesOnStorage(2)
    assert S.SerializeLocator(locator, None).Unwrap() == 12
    assert S.SerializeLocator(locator, buffer).Unwrap() == 12
    read = RNTupleLocator()
    with pytest.raises(RException, match="too short locator"):
        S.DeserializeLocator(buffer, 11, read).Unwrap()
    assert S.DeserializeLocator(buffer, 12, read).Unwrap() == 12
    assert (read.GetType(), read.GetPosition["std::uint64_t"](), read.GetNBytesOnStorage()) == (
        RNTupleLocator.kTypeFile,
        1,
        2,
    )


def test_a_locator_of_a_block_past_two_gigabytes_is_a_kind_and_a_payload_length():
    buffer = array("unsigned char", 20)
    locator = RNTupleLocator()
    locator.SetPosition(1)
    locator.SetNBytesOnStorage(2**31)
    assert S.SerializeLocator(locator, buffer).Unwrap() == 20
    read = RNTupleLocator()
    assert S.DeserializeLocator(buffer, 20, read).Unwrap() == 20
    assert read.GetNBytesOnStorage() == 2**31
    assert read.GetPosition["std::uint64_t"]() == 1


def test_a_daos_locator_names_an_object_rather_than_a_place():
    buffer = array("unsigned char", 20)
    locator = RNTupleLocator()
    locator.SetType(RNTupleLocator.kTypeDAOS)
    locator.SetPosition(RNTupleLocatorObject64(1337))
    locator.SetNBytesOnStorage(420420)
    locator.SetReserved(0)
    assert S.SerializeLocator(locator, buffer).Unwrap() == 16
    read = RNTupleLocator()
    assert S.DeserializeLocator(buffer, 16, read).Unwrap() == 16
    assert read.GetType() == RNTupleLocator.kTypeDAOS
    assert read.GetNBytesOnStorage() == 420420
    assert read.GetReserved() == 0
    assert read.GetPosition["ROOT::RNTupleLocatorObject64"]().GetLocation() == 1337


def test_a_locator_of_a_kind_this_format_does_not_know_reads_as_unknown():
    buffer = array("unsigned char", 20)
    locator = RNTupleLocator()
    locator.SetType(RNTupleLocator.kTypeDAOS)
    locator.SetPosition(RNTupleLocatorObject64(1337))
    locator.SetNBytesOnStorage(420420)
    S.SerializeLocator(locator, buffer).Unwrap()
    head = memoryview(buffer).cast("B")[:4]
    head[:] = struct.pack("<I", struct.unpack("<I", head)[0] | 0x03000000)
    read = RNTupleLocator()
    S.DeserializeLocator(buffer, 20, read).Unwrap()
    assert read.GetType() == RNTupleLocator.kTypeUnknown


def test_an_envelope_link_is_a_length_and_the_locator_of_the_block_that_holds_it():
    buffer = array("unsigned char", 20)
    link = REnvelopeLink()
    link.fLength = 42
    link.fLocator.SetPosition(137)
    link.fLocator.SetNBytesOnStorage(7)
    assert S.SerializeEnvelopeLink(link, None).Unwrap() == 20
    assert S.SerializeEnvelopeLink(link, buffer).Unwrap() == 20
    with pytest.raises(RException, match="too short"):
        S.DeserializeEnvelopeLink(buffer, 3, link).Unwrap()
    read = REnvelopeLink()
    assert S.DeserializeEnvelopeLink(buffer, 20, read).Unwrap() == 20
    assert read.fLength == 42
    assert read.fLocator == link.fLocator


def test_a_cluster_summary_keeps_its_flags_above_fifty_six_bits_of_entries():
    summary = RClusterSummary()
    summary.fFirstEntry = 42
    summary.fNEntries = (1 << 56) - 1
    summary.fFlags = 0x02
    buffer = array("unsigned char", 24)
    assert S.SerializeClusterSummary(summary, None).Unwrap() == 24
    assert S.SerializeClusterSummary(summary, buffer).Unwrap() == 24
    with pytest.raises(RException, match="too short"):
        S.DeserializeClusterSummary(buffer, 23, RClusterSummary()).Unwrap()
    read = RClusterSummary()
    assert S.DeserializeClusterSummary(buffer, 24, read).Unwrap() == 24
    assert (read.fFirstEntry, read.fNEntries, read.fFlags) == (42, (1 << 56) - 1, 0x02)


def test_a_sharded_cluster_is_refused_and_so_is_one_of_too_many_entries():
    summary = RClusterSummary()
    summary.fNEntries = 1
    summary.fFlags = 0x01
    buffer = array("unsigned char", 24)
    S.SerializeClusterSummary(summary, buffer).Unwrap()
    with pytest.raises(RException, match="sharded"):
        S.DeserializeClusterSummary(buffer, 24, RClusterSummary()).Unwrap()
    summary.fFlags = 0
    summary.fNEntries = 1 << 56
    with pytest.raises(RException, match="exceed"):
        S.SerializeClusterSummary(summary, buffer).Unwrap()


def test_a_cluster_group_says_where_its_page_list_is():
    group = RClusterGroup()
    group.fMinEntry = 7
    group.fEntrySpan = 84600
    group.fNClusters = 42
    group.fPageListEnvelopeLink.fLength = 42
    group.fPageListEnvelopeLink.fLocator.SetPosition(137)
    group.fPageListEnvelopeLink.fLocator.SetNBytesOnStorage(7)
    buffer = array("unsigned char", 52)
    assert S.SerializeClusterGroup(group, None).Unwrap() == 48
    assert S.SerializeClusterGroup(group, buffer).Unwrap() == 48
    with pytest.raises(RException, match="too short"):
        S.DeserializeClusterGroup(buffer, 47, RClusterGroup()).Unwrap()
    read = RClusterGroup()
    assert S.DeserializeClusterGroup(buffer, 48, read).Unwrap() == 48
    assert (read.fMinEntry, read.fEntrySpan, read.fNClusters) == (7, 84600, 42)
    assert read.fPageListEnvelopeLink.fLength == 42
    assert read.fPageListEnvelopeLink.fLocator == group.fPageListEnvelopeLink.fLocator


def test_a_cluster_group_a_later_root_grew_past_its_frame_is_still_read():
    group = RClusterGroup()
    group.fMinEntry, group.fEntrySpan, group.fNClusters = 7, 84600, 42
    group.fPageListEnvelopeLink.fLength = 42
    group.fPageListEnvelopeLink.fLocator.SetPosition(137)
    group.fPageListEnvelopeLink.fLocator.SetNBytesOnStorage(7)
    buffer = array("unsigned char", 52)
    at = S.SerializeRecordFramePreamble(buffer)
    at += S.SerializeUInt64(group.fMinEntry, None if False else _at(buffer, at))
    at += S.SerializeUInt64(group.fEntrySpan, _at(buffer, at))
    at += S.SerializeUInt32(group.fNClusters, _at(buffer, at))
    at += S.SerializeEnvelopeLink(group.fPageListEnvelopeLink, _at(buffer, at)).Unwrap()
    at += S.SerializeUInt16(7, _at(buffer, at))
    S.SerializeFramePostscript(buffer, at).Unwrap()
    at += S.SerializeUInt16(13, _at(buffer, at))
    read = RClusterGroup()
    assert S.DeserializeClusterGroup(buffer, at, read).Unwrap() == 50
    assert (read.fMinEntry, read.fEntrySpan, read.fNClusters) == (7, 84600, 42)


def _at(buffer: numpy.ndarray, offset: int) -> numpy.ndarray:
    """``buffer + n``: the same memory, read from ``n`` bytes in."""
    return buffer[offset:]


def test_a_struct_handed_by_address_is_written_into_and_read_back_out_of():
    class Envelope:
        _cxx_layout_ = (
            "Envelope",
            (),
            (
                ("typeAndSize", "std::uint64_t", "", ()),
                ("payload", "std::uint64_t", "", ()),
                ("xxhash3", "std::uint64_t", "", ()),
            ),
        )
        _cxx_offsets_: ClassVar[dict[str, int]] = {"typeAndSize": 0, "payload": 8,
                                                   "xxhash3": 16}  # fmt: skip
        _cxx_size_ = 24

        def __init__(self):
            self.typeAndSize = 137
            self.payload = 0
            self.xxhash3 = 0

    envelope = Envelope()
    assert S.SerializeEnvelopePostscript(envelope, 16).Unwrap() == 8
    assert envelope.typeAndSize & 0xFFFF == 137
    assert envelope.typeAndSize >> 16 == 24
    assert envelope.xxhash3 != 0


def test_a_byte_swapped_word_is_the_same_number_the_other_way_round():
    assert RByteSwap.bswap[8](137) == 137 << 56
    assert RByteSwap.bswap[2](0x1234) == 0x3412


def test_a_serialiser_writes_from_where_a_pointer_into_a_buffer_points():
    """``unsigned char *pos = buffer; pos += RNTupleSerializer::SerializeUInt64(n, pos)``:
    C++ writes each piece where the previous one ended, so a pointer into an array is a
    buffer whose first byte is the one it points at."""
    from xrdroot.cppstd.cells import ItemRef

    buffer = array("unsigned char", 12)
    pos = ItemRef(buffer, 4)
    assert S.SerializeUInt16(0x1234, pos) == 2
    assert S.SerializeUInt32(0xDEADBEEF, ItemRef(buffer, 6)) == 4
    raw = bytes(memoryview(buffer).cast("B"))
    assert raw[4:10] == struct.pack("<HI", 0x1234, 0xDEADBEEF)
    assert raw[:4] == b"\0\0\0\0" and raw[10:] == b"\0\0"
