"""C's ``memcpy`` and ``memset``, as a macro's bitwise compare reaches them.

``memcpy(&lx, &x, sizeof(x))`` - the idiom ROOT's test headers use to ask whether
two reals are bitwise the same - copies the bytes of ``x`` into ``lx``, and a
translated call of it lands here with the cell ``&lx`` made and ``x`` as it is.
What C would do with a pointer's bytes this does with the value's: a cell
receives the bytes as the integer it holds, a buffer as the bytes it is, and a
value's bytes are its own width, little-endian as the machine C ran on had them.
"""

from __future__ import annotations

import struct
from typing import Any

import numpy as np

from ...cppstd.buffers import CharBuffer
from ...cppstd.cells import Cell, ItemRef

__all__ = ["memcpy", "memset"]


def _held(value: Any) -> Any:
    """What a cell or a reference holds - the value itself for everything else."""
    if isinstance(value, (Cell, ItemRef)):
        return value.value
    return value


def _bytes_of(value: Any, count: int) -> bytes:
    """``count`` bytes of ``value`` as C lays them out: little-endian, the width it has."""
    value = _held(value)
    if isinstance(value, bytes | bytearray):
        copied = bytes(value)
        return copied[:count].ljust(count, b"\0")
    if isinstance(value, np.integer | np.floating):
        raw: bytes = value.tobytes()
        return raw[:count].ljust(count, b"\0")
    if isinstance(value, float):
        return struct.pack("<d", value)[:count].ljust(count, b"\0")
    if isinstance(value, bool):
        return int(value).to_bytes(count, "little")
    if isinstance(value, int):
        width = max(count, (value.bit_length() + 7) // 8 or 1)
        return value.to_bytes(width, "little")[:count].ljust(count, b"\0")
    if isinstance(value, str):
        return value.encode()[:count].ljust(count, b"\0")
    raise TypeError(
        f"memcpy of a {type(value).__name__}, which has no bytes this can speak for; copy "
        "a number, a string, a buffer or a cell's value instead"
    )


def _into(dest: Any, raw: bytes) -> None:
    """The copied bytes where ``dest`` points: a cell's integer, a buffer's bytes."""
    if isinstance(dest, Cell | ItemRef):
        dest.value = int.from_bytes(raw, "little")
    elif isinstance(dest, CharBuffer):
        dest[: len(raw)] = np.frombuffer(raw, dtype=np.uint8)
    elif isinstance(dest, bytearray):
        dest[: len(raw)] = raw
    else:
        raise TypeError(
            f"memcpy into a {type(dest).__name__}, which holds nothing this can write "
            "bytes into; pass the cell of a variable, a buffer or a bytearray instead"
        )


def memcpy(dest: Any, src: Any, count: int) -> Any:
    """``memcpy(dest, src, n)``: ``n`` bytes of ``src`` where ``dest`` points, ``dest`` back.

    The bytes are those of the value, little-endian at the width it has - the bytes
    ``sizeof`` counted - so a cell receiving them reads them as the integer it holds.
    """
    raw = _bytes_of(src, int(count))
    _into(dest, raw)
    return dest


def memset(dest: Any, byte: int, count: int) -> Any:
    """``memset(dest, byte, n)``: ``n`` copies of one byte where ``dest`` points, it back."""
    raw = bytes([int(byte) & 0xFF]) * int(count)
    _into(dest, raw)
    return dest
