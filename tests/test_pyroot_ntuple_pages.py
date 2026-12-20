"""ROOT's page storage: a column element, and the sealing of a page and its unsealing.

A page crosses from a writer to a reader sealed: the elements packed as the column's
representation stores them, compressed when that makes them smaller, and ended by a
checksum when the writer asks for one. ``RPageSink::SealPage`` is the writing half and
``RPageSource::UnsealPage`` the reading half, and the two are each other's inverse - which
is what these tests check, with an element of their own so that the packing step is
visible.
"""

from __future__ import annotations

import pytest

from xrdroot.pyroot.ntuple import pages
from xrdroot.pyroot.ntuple.model import RException

#: A float kept as the top two bytes of it, as ``kReal16`` keeps one, but without the
#: half-precision arithmetic: what it tests is that the page is packed and unpacked.
_HALF = 16


class Halved(pages.RColumnElementBase):
    """``RColumnElement<float, kReal16>`` as this test needs it: the high half of the float."""

    def __init__(self) -> None:
        super().__init__(4, _HALF)

    def IsMappable(self) -> bool:
        return False

    def Pack(self, destination: object, source: object, count: object) -> None:
        for at in range(int(count)):
            destination[2 * at] = source[4 * at + 3]  # type: ignore[index]
            destination[2 * at + 1] = source[4 * at + 2]  # type: ignore[index]

    def Unpack(self, destination: object, source: object, count: object) -> None:
        for at in range(int(count)):
            destination[4 * at] = 0  # type: ignore[index]
            destination[4 * at + 1] = 0  # type: ignore[index]
            destination[4 * at + 2] = source[2 * at + 1]  # type: ignore[index]
            destination[4 * at + 3] = source[2 * at]  # type: ignore[index]

    def GetIdentifier(self) -> object:
        return pages.RColumnElementBase.RIdentifier(float, 9)


class Whole(pages.RColumnElementBase):
    """A float stored as the four bytes it is, as ``kReal32`` stores one and as ROOT's
    mappable pairs do: the page on disk is the memory a program holds."""

    def __init__(self) -> None:
        super().__init__(4, 32)

    def IsMappable(self) -> bool:
        return True

    def GetIdentifier(self) -> object:
        return pages.RColumnElementBase.RIdentifier(float, 8)


def _page(values: list[float], element: pages.RColumnElementBase) -> object:
    """A page of these floats, as an element of four bytes each holds them."""
    import struct

    buffer = bytearray(struct.pack(f"<{len(values)}f", *values))
    page = pages.RPage(buffer, pages.RPageAllocatorHeap(), 4, len(values))
    page.GrowUnchecked(len(values))
    return page


def _values(page: object) -> list[float]:
    import struct

    raw = bytes(page.GetBuffer())[: page.GetNBytes()]
    return list(struct.unpack(f"<{page.GetNElements()}f", raw))


def test_a_column_element_reports_the_bytes_a_page_of_it_takes() -> None:
    element = pages.RColumnElementBase(4, _HALF)
    assert element.GetSize() == 4
    assert element.GetBitsOnStorage() == _HALF
    assert element.GetPackedSize() == 2
    assert element.GetPackedSize(4) == 8


def test_a_column_element_told_no_width_stores_every_bit_of_its_bytes() -> None:
    assert pages.RColumnElementBase(8).GetBitsOnStorage() == 64


def test_a_column_element_that_is_not_mappable_says_so_and_the_base_one_does_too() -> None:
    assert pages.RColumnElementBase(4).IsMappable() is False
    assert Halved().IsMappable() is False


def test_two_column_elements_are_the_same_when_their_type_and_column_are() -> None:
    one = pages.RColumnElementBase.RIdentifier(float, 9)
    other = pages.RColumnElementBase.RIdentifier(float, 9)
    assert one == other
    assert one != pages.RColumnElementBase.RIdentifier(float, 8)
    assert one != pages.RColumnElementBase.RIdentifier(int, 9)


def test_a_sealed_page_unsealed_gives_back_the_values_it_was_sealed_from() -> None:
    element = Halved()
    sink = pages.RPageSink("ntuple", None)
    sealed = sink.SealPage(_page([1.5, -2.25, 3.75], element), element)
    source = pages.RPageSource("ntuple")
    page = source.UnsealPage(sealed, element).Unwrap()
    # The halves of these three are all zero, so a page of the top halves is the floats.
    assert _values(page) == [1.5, -2.25, 3.75]


def test_a_page_that_is_mappable_is_sealed_as_the_bytes_it_already_is() -> None:
    element = Whole()
    sink = pages.RPageSink("ntuple", None)
    sealed = sink.SealPage(_page([0.5, 1.5], element), element)
    source = pages.RPageSource("ntuple")
    assert _values(source.UnsealPage(sealed, element).Unwrap()) == [0.5, 1.5]


def test_a_page_whose_checksum_does_not_match_is_refused_rather_than_read() -> None:
    element = Whole()
    sink = pages.RPageSink("ntuple", None)
    sealed = sink.SealPage(_page([0.5, 1.5], element), element)
    assert sealed.GetHasChecksum() is True
    corrupted = bytearray(sealed.GetBuffer())
    corrupted[0] ^= 0xFF
    sealed.SetBuffer(corrupted)
    source = pages.RPageSource("ntuple")
    with pytest.raises(RException, match="checksum"):
        source.UnsealPage(sealed, element).Unwrap()


def test_a_page_of_the_same_value_over_and_over_is_stored_compressed() -> None:
    element = Whole()
    sink = pages.RPageSink("ntuple", _Compressed(101))
    sealed = sink.SealPage(_page([2.0] * 400, element), element)
    assert sealed.GetDataSize() < element.GetPackedSize(400)
    source = pages.RPageSource("ntuple")
    assert _values(source.UnsealPage(sealed, element).Unwrap()) == [2.0] * 400


