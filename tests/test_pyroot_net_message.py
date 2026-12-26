"""``TMessage``: ROOT's message framing, over the file writer's own bytes for an object.

The bytes a message holds are ROOT 6.40's own, measured against the oracle once and
kept in ``tests/data``: ``tmessage-th1f-6.40.msg`` is the message ROOT sends for a
``TH1F("h", "t", 10, 0, 1)`` filled with 0.25, and ``tmessage-string-zip-6.40.msg``
is the one it sends for the 2000-character string a ``SetCompressionLevel(1)``
compresses. Both are compared byte for byte below: what a message holds is what the
file writer writes, so this is a test of the writer's bit words and class versions as
much as of the framing round them.
"""

from __future__ import annotations

import struct

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.buffer import BYTE_COUNT_MASK, NEW_CLASS_TAG
from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.pycint.execute import run_source
from xrdroot.pyroot.core.net import (
    COMPRESSED_DEFAULT,
    TMessage,
    kMESS_ANY,
    kMESS_OBJECT,
    kMESS_OK,
    kMESS_STRING,
    kMESS_ZIP,
)


@pytest.fixture(autouse=True)
def _clean(tmp_path):
    yield from fresh(tmp_path)


def _th1f():
    """The histogram the oracle's own message holds: ``h``/``t``, ten bins, one fill of 0.25."""
    histogram = ROOT.TH1F("h", "t", 10, 0, 1)
    histogram.Fill(0.25)
    return histogram


def _oracle(name: str) -> bytes:
    """The bytes ROOT 6.40 sent for ``name``, which ``tests/data`` keeps."""
    import os

    here = os.path.join(os.path.dirname(__file__), "data", name)
    with open(here, "rb") as handle:
        return handle.read()


#: Where ROOT 6.40's message for the same ``TH1F`` used to differ from this kit's,
#: recorded when the writer still put an object's private bits (``kIsOnHeap``,
#: ``kNotDeleted``) in the stream and described ``TAttMarker`` as version 2. Both are
#: the writer's, not the message's, and both are now ROOT's own, so the message is the
#: file's bytes with a header and nothing else.
WRITER_DIFFERENCES: dict[int, tuple[int, int]] = {}


def test_a_histogram_sent_in_a_message_comes_back_as_the_histogram_it_was():
    """C1: the same bins, contents, name, title and class, over the wire's own bytes."""
    sent = TMessage(kMESS_OBJECT)
    sent.WriteObject(_th1f())
    received = TMessage._received(sent._wire()[4:])
    back = received.ReadObject(received.GetClass())
    expect(
        (back.ClassName(), "TH1F"),
        (back.GetName(), "h"),
        (back.GetTitle(), "t"),
        (list(back.values()), [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]),
        (back.GetBinContent(3), 1.0),
        (back.GetEntries(), 1.0),
        (back.GetNbinsX(), 10),
        (received.What(), kMESS_OBJECT),
    )


def test_a_message_holding_a_th1f_is_the_bytes_root_640_sends():
    """C2: what goes on the wire is ROOT's message for the same object, byte for byte."""
    sent = TMessage(kMESS_OBJECT)
    sent.WriteObject(_th1f())
    ours, theirs = sent._wire(), _oracle("tmessage-th1f-6.40.msg")
    expect(
        (len(ours), len(theirs)),
        # the length word, the kind, the object's byte count and the class's name
        (ours[:4], theirs[:4]),
        (ours[4:8], theirs[4:8]),
        (ours[8:12], theirs[8:12]),
        (ours[12:16], struct.pack(">I", NEW_CLASS_TAG)),
        (ours[16:21], b"TH1F\0"),
    )
    differing = {at: (ours[at], theirs[at]) for at in range(len(ours)) if ours[at] != theirs[at]}
    assert differing == WRITER_DIFFERENCES


