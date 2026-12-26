"""ROOT's compressed-block header contract, and what a damaged header does.

ROOT's ``R__unzip_header`` decodes one nine-byte block header; the RNTuple
decompressor, ``TKey::ReadObj`` and a tree's basket read all validate through
that decoder.  A header that lies is a refusal, not a decompression of the
wrong bytes: an RNTuple page raises ``RException``, a message's
``Uncompress`` answers ``-1`` with ROOT's numbers, a key's object reads as
``nullptr`` and a basket entry answers ``-1`` after ROOT's two errors.
"""

from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.compression import compress
from xrdroot.cppstd.buffers import CharBuffer
from xrdroot.cppstd.cells import Cell
from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.file import _check_block_header, _check_key_blocks
from xrdroot.pycint.runtime import array
from xrdroot.pyroot.core.compressions import R__unzip_header, _unzip_header_fields
from xrdroot.pyroot.core.files import _LiveViewHandle
from xrdroot.pyroot.ntuple import zip as rntuplezip
from xrdroot.pyroot.ntuple.model import RException
from xrdroot.pyroot.trees import TTreeCacheUnzip


def _block(tag: bytes = b"ZL", method: int = 8, packed: int = 0, target: int = 0) -> bytes:
    """One ROOT block header: tag, method, three-byte packed length, three-byte target."""
    return (
        tag
        + bytes([method])
        + int(packed).to_bytes(3, "little")
        + int(target).to_bytes(3, "little")
    )


@pytest.mark.parametrize(
    ("tag", "method"),
    [(b"ZL", 8), (b"CS", 8), (b"XZ", 0), (b"L4", 77), (b"ZS", 1)],
)
def test_R__unzip_header_reads_each_algorithm_header(tag: bytes, method: int) -> None:
    head = _block(tag, method, 5, 300)
    source, target = Cell(0, "int"), Cell(0, "int")
    assert R__unzip_header(source, head, target) == 0
    assert (source.value, target.value) == (14, 300)


def test_R__unzip_header_reports_a_bad_tag_or_method_and_zeroes_the_sizes(capfd) -> None:
    cases = [
        (_block(b"ZZ", 8, 1, 2), "5a5a"),
        (_block(b"ZL", 9, 1, 2), "5a4c"),
        (b"ZL", "5a4c"),
    ]
    for head, values in cases:
        source, target = Cell(7, "int"), Cell(8, "int")
        assert R__unzip_header(source, head, target) == 1
        assert (source.value, target.value) == (0, 0)
        assert capfd.readouterr().err == (
            f"Error R__unzip_header: error in header.  Values: {values}\n"
        )


def test_the_header_fields_decoder_pads_a_short_header_and_refuses_an_unknown_tag() -> None:
    assert _unzip_header_fields(b"") is None
    assert _unzip_header_fields(b"ZL") is None
    assert _unzip_header_fields(_block(b"L4", 1, 2, 3)) == (11, 3)


@pytest.mark.parametrize(
    ("head", "remaining", "wanted"),
    [
        (_block(b"ZL", 8, 0, 10), 10, 10),  # a packed body of no bytes
        (_block(b"ZL", 8, 5, 5), 20, 10),  # the body does not grow
        (_block(b"ZL", 8, 10, 20), 10, 20),  # the body runs past the page
        (_block(b"ZL", 8, 5, 20), 20, 10),  # the block stands for too much
    ],
)
def test_a_block_header_that_cannot_hold_refuses_the_whole_page(
    head: bytes, remaining: int, wanted: int
) -> None:
    with pytest.raises(RException, match="failed to unzip buffer header"):
        rntuplezip._block_lengths(head, 0, remaining, wanted)


def test_a_block_header_that_holds_gives_its_packed_and_unpacked_lengths() -> None:
    head = _block(b"ZL", 8, 5, 20)
    assert rntuplezip._block_lengths(head, 0, 14, 20) == (5, 20)


def test_an_unzip_block_the_engine_refuses_keeps_its_own_sentence(monkeypatch) -> None:
    page = _block(b"ZL", 8, 5, 20) + b"x" * 5

    def refuse(frame: bytes, unpacked: int) -> bytes:
        raise UnsupportedFeatureError("the old algorithm is not available")

    monkeypatch.setattr(rntuplezip, "decompress", refuse)
    with pytest.raises(RException, match="the old algorithm is not available"):
        rntuplezip._unzip_block(page, 0, len(page), 20)


@pytest.mark.parametrize(
    ("why", "got"),
    [
        (FormatError("the compressed object gave 7 bytes where 20 were promised"), "7"),
        (FormatError("the block would not decode"), "0"),
    ],
)
def test_a_block_the_engine_cannot_decode_names_the_bytes_it_got(
    monkeypatch, why: FormatError, got: str
) -> None:
    page = _block(b"ZL", 8, 5, 20) + b"x" * 5

    def refuse(frame: bytes, unpacked: int) -> bytes:
        raise why

    monkeypatch.setattr(rntuplezip, "decompress", refuse)
    with pytest.raises(RException, match=rf"wanted: 20, got: {got}"):
        rntuplezip._unzip_block(page, 0, len(page), 20)