def test_a_page_no_compression_setting_asked_for_is_stored_raw() -> None:
    element = Whole()
    sink = pages.RPageSink("ntuple", _Compressed(0))
    sealed = sink.SealPage(_page([2.0] * 400, element), element)
    assert sealed.GetDataSize() == element.GetPackedSize(400)


class _Compressed:
    """Write options as a page sink reads them: the compression setting, and checksums."""

    def __init__(self, setting: int, checksums: bool = True) -> None:
        self._setting, self._checksums = setting, checksums

    def GetCompression(self) -> int:
        return self._setting

    def GetEnablePageChecksums(self) -> bool:
        return self._checksums


def test_a_column_element_is_told_the_width_of_a_column_that_may_be_several() -> None:
    element = Halved()
    element.SetBitsOnStorage(_HALF)  # the width it already has is no change at all
    assert element.GetBitsOnStorage() == _HALF
    with pytest.raises(RException, match="cannot change bit width"):
        element.SetBitsOnStorage(12)


def test_a_column_with_no_range_refuses_one_as_roof_s_quantised_columns_do() -> None:
    element = pages.RColumnElementBase(4, 32)
    assert element.GetValueRange() is None
    with pytest.raises(RException, match="cannot change value range"):
        element.SetValueRange(0.0, 1.0)


def test_the_base_column_element_is_no_pair_and_says_so() -> None:
    with pytest.raises(RException, match="no column of its own"):
        pages.RColumnElementBase(4, 32).GetIdentifier()


def test_a_column_element_and_its_pair_print_as_what_they_are() -> None:
    assert repr(pages.RColumnElementBase(4, _HALF)) == (
        "<RColumnElementBase 4 bytes, 16 bits on storage>"
    )
    assert repr(pages.RColumnElementBase.RIdentifier(float, 9)) == (
        "<RIdentifier <class 'float'> as column 9>"
    )
    assert len({pages.RColumnElementBase.RIdentifier(float, 9)}) == 1


def test_the_buffers_a_page_is_packed_through_are_copied_byte_by_byte() -> None:
    element = pages.RColumnElementBase(1)
    source = bytearray(b"abc")
    destination = bytearray(3)
    element.Pack(destination, source, 3)
    assert destination == source
    back = bytearray(3)
    element.Unpack(back, destination, 3)
    assert back == source


def test_a_page_sink_says_which_write_options_it_was_made_with() -> None:
    options = _Compressed(0)
    sink = pages.RPageSink("ntuple", options)
    assert sink.GetWriteOptions() is options
    assert repr(sink) == "<RPageSink 'ntuple'>"


def test_a_page_sink_with_no_write_options_compresses_nothing_and_keeps_an_checksum() -> None:
    sink = pages.RPageSink("ntuple", None)
    sealed = sink.SealPage(_page([3.5], Whole()), Whole())
    assert sealed.GetDataSize() == 4
    assert sealed.GetHasChecksum() is True


def test_a_page_sealed_without_a_checksum_is_unsealed_without_one_being_checked() -> None:
    element = Whole()
    sink = pages.RPageSink("ntuple", _Compressed(0, checksums=False))
    sealed = sink.SealPage(_page([0.25, 0.75], element), element)
    assert sealed.GetHasChecksum() is False
    source = pages.RPageSource("ntuple")
    assert _values(source.UnsealPage(sealed, element).Unwrap()) == [0.25, 0.75]


def test_a_page_sink_that_is_given_no_element_refuses_to_seal_a_page() -> None:
    with pytest.raises(RException, match="sealed by a column element"):
        pages.RPageSink("ntuple", None).SealPage(_page([1.0], Whole()))


def test_the_dataset_of_a_page_sink_is_committed_by_the_sink_that_has_one() -> None:
    with pytest.raises(NotImplementedError, match="committed"):
        pages.RPageSink("ntuple", None).CommitDataset()


def test_a_column_handle_names_the_column_the_file_numbers() -> None:
    assert pages.RPageStorage.ColumnHandle_t().fPhysicalId == 0
    handle = pages.RPageStorage.ColumnHandle_t(3, "the column")
    assert (handle.fPhysicalId, handle.fColumn) == (3, "the column")


def test_a_page_source_holds_one_pool_and_one_allocator_of_its_own() -> None:
    source = pages.RPageSource("ntuple")
    assert source.fPagePool is source.fPagePool
    assert source.fPageAllocator is source.fPageAllocator
    assert isinstance(source.fPageAllocator, pages.RPageAllocatorHeap)


def test_a_page_is_byte_swapped_a_word_at_a_time_as_root_swaps_one() -> None:
    """``RByteSwap<N>::bswap`` reverses the ``N`` bytes of one element, and ``value_type`` is
    the ``N``-byte unsigned integer the page is read as - the pair ``RColumnElement.hxx``
    calls when the file's endianness is not the machine's."""
    import xrdroot.pyroot as ROOT

    swapped = ROOT.Internal.RByteSwap
    assert swapped[4].bswap(0x12345678) == 0x78563412
    assert swapped[2].bswap(0x1234) == 0x3412
    assert swapped[8].bswap(0x0102030405060708) == 0x0807060504030201
    assert swapped[1].bswap(7) == 7  # a byte is its own reversal
    assert swapped[4].value_type(1) == 1


def test_a_width_no_column_stores_in_is_refused_rather_than_swapped_as_if_it_were_eight() -> None:
    with pytest.raises(RException):
        pages.RByteSwap[3]
