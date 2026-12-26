"""``ROOT::Internal``'s two zip helpers: ROOT's block frame, a block at a time.

``RNTupleCompressor::Zip`` and ``RNTupleDecompressor::Unzip`` are what an RNTuple
page goes through on its way to a file - ROOT's nine-byte block header, and the
one rule that makes a page's size worth anything: a block that compressing did
not make smaller is stored just as it was, so an incompressible page costs its
own length and nothing more. They are the RNTuple's own copy of ``R__zip``, and
the buffer they fill is memory a macro handed out by address - a ``char`` cell, or
the array ``MakeUninitArray`` gives - so the caller keeps its buffer and reads the
bytes back out of it.

:data:`kMAXZIPBUF` is ``RZip.h``'s global ``enum``: the most one block holds, its
lengths being three-byte header fields.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
from pycxx.std.buffers import CharBuffer
from pycxx.std.objects import DTYPES
from pycxx.std.objects import array as _array

from ...compression import BLOCK, HEADER, METHODS, NUMBERED, TAGS, _packed, decompress
from ...errors import UnsupportedFeatureError
from ..core.compressions import R__getCompressionAlgorithm as R__getCompressionAlgorithm
from ..core.compressions import _unzip_header_fields
from .model import RException

__all__ = [
    "kMAXZIPBUF",
    "kZipHeaderSize",
    "R__getCompressionAlgorithm",
    "MakeUninitArray",
    "RNTupleCompressor",
    "RNTupleDecompressor",
]

#: ``kMAXZIPBUF``: the most one block of ROOT's frame holds, which is also its header's
#: three-byte length field's most - 16 MB less one.
kMAXZIPBUF = BLOCK


def _raw(source: Any, nbytes: int) -> bytes:
    """The ``nbytes`` bytes ``source`` names, as a ``const void *`` does.

    A macro passes what it has: a ``std::string``'s text, a ``char`` it handed out
    by address - a :class:`~pycxx.std.cells.Cell` here - or memory from ``new
    char[n]``, which is a NumPy array. Only the first ``nbytes`` of it are read,
    which is how a page of 16 bytes leaves the rest of a larger buffer alone.
    """
    if nbytes <= 0:
        return b""
    if isinstance(source, str):
        return source.encode("latin-1")[:nbytes]
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)[:nbytes]
    if isinstance(source, np.ndarray):
        return bytes(source.astype(np.uint8, copy=False).tobytes())[:nbytes]
    if hasattr(source, "value"):  # a Cell: a number a macro handed out by address
        width = DTYPES.get(str(getattr(source, "ctype", "") or "char"), np.int8)
        return bytes(np.array(source.value, dtype=width).tobytes())[:nbytes]
    return bytes(np.array(source, dtype=np.int8).tobytes())[:nbytes]  # an int char


def _write_into(target: Any, data: bytes) -> None:
    """``data`` into the buffer ``target`` names, in place, as C writes through ``void *``."""
    if isinstance(target, np.ndarray):
        into = target if target.dtype == np.uint8 else target.view(np.uint8)
        into[: len(data)] = np.frombuffer(data, dtype=np.uint8)
        return
    if isinstance(target, (bytearray, memoryview)):  # memory a script handed over
        target[: len(data)] = data
        return
    if not data:
        return
    if hasattr(target, "value"):  # a Cell: the number is what the macro reads afterwards
        width = DTYPES.get(str(getattr(target, "ctype", "") or "char"), np.int8)
        target.value = int(np.frombuffer(data, dtype=width)[0])
        return
    raise RException(
        "cannot write into a buffer that is not memory: pass an array or a variable "
        "the program declared, not a temporary"
    )


def _algorithm(setting: int) -> str:
    """The algorithm a compression setting names in its hundreds, zlib where it names none.

    ROOT's setting is ``algorithm * 100 + level``; a number it has no algorithm for
    is ROOT's default, as the writers here take it, and one this kit has no codec
    for is refused by name rather than written as a block nothing can read back.
    """
    return NUMBERED.get(setting // 100, "zlib")


class RNTupleCompressor:
    """``ROOT::Internal::RNTupleCompressor``: ``Zip``, ROOT's frame block by block."""

    @staticmethod
    def Zip(source: Any, nbytes: Any, compression: Any, target: Any) -> int:
        """``source``'s ``nbytes`` bytes compressed at ``compression``, written into ``target``.

        The answer is how many bytes were written there: the compressed length, or
        ``nbytes`` itself when compressing would not have made the data smaller - the
        rule that lets a page's sealed length stand for its on-disk length.
        """
        count = int(nbytes)
        setting = int(compression)
        level = setting % 100
        raw = _raw(source, count)
        if level == 0 or count == 0:  # level zero is the setting that stores raw
            _write_into(target, raw)
            return count
        algorithm = _algorithm(setting)
        zipped = bytearray()
        for start in range(0, count, kMAXZIPBUF):
            block = raw[start : start + kMAXZIPBUF]
            packed = _packed(block, algorithm, level)
            if not packed or len(packed) >= len(block):
                # A block that did not shrink leaves ROOT with no smaller answer for the
                # whole buffer: it stores all of it, and the caller's page is its raw size.
                _write_into(target, raw)
                return count
            zipped += TAGS[algorithm]
            zipped.append(METHODS[algorithm])
            zipped += len(packed).to_bytes(3, "little")
            zipped += len(block).to_bytes(3, "little")
            zipped += packed
        _write_into(target, bytes(zipped))
        return len(zipped)


