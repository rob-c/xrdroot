"""Reading ROOT files in pure Python.

The files under ``tests/data`` are real ones written by real ROOT versions
(see the README there), so what is asserted here is what ROOT wrote. The
crafted bytes are for the corners no honest file in the corpus reaches: a
64-bit file header, a directory with no keys, and a tree written before this
reader's history begins.
"""

from __future__ import annotations

import array
import datetime
import io
import math
import os
import pathlib
import pickle
import struct
import zlib

import numpy as np
import pytest

import xrdroot
from support import plain
from xrdroot import (
    Branch,
    Directory,
    FormatError,
    Jagged,
    Key,
    ROOTFile,
    TTree,
    UnsupportedFeatureError,
    open_root,
)
from xrdroot.buffer import (
    BYTE_COUNT_MASK,
    CLASS_MASK,
    MAP_OFFSET,
    NEW_CLASS_TAG,
    Buffer,
    Named,
)
from xrdroot.compression import _lz4, _xxh64, algorithm, decompress
from xrdroot.cxx import parse
from xrdroot.file import Source, _directory_record
from xrdroot.graph import Graph
from xrdroot.hist import Histogram
from xrdroot.interp import (
    MEMBER_WISE,
    Refused,
    _class_held,
    _columns,
    _container_column,
    _Described,
    _each_row,
    _map_column,
    _objects,
    _sequence,
    build,
)
from xrdroot.objects import BranchRecord, LeafRecord, read_branch, read_tree
from xrdroot.streamers import Member
from xrdroot.tree import AHEAD, Basket, _ahead_run, _remote

DATA = pathlib.Path(__file__).parent / "data"


def opened(name: str) -> ROOTFile:
    return open_root(str(DATA / f"{name}.root"))


@pytest.fixture
def simple():
    with opened("simple") as handle:
        yield handle["tree"]


@pytest.fixture
def flat():
    with opened("small-flat-tree") as handle:
        yield handle["tree"]


# -- crafted bytes --------------------------------------------------------


def tstring(text: str) -> bytes:
    raw = text.encode()
    return bytes([len(raw)]) + raw


def record(version: int, body: bytes = b"") -> bytes:
    """A byte-counted record, which is how ROOT introduces every class."""
    return struct.pack(">IH", BYTE_COUNT_MASK | (2 + len(body)), version) + body


def key_bytes(
    classname: str,
    name: str,
    title: str = "",
    *,
    seek_key: int = 0,
    payload: bytes = b"",
    big: bool = False,
    datime: int = 0,
) -> bytes:
    tail = tstring(classname) + tstring(name) + tstring(title)
    keylen = 18 + (16 if big else 8) + len(tail)
    seeks = struct.pack(">qq" if big else ">ii", seek_key, 0)
    version = 1004 if big else 4
    head = struct.pack(">iHiIhh", keylen + len(payload), version, len(payload), datime, keylen, 1)
    return head + seeks + tail + payload


def wide_file(*, seek_keys_broken: bool = False) -> bytes:
    """A whole ROOT file in the 64-bit layout, holding one unreadable object."""
    begin, nbytes_name = 100, 32
    seek_keys = begin + nbytes_name + 42
    inner = key_bytes("TH1F", "h", "a histogram", seek_key=seek_keys + 100, big=True)
    keys = key_bytes("TDirectory", "f", big=True, seek_key=seek_keys) + struct.pack(">i", 1) + inner
    directory = struct.pack(
        ">HIIiiqqq",
        1005,
        0,
        0,
        len(keys),
        nbytes_name,
        begin,
        0,
        0 if seek_keys_broken else seek_keys,
    )
    header = struct.pack(">4sii", b"root", 1000004, begin) + struct.pack(
        ">qqiiiBiqi", len(keys) + seek_keys, 0, 0, 0, nbytes_name, 4, 1, 0, 0
    )
    return header.ljust(begin + nbytes_name, b"\x00") + directory + keys


def named_bytes(name: str, title: str = "") -> bytes:
    return record(1, struct.pack(">HII", 1, 0, 0) + tstring(name) + tstring(title))


def objarray_bytes() -> bytes:
    """A ``TObjArray`` holding nothing, which is what an empty tree has."""
    return record(3, struct.pack(">HII", 1, 0, 0) + tstring("") + struct.pack(">ii", 0, 0))


def root4_tree_bytes() -> bytes:
    """A ``TTree`` in the ROOT 4 layout, where every counter is a narrow one."""
    body = named_bytes("t", "a ROOT 4 tree") + record(1) * 3
    body += struct.pack(">dddd", 7, 0, 0, 0)  # entries, then bytes written three ways
    body += struct.pack(">iii", 0, 0, 0)  # timer interval, scan field, update
    body += struct.pack(">iiii", 0, 0, 0, 0)  # the entry and size limits, and the estimate
    return record(5, body + objarray_bytes())


def root4_branch_bytes(version: int = 8, *, wide: bool = False) -> bytes:
    """A ``TBranch`` in the ROOT 4 layout, with one basket written out."""
    body = named_bytes("b", "b/I") + (record(1) if version > 7 else b"")
    body += struct.pack(">iiii", 1, 4096, 0, 1)  # compression, basket size, offsets, baskets
    body += struct.pack(">iii", 5, 0, 2)  # next entry, offset in the parent, max baskets
    if version > 6:
        body += struct.pack(">i", 0)  # split level
    body += struct.pack(">ddd", 5, 0, 0)  # entries, then bytes written both ways
    body += objarray_bytes() * 3
    tables = b"\x01" + struct.pack(">ii", 40, 0)  # how many bytes each basket is
    tables += b"\x01" + struct.pack(">ii", 0, 5)  # the entry each of them starts at
    if wide:
        tables += b"\x02" + struct.pack(">qq", 128, 0)  # 2 says the seeks took 64 bits
    else:
        tables += b"\x01" + struct.pack(">ii", 128, 0)
    return record(version, body + tables + tstring(""))


def oldest_tree_bytes() -> bytes:
    """A ``TTree`` of the first version read without its file's description."""
    body = named_bytes("t", "an old tree") + record(1) * 3
    body += struct.pack(">qqqq", 7, 0, 0, 0)  # entries, then bytes written three ways
    body += struct.pack(">d", 1)  # the weight
    body += struct.pack(">iii", 0, 0, 0)  # timer interval, scan field, update
    body += struct.pack(">qqqqq", 0, 0, 0, 0, 0)  # the entry and size limits
    return record(16, body + objarray_bytes())


def described_tree_bytes(version: int = 11) -> bytes:
    """A ``TTree`` of ROOT 4's middle years: doubles for counters, and a weight."""
    body = named_bytes("t", "a described tree") + record(1) * 3
    body += struct.pack(">ddddd", 9, 0, 0, 0, 1)  # entries, bytes three ways, weight
    body += struct.pack(">iii", 0, 0, 0)  # timer interval, scan field, update
    body += struct.pack(">iiii", 0, 0, 0, 0)  # the entry and size limits, and the estimate
    return record(version, body + objarray_bytes())


def described_source(**members: tuple[int, str]) -> Source:
    """A file whose only streamer information is a ``TTree`` of the members given."""
    source = source_over(b"")
    source._streamers = {
        "TTree": {
            name: Member(name, "", stype, typename, 0)
            for name, (stype, typename) in members.items()
        }
    }
    return source


#: The members ROOT 4.00 described its ``TTree`` version 11 with, up to its branches.
ROOT4_TREE_MEMBERS = {
    "TNamed": (67, "BASE"),
    "TAttLine": (0, "BASE"),
    "TAttFill": (0, "BASE"),
    "TAttMarker": (0, "BASE"),
    **dict.fromkeys(
        ("fEntries", "fTotBytes", "fZipBytes", "fSavedBytes", "fWeight"), (8, "Double_t")
    ),
    **dict.fromkeys(("fTimerInterval", "fScanField", "fUpdate"), (3, "Int_t")),
    **dict.fromkeys(("fMaxEntryLoop", "fMaxVirtualSize", "fAutoSave", "fEstimate"), (3, "Int_t")),
    "fBranches": (61, "TObjArray"),
}


def oldest_branch_bytes() -> bytes:
    """A ``TBranch`` of the first version ROOT 5 wrote."""
    body = named_bytes("b", "b/I") + record(1)
    body += struct.pack(">iiii", 1, 4096, 0, 0)  # compression, basket size, offsets, baskets
    body += struct.pack(">q", 0)  # the entry the next basket would start at
    body += struct.pack(">iii", 0, 0, 0)  # offset in the parent, max baskets, split level
    body += struct.pack(">qqq", 5, 0, 0)  # entries, then bytes written both ways
    body += objarray_bytes() * 3
    return record(10, body + b"\x01" + b"\x01" + b"\x01" + tstring(""))


def basket_bytes(payload: bytes, *, nevsize: int, nevbuf: int, last: int) -> bytes:
    """A basket whose event size is written negative, so features follow it."""
    tail = tstring("TBasket") + tstring("b") + tstring("")
    fields = (
        struct.pack(">hii", 4, 4096, -nevsize)
        + record(1, b"\x00")
        + struct.pack(">ii", nevbuf, last)
        + b"\x00"
    )
    keylen = 18 + 8 + len(tail) + len(fields)
    head = struct.pack(">iHiIhh", keylen + len(payload), 4, len(payload), 0, keylen, 1)
    return head + struct.pack(">ii", 0, 0) + tail + fields + payload


#: How long the key in front of a crafted basket is, which its offsets count from.
BASKET_KEYLEN = 18 + 8 + len(tstring("TBasket") + tstring("b") + tstring(""))


