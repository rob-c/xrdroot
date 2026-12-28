"""``TKDTreeBinning``: the leaves of ROOT's k-d tree over a data set, taken as the bins.

ROOT builds a ``TKDTree`` over the points with a bucket of ``size // bins`` points per
leaf, and each leaf becomes a bin. A leaf's edge along a dimension is the split value of
the nearest ancestor that cut that dimension, or the data's own extreme when no ancestor
did - which is why two neighbouring bins share an edge exactly instead of nearly, and why
no bin is empty: every leaf holds a bucketful of the data.

This is a port of ``TKDTree::Build`` with ROOT's bucket size, of the boundaries
``TKDTree::MakeBoundaries`` composes out of the split values, and of ``TKDTreeBinning``'s
bookkeeping, so a bin's index, edges, count and density are the ones ROOT reports for the
same points - which is what a macro that prints them is compared against.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .objects import TObject

__all__ = ["TKDTreeBinning"]


class TKDTreeBinning(TObject):
    """``TKDTreeBinning``: ``size`` points of ``dim`` dimensions, binned into ``bins``.

    The points come as ROOT keeps them - one run of ``size`` values per dimension, so a 2-D
    set is its x's and then its y's - which is how a macro fills the array it hands over.
    """

    def __init__(self, size: Any = 0, dim: Any = 1, data: Any = None,
                 bins: Any = 100, adjust: Any = False) -> None:  # fmt: skip
        super().__init__()
        self._size, self._dim, self._bins = int(size), int(dim), int(bins)
        if self._bins < 1 or self._size < self._bins:
            raise ValueError(
                f"a k-d binning of {self._size} points cannot hold {self._bins} bins: "
                "ask for no more bins than there are points, or give it more data."
            )
        given = np.asarray(data if data is not None else [], dtype=float)
        if given.size < self._dim * self._size:
            raise ValueError(
                f"a k-d binning of {self._size} points in {self._dim} dimensions reads "
                f"{self._dim * self._size} values and was given {given.size}."
            )
        # ROOT reads dataDim * dataSize values from the pointer it is handed, so a longer
        # array - one holding coordinates it is not asked about - is read for that many.
        self._data = given[: self._dim * self._size].reshape(self._dim, self._size).T.copy()
        bucket = _bucket(self._size, self._bins)
        self._low, self._high, leaves, self._cuts = _boxes(self._data, bucket)
        self._counts = _contents(self._size, bucket, len(self._low))
        self._bins = len(self._counts)
        self._leaves = {node: at for at, node in enumerate(leaves)}
        self._positions = list(range(self._bins))
        self._tree = _BinTree(self._bins - 1)
        self._edges = self._low[:, 0]
        self._sorted_asc: bool | None = None
        self._adjust = bool(adjust)

    def GetNBins(self) -> int:
        """How many bins the tree ended up with - the leaves, which can exceed the ask."""
        return self._bins

    def GetDim(self) -> int:
        return self._dim

    def GetBinContent(self, number: Any) -> int:
        """How many of the data's points the ``number``'s leaf holds - ROOT counts from 0."""
        return int(self._counts[int(number)])

    def GetBinsMinEdges(self) -> Any:
        """Every bin's lower corner, ``dim`` numbers per bin, as the ``double *`` ROOT gives."""
        return self._low.reshape(-1)

    def GetBinsMaxEdges(self) -> Any:
        """Every bin's upper corner, ``dim`` numbers per bin, as the ``double *`` ROOT gives."""
        return self._high.reshape(-1)

    def GetBinMinEdges(self, number: Any) -> Any:
        return self._low[int(number)]

    def GetBinMaxEdges(self, number: Any) -> Any:
        return self._high[int(number)]

    def GetBinCenter(self, number: Any) -> Any:
        """The middle of the bin's box along every dimension."""
        number = int(number)
        return (self._low[number] + self._high[number]) / 2.0

    def GetTree(self) -> Any:
        """The k-d tree whose leaves are these bins, as a macro asks for its node count."""
        return self._tree

    def FindBin(self, point: Any) -> int:
        """The bin whose leaf holds ``point``, following the tree's own cuts.

        ROOT sends a point equal to a cut down the right branch, so that branch is taken
        when the coordinate is not strictly below the cut value.
        """
        coordinates = [float(value) for value in point]
        node = 0
        while node in self._cuts:
            axis, cut = self._cuts[node]
            node = 2 * node + 1 if coordinates[axis] < cut else 2 * node + 2
        return self._positions[self._leaves[node]]

    def GetDataMin(self, axis: Any) -> float:
        """The smallest value the data has along ``axis`` - ROOT's 0-based dimension."""
        return float(self._data[:, int(axis)].min())

    def GetDataMax(self, axis: Any) -> float:
        """The largest value the data has along ``axis`` - ROOT's 0-based dimension."""
        return float(self._data[:, int(axis)].max())

    def GetBinVolume(self, number: Any) -> float:
        return float(np.prod(self._high[int(number)] - self._low[int(number)]))

    def GetBinDensity(self, number: Any) -> float:
        """Points per unit volume - ``inf`` for a box with no extent, which is what ROOT's
        division gives a leaf whose neighbouring cuts coincide."""
        volume = self.GetBinVolume(number)
        return float(self._counts[int(number)]) / volume if volume else math.inf

    def GetBinMinDensity(self) -> int:
        """The bin with the fewest points per unit volume, as a bin number.

        ROOT answers from the sort rather than searching once the bins have been ordered:
        the lowest density is the first bin of an ascending sort and the last of a
        descending one, whatever the data.
        """
        if self._sorted_asc is not None:
            return 0 if self._sorted_asc else self._bins - 1
        return int(np.argmin(self._densities()))

    def GetBinMaxDensity(self) -> int:
        """The bin with the most points per unit volume, as a bin number."""
        if self._sorted_asc is not None:
            return self._bins - 1 if self._sorted_asc else 0
        return int(np.argmax(self._densities()))

    def SortBinsByDensity(self, sort_asc: Any = True) -> None:
        """Order the bins by density, and their edges and counts with them.

        One dimension is left alone: ROOT sorts its edges rather than its densities there,
        through ``SortOneDimBinEdges``, because a drawn histogram needs a monotone axis.
        """
        if self._dim == 1:
            return
        order = sorted(range(self._bins), key=self.GetBinDensity, reverse=not sort_asc)
        self._reorder(order)
        self._sorted_asc = bool(sort_asc)

    def GetOneDimBinEdges(self) -> Any:
        """A one-dimensional binning's edges: one per bin, plus the closing edge once sorted.

        Before ``SortOneDimBinEdges`` they are in the tree's leaf order, which is not the
        order along the axis; afterwards they are the increasing list a ``TH1`` is booked
        with, its last bin's upper edge included.
        """
        if self._dim != 1:
            raise ValueError(
                "GetOneDimBinEdges answers for one-dimensional data, and this binning has "
                f"{self._dim} dimensions: take a bin's box from GetBinMinEdges and "
                "GetBinMaxEdges instead."
            )
        return self._edges

    def SortOneDimBinEdges(self, sort_asc: Any = True) -> Any:
        """Order a one-dimensional binning's edges along its axis, and answer with them.

        ROOT hands back the upper edges for a descending sort - the list a histogram drawn
        right to left wants - and the lower edges, closed by the last upper edge, for an
        ascending one.
        """
        if self._dim != 1:
            raise ValueError(
                "SortOneDimBinEdges sorts one-dimensional edges, and this binning has "
                f"{self._dim} dimensions: sort its bins with SortBinsByDensity instead."
            )
        order = np.argsort(self._low[:, 0], kind="stable")
        if not sort_asc:
            order = order[::-1]
        self._reorder(order)
        self._sorted_asc = bool(sort_asc)
        lower, upper = self._low[:, 0], self._high[:, 0]
        if sort_asc:
            self._edges = np.append(lower, upper[-1])
            return self._edges
        self._edges = lower
        return np.append(upper, lower[-1])

    def _densities(self) -> Any:
        """Every bin's density at once, for the two searches over them."""
        return np.array([self.GetBinDensity(number) for number in range(self._bins)])

    def _reorder(self, order: Any) -> None:
        """Move the bins, their counts and their edges together, as ROOT permutes its three."""
        self._low, self._high, self._counts = (
            self._low[order], self._high[order], self._counts[order])
        positions = [0] * len(order)
        for new, old in enumerate(order):
            positions[int(old)] = new
        self._positions = positions


