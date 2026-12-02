"""``memcpy`` and ``memset`` as a translated macro's bitwise compare reaches them.

ROOT's own test headers ask whether two reals are bitwise the same with
``memcpy(&lx, &x, sizeof(x))``, and a translated call of that lands here: the
bytes of the value into the cell of the variable. These are the pieces of that
idiom directly - the copy, the fill, the size a value answers for itself.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.cppstd.buffers import CharBuffer
from xrdroot.cppstd.cells import Cell
from xrdroot.pycxx.runtime.objects import sizeof_value
from xrdroot.pyroot.core.cmemory import memcpy, memset


def test_memcpy_lays_a_reals_bytes_into_a_cell() -> None:
    """A double's eight bytes, little-endian, are the integer the cell reads."""
    lx = Cell(0, "unsigned long long")
    assert memcpy(lx, 1.5, 8) is lx
    assert lx.value == 0x3FF8000000000000


def test_memcpy_of_a_cell_copies_the_value_the_cell_holds() -> None:
    """A source that is itself a cell - ``memcpy(&a, &b, 8)`` of two variables - is
    its held value."""
    held, into = Cell(5, "unsigned long long"), Cell(0, "unsigned long long")
    memcpy(into, held, 8)
    assert into.value == 5


def test_memcpy_into_a_buffer_writes_its_bytes() -> None:
    """A ``char`` buffer receives the bytes as they are, and a shorter copy leaves
    the rest of the count zero."""
    buffer = CharBuffer(4)
    memcpy(buffer, b"\x01\x02", 4)
    assert bytes(buffer) == b"\x01\x02\x00\x00"


def test_memcpy_of_a_numpy_scalar_copies_its_own_width() -> None:
    """A NumPy scalar's bytes are its dtype's, so a float32 copies four of them."""
    lx = Cell(0, "unsigned long long")
    memcpy(lx, np.float32(1.0), 4)
    assert lx.value == 0x3F800000


def test_memcpy_refuses_a_source_with_no_bytes_of_its_own() -> None:
    """A list is not one of C's objects; the refusal says what to copy instead."""
    with pytest.raises(TypeError, match="memcpy of a list"):
        memcpy(Cell(0, "unsigned long long"), [1, 2], 4)


def test_memcpy_refuses_a_destination_that_holds_nothing_writable() -> None:
    """A plain Python object is no cell, buffer or array; the refusal names them."""
    with pytest.raises(TypeError, match="memcpy into a dict"):
        memcpy({}, 1.5, 8)


def test_memset_fills_a_cells_bytes_with_one_byte() -> None:
    """``memset(&lx, 0xFF, 8)`` turns every byte of the cell to that byte."""
    lx = Cell(0, "unsigned long long")
    assert memset(lx, 0xFF, 8) is lx
    assert lx.value == 0xFFFFFFFFFFFFFFFF


def test_sizeof_value_answers_a_numpy_scalars_own_width() -> None:
    """The width the value carries is the width C's instantiation would say."""
    assert sizeof_value(np.float32(1.0)) == 4
    assert sizeof_value(np.float64(1.0)) == 8
    assert sizeof_value(np.int32(1)) == 4
    assert sizeof_value(np.uint8(1)) == 1


def test_sizeof_value_answers_a_plain_real_as_the_double_the_runtime_holds() -> None:
    """Every real the runtime holds is a C double: eight bytes."""
    assert sizeof_value(1.5) == 8


def test_sizeof_value_refuses_a_plain_integer_of_no_one_width() -> None:
    """A Python integer serves the ints of every width C++ has and is the size of
    none of them; the refusal says what to write instead."""
    with pytest.raises(TypeError, match="write the type out"):
        sizeof_value(3)


def test_memcpy_of_a_plain_int_copies_its_own_bytes() -> None:
    """A plain integer's bytes are its own width, little-endian, and a shorter count
    truncates them."""
    lx = Cell(0, "unsigned long long")
    memcpy(lx, 0x04030201, 4)
    assert lx.value == 0x04030201


def test_memcpy_of_a_bool_copies_the_int_c_promotes_it_to() -> None:
    """A bool is the int C would pass: one byte, and the count of bytes set."""
    lx = Cell(0, "unsigned long long")
    memcpy(lx, True, 1)
    assert lx.value == 1


def test_memcpy_of_a_string_copies_its_text_bytes() -> None:
    """A string's bytes are its text, truncated to the count and padded with NULs."""
    lx = Cell(0, "unsigned long long")
    memcpy(lx, "AB", 4)
    assert lx.value == 0x4241


def test_memset_into_a_bytearray_fills_its_bytes() -> None:
    """A bytearray receives the fill as its own bytes."""
    into = bytearray(4)
    memset(into, 0x41, 3)
    assert bytes(into) == b"AAA\x00"
