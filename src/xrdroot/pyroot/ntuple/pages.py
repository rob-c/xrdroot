"""ROOT's page-level RNTuple API: pages, the pools that cache them, and the clusters.

A program that reads an RNTuple a page at a time - ROOT's own unit tests for the page
source, the cluster pool and the page pool among them - writes against the classes in
``ROOT::Internal``: ``RPage``, its allocator and its pool, ``RCluster`` and the cluster
pool, and the page source that hands them out. They are all
:mod:`xrdroot.rntuple.pages`, which is the format's own layer, under ROOT's spelling and
in ROOT's namespace; what this module adds is the namespace itself (:data:`INTERNAL`) and
the names ROOT keeps at the top level (``ROOT::RPage``, ``ROOT::DescriptorId_t``,
``ROOT::RNTupleLocalIndex``), which a ``using`` in a test's header reaches by their short
names.

The descriptor builders are here too: a test that wants a page source without a file
builds a descriptor by hand, with the entry ranges of the clusters it claims to have, and
moves it into the source whose pages it then reads.
"""

from __future__ import annotations

from typing import Any

from ...rntuple.pages import (
    RCluster,
    RClusterPool,
    RColumn,
    REntryRange,
    ROnDiskPage,
    ROnDiskPageMap,
    ROnDiskPageMapHeap,
    RPage,
    RPageAllocator,
    RPageAllocatorHeap,
    RPagePool,
    RPageRef,
    RPageSourceFile,
    RSealedPage,
)
from ...rntuple.pages import RPageSource as _PageSource
from ...rntuple.pages import every_sealed_page as every_sealed_page
from ...rntuple.pages import sealed_page as sealed_page
from .descriptor import (
    ENTupleStructure,
    RColumnDescriptorBuilder,
    RFieldDescriptorBuilder,
    RNTupleAttrSetDescriptorBuilder,
    RNTupleDescriptorBuilder,
    RNTupleLocator,
)
from .model import RException, RResult
from .views import RNTupleLocalIndex

__all__ = [
    "DescriptorId_t",
    "RCluster",
    "RClusterDescriptorBuilder",
    "RClusterGroupDescriptorBuilder",
    "RClusterPool",
    "RColumn",
    "ENTupleStructure",
    "REntryRange",
    "RColumnDescriptorBuilder",
    "RFieldDescriptorBuilder",
    "RNTupleAttrSetDescriptorBuilder",
    "RNTupleDescriptorBuilder",
    "RNTupleLocator",
    "ROnDiskPage",
    "ROnDiskPageMap",
    "ROnDiskPageMapHeap",
    "RColumnElementBase",
    "RPage",
    "RPageAllocator",
    "RPageAllocatorHeap",
    "RPagePool",
    "RPageRef",
    "RPageSink",
    "RPageSource",
    "RPageSourceFile",
    "RByteSwap",
    "RPageStorage",
    "RSealedPage",
]

#: ``ROOT::DescriptorId_t``: an identifier of a field, column, cluster or attribute set,
#: which is an unsigned 64-bit number and, here, a Python ``int``.
DescriptorId_t = int


class _ElementMaker:
    """``RColumnElementBase::Generate``, which a translated ``Generate<T>`` subscripts.

    C++ gives the in-memory type as a template argument, and the encoding the program
    passes is what ROOT's table is read by: the translation subscripts this with the
    type's name - ``Generate['double'](kReal16)`` - and the answer is the element of the
    encoding, whose own in-memory type is the one the encoding is held in. A bare
    ``Generate(columnType)`` is the same question with the type left out.
    """

    def __getitem__(self, kind: Any) -> _ElementMaker:
        """``Generate<T>``: the same maker, the template argument being no question of it."""
        return self

    def __call__(self, column_type: Any) -> RColumnElementBase:
        """``Generate(columnType)``: the element a column of this encoding is stored as.

        ROOT's ``Generate<void>`` is a table of one pair per encoding - the C++ type a
        program holds such a column in, and the column type itself - and this is that
        table: ``kReal16`` is a ``float`` kept in two bytes, ``kSplitInt32`` an
        ``std::int32_t`` stored split and zigzagged, and ``kIndex32`` a collection's
        offset held as a 64-bit number on disk as four bytes. An encoding with no pair is
        refused rather than guessed at, as ROOT's own ``R__ASSERT`` stops there.
        """
        return _generated(int(column_type))


