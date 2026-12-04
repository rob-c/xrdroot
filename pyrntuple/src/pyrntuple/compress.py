"""The blocks a ROOT file (and so an RNTuple's pages) are compressed into, undone.

ROOT frames compressed bytes its own way: a nine-byte header per block - a
two-letter tag, a method byte, and the packed and unpacked lengths as
three-byte little-endian fields - and blocks chained until the object is
whole. Four algorithms appear: zlib and lzma from the standard library, and
lz4 and zstd through packages that are asked for only when a block needs one,
refused by name with the ``pip install`` that fixes it. A pre-2005 file is a
bare deflate stream with nothing wrapped round it at all.

This is the reading half; the writing half stays with the writer that needs it.
"""

from __future__ import annotations

import zlib
from typing import Any as Any

from . import errors as errors

__all__ = ["algorithm", "decompress"]

#: The bytes of block header, which the lengths in are counted after.
HEADER = 9
#: What each tag in the block header means, for messages and for refusing well.
NAMES = {
    b"ZL": "zlib",
    b"XZ": "lzma",
    b"L4": "lz4",
    b"ZS": "zstd",
    b"CS": "the pre-2005 ROOT algorithm",
}


def _lzma() -> Any:
    """The ``lzma`` module, imported the first time a block uses it."""
    import lzma

    return lzma


try:  # pragma: no cover - depends on the interpreter and an optional extra
    from compression.zstd import decompress as _unzstd

    def _zstd(block: bytes, size: int) -> bytes:
        return bytes(_unzstd(block))

except ImportError:  # pragma: no cover - before 3.14, where zstandard fills in
    try:
        from zstandard import ZstdDecompressor as ZstdDecompressor

        def _zstd(block: bytes, size: int) -> bytes:
            return bytes(ZstdDecompressor().decompress(block, max_output_size=size))

    except ImportError:

        def _zstd(block: bytes, size: int) -> bytes:
            raise errors.UnsupportedFeatureError(
                "this file is zstd-compressed, which needs Python 3.14 or the zstandard "
                "package: pip install zstandard, or ask for the file written another way"
            )


try:  # pragma: no cover - depends on the optional lz4 extra
    from lz4.block import LZ4BlockError as LZ4BlockError
    from lz4.block import decompress as _lz4_fast
except ImportError:  # pragma: no cover - the Python codec below fills in
    _lz4_fast = LZ4BlockError = None

#: XXH64 in C, when the ``xxhash`` package is there to provide it.
_xxh64_fast: Any
try:  # pragma: no cover - depends on the optional lz4 extra
    import xxhash as _xxhash

    _xxh64_fast = _xxhash.xxh64_intdigest
except ImportError:  # pragma: no cover - the checksum is passed over without it
    _xxh64_fast = None


def algorithm(data: bytes) -> str:
    """The name of whatever compressed ``data``, for a message or a report."""
    return NAMES.get(bytes(data[:2]), "an unknown algorithm")


def _lz4(src: bytes, size: int) -> bytes:
    """One LZ4 block, in Python.

    The format is a loop of tokens: a length of bytes to copy out verbatim,
    then a distance back into what has already been written and a length to
    repeat from there. The repeat is allowed to overlap what it is producing,
    which is how LZ4 spells a run, so that case copies byte by byte.
    """
    out = bytearray()
    pos, end = 0, len(src)
    try:
        while pos < end:
            token = src[pos]
            pos += 1
            literals, pos = _lz4_length(src, pos, token >> 4)
            out += src[pos : pos + literals]
            pos += literals
            if pos >= end:
                break  # the last sequence is literals only
            offset = src[pos] | (src[pos + 1] << 8)
            pos += 2
            match, pos = _lz4_length(src, pos, token & 0xF, base=4)
            _lz4_match(out, offset, match)
    except IndexError:
        raise errors.FormatError("an LZ4 block ends in the middle of a sequence") from None
    if len(out) != size:
        raise errors.FormatError(
            f"an LZ4 block gave {len(out)} bytes where {size} were promised"
        )
    return bytes(out)


