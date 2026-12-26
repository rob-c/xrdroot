"""``ROOT::RCompressionSetting`` and ``ROOT::CompressionSettings``: how ROOT names a compression.

A setting is one number, ``algorithm * 100 + level``: ``101`` is zlib at
level 1, ``505`` zstd at level 5. ``RCompressionSetting`` names the
algorithms, the levels and the settings ROOT recommends, and
``CompressionSettings`` spells a setting from an algorithm and a level, so a
script that says ``RCompressionSetting.EDefaults.kUseAnalysis`` writes what
it would have written with ROOT.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "RCompressionSetting",
    "CompressionSettings",
    "R__zipMultipleAlgorithm",
    "R__getCompressionAlgorithm",
    "R__unzip_header",
]

#: What ``AlgorithmToString`` calls each algorithm; any other is undefined.
NAMES = {1: "zlib", 2: "LZMA", 3: "Old compression algorithm", 4: "lz4", 5: "zstd"}


class RCompressionSetting:
    """``ROOT::RCompressionSetting``: the names of ROOT's algorithms, levels and settings."""

    class EDefaults:
        """The settings ROOT recommends, whole: ``kUseAnalysis`` is LZ4 at level 4."""

        EValues: Any
        kUseGlobal = 0
        kUseCompiledDefault = 101
        kUseAnalysis = 404
        kUseGeneralPurpose = 505
        kUseSmallest = 207

    class ELevel:
        """The levels: ``kDefaultZSTD`` is the one ``505`` uses."""

        EValues: Any
        kInherit = -1
        kUncompressed = 0
        kUseMin = 1
        kDefaultZLIB = 1
        kDefaultLZ4 = 4
        kDefaultZSTD = 5
        kDefaultOld = 6
        kDefaultLZMA = 7

    class EAlgorithm:
        """The algorithms, by the number a setting carries in its hundreds."""

        EValues: Any
        kInherit = -1
        kUseGlobal = 0
        kZLIB = 1
        kLZMA = 2
        kOldCompressionAlgo = 3
        kLZ4 = 4
        kZSTD = 5
        kUndefined = 6

    #: ROOT's ``Compression.h`` nests ``enum EValues`` inside the struct of the same name, so
    #: ``EAlgorithm::EValues::kZLIB`` is C++ as well as ``EAlgorithm::kZLIB``; the enumerators
    #: are the ones above, reached by the second name.
    EAlgorithm.EValues = EAlgorithm
    ELevel.EValues = ELevel
    EDefaults.EValues = EDefaults

    @staticmethod
    def AlgorithmToString(algorithm: Any) -> str:
        return NAMES.get(int(algorithm), "Undefined compression algorithm")

    @staticmethod
    def AlgorithmFromCompressionSettings(settings: Any) -> int:
        return min(RCompressionSetting.EAlgorithm.kUndefined, int(settings) // 100)


def CompressionSettings(algorithm: Any, level: Any) -> int:
    """``ROOT::CompressionSettings``: a setting from its algorithm and level.

    The level is kept within 0 to 99 and an algorithm past the last ROOT
    knows is the global default's 0, as ROOT has it; one below zero is
    taken as it is, as ROOT takes it.
    """
    kept = max(0, min(int(level), 99))
    number = int(algorithm)
    if number >= RCompressionSetting.EAlgorithm.kUndefined:
        number = 0
    return number * 100 + kept


#: ``RZip.h``'s header: a two-letter signature, the method, then the compressed and the
#: uncompressed size, each three bytes little-endian.
HDRSIZE = 9
#: The zlib method byte a block's header carries for deflate.
Z_DEFLATED = 8
#: The two letters each algorithm writes, and the method byte after them.
SIGNATURES = {"zlib": b"ZL", "old": b"CS", "lzma": b"XZ", "lz4": b"L4", "zstd": b"ZS"}
#: The method byte each tagged block has; LZ4 accepts any byte, so it is checked apart.
_HEADER_METHODS = {b"ZL": Z_DEFLATED, b"CS": Z_DEFLATED, b"XZ": 0, b"ZS": 1}
#: The small set ``R__zipMultipleAlgorithm`` names, by the number ``EAlgorithm`` gives it.
ALGORITHMS = {
    RCompressionSetting.EAlgorithm.kZLIB: "zlib",
    RCompressionSetting.EAlgorithm.kLZMA: "lzma",
    RCompressionSetting.EAlgorithm.kOldCompressionAlgo: "old",
    RCompressionSetting.EAlgorithm.kLZ4: "lz4",
    RCompressionSetting.EAlgorithm.kZSTD: "zstd",
}


def R__zipMultipleAlgorithm(
    cxlevel: int, srcsize: Any, source: Any, tgtsize: Any, target: Any, irep: Any,
    algorithm: Any,
) -> None:
    """``R__zipMultipleAlgorithm(level, &srcsize, src, &tgtsize, tgt, &irep, algo)``.

    ROOT's own zipper: what it wrote is a nine-byte header and the compressed bytes, handed
    to ``tgt`` where it lies, with at most ``*tgtsize`` bytes to use. ``*irep`` is how many
    bytes were written - zero when the compression did not fit, which is how a caller knows
    to store the object raw. The sizes are ``int*`` in C, so they arrive as cells.
    """
    from ... import compression

    irep.value = 0
    size = int(srcsize.value)
    room = int(tgtsize.value)
    # ROOT's own guards: too little to be worth a header, no room for one, no level.
    if size < 1 + HDRSIZE + 1 or room <= HDRSIZE or int(cxlevel) <= 0:
        return
    named = _algorithm_name(algorithm)
    packed = _packed_block(compression, named, int(cxlevel), _bytes_of(source, size))
    if len(packed) > room:
        return
    _store(target, packed)
    irep.value = len(packed)


def _algorithm_name(algorithm: Any) -> str:
    """The algorithm a call names, ``kUseGlobal`` being whichever ROOT's global one is (zlib)."""
    number = int(algorithm)
    return ALGORITHMS.get(number, "zlib")


def _bytes_of(source: Any, size: int) -> bytes:
    """The ``size`` bytes a ``char *`` points at, as Python's own."""
    import numpy as np

    whole: bytes = np.asarray(source[:size], dtype=np.uint8).tobytes()
    return whole


def _packed_block(compression: Any, named: str, level: int, data: bytes) -> bytes:
    """One ROOT block: the signature, the method, the two sizes, then the compressed bytes."""
    if named == "old":
        body: bytes = compression.old_block(data, level)
        return SIGNATURES["old"] + bytes([Z_DEFLATED]) + _sizes(body, data) + body
    packed: bytes = compression.compress(data, named, level)
    return packed


def _sizes(packed: bytes, data: bytes) -> bytes:
    """The two three-byte little-endian sizes a block's header carries."""
    return len(packed).to_bytes(3, "little") + len(data).to_bytes(3, "little")


#: Reverse map from ROOT's 2-byte compressed block magic to ``RCompressionSetting::EAlgorithm``.
_SIG_TO_ALGO = {
    b"ZL": RCompressionSetting.EAlgorithm.kZLIB,
    b"XZ": RCompressionSetting.EAlgorithm.kLZMA,
    b"CS": RCompressionSetting.EAlgorithm.kOldCompressionAlgo,
    b"L4": RCompressionSetting.EAlgorithm.kLZ4,
    b"ZS": RCompressionSetting.EAlgorithm.kZSTD,
}


def _raw_bytes(buf: Any, size: int) -> bytes:
    """The first ``size`` bytes of ``buf``, whether a Python buffer, array, Cell or str."""
    import numpy as np

    if size <= 0:
        return b""
    if isinstance(buf, (bytes, bytearray, memoryview)):
        return bytes(buf)[:size]
    if isinstance(buf, str):
        return buf.encode("latin-1")[:size]
    if isinstance(buf, np.ndarray):
        return bytes(buf.astype(np.uint8, copy=False).tobytes())[:size]
    if hasattr(buf, "value"):
        return bytes(np.array(buf.value, dtype=np.int8).tobytes())[:size]
    return _bytes_of(buf, size)


def R__unzip_header(srcsize: Any, source: Any, tgtsize: Any) -> int:
    """``R__unzip_header(&srcsize, header, &tgtsize)``: read one ROOT block header.

    ``srcsize`` becomes the header's nine bytes plus the packed body's length, and
    ``tgtsize`` the length the block held before compressing. A signature or method
    that is not one of ROOT's five algorithms prints ROOT's error and answers ``1``,
    with both sizes set to zero; a good header answers ``0``.
    """
    fields = _unzip_header_fields(_raw_bytes(source, HDRSIZE))
    if fields is None:
        srcsize.value = 0
        tgtsize.value = 0
        raw = _raw_bytes(source, 2) + b"\0\0"
        import sys

        sys.stderr.write(f"Error R__unzip_header: error in header.  Values: {raw[0]:x}{raw[1]:x}\n")
        return 1
    srcsize.value, tgtsize.value = fields
    return 0


def _unzip_header_fields(header: bytes) -> tuple[int, int] | None:
    """``(source length, target length)`` of a ROOT block header, or ``None`` if invalid."""
    padded = header + b"\0" * 3
    if not (padded[:2] == SIGNATURES["lz4"] or padded[2] == _HEADER_METHODS.get(padded[:2], -1)):
        return None
    source = HDRSIZE + (padded[3] | padded[4] << 8 | padded[5] << 16)
    target = padded[6] | padded[7] << 8 | padded[8] << 16
    return source, target


def R__getCompressionAlgorithm(buf: Any, size: Any) -> int:
    """``R__getCompressionAlgorithm(buf, size)``: algorithm enum from a compressed page header."""
    from ...compression import HEADER

    raw = _raw_bytes(buf, int(size))
    if len(raw) < HEADER:
        return RCompressionSetting.EAlgorithm.kUseGlobal
    return _SIG_TO_ALGO.get(raw[:2], RCompressionSetting.EAlgorithm.kUseGlobal)


def _store(target: Any, packed: bytes) -> None:
    """``packed`` written where ``target`` points, in one go, as C writes its bytes."""
    import numpy as np

    target[: len(packed)] = np.frombuffer(packed, dtype=np.uint8).view(np.int8)
