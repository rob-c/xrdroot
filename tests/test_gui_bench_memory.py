"""What a picture costs: its own numbers, and not a copy of the tree per step.

The kept path made repeats cheap and made the first plot of a large tree dear, so the rule this
file holds is a number. A column of a plain branch is one value per entry at the width the file
wrote it, a picture is binned a slice of entries at a time, and a column too big for the budget is
not kept at all: the picture is then filled from the tree a batch at a time, so the memory it costs
is the batch's and does not follow the tree's length. Every measurement here is ``tracemalloc``'s -
the bytes a gesture allocated - and never wall-clock time or resident memory, so a test on a loaded
machine cannot fail for a reason that is not the code's.
"""

from __future__ import annotations

import tracemalloc
from pathlib import Path

import numpy as np
import pytest

from xrdroot import create
from xrdroot.gui.bench._kept import SLICE
from xrdroot.gui.bench.workbench import Workbench

#: How many entries a tree of this file holds: a million is eight megabytes of doubles, which is
#: four slices of the fills a picture is binned in - so a copy of the whole column shows up in the
#: peak and a slice does not, which is what these tests are about.
ENTRIES = 1_000_000

#: How much of a column's own size a plain plot of it may cost before this is a copy of the tree
#: rather than a binning of it. One slice of 262,144 values goes into ``Fill`` and nine arrays come
#: out of it, which is some three and a half times the column; six is above that and far below the
#: twenty that binning a whole column at once would cost.
COST = 6

#: A budget no column here fits in: a mebibyte, which is a quarter of the shorter tree's column.
BUDGET = 1 << 20

#: How long the collection's tree is and how many values each of its entries carries: two million
#: values, which is the shape of a variable-length branch of a large tree.
LOOPED = 1_000_000
PER_ENTRY = 2


def written(folder: Path, entries: int, name: str = "cost.root") -> Path:
    """A tree of ``entries`` entries holding one ``float64`` and one ``float32`` column."""
    path = folder / name
    values = np.linspace(0.0, 100.0, entries)
    with create(str(path)) as held:
        held["t"] = {"wide": values, "narrow": values.astype(np.float32)}
    return path


def plotted(path: Path, column: str = "wide", budget: int | None = None) -> int:
    """The peak bytes one plain plot of ``column`` allocated, and nothing else measured."""
    bench = Workbench()
    if budget is not None:
        bench.budget = int(budget)
    bench.open(path)
    bench.activate(f"{path.name}:t/{column}")
    tracemalloc.reset_peak()
    bench.show(column)
    return tracemalloc.get_traced_memory()[1]


def looped(folder: Path) -> Path:
    """A tree of :data:`LOOPED` entries whose ``v`` holds :data:`PER_ENTRY` values each."""
    path = folder / "looped.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.linspace(0.0, 1.0, LOOPED),
                      "v": [np.arange(PER_ENTRY) + one % 7 for one in range(LOOPED)]}  # fmt: skip
    return path