def test_a_compressed_message_is_the_one_root_640_sends_too():
    """The compression path is ROOT's to the byte: its blocks are ``R__zip``'s."""
    sent = TMessage(kMESS_STRING)
    sent.WriteString("x" * 2000)
    sent.SetCompressionLevel(1)
    sent.Compress()
    expect(
        (sent.Length(), 2009),
        (sent.CompLength(), 51),
        (sent._wire(), _oracle("tmessage-string-zip-6.40.msg")),
    )
    back = TMessage._received(sent._wire()[4:])
    expect(
        (back.ReadString(), "x" * 2000),
        (back.What(), kMESS_STRING),
        (back.GetCompressionLevel(), 1),
    )


def test_a_message_given_a_level_says_so_in_its_zips_bit_and_its_own_length():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("y" * 1000)
    sent.SetCompressionLevel(1)
    sent.Compress()
    wire = sent._wire()
    (length, what, was) = struct.unpack_from(">III", wire)
    expect(
        (length, len(wire) - 4),
        (what, kMESS_STRING | kMESS_ZIP),
        (was, 8 + 1001),
        (wire[12:14], b"ZL"),  # the tag ROOT's zlib blocks carry
        (sent.What(), kMESS_STRING),  # the sender's own kind keeps no zip bit
    )


def test_a_message_of_no_more_than_256_bytes_is_never_compressed():
    """ROOT's own floor: a header would cost more than the few bytes it could save."""
    sent = TMessage(kMESS_STRING)
    sent.WriteString("z" * 200)
    sent.SetCompressionLevel(1)
    expect((sent.Compress(), 0), (sent.CompLength(), 0), (len(sent._wire()) - 8, 201))


def test_a_setting_with_no_level_stores_the_message_as_it_stands():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("w" * 2000)
    expect(
        (sent.GetCompressionSettings(), 0),
        (sent.GetCompressionLevel(), 0),
        (sent.Compress(), 0),
        (sent.CompLength(), 0),
    )
    sent.SetCompressionSettings(-1)
    expect(
        (sent.GetCompressionSettings(), -1),
        (sent.GetCompressionLevel(), -1),
        (sent.GetCompressionAlgorithm(), -1),
        (sent.Compress(), 0),
    )


def test_the_level_and_the_algorithm_are_kept_apart_as_root_keeps_them():
    sent = TMessage()
    sent.SetCompressionLevel(101)  # clipped to the highest level ROOT takes
    expect(
        (sent.GetCompressionSettings(), 99),
        (sent.GetCompressionLevel(), 99),
        (sent.GetCompressionAlgorithm(), 0),
    )
    sent.SetCompressionAlgorithm(4)  # lz4, keeping the level
    expect((sent.GetCompressionSettings(), 499), (sent.GetCompressionAlgorithm(), 4))
    sent.SetCompressionAlgorithm(99)  # past the algorithms ROOT has: the global default
    expect((sent.GetCompressionSettings(), 99))
    sent.SetCompressionSettings(COMPRESSED_DEFAULT)
    expect((sent.GetCompressionLevel(), 1), (sent.GetCompressionAlgorithm(), 1))
    sent.SetCompressionLevel(-5)
    expect((sent.GetCompressionLevel(), 0))


def test_the_pre_2005_algorithm_is_refused_by_the_name_of_what_to_do_instead():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("v" * 2000)
    sent.SetCompressionSettings(301)
    with pytest.raises(UnsupportedFeatureError) as raised:
        sent.Compress()
    assert "pre-2005 algorithm" in str(raised.value)
    assert "SetCompressionSettings(101)" in str(raised.value)


def test_a_message_that_holds_nothing_is_the_kind_it_was_given():
    sent = TMessage(kMESS_OK)
    expect(
        (sent.What(), kMESS_OK),
        (sent.Length(), 8),
        (sent.Buffer()[8:], b""),
        (sent.ReadObject(), None),
        (sent.GetClass(), None),
        (repr(sent), "<TMessage 1 of 8 bytes>"),
    )
    sent.SetWhat(kMESS_STRING)
    sent.WriteString("go 0")
    sent.Reset()  # emptied, keeping the kind, as ROOT's Reset does
    expect((sent.What(), kMESS_STRING), (sent.Length(), 8))
    sent.Reset(kMESS_OBJECT)
    expect((sent.What(), kMESS_OBJECT))


