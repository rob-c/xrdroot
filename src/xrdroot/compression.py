"""ROOT's block compression, both ways.

A compressed ROOT object is a run of blocks, each with a nine-byte header
saying which algorithm made it and how long it is either way. Blocks are at
most 16 MB, so a large basket is several of them back to back.

zlib and lzma come from the standard library, and so does the pre-2005 ROOT
algorithm, which turns out to be deflate with the wrapper left off. LZ4 is
decoded and encoded here, in Python, because there is no LZ4 in the standard
library and a physics file should not need a wheel - it is a small format,
and this is a small decoder and a small, honest encoder. When the ``lz4``
extra is installed its C codec does the same work many times faster, and the
Python one stays behind as the fallback that always works. zstd is used from
the standard library on Python 3.14 and later, or from the ``zstandard``
package if it happens to be installed, and is otherwise refused by name
rather than guessed at.

Writing an LZ4 block also means writing the XXH64 checksum ROOT stores in
front of it, so XXH64 is here too - and the test suite checks it against
checksums ROOT itself computed, stored in the LZ4 blocks of a donor file.
The ``xxhash`` package, which comes with the ``lz4`` extra, computes the same
number in C; with it installed the checksum is cheap enough to check on the
way in as well, so a damaged LZ4 block is refused instead of decoded.
"""

from __future__ import annotations

import zlib
from collections.abc import Callable
from typing import Any

#: ``lzma`` is imported where a block needs it: it compiles 66 ms of tables, and most files
#: are zlib or zstd.
from .errors import FormatError, UnsupportedFeatureError

__all__ = ["decompress", "compress", "algorithm", "spelled", "CODES", "old_block"]


def _lzma() -> Any:
    """The ``lzma`` module, imported the first time a block uses it."""
    import lzma

    return lzma


HEADER = 9
#: The most a single block may hold: its lengths are three-byte fields.
BLOCK = 0xFFFFFF
#: The number ROOT files carry for each algorithm, in the header's fCompress.
CODES = {"zlib": 1, "lzma": 2, "lz4": 4, "zstd": 5}
#: The algorithm a setting such as ``101`` names in its hundreds: 0, ROOT's
#: global default, is zlib, as is 1.
NUMBERED = {0: "zlib", 1: "zlib", 2: "lzma", 4: "lz4", 5: "zstd"}
#: What each algorithm is asked for when the caller does not say. zlib's one is
#: ROOT's: ``TFile``'s default compression is 101, which is zlib at level 1 - the
#: cheapest setting that still compresses, and the one a written file's header
#: has to agree with.
LEVELS = {"zlib": 1, "lzma": 6, "lz4": 1, "zstd": 3}
TAGS = {"zlib": b"ZL", "lzma": b"XZ", "lz4": b"L4", "zstd": b"ZS"}
#: The method byte each writer puts third in the block header, matching what
#: ROOT writes: zlib says 8 (deflate), lzma says 0, lz4 and zstd say 1.
METHODS = {"zlib": 8, "lzma": 0, "lz4": 1, "zstd": 1}
#: What each tag in the block header means, for messages and for refusing well.
NAMES = {
    b"ZL": "zlib",
    b"XZ": "lzma",
    b"L4": "lz4",
    b"ZS": "zstd",
    b"CS": "the pre-2005 ROOT algorithm",
}


