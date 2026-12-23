"""``ROOT::Internal``'s RNTuple zip helpers: ROOT's block frame, written and read back."""

from __future__ import annotations

import numpy as np
import pytest
from pycxx.std.cells import Cell

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.ntuple import zip as rntuplezip
from xrdroot.pyroot.ntuple.model import RException

ZIP = ROOT.Internal.RNTupleCompressor
UNZIP = ROOT.Internal.RNTupleDecompressor


def test_kmaxzipbuf_is_the_most_one_block_of_root_s_frame_holds() -> None:
    """``RZip.h``'s global ``enum``: the block header's three-byte length's most."""
    assert ROOT.kMAXZIPBUF == 0xFFFFFF


def test_a_buffer_of_the_size_it_holds_back_is_the_data_itself() -> None:
    """The compression level of zero stores raw, and the answer is what was handed in."""
    into = ROOT.Internal.MakeUninitArray["unsigned char"](4)
    made = ZIP.Zip("abcd", 4, 0, into)
    assert made == 4
    assert bytes(into.tobytes()) == b"abcd"


def test_memory_handed_over_as_bytes_or_a_letter_is_written_too() -> None:
    """A script may hand the helpers a ``bytearray``, or the letter another spelling holds."""
    memory = bytearray(4)
    assert ZIP.Zip("abcd", 4, 0, memory) == 4
    assert bytes(memory) == b"abcd"
    assert ZIP.Zip(ord("a"), 1, 0, bytearray(0)) == 1
    assert UNZIP.Unzip(b"", 0, 0, object()) is None


def test_data_that_compressing_did_not_shrink_is_stored_as_it_was() -> None:
    """A one-byte block costs more packed than raw, so ROOT keeps the raw page."""
    source, into = Cell(ord("x"), "char"), Cell(0, "char")
    assert ZIP.Zip(source, 1, 101, into) == 1
    assert into.value == ord("x")
    UNZIP.Unzip(into, 1, 1, source)
    assert source.value == ord("x")


def test_a_zipped_page_unzips_to_the_bytes_it_was_made_from() -> None:
    text = "x" * 200
    into = np.zeros(200, dtype=np.int8).view(np.uint8)
    made = ZIP.Zip(text, len(text), 101, into)
    assert made < len(text)
    back = np.zeros(200, dtype=np.uint8)
    UNZIP.Unzip(into, made, len(text), back)
    assert bytes(back.tobytes()) == text.encode("latin-1")


def test_a_page_of_more_than_one_block_that_does_not_shrink_is_all_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ROOT compresses a page block by block and keeps the whole page raw if any block of
    it would not have been smaller - the rule that lets a page's sealed length stand for
    its length on disk. The block size is shrunk here so that two blocks are written."""
    monkeypatch.setattr(rntuplezip, "kMAXZIPBUF", 4)
    into = np.zeros(16, dtype=np.uint8)
    assert ZIP.Zip("abcdefgh", 8, 101, into) == 8
    assert bytes(into.tobytes())[:8] == b"abcdefgh"


def test_a_header_that_does_not_hold_together_is_refused() -> None:
    """A page whose block header lies is a damaged page, and ROOT says so."""
    text = "x" * 200
    into = np.zeros(200, dtype=np.uint8)
    made = ZIP.Zip(text, len(text), 101, into)
    into[1] = 0xCD  # the tag's second byte, the method, and the body's length
    with pytest.raises(RException, match="failed to unzip buffer header"):
        UNZIP.Unzip(into, made, len(text), np.zeros(200, dtype=np.uint8))


def test_a_page_shorter_than_what_it_stands_for_is_refused() -> None:
    with pytest.raises(RException, match="zip buffer too short"):
        UNZIP.Unzip(b"abcd", 4, 2, np.zeros(4, dtype=np.uint8))


def test_a_page_that_ends_before_its_last_block_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page whose last block has no whole header left is a page cut short."""
    monkeypatch.setattr(rntuplezip, "kMAXZIPBUF", 100)
    text = "x" * 200
    into = np.zeros(200, dtype=np.uint8)
    made = ZIP.Zip(text, len(text), 101, into)
    first = 9 + int.from_bytes(into[3:6].tobytes(), "little")
    assert made > first
    with pytest.raises(RException, match="zip buffer too short"):
        UNZIP.Unzip(
            bytes(into.tobytes())[: first + 4], first + 4, len(text), np.zeros(200, dtype=np.uint8)
        )