class RNTupleDecompressor:
    """``ROOT::Internal::RNTupleDecompressor``: ``Unzip``, the exact inverse of ``Zip``."""

    @staticmethod
    def Unzip(source: Any, nbytes: Any, dataLen: Any, target: Any) -> None:
        """``source``'s ``nbytes`` block bytes unzipped into ``dataLen`` bytes of ``target``.

        A buffer as long as what it holds was never compressed, which is what ``Zip``
        answers for data it stored raw; anything else is a run of blocks, each header
        saying how long its body is and how long the block it came from was. A header
        that does not hold together is refused as ROOT refuses it, because bytes that
        are not a frame are a damaged page and nothing can be read out of them.
        """
        packedLength, size = int(nbytes), int(dataLen)
        raw = _raw(source, packedLength)
        if size == packedLength:
            _write_into(target, raw)
            return
        if size < packedLength:
            raise RException("zip buffer too short")
        unzipped = bytearray()
        at, remaining, wanted = 0, packedLength, size
        while wanted > 0:
            block, consumed = _unzip_block(raw, at, remaining, wanted)
            unzipped += block
            at += consumed
            remaining -= consumed
            wanted -= len(block)
        if remaining > 0:
            raise RException("unexpected trailing bytes in zip buffer")
        _write_into(target, bytes(unzipped))


def _block_lengths(raw: bytes, at: int, remaining: int, wanted: int) -> tuple[int, int]:
    """``(packed, unpacked)`` from the block header at ``at``, refusing one that lies.

    ROOT checks the tag and method, that the packed body is not empty, that the block
    grows when unzipped, and that neither length runs past the buffers it came from
    before it unzips a single byte.
    """
    if remaining < HEADER:
        raise RException("zip buffer too short")
    fields = _unzip_header_fields(raw[at : at + HEADER])
    if fields is None:
        raise RException("failed to unzip buffer header")
    source, unpacked = fields
    packed = source - HEADER
    holds = (
        0 < packed
        and source < unpacked
        and source <= remaining
        and unpacked <= wanted
    )
    if not holds:
        raise RException("failed to unzip buffer header")
    return packed, unpacked


#: How the engine words its decompression refusals: a short block and an over-long one.
_LENGTH_GOT = re.compile(r"(?:after |gave )(\d+)")


def _unzip_block(raw: bytes, at: int, remaining: int, wanted: int) -> tuple[bytes, int]:
    """One block's unpacked bytes and how many bytes of ``raw`` its frame took."""
    packed, unpacked = _block_lengths(raw, at, remaining, wanted)
    frame = raw[at : at + HEADER + packed]
    try:
        unzipped = decompress(frame, unpacked)  # the block's bytes, or a refusal
    except UnsupportedFeatureError as exc:
        raise RException(str(exc)) from None
    except Exception as exc:
        # ROOT reports every block it cannot unzip - a body its algorithm refuses or an
        # algorithm with no codec - as a wrong length after unzipping, ``got`` being the
        # bytes the codec did manage, or zero when it refused the body outright.
        found = _LENGTH_GOT.search(str(exc))
        got = found.group(1) if found else "0"
        raise RException(
            f"unexpected length after unzipping the buffer (wanted: {unpacked}, got: {got})"
        ) from None
    return unzipped, HEADER + packed


class _Memory(CharBuffer):
    """Memory a macro named by a pointer it never spells: ``MakeUninitArray``'s array.

    A ``T *`` here is an array of bytes, and moving it by a number is moving to the
    element that many on - ``p + 1`` is the buffer from its second byte - because that
    is what C++ means by it and what a page sink does with the buffer it was given.
    """

    def __add__(self, other: Any) -> Any:
        """``p + n``: the memory from ``n`` on, in place, as a pointer moved forward."""
        if isinstance(other, (int, np.integer)):
            return self[int(other) :]
        return super().__add__(other)


class _MakeUninitArray:
    """``ROOT::Internal::MakeUninitArray<T>(n)``: ``n`` elements of ``T``, and no promise of what.

    ROOT allocates the array without initialising it, which is a page sink's own
    concern - it fills every byte before anything reads one. Here the array is a
    NumPy one, zeroed because Python has no uninitialised memory to hand out, and the
    length the caller asked for is all that the caller may rely on either way.
    """

    def __getitem__(self, ctype: Any) -> Any:
        """The ``MakeUninitArray<T>`` for the element type ``T``, as a function of ``n``."""

        def make(length: Any) -> Any:
            return _array(str(ctype), length).view(_Memory)

        return make


#: ``ROOT::Internal::MakeUninitArray`` itself: subscript it with the element type.
MakeUninitArray = _MakeUninitArray()


#: ``RZip.h``'s ``ROOT::Internal::kZipHeaderSize``: the bytes of one block's header - the
#: algorithm's two characters, the method, and the body's and the whole block's lengths.
kZipHeaderSize = HEADER
