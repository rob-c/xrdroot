"""A collection's views: its size per entry, the range of its items, and the items by number.

``reader.GetCollectionView("v")`` is a vector field seen as a collection:
``view(i)`` is entry ``i``'s size, ``GetCollectionRange(i)`` the numbers
of its items, and ``GetView<T>("_0")`` the items themselves, read by
those numbers - how a program walks a vector too large to load whole.

The numbers are the RNTuple's own: an item is named by the cluster it is
in and by its place in that cluster, which is what ``RNTupleLocalIndex``
carries, and a page-level reader says where it is in the same words. A
number from outside - an entry, or an item counted from the start of the
column - is taken as well, since a program that walks the whole RNTuple
hands one along with no cluster to name.
"""

from __future__ import annotations

from itertools import accumulate
from typing import Any

from ..core.objects import typed
from .model import RException

__all__ = [
    "RNTupleReadOptions",
    "RNTupleCollectionView",
    "RNTupleLocalIndex",
    "RNTupleLocalRange",
    "kInvalidDescriptorId",
]

#: ``ROOT::kInvalidDescriptorId``: the number no cluster, field or column has.
kInvalidDescriptorId = 2**64 - 1


class _ClusterCache:
    kOff = 0
    kOn = 1
    kDefault = 1


class RNTupleReadOptions:
    """``RNTupleReadOptions``: how pages are cached - which a reading here does a field at a
    time, the first time it is asked for, whatever is chosen."""

    EClusterCache = _ClusterCache

    def __init__(self) -> None:
        self._cache = _ClusterCache.kDefault

    def SetClusterCache(self, cache: Any) -> None:
        self._cache = int(cache)

    def GetClusterCache(self) -> int:
        return self._cache


class RNTupleLocalIndex:
    """``RNTupleLocalIndex``: where an element is, said in its own cluster's numbers.

    A page's place in a column is counted twice over: from the column's start, which is
    what a reader walks, and from the start of its cluster, which is what a page pool's
    pages are found by. A program that knows only the second - a page-level reader, or a
    field read cluster by cluster - says so with this pair.
    """

    __slots__ = ("_cluster", "_index")

    def __init__(self, cluster_id: Any, index_in_cluster: Any) -> None:
        self._cluster, self._index = int(cluster_id), int(index_in_cluster)

    def GetClusterId(self) -> int:
        return self._cluster

    def GetIndexInCluster(self) -> int:
        return self._index

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, RNTupleLocalIndex)
            and other._cluster == self._cluster
            and other._index == self._index
        )

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __lt__(self, other: RNTupleLocalIndex) -> bool:
        return (self._cluster, self._index) < (other._cluster, other._index)

    def __hash__(self) -> int:
        return hash((self._cluster, self._index))

    def __repr__(self) -> str:
        return f"<RNTupleLocalIndex cluster {self._cluster} index {self._index}>"


class _RangeIterator:
    """``RNTupleLocalRange::RIterator``: an item's place, stepped on by ``++``.

    Reading through it - ``*it``, a Python ``deref`` - is the item's
    :class:`RNTupleLocalIndex`, which is what a range-for over a collection's
    range hands its body.
    """

    def __init__(self, at: Any, span: RNTupleLocalRange | None = None) -> None:
        #: An iterator made from another - ``RIterator(range.begin())`` - keeps its span,
        #: so that reading through the copy names the same cluster.
        self._at, self._span = int(at), span if span is not None else getattr(at, "_span", None)

    def __iadd__(self, step: int) -> _RangeIterator:
        self._at += step if type(step) is int else int(step)
        return self

    def __index__(self) -> int:
        return self._at

    __int__ = __index__

    def __deref__(self) -> RNTupleLocalIndex:
        """``*it``: the element the iterator is at."""
        if self._span is None:
            return RNTupleLocalIndex(kInvalidDescriptorId, self._at)
        return self._span.at(self._at)

    @property
    def _position(self) -> int:
        """What tells the runtime's ``deref`` that this iterator is read through."""
        return self._at

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _RangeIterator) and other._at == self._at

    def __ne__(self, other: object) -> bool:
        # asked once per item a range-for visits: said outright, not through ``==``
        return not (isinstance(other, _RangeIterator) and other._at == self._at)

    __hash__ = None  # type: ignore[assignment]