class _BinTree:
    """The tree behind a binning, for the node count a macro compares its bins against."""

    def __init__(self, nodes: int) -> None:
        self._nodes = nodes

    def GetNNodes(self) -> int:
        return self._nodes


def _bucket(size: int, bins: int) -> int:
    """The points ROOT gives each leaf, which is the data size over the bins asked for.

    ROOT divides by ``fNBins - remainingData``, where the remainder is held in a
    ``Bool_t``: any leftover counts as one, so the request stands and the extra points
    end up in the tree's last leaf rather than in a smaller bucket.
    """
    return size // bins


def _leaf_count(size: int, bucket: int) -> int:
    """How many leaves the tree ends up with - ROOT's ``GetNNodes() + 1``."""
    return -(-size // bucket)


def _contents(size: int, bucket: int, leaves: int) -> Any:
    """Each leaf's point count, as ROOT's ``GetNPointsNode`` reports it for its terminals.

    Every leaf but the last holds a full bucket; the last holds what the bucket size left
    over, which is the number ROOT works out from the offset of its terminal row.
    """
    return np.array([bucket] * (leaves - 1) + [size - bucket * (leaves - 1)])


def _terminal_row(leaves: int) -> int:
    """ROOT's ``fRowT0``, the last row that holds a full power of two leaves: one below the
    power of two that holds them all, and where the tree's splits stop being by halves."""
    row = 0
    while (1 << row) < leaves:
        row += 1
    return row - 1


def _left_count(npoints: int, row: int, bucket: int, row_t0: int) -> int:
    """How many of a node's points ROOT hands its left child; the rest go to its right.

    The tree fills row by row, so a node above the terminal row hands the left child a full
    row of buckets and the rest to the right; at the terminal row the right child takes the
    last full row and the left the remainder, which is what leaves the last leaf with the
    leftover points.
    """
    full = 1 << max(row_t0 - row, 0)
    spare = -(-npoints // bucket) - full
    if spare > full // 2:
        return full * bucket
    return npoints - full * bucket // 2


def _cut(points: Any, index: Any, left_count: int) -> tuple[int, float, Any, Any]:
    """Cut a node's points along the dimension they spread over most, at an order statistic.

    ROOT takes the widest dimension of the node's own points and the ``left_count``-th
    smallest value along it, so both halves hold the number of points the tree gave them
    whatever the data looks like.
    """
    spread = points[index].max(axis=0) - points[index].min(axis=0)
    axis = int(np.argmax(spread))
    values = points[index, axis]
    order = np.argpartition(values, left_count)
    halves = index[order]
    return axis, float(values[order[left_count]]), halves[:left_count], halves[left_count:]


def _boxes(points: Any, bucket: int) -> tuple[Any, Any, list[int], dict[int, tuple[int, float]]]:
    """Every leaf's box, in the order ROOT numbers its terminal nodes - which is bin order.

    The walk and the arithmetic are ROOT's ``Build``: a node's count and row alone decide
    how its points divide, so the leaves, their sizes and their numbering come out the same
    as the tree ROOT would have built. The cuts of the internal nodes are kept as well, so a
    point can later be sent to its leaf without rebuilding the tree.
    """
    size = len(points)
    leaves = _leaf_count(size, bucket)
    row_t0 = _terminal_row(leaves)
    found: dict[int, tuple[Any, Any]] = {}
    cuts: dict[int, tuple[int, float]] = {}
    stack = [(0, np.arange(size), 0, points.min(axis=0), points.max(axis=0))]
    while stack:
        node, index, row, low, high = stack.pop()
        if len(index) <= bucket:
            found[node] = (low, high)
            continue
        left = _left_count(len(index), row, bucket, row_t0)
        axis, cut, first, second = _cut(points, index, left)
        cuts[node] = (axis, cut)
        upper, lower = high.copy(), low.copy()
        upper[axis] = lower[axis] = cut
        stack.append((2 * node + 2, second, row + 1, lower, high))
        stack.append((2 * node + 1, first, row + 1, low, upper))
    order = sorted(found)
    low = np.array([found[node][0] for node in order])
    high = np.array([found[node][1] for node in order])
    return low, high, order, cuts
