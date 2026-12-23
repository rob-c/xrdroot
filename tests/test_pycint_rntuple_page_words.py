"""A page's bytes read as the words of the width a template's parameter gives.

``RColumnElement.hxx`` swaps a page's bytes element by element on a machine whose endianness
is not the file's, and names the word it swaps through ``RByteSwap<N>::value_type`` - a type
nothing in the program declares, whose width is the template's own parameter. These tests pin
what the ROOT dialect makes of that name: a cast to it is a view of the page at that width,
and a byte swap of a value read through a cell is the swap of the value the cell holds.
"""

from __future__ import annotations

import numpy as np
from pycxx.execute import run_source
from pycxx.std.cells import Cell

from xrdroot.pycint import ROOT, translate
from xrdroot.pyroot.ntuple.serialize import _swapped

#: ``CopyBswap``: the page's words read through the width name and written swapped back.
A_PAGE_SWAPPED_IN_PLACE = r"""
unsigned swapped(void *destination, const void *source, unsigned long count)
{
   unsigned *dst = reinterpret_cast<RByteSwap<4>::value_type *>(destination);
   const unsigned *src = reinterpret_cast<const RByteSwap<4>::value_type *>(source);
   for (unsigned long i = 0; i < count; ++i) {
      dst[i] = RByteSwap<4>::bswap(src[i]);
   }
   return dst[0];
}
"""


def test_the_word_a_page_is_swapped_in_is_the_type_the_width_names() -> None:
    """``RByteSwap<4>::value_type`` is ``unsigned int``: the cast is a view of the page's four
    bytes as one word, which is what makes the swap a swap of words and not of single bytes."""
    python = translate(A_PAGE_SWAPPED_IN_PLACE, "swapped.C")
    assert "dst = reinterpreted(destination, 'unsigned int')" in python
    assert "src = reinterpreted(source, 'unsigned int')" in python


def test_a_page_is_swapped_where_it_lies_as_the_oracle_swaps_it() -> None:
    """The four bytes ROOT's ``RColumnElementEndian`` case packs - ``0x00010203`` read as a
    word - come back ``03 02 01 00``, because the page itself is what the view is."""
    page = bytearray(b"\x03\x02\x01\x00")
    packed = bytearray(4)
    run_source(A_PAGE_SWAPPED_IN_PLACE, "swapped.C", (packed, page, 1), dialect=ROOT)
    assert bytes(packed) == b"\x00\x01\x02\x03"


def test_a_byte_swap_of_a_value_read_through_a_cell_is_the_swap_of_that_value() -> None:
    """``ByteSwapIfNecessary`` swaps ``*reinterpret_cast<T *>(&value)``, and the address of a
    value is its cell: what is swapped is what the cell holds, not the cell."""
    assert _swapped(2)(Cell(0x0102)) == 0x0201
    assert _swapped(4)(0x00010203) == 0x03020100
    assert int(_swapped(4)(np.uint32(0x00010203))) == 0x03020100


#: Widths ``Byteswap.hxx`` has no word for, and a width only the instantiation can give.
WIDTHS_WITH_NO_TYPE = r"""
void a(void *p) {
   RByteSwap<3>::value_type *q = reinterpret_cast<RByteSwap<3>::value_type *>(p);
   (void)q;
}
template <std::size_t N> void b(void *p)
{
   RByteSwap<N>::value_type *q = reinterpret_cast<RByteSwap<N>::value_type *>(p);
   (void)q;
}
"""


def test_a_width_byteswap_has_no_word_for_stays_a_name_the_translator_cannot_place() -> None:
    """``RByteSwap`` has a word for 1, 2, 4 and 8 bytes and no other, and a width that is a
    template's own parameter cannot be one until the instantiation gives it a number: both
    stay the name the program wrote rather than a width nobody's type could be."""
    python = translate(WIDTHS_WITH_NO_TYPE, "widths.C")
    assert "q = p" in python  # no view: neither width names a word here
    assert "reinterpreted" not in python