def test_a_string_goes_in_and_comes_out_with_the_nul_that_ends_it():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("go 0")
    expect((sent.Buffer()[8:], b"go 0\x00"))  # ROOT's WriteString writes no length
    back = TMessage._received(sent._wire()[4:])
    expect(
        (back.ReadString(), "go 0"),
        (back.ReadString(), ""),  # the cursor is past the end, so nothing follows
        (repr(back), "<TMessage 3 of 13 bytes>"),
    )


def test_a_string_read_with_a_maximum_is_cut_the_way_root_cuts_it():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("a longer message")
    for limit in (5, [0], None):
        back = TMessage._received(sent._wire()[4:])
        wanted = "a lo" if limit == 5 else "a longer message"
        expect((back.ReadString(limit) if limit is not None else back.ReadString(), wanted))


def test_a_string_read_into_a_buffer_is_still_the_string_python_is_given():
    sent = TMessage(kMESS_STRING)
    sent.WriteString("go 1")
    back = TMessage._received(sent._wire()[4:])
    expect((back.ReadString("a buffer", 32), "go 1"))


def test_a_number_goes_in_as_four_bytes_and_comes_back_as_it_was():
    sent = TMessage(kMESS_STRING)
    sent.WriteInt(42)
    expect((sent.Buffer()[8:], struct.pack(">i", 42)))
    back = TMessage._received(sent._wire()[4:])
    expect((back.ReadInt(), 42))


def test_a_message_off_the_wire_says_what_class_its_object_is():
    sent = TMessage(kMESS_OBJECT)
    sent.WriteObject(_th1f())
    received = TMessage._received(sent._wire()[4:])
    expect(
        (received.GetClass().GetName(), "TH1F"),
        (received.GetClass().InheritsFrom("TH1"), True),
        (received.ReadObjectAny().ClassName(), "TH1F"),
    )


def test_a_class_this_kit_does_not_describe_comes_back_as_its_name():
    """A message from a program with classes of its own: stepped over, not guessed at."""
    record = b"\x01\x02"
    body = struct.pack(">I", kMESS_OBJECT) + struct.pack(
        ">II", BYTE_COUNT_MASK | (len(record) + 4 + len(b"TXyz\0")), NEW_CLASS_TAG
    )
    received = TMessage._received(body + b"TXyz\0" + record)
    expect((received.GetClass().GetName(), "TXyz"), (received.ReadObject(), "TXyz"))


def test_a_message_with_no_room_for_its_kind_or_its_length_is_refused():
    with pytest.raises(FormatError) as raised:
        TMessage._received(b"\x00\x01")
    assert "no room for its kind" in str(raised.value)
    with pytest.raises(FormatError) as raised:
        TMessage._received(struct.pack(">I", kMESS_ZIP) + b"\x00\x01")
    assert "no room for the length it was" in str(raised.value)
    with pytest.raises(FormatError) as raised:
        TMessage._received(struct.pack(">II", kMESS_ZIP, 4) + b"ZL\x08")
    assert "too few" in str(raised.value)


def test_the_schema_evolution_switch_is_kept_and_sends_nothing_along():
    sent = TMessage()
    expect((sent.UsesSchemaEvolution(), False), (sent.UsesSchemaEvolutionForAll(), False))
    sent.EnableSchemaEvolution()
    sent.EnableSchemaEvolutionForAll(True)
    expect((sent.UsesSchemaEvolution(), True), (sent.UsesSchemaEvolutionForAll(), True))
    sent.EnableSchemaEvolutionForAll(False)
    expect((sent.UsesSchemaEvolutionForAll(), False))


def test_a_profile_in_a_message_keeps_the_weights_of_every_bin():
    """A ``TProfile`` keeps two arrays a message describes by their two members, not by a class."""
    profile = ROOT.TProfile("hprof", "t", 100, -4, 4, 0, 20)
    for fill in range(10):
        profile.Fill(0.1 * fill, 1.0 + fill)
    sent = TMessage(kMESS_OBJECT)
    sent.WriteObject(profile)
    received = TMessage._received(sent._wire()[4:]).ReadObject()
    expect(
        (received.ClassName(), "TProfile"),
        (received.GetNbinsX(), 100),
        (received.GetEntries(), 10.0),
        (received.GetBinEntries(52), 1.0),
        (received.GetBinContent(52), profile.GetBinContent(52)),
    )


