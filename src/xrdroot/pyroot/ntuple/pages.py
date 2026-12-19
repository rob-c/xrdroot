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
from .views import RNTupleLocalIndex, kInvalidDescriptorId

__all__ = [
    "DescriptorId_t",
    "RCluster",
    "RClusterDescriptorBuilder",
    "RClusterGroupDescriptorBuilder",
    "RClusterPool",
    "RColumn",
    "REntryRange",
    "RFieldDescriptorBuilder",
    "RNTupleDescriptorBuilder",
    "ROnDiskPage",
    "ROnDiskPageMap",
    "ROnDiskPageMapHeap",
    "RPage",
    "RPageAllocator",
    "RPageAllocatorHeap",
    "RPagePool",
    "RPageRef",
    "RPageSource",
    "RPageSourceFile",
    "RPageStorage",
    "RSealedPage",
]

#: ``ROOT::DescriptorId_t``: an identifier of a field, column, cluster or attribute set,
#: which is an unsigned 64-bit number and, here, a Python ``int``.
DescriptorId_t = int


class RPageSource(_PageSource):
    """``ROOT::Internal::RPageSource``: where pages come from, and where a file's do.

    ``Create`` is ROOT's guess of the storage from the location: a local ROOT file's own
    page source, which this library reads a field at a time - a :class:`RPageSourceFile`
    of the module that reads RNTuples, not the page-level one here, because what a
    program that calls ``Create`` goes on to ask of it is the descriptor's model.
    """

    @staticmethod
    def Create(name: Any, path: Any, options: Any = None) -> Any:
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


class _FieldDescriptor:
    """A field's number and type, as ``RFieldDescriptorBuilder`` builds one."""

    __slots__ = ("_id", "_type")

    def __init__(self, field_id: int, cpp_type: str) -> None:
        self._id, self._type = field_id, cpp_type

    def GetId(self) -> int:
        return self._id

    def GetTypeName(self) -> str:
        return self._type


class RFieldDescriptorBuilder:
    """``RFieldDescriptorBuilder``: a field's descriptor, from a field or from nothing."""

    def __init__(self) -> None:
        self._id, self._type = 0, ""

    @classmethod
    def FromField(cls, field: Any) -> RFieldDescriptorBuilder:
        made = cls()
        made._type = str(getattr(field, "GetTypeName", lambda: "")())
        return made

    def FieldId(self, value: Any) -> RFieldDescriptorBuilder:
        self._id = int(value)
        return self

    def MakeDescriptor(self) -> RFieldDescriptorBuilder:
        return self

    def Unwrap(self) -> _FieldDescriptor:
        return _FieldDescriptor(self._id, self._type)


class RNTupleDescriptorBuilder:
    """``RNTupleDescriptorBuilder``: a descriptor made by hand, cluster by cluster.

    A page source whose storage is a test's own has no file to read a descriptor from; it
    builds one instead, and this is what it builds: clusters by number with the entries
    they hold, the groups that list them, and the fields of the schema.
    """

    def __init__(self) -> None:
        self._name, self._description = "", ""
        self._clusters: dict[int, _ClusterDescriptor] = {}
        self._groups: list[RClusterGroupDescriptorBuilder] = []
        self._fields: list[_FieldDescriptor] = []
        self._version = False
        self._features: set[int] = set()

    def SetVersionForWriting(self) -> RNTupleDescriptorBuilder:
        """Use the format version this library writes, which a source checks only on a file."""
        self._version = True
        return self

    def SetNTuple(self, name: Any, description: Any = "") -> RNTupleDescriptorBuilder:
        self._name, self._description = str(name), str(description)
        return self

    def SetFeature(self, flag: Any) -> RNTupleDescriptorBuilder:
        self._features.add(int(flag))
        return self

    def AddCluster(self, cluster: _ClusterDescriptor) -> RNTupleDescriptorBuilder:
        self._clusters[cluster.GetId()] = cluster
        return self

    def AddClusterGroup(self, group: Any) -> RNTupleDescriptorBuilder:
        self._groups.append(group)
        return self

    def AddField(self, field: _FieldDescriptor) -> RNTupleDescriptorBuilder:
        self._fields.append(field)
        return self

    def EnsureValidDescriptor(self) -> bool:
        """Whether what was added makes a descriptor ROOT would accept."""
        return bool(self._name) and bool(self._clusters or self._fields)

    def GetDescriptor(self) -> _BuiltDescriptor:
        return _BuiltDescriptor(self)

    def MoveDescriptor(self) -> _BuiltDescriptor:
        return _BuiltDescriptor(self)


class _BuiltDescriptor:
    """A descriptor built by :class:`RNTupleDescriptorBuilder`, answering what a pool asks."""

    __slots__ = ("_order", "_clusters", "_grouped", "_name", "_fields")

    def __init__(self, builder: RNTupleDescriptorBuilder) -> None:
        self._clusters = dict(builder._clusters)
        self._order = list(builder._clusters)
        grouped = [each for group in builder._groups for each in group.GetClusterIds()]
        self._grouped = [each for each in grouped if each in self._clusters] or list(self._order)
        self._name = builder._name
        self._fields = {field.GetId(): field for field in builder._fields}

    def GetName(self) -> str:
        return self._name

    def GetNClusters(self) -> int:
        return len(self._clusters)

    def GetNEntries(self) -> int:
        """Every entry of every cluster, as the clusters claim them."""
        return sum(cluster.GetNEntries() for cluster in self._clusters.values())

    def GetClusterDescriptor(self, cluster_id: Any) -> _ClusterDescriptor:
        """One cluster by its number."""
        found = self._clusters.get(int(cluster_id))
        if found is None:
            raise KeyError(f"this RNTuple descriptor has no cluster {cluster_id}")
        return found

    def FindNextClusterId(self, cluster_id: Any) -> int:
        """The cluster after this one in the groups' order, or ``kInvalidNTupleIndex``."""
        try:
            at = self._grouped.index(int(cluster_id))
        except ValueError:
            return 2**64 - 1
        if at + 1 == len(self._grouped):
            return 2**64 - 1
        return self._grouped[at + 1]

    def FindFieldId(self, name: Any) -> int:
        for field in self._fields.values():
            if getattr(field, "GetName", lambda: "")() == str(name):
                return field.GetId()
        return kInvalidDescriptorId


class RPageStorage:
    """``ROOT::RPageStorage``: what every page source and page sink holds in common.

    A page crosses between them sealed: :class:`RSealedPage` carries its bytes, and
    ``kNBytesPageChecksum`` is how many bytes of XXH3-64 end it - the two names a test that
    corrupts a page and reads it back writes against.
    """

    #: ``kNBytesPageChecksum``: the bytes of checksum stored after every page.
    kNBytesPageChecksum = RSealedPage.kNBytesPageChecksum
    RSealedPage = RSealedPage


#: ``ROOT::Internal``'s page-level names: what a program reading pages reaches for.
INTERNAL: dict[str, Any] = {
    "DescriptorId_t": DescriptorId_t,
    "RPageStorage": RPageStorage,
    "RCluster": RCluster,
    "RClusterDescriptorBuilder": RClusterDescriptorBuilder,
    "RClusterGroupDescriptorBuilder": RClusterGroupDescriptorBuilder,
    "RClusterPool": RClusterPool,
    "RColumn": RColumn,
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
    "RPageSource": RPageSource,
    "RPageSourceFile": RPageSourceFile,
    "RSealedPage": RSealedPage,
    "RNTupleLocalIndex": RNTupleLocalIndex,
}