def test_bytes_left_over_after_the_last_block_are_refused() -> None:
    """A frame whose blocks end before the buffer does holds something else's bytes."""
    text = "x" * 200
    into = np.zeros(200, dtype=np.uint8)
    made = ZIP.Zip(text, len(text), 101, into)
    one = bytes(into.tobytes())[:made]
    header = int.from_bytes(one[3:6], "little"), int.from_bytes(one[6:9], "little")
    with pytest.raises(RException, match="unexpected trailing bytes"):
        UNZIP.Unzip(one + b"tail", len(one) + 4, header[1], np.zeros(header[1], dtype=np.uint8))


def test_a_block_whose_body_will_not_decompress_is_refused_as_a_root_exception() -> None:
    """The engine refuses a block body it cannot read; ROOT's own refusal is an RException."""
    text = "x" * 200
    into = np.zeros(200, dtype=np.uint8)
    made = ZIP.Zip(text, len(text), 101, into)
    for at in range(9, made):
        into[at] ^= 0xFF
    with pytest.raises(RException):
        UNZIP.Unzip(into, made, len(text), np.zeros(200, dtype=np.uint8))
    with pytest.raises(RException, match="cannot write into a buffer"):
        ZIP.Zip("x", 1, 0, "not memory")


def test_a_page_of_no_bytes_is_no_page() -> None:
    assert ZIP.Zip(b"", 0, 101, np.zeros(0, dtype=np.uint8)) == 0


def test_uninit_array_hands_out_the_length_it_was_asked_for() -> None:
    held = ROOT.Internal.MakeUninitArray["unsigned char"](7)
    assert len(held) == 7
    assert held.dtype == np.uint8
    assert len(ROOT.Internal.MakeUninitArray["char"](3)) == 3


def test_an_array_a_macro_moves_by_a_number_is_memory_from_there_on() -> None:
    """``MakeUninitArray`` gives a ``T*``: ``p + 1`` is the buffer from its second byte."""
    held = ROOT.Internal.MakeUninitArray["unsigned char"](4)
    assert isinstance(held + 1, np.ndarray)
    assert len(held + 1) == 3
    # Two buffers added are still two buffers of numbers, as NumPy adds them.
    assert list(held + held) == [0, 0, 0, 0]



def test_a_blocks_header_spells_the_algorithm_a_page_was_stored_with() -> None:
    """``R__getCompressionAlgorithm``: ``RZip.h``'s reading of a block's first two bytes.

    A merged file's pages lie at whatever compression each source wrote them with, and
    the test that checks a merge reads each page's algorithm back out of its header.
    """
    into = ROOT.Internal.MakeUninitArray["unsigned char"](1024)
    for setting, algorithm in ((101, 1), (505, 5), (404, 4), (202, 2)):
        made = ZIP.Zip("abcd" * 100, 400, setting, into)
        assert made < 400  # compressed, so the bytes carry a block header
        assert rntuplezip.R__getCompressionAlgorithm(into, made) == algorithm


def test_a_page_shorter_than_a_header_and_a_block_of_no_algorithm_are_neither() -> None:
    """ROOT answers zero: a page that was stored raw has no tag to read."""
    assert rntuplezip.kZipHeaderSize == 9
    assert rntuplezip.R__getCompressionAlgorithm(b"ZL", 2) == 0
    assert rntuplezip.R__getCompressionAlgorithm(b"XX\x00\x01\x00\x00\x01\x00\x00", 9) == 0
    assert rntuplezip.R__getCompressionAlgorithm("", 0) == 0