def test_a_tstring_and_an_eight_byte_number_are_written_as_root_writes_them():
    """The bytes ROOT 6.40.04 makes of the same five calls, printed from its buffer."""
    message = TMessage(0)
    message.WriteInt(7)
    message.WriteTString("ab")
    message.WriteLong64(5000000000)
    message.WriteTString("x" * 300)
    payload = bytes.fromhex("00000007026162000000012a05f200ff0000012c") + b"x" * 300
    expect((message.Buffer()[8:], payload), (message.Length(), 328))
    back = TMessage._received(message._wire()[4:])
    expect((back.ReadInt(), 7), (back.ReadTString(), "ab"), (back.ReadLong64(), 5000000000))


def test_what_a_message_holds_is_read_into_the_places_a_macro_hands_it(capfd):
    """``fastMergeServer.C`` reads a client's number, its file's name and its length so."""
    sent = TMessage(0)
    sent.WriteInt(7)
    sent.WriteTString("x" * 300)
    sent.WriteLong64(5000000000)
    sent.WriteTString("ab")
    run_source(
        "void f(TMessage *m) { Int_t who; TString name, last; Long64_t size; m->ReadInt(who);"
        " m->ReadTString(name); m->ReadLong64(size); m->ReadTString(last);"
        ' printf("%d %d %lld %s\\n", who, name.Length(), size, last.Data()); }',
        "f.C",
        (TMessage._received(sent._wire()[4:]),),
    )
    ROOT.gSystem.ProcessEvents()
    assert capfd.readouterr().out == "7 300 5000000000 ab\n"


def test_bytes_are_put_in_a_message_as_they_are_and_read_from_wherever_one_is_told_to():
    message = TMessage(kMESS_ANY)
    message.WriteInt(7)
    message.WriteBuf(b"abcdef", 3)
    message.WriteBuf(bytearray(b"gh"))
    expect((message.Buffer()[12:], b"abcgh"), (message.BufferSize(), message.Length()))
    back = TMessage._received(message.Buffer()[4:])
    back.SetBufferOffset(8)  # past the length and the kind: where the number begins
    expect((back.ReadInt(), 7), (back.Buffer()[back.Length() :], b"abcgh"))
    expect((back.Buffer() + back.Length(), b"abcgh"), (len(back.Buffer() + b"!"), 18))
    back.SetBufferOffset()
    expect((back.ReadInt(), 7))


def test_roots_core_objects_and_a_list_of_them_go_in_a_message_and_come_back():
    """Read by ROOT 6.40 from this kit over a socket, and by this kit from ROOT."""
    held = ROOT.TList()
    held.Add(ROOT.TNamed("a", "b"))
    held.Add(ROOT.TObjString("text"))
    array = ROOT.TObjArray()
    array.Add(ROOT.TNamed("c", "d"))
    back = []
    for obj in (ROOT.TNamed("n", "t"), ROOT.TObjString("x"), held, array):
        sent = TMessage(kMESS_OBJECT)
        sent.WriteObject(obj)
        got = TMessage._received(sent.Buffer()[4:])
        back.append(got.ReadObject())
        expect((back[-1].ClassName(), obj.ClassName()), (got.GetClass().GetName(), obj.ClassName()))
    expect(
        ((back[0].GetName(), back[0].GetTitle()), ("n", "t")),
        (str(back[1].GetString()), "x"),
        ([each.GetName() for each in back[2]], ["a", "text"]),
        ([each.GetTitle() for each in back[3]], ["d"]),
    )


def _block_header(tag: bytes, method: int, packed: int, target: int) -> bytes:
    return (
        tag
        + bytes([method])
        + int(packed).to_bytes(3, "little")
        + int(target).to_bytes(3, "little")
    )