def _lz4_length(src: bytes, pos: int, nibble: int, *, base: int = 0) -> tuple[int, int]:
    length = nibble + base
    if nibble != 15:
        return length, pos
    while (more := src[pos]) == 255:
        length += 255
        pos += 1
    return length + more, pos + 1


def _lz4_match(out: bytearray, offset: int, length: int) -> None:
    start = len(out) - offset
    if start < 0:
        raise errors.FormatError(f"an LZ4 match points {-start} bytes before the block")
    if offset >= length:
        out += out[start : start + length]
        return
    for index in range(start, start + length):
        out.append(out[index])


def _unpack_lz4(block: bytes, size: int) -> bytes:
    """One ROOT LZ4 block, checksum first, back to the ``size`` bytes it holds.

    The checksum is checked when ``xxhash`` is installed and passed over when
    it is not, because in Python it costs more than the decoding does. Passed
    over, a damaged block is caught only if the damage breaks the decoder's
    own rules - a byte flipped among the literals comes through as data.
    """
    body = block[8:]
    if _xxh64_fast is not None and _xxh64_fast(body) != int.from_bytes(block[:8], "big"):
        raise errors.FormatError(
            "an LZ4 block does not match the checksum stored in front of it, "
            "so the file is damaged there"
        )
    if _lz4_fast is None:
        return _lz4(body, size)
    try:
        out = bytes(_lz4_fast(body, uncompressed_size=size))
    except LZ4BlockError as exc:
        raise errors.FormatError(f"an LZ4 block would not decode: {exc}") from None
    if len(out) != size:
        raise errors.FormatError(f"an LZ4 block gave {len(out)} bytes where {size} were promised")
    return out


def _old(block: bytes, size: int) -> bytes:
    """One pre-2005 ROOT block, which is deflate with nothing wrapped round it.

    ROOT of that age carried its own copy of the classic PKZIP inflate, and
    what it wrote is the bare deflate stream - the same bytes zlib produces,
    without zlib's two-byte header and trailing checksum. That is what a
    negative window size asks :mod:`zlib` for.
    """
    try:
        out = zlib.decompress(block, -zlib.MAX_WBITS)
    except zlib.error as exc:
        raise errors.FormatError(f"a pre-2005 block would not inflate: {exc}") from None
    if len(out) != size:
        raise errors.FormatError(
            f"a pre-2005 block gave {len(out)} bytes where {size} were promised"
        )
    return out


def decompress(data: bytes, size: int) -> bytes:
    """The ``size`` bytes that ``data``'s blocks were made from."""
    out = bytearray()
    pos = 0
    while len(out) < size:
        if pos + HEADER > len(data):
            raise errors.FormatError(
                f"the compressed object ran out after {len(out)} of {size} bytes"
            )
        tag = data[pos : pos + 2]
        packed = int.from_bytes(data[pos + 3 : pos + 6], "little")
        unpacked = int.from_bytes(data[pos + 6 : pos + 9], "little")
        block = data[pos + HEADER : pos + HEADER + packed]
        if len(block) != packed:
            raise errors.FormatError(
                f"a block says it is {packed} bytes and only {len(block)} are here"
            )
        pos += HEADER + packed

        if tag == b"ZL":
            out += zlib.decompress(block)
        elif tag == b"CS":
            out += _old(block, unpacked)
        elif tag == b"XZ":
            out += _lzma().decompress(block)
        elif tag == b"L4":
            out += _unpack_lz4(block, unpacked)
        elif tag == b"ZS":
            out += _zstd(block, unpacked)
        else:
            raise errors.UnsupportedFeatureError(
                f"this file is compressed with {algorithm(tag)}, which this reader does not "
                f"undo; rewrite it with hadd, which will give you one of zlib, lzma, lz4 "
                f"and zstd, and all four are read here"
            )
    if len(out) != size:
        raise errors.FormatError(
            f"decompressing gave {len(out)} bytes where {size} were promised"
        )
    return bytes(out)