@pytest.fixture(scope="module")
def collected(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The collection's tree, written once and before any test starts tracing."""
    return looped(tmp_path_factory.mktemp("collection"))


def kept_of(path: Path, column: str, budget: int | None = None) -> Workbench:
    """A workbench with ``column`` plotted, for a test that asks what it kept."""
    bench = Workbench()
    if budget is not None:
        bench.budget = int(budget)
    bench.open(path)
    bench.activate(f"{path.name}:t/{column}")
    bench.show(column)
    return bench


@pytest.fixture
def traced() -> object:
    """``tracemalloc`` while one test runs, and stopped between tests whatever the test did."""
    tracemalloc.start(10)
    yield tracemalloc
    tracemalloc.stop()


def test_a_plain_plot_costs_a_small_multiple_of_the_column_it_draws(
    tmp_path: Path, traced: object,
) -> None:
    """A column of a million doubles is eight megabytes kept; the picture may cost six of it."""
    peak = plotted(written(tmp_path, ENTRIES))
    assert peak < COST * ENTRIES * 8, f"a plot of one column allocated {peak / 1e6:.1f} MB"


def test_a_plot_of_a_variable_length_branch_costs_a_small_multiple_of_its_values(
    collected: Path, traced: object,
) -> None:
    """Two million values are sixteen megabytes; the picture may cost six times as much.

    The values of a collection are kept as one buffer with the offsets that say where each entry's
    run begins, and a picture is binned a slice of entries at a time - so a gesture costs the
    buffer and a slice's temporaries, not one array of the whole tree, which is nine arrays the
    size of the values coming out of ``Fill``.
    """
    peak = plotted(collected, "v")
    assert peak < COST * LOOPED * PER_ENTRY * 8, (
        f"a plot of one collection allocated {peak / 1e6:.1f} MB"
    )


def test_a_column_is_kept_at_the_width_the_file_stored_it_and_not_widened(
    tmp_path: Path, traced: object,
) -> None:
    """A ``float32`` branch costs four bytes an entry kept, which is what the budget pays for."""
    bench = kept_of(written(tmp_path, ENTRIES), "narrow")
    held = bench._keep.column(bench.viewer, "narrow")
    assert held is not None and held.rows == ENTRIES
    assert held.content.dtype == np.float32
    assert held.nbytes == ENTRIES * 4


def test_a_column_the_budget_will_not_hold_costs_the_same_at_four_times_the_length(
    tmp_path: Path, traced: object,
) -> None:
    """Nothing is kept, and the peak of the picture does not follow the tree's length.

    The budget is below one column of the shorter tree, so neither column is kept and both
    pictures are filled from the tree itself a batch at a time. Four times the entries is four
    times the fills and the same handful of megabytes: a peak that grew with the tree would be a
    column read whole somewhere, which is what a budget the column does not fit is there to stop.

    Both trees are longer than the million entries an axis is estimated from, so what either one
    holds back before its axis is booked is that million and not the tree.
    """
    small = written(tmp_path, ENTRIES, "small.root")
    large = written(tmp_path, 4 * ENTRIES, "large.root")
    short = plotted(small, budget=BUDGET)  # a column of the shorter tree is eight times this
    long = plotted(large, budget=BUDGET)
    assert long < 2 * max(short, 1), f"{short / 1e6:.1f} MB became {long / 1e6:.1f} MB"


def test_nothing_is_kept_of_a_column_that_does_not_fit_the_budget(
    tmp_path: Path, traced: object,
) -> None:
    """A column larger than the budget is answered by the engine, and no column is kept."""
    bench = kept_of(written(tmp_path, ENTRIES), "wide", budget=BUDGET)
    assert bench._keep.column(bench.viewer, "wide") is None
    assert bench._keep.bytes <= ENTRIES  # a mask over the entries, and no values at all
    shown = bench.plot_data
    assert shown.entries == ENTRIES and shown.bars
    assert sum(np.asarray(shown.bars[-1].values)) == pytest.approx(ENTRIES)


# -- a cut, a page and the explorer, which used to cost the tree -----------------------------


def test_a_cut_on_a_collection_costs_a_slice_of_it_and_not_the_tree(
    collected: Path, traced: object,
) -> None:
    """A count of a cut over a collection is a slice of entries at a time, and so is its memory.

    Two million values are sixteen megabytes; counted whole, the expression over them is an
    array per node of its tree - four of them for ``v > 5``, and a mask of the entries on top.
    Counted a slice at a time it is a slice of each, which is what this measures: the peak does
    not follow the tree's length.
    """
    bench = Workbench()
    bench.open(collected)
    bench.activate(f"{collected.name}:t/v")
    tracemalloc.reset_peak()
    check = bench.try_cut("v > 5")
    peak = tracemalloc.get_traced_memory()[1]
    assert check.ok and check.passed > 0
    assert peak < COST * LOOPED * PER_ENTRY * 8, f"a count allocated {peak / 1e6:.1f} MB"


def test_a_page_of_a_cut_over_a_collection_costs_its_rows_and_the_walk(
    collected: Path, traced: object,
) -> None:
    """A page is its own rows and a walk of the cut's branch: never a column read whole."""
    bench = Workbench()
    bench.open(collected)
    bench.activate(f"{collected.name}:t/v")
    assert bench.try_cut("v > 5").ok
    bench.keep("hard")
    tracemalloc.reset_peak()
    page = bench.rows(0, 10)
    peak = tracemalloc.get_traced_memory()[1]
    assert len(page.rows) == 10
    assert peak < COST * LOOPED * PER_ENTRY * 8, f"a page allocated {peak / 1e6:.1f} MB"


def test_the_explorer_costs_no_entry_of_a_picture_that_is_already_up(
    collected: Path, traced: object,
) -> None:
    """A fit is to the picture already drawn: the tiles of it cost the bins and never the tree.

    The claim is checked twice over: the viewer is asked for nothing at all while the tiles are
    fitted, and the bytes the whole explore allocates are the bins' - the values are not read
    again, so there is no column of the tree's length anywhere in the peak.
    """
    bench = kept_of(collected, "v")
    bench.explore()  # the tiles of the picture that is up, drawn and fitted once
    asked: list[str] = []
    viewer = bench.viewer
    for name in ("chunk", "values", "rows_at", "page"):
        def counted(*args: object, _name: str = name, **kwargs: object) -> object:
            asked.append(_name)
            raise AssertionError(f"the explorer read the tree: {_name}")

        setattr(viewer, name, counted)
    try:
        tracemalloc.reset_peak()
        tiles = bench.explore()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        for name in ("chunk", "values", "rows_at", "page"):
            delattr(viewer, name)
    assert tiles and asked == []
    assert peak < COST * LOOPED * 8, f"an explore allocated {peak / 1e6:.1f} MB"


def test_a_picture_under_a_cut_over_a_collection_costs_a_slice_and_not_the_tree(
    collected: Path, traced: object,
) -> None:
    """The one picture no read fills is filled a slice of entries at a time, and costs a slice.

    Two million values are sixteen megabytes, and a picture of them under a cut that answers per
    element used to be one engine draw of the whole column with every temporary of it - so this
    measures the sweep that replaced it: the picture arrives a slice at a time, and the peak
    allocation is a slice's and does not follow the tree's length.
    """
    bench = Workbench()
    bench.open(collected)
    bench.activate(f"{collected.name}:t/v")
    assert bench.try_cut("v > 5").ok
    bench.keep("hard")
    tracemalloc.reset_peak()
    tiles = bench.explore()
    peak = tracemalloc.get_traced_memory()[1]
    assert tiles
    assert peak < COST * LOOPED * PER_ENTRY * 8, f"a picture allocated {peak / 1e6:.1f} MB"


def test_a_slice_of_a_job_is_the_chunk_a_read_is_asked_for() -> None:
    """One slice of work is one chunk of a read, so a step has the same size wherever it is."""
    assert Workbench()._slice() == SLICE