def _compressed_named() -> TMessage:
    sent = TMessage(kMESS_OBJECT | kMESS_ZIP)
    sent.SetCompressionSettings(101)
    sent.WriteObject(ROOT.TNamed("n" * 1000, ""))
    assert sent.Compress() == 0
    return sent


def test_a_compressed_message_unpacks_through_a_pointer_a_macro_walks(capfd) -> None:
    from xrdroot.cppstd.cells import Cell
    from xrdroot.pyroot.trees.bulkread import frombuf

    sent = _compressed_named()
    pointer = sent.CompBuffer()
    ziplen, what, length = Cell(0, "int"), Cell(0, "int"), Cell(0, "int")
    frombuf(pointer, ziplen)
    frombuf(pointer, what)
    frombuf(pointer, length)
    expect(
        (ziplen.value, sent.CompLength() - 4),
        (what.value, kMESS_OBJECT | kMESS_ZIP),
        (length.value, sent.Length()),
    )
    pointer[3] += 1
    assert sent.Uncompress() == -1
    pointer[3] -= 1
    pointer[6] += 1
    assert sent.Uncompress() == -1
    pointer[6] -= 1
    assert "objlenRemain" in capfd.readouterr().err
    expect((sent.Uncompress(), 0), (sent.What(), kMESS_OBJECT), (sent.IsReading(), True))


def test_uncompress_refuses_a_message_with_no_packed_form_or_no_zip_kind() -> None:
    plain = TMessage(kMESS_OBJECT)
    expect((plain.CompBuffer(), None), (plain.Uncompress(), -1))
    sent = TMessage(kMESS_OBJECT)
    sent.SetCompressionSettings(101)
    sent.WriteObject(ROOT.TNamed("n" * 1000, ""))
    assert sent.Compress() == 0
    assert sent.Uncompress() == -1  # the sender's kind never carries the zip bit


def test_uncompress_reports_a_buffer_too_short_for_its_three_words(capfd) -> None:
    sent = TMessage(kMESS_OBJECT | kMESS_ZIP)
    sent._packed = bytearray(b"short")
    assert sent.Uncompress() == -1
    assert "Compressed buffer too short (5)" in capfd.readouterr().err


def test_uncompress_reports_a_buflen_below_the_message_header(capfd) -> None:
    sent = TMessage(kMESS_OBJECT | kMESS_ZIP)
    sent._packed = bytearray(struct.pack(">III", 12, kMESS_OBJECT | kMESS_ZIP, 4))
    assert sent.Uncompress() == -1
    assert "Uncompressed buffer length too short (4)" in capfd.readouterr().err


def test_uncompress_reports_an_inconsistent_header_when_the_first_block_is_missing(capfd) -> None:
    what = kMESS_OBJECT | kMESS_ZIP
    sent = TMessage(what)
    sent._packed = bytearray(struct.pack(">III", 12, what, 20) + b"ZL\x08")
    assert sent.Uncompress() == -1
    assert "Inconsistency found in header (nin=0, nbuf=0)" in capfd.readouterr().err
    sent._packed = bytearray(struct.pack(">III", 12, what, 20) + b"ZZ\x08" + b"\x00" * 6)
    assert sent.Uncompress() == -1
    assert "Inconsistency found in header (nin=0, nbuf=0)" in capfd.readouterr().err


def test_uncompress_stops_at_a_second_invalid_block_and_reports_the_remainder(capfd) -> None:
    from xrdroot.compression import compress

    what = kMESS_OBJECT | kMESS_ZIP
    first = compress(b"x" * 100, "zlib", 1)
    second = b"ZZ\x08" + b"\x00" * 6
    buflen = 8 + 101
    packed = struct.pack(">III", 8 + len(first) + len(second), what, buflen) + first + second
    sent = TMessage(what)
    sent._packed = bytearray(packed)
    assert sent.Uncompress() == -1
    err = capfd.readouterr().err
    assert "objlenRemain = 1" in err and "noutot = 100" in err