def inline_basket_bytes(
    payload: bytes,
    *,
    flag: int,
    nevbuf: int = 2,
    version: int = 2,
    offsets: tuple[int, ...] = (),
    displaced: bool = False,
    nevsize: int = 2,
) -> bytes:
    """A basket written into its branch, with the bytes of its entries after it."""
    tail = tstring("TBasket") + tstring("b") + tstring("")
    last = BASKET_KEYLEN + len(payload)
    head = struct.pack(">iHiIhh", BASKET_KEYLEN, 4, 0, 0, BASKET_KEYLEN, 1)
    body = struct.pack(">hii", version, 4096, nevsize)
    if nevsize < 0:  # a negative size means feature bits follow
        body += record(1, b"\x00")
    body += struct.pack(">ii", nevbuf, last) + bytes([flag])
    if offsets:
        body += struct.pack(f">i{len(offsets)}i", len(offsets), *offsets)
    if displaced:
        body += struct.pack(">ii", 1, 7)
    if version <= 1:
        body += struct.pack(">i", last)  # the oldest baskets said how long they were
    return head + struct.pack(">ii", 0, 0) + tail + body + bytes(BASKET_KEYLEN) + payload


def without_displacements(places: tuple[int, ...]) -> list[int]:
    """The offsets a basket keeps when their top byte is a displacement rather than a place."""
    return [at & 0xFFFFFF for at in places]


def source_over(data: bytes, name: str = "crafted") -> Source:
    return Source(io.BytesIO(data), name, owned=True)


# -- Buffer ---------------------------------------------------------------


def test_a_buffer_reads_every_width_of_number():
    buf = Buffer(struct.pack(">BbHhIiqd", 1, -1, 2, -2, 3, -3, -4, 0.5))
    assert (buf.u8(), buf.i8(), buf.u16(), buf.i16()) == (1, -1, 2, -2)
    assert (buf.u32(), buf.i32(), buf.i64(), buf.f64()) == (3, -3, -4, 0.5)
    assert buf.remaining == 0
    assert repr(buf) == "<Buffer at 30 of 30>"


def test_a_short_record_says_so_rather_than_reading_past_the_end():
    with pytest.raises(FormatError, match="ends 4 bytes before"):
        Buffer(b"\x00\x01").i32()
    with pytest.raises(FormatError, match="asked for 9 bytes"):
        Buffer(b"\x00").take(9)
    with pytest.raises(FormatError, match="array of 16 bytes"):
        Buffer(b"\x00").i64s(2)


def test_strings_come_in_both_lengths_ROOT_writes():
    long = "x" * 300
    buf = Buffer(tstring("short") + b"\xff" + struct.pack(">i", 300) + long.encode())
    assert buf.string() == "short"
    assert buf.string() == long


def test_a_class_name_without_its_terminator_is_a_format_error():
    assert Buffer(b"TTree\x00rest").cstring() == "TTree"
    with pytest.raises(FormatError, match="ran off the end"):
        Buffer(b"TTree").cstring()


def test_a_record_written_without_a_byte_count_can_be_read_but_not_skipped():
    buf = Buffer(struct.pack(">HH", 7, 0))
    assert buf.header() == (7, None)
    assert buf.pos == 2
    assert Buffer(record(3)).header() == (3, 6)
    with pytest.raises(FormatError, match="cannot be skipped"):
        Buffer(struct.pack(">HH", 7, 0)).skip_record()


def test_resuming_after_a_record_moves_only_when_there_is_somewhere_to_move():
    buf = Buffer(b"\x00\x00\x00\x00")
    buf.resume(None)
    assert buf.pos == 0
    buf.resume(3)
    assert buf.pos == 3


def test_a_referenced_object_carries_an_extra_word():
    plain = Buffer(struct.pack(">HII", 1, 7, 0))
    assert plain.tobject() == (7, 0)
    marked = Buffer(struct.pack(">HIIH", 1, 7, 1 << 4, 0))
    assert marked.tobject() == (7, 16)
    assert marked.remaining == 0


def test_the_process_beside_an_identifier_is_not_in_it():
    """The index a record names is that file's, so it comes back beside the identifier and not
    folded into its top byte - and the bits are the file's, with none of the reader's own:
    these words go back out to a file as they came in."""
    assert Buffer(struct.pack(">HIIH", 1, 9, 1 << 4, 1)).referenced() == (9, 1 << 4, 1)
    assert Buffer(struct.pack(">HII", 1, 9, 0)).referenced() == (9, 0, None)


def test_a_named_object_gives_its_name_and_title():
    body = struct.pack(">HII", 1, 0, 0) + tstring("pt") + tstring("transverse momentum")
    buf = Buffer(record(1, body))
    assert buf.named() == ("pt", "transverse momentum")


def test_a_null_or_repeated_object_is_read_from_the_map_not_the_stream():
    assert Buffer(struct.pack(">I", 0)).any({}) is None
    buf = Buffer(struct.pack(">I", 40))
    buf.refs[40] = "seen before"
    assert buf.any({}) == "seen before"


def test_a_new_class_is_read_and_remembered_for_the_next_reference():
    body = b"Thing\x00" + b"\x07"
    stream = (
        struct.pack(">I", BYTE_COUNT_MASK | (4 + len(body)))
        + struct.pack(">I", NEW_CLASS_TAG)
        + body
    )
    buf = Buffer(stream)
    assert buf.any({"Thing": lambda b: b.u8()}) == 7
    assert buf.refs[4 + MAP_OFFSET] == "Thing"


def test_a_class_reference_that_points_nowhere_is_a_format_error():
    stream = struct.pack(">II", BYTE_COUNT_MASK | 4, CLASS_MASK | 999)
    with pytest.raises(FormatError, match="points nowhere"):
        Buffer(stream).any({})


def test_an_unknown_class_is_stepped_over_and_named():
    body = b"TH1F\x00" + b"junk"
    stream = (
        struct.pack(">I", BYTE_COUNT_MASK | (4 + len(body)))
        + struct.pack(">I", NEW_CLASS_TAG)
        + body
        + b"after"
    )
    buf = Buffer(stream)
    assert buf.any({}) == "TH1F"
    assert buf.take(5) == b"after"


def test_an_unknown_class_with_no_length_cannot_be_stepped_over():
    stream = struct.pack(">I", NEW_CLASS_TAG) + b"TH1F\x00"
    with pytest.raises(FormatError, match="no length to skip"):
        Buffer(stream).any({})


def test_an_object_array_yields_what_it_holds():
    item = struct.pack(">I", NEW_CLASS_TAG) + b"Num\x00" + b"\x05"
    body = struct.pack(">HII", 1, 0, 0) + tstring("") + struct.pack(">ii", 1, 0) + item
    buf = Buffer(record(3, body))
    assert buf.objarray({"Num": lambda b: b.u8()}) == [5]
    assert buf.remaining == 0


#: ROOT 6.40's own bytes for ``TObjArray a(2, 0); a.SetName("axes");
#: a.Add(new TObjString("first"));`` written with ``TBufferFile::WriteObject``: the record its
#: class puts in front of itself, then its name, its size, its lower bound and its one entry.
ROOT_OBJARRAY = bytes.fromhex(
    "40000054ffffffff544f626a4172726179004000"
    "0042000300010000000000000000046178657300"
    "0000010000000040000025ffffffff544f626a53"
    "7472696e67004000001200010001000000000000"
    "0000056669727374"
)


def test_an_object_array_comes_back_named_as_roothanded_it_on_file():
    buf = Buffer(ROOT_OBJARRAY)
    held = buf.any({"TObjArray": lambda b: b.objarray({})})
    assert (type(held).__name__, held.name, list(held)) == ("Written", "axes", ["TObjString"])
    assert buf.remaining == 0


# -- compression ----------------------------------------------------------


def test_a_compressed_block_names_its_algorithm():
    assert algorithm(b"ZL\x08") == "zlib"
    assert algorithm(b"CS\x01") == "the pre-2005 ROOT algorithm"
    assert algorithm(b"??") == "an unknown algorithm"


def block(tag: bytes, payload: bytes, unpacked: int) -> bytes:
    return (
        tag
        + b"\x08"
        + len(payload).to_bytes(3, "little")
        + unpacked.to_bytes(3, "little")
        + payload
    )


def test_zlib_blocks_are_undone_one_after_another():
    first, second = b"hello ", b"world"
    data = block(b"ZL", zlib.compress(first), len(first)) + block(
        b"ZL", zlib.compress(second), len(second)
    )
    assert decompress(data, 11) == b"hello world"


def test_an_lz4_block_is_undone_after_its_checksum(monkeypatch):
    sequence = lz4_literals(b"physics")
    data = block(b"L4", _xxh64(sequence).to_bytes(8, "big") + sequence, 7)
    assert decompress(data, 7) == b"physics"


def test_lzma_and_zstd_blocks_are_undone_too(monkeypatch):
    import lzma

    body = b"x" * 40
    assert decompress(block(b"XZ", lzma.compress(body), 40), 40) == body
    import pyntuple.compress as reader
    import xrdroot.compression as codec

    monkeypatch.setattr(reader, "_zstd", lambda blk, size: blk * size)
    monkeypatch.setattr(codec, "_zstd", lambda blk, size: blk * size)
    assert decompress(block(b"ZS", b"ab", 2), 4) == b"abab"


def deflated(payload: bytes) -> bytes:
    """The deflate stream alone, which is what ROOT wrote before 2005."""
    maker = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    return maker.compress(payload) + maker.flush()


def test_a_pre_2005_block_is_deflate_with_the_wrapper_left_off():
    body = b"a physics file from the last century" * 4
    data = block(b"CS", deflated(body), len(body))
    assert decompress(data, len(body)) == body