def test_a_good_unzip_block_returns_its_bytes_and_its_frame_length() -> None:
    body = compress(b"x" * 100, "zlib", 1)
    assert rntuplezip._unzip_block(body, 0, len(body), 100) == (b"x" * 100, len(body))


@pytest.mark.parametrize(
    ("tag", "method"),
    [(b"ZL", 8), (b"CS", 8), (b"XZ", 0), (b"L4", 77), (b"ZS", 1)],
)
def test_a_key_block_header_reads_each_algorithm(tag: bytes, method: int) -> None:
    head = _block(tag, method, 5, 20)
    assert _check_block_header(head, 14, 20) == (14, 20)


@pytest.mark.parametrize(
    ("head", "remaining", "left", "message"),
    [
        (b"short", 10, 10, "ends before its block header is whole"),
        (_block(b"ZL", 9, 5, 20), 14, 20, "names b'ZL' with method 9"),
        (_block(b"ZZ", 8, 5, 20), 14, 20, "names b'ZZ' with method 8"),
        (_block(b"ZL", 8, 5, 20), 13, 20, "says more bytes than the key holds"),
        (_block(b"ZL", 8, 5, 20), 14, 19, "says more bytes than the key holds"),
    ],
)
def test_a_key_block_header_that_lies_is_refused(
    head: bytes, remaining: int, left: int, message: str
) -> None:
    with pytest.raises(FormatError, match=re.escape(message)):
        _check_block_header(head, remaining, left)


def test_key_blocks_accept_each_complete_run_and_refuse_an_unfinished_one() -> None:
    one = _block(b"ZL", 8, 5, 20) + b"x" * 5
    assert _check_key_blocks(one, 20) is None
    two = _block(b"L4", 1, 5, 10) + b"x" * 5 + _block(b"XZ", 0, 5, 10) + b"y" * 5
    assert _check_key_blocks(two, 20) is None
    with pytest.raises(FormatError, match="blocks end before the object is whole"):
        _check_key_blocks(one, 21)
    with pytest.raises(FormatError, match="blocks end before the object is whole"):
        _check_key_blocks(b"short", 20)
    with pytest.raises(FormatError, match="says more bytes than the key holds"):
        _check_key_blocks(_block(b"ZL", 8, 100, 20), 20)
    with pytest.raises(FormatError, match="names b'ZZ' with method 8"):
        _check_key_blocks(_block(b"ZZ", 8, 5, 20) + b"x" * 5, 20)


def test_a_live_view_handle_tracks_its_owner_and_its_position() -> None:
    handle = _LiveViewHandle(b"abcdef", None)
    assert handle.seek(2) == 2
    assert handle.read(2) == b"cd"
    assert handle.seek(1, 1) == 5
    assert handle.read(10) == b"f"
    assert handle.seek(-2, 2) == 4
    assert handle.read(-1) == b"ef"
    assert handle.read(1) == b""
    assert handle.seek(0, 1) == 6


def test_a_memory_file_still_being_written_reports_its_size_and_walks_its_keys() -> None:
    made = ROOT.TMemFile("written.root", "RECREATE")
    made.SetCompressionSettings(101)
    made.WriteObject(ROOT.std.string("x" * 1000), "stdstring")
    size = made.GetSize()
    names = [node.fKeyName for node in made.WalkTKeys()]
    assert made.Get("stdstring") == "x" * 1000
    made.Close()
    assert size > 0
    assert "stdstring" in names
    view = array("char", made.GetSize())
    made.CopyTo(view, made.GetSize())
    back = ROOT.TMemFile("written.root", ROOT.TMemFile.ZeroCopyView_t(view, made.GetSize()))
    assert "stdstring" in [node.fKeyName for node in back.WalkTKeys()]
    back.Close()


def test_a_basket_kept_inside_its_branch_is_already_there_to_validate() -> None:
    path = Path(__file__).parent / "data" / "tail-basket.root"
    with ROOT.TFile.Open(str(path)) as opened:
        tree = opened.Get("t")
        assert tree.GetEntry(24) > 0


def _written_memfile() -> tuple[list, Any, int]:
    """A compressed tree file, its keys, its live buffer and the buffer's size."""
    made = ROOT.TMemFile("memfile.root", "RECREATE")
    made.SetCompressionSettings(101)
    tree = ROOT.TTree("t", "")
    val = Cell(137, "int")
    tree.Branch("val", val)
    for _ in range(1000):
        tree.Fill()
    tree.Write()
    nodes = list(made.WalkTKeys())
    made.Close()
    size = made.GetSize()
    buffer = array("char", size)
    made.CopyTo(buffer, size)
    return nodes, buffer, size