def test_uncompress_stops_when_the_next_block_runs_past_the_buffer_or_the_object(capfd) -> None:
    from xrdroot.compression import compress

    what = kMESS_OBJECT | kMESS_ZIP
    first = compress(b"x" * 100, "zlib", 1)
    buflen = 8 + 101
    for second in (
        _block_header(b"ZL", 8, 100, 1),
        _block_header(b"ZL", 8, 0, 100),
    ):
        packed = struct.pack(">III", 8 + len(first) + len(second), what, buflen) + first + second
        sent = TMessage(what)
        sent._packed = bytearray(packed)
        assert sent.Uncompress() == -1
        err = capfd.readouterr().err
        assert f"buflen = {buflen}, objlenRemain = 1" in err


def test_uncompress_stops_when_a_block_body_will_not_decompress(capfd) -> None:
    what = kMESS_OBJECT | kMESS_ZIP
    packed = struct.pack(">III", 8 + 14, what, 9) + _block_header(b"ZL", 8, 5, 1) + b"x" * 5
    sent = TMessage(what)
    sent._packed = bytearray(packed)
    assert sent.Uncompress() == -1
    assert "objlenRemain = 1, noutot = 0, nout=0" in capfd.readouterr().err


def test_uncompress_accepts_a_block_that_decompresses_to_nothing() -> None:
    what = kMESS_OBJECT | kMESS_ZIP
    packed = struct.pack(">III", 8 + 14, what, 8) + _block_header(b"ZL", 8, 5, 0) + b"x" * 5
    sent = TMessage(what)
    sent._packed = bytearray(packed)
    expect(
        (sent.Uncompress(), 0),
        (bytes(sent._data), b""),
        (sent.What(), kMESS_OBJECT),
        (sent.IsReading(), True),
    )


def test_uncompress_unpacks_two_blocks_back_to_back() -> None:
    from xrdroot.compression import compress

    what = kMESS_OBJECT | kMESS_ZIP
    first = compress(b"x" * 100, "zlib", 1)
    second = compress(b"y", "zlib", 1)
    buflen = 8 + 101
    packed = struct.pack(">III", 8 + len(first) + len(second), what, buflen) + first + second
    sent = TMessage(what)
    sent._packed = bytearray(packed)
    expect(
        (sent.Uncompress(), 0),
        (bytes(sent._data), b"x" * 100 + b"y"),
        (sent.CompLength(), 0),
        (sent.What(), kMESS_OBJECT),
    )


def test_uncompress_fails_when_a_short_block_run_leaves_the_object_short(capfd) -> None:
    from xrdroot.compression import compress

    what = kMESS_OBJECT | kMESS_ZIP
    first = compress(b"x" * 100, "zlib", 1)
    buflen = 8 + 102
    sent = TMessage(what)
    sent._packed = bytearray(struct.pack(">III", 8 + len(first), what, buflen) + first)
    assert sent.Uncompress() == -1
    err = capfd.readouterr().err
    assert "objlenRemain = 2" in err and "noutot = 100" in err


def test_frombuf_reads_a_moving_pointer_as_big_endian_words_and_refuses_other_types() -> None:
    from xrdroot.cppstd.cells import Cell
    from xrdroot.pyroot.trees.bulkread import frombuf

    sent = _compressed_named()
    pointer = sent.CompBuffer()
    word = Cell(0, "int")
    frombuf(pointer, word)
    assert word.value == struct.unpack_from(">i", sent._wire())[0]
    with pytest.raises(TypeError, match="frombuf cannot read a value of the type 'weird'"):
        frombuf(pointer, Cell(0, "weird"))
    with pytest.raises(TypeError, match="frombuf cannot read a value of the type ''"):
        frombuf(pointer, Cell(0, ""))


def test_a_message_whose_blocks_do_not_shrink_says_so_and_keeps_no_packed_form() -> None:
    import hashlib

    sent = TMessage(kMESS_STRING)
    sent.WriteBuf(b"".join(hashlib.sha256(bytes([i])).digest() for i in range(20)))
    sent.SetCompressionLevel(1)
    expect((sent.Compress(), -1), (sent.CompLength(), 0), (sent.CompBuffer(), None))