def test_a_pre_2005_block_that_will_not_inflate_says_so():
    with pytest.raises(FormatError, match="would not inflate"):
        decompress(block(b"CS", b"not deflate at all", 4), 4)


def test_a_pre_2005_block_of_the_wrong_length_is_not_handed_back():
    body = b"eight!!!"
    with pytest.raises(FormatError, match="gave 8 bytes where 4"):
        decompress(block(b"CS", deflated(body), 4), 8)


def test_a_compression_this_reader_does_not_undo_is_refused_by_name():
    with pytest.raises(UnsupportedFeatureError, match="an unknown algorithm"):
        decompress(block(b"QQ", b"xx", 2), 2)


def test_a_truncated_compressed_object_is_a_format_error():
    with pytest.raises(FormatError, match="ran out after 0 of 8"):
        decompress(b"ZL\x08\x00\x00", 8)
    with pytest.raises(FormatError, match="says it is 1 bytes and only 0"):
        decompress(block(b"ZL", b"x", 1)[:-1], 8)


def test_a_block_that_gives_more_than_promised_is_a_format_error():
    body = b"y" * 10
    with pytest.raises(FormatError, match="gave 10 bytes where 5"):
        decompress(block(b"ZL", zlib.compress(body), 10), 5)


def lz4_literals(payload: bytes) -> bytes:
    """An LZ4 sequence of literals only, which is how a block ends."""
    count = len(payload)
    if count < 15:
        return bytes([count << 4]) + payload
    token, count = bytes([0xF0]), count - 15
    while count >= 255:
        token += b"\xff"
        count -= 255
    return token + bytes([count]) + payload


