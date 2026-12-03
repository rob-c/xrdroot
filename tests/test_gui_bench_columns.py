"""What the picture's expressions cost to read, and what they cost to ask again.

A gesture that follows the mouse must be answered from values already read, so the whole of a
region's count is this arithmetic: one read per (tree, expressions, live cut), a sorted copy of a
column made when a range's count first asks for one, and two binary searches per range after that.
Each rule is checked here against a viewer that counts its own reads, so a failure says which rule
went - a second read nobody meant to make, or a stale answer kept after the cut moved on.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.gui.bench._columns import CELLS, KEEP, Columns, Kept, cells_of, in_ranges


class Reader:
    """A viewer that counts the reads made through it and answers with the arrays it was given."""

    def __init__(self, values: dict[str, np.ndarray[Any, Any]] | None = None) -> None:
        self._values = {"m": np.array([3.0, 1.0, 4.0, 1.0, 5.0, 9.0])} if values is None else values
        #: One entry per read: the expressions asked for, in order, and the cut asked under.
        self.reads: list[tuple[tuple[str, ...], str | None]] = []

    def values(self, expressions: Any, cut: str | None = None,
               entries: int | None = None) -> dict[str, Any]:  # fmt: skip
        """The entries a selection keeps, as the viewer answers them, and the read recorded."""
        names = [str(one) for one in expressions]
        self.reads.append((tuple(names), cut))
        return {name: self._values.get(name, np.zeros(1)) for name in names}


def test_a_read_is_kept_and_the_same_question_asks_the_viewer_once() -> None:
    """Two counts under one cut are one read: the second asks nothing of the tree."""
    viewer, columns = Reader(), Columns()
    first = columns.kept(viewer, ["m"], cut="m > 1")
    again = columns.kept(viewer, ["m"], cut="m > 1")
    assert again is first and viewer.reads == [(("m",), "m > 1")]
    assert list(first.column("m")) == [3.0, 1.0, 4.0, 1.0, 5.0, 9.0]


def test_another_cut_drops_what_was_read_under_the_last_one() -> None:
    """A cut typed, switched or removed is another selection and cannot answer for this one."""
    viewer, columns = Reader(), Columns()
    columns.kept(viewer, ["m"], cut="m > 1")
    columns.kept(viewer, ["m"], cut="m > 2")
    columns.kept(viewer, ["m"], cut="m > 1")
    assert [cut for _, cut in viewer.reads] == ["m > 1", "m > 2", "m > 1"]


def test_a_cut_given_as_none_is_the_whole_tree() -> None:
    """``None`` and ``""`` are the same selection, so they are one key and not two."""
    viewer, columns = Reader(), Columns()
    columns.kept(viewer, ["m"])
    columns.kept(viewer, ["m"], cut="")
    assert len(viewer.reads) == 1


def test_another_viewer_is_another_file_and_is_read_itself() -> None:
    """Two trees of the same branch names are two sets of entries: kept values are not shared."""
    first, second, columns = Reader(), Reader(), Columns()
    columns.kept(first, ["m"], cut="")
    columns.kept(second, ["m"], cut="")
    assert len(first.reads) == 1 and len(second.reads) == 1


def test_at_most_the_last_four_reads_are_kept() -> None:
    """The memory a session may spend is bounded, so the oldest read goes when the next comes."""
    viewer, columns = Reader(), Columns()
    for count in range(KEEP):
        columns.kept(viewer, ["m", str(count)], cut="")
    for count in range(KEEP + 1):
        columns.kept(viewer, ["m", f"later {count}"], cut="")
    assert len(viewer.reads) == KEEP + KEEP + 1
    columns.kept(viewer, ["m", "later 4"], cut="")  # among the last four, so no read at all
    assert len(viewer.reads) == KEEP + KEEP + 1
    columns.kept(viewer, ["m", "0"], cut="")  # the oldest went when the fifth of the second came
    assert len(viewer.reads) == KEEP + KEEP + 2


def test_a_column_is_sorted_once_and_only_when_a_count_asks_for_it() -> None:
    """The order is what a range is counted in, and a picture only painted never wants it."""
    kept = Kept(("m",), {"m": np.array([3.0, 1.0, 2.0])})
    assert kept.ordered == {}
    assert list(kept.sorted("m")) == [1.0, 2.0, 3.0]
    assert kept.sorted("m") is kept.sorted("m") and list(kept.ordered) == ["m"]


def test_a_forgotten_read_is_made_again_when_it_is_asked_for() -> None:
    """Nothing is kept across a forget, which is what a gesture that changed the cut asks for."""
    viewer, columns = Reader(), Columns()
    columns.kept(viewer, ["m"], cut="")
    columns.forget()
    columns.kept(viewer, ["m"], cut="")
    assert len(viewer.reads) == 2


def test_a_range_counts_the_entries_it_passes_and_no_others() -> None:
    """Two binary searches per half-open range: low end in, high end out, as a cut writes it."""
    ordered = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert in_ranges(ordered, [(2.0, 4.0)]) == 2
    assert in_ranges(ordered, [(2.0, 3.0), (4.0, 6.0)]) == 3
    assert in_ranges(ordered, [(6.0, 7.0)]) == 0
    assert in_ranges(ordered, []) == 0
    assert in_ranges(np.array([]), [(0.0, 1.0)]) == 0
    # An entry that is not a number is in no range, and has no place in the order to be found.
    assert in_ranges(Kept(("m",), {"m": np.array([np.nan, 1.0])}).sorted("m"), [(0.0, 2.0)]) == 1


# -- the cells a polygon is asked about -------------------------------------------------------


def test_a_pair_of_columns_is_put_into_cells_once_and_then_kept() -> None:
    """The index a drag is answered from is made once per pair, and a request after that is free."""
    across = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    up = np.array([0.0, 4.0, 1.0, 3.0, 2.0])
    kept = Kept(("x", "y"), {"x": across, "y": up})
    assert kept.gridded == {}
    grid = kept.grid("x", "y")
    assert grid is not None and grid.cells == CELLS
    assert kept.grid("x", "y") is grid  # asked for twice, made once
    assert (grid.low, grid.high) == ((0.0, 0.0), (4.0, 4.0))
    assert grid.ids.size == across.size
    # The corner of the cells' extent is the last cell of the grid, and the near corner the first.
    corner = cells_of(np.array([0.0, 4.0]), np.array([0.0, 4.0]))
    assert corner is not None and list(corner.ids) == [0, CELLS * CELLS - 1]


def test_a_column_that_never_varies_has_no_cells_to_divide() -> None:
    """A picture of one vertical line is answered point by point: there is nothing to index."""
    kept = Kept(("x", "y"), {"x": np.full(4, 2.0), "y": np.array([0.0, 1.0, 2.0, 3.0])})
    assert kept.grid("x", "y") is None and kept.gridded == {("x", "y"): None}
    assert cells_of(np.array([0.0, 1.0]), np.full(2, 5.0)) is None


def test_the_middle_of_a_cell_and_how_far_a_point_in_it_can_be_from_it() -> None:
    """The cells' middles are what a cell is decided by, and half a diagonal is its reach."""
    grid = cells_of(np.array([0.0, 4.0]), np.array([0.0, 8.0]))
    assert grid is not None
    across, up = grid.centres()
    assert across.size == up.size == CELLS
    assert across[0] == 4.0 / CELLS / 2.0 and up[-1] < 8.0
    assert grid.reach == pytest.approx(np.hypot(4.0 / CELLS, 8.0 / CELLS) / 2.0)
    assert grid.reach > np.hypot(4.0 / CELLS, 8.0 / CELLS) / 2.0  # and a hair more, never less


def test_a_stretch_of_values_outside_the_grid_lies_in_the_cells_at_its_edge() -> None:
    """A polygon may reach past the data, and a cell outside the grid is the edge cell itself."""
    grid = cells_of(np.array([0.0, 1.0]), np.array([0.0, 1.0]))
    assert grid is not None
    assert grid.span(0.2, 0.25, 0) == (25, 32)  # 0.2 and 0.25 of the way along a hundred and
    assert grid.span(0.2, 0.25, 0)[0] < grid.span(0.2, 0.25, 0)[1]  # twenty-eight cells
    assert grid.span(-5.0, -1.0, 0) == (0, -1)  # below the data: the shape reaches no cell
    assert grid.span(4.0, 9.0, 1) == (0, -1)  # and above it, the same
    assert grid.span(0.9, 4.0, 1) == (int(0.9 * CELLS), CELLS - 1)  # a stretch cut off by the edge