class RColumnElementBase:
    """``ROOT::Internal::RColumnElementBase``: one column's elements, as they are stored.

    An element type is the pair of the in-memory C++ type a program holds and the column
    type the bytes are laid out as. Where the two layouts are the same, the page is the
    memory itself - :meth:`IsMappable` - and where they differ, as a ``kReal16`` float or
    any column on a big-endian machine, :meth:`Pack` writes the stored page and
    :meth:`Unpack` reads it back. The subclasses are the pairs, and this is what they have
    in common: how wide an element is in memory, how many of its bits a page keeps, and so
    how many bytes a page of ``n`` of them takes.
    """

    class RIdentifier:
        """``RColumnElementBase::RIdentifier``: a C++ type, and the column it is stored as."""

        __slots__ = ("fInMemoryType", "fOnDiskType")

        def __init__(self, in_memory_type: Any = None, on_disk_type: Any = 0) -> None:
            #: The in-memory C++ type, as a type name or a Python type.
            self.fInMemoryType = in_memory_type
            #: ``ENTupleColumnType`` of the column the elements are stored in.
            self.fOnDiskType = on_disk_type

        def __eq__(self, other: object) -> bool:
            return (
                isinstance(other, RColumnElementBase.RIdentifier)
                and self.fInMemoryType == other.fInMemoryType
                and self.fOnDiskType == other.fOnDiskType
            )

        def __ne__(self, other: object) -> bool:
            return not self.__eq__(other)

        def __hash__(self) -> int:
            return hash((self.fInMemoryType, self.fOnDiskType))

        def __repr__(self) -> str:
            return f"<RIdentifier {self.fInMemoryType} as column {self.fOnDiskType}>"

    def __init__(self, size: Any = 0, bits_on_storage: Any = 0) -> None:
        self.fSize = int(size)
        self.fBitsOnStorage = int(bits_on_storage) or 8 * int(size)
        #: ``fValueRange``: the range a quantised column spreads its bits over, if any.
        self.fValueRange: Any = None

    def IsMappable(self) -> bool:
        """Whether a page on disk is the memory a program holds - which only a pair whose
        layouts are the same says, so this base says no, as ROOT's does."""
        return False

    def SetBitsOnStorage(self, bits_on_storage: Any) -> None:
        """Refuse to change the width of a column that is one fixed width - as ROOT does,
        and as the low-precision columns that may be several override."""
        if int(bits_on_storage) != self.fBitsOnStorage:
            raise RException(
                "internal error: cannot change bit width of this column type"
            )

    def SetValueRange(self, low: Any, high: Any) -> None:
        """Refuse to give a range to a column whose bits are not spread over one."""
        raise RException("internal error: cannot change value range of this column type")

    def Pack(self, destination: Any, source: Any, count: Any) -> None:
        """Write ``count`` bytes of ``source`` into ``destination`` - what ROOT's base does,
        and what a pair whose layouts differ overrides element by element."""
        _copied(destination, source, count)

    def Unpack(self, destination: Any, source: Any, count: Any) -> None:
        """Read ``count`` bytes of ``source`` into ``destination``, the inverse of ``Pack``."""
        _copied(destination, source, count)

    def GetSize(self) -> int:
        """``GetSize()``: the bytes one element takes in memory."""
        return self.fSize

    def GetBitsOnStorage(self) -> int:
        """``GetBitsOnStorage()``: the bits of the element a page keeps."""
        return self.fBitsOnStorage

    def GetValueRange(self) -> Any:
        """``GetValueRange()``: ``(low, high)`` for a quantised column, and nothing else."""
        return self.fValueRange

    def GetPackedSize(self, n_elements: Any = 1) -> int:
        """``GetPackedSize(n)``: the bytes ``n`` elements take in a page, rounded up - the
        answer of one element by default, as ROOT's own default argument counts."""
        return (int(n_elements) * self.fBitsOnStorage + 7) // 8

    def GetIdentifier(self) -> Any:
        """``GetIdentifier()``: the pair this element type is, which every pair says for
        itself - a base class that is no pair has no answer to give."""
        raise RException(
            "internal error: the base column element is no column of its own"
        )

    #: ``Generate<T>(columnType)``: the element a column of this encoding is stored as, in
    #: the C++ type ``T`` a program holds it in - which the encoding alone decides here, so
    #: the type is a template argument of no consequence: ``Generate<float>(kReal16)`` and
    #: ``Generate<void>(kReal16)`` are the one element a ``kReal16`` column is.
    Generate = _ElementMaker()

    @staticmethod
    def GetValidBitRange(column_type: Any) -> Any:
        """``GetValidBitRange(columnType)``: the fewest and most bits a page of it keeps.

        Every encoding of a fixed width answers that width twice; the two low-precision
        floats - the ones that keep some of the bits of a ``float`` - are the ones with a
        range, which is what their ``SetBitsOnStorage`` allows.
        """
        if not _ELEMENTS:
            _ELEMENTS.update(_element_table())
        found = _ELEMENTS.get(int(column_type))
        if found is None:
            raise RException(
                f"no column element for column type {int(column_type)}: ROOT has one for "
                f"each of the encodings of its 1.0 specification, up to kReal32Quant"
            )
        return found[4]

    def __repr__(self) -> str:
        return (
            f"<RColumnElementBase {self.fSize} bytes, "
            f"{self.fBitsOnStorage} bits on storage>"
        )