def test_lz4_copies_literals_out_however_many_there_are():
    for size in (3, 15, 270, 600):
        payload = bytes(range(size % 251)) * (size // max(size % 251, 1))
        payload = (b"abc" * size)[:size]
        assert _lz4(lz4_literals(payload) + b"", size) == payload


def test_lz4_repeats_what_it_has_already_written():
    #: four literals, then a match of four at a distance of four
    data = bytes([0x40]) + b"abcd" + b"\x04\x00" + lz4_literals(b"!")
    assert _lz4(data, 9) == b"abcdabcd!"


def test_lz4_spells_a_run_as_a_match_that_overlaps_itself():
    data = bytes([0x1B]) + b"a" + b"\x01\x00" + lz4_literals(b"z")
    assert _lz4(data, 17) == b"a" * 16 + b"z"


def test_lz4_reads_a_long_match_length_the_way_it_reads_a_long_literal():
    data = bytes([0x1F]) + b"a" + b"\x01\x00" + b"\xff\x02" + lz4_literals(b"z")
    assert _lz4(data, 1 + 19 + 255 + 2 + 1) == b"a" * (1 + 19 + 255 + 2) + b"z"


def test_an_lz4_block_may_end_on_a_match():
    assert _lz4(bytes([0x10]) + b"a" + b"\x01\x00", 5) == b"aaaaa"


def test_an_lz4_match_cannot_point_before_the_block():
    with pytest.raises(FormatError, match="bytes before the block"):
        _lz4(bytes([0x10]) + b"a" + b"\x09\x00" + b"\x00", 12)


def test_an_lz4_block_that_stops_mid_sequence_is_a_format_error():
    with pytest.raises(FormatError, match="ends in the middle"):
        _lz4(bytes([0xF0]), 4)
    with pytest.raises(FormatError, match="gave 1 bytes where 9"):
        _lz4(lz4_literals(b"a"), 9)


# -- files, keys and directories ------------------------------------------


def test_a_file_that_is_not_a_root_file_says_which_it_is(tmp_path):
    page = tmp_path / "error.html"
    page.write_bytes(b"<html>404</html>" * 20)
    with pytest.raises(FormatError, match="is not a ROOT file"):
        open_root(str(page))


def test_a_truncated_file_says_where_it_ended(tmp_path):
    short = tmp_path / "cut.root"
    short.write_bytes((DATA / "simple.root").read_bytes()[:200])
    with pytest.raises(FormatError, match="the file is truncated"):
        open_root(str(short))


def test_a_file_object_is_read_as_it_is_and_left_for_whoever_opened_it():
    handle = (DATA / "simple.root").open("rb")
    with open_root(handle) as root:
        assert root.keys() == ["tree"]
        assert root.name.endswith("simple.root")
        assert "written by ROOT 60600" in repr(root)
    assert not handle.closed
    handle.close()


def test_a_worker_process_opens_the_file_again_rather_than_sharing_one_handle(monkeypatch):
    """Two processes on one handle seek over each other; the child reopens.

    Standing in for the fork is a process id that is not the one that opened
    the file, which is the only thing the reader can tell about a worker.
    """
    with open_root(str(DATA / "simple.root")) as root:
        source = root._source
        inherited = source.handle
        monkeypatch.setattr(os, "getpid", lambda: -1)
        assert root["tree"]["one"].array().tolist() == [1.0, 2.0, 3.0, 4.0]
        assert source.handle is not inherited
        assert not inherited.closed  # the parent's descriptor, not this one's
    inherited.close()


def test_a_file_object_cannot_be_read_from_a_process_that_did_not_open_it(monkeypatch):
    """Reopening needs a URL; a handle someone else opened has none."""
    with (DATA / "simple.root").open("rb") as handle, open_root(handle) as root:
        monkeypatch.setattr(os, "getpid", lambda: -1)
        with pytest.raises(UnsupportedFeatureError, match="opened from a file object"):
            root["tree"]["one"].array()


def test_a_tree_can_be_sent_to_another_process_and_read_there():
    """Pickling a tree sends the name of the file, not the open file."""
    with open_root(str(DATA / "simple.root")) as root:
        sent = pickle.dumps(root["tree"])
    tree = pickle.loads(sent)
    try:
        assert tree["one"].array().tolist() == [1.0, 2.0, 3.0, 4.0]
    finally:
        tree._source.close()


def test_a_file_object_cannot_be_sent_to_another_process():
    with (DATA / "simple.root").open("rb") as handle, open_root(handle) as root:
        with pytest.raises(UnsupportedFeatureError, match="cannot be sent to another process"):
            pickle.dumps(root["tree"])


def test_a_file_object_with_no_name_still_opens():
    data = (DATA / "simple.root").read_bytes()
    with open_root(io.BytesIO(data)) as root:
        assert root.trees() == ["tree"]


def test_a_key_says_what_it_holds_and_when_it_was_written():
    with opened("simple") as root:
        key = root._keys[0]
        assert (key.classname, key.name, key.cycle) == ("TTree", "tree", 1)
        assert repr(key) == "<Key 'tree';1 of class TTree>"
        assert key.time.year >= 1995
        assert key.compressed is (key.objlen != key.nbytes - key.keylen)


def test_a_directory_behaves_like_the_mapping_it_is():
    with opened("dirs-6.14.00") as root:
        assert list(root) == ["dir1", "dir2", "dir3"]
        assert len(root) == 3
        assert "dir1" in root and "nope" not in root
        assert root.classnames()["dir1"] == "TDirectory"
        assert root.get("nope") is None
        assert root.get("nope", "fallback") == "fallback"
        assert repr(root["dir1"]) == "<Directory dir1 with 1 keys>"
        assert root["dir1"].path == "dir1"
        assert root["dir1/dir11"].keys() == ["h1"]
        with pytest.raises(KeyError, match="is not in /"):
            root["missing"]


def test_a_directory_holding_no_tree_says_so_when_asked_for_one():
    with opened("dirs-6.14.00") as root:
        assert root.trees() == []
        with pytest.raises(KeyError, match="holds 0 trees"):
            root.tree()
        assert root.classnames() == dict.fromkeys(("dir1", "dir2", "dir3"), "TDirectory")


def keyed(payload: bytes, classname: str, classes: dict) -> Directory:
    """A directory of one crafted key, whose class the source describes as asked."""
    pad = 64
    data = bytes(pad) + key_bytes(classname, "thing", seek_key=pad, payload=payload)
    source = source_over(data)
    source._streamers = classes
    return Directory(source, [Key(Buffer(data[pad:]))])


def test_a_key_holding_an_object_the_file_describes_reads_as_a_dictionary():
    """`WriteObjectAny` puts one object in a key, and this is that object."""
    bookkeeping = {"fUniqueID": 0, "fBits": 50331648}
    with opened("tlv-split99") as root:
        assert root["tlv"] == {
            "TObject": bookkeeping,
            "fP": {"TObject": bookkeeping, "fX": 10.0, "fY": 20.0, "fZ": 30.0},
            "fE": 40.0,
        }


def test_a_key_holding_a_string_is_that_string():
    with opened("string-example") as root:
        summary = root["FileSummaryRecord"]
    assert summary.startswith('{"LumiCounter.eventsByRun"') and summary.endswith("}")


def test_a_tdatime_is_the_moment_it_stands_for():
    """`TDatime` streams one packed word and no record, and always has."""
    stamp = datetime.datetime(2006, 1, 2, 15, 4, 5)
    with opened("tdatime") as root:
        assert root["tda"] == stamp
        assert root["foo"]["d"] == stamp
        assert plain(root["dat"]) == {"d": stamp, "pad": list(b"12345\x00")}
        tree = root["tree"]
        assert tree.typenames()["b0"] == "datetime"
        assert tree["b0"].array() == [stamp, stamp.replace(day=3)]
        assert [row["d"] for row in tree["b3"].array()] == [stamp, stamp.replace(day=3)]


def test_a_key_of_a_class_the_file_says_nothing_about_is_refused_by_name():
    directory = keyed(b"", "Mystery", {})
    with pytest.raises(UnsupportedFeatureError, match="does not describe its layout"):
        directory["thing"]


def test_a_key_whose_bytes_run_out_early_is_a_class_that_streams_itself():
    described = {"Thing": {"n": Member("n", "", 3, "int", 1)}}
    directory = keyed(record(1, b"\x00\x00"), "Thing", described)
    with pytest.raises(UnsupportedFeatureError, match="are not laid out the way"):
        directory["thing"]


def test_a_key_with_bytes_left_over_is_a_class_that_streams_itself():
    described = {"Thing": {"n": Member("n", "", 3, "int", 1)}}
    directory = keyed(record(1, struct.pack(">i", 5)) + bytes(4), "Thing", described)
    with pytest.raises(UnsupportedFeatureError, match="left 4 bytes over"):
        directory["thing"]


# -- the objects ROOT's own kit writes ------------------------------------

#: What ROOT put in the ten bins of ``h1d``, and the sums of squared weights
#: beside them, as go-hep's own reader of the same file gives them back.
GAUSS = [6.6, 72.6, 543.4, 1708.3, 3130.6, 3136.1, 1753.4, 540.1, 101.2, 7.7]
GAUSS_W2 = [7.26, 79.86, 597.74, 1879.13, 3443.66, 3449.71, 1928.74, 594.11, 111.32, 8.47]


def test_a_histogram_is_its_bins_its_edges_and_its_axes():
    with opened("gauss-h1") as root:
        hist = root["h1d"]
        _assert_histogram_identity(hist)
        _assert_histogram_bins(hist)


def _assert_histogram_identity(hist):
    assert repr(hist) == "<TH1D 'h1d' of 10 bins, 10004 entries>"
    assert (hist.name, hist.title, hist.classname) == ("h1d", "h1d", "TH1D")
    assert (hist.shape, len(hist), hist.entries) == ((10,), 10, 10004.0)
    assert [round(value, 4) for value in hist.values()] == GAUSS
    assert [round(value, 4) for value in hist.errors()] == [
        round(math.sqrt(w2), 4) for w2 in GAUSS_W2
    ]


def _assert_histogram_bins(hist):
    # The two ROOT keeps at the ends are what the bins fell out of.
    assert list(hist.values(flow=True))[:1] == [2.0]
    assert round(hist.sum(flow=True) - hist.sum(), 4) == 6.0
    assert round(hist.sum(flow=True), 4) == 11006.0
    assert len(hist.edges()) == 11
    assert hist.edges()[0] == -4.0 and hist.edges()[-1] == 4.0
    assert hist.axes[0].centers()[0] == -3.6
    assert repr(hist.axes[0]) == "<Axis 'xaxis' of 10 bins from -4 to 4>"


def test_a_histogram_binned_unevenly_keeps_every_edge_it_was_written_with():
    """An evenly binned axis writes no edges at all: the two ends say where they are."""
    with opened("gauss-h1") as root:
        assert len(root["h1d"].axes[0]._edges) == 0
        uneven = root["h1d-var"].axes[0]
        assert len(uneven._edges) == 11
        assert (uneven.low, uneven.high, len(uneven)) == (-4.0, 4.0, 10)
        # Written exactly, where working them out from the ends would drift.
        assert list(uneven.edges())[3] == -1.6
        assert -4.0 + 0.8 * 3 != -1.6


def test_a_two_dimensional_histogram_gives_a_row_of_bins_for_each_bin_along_x():
    with opened("gauss-h2") as root:
        for name in ("h2d", "h2f"):
            hist = root[name]
            assert hist.shape == (3, 3)
            assert len(hist) == 9
            assert [list(row) for row in hist.values()] == [
                [501.0, 488.0, 314.0],
                [385.0, 379.0, 221.0],
                [228.0, 232.0, 164.0],
            ]
            assert hist.sum() == 2912.0
            assert hist.errors()[0][0] == math.sqrt(501.0)
            assert len(hist.values(flow=True)) == 5
            assert len(hist.values(flow=True)[0]) == 5
            assert list(hist.edges(1)) == [0.0, 1.0, 2.0, 3.0]


def test_a_histogram_filled_without_weights_takes_its_error_from_the_count():
    """No sum of squared weights was kept, so the error on *n* counts is its root."""
    with opened("dirs-6.14.00") as root:
        hist = root["dir1/dir11/h1"]
        assert len(hist.members["TH1"]["fSumw2"]) == 0
        assert list(hist.values())[:4] == [3.0, 1.0, 0.0, 1.0]
        assert list(hist.errors())[:4] == [math.sqrt(3.0), 1.0, 0.0, 1.0]
        assert (hist.sum(), hist.entries) == (5.0, 5.0)


def crafted_histogram(classname: str, bins: list[float], *shape: int) -> Histogram:
    """A histogram of any shape at all, without the file that would hold one."""
    axes = {
        f"f{letter}axis": {
            "TNamed": {"fName": f"{letter.lower()}axis", "fTitle": ""},
            "fNbins": count,
            "fXmin": 0.0,
            "fXmax": float(count),
            "fXbins": array.array("d"),
        }
        for letter, count in zip("XYZ", shape, strict=False)
    }
    core = {
        "TNamed": {"fName": "h", "fTitle": ""},
        "fNcells": len(bins),
        "fEntries": 0.0,
        "fSumw2": [],
        **axes,
    }
    return Histogram(classname, {"TH1": core, "TArrayD": array.array("d", bins)})


def test_a_histogram_of_three_dimensions_nests_its_rows_once_more():
    hist = crafted_histogram("TH3D", [float(cell) for cell in range(3 * 3 * 4)], 1, 1, 2)
    assert hist.shape == (1, 1, 2)
    assert [[list(row) for row in plane] for plane in hist.values()] == [[[13.0, 22.0]]]
    assert hist.sum() == 35.0
    assert hist.values(flow=True)[0][0][0] == 0.0
    assert repr(hist) == "<TH3D 'h' of 1 x 1 x 2 bins, 0 entries>"


def test_a_histogram_without_its_bins_or_its_axes_is_not_one():
    with pytest.raises(FormatError, match="without its bins or its axes"):
        Histogram("TH1D", {"TArrayD": array.array("d", [1.0])})  # no axes to lie on
    with pytest.raises(FormatError, match="without its bins or its axes"):
        # The drawing attributes are searched through and are not it either.
        Histogram("TH1D", {"TAttLine": {"fLineColor": 1}, "TH1": {"fNcells": 1}})
    with pytest.raises(FormatError, match="holds only 3 values"):
        crafted_histogram("TH1D", [1.0, 2.0, 3.0], 3)


def test_a_graph_is_its_points_and_the_bars_round_them():
    with opened("graphs") as root:
        _assert_plain_graph(root["tg"])
        _assert_graph_errors(root["tge"], root["tgae"])


def _assert_plain_graph(plain):
    assert repr(plain) == "<TGraph 'tg' of 4 points>"
    assert (plain.name, plain.title) == ("tg", "graph without errors")
    assert (len(plain), plain[0], plain[-1]) == (4, (1.0, 2.0), (4.0, 8.0))
    assert plain.points() == [(1.0, 2.0), (2.0, 4.0), (3.0, 6.0), (4.0, 8.0)]
    assert list(plain.x) == [1.0, 2.0, 3.0, 4.0]
    assert (plain.xerr, plain.yerr) == (None, None)


def _assert_graph_errors(even, uneven):
    # The same bar both sides of the point, written once.
    assert even.yerr[0].tolist() == even.yerr[1].tolist()
    assert [round(bar, 4) for bar in even.yerr[0]] == [0.2, 0.4, 0.6, 0.8]
    assert even.members["TGraph"]["fNpoints"] == 4
    below, above = uneven.yerr
    assert [round(bar, 4) for bar in below] == [0.3, 0.6, 0.9, 1.2]
    assert [round(bar, 4) for bar in above] == [0.4, 0.8, 1.2, 1.6]
    assert [round(bar, 4) for bar in uneven.xerr[1]] == [0.2, 0.4, 0.6, 0.8]


def test_a_graph_without_its_points_is_not_one():
    with pytest.raises(FormatError, match="without its points"):
        Graph("TGraph", {"fNpoints": 2, "fX": array.array("d", [1.0, 2.0])})
    with pytest.raises(FormatError, match="without its points"):
        # The drawing attributes are searched through and are not it either.
        Graph("TGraph", {"TAttLine": {"fLineColor": 1}})
    short = {"fNpoints": 4, "fX": array.array("d", [1.0, 2.0]), "fY": array.array("d", [1.0, 2.0])}
    with pytest.raises(FormatError, match="of 4 points holds only 2"):
        Graph("TGraph", short)


def test_a_graph_with_only_one_side_of_its_bars_written_has_neither():
    """Half a pair is not a bar: what the other side would be is not knowable."""
    points = {
        "TNamed": {"fName": "g", "fTitle": ""},
        "fNpoints": 1,
        "fX": array.array("d", [1.0]),
        "fY": array.array("d", [2.0]),
    }
    graph = Graph("TGraphAsymmErrors", {"TGraph": points, "fEYlow": array.array("d", [0.5])})
    assert graph.yerr is None
    assert graph.xerr is None


def clones_bytes(
    *, version: int = 4, bits: int = 0, held: str = "Thing;1", slots: tuple[int, ...] = (1, 0)
) -> bytes:
    """A ``TClonesArray`` of a class whose objects are one byte each."""
    body = struct.pack(">HII", 1, 0, bits) if version > 2 else b""
    body += tstring("arr") if version > 1 else b""
    body += tstring(held) + struct.pack(">ii", len(slots), 0)
    for filled in slots:
        body += bytes([filled]) + (b"\x2a" if filled else b"")
    return record(version, body)


def test_an_array_of_one_class_names_that_class_once_at_the_front():
    with opened("tclonesarray-no-streamerbypass") as root:
        held = root["clones"]
        assert [one["fString"] for one in held] == ["Elem-0", "elem-1", "Elem-20"]

    #: A slot that was never filled is a byte saying so and nothing else.
    one = {"Thing": lambda buf: buf.u8()}
    assert Buffer(clones_bytes()).clones(one) == [42, None]
    assert Buffer(clones_bytes(version=1)).clones(one) == [42, None]


def test_an_array_of_numbers_standing_on_its_own_is_read_as_numbers():
    """A ``TArrayD`` key is a count and that many values, with no record round it."""
    payload = struct.pack(">i", 2) + struct.pack(">dd", 1.5, 2.5)
    assert keyed(payload, "TArrayD", {})["thing"].tolist() == [1.5, 2.5]


def test_an_array_of_one_class_written_field_by_field_reads_the_same_either_way():
    """The twin files hold the same three objects, one written each way."""
    with opened("tclonesarray-no-streamerbypass") as plain:
        with opened("tclonesarray-with-streamerbypass") as bypass:
            assert bypass["clones"] == plain["clones"]


def bypass_bytes(*, count: int = 2, tail: bytes = b"") -> bytes:
    """A ``TClonesArray`` whose objects were written field by field."""
    body = struct.pack(">HII", 1, 0, 1 << 12) + tstring("arr")
    body += tstring("Thing;1") + struct.pack(">ii", count, 0) + tail
    return record(4, body)


def test_an_array_written_field_by_field_reads_every_first_field_then_every_second():
    steps = [("a", lambda buf, row: buf.u8()), ("b", lambda buf, row: buf.u8())]
    held = Buffer(bypass_bytes(tail=bytes([1, 2, 3, 4]))).clones({}, lambda name: steps)
    assert held == [{"a": 1, "b": 3}, {"a": 2, "b": 4}]


def test_an_array_written_field_by_field_of_an_undescribed_class_is_refused():
    with pytest.raises(UnsupportedFeatureError, match="field by field, and this file"):
        Buffer(bypass_bytes()).clones({})
    with pytest.raises(UnsupportedFeatureError, match="describe Thing well enough"):
        Buffer(bypass_bytes()).clones({}, lambda name: None)


def test_an_array_written_field_by_field_that_ends_elsewhere_is_not_trusted():
    steps = [("a", lambda buf, row: buf.u8())]
    with pytest.raises(FormatError, match="cannot be trusted"):
        Buffer(bypass_bytes(tail=bytes([1, 2, 3]))).clones({}, lambda name: steps)


def test_an_array_of_a_class_this_file_does_not_describe_is_refused_by_name():
    with pytest.raises(UnsupportedFeatureError, match="holds Mystery, which this file"):
        Buffer(clones_bytes(held="Mystery;2")).clones({})


def test_an_object_pointed_at_rather_than_held_is_read_where_it_points():
    """A member that may be null carries the class it points at, or nothing."""
    with opened("streamers") as root:
        event = root["evt"]
        assert event["P3Ptr"] == {"Px": 0, "Py": 0.0, "Pz": 1}
        assert event["ObjStrPtr"]["fString"] == "obj-ptr-000"
        assert [point["Px"] for point in event["ArrayP3s"]] == list(range(10))
        assert [held["fString"] for held in event["ArrayObjStr"]][:2] == ["obj-000", "obj-001"]
        assert event["StdStr"] == "std-000"


def test_an_array_of_objects_that_streams_itself_is_read_by_its_own_kind():
    """A ``TObjArray`` member is written the way the array itself says, not the class."""
    with opened("tconfidence-level") as root:
        source = root["dsrc"]
        assert source["fSignal"] == []
        assert list(source) == [
            "TObject",
            "fSignal",
            "fBackground",
            "fCandidates",
            "fErrorOnSignal",
            "fErrorOnBackground",
            "fIds",
            "fDummyTA",
            "fDummyIds",
        ]


def test_a_class_the_file_describes_as_having_no_members_reads_as_nothing():
    """``TLimit`` computes and keeps nothing; the file says so, and so does this."""
    with opened("tconfidence-level") as root:
        assert root["limit"] == {}


def test_a_container_of_pairs_is_a_list_of_tuples():
    """gen-tconflvl.go set bins 1 and 2 of ``fBeta_bin_params`` and left the rest."""
    with opened("tconfidence-level") as root:
        eff = root["eff"].members
        params = eff["fBeta_bin_params"]
        assert len(params) == 22  # twenty bins and the flow either side
        assert params[:3] == [(1.0, 1.0), (1.0, 2.0), (2.0, 3.0)]
        assert set(params[3:]) == {(1.0, 1.0)}
        assert eff["fPassedHistogram"].name == "eff_passed"  # a histogram anywhere is one


def test_a_container_of_objects_is_read_one_object_after_another():
    """``fFunctions`` is a ``vector<TF1*>``: a count, then each object named."""
    with opened("tformula") as root:
        summed = root["fnorm"]
        assert [held.name for held in summed["fFunctions"]] == ["func1", "func2"]
        assert list(summed["fCoeffs"]) == [10.0, 20.0]
        assert summed["fParNames"] == ["Coeff0", "Coeff1", "p01", "p11", "p02", "p12"]


def test_a_map_inside_an_object_is_read_pair_by_pair():
    """A ``TFormula`` keeps its parameter names in a map written a key then a value at a time."""
    with opened("tformula") as root:
        members = root["func1"].members
        assert members["fFormula"]["fParams"] == {"p0": 0, "p1": 1}
        assert members["fFormula"]["fFormula"] == "[p0]+[p1]*x"
        assert members["fComposition"] is None  # a null pointer is nothing at all
        assert list(members["fParErrors"]) == [0.0, 0.0]


def test_a_container_written_field_by_field_is_read_a_field_at_a_time():
    """Every value gen-tgme.go wrote with C++ ROOT, including the member-wise ones."""
    with opened("tgme") as root:
        gme = root["gme"]
        assert list(gme) == [(0.0, 0.0), (1.0, 2.0), (2.0, 4.0), (3.0, 1.0), (4.0, 3.0)]
        low, high = gme.xerr
        assert list(low) == [0.3] * 5 == list(high)
        stat, syst = gme.layers
        assert [list(side) for side in stat] == [[1, 0.5, 1, 0.5, 1], [0.5, 1, 0.5, 1, 2]]
        assert [list(side) for side in syst] == [
            [0.5, 0.4, 0.8, 0.3, 1.2],
            [0.6, 0.7, 0.6, 0.4, 0.8],
        ]
        #: ``fAttLine`` is a ``vector<TAttLine>``, written all colors then all styles.
        assert [line["fLineColor"] for line in gme.members["fAttLine"]] == [632, 600]


def test_a_graph_of_layered_errors_will_not_pick_a_layer_for_you():
    with opened("tgme") as root:
        gme = root["gme"]
        with pytest.raises(UnsupportedFeatureError, match="2 layers"):
            assert gme.yerr


def test_the_layers_of_an_ordinary_graph_are_its_bars_or_nothing():
    with opened("graphs") as root:
        assert root["tg"].layers == ()
        tge = root["tge"]
        assert plain(tge.layers) == (plain(tge.yerr),)


def test_a_key_of_a_class_holding_what_cannot_be_walked_is_refused_by_member():
    classes = {"Widget": {"w": Member("w", "", 999, "Mystery", 1, "")}}
    with pytest.raises(UnsupportedFeatureError, match="it holds 'w'"):
        keyed(record(1), "Widget", classes)["thing"]


def test_a_container_of_a_described_class_reads_field_by_field_too():
    """The class version leads, and one written without a version leaves a checksum."""
    columns = [("a", _each_row("a", lambda buf, row: buf.u8())),
               ("b", _each_row("b", lambda buf, row: buf.u8()))]  # fmt: skip
    read = _objects(lambda buf: {}, columns)
    versioned = struct.pack(">hi", 2, 2) + bytes([1, 2, 3, 4])
    summed = struct.pack(">hIi", 0, 0xD00DAD, 2) + bytes([1, 2, 3, 4])
    for body in (versioned, summed):
        rows = read(Buffer(record(MEMBER_WISE | 1, body)))
        assert rows == [{"a": 1, "b": 3}, {"a": 2, "b": 4}]


def test_a_container_read_field_by_field_that_ends_elsewhere_is_not_trusted():
    columns = [("a", _each_row("a", lambda buf, row: buf.u8()))]
    body = struct.pack(">hi", 2, 2) + bytes([1, 2, 3])
    with pytest.raises(FormatError, match="cannot be trusted"):
        _objects(lambda buf: {}, columns)(Buffer(record(MEMBER_WISE | 1, body)))


class Describing:
    """A source that describes only the classes it is given."""

    def __init__(self, classes: dict[str, dict[str, Member]]) -> None:
        self.classes = classes

    def streamers(self) -> dict[str, dict[str, Member]]:
        return self.classes


def test_the_columns_of_a_class_this_reader_cannot_walk_are_none():
    """A class that streams itself, one whose base does, and one the file does not describe."""
    source = Describing({"Listed": {"TList": Member("TList", "", 0, "BASE", 0)}})
    assert _columns("TList", source, ()) is None
    assert _columns("Listed", source, ()) is None
    assert _columns("Mystery", source, ()) is None


def test_a_column_of_containers_of_an_unwalkable_class_is_refused():
    column = _container_column("items", "TList", Describing({}), ())
    with pytest.raises(UnsupportedFeatureError, match="inside a container written field by field"):
        column(Buffer(b""), [{}])


def test_a_column_of_maps_or_containers_that_ends_elsewhere_is_not_trusted():
    """One object's empty map or container, and four bytes the record says are there too."""
    body = struct.pack(">hIi", 0, 0xD00DAD, 0) + bytes(4)
    column = _map_column("m", parse("map<string,double>"))
    with pytest.raises(FormatError, match="the maps of 1 objects written field by field"):
        column(Buffer(record(MEMBER_WISE | 10, body)), [{}])
    source = Describing({"Thing": {"x": Member("x", "", 3, "int", 0)}})
    column = _container_column("c", "Thing", source, ())
    with pytest.raises(FormatError, match="the containers of Thing of 1 objects"):
        column(Buffer(record(MEMBER_WISE | 10, body)), [{}])


def test_a_container_of_pointers_written_field_by_field_is_refused():
    with pytest.raises(UnsupportedFeatureError, match="container of pointers"):
        _objects(lambda buf: {})(Buffer(record(MEMBER_WISE | 1)))


def test_a_container_of_pairs_is_read_in_columns_or_pair_by_pair():
    """A ``//||`` member's pairs are records of their own: no version, a checksum, its parts."""
    read = _sequence(parse("pair<char,char>"))
    pairs = struct.pack(">hI", 1, 2) + bytes([1, 2, 3, 4])
    assert read(Buffer(record(MEMBER_WISE | 9, pairs))) == [(1, 3), (2, 4)]
    each = [record(0, struct.pack(">I", 0x69032978) + bytes(pair)) for pair in ((1, 3), (2, 4))]
    body = struct.pack(">I", 2) + b"".join(each)
    assert read(Buffer(record(9, body))) == [(1, 3), (2, 4)]
    for written in (record(9, body + b"5"), record(MEMBER_WISE | 9, pairs + b"5")):
        with pytest.raises(FormatError, match="cannot be trusted"):
            read(Buffer(written))


def test_a_graph_or_histogram_inside_another_object_is_still_one():
    """A ``TMultiGraph`` is the graphs it holds, and each of them comes back dressed."""
    with opened("tgme") as root:
        multi = root["mg"]
        assert [one.classname for one in multi] == ["TGraph", "TGraphErrors", "TGraphAsymmErrors"]
        assert len(multi[0]) == 5
        assert multi.members["fHistogram"].classname == "TH1F"  # the frame its fit drew


def test_a_class_the_file_says_nothing_about_is_stepped_over_inside_a_list():
    """A list holds whatever it holds, and one class of it being a mystery is not fatal."""
    described = _Described(source_over(b""), ())
    assert described.get("Nothing") is None
    assert described.get("Nothing") is None  # asked once, remembered after that


def test_a_list_older_than_any_that_names_itself_is_refused():
    with pytest.raises(FormatError, match="version 3 is older"):
        Buffer(record(3)).tlist({})


def test_a_container_of_a_container_of_objects_is_not_a_shape_this_reads():
    assert _class_held("vector<TArrayD>") == ("TArrayD", False)
    assert _class_held("std::vector<TF1*>") == ("TF1", True)
    assert _class_held("vector<vector<TArrayD> >") is None
    assert _class_held("vector<>") is None
    assert _class_held("map<int,TArrayD>") is None
    assert _class_held("TArrayD") is None


def test_the_only_tree_in_a_file_opens_without_being_named():
    with opened("simple") as root:
        assert isinstance(root.tree(), TTree)
        assert root.tree("tree").name == "tree"


def test_an_older_cycle_is_still_reachable_by_name():
    with opened("simple") as root:
        keys = root._keys
        newer = Key(Buffer(key_bytes("TTree", "tree")))
        newer.cycle = 2
        root._keys = [newer, keys[0]]
        assert root._key("tree").cycle == 2
        assert root._key("tree;1").cycle == 1
        assert root.keys() == ["tree"]
        with pytest.raises(KeyError):
            root._key("tree;9")


def test_a_file_written_with_64_bit_seeks_reads_the_same_way(tmp_path):
    path = tmp_path / "wide.root"
    path.write_bytes(wide_file())
    with open_root(str(path)) as root:
        assert root.version == 4
        assert root.keys() == ["h"]
        assert root.classnames() == {"h": "TH1F"}


def test_a_directory_with_no_key_list_is_refused():
    with pytest.raises(FormatError, match="no key list"):
        _directory_record(source_over(wide_file(seek_keys_broken=True)[132:]), 0)


def test_a_directory_never_written_to_is_one_with_no_keys(monkeypatch):
    never = struct.pack(">HIIiiiii", 5, 0, 0, 0, 32, 100, 0, 0).ljust(42, b"\0")
    assert _directory_record(source_over(never), 0, empty=True) == {}
    with pytest.raises(FormatError, match="no key list"):
        _directory_record(source_over(never), 0)
    with open_root(str(DATA / "dirs-6.14.00.root")) as f:
        monkeypatch.setattr("xrdroot.file._directory_record", lambda *args, **kwargs: {})
        assert f._subdirectory(f.key("dir1")).keys() == []


# -- trees, branches and leaves -------------------------------------------


def test_a_flat_tree_reads_every_column_ROOT_can_write(flat):
    assert len(flat) == 100
    assert flat.typenames()["UInt64"] == "uint64"
    assert flat["Int32"].array(0, 4).tolist() == [0, 1, 2, 3]
    assert flat["Float64"].array(0, 2).tolist() == [0.0, 1.0]
    assert flat["Str"].array(0, 2) == ["evt-000", "evt-001"]
    assert flat["ArrayInt32"].length == 10
    assert flat["ArrayInt32"].array(1, 2).tolist() == [[1] * 10]


def test_a_variable_length_column_keeps_its_rows(flat):
    jets = flat["SliceInt32"].array(0, 4)
    assert isinstance(jets, Jagged)
    assert jets.tolist() == [[], [1], [2, 2], [3, 3, 3]]
    assert jets.lengths().tolist() == [0, 1, 2, 3]
    assert flat["SliceInt32"].is_jagged
    assert not flat["Int32"].is_jagged


def test_a_tree_describes_itself_before_anything_is_read(simple):
    _assert_tree_description(simple)
    _assert_branch_description(simple["two"])
    with pytest.raises(KeyError, match="there is one, two, three"):
        simple["four"]


def _assert_tree_description(simple):
    assert repr(simple) == "<TTree 'tree' with 3 branches and 4 entries>"
    assert simple.keys() == ["one", "two", "three"]
    assert simple.readable() == ["one", "two", "three"]
    assert list(simple) == simple.keys()
    assert "one" in simple and "four" not in simple
    assert simple.show().splitlines()[0].startswith("one")


def _assert_branch_description(branch):
    assert repr(branch) == "<Branch 'two' of float32>"
    assert branch.title == "two"
    assert len(branch) == 4
    assert branch.num_baskets == 1


def test_a_tree_reads_several_columns_over_the_same_entries(simple):
    assert simple.arrays(["one"], 1, 3)["one"].tolist() == [2, 3]
    assert simple.arrays()["three"] == ["uno", "dos", "tres", "quatro"]


def test_negative_entry_numbers_count_from_the_end(simple):
    assert simple["one"].array(-2).tolist() == [3, 4]
    assert simple["one"].array(0, -2).tolist() == [1, 2]
    assert simple["one"].array(-99, 99).tolist() == [1, 2, 3, 4]


def test_iterating_gives_batches_and_refuses_a_step_of_nothing(simple):
    batches = list(simple.iterate(["one"], step=3))
    assert [b["one"].tolist() for b in batches] == [[1, 2, 3], [4]]
    assert plain(list(simple.iterate(["one"], step=3, entry_start=1, entry_stop=99))) == [
        {"one": [2, 3, 4]}
    ]
    with pytest.raises(ValueError, match="at least one entry"):
        list(simple.iterate(step=0))


def test_iterating_counts_negative_ends_from_the_last_entry_as_array_does(simple):
    batches = list(simple.iterate(["one"], step=1, entry_start=-2))
    assert [b["one"].tolist() for b in batches] == [[3], [4]]
    batches = list(simple.iterate(["one"], step=5, entry_start=-99, entry_stop=-1))
    assert [b["one"].tolist() for b in batches] == [[1, 2, 3]]


def test_a_column_spanning_two_baskets_is_read_from_both():
    with opened("pod-advanced") as root:
        branch = root["orange"]["orange.Evtake_iwant"]
        assert branch.num_baskets == 2
        assert branch.record.basket_entry == [0, 77, 100]
        assert branch.array(75, 80).tolist() == [75, 76, 77, 78, 79]
        assert branch.array(0, 5).tolist() == [0, 1, 2, 3, 4]  # the second basket is not read
        assert len(branch.array()) == 100


def test_the_last_basket_read_is_kept_for_the_next_call():
    with opened("pod-advanced") as root:
        branch = root["orange"]["orange.Evtake_iwant"]
        first = branch.basket(0)
        assert branch.basket(0) is first
        assert branch.basket(1) is not first
        assert branch.basket(0) is not first


def test_a_branch_holding_several_leaves_is_named_once_per_leaf():
    with opened("padding") as root:
        tree = root["tree"]
        assert tree.keys()[:3] == ["pad.x1", "pad.x2", "pad.x3"]
        assert tree["pad.x2"].array(0, 2).tolist() == [548655054794, 72058142692982730]
        assert tree["nop.x2"].array(0, 2).tolist() == [0, 1]


def test_an_ntuple_is_a_tree_with_something_after_it():
    with opened("tntuple") as root:
        tree = root["ntup"]
        assert tree.keys() == ["x", "y"]
        assert len(tree["x"].array()) == 10


def test_a_column_this_reader_cannot_decode_is_named_with_the_reason():
    record, leaf = BranchRecord(), LeafRecord("TLeafObject")
    record.name = leaf.name = "obj"
    branch = Branch("obj", record, leaf, Refused("a shape no file has written"), None)
    assert branch.typename is None
    with pytest.raises(UnsupportedFeatureError, match="unreadable lists every column"):
        branch.array()


def test_a_vector_member_of_a_split_object_is_read_as_rows():
    with opened("embedded-std-vector") as root:
        tree = root["modules"]
        assert tree.unreadable == {}
        assert tree.typenames() == {"hits_n": "int32", "hits_time_mc": "float32"}
        assert tree["hits_time_mc"].is_jagged
        assert tree["hits_time_mc"].array(0, 2).lengths().tolist() == [10, 11]
        assert " variable" in tree.show()


def test_a_split_object_shows_every_sub_branch_and_reads_the_maps():
    with opened("std-map-split1") as root:
        tree = root["tree"]
        assert len(tree.keys()) == 6
        assert tree.unreadable == {}
        assert tree.groups() == ["evt"]  # the object the five maps were split out of
        # What go-hep reads out of entry 1 of this same file, map for map.
        assert tree["mi32"].array(1, 2) == [{0: 0}]
        assert tree["msi32"].array(1, 2) == [{"key-000": 0}]
        assert tree["mss"].array(1, 2) == [{"key-000": "val-000"}]
        assert tree["msvs"].array(1, 2) == [{"key-000": ["val-000", "val-001", "val-002"]}]
        assert plain(tree["msvi32"].array(1, 2)) == [{"key-000": [1, 0, 3, 0]}]


def test_a_double32_leaf_is_unpacked_by_the_recipe_in_its_title():
    with opened("leaves") as root:
        tree = root["tree"]
        assert tree.unreadable == {}
        assert tree["D16"].typename == tree["D32"].typename == "float64"
        assert list(tree["D16"].array()) == [float(n) for n in range(10)]
        assert list(tree["D32"].array()) == [float(n) for n in range(10)]
        assert tree["ArrD16"].array(3, 4).tolist() == [[3.0] * 10]
        assert tree["SliD32"].array(4, 5).tolist() == [[4.0] * 4]
        assert tree["U8"].typename == "uint8"
        assert tree["G64"].typename == "int64"
        assert tree["ArrU32"].array(0, 1).tolist() == [[0] * 10]


def test_a_leaf_class_nobody_has_heard_of_says_that_plainly():
    assert "not a kind of leaf" in LeafRecord("TLeafQuantum").reason
    assert LeafRecord("TLeafQuantum").typename is None
    assert repr(LeafRecord("TLeafI")) == "<LeafRecord '' of class TLeafI>"


def test_a_variable_leaf_sharing_a_branch_with_others_is_refused():
    record = BranchRecord()
    record.name = "shared"
    first, second = LeafRecord("TLeafI"), LeafRecord("TLeafI")
    first.count = second
    record.leaves = [first, second]
    branch = Branch("shared.a", record, first, build(record, first, None), source_over(b""))
    assert repr(record) == "<BranchRecord 'shared' with 0 baskets>"
    with pytest.raises(UnsupportedFeatureError, match="sharing a branch with 1 others"):
        branch.array()


def test_a_branch_record_walks_the_branches_beneath_it():
    with opened("std-map-split1") as root:
        tree = root["tree"]
        top = tree["evt"].record
        assert len(list(top.walk())) >= 1


def test_a_tree_and_branch_from_2007_are_read_with_the_fields_of_their_day():
    tree = read_tree(Buffer(oldest_tree_bytes()), source_over(b""), "t")
    assert (tree.name, tree.title, len(tree)) == ("t", "an old tree", 7)
    assert tree.branches == {}
    branch = read_branch(Buffer(oldest_branch_bytes()))
    assert (branch.name, branch.entries, branch.first_entry) == ("b", 5, 0)
    assert branch.basket_seek == []


def test_a_tree_written_by_ROOT_4_reads_the_values_it_was_given():
    """`g4-like.root` is Geant4-shaped output written by ROOT 4 in 2005.

    Its tree was never flushed, so every basket it has is inside the branch
    record rather than out in the file, and the seek table is all zeroes. The
    values are the ones go-hep's own test of this file expects: the entry
    number and up to that many doubles counting on from it.
    """
    with opened("g4-like") as handle:
        tree = handle["mytree"]
        assert (len(tree), tree.unreadable) == (5, {})
        assert tree.typenames() == {"i32": "int32", "f64": "float64", "slif64": "float64"}
        assert tree["i32"].array().tolist() == [1, 2, 3, 4, 5]
        assert tree["f64"].array().tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]
        assert tree["slif64"].array().tolist() == [
            [],
            [1.0],
            [2.0, 3.0],
            [3.0, 4.0, 5.0],
            [4.0, 5.0, 6.0, 7.0],
        ]
        assert tree["slif64"].array(3, 4).tolist() == [[3.0, 4.0, 5.0]]