class RNTupleLocalRange:
    """``RNTupleLocalRange``: the numbers of one entry's items, ``begin()`` to ``end()``.

    The numbers are local to the cluster the items are in: ``base`` is how many
    of the collections' items come before that cluster, which is what turns one
    into the item's number from the column's start.
    """

    RIterator = _RangeIterator

    def __init__(self, cluster: Any, start: Any, stop: Any, base: Any = 0) -> None:
        self._cluster = int(cluster)
        self._start, self._stop, self._base = int(start), int(stop), int(base)

    def at(self, index: int) -> RNTupleLocalIndex:
        """The element at local number ``index``, said as a local index."""
        return RNTupleLocalIndex(self._cluster, index)

    def begin(self) -> _RangeIterator:
        return _RangeIterator(self._start, self)

    def end(self) -> _RangeIterator:
        return _RangeIterator(self._stop, self)

    def __iter__(self) -> Any:
        return iter([self.at(index) for index in range(self._start, self._stop)])

    def size(self) -> int:
        return self._stop - self._start

    def __len__(self) -> int:
        return self.size()


def _clusters(ntuple: Any) -> list[tuple[int, int, int]]:
    """Each cluster of an RNTuple: its number, its first entry and how many entries it holds."""
    store, found = ntuple._store, []
    for group in range(len(store.groups)):
        for cluster in store.clusters(group):
            found.append((len(found), int(cluster.first_entry), int(cluster.entries)))
    return found


def _cluster_of(cluster_id: int, ntuple: Any) -> tuple[int, int, int]:
    """The cluster a local index names, or a refusal naming the cluster that is not there."""
    for cluster in _clusters(ntuple):
        if cluster[0] == cluster_id:
            return cluster
    raise RException(
        f"there is no cluster {cluster_id} in RNTuple '{ntuple.name}': its clusters are "
        f"numbered 0 to {len(_clusters(ntuple)) - 1}"
    )


