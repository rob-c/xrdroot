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


#: ``RColumnElementBase::Generate``'s table: every encoding, the C++ type ``Generate<void>``
#: holds it in and the bytes it takes there, whether the page is the memory itself, and the
#: width a page of it keeps - ROOT's own answers, from ``RColumnElement.cxx`` and
#: ``RColumnElement.hxx``.
_GENERATED = {
    "Index64": ("std::uint64_t", 8, 64, True),
    "Index32": ("std::uint64_t", 8, 32, False),
    "Switch": ("ROOT::Internal::RColumnSwitch", 12, 96, False),
    "Byte": ("std::byte", 1, 8, True),
    "Char": ("char", 1, 8, True),
    "Bit": ("bool", 1, 1, False),
    "Real64": ("double", 8, 64, True),
    "Real32": ("float", 4, 32, True),
    "Real16": ("float", 4, 16, False),
    "Int64": ("std::int64_t", 8, 64, True),
    "UInt64": ("std::uint64_t", 8, 64, True),
    "Int32": ("std::int32_t", 4, 32, True),
    "UInt32": ("std::uint32_t", 4, 32, True),
    "Int16": ("std::int16_t", 2, 16, True),
    "UInt16": ("std::uint16_t", 2, 16, True),
    "Int8": ("std::int8_t", 1, 8, True),
    "UInt8": ("std::uint8_t", 1, 8, True),
    "SplitIndex64": ("std::uint64_t", 8, 64, False),
    "SplitIndex32": ("std::uint64_t", 8, 32, False),
    "SplitReal64": ("double", 8, 64, False),
    "SplitReal32": ("float", 4, 32, False),
    "SplitInt64": ("std::int64_t", 8, 64, False),
    "SplitUInt64": ("std::uint64_t", 8, 64, False),
    "SplitInt32": ("std::int32_t", 4, 32, False),
    "SplitUInt32": ("std::uint32_t", 4, 32, False),
    "SplitInt16": ("std::int16_t", 2, 16, False),
    "SplitUInt16": ("std::uint16_t", 2, 16, False),
    "Real32Trunc": ("float", 4, 32, False),
    "Real32Quant": ("float", 4, 32, False),
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(_GENERATED))
def test_every_encoding_is_generated_as_the_cpp_type_root_gives_it(name: str) -> None:
    """``Generate(columnType)`` is ROOT's table of one pair per encoding: the in-memory C++
    type and the column type, which is what ``GetIdentifier`` answers."""
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    cpp, size, bits, mappable = _GENERATED[name]
    element = pages.RColumnElementBase.Generate(getattr(ENTupleColumnType, f"k{name}"))
    assert element.GetSize() == size
    assert element.GetBitsOnStorage() == bits
    assert element.IsMappable() is mappable
    assert element.GetIdentifier() == pages.RColumnElementBase.RIdentifier(
        cpp, getattr(ENTupleColumnType, f"k{name}")
    )
    assert element.GetIdentifier().fInMemoryType == cpp


def test_an_encoding_root_has_no_element_for_is_refused_rather_than_guessed() -> None:
    with pytest.raises(RException, match="no column element"):
        pages.RColumnElementBase.Generate(999)


def test_a_translated_generate_names_its_template_and_is_the_element_asked_for() -> None:
    """``Generate<T>(columnType)`` arrives subscripted with ``T``, which ROOT's table is not
    read by: the encoding alone decides the element, so ``Generate<float>`` is ``Generate``."""
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    maker = pages.RColumnElementBase.Generate
    assert maker["double"] is maker
    assert maker["ROOT::Internal::RColumnSwitch"] is maker
    assert maker["float"](ENTupleColumnType.kReal16).GetSize() == 4


def test_the_widths_a_low_precision_column_may_keep_are_roots_own() -> None:
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    assert pages.RColumnElementBase.GetValidBitRange(ENTupleColumnType.kReal32Trunc) == (10, 31)
    assert pages.RColumnElementBase.GetValidBitRange(ENTupleColumnType.kReal32Quant) == (1, 32)
    assert pages.RColumnElementBase.GetValidBitRange(ENTupleColumnType.kBit) == (1, 1)
    assert pages.RColumnElementBase.GetValidBitRange(ENTupleColumnType.kSwitch) == (96, 96)
    with pytest.raises(RException, match="no column element"):
        pages.RColumnElementBase.GetValidBitRange(999)


def test_a_width_asked_for_before_any_element_is_generated_is_still_answered() -> None:
    """A program asks the widths of a low-precision column before it generates any element -
    ``RColumnElementTrunc::SetBitsOnStorage`` does, to check the width it is given - so the
    table has to be there for the question, not only for the element it is read by."""
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    pages._ELEMENTS.clear()
    try:
        assert pages.RColumnElementBase.GetValidBitRange(ENTupleColumnType.kReal32Trunc) == (
            10,
            31,
        )
    finally:
        pages._ELEMENTS.clear()