def test_a_tree_and_branch_from_ROOT_4_are_read_with_the_narrower_counters():
    tree = read_tree(Buffer(root4_tree_bytes()), source_over(b""), "t")
    assert (tree.name, tree.title, len(tree)) == ("t", "a ROOT 4 tree", 7)
    for version in (6, 7, 8, 9):
        branch = read_branch(Buffer(root4_branch_bytes(version)))
        assert (branch.name, branch.entries, branch.first_entry) == ("b", 5, 0)
        assert (branch.basket_bytes, branch.basket_entry, branch.basket_seek) == (
            [40],
            [0, 5],
            [128],
        )
    assert read_branch(Buffer(root4_branch_bytes(wide=True))).basket_seek == [128]


def test_a_tree_between_ROOT_3_and_5_is_read_by_the_members_its_file_describes():
    """ROOT reads these versions by its streamer information, so this does too."""
    tree = read_tree(Buffer(described_tree_bytes()), described_source(**ROOT4_TREE_MEMBERS), "t")
    assert (tree.name, tree.title, len(tree)) == ("t", "a described tree", 9)


def test_a_described_tree_without_its_description_is_refused_by_version():
    with pytest.raises(UnsupportedFeatureError, match="TTree version 11, whose fields changed"):
        read_tree(Buffer(described_tree_bytes()), None, "t")
    with pytest.raises(UnsupportedFeatureError, match="TTree version 9, whose fields changed"):
        read_tree(Buffer(described_tree_bytes(9)), described_source(), "t")