def test_a_corrupt_key_header_reads_as_no_object_until_it_is_restored() -> None:
    made = ROOT.TMemFile("memfile.root", "RECREATE")
    made.SetCompressionSettings(101)
    made.WriteObject(ROOT.std.string("x" * 1000), "stdstring")
    made.WriteObject(ROOT.TNamed("y" * 1000, ""), "tnamed")
    nodes = list(made.WalkTKeys())
    at = {node.fKeyName: int(node.fSeekKey) + int(node.fKeyLen) for node in nodes}
    made.Close()
    size = made.GetSize()
    buffer = array("char", size)
    made.CopyTo(buffer, size)
    verify = ROOT.TMemFile("memfile.root", ROOT.TMemFile.ZeroCopyView_t(buffer, size))

    for offset in (3, 6):
        buffer[at["stdstring"] + offset] += 1
        assert verify.Get("stdstring") is None
        buffer[at["stdstring"] + offset] -= 1
    key = verify.GetKey("tnamed")
    assert key.ReadObj() is not None
    for offset in (3, 6):
        buffer[at["tnamed"] + offset] += 1
        assert key.ReadObj() is None
        buffer[at["tnamed"] + offset] -= 1
    assert verify.Get("stdstring")
    assert verify.Get("tnamed")


def test_a_corrupt_basket_header_answers_minus_one_with_roots_two_errors(capfd) -> None:
    nodes, buffer, size = _written_memfile()
    basket = next(node for node in nodes if node.fClassName == "TBasket")
    start = int(basket.fSeekKey)
    at = start + int(basket.fKeyLen)
    verify = ROOT.TMemFile("memfile.root", ROOT.TMemFile.ZeroCopyView_t(buffer, size))
    tree = verify.Get("t")
    for offset in (3, 6):
        buffer[at + offset] += 1
        assert tree.GetEntry(0) == -1
        buffer[at + offset] -= 1
        err = capfd.readouterr().err
        assert "Error in <TBasket::ReadBasketBuffers>: fNbytes" in err
        assert "Error in <TBranch::GetBasket>: File: memfile.root" in err
    restored = ROOT.TMemFile("memfile.root", ROOT.TMemFile.ZeroCopyView_t(buffer, size))
    tree = restored.Get("t")
    val = Cell(0, "int")
    tree.SetBranchAddress("val", val)
    assert (tree.GetEntry(0), val.value) == (4, 137)


def _unzip_record(nbytes: int, objlen: int, keylen: int, payload: bytes) -> CharBuffer:
    header = struct.pack(">ihiih", nbytes, 0, objlen, 0, keylen)
    held = CharBuffer(len(header) + len(payload))
    held[:] = np.frombuffer(header + payload, dtype=np.int8)
    return held


def test_a_tree_cache_unzip_inflates_a_record_and_refuses_a_damaged_one(capfd) -> None:
    nodes, buffer, size = _written_memfile()
    basket = next(node for node in nodes if node.fClassName == "TBasket")
    start = int(basket.fSeekKey)
    at = start + int(basket.fKeyLen)
    verify = ROOT.TMemFile("memfile.root", ROOT.TMemFile.ZeroCopyView_t(buffer, size))
    cache = TTreeCacheUnzip(verify.Get("t"))
    dest = Cell(None)
    for offset in (3, 6):
        buffer[at + offset] += 1
        assert cache.UnzipBuffer(dest, buffer[start:]) == -1
        assert dest.value is None
        buffer[at + offset] -= 1
        assert "Error in <TTreeCacheUnzip::UnzipBuffer>: nbytes" in capfd.readouterr().err
    assert cache.UnzipBuffer(dest, buffer[start:]) > 0
    assert isinstance(dest.value, CharBuffer)
    assert cache.UnzipBuffer(dest, buffer[start:]) > 0  # reuses the buffer already there


def test_a_tree_cache_unzip_copies_an_uncompressed_record_with_or_without_a_target() -> None:
    cache = TTreeCacheUnzip(None)
    payload = b"data"
    record = _unzip_record(16 + len(payload), 0, 16, payload)
    dest = Cell(None)
    assert cache.UnzipBuffer(dest, record) == 20
    assert bytes(dest.value) == struct.pack(">ihiih", 20, 0, 0, 0, 16) + payload
    dest2 = Cell(CharBuffer(20))
    assert cache.UnzipBuffer(dest2, record) == 20
    assert bytes(dest2.value) == bytes(dest.value)


@pytest.mark.parametrize(
    ("objlen", "payload", "preallocated"),
    [
        (40, b"abcd", True),
        (100, _block(b"ZZ", 8, 5, 100) + b"x" * 5, False),
        (100, _block(b"ZZ", 8, 5, 100) + b"x" * 5, True),
        (100, _block(b"ZL", 8, 10, 100) + b"x" * 10, True),
        (100, _block(b"ZL", 8, 5, 200) + b"x" * 5, True),
        (100, _block(b"ZL", 8, 5, 100) + b"x" * 5, True),
    ],
)
def test_a_tree_cache_unzip_refuses_a_damaged_compressed_record_every_way(
    capfd, objlen: int, payload: bytes, preallocated: bool
) -> None:
    cache = TTreeCacheUnzip(None)
    record = _unzip_record(16 + min(len(payload), 14), objlen, 16, payload)
    dest = Cell(CharBuffer(116)) if preallocated else Cell(None)
    assert cache.UnzipBuffer(dest, record) == -1
    assert "Error in <TTreeCacheUnzip::UnzipBuffer>: nbytes" in capfd.readouterr().err