class RNTupleCollectionView:
    """A vector field as a collection: its sizes by entry, and views of its items."""

    def __init__(self, reader: Any, name: str | None = None) -> None:
        """A collection's view, or a copy of one: ``RNTupleCollectionView(std::move(view))``."""
        if isinstance(reader, RNTupleCollectionView):
            reader, name = reader.reader, reader.name
        self.reader: Any = reader
        self.name = str(name)
        self._bounds: Any = None
        self._table: list[tuple[int, int, int, int, int]] | None = None

    def __repr__(self) -> str:
        return f"<RNTupleCollectionView of {self.name!r}>"

    def _offsets(self) -> Any:
        """Anonymous record collections materialise as rows instead of a Jagged array."""
        if self._bounds is None:
            rows = self.reader.column(self.name)
            self._bounds = (
                list(accumulate(map(len, rows), initial=0))
                if not hasattr(rows, "offsets")
                else rows.offsets
            )
        return self._bounds

    def _sizes(self) -> Any:
        offsets = self._offsets()
        return [int(offsets[at + 1] - offsets[at]) for at in range(len(offsets) - 1)]

    def _items(self) -> list[tuple[int, int, int, int, int]]:
        """Each cluster with where its entries, and the collections' items, start in it."""
        if self._table is None:
            offsets, table = self._offsets(), []
            for number, first_entry, entries in _clusters(self.reader._ntuple):
                start = int(offsets[first_entry])
                stop = int(offsets[first_entry + entries])
                table.append((number, first_entry, entries, start, stop - start))
            self._table = table
        return self._table

    def _entry(self, index: Any) -> int:
        """The entry a number names: its own, or the one a local index is in."""
        if isinstance(index, RNTupleLocalIndex):
            _, first_entry, entries = _cluster_of(index.GetClusterId(), self.reader._ntuple)
            local = index.GetIndexInCluster()
            if not 0 <= local < entries:
                raise RException(
                    f"index {local} is out of bounds for cluster {index.GetClusterId()}, "
                    f"which holds {entries} entries"
                )
            return first_entry + local
        return int(index)

    def __call__(self, entry: Any) -> int:
        """The entry's size: how many items its vector holds."""
        return self._sizes()[self._entry(entry)]

    def GetCollectionRange(self, entry: Any) -> RNTupleLocalRange:
        """The numbers of one entry's items, in the cluster its entry is in."""
        number = self._entry(entry)
        offsets = self._offsets()
        for cluster, first_entry, entries, first_item, _ in self._items():
            if first_entry <= number < first_entry + entries:
                return RNTupleLocalRange(
                    cluster,
                    int(offsets[number]) - first_item,
                    int(offsets[number + 1]) - first_item,
                    first_item,
                )
        raise RException(f"this RNTuple has no entry {number}")

    def _field(self, name: str) -> None:
        """Refuse a name this collection has no field of - its own items being ``_0``."""
        if name == "_0" and self._is_collection():
            return
        try:
            self.reader._ntuple[f"{self.name}.{name}"]
        except KeyError:
            raise RException(
                f"no field named '{name}' in collection '{self.name}' of RNTuple "
                f"'{self.reader._ntuple.name}'"
            ) from None

    def _is_collection(self) -> bool:
        """Whether the field is one whose items are fields: a vector, a set or a map."""
        from .fields import field_type

        try:
            kind = field_type(self.reader._ntuple[self.name].cxx_type)
        except Exception:  # every refusal here means "no items under it"
            return False
        return bool(kind.vector or kind.item is not None)

    @typed
    def GetView(self, kind: Any, name: Any) -> Any:
        """``GetView<T>("_0")``: the items, read by their numbers."""
        from .reading import RNTupleView

        self._field(str(name))
        return RNTupleView(self.reader, f"{self.name}.{name}", kind, local=True)

    @typed
    def GetDirectAccessView(self, kind: Any, name: Any) -> Any:
        """``GetDirectAccessView<T>("_0")``: the items, every one of them, by their number
        from the start of the column."""
        from .reading import RNTupleView

        self._field(str(name))
        return RNTupleView(self.reader, f"{self.name}.{name}", kind)

    def GetCollectionView(self, name: Any) -> RNTupleCollectionView:
        """``GetCollectionView("_0")``: an item that is a collection itself, as a collection."""
        self._field(str(name))
        return RNTupleCollectionView(self.reader, f"{self.name}.{name}")


class RNTupleBulkRead:
    """``RNTupleView::RBulk``: a view's values read a range at a time.

    The values go into memory the bulk read owns, or into a buffer the program
    lends it, which is how a vector too large to load whole is walked.
    """

    def __init__(self, view: Any) -> None:
        self._view = view
        self._buffer: Any = None
        self._size = 0

    def ReadBulk(self, span: RNTupleLocalRange) -> Any:
        """``ReadBulk(range)``: the range's values, read into the buffer."""
        values = [self._view(span.at(index)) for index in range(span._start, span._stop)]
        size = len(values)
        if self._buffer is not None and self._size >= size:
            for at, value in enumerate(values):
                self._buffer[at] = value
            return self._buffer
        self._size = size
        self._buffer = _array_of(values, self._view._plain)
        return self._buffer

    def AdoptBuffer(self, buffer: Any, size: Any) -> None:
        """``AdoptBuffer(buffer, n)``: read into the program's own memory from now on."""
        self._buffer, self._size = buffer, int(size)

    def GetValue(self, index: Any) -> Any:
        return self._view(index)


def _array_of(values: list[Any], dtype: Any) -> Any:
    """Values in the C array a bulk read hands out, as the view's own type."""
    import numpy as np

    return np.array(values, dtype=dtype if dtype is not None else None)