def test_a_described_tree_with_a_member_that_is_no_number_is_refused_by_name():
    members = {**ROOT4_TREE_MEMBERS, "fEstimate": (65, "TString")}
    with pytest.raises(UnsupportedFeatureError, match="member fEstimate of type TString"):
        read_tree(Buffer(described_tree_bytes()), described_source(**members), "t")


def unversioned(version: int, body: bytes = b"") -> bytes:
    """A record ROOT 2 wrote with a version and no byte count in front of it."""
    return struct.pack(">H", version) + body


def root2_branch_bytes() -> bytes:
    """A ``TBranch`` of version 5, the layout ROOT 2 wrote, with one basket out in the file."""
    body = unversioned(1, struct.pack(">HII", 1, 0, 0) + tstring("b") + tstring("b/I"))
    body += struct.pack(">iiiiii", 1, 8000, 0, 3, 1, 5)  # through max baskets, written, next
    body += struct.pack(">dddi", 5, 0, 0, 0)  # entries, bytes both ways, offset in the parent
    empty = unversioned(2, tstring("") + struct.pack(">iii", 1, 0, 0))  # one null slot
    body += empty * 3
    body += struct.pack(">iii", 2, 0, 5)  # the first entry of each basket, counted
    body += struct.pack(">iii", 2, 40, 0)  # the size of each, counted
    body += struct.pack(">iiii", 3, 128, 0, 0)  # a count ROOT ignores, then a seek per slot
    return record(5, body + tstring(""))


