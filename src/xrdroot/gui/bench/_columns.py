"""The entries a picture is made of, read once and kept, sorted for counting.

A count that must follow a dragged edge cannot be a new pass over the file: a drag is a stream of
gestures and a pass per movement is the one thing the window cannot afford at the moment it has to
answer at once. So the expressions the picture shows are read under the live cut once, and kept;
a region's count is then two binary searches into a sorted copy of one column, and a shape's count
is comparisons over arrays already in memory. A cut typed, switched or removed, or another
expression, is a different read and never answers for the first.

The other thing kept is fewer: a pair of columns is divided into a grid of cells once, and each
entry's cell is remembered. A polygon dragged over the picture then decides each cell once - the
cells its boundary never crosses hold points that are all inside or all outside - and tests only
the handful of entries near its own edges, which is what makes an exact count of ten million of
them a lookup rather than ten million compares.

A column of ten million doubles is eighty megabytes, its sorted copy is eighty more, and the cell
index a polygon is counted by is forty more - an integer each, since a grid is a hundred and
twenty-eight cells across and a hundred and twenty-eight up. So the last :data:`KEEP` reads are
all that is held. Four is what a picture needs at once - the two expressions of the frame, the
past-the-frame column a drag on a cut is answered from, and the pair read when the regions of
another expression are overlaid - and it is where the memory stops growing however long a session
lasts. Four hundred megabytes is the worst a session holds for one expression of ten million
entries, and eight hundred for two, which is why the count is the number and not a second copy of
the entries.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ._values import read

__all__ = ["CELLS", "KEEP", "Columns", "Grid", "Kept", "in_ranges"]

#: How many reads are kept at once: see the module docstring for why four.
KEEP = 4

#: How many cells a pair of columns is divided into on each axis, for the polygon test. The grid is
#: built once per pair of columns and each cell is decided once per polygon, so the number is the
#: finest that still leaves the boundary of a polygon a few thousand cells to cross: a hundred and
#: twenty-eight is a cell for every eight hundred entries of the ten million a picture may hold.
CELLS = 128


@dataclass(frozen=True)
class Grid:
    """Two kept columns as the cells their entries fall in: the index a polygon is asked about.

    A polygon's boundary crosses a few of a grid's cells and misses all the others, and a cell it
    misses holds points that are all on one side of the whole polygon. Deciding each cell once -
    from its centre - is what leaves the points of the few crossed cells to be tested one at a
    time, and it is why a count over ten million entries need not touch the ten million: the cell
    each entry is in is computed once here and kept, and a polygon then reads a lookup.
    """

    #: The cell each entry falls in, row-major: the cell of a value on each axis, side by side.
    ids: np.ndarray[Any, Any]
    #: The lowest and highest value of each axis: the cells' own extent, which is the data's.
    low: tuple[float, float]
    high: tuple[float, float]
    #: How many cells one unit of each axis is, the number ``ids`` was worked out with: a range of
    #: cells is read with it too, so that a value on a cell's edge is in the cell ``ids`` puts it.
    scale: tuple[float, float]
    #: The count of cells on each axis, which is :data:`CELLS` unless there are bare columns.
    cells: int

    def centres(self) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
        """The middle of each cell on each axis, in the order the cells are numbered."""
        across = np.linspace(self.low[0], self.high[0], self.cells * 2 + 1)[1::2]
        up = np.linspace(self.low[1], self.high[1], self.cells * 2 + 1)[1::2]
        return across, up

    def span(self, low: float, high: float, axis: int) -> tuple[int, int]:
        """The first and last cell of one axis a stretch of values reaches, inside the grid.

        A shape may be drawn past the entries, and a stretch of it entirely beyond them reaches no
        cell at all: ``first`` past ``last`` is that answer, and a caller takes it as the empty run
        it is rather than as one cell at the edge of the picture.
        """
        if float(high) < self.low[axis] or float(low) > self.high[axis]:
            return 0, -1
        return self.cell(low, axis), self.cell(high, axis)

    def cell(self, value: float, axis: int) -> int:
        """The cell one value on one axis falls in, clamped as the entries' own cells are.

        A value a last bit inside the highest one there is can work out at a cell past the last,
        which is where a grid ends: the entries are clamped there when their cells are worked out,
        and a range of cells is read the same way, so that a value's cell is one cell either way.
        """
        cell = int(np.floor((float(value) - self.low[axis]) * self.scale[axis]))
        return min(max(cell, 0), self.cells - 1)

    @property
    def reach(self) -> float:
        """Half a cell's diagonal, and a hair more: how far a point in a cell is from its middle.

        A side that crosses a cell comes within half a diagonal of the cell's middle, so that is
        the margin a cell is marked uncertain by. A hair is added because the margin is compared
        with a distance and the two are worked out from different subtractions: a cell left out of
        the marking by a last bit would be answered for its middle and could be answered wrong.
        """
        width = (self.high[0] - self.low[0]) / self.cells
        height = (self.high[1] - self.low[1]) / self.cells
        return float(np.hypot(width, height)) / 2.0 * (1.0 + 1e-9)


def cells_of(across: np.ndarray[Any, Any], up: np.ndarray[Any, Any]) -> Grid | None:
    """Two columns put into a grid of cells, or nothing when there is no extent to divide.

    A column that never varies has no cells and no cell boundary to cross: a picture of a vertical
    line is answered point by point instead, and no caller has to know which of the two it has.
    """
    low = (float(np.min(across)), float(np.min(up)))
    high = (float(np.max(across)), float(np.max(up)))
    if not (high[0] > low[0] and high[1] > low[1]):
        return None
    scale = (CELLS / (high[0] - low[0]), CELLS / (high[1] - low[1]))
    ids = _cell_of(across, low[0], scale[0])
    ids += _cell_of(up, low[1], scale[1]) * CELLS
    return Grid(ids=ids, low=low, high=high, scale=scale, cells=CELLS)


def _cell_of(values: np.ndarray[Any, Any], low: float, scale: float) -> np.ndarray[Any, Any]:
    """The cell of each value on one axis, and the last cell for the highest one there is."""
    cells = np.floor(np.multiply(np.subtract(values, low), scale)).astype(np.int32)
    return np.minimum(cells, CELLS - 1)


@dataclass
class Kept:
    """One read of the picture's expressions: the values, and each column sorted when asked.

    The sorted copy is made on the first count rather than on the read, because a picture that is
    only painted never needs one: a distribution's bars are the engine's own binning, and it is the
    region line's count that wants an order to search. The grid is not: it is made with the read
    when there is a polygon to count (``_shapes.grids_of`` calls :meth:`grid`), because the making
    of it is a pass over ten million entries and a drag may not be the gesture that pays for one.
    """

    expressions: tuple[str, ...]
    values: dict[str, np.ndarray[Any, Any]]
    ordered: dict[str, np.ndarray[Any, Any]] = field(default_factory=dict)
    gridded: dict[tuple[str, str], Grid | None] = field(default_factory=dict)

    def column(self, expression: str) -> np.ndarray[Any, Any]:
        """One expression's values, as the picture's own selection left them."""
        return self.values[str(expression)]

    def grid(self, x_expression: str, y_expression: str) -> Grid | None:
        """The two columns a shape is drawn over, put into cells once and then kept.

        A grid is a reading of the entries and not of the polygon, so it outlives every shape
        dragged over it: the second rectangle costs the cells its boundary crosses and nothing at
        all of the ten million entries behind them.
        """
        pair = (str(x_expression), str(y_expression))
        if pair not in self.gridded:
            self.gridded[pair] = cells_of(self.column(pair[0]), self.column(pair[1]))
        return self.gridded[pair]

    def sorted(self, expression: str) -> np.ndarray[Any, Any]:
        """One expression's values in order, which is what a range's count is answered from.

        An entry that is not a number is left where an order puts it - past the last number an
        array holds - and never reaches a range's two binary searches, because ``low <= x`` is
        false of it and no end of a range is one. Sorting the values as they are is therefore the
        same count as filtering them out first, for one array instead of three: the mask of what
        is not a number, the copy those entries leave, and the sort of that copy are six million
        entries of a ten million entry tree that a drag across the picture never needed.
        """
        name = str(expression)
        if name not in self.ordered:
            self.ordered[name] = np.sort(self.column(name))
        return self.ordered[name]


class Columns:
    """The values the live cut keeps, by expressions and cut, each read once.

    The viewer the reads were made through is part of what a kept read is: switching to another
    tree's viewer means the arrays are another file's entries, whatever their names say.

    ``reader`` is where the values come from, when the caller has a faster answer than a pass
    over the tree - the workbench hands in the values it has kept, cut by the mask it keeps - and
    it answers ``None`` when it cannot, which is when the tree is read. It is given with the call
    and not kept: a reader is a method of the caller, and a cache that kept a method of the
    workbench it belongs to would make that workbench refer to itself, so a dropped window would
    hold its file open until the collector came round. A read made either way is the same read:
    the entries the cut keeps, one value per expression.
    """

    def __init__(self) -> None:
        self._viewer: Any = None
        self._cut = ""
        self._kept: dict[tuple[tuple[str, ...], str], Kept] = {}

    def kept(self, viewer: Any, expressions: Sequence[str], cut: str | None = None,
             reader: Callable[[Any, Sequence[str], str], dict[str, Any] | None]
             | None = None) -> Kept:  # fmt: skip
        """The values of ``expressions`` under ``cut``, read if they are not already kept."""
        live = "" if cut is None else str(cut)
        if viewer is not self._viewer or live != self._cut:
            self.forget()
            self._viewer, self._cut = viewer, live
        names = tuple(str(one) for one in expressions)
        held = self._kept.get((names, live))
        if held is None:
            held = Kept(names, self._values(viewer, names, live, reader))
            self._kept[(names, live)] = held
            self._trim()
        return held

    def _values(self, viewer: Any, names: Sequence[str], live: str,
                reader: Callable[[Any, Sequence[str], str], dict[str, Any] | None]
                | None) -> dict[str, Any]:  # fmt: skip
        """One read's values: from wherever the caller said, or from the tree."""
        if reader is not None:
            found = reader(viewer, names, live)
            if found is not None:
                return found
        return read(viewer, names, cut=live)

    def forget(self) -> None:
        """Drop every kept read and the tree they were read from.

        A cut that changed makes what was read beside it useless, and a tree that is no longer
        shown makes the viewer itself a thing to let go of: the arrays are that file's entries,
        and holding the viewer would keep its file open for as long as the cache exists.
        """
        self._kept.clear()
        self._viewer = None
        self._cut = ""

    def _trim(self) -> None:
        """Keep the last :data:`KEEP` reads and let the oldest go, which is the one least asked."""
        while len(self._kept) > KEEP:
            del self._kept[next(iter(self._kept))]


