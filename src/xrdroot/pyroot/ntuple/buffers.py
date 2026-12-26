"""Reading and filling the C buffers a translated macro hands a library.

A macro's ``char`` array, a ``Cell`` around one byte and a NumPy view are all
the same memory to C. ROOT's raw-file readers write bytes through such buffers
and its writers read bytes from them, so both directions are kept here rather
than in any one file class.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.cells import Cell


def _buffer_bytes(held: Any, nbytes: int) -> bytes:
    """``nbytes`` bytes of a C buffer a translated macro hands over: a cell, an array, a view.

    A ``char`` cell is how a macro passes one byte - ``WriteBlob(&blob, 1, 1)`` - and an
    ``std::make_unique<unsigned char[]>`` is an array; both are read here as the bytes they
    are, without copying more than the call says was written.
    """
    if isinstance(held, Cell):
        return bytes([int(held.value) & 0xFF]) * nbytes if nbytes == 1 else bytes(nbytes)
    if isinstance(held, (bytes, bytearray, memoryview)):
        return bytes(held[:nbytes])
    whole = getattr(held, "tobytes", None)
    if whole is not None:
        return bytes(whole())[:nbytes]
    try:
        return memoryview(held)[:nbytes].tobytes()
    except TypeError:
        # A list of numbers a program built: the bytes its values stand for, as C reads them.
        return bytes(int(value) & 0xFF for value in list(held)[:nbytes])


def _buffer_filled(held: Any, data: bytes) -> None:
    """Put ``data`` into a C buffer a macro hands over for reading into."""
    if isinstance(held, Cell):
        if data:
            held.value = int(data[0])
        return
    if isinstance(held, (bytearray, memoryview)):
        held[: len(data)] = data
        return
    view = memoryview(held)
    try:
        view[: len(data)] = data
    except (TypeError, ValueError):
        # A signed-char view of bytes written over: the numbers are the same.
        held[: len(data)] = np.frombuffer(data, dtype=np.uint8).view(np.int8).tolist()