def root2_tree_bytes(classname: str = "TTree") -> bytes:
    """A ``TTree`` of version 4, from before streamer information, holding that branch."""
    body = unversioned(1, struct.pack(">HII", 1, 0, 0) + tstring("t") + tstring("a ROOT 2 tree"))
    body += unversioned(1, bytes(6)) + unversioned(1, bytes(4)) + unversioned(1, bytes(8))
    body += struct.pack(">iiidddii", 25, 0, 0, 5, 0, 0, 0, 0)
    inner = root2_branch_bytes()
    branch = struct.pack(">II", BYTE_COUNT_MASK | (4 + 8 + len(inner)), NEW_CLASS_TAG)
    branch += b"TBranch\x00" + inner
    body += unversioned(2, tstring("") + struct.pack(">ii", 1, 0)) + branch
    tree = record(4, body)
    return record(1) + tree if classname != "TTree" else tree


def test_a_tree_ROOT_2_wrote_is_read_the_way_ROOT_still_reads_one():
    raw = root2_tree_bytes()
    buf = Buffer(raw)
    tree = read_tree(buf, source_over(b""), "t")
    assert (tree.title, len(tree), buf.pos) == ("a ROOT 2 tree", 5, len(raw))
    branch = read_branch(Buffer(root2_branch_bytes()))
    assert (branch.name, branch.title, branch.entries) == ("b", "b/I", 5)
    assert (branch.basket_entry, branch.basket_bytes, branch.basket_seek) == ([0, 5], [40], [128])
    ntuple = read_tree(Buffer(root2_tree_bytes("TNtuple")), source_over(b""), "t", "TNtuple")
    assert len(ntuple) == 5


def test_an_array_ROOT_1_wrote_has_no_name_to_read():
    buf = Buffer(unversioned(1, struct.pack(">iii", 1, 0, 0)))
    assert buf.objarray({}) == [None]


def test_a_branch_from_before_this_reader_is_refused_by_version():
    with pytest.raises(UnsupportedFeatureError, match="TBranch of version 4"):
        read_branch(Buffer(record(4)))


