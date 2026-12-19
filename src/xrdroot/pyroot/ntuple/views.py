"""A collection's views: its size per entry, the range of its items, and the items by number.

``reader.GetCollectionView("v")`` is a vector field seen as a collection:
``view(i)`` is entry ``i``'s size, ``GetCollectionRange(i)`` the numbers
of its items, and ``GetView<T>("_0")`` the items themselves, read by
those numbers - how a program walks a vector too large to load whole.
The numbers run on over the whole RNTuple, where ROOT's count within a
cluster; a program that only hands them from a range to a view sees no
difference.
"""

from __future__ import annotations

from typing import Any

from ..core.objects import typed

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


class _RangeIterator:
    """``RNTupleLocalRange::RIterator``: an item's number, stepped on by ``++``."""

    def __init__(self, at: Any) -> None:
        self._at = int(at)

    def __iadd__(self, step: int) -> _RangeIterator:
        self._at += step if type(step) is int else int(step)
        return self

    def __index__(self) -> int:
        return self._at

    __int__ = __index__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _RangeIterator) and other._at == self._at

    def __ne__(self, other: object) -> bool:
        # asked once per item a range-for visits: said outright, not through ``==``
        return not (isinstance(other, _RangeIterator) and other._at == self._at)

    __hash__ = None  # type: ignore[assignment]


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


class RNTupleLocalRange:
    """``RNTupleLocalRange``: the numbers of one entry's items, ``begin()`` to ``end()``."""

    RIterator = _RangeIterator

    def __init__(self, cluster: Any, start: Any, stop: Any) -> None:
        self._start, self._stop = int(start), int(stop)

    def begin(self) -> _RangeIterator:
        return _RangeIterator(self._start)

    def end(self) -> _RangeIterator:
        return _RangeIterator(self._stop)

    def __iter__(self) -> Any:
        return iter(range(self._start, self._stop))

    def size(self) -> int:
        return self._stop - self._start


class RNTupleCollectionView:
    """A vector field as a collection: its sizes by entry, and views of its items."""

    def __init__(self, reader: Any, name: str | None = None) -> None:
        """A collection's view, or a copy of one: ``RNTupleCollectionView(std::move(view))``."""
        if isinstance(reader, RNTupleCollectionView):
            reader, name = reader.reader, reader.name
        self.reader: Any = reader
        self.name = str(name)
        self._bounds: Any = None

    def _offsets(self) -> Any:
        """Anonymous record collections materialise as rows instead of a Jagged array."""
        if self._bounds is None:
            from itertools import accumulate

            rows = self.reader.column(self.name)
            self._bounds = (
                list(accumulate(map(len, rows), initial=0))
                if isinstance(rows, list)
                else rows.offsets
            )
        return self._bounds

    def __call__(self, entry: Any) -> int:
        """The entry's size: how many items its vector holds."""
        offsets = self._offsets()
        return int(offsets[int(entry) + 1] - offsets[int(entry)])

    def GetCollectionRange(self, entry: Any) -> RNTupleLocalRange:
        offsets = self._offsets()
        start, stop = offsets[int(entry)], offsets[int(entry) + 1]
        return RNTupleLocalRange(kInvalidDescriptorId, start, stop)

    @typed
    def GetView(self, kind: Any, name: Any) -> Any:
        """``GetView<T>("_0")``: the items, read by their numbers."""
        from .reading import RNTupleView

        return RNTupleView(self.reader, f"{self.name}.{name}", kind)