def spelled(codes: int) -> tuple[str | None, int | None]:
    """The algorithm and level of one of ROOT's settings, ``algorithm * 100 + level``.

    Level zero stores raw whatever the algorithm, so it comes back as no
    algorithm at all.
    """
    level = codes % 100
    if level == 0:
        return None, None
    return NUMBERED.get(codes // 100, "zlib"), level


def algorithm(data: bytes) -> str:
    """The name of whatever compressed ``data``, for a message or a report."""
    return NAMES.get(bytes(data[:2]), "an unknown algorithm")


try:  # pragma: no cover - depends on the interpreter and an optional extra
    from compression.zstd import decompress as _unzstd

    def _zstd(block: bytes, size: int) -> bytes:
        return bytes(_unzstd(block))

except ImportError:  # pragma: no cover - before 3.14, where zstandard fills in
    try:
        from zstandard import ZstdDecompressor

        def _zstd(block: bytes, size: int) -> bytes:
            return bytes(ZstdDecompressor().decompress(block, max_output_size=size))

    except ImportError:

        def _zstd(block: bytes, size: int) -> bytes:
            raise UnsupportedFeatureError(
                "this file is zstd-compressed, which needs Python 3.14 or the zstandard "
                "package: pip install zstandard, or ask for the file written another way"
            )


try:  # pragma: no cover - depends on the interpreter and an optional extra
    from compression.zstd import compress as _std_zstd

    def _zstd_pack(block: bytes, level: int) -> bytes:
        return bytes(_std_zstd(block, level))

except ImportError:  # pragma: no cover - before 3.14, where zstandard fills in
    try:
        from zstandard import ZstdCompressor

        def _zstd_pack(block: bytes, level: int) -> bytes:
            return bytes(ZstdCompressor(level=level).compress(block))

    except ImportError:

        def _zstd_pack(block: bytes, level: int) -> bytes:
            raise UnsupportedFeatureError(
                "writing zstd needs Python 3.14 or the zstandard package: "
                "pip install zstandard, or write with zlib, lzma or lz4 instead"
            )


try:  # pragma: no cover - depends on the optional lz4 extra
    from lz4.block import LZ4BlockError
    from lz4.block import compress as _lz4_fast_pack
    from lz4.block import decompress as _lz4_fast
except ImportError:  # pragma: no cover - the Python codec below fills in
    _lz4_fast = _lz4_fast_pack = LZ4BlockError = None

#: XXH64 in C, when the ``xxhash`` package is there to provide it.
_xxh64_fast: Callable[[bytes], int] | None
try:  # pragma: no cover - depends on the optional lz4 extra
    import xxhash as _xxhash

    _xxh64_fast = _xxhash.xxh64_intdigest
except ImportError:  # pragma: no cover - the Python XXH64 below fills in
    _xxh64_fast = None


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
        raise FormatError("an LZ4 block ends in the middle of a sequence") from None
    if len(out) != size:
        raise FormatError(f"an LZ4 block gave {len(out)} bytes where {size} were promised")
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
        raise FormatError(f"an LZ4 match points {-start} bytes before the block")
    if offset >= length:
        out += out[start : start + length]
        return
    for index in range(start, start + length):
        out.append(out[index])


#: The five prime constants XXH64 is built from, straight from its definition.
_P1, _P2, _P3, _P4, _P5 = (
    0x9E3779B185EBCA87,
    0xC2B2AE3D27D4EB4F,
    0x165667B19E3779F9,
    0x85EBCA77C2B2AE63,
    0x27D4EB2F165667C5,
)
_M64 = (1 << 64) - 1


def _rot(x: int, r: int) -> int:
    return ((x << r) | (x >> (64 - r))) & _M64


def _xxh64(data: bytes) -> int:
    """The XXH64 of ``data``, seed zero - the checksum ROOT stores with LZ4.

    Pure Python and verified in the test suite against checksums ROOT itself
    computed, so an LZ4 block written here carries the same eight bytes ROOT
    would have put there. The work is split the way the definition splits it:
    thirty-two-byte stripes through four lanes, then the tail, then the final
    mix that spreads every bit across the result.
    """
    length = len(data)
    if length >= 32:
        acc, pos = _xxh64_stripes(data)
    else:
        acc, pos = _P5, 0
    acc = _xxh64_tail(data, pos, (acc + length) & _M64)
    return _xxh64_avalanche(acc)


def _xxh64_round(lane: int, value: int) -> int:
    """One lane's step: fold eight bytes of input into its running value."""
    return (_rot((lane + value * _P2) & _M64, 31) * _P1) & _M64


def _xxh64_stripes(data: bytes) -> tuple[int, int]:
    """Every whole thirty-two-byte stripe, as four lanes merged into one.

    Returns the merged accumulator and where the stripes stopped, which is
    where the tail begins.
    """
    v1, v2, v3, v4 = (_P1 + _P2) & _M64, _P2, 0, (-_P1) & _M64
    stop = len(data) - len(data) % 32
    for pos in range(0, stop, 32):
        lanes = int.from_bytes(data[pos : pos + 32], "little")
        v1 = _xxh64_round(v1, lanes & _M64)
        v2 = _xxh64_round(v2, (lanes >> 64) & _M64)
        v3 = _xxh64_round(v3, (lanes >> 128) & _M64)
        v4 = _xxh64_round(v4, lanes >> 192)
    acc = (_rot(v1, 1) + _rot(v2, 7) + _rot(v3, 12) + _rot(v4, 18)) & _M64
    for lane in (v1, v2, v3, v4):
        acc = ((acc ^ _xxh64_round(0, lane)) * _P1 + _P4) & _M64
    return acc, stop


def _xxh64_tail(data: bytes, pos: int, acc: int) -> int:
    """What is left after the stripes: eight bytes at a time, then four, then one."""
    length = len(data)
    while pos + 8 <= length:
        lane = int.from_bytes(data[pos : pos + 8], "little")
        acc = (_rot(acc ^ _xxh64_round(0, lane), 27) * _P1 + _P4) & _M64
        pos += 8
    if pos + 4 <= length:
        lane = int.from_bytes(data[pos : pos + 4], "little")
        acc = (_rot(acc ^ (lane * _P1) & _M64, 23) * _P2 + _P3) & _M64
        pos += 4
    for byte in data[pos:]:
        acc = (_rot(acc ^ (byte * _P5) & _M64, 11) * _P1) & _M64
    return acc


def _xxh64_avalanche(acc: int) -> int:
    """The final mix, so that a one-bit change in the input moves them all."""
    acc = ((acc ^ (acc >> 33)) * _P2) & _M64
    acc = ((acc ^ (acc >> 29)) * _P3) & _M64
    return acc ^ (acc >> 32)


def _checksum(body: bytes) -> int:
    """XXH64 of ``body``, in C when ``xxhash`` is installed and in Python if not."""
    if _xxh64_fast is None:
        return _xxh64(body)
    return _xxh64_fast(body)


def _extend(out: bytearray, value: int) -> None:
    """The 255-a-byte continuation LZ4 uses once a length nibble hits 15."""
    value -= 15
    while value >= 255:
        out.append(255)
        value -= 255
    out.append(value)


def _lz4_pack(src: bytes) -> bytes:
    """One LZ4 block, greedily: take the most recent match of four bytes or
    more within the 65535-byte window, or fall through to a literal.

    The format's own end rules are what the two limits below are for: the
    last five bytes are always literals, and no match may begin within twelve
    bytes of the end. Greedy matching does not always find what the reference
    encoder finds, but every block it makes is a valid one, and the decoder
    above - and any other LZ4 - undoes it exactly.
    """
    n = len(src)
    out = bytearray()
    recent: dict[bytes, int] = {}
    anchor = pos = 0
    while pos < n - 12:
        seq = src[pos : pos + 4]
        found = recent.get(seq)
        recent[seq] = pos
        if found is None or pos - found > 0xFFFF:
            pos += 1
            continue
        length = _lz4_reach(src, found, pos)
        _lz4_sequence(out, src[anchor:pos], pos - found, length)
        pos += length
        anchor = pos
    _lz4_sequence(out, src[anchor:])
    return bytes(out)


def _lz4_reach(src: bytes, found: int, pos: int) -> int:
    """How far the four bytes matched at ``found`` keep matching at ``pos``,
    stopping short of the five bytes at the end that must stay literals."""
    limit = len(src) - 5
    length = 4
    while pos + length < limit and src[found + length] == src[pos + length]:
        length += 1
    return length


def _lz4_sequence(out: bytearray, literals: bytes, offset: int = 0, length: int = 0) -> None:
    """One LZ4 sequence: a token, the literals, and - unless this is the last
    sequence, which has no match - the distance back and the match length."""
    count = len(literals)
    extra = length - 4 if offset else 0
    out.append((min(count, 15) << 4) | min(extra, 15))
    if count >= 15:
        _extend(out, count)
    out += literals
    if not offset:
        return
    out += offset.to_bytes(2, "little")
    if extra >= 15:
        _extend(out, extra)


def _pack_lz4(chunk: bytes, level: int) -> bytes:
    """One chunk as the body of a ROOT LZ4 block: checksum, then the block.

    With the ``lz4`` extra this is the reference encoder, which at level four
    and up switches to its high-compression mode the way ROOT does; without
    it, the greedy encoder above, which knows no levels. Either way the block
    is raw LZ4 with no size in front - ROOT keeps the size in its own header.
    """
    if _lz4_fast_pack is None:
        body = _lz4_pack(chunk)
    elif level >= 4:
        body = _lz4_fast_pack(chunk, mode="high_compression", compression=level, store_size=False)
    else:
        body = _lz4_fast_pack(chunk, store_size=False)
    return _checksum(body).to_bytes(8, "big") + body


def _unpack_lz4(block: bytes, size: int) -> bytes:
    """One ROOT LZ4 block, checksum first, back to the ``size`` bytes it holds.

    The checksum is checked when ``xxhash`` is installed and passed over when
    it is not, because in Python it costs more than the decoding does. Passed
    over, a damaged block is caught only if the damage breaks the decoder's
    own rules - a byte flipped among the literals comes through as data.
    """
    body = block[8:]
    if _xxh64_fast is not None and _xxh64_fast(body) != int.from_bytes(block[:8], "big"):
        raise FormatError(
            "an LZ4 block does not match the checksum stored in front of it, "
            "so the file is damaged there"
        )
    if _lz4_fast is None:
        return _lz4(body, size)
    try:
        out = bytes(_lz4_fast(body, uncompressed_size=size))
    except LZ4BlockError as exc:
        raise FormatError(f"an LZ4 block would not decode: {exc}") from None
    if len(out) != size:
        raise FormatError(f"an LZ4 block gave {len(out)} bytes where {size} were promised")
    return out


#: The smallest dictionary liblzma takes, which ROOT's quarter of a small block is raised to.
LZMA_DICT_MIN = 4096
#: ``ZSTD_maxCLevel``: zstd's highest level, which it holds a higher one to.
ZSTD_MAX_LEVEL = 22
#: The highest level each algorithm's own library takes, which ROOT clips a
#: setting to when it hands it on: ``TFile::SetCompressionLevel(101)`` keeps the
#: level the caller gave, capped at 99, so the setting 199 it stores - zlib at
#: level 99 - packs at level 9, and a file says 199 while its blocks are level 9.
TOP_LEVEL = {"zlib": 9, "lzma": 9, "lz4": 12, "zstd": ZSTD_MAX_LEVEL}


def _packed(chunk: bytes, algorithm: str, level: int) -> bytes:
    """One block's bytes, before ROOT's header, as ``R__zip`` would have packed them."""
    level = min(level, TOP_LEVEL[algorithm])
    if algorithm == "zlib":
        return zlib.compress(chunk, level)
    if algorithm == "lzma":
        dictionary = max(len(chunk) // 4, LZMA_DICT_MIN)
        module = _lzma()
        filters = [{"id": module.FILTER_LZMA2, "preset": level, "dict_size": dictionary}]
        packed: bytes = module.compress(
            chunk, format=module.FORMAT_XZ, check=module.CHECK_CRC32, filters=filters
        )
        return packed
    if algorithm == "lz4":
        return _pack_lz4(chunk, level)
    return _zstd_pack(chunk, min(2 * level, ZSTD_MAX_LEVEL))


def compress(data: bytes, algorithm: str = "zlib", level: int | None = None) -> bytes:
    """``data`` as ROOT-framed blocks, ready to sit behind a key.

    Whether the result is worth using is the caller's call: ROOT stores an
    object raw when compressing it did not make it smaller, and the writer
    here does the same by comparing lengths.

    Each algorithm is asked what ROOT's ``R__zip`` asks it, so the bytes are
    ROOT's own given the same library: zlib at the level; LZ4's fast mode
    below level four and its high-compression mode from there; zstd at twice
    the level; and xz with a CRC32 check and a dictionary a quarter of the
    block. LZ4 1.10 compresses differently from earlier versions in its fast
    mode, so there the bytes are ROOT's only with the library ROOT has. A
    level past what an algorithm takes is clipped to the top of its range,
    as ROOT clips it - so 199, which is what ``SetCompressionLevel(101)``
    leaves behind, packs at zlib's level 9 while the file still says 199.
    """
    if algorithm not in TAGS:
        raise ValueError(f"algorithm must be one of {', '.join(TAGS)}, not {algorithm!r}")
    if level is None:
        level = LEVELS[algorithm]
    out = bytearray()
    for start in range(0, len(data), BLOCK) or (0,):
        chunk = data[start : start + BLOCK]
        packed = _packed(chunk, algorithm, level)
        out += TAGS[algorithm]
        out.append(METHODS[algorithm])
        out += len(packed).to_bytes(3, "little")
        out += len(chunk).to_bytes(3, "little")
        out += packed
    return bytes(out)


def old_block(data: bytes, level: int = 9) -> bytes:
    """A pre-2005 ROOT block's body: the bare deflate stream, with nothing wrapped round it.

    ROOT of that age wrote ``CS``, the method byte and then what its own PKZIP compression
    produced - the same deflate zlib makes when the two-byte header and the trailing
    checksum are left off, which a negative window size asks it for. Only
    ``R__zipMultipleAlgorithm`` writes one; a file this kit writes never does.
    """
    packer = zlib.compressobj(min(level, 9), zlib.DEFLATED, -zlib.MAX_WBITS)
    return packer.compress(data) + packer.flush()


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
        raise FormatError(f"a pre-2005 block would not inflate: {exc}") from None
    if len(out) != size:
        raise FormatError(f"a pre-2005 block gave {len(out)} bytes where {size} were promised")
    return out


def decompress(data: bytes, size: int) -> bytes:
    """The ``size`` bytes that ``data``'s blocks were made from."""
    out = bytearray()
    pos = 0
    while len(out) < size:
        if pos + HEADER > len(data):
            raise FormatError(f"the compressed object ran out after {len(out)} of {size} bytes")
        tag = data[pos : pos + 2]
        packed = int.from_bytes(data[pos + 3 : pos + 6], "little")
        unpacked = int.from_bytes(data[pos + 6 : pos + 9], "little")
        block = data[pos + HEADER : pos + HEADER + packed]
        if len(block) != packed:
            raise FormatError(f"a block says it is {packed} bytes and only {len(block)} are here")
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
            raise UnsupportedFeatureError(
                f"this file is compressed with {algorithm(tag)}, which this reader does not "
                f"undo; rewrite it with hadd, which will give you one of zlib, lzma, lz4 "
                f"and zstd, and all four are read here"
            )
    if len(out) != size:
        raise FormatError(f"decompressing gave {len(out)} bytes where {size} were promised")
    return bytes(out)