def test_a_basket_that_writes_its_size_negative_carries_feature_bits():
    raw = basket_bytes(b"0123456789", nevsize=2, nevbuf=5, last=0)
    basket = Basket.keyed(source_over(raw), 0, len(raw), False)
    assert basket.nevsize == 2
    assert basket.nevbuf == 5
    assert basket.data == b"0123456789"
    assert basket.start_of(3, 0) == 6


def test_a_basket_written_into_its_branch_holds_its_entries_where_it_stands():
    """The flag in front of one says which of its parts were written down.

    A tree small enough never to have flushed is the only place these turn
    up, and then the values are in the branch record itself rather than at a
    seek point of their own.
    """
    places = (BASKET_KEYLEN, BASKET_KEYLEN + 2)
    plain = Basket.inline(Buffer(inline_basket_bytes(b"0123", flag=11, offsets=places)))
    assert plain.data == b"0123"
    # the places, in the order the file wrote them, and as wide as it wrote them
    assert (plain.offsets.tolist(), plain.offsets.dtype.name) == (list(places), "int32")
    assert (plain.start_of(1, 0), plain.end_of(1)) == (2, 4)

    dropped = Basket.inline(Buffer(inline_basket_bytes(b"0123", flag=91, nevsize=-2)))
    assert (dropped.offsets.tolist(), dropped.nevsize, dropped.start_of(1, 0)) == ([], 2, 2)
    empty = Basket.inline(Buffer(inline_basket_bytes(b"0123", flag=11, nevbuf=0)))
    assert (empty.offsets.tolist(), empty.data) == ([], b"0123")
    oldest = Basket.inline(Buffer(inline_basket_bytes(b"0123", flag=1, offsets=places, version=1)))
    assert oldest.data == b"0123"


def test_a_basket_whose_offsets_carry_a_displacement_keeps_them_as_the_file_wrote_them():
    """A flag from 20 to 40 writes each place with its top byte a displacement, not a place.

    The place is then the low three bytes, and a flag past 40 keeps the table as it stands
    because the displacements that follow are a tree of objects rather than these entries.
    """
    high = tuple(0x7F000000 | at for at in (BASKET_KEYLEN, BASKET_KEYLEN + 2))
    displaced = Basket.inline(
        Buffer(inline_basket_bytes(b"0123", flag=51, offsets=high, displaced=True))
    )
    assert displaced.offsets.tolist() == list(high)
    shortened = Basket.inline(Buffer(inline_basket_bytes(b"0123", flag=31, offsets=high)))
    assert shortened.offsets.tolist() == without_displacements(high)


def test_a_basket_that_kept_no_bytes_leaves_the_branch_to_read_them():
    assert Basket.inline(Buffer(inline_basket_bytes(b"", flag=2))) is None


def test_a_read_ahead_stops_where_one_request_would_pass_the_limit():
    """A branch's baskets are spread over the file: a run takes the ones within ``span``."""
    seeks, sizes = [0, 100, 200, 900, 1200], [50, 50, 50, 50, 50]
    assert _ahead_run(seeks, sizes, 0, 5, 1024) == [0, 1, 2, 3]  # 1200 + 50 would pass 1024
    assert _ahead_run(seeks, sizes, 4, 5, 1024) == [4]
    assert _ahead_run(seeks, sizes, 0, 5, 0) == [0]


def test_a_read_ahead_stops_at_a_basket_written_before_the_bytes_taken():
    """A tree that flushed twice writes its baskets again, out of order."""
    seeks, sizes = [0, 400, 200, 700], [50, 50, 50, 50]
    assert _ahead_run(seeks, sizes, 0, 4, AHEAD) == [0, 1]


def test_a_read_ahead_stops_where_a_basket_kept_inside_its_branch_begins():
    """An inline basket has no seek point, so it is not brought with a run."""
    assert _ahead_run([0, 100], [50, 50], 0, 3, AHEAD) == [0, 1]


def test_only_a_file_over_a_network_is_read_ahead():
    """The read-ahead buys round trips, and a local file pays none."""
    assert _remote(source_over(b"", name="root://example.org//t.root")) == AHEAD
    assert _remote(source_over(b"", name="/scratch/t.root")) == 0


class Counted(Source):
    """A source that says how many reads a tree over it took, and of what size."""

    __slots__ = ("reads",)

    def __init__(self, handle: object, name: str) -> None:
        super().__init__(handle, name, owned=True)  # type: ignore[arg-type]
        self.reads: list[tuple[int, int]] = []

    def read(self, offset: int, size: int) -> bytes:
        self.reads.append((offset, size))
        return super().read(offset, size)


def _baskets_read(counted: Counted, tree: TTree, name: str) -> list[tuple[int, int]]:
    """Which of the reads were one basket exactly, rather than a run that brought several."""
    record = tree[name].record
    pairs = set(zip(record.basket_seek, record.basket_bytes, strict=True))
    return [read for read in counted.reads if read in pairs]


def test_a_tree_over_a_network_reads_its_baskets_a_megabyte_at_a_time(tmp_path):
    """One request per round trip is what a file over a network costs; a run is one request."""
    path = tmp_path / "many.root"
    values = np.arange(1000, dtype=np.float64)
    with xrdroot.create(path) as f:
        tree = f.tree("t", {"x": np.float64}, basket_size=512)
        tree.extend({"x": values})
    with open_root(path) as f:
        baskets = f["t"]["x"].num_baskets
    assert baskets > 2

    with open(path, "rb") as handle:
        counted = Counted(handle, "root://example.org//many.root")
        with ROOTFile(counted) as remote:
            assert np.array_equal(remote["t"]["x"].array(), values)
            alone = _baskets_read(counted, remote["t"], "x")
    assert len(alone) < baskets and len(set(alone)) == len(alone)


def test_a_local_file_reads_its_baskets_one_at_a_time(tmp_path):
    """Nothing is read ahead of a local file: it costs no round trip, and holds no bytes."""
    path = tmp_path / "many.root"
    values = np.arange(1000, dtype=np.float64)
    with xrdroot.create(path) as f:
        tree = f.tree("t", {"x": np.float64}, basket_size=512)
        tree.extend({"x": values})
    with open(path, "rb") as handle:
        counted = Counted(handle, str(path))
        with ROOTFile(counted) as local:
            assert np.array_equal(local["t"]["x"].array(), values)
            baskets = local["t"]["x"].num_baskets
            alone = _baskets_read(counted, local["t"], "x")
    assert len(alone) == baskets


# -- jagged ---------------------------------------------------------------


def jagged(rows: list[list[float]]) -> Jagged:
    content = array.array("d", [value for row in rows for value in row])
    offsets = array.array("q", [0])
    for row in rows:
        offsets.append(offsets[-1] + len(row))
    return Jagged(content, offsets)


def test_jagged_rows_index_like_a_sequence():
    rows = jagged([[1.0, 2.0], [], [3.0]])
    assert len(rows) == 3
    assert rows[0].tolist() == [1.0, 2.0]
    assert rows[-1].tolist() == [3.0]
    assert [row.tolist() for row in rows[0:2]] == [[1.0, 2.0], []]
    assert rows.tolist() == [[1.0, 2.0], [], [3.0]]
    assert repr(rows) == "<Jagged 3 rows of 3 float64 values>"
    assert isinstance(rows[0:2], Jagged)
    with pytest.raises(IndexError, match="row out of range"):
        rows[7]


def test_jagged_rows_pad_to_a_rectangle():
    rows = jagged([[1.0, 2.0], [], [3.0]])
    values, width = rows.padded()
    assert width == 2
    assert values.tolist() == [1.0, 2.0, 0.0, 0.0, 3.0, 0.0]
    cut, width = rows.padded(1, fill=-1.0)
    assert (width, cut.tolist()) == (1, [1.0, -1.0, 3.0])


def test_padding_an_integer_column_keeps_it_an_integer_column():
    rows = Jagged(np.array([1], dtype=np.int32), [0, 1, 1])
    values, _width = rows.padded(fill=0.0)
    assert values.tolist() == [1, 0]
    assert values.dtype == np.int32


# -- over the network -----------------------------------------------------


def test_a_tree_reads_over_root_without_ever_being_downloaded(config):
    from xrdclient.testing import FakeServer

    data = (DATA / "small-flat-tree.root").read_bytes()
    with FakeServer(files={"/data/flat.root": data}) as server:
        with open_root(server.url.with_path("/data/flat.root"), config=config) as root:
            tree = root["tree"]
            assert tree.num_entries == 100
            assert tree["Int32"].array(90, 95).tolist() == [90, 91, 92, 93, 94]
            assert tree["SliceFloat64"].array(3, 4).tolist() == [[3.0, 3.0, 3.0]]


def test_a_directory_can_be_built_over_any_source():
    root = Directory(source_over(b""), [], "sub")
    assert list(root) == []
    assert root.get("anything") is None


def _one_record(name: str, body: bytes) -> bytes:
    """One object written where it stands, its class named and then its bytes."""
    whole = struct.pack(">I", BYTE_COUNT_MASK | (4 + len(body)))
    return whole + struct.pack(">I", NEW_CLASS_TAG) + name.encode() + b"\x00" + body


def test_a_record_read_by_class_keeps_the_name_the_stream_gave_it():
    read = Buffer(_one_record("Derived", b"\x07")).any({"Derived": lambda b: {"n": b.u8()}})
    assert (read, read.classname) == ({"n": 7}, "Derived")


def test_a_record_that_already_names_its_class_is_not_named_again():
    seen = Named({"n": 7}, "BaseABC")
    assert Buffer(_one_record("Derived", b"\x07")).any({"Derived": lambda b: seen}) is seen
