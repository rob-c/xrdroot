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

    def __repr__(self) -> str:
        return (
            f"<RColumnElementBase {self.fSize} bytes, "
            f"{self.fBitsOnStorage} bits on storage>"
        )


def _copied(destination: Any, source: Any, count: Any) -> None:
    """``memcpy(destination, source, count)`` over the buffers, cells and arrays a macro
    hands an element: the bytes one by one, since what a C++ page is here is indexable."""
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
        self.fNTupleName = str(ntuple_name)
        self.fOptions = options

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
        self._id, self._min, self._span, self._clusters, self._sorted = 0, 0, 0, 0, []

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