#: The bytes ROOT 6.40.04's own elements make of a page of three values, dumped through
#: ``RColumnElementBase::Generate<T>::Pack`` on the oracle (``/tmp/f4/or/pk.cxx``): a float
#: in two bytes, a split and zigzagged integer, a split collection offset, an offset held in
#: four bytes, and three bits.
_ORACLE_PAGES = [
    ("Real16", "<f4", [1.5, -2.25, 0.0], "003e80c00000"),
    ("SplitInt32", "<i4", [1, -2, 3], "020306000000000000000000"),
    ("SplitIndex32", "<u8", [1, 2, 3], "010101000000000000000000"),
    ("Index32", "<u8", [1, 2, 300], "01000000020000002c010000"),
    ("Bit", "u1", [1, 0, 1], "05"),
]  # fmt: skip


@pytest.mark.parametrize("name,dtype,values,expected", _ORACLE_PAGES)
def test_a_page_of_an_encoding_is_the_bytes_root_makes_of_it(
    name: str, dtype: str, values: list[float], expected: str
) -> None:
    """``Generate(columnType)``'s element packs a page as ROOT's does, byte for byte, and
    unpacks it back into the memory of the C++ type the pair holds."""
    import numpy as np

    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    element = pages.RColumnElementBase.Generate(getattr(ENTupleColumnType, f"k{name}"))
    held = np.array(values, dtype)
    sealed = bytearray(element.GetPackedSize(len(values)))
    element.Pack(sealed, np.ascontiguousarray(held).tobytes(), len(values))
    assert bytes(sealed) == bytes.fromhex(expected)
    back = bytearray(element.GetSize() * len(values))
    element.Unpack(back, sealed, len(values))
    assert np.array_equal(np.frombuffer(bytes(back), held.dtype), held)


def test_a_low_precision_column_takes_the_widths_its_range_allows_and_no_other() -> None:
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    truncated = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal32Trunc)
    truncated.SetBitsOnStorage(20)
    assert truncated.GetBitsOnStorage() == 20
    with pytest.raises(AssertionError):
        truncated.SetBitsOnStorage(40)
    quantised = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal32Quant)
    quantised.SetBitsOnStorage(12)
    quantised.SetValueRange(-1.0, 1.0)
    assert quantised.GetValueRange() == (-1.0, 1.0)
    with pytest.raises(AssertionError):
        quantised.SetBitsOnStorage(40)


def test_a_mappable_pairs_pack_copies_the_bytes_root_copies() -> None:
    """ROOT's own base ``Pack`` is ``memcpy(dst, src, count)``, so a page of a pair whose
    layouts agree is never packed - a sink writes the memory itself, which is what makes
    the pairing worth having - and a program that calls it gets one byte an element."""
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    element = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal32)
    assert element.IsMappable() is True
    memory = bytearray(b"\x00\x00\x00?\x00\x00\xc0\xbf")
    sealed = bytearray(8)
    element.Pack(sealed, memory, 2)
    assert bytes(sealed) == b"\x00\x00" + bytes(6)
    back = bytearray(8)
    element.Unpack(back, memory, 2)  # the memory itself again, byte for byte
    assert bytes(back) == b"\x00\x00" + bytes(6)


def test_a_generated_element_prints_as_the_pair_it_is() -> None:
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    element = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal16)
    assert repr(element) == "<RColumnElement float as column Real16, 16 bits on storage>"


def test_a_fixed_width_column_refuses_a_width_it_does_not_keep() -> None:
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    element = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal32)
    element.SetBitsOnStorage(32)  # the width it already has is no change, as ROOT says
    assert element.GetBitsOnStorage() == 32
    with pytest.raises(RException, match="cannot change bit width"):
        element.SetBitsOnStorage(31)


def test_only_the_quantised_column_takes_a_value_range() -> None:
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    with pytest.raises(RException, match="cannot change value range"):
        pages.RColumnElementBase.Generate(ENTupleColumnType.kReal32Trunc).SetValueRange(0, 1)


def test_a_page_handed_over_as_text_packs_its_characters_as_the_bytes_they_are() -> None:
    """A ``std::string``'s characters reach a packing element as text, and an element that
    packs bytes takes the byte behind each character, as ``memcpy`` of a C string does."""
    from xrdroot.pyroot.ntuple.model import ENTupleColumnType

    element = pages.RColumnElementBase.Generate(ENTupleColumnType.kReal16)
    memory = "".join(chr(byte) for byte in (0x00, 0x00, 0xC0, 0x3F))  # the bytes of 1.5f
    sealed = bytearray(element.GetPackedSize(1))
    element.Pack(sealed, memory, 1)
    assert bytes(sealed) == bytes.fromhex("003e")  # the top half of 1.5, as kReal16 keeps it
