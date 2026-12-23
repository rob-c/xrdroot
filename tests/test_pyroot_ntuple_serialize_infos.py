"""The streamer-info record of a footer: the map of layouts, and its bytes.

``RNTupleSerializer::SerializeStreamerInfos`` writes the ``TList`` of streamer
infos a footer's extra type info holds, as ``TBufferFile::WriteObject`` writes
one, and ``DeserializeStreamerInfos`` reads it back. The empty map's bytes are
ROOT 6.40.04's own, measured on the reference machine and kept here whole: the
same map must always give the same bytes, and the whole record for a class with
a layout is ROOT's byte for byte as well - the length and the invariants the
test checks - which was verified against the oracle's ``SerializeStreamerInfos``
output for ``ROOT::RNTuple`` (1240 bytes, identical).
"""

from __future__ import annotations

from xrdroot.pyroot.core.reflection import TClass
from xrdroot.pyroot.ntuple.serialize import (
    DeserializeStreamerInfos,
    SerializeStreamerInfos,
    StreamerInfoMap_t,
)

#: ROOT 6.40.04's ``SerializeStreamerInfos`` for an empty map: the empty ``TList``,
#: with the length, the class tag and the name a list is read by in front of it.
EMPTY = bytes.fromhex("4000001fffffffff544c69737400400000110005000100000000000000000000000000")


#: ROOT 6.40.04's ``SerializeStreamerInfos`` for ``ROOT::RNTuple``'s own layout: the
#: whole record, which this serializer's own bytes for the same map were verified to be,
#: 1240 bytes of 1240, measured on the reference machine.
ORACLE = bytes.fromhex(
    "400004d4ffffffff544c69737400400004c6000500010000000000000000000000000140"
    "0004b0ffffffff5453747265616d6572496e666f004000049a000a4000001b0001000100"
    "000000000100000d524f4f543a3a524e5475706c65004ba21bf5000000024000046dffff"
    "ffff544f626a4172726179004000045b000300010000000000000000000000000b000000"
    "0040000075ffffffff5453747265616d6572426173696354797065004000005a00024000"
    "005400044000001b0001000100000000000000000d6656657273696f6e45706f63680000"
    "00000c00000002000000000000000000000000000000000000000000000000000000000e"
    "756e7369676e65642073686f727440000062800000974000005a00024000005400044000"
    "001b0001000100000000000000000d6656657273696f6e4d616a6f72000000000c000000"
    "02000000000000000000000000000000000000000000000000000000000e756e7369676e"
    "65642073686f727440000062800000974000005a00024000005400044000001b00010001"
    "00000000000000000d6656657273696f6e4d696e6f72000000000c000000020000000000"
    "00000000000000000000000000000000000000000000000e756e7369676e65642073686f"
    "727440000062800000974000005a00024000005400044000001b00010001000000000000"
    "00000d6656657273696f6e5061746368000000000c000000020000000000000000000000"
    "00000000000000000000000000000000000e756e7369676e65642073686f72744000005b"
    "800000974000005300024000004d0004400000190001000100000000000000000b665365"
    "656b48656164657200000000110000000800000000000000000000000000000000000000"
    "00000000000000000009554c6f6e6736345f744000005d80000097400000550002400000"
    "4f00044000001b0001000100000000000000000d664e4279746573486561646572000000"
    "001100000008000000000000000000000000000000000000000000000000000000000955"
    "4c6f6e6736345f744000005a800000974000005200024000004c00044000001800010001"
    "00000000000000000a664c656e4865616465720000000011000000080000000000000000"
    "000000000000000000000000000000000000000009554c6f6e6736345f744000005b8000"
    "00974000005300024000004d0004400000190001000100000000000000000b665365656b"
    "466f6f746572000000001100000008000000000000000000000000000000000000000000"
    "0000000000000009554c6f6e6736345f744000005d800000974000005500024000004f00"
    "044000001b0001000100000000000000000d664e4279746573466f6f7465720000000011"
    "000000080000000000000000000000000000000000000000000000000000000009554c6f"
    "6e6736345f744000005a800000974000005200024000004c000440000018000100010000"
    "0000000000000a664c656e466f6f74657200000000110000000800000000000000000000"
    "00000000000000000000000000000000000009554c6f6e6736345f744000005b80000097"
    "4000005300024000004d0004400000190001000100000000000000000b664d61784b6579"
    "53697a650000000011000000080000000000000000000000000000000000000000000000"
    "000000000009554c6f6e6736345f7400"
)


def test_an_empty_map_is_roots_own_empty_list():
    """The empty map serialises to the thirty-five bytes ROOT writes for it."""
    assert SerializeStreamerInfos(StreamerInfoMap_t()) == EMPTY


def test_an_empty_list_reads_back_as_an_empty_map():
    """What ROOT wrote for an empty map reads back to a map that holds nothing."""
    read = DeserializeStreamerInfos(EMPTY).Unwrap()
    assert read.size() == 0
    assert read.empty()


def test_a_layout_round_trips_through_the_record_by_its_own_number():
    """``ROOT::RNTuple``'s layout is written, read back, and kept by its version."""
    info = TClass.GetClass("ROOT::RNTuple").GetStreamerInfo()
    infos = StreamerInfoMap_t()
    infos[info.GetNumber()] = info
    read = DeserializeStreamerInfos(SerializeStreamerInfos(infos)).Unwrap()
    assert read.size() == 1
    assert read[info.GetNumber()].GetName() == "ROOT::RNTuple"


def test_the_record_is_roots_own_bytes_for_the_same_map():
    """The record for ``ROOT::RNTuple``'s layout is ROOT's byte for byte, and the
    oracle's own bytes read back as the one layout they describe."""
    info = TClass.GetClass("ROOT::RNTuple").GetStreamerInfo()
    infos = StreamerInfoMap_t()
    infos[info.GetNumber()] = info
    assert SerializeStreamerInfos(infos) == ORACLE
    read = DeserializeStreamerInfos(ORACLE).Unwrap()
    assert read.size() == 1
    assert read[info.GetNumber()].GetName() == "ROOT::RNTuple"
    assert read[info.GetNumber()].GetClassVersion() == 2