#: ``RColumnElementBase::Generate``'s table, by the encoding's number: the name ROOT gives
#: the encoding, the C++ type the column is held in in memory, the bytes one element takes
#: there, the bits a page keeps of it, the range of widths a low-precision column may keep,
#: and whether the page a sink writes is the memory itself. ROOT's table, from
#: ``RColumnElement.cxx`` and its ``RColumnElement.hxx``, on a little-endian machine -
#: which every pair whose layouts agree is mappable on.
_ELEMENTS: dict[int, tuple[str, str, int, int, Any, bool]] = {}

#: The table itself, by the enumeration's names: the pairs ``Generate<void>`` returns, and
#: the pairs every other C++ type is stored as, read by the name ROOT gives each.
_PAIRS: dict[str, tuple[str, int, int, bool]] = {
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

#: How many of its bits a page of a low-precision column may keep, as ROOT's
#: ``GetValidBitRange`` answers; every other encoding is one width, so its range is that.
_WIDTHS = {"Real32Trunc": (10, 31), "Real32Quant": (1, 32)}


def _element_table() -> dict[int, tuple[str, str, int, int, Any, bool]]:
    """The pairs, by the number of the encoding their name is."""
    from .model import ENTupleColumnType

    return {
        int(getattr(ENTupleColumnType, f"k{name}")): (
            name, cpp, size, bits, _WIDTHS.get(name, (bits, bits)), mappable,
        )
        for name, (cpp, size, bits, mappable) in _PAIRS.items()
    }  # fmt: skip


def _generated(column_type: int) -> RColumnElementBase:
    """The element of one encoding, as :meth:`RColumnElementBase.Generate` makes it."""
    if not _ELEMENTS:
        _ELEMENTS.update(_element_table())
    found = _ELEMENTS.get(column_type)
    if found is None:
        raise RException(
            f"no column element for column type {column_type}: ROOT has one for each of "
            f"the encodings of its 1.0 specification, up to kReal32Quant"
        )
    name, cpp, size, bits, _, mappable = found
    return _GeneratedElement(column_type, name, cpp, size, bits, mappable)


class _GeneratedElement(RColumnElementBase):
    """One encoding's element, held in the C++ type ``Generate<void>`` gives it.

    The layouts differ for every encoding that is not its memory: a ``kReal16`` float
    loses the bits it does not keep, a split column's bytes are rearranged plane by
    plane, a collection's offset is a 64-bit number stored in four bytes, and a bit is a
    bit. What packs and unpacks them is the format's own columns layer - the same code a
    reader of a file runs - so a page sealed here and unsealed there holds the values it
    was given.
    """

    def __init__(self, column_type: int, name: str, cpp: str, size: int, bits: int,
                 mappable: bool) -> None:  # fmt: skip
        super().__init__(size, bits)
        self._column_type = int(column_type)
        self._name = name
        self._cpp = cpp
        self._mappable = mappable

    def IsMappable(self) -> bool:
        """Whether the page a sink writes is the memory a program holds, which every pair
        whose layouts agree is on a little-endian machine."""
        return self._mappable

    def GetIdentifier(self) -> Any:
        return RColumnElementBase.RIdentifier(self._cpp, self._column_type)

    def SetBitsOnStorage(self, bits_on_storage: Any) -> None:
        """``SetBitsOnStorage(bits)``: the width a low-precision column keeps.

        ROOT's two truncated and quantised elements take any width their range allows and
        stop on one it does not, which is what ``GetValidBitRange`` says; every other pair
        is one width and refuses another, as the base class does.
        """
        fewest, most = _ELEMENTS[self._column_type][4]
        if fewest == most:
            return super().SetBitsOnStorage(bits_on_storage)
        assert int(bits_on_storage) in range(fewest, most + 1), (
            f"a column of {self._name} keeps {fewest} to {most} bits, not "
            f"{int(bits_on_storage)}"
        )
        self.fBitsOnStorage = int(bits_on_storage)

    def SetValueRange(self, low: Any, high: Any) -> None:
        """``SetValueRange(low, high)``: the range a quantised column spreads its bits over,
        which is the only encoding that has any use for one."""
        from .model import ENTupleColumnType

        if self._column_type != ENTupleColumnType.kReal32Quant:
            raise RException(
                "internal error: cannot change value range of this column type"
            )
        self.fValueRange = (float(low), float(high))

    def Pack(self, destination: Any, source: Any, count: Any) -> None:
        """``Pack(dst, src, count)``: the page's bytes, from the memory's."""
        if self._mappable:
            return super().Pack(destination, source, count)
        held = _memory_values(source, int(count), self)
        _copied(destination, _packed(self, held), self.GetPackedSize(count))

    def Unpack(self, destination: Any, source: Any, count: Any) -> None:
        """``Unpack(dst, src, count)``: the memory's bytes, from the page's."""
        if self._mappable:
            return super().Unpack(destination, source, count)
        raw = _bytes_of(source, self.GetPackedSize(count))
        _copied(destination, _unpacked(self, raw, int(count)), self.GetSize() * int(count))

    def __repr__(self) -> str:
        return (
            f"<RColumnElement {self._cpp} as column {self._name}, "
            f"{self.fBitsOnStorage} bits on storage>"
        )


def _byte_at(source: Any, at: int) -> int:
    """One byte of a buffer, whichever kind of buffer a program hands over: memory packed
    as bytes, or a ``std::string``'s characters, which are the same bytes."""
    value = source[at]
    return ord(value) if isinstance(value, str) else int(value)


def _bytes_of(source: Any, count: int) -> bytes:
    """``count`` bytes of a buffer, as bytes.

    A buffer of a wider type than ``char`` - the ``double*`` a program's ``std::array``
    gives - is the bytes its elements are, and one byte of it is not one element: ROOT
    reads a page's ``count`` bytes out of such memory whatever the pointer's type is.
    """
    import numpy as np

    if isinstance(source, np.ndarray) and source.itemsize > 1:
        raw = np.ascontiguousarray(source).reshape(-1).view(np.uint8)[: int(count)]
        return bytes(raw.tobytes())
    return bytes(_byte_at(source, at) for at in range(int(count)))


def _memory_values(source: Any, count: int, element: _GeneratedElement) -> Any:
    """``count`` elements of a page's memory, read as the C++ type they are held in."""
    import numpy as np

    raw = _bytes_of(source, element.GetSize() * count)
    return np.frombuffer(raw, dtype=_MEMORY_TYPES[element._cpp], count=count)


#: The NumPy type each in-memory C++ type of the generated pairs is read as: the memory of
#: a ``bool`` column is one byte an element holding zero or one, as C++ writes it.
_MEMORY_TYPES: dict[str, str] = {
    "std::uint64_t": "<u8", "std::uint32_t": "<u4", "std::uint16_t": "<u2",
    "std::uint8_t": "u1", "std::int64_t": "<i8", "std::int32_t": "<i4",
    "std::int16_t": "<i2", "std::int8_t": "i1", "float": "<f4",
    "double": "<f8", "char": "u1", "std::byte": "u1", "bool": "u1",
}  # fmt: skip


#: The format's own description of each encoding, by the name ROOT gives it, which is how
#: an element finds the code that packs it.
_KINDS: dict[str, Any] = {}


def _kind_of(element: _GeneratedElement) -> Any:
    """The format's own description of an encoding, by the name ROOT gives it."""
    if not _KINDS:
        from ...rntuple import columns

        _KINDS.update({kind.name: kind for kind in columns.ENCODINGS.values()})
    return _KINDS[element._name]


class _Held:
    """A page's description as the format's columns layer reads one: which encoding, how
    many of its bits a page keeps, and the range a quantised column spreads them over."""

    __slots__ = ("type", "bits", "low", "high", "id")

    def __init__(self, kind: Any, bits: int, held: Any) -> None:
        self.type, self.bits, self.id = kind.code, bits, 0
        self.low: float
        self.high: float
        self.low, self.high = held or (0.0, 0.0)


def _packed(element: _GeneratedElement, values: Any) -> bytes:
    """The page the encoding stores, from the values a program holds."""
    from ...rntuple import columns

    low, high = element.fValueRange or (0.0, 0.0)
    return bytes(columns.encode(_kind_of(element), values, element.fBitsOnStorage, low, high))


def _unpacked(element: _GeneratedElement, raw: bytes, count: int) -> bytes:
    """The memory a page's bytes hold, as the C++ type the element is given in."""
    import numpy as np

    from ...rntuple import columns

    held = _Held(_kind_of(element), element.fBitsOnStorage, element.fValueRange)
    values = np.asarray(columns.decode(held, raw, count))
    return bytes(np.ascontiguousarray(values, _MEMORY_TYPES[element._cpp]).tobytes())


def _copied(destination: Any, source: Any, count: Any) -> None:
    """``memcpy(destination, source, count)`` over the buffers, cells and arrays a macro
    hands an element: the bytes one by one, since what a C++ page is here is indexable.

    A buffer of a wider type than ``char`` is written as the bytes it is - the
    ``double*`` of an array four bytes in is a byte of the third element - as ROOT's
    ``memcpy`` writes it, whatever type the program's pointer has.
    """
    import numpy as np

    if isinstance(destination, np.ndarray) and destination.itemsize > 1:
        view = np.ascontiguousarray(destination).reshape(-1).view(np.uint8)
        view[: int(count)] = np.frombuffer(_bytes_of(source, count), np.uint8, int(count))
        return
    for at in range(int(count)):
        destination[at] = source[at]


def _element_of(element: Any) -> Any:
    """The column element a page is sealed by - ROOT's own two-argument ``SealPage`` is the
    only way a sink is given one, so an element is what arrives."""
    if element is None:
        raise RException(
            "a page is sealed by a column element, which this call did not give it"
        )
    return element


def _option(options: Any, name: str, default: Any) -> Any:
    """What a sink's write options answer, or ROOT's own answer where it has no options."""
    answer = getattr(options, name, None)
    return default if answer is None else answer()


def _packed_page(page: Any, element: Any, count: int) -> bytes:
    """The page's elements packed as the column stores them.

    A mappable pair stores the memory it is given, so the page's own bytes are the packed
    ones; anything else packs them, which is where a ``kReal16`` page loses the bits of
    its floats that it does not keep.
    """
    if element.IsMappable():
        return bytes(bytes(page.GetBuffer())[: int(page.GetNBytes())])
    packed = bytearray(element.GetPackedSize(count))
    element.Pack(packed, page.GetBuffer(), count)
    return bytes(packed)


def _compressed(packed: bytes, setting: int, compressor: Any) -> bytes:
    """``packed`` compressed at ``setting``, or the bytes themselves where that is no
    smaller - ``Zip``'s own rule, which a page's sealed length stands for."""
    if not setting or not packed:
        return packed
    target = bytearray(len(packed))
    written = int(compressor.Zip(packed, len(packed), setting, target))
    return bytes(target[:written])


def _page_checksum(raw: bytes) -> bytes:
    """The eight bytes of XXH3-64 that end a sealed page, as ROOT stores them."""
    from ...rntuple.checksum import checksum

    return int(checksum(raw)).to_bytes(8, "little")


def _checked_page_checksum(sealed_page: Any) -> None:
    """Refuse a sealed page whose bytes are not the ones its checksum was made for."""
    if not sealed_page.GetHasChecksum():
        return
    from ...rntuple.checksum import checksum

    data = int(sealed_page.GetDataSize())
    raw = bytes(bytes(sealed_page.GetBuffer())[:data])
    stored = int.from_bytes(bytes(bytes(sealed_page.GetBuffer())[data : data + 8]), "little")
    if int(checksum(raw)) != stored:
        raise RException(
            "the RNTuple page checksum does not match the page: the eight bytes stored "
            "after it are not the checksum of what precedes them, so the file is damaged "
            "there and the page cannot be read"
        )


class RPageSink:
    """``ROOT::Internal::RPageSink``: where a reader's pages come from, written the other way.

    A sink commits pages and clusters of them; what every sink does the same way is seal a
    page - pack the elements as the column stores them, compress if that makes them
    smaller, and end the page with a checksum when the write options ask for one. Which is
    done here, and how a sealed page reaches the file is the subclass's ``CommitPage``.
    """

    def __init__(self, ntuple_name: Any = "", options: Any = None) -> None:
        from .writing import _options_copied

        self.fNTupleName = str(ntuple_name)
        #: The sink's own copy of its options, as ROOT's sinks hold theirs by value: a
        #: program that changes the options afterwards leaves this sink as it was made.
        self.fOptions = None if options is None else _options_copied(options)

    def GetWriteOptions(self) -> Any:
        """``GetWriteOptions()``: the options the sink was made with, which say how pages
        are compressed and whether one is ended by a checksum."""
        return self.fOptions

    def SealPage(self, page: Any, element: Any = None) -> RSealedPage:
        """``SealPage(page, element)``: a page's bytes, as they are stored.

        The elements are packed into the column's representation unless the pair is
        mappable, in which case the memory is the page; the packed page is compressed when
        that makes it smaller - ``Zip`` keeping the bytes it was given when it does not -
        and the checksum the write options asked for is appended after them.
        """
        from .zip import RNTupleCompressor

        element = _element_of(element)
        count = int(page.GetNElements())
        packed = _packed_page(page, element, count)
        setting = int(_option(self.fOptions, "GetCompression", 0))
        checksums = bool(_option(self.fOptions, "GetEnablePageChecksums", True))
        sealed = _compressed(packed, setting, RNTupleCompressor)
        if checksums:
            sealed += _page_checksum(sealed)
        sealed_page = RSealedPage(sealed, len(sealed), count)
        sealed_page.SetHasChecksum(checksums)
        return sealed_page

    def CommitDataset(self) -> Any:
        """``CommitDataset()``: the dataset is whole; a sink says what it commits."""
        raise NotImplementedError("this page sink says how its dataset is committed")

    def __repr__(self) -> str:
        return f"<RPageSink {self.fNTupleName!r}>"


class RPageSource(_PageSource):
    """``ROOT::Internal::RPageSource``: where pages come from, and where a file's do.

    ``Create`` is ROOT's guess of the storage from the location: a local ROOT file's own
    page source, which this library reads a field at a time - a :class:`RPageSourceFile`
    of the module that reads RNTuples, not the page-level one here, because what a
    program that calls ``Create`` goes on to ask of it is the descriptor's model.

    ``UnsealPage`` is the reading half of a page sink's sealing: the page decompressed,
    unpacked into the memory its element type holds, and handed out with a reference.
    """

    @property
    def fPageAllocator(self) -> Any:
        """``fPageAllocator``: where an unsealed page's memory comes from - the heap's."""
        if getattr(self, "_page_allocator", None) is None:
            self._page_allocator = RPageAllocatorHeap()
        return self._page_allocator

    @property
    def fPagePool(self) -> Any:
        """``fPagePool``: the pages this source has read and kept, by column and index."""
        if getattr(self, "_page_pool", None) is None:
            self._page_pool = RPagePool(self)
        return self._page_pool

    def UnsealPage(self, sealed_page: Any, element: Any) -> RResult:
        """``UnsealPage(sealedPage, element)``: the page the sealed bytes hold.

        A page whose checksum does not match its bytes is an error rather than a page of
        odd numbers, and a page stored in a packed representation is unpacked into the
        memory of the C++ type - which is why the page that comes back is as wide as the
        element in memory, not as the column is on disk.
        """
        from .zip import RNTupleDecompressor

        element = _element_of(element)
        count = int(sealed_page.GetNElements())
        _checked_page_checksum(sealed_page)
        packed_bytes = element.GetPackedSize(count)
        page = self.fPageAllocator.NewPage(element.GetPackedSize(), count)
        if int(sealed_page.GetDataSize()) != packed_bytes:
            RNTupleDecompressor.Unzip(
                sealed_page.GetBuffer(),
                int(sealed_page.GetDataSize()),
                packed_bytes,
                page.GetBuffer(),
            )
        else:
            _copied(page.GetBuffer(), sealed_page.GetBuffer(), packed_bytes)
        if not element.IsMappable():
            held = self.fPageAllocator.NewPage(element.GetSize(), count)
            element.Unpack(held.GetBuffer(), page.GetBuffer(), count)
            page = held
        page.GrowUnchecked(count)
        return RResult(page)

    @staticmethod
    def Create(name: Any, path: Any, options: Any = None) -> Any:
        """``RPageSource::Create(ntupleName, path)``: a file's page source, not yet attached.

        ROOT's factory makes the source that suit the storage and leaves the attaching to
        the caller - a merger attaches each source it is given - so a source asked for a
        name its file does not hold is refused at ``Attach``, where ROOT refuses it.
        """
        from .reading import RPageSourceFile as _ReadingSource

        return _ReadingSource(str(name), str(path), options)


class _ClusterDescriptor:
    """One cluster's entry range, as a descriptor built by hand says it.

    ``RNTupleDescriptor::RClusterDescriptor`` is a whole cluster - its pages, its columns,
    its locators - and what a cluster pool asks of one is where its entries start and how
    many there are, which is all a built one needs to answer.
    """

    __slots__ = ("_id", "_first", "_entries")

    def __init__(self, cluster_id: int, first_entry: int, entries: int) -> None:
        self._id, self._first, self._entries = cluster_id, first_entry, entries

    def GetId(self) -> int:
        return self._id

    def GetFirstEntryIndex(self) -> int:
        return self._first

    def GetNEntries(self) -> int:
        return self._entries


class RClusterDescriptorBuilder:
    """``RNTupleDescriptorBuilder::RClusterDescriptorBuilder``: one cluster, named in steps."""

    def __init__(self) -> None:
        self._id, self._first, self._entries = 0, 0, 0

    def ClusterId(self, value: Any) -> RClusterDescriptorBuilder:
        self._id = int(value)
        return self

    def FirstEntryIndex(self, value: Any) -> RClusterDescriptorBuilder:
        self._first = int(value)
        return self

    def NEntries(self, value: Any) -> RClusterDescriptorBuilder:
        self._entries = int(value)
        return self

    def MoveDescriptor(self) -> RClusterDescriptorBuilder:
        """The descriptor, to be moved into its builder, as ROOT hands it over."""
        return self

    def Unwrap(self) -> _ClusterDescriptor:
        return _ClusterDescriptor(self._id, self._first, self._entries)


class RClusterGroupDescriptorBuilder:
    """``RClusterGroupDescriptorBuilder``: a group of clusters and the entries they span."""

    def __init__(self) -> None:
        self._id, self._min, self._span, self._clusters = 0, 0, 0, 0
        self._sorted: list[Any] = []

    def ClusterGroupId(self, value: Any) -> RClusterGroupDescriptorBuilder:
        self._id = int(value)
        return self

    def MinEntry(self, value: Any) -> RClusterGroupDescriptorBuilder:
        self._min = int(value)
        return self

    def EntrySpan(self, value: Any) -> RClusterGroupDescriptorBuilder:
        self._span = int(value)
        return self

    def NClusters(self, value: Any) -> RClusterGroupDescriptorBuilder:
        self._clusters = int(value)
        return self

    def AddSortedClusters(self, clusters: Any) -> RClusterGroupDescriptorBuilder:
        self._sorted.extend(int(cluster) for cluster in clusters)
        return self

    def MoveDescriptor(self) -> RClusterGroupDescriptorBuilder:
        return self

    def Unwrap(self) -> RClusterGroupDescriptorBuilder:
        return self

    def GetClusterIds(self) -> list[int]:
        """The clusters of the group, in the order it lists them."""
        return list(self._sorted)

    def GetMinEntry(self) -> int:
        return self._min

    def GetEntrySpan(self) -> int:
        return self._span

    def GetNClusters(self) -> int:
        return self._clusters


class RPageStorage:
    """``ROOT::RPageStorage``: what every page source and page sink holds in common.

    A page crosses between them sealed: :class:`RSealedPage` carries its bytes, and
    ``kNBytesPageChecksum`` is how many bytes of XXH3-64 end it - the two names a test that
    corrupts a page and reads it back writes against.
    """

    #: ``kNBytesPageChecksum``: the bytes of checksum stored after every page.
    kNBytesPageChecksum = RSealedPage.kNBytesPageChecksum
    RSealedPage = RSealedPage

    class ColumnHandle_t:
        """``RPageStorage::ColumnHandle_t``: a column as a source or sink registered it.

        What a program holds of a column between registering it and committing its pages:
        the number the column has in the file, and the column itself.
        """

        __slots__ = ("fPhysicalId", "fColumn")

        def __init__(self, physical_id: Any = None, column: Any = None) -> None:
            self.fPhysicalId = 0 if physical_id is None else physical_id
            self.fColumn = column


#: ``RByteSwap<N>::value_type``: the ``N``-byte unsigned integer a page of that width is read
#: as before it is swapped, spelled as ``<cstdint>`` spells it.
BYTE_SWAP_TYPES: dict[int, str] = {
    1: "uint8_t", 2: "uint16_t", 4: "uint32_t", 8: "uint64_t",
}  # fmt: skip


class RByteSwap:
    """``ROOT::Internal::RByteSwap<N>``: the word a page's elements are byte-swapped in.

    ``RColumnElement.hxx`` reverses a page element by element when the machine's endianness is
    not the file's, and every width a column stores in has one of these: ``RByteSwap<N>``
    answers a class whose ``value_type`` is the ``N``-byte unsigned integer the page is read
    as and whose ``bswap`` reverses one of them. A width no column has is refused here rather
    than silently swapped as if it were eight bytes.
    """

    def __class_getitem__(cls, width: Any) -> Any:
        """``RByteSwap<N>``: the class for the width ``N``, made the first time it is asked for."""
        return _byte_swap_of(int(width))


def _byte_swap_of(width: int) -> Any:
    """One width's ``RByteSwap<N>``."""
    from ..stl import std

    if width not in BYTE_SWAP_TYPES:
        raise RException(
            f"a column element is 1, 2, 4 or 8 bytes wide, so there is no RByteSwap<{width}>: "
            f"ROOT's Byteswap.hxx has one for each of those and no other"
        )

    def bswap(value: Any) -> Any:
        """``bswap(v)``: the bytes of ``v`` in the other order, as C++'s ``RByteSwap<N>`` does."""
        return int.from_bytes(int(value).to_bytes(width, "little"), "big")

    return type(
        f"RByteSwap<{width}>",
        (),
        {"value_type": getattr(std, BYTE_SWAP_TYPES[width]), "bswap": staticmethod(bswap)},
    )


#: ``ROOT::Internal``'s page-level names: what a program reading pages reaches for.
INTERNAL: dict[str, Any] = {
    "DescriptorId_t": DescriptorId_t,
    "RByteSwap": RByteSwap,
    "RPageStorage": RPageStorage,
    "RCluster": RCluster,
    "RClusterDescriptorBuilder": RClusterDescriptorBuilder,
    "RClusterGroupDescriptorBuilder": RClusterGroupDescriptorBuilder,
    "RClusterPool": RClusterPool,
    "RColumn": RColumn,
    "RColumnElementBase": RColumnElementBase,
    "RColumnDescriptorBuilder": RColumnDescriptorBuilder,
    "ENTupleStructure": ENTupleStructure,
    "REntryRange": REntryRange,
    "RFieldDescriptorBuilder": RFieldDescriptorBuilder,
    "RNTupleDescriptorBuilder": RNTupleDescriptorBuilder,
    "ROnDiskPage": ROnDiskPage,
    "ROnDiskPageMap": ROnDiskPageMap,
    "ROnDiskPageMapHeap": ROnDiskPageMapHeap,
    "RPage": RPage,
    "RPageAllocator": RPageAllocator,
    "RPageAllocatorHeap": RPageAllocatorHeap,
    "RPagePool": RPagePool,
    "RPageRef": RPageRef,
    "RPageSink": RPageSink,
    "RPageSource": RPageSource,
    "RPageSourceFile": RPageSourceFile,
    "RSealedPage": RSealedPage,
    "RNTupleAttrSetDescriptorBuilder": RNTupleAttrSetDescriptorBuilder,
    "RNTupleLocator": RNTupleLocator,
    "RNTupleLocalIndex": RNTupleLocalIndex,
}