def in_ranges(ordered: np.ndarray[Any, Any], ranges: Sequence[tuple[float, float]]) -> int:
    """How many of a sorted column lie in any of the half-open ranges ``[low, high)``.

    Two binary searches per range and no pass over the entries: the ranges are the half-open ones
    a cut writes, so an entry on a range's low end counts and one on its high end does not, which
    is the rule ``GetEntries`` of that cut follows. The ranges are a picture's regions, which
    never overlap - one dragged over another joins it instead of making a second - so an entry is
    counted once; two ranges that did overlap would count it twice, and a union is not that sum.

    A range's ends are doubles and a column may be kept at the width the file wrote it in, so an
    end is first taken to the smallest value of the column's own width that is not below it, and
    the search is for that: searching for a double in a ``float32`` column makes NumPy widen the
    whole column to doubles first, which is two copies of a seventy million entry column for a
    count that is one number.
    """
    total = 0
    for low, high in ranges:
        above = int(np.searchsorted(ordered, _at_least(ordered, float(low)), side="left"))
        below = int(np.searchsorted(ordered, _at_least(ordered, float(high)), side="left"))
        total += max(below - above, 0)
    return total


def _at_least(ordered: np.ndarray[Any, Any], value: float) -> Any:
    """The smallest value of the column's own width that is not below ``value``.

    A range is closed at its bottom and half-open at its top, and either end is answered by the
    first entry that reaches it - so the value to search for is the end rounded *up* to something
    the column holds, and the nearest value the column holds is one step short exactly when it
    came out below the end. A column of whole numbers is left to the search's own widening: those
    columns are a few megabytes where a column of values is hundreds, and an integer's neighbour is
    one more rather than a step.
    """
    dtype = ordered.dtype
    if dtype.kind != "f":
        return value
    nearest = dtype.type(value)
    return nearest if float(nearest) >= value else np.nextafter(nearest, dtype.type(np.inf))
