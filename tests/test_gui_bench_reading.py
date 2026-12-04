"""A gesture is one pass over the file at most: the reads each gesture makes, counted.

The rule of this build is a number, not a feeling: after a branch has been drawn once, another
chart of it, a cut on it, that cut switched off and on, a number in the cut changed, a region
dragged across the picture, N-1 and a page of the table read the tree **nothing at all**, and a cut
on a branch nobody has read reads that branch once. Every read is counted where the workbench makes
it - ``TTreeViewer.chunk`` for a chunk of a reading, ``values`` for a whole column, ``rows_at`` for
a page of rows, ``page`` for a stretch of the tree - so a failure here names the gesture that went
looking for the file again, and how much of it.

The other half is the reading itself: a picture can be painted after any chunk of a read, says how
many entries of how many it is made of, and the last chunk makes it exactly the whole picture.
"""

from __future__ import annotations

import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench._demo import write_demo
from xrdroot.gui.bench._kept import BUDGET
from xrdroot.gui.bench._values import SPARKLINE_ENTRIES, robust
from xrdroot.gui.bench.workbench import RowsPage, Workbench

#: How many entries a chunk of a reading is asked for in these tests: the demo tree's twenty
#: thousand split into twenty chunks, so a step is a step and not the whole read at once.
CHUNK = 1_000


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return Path(write_demo(tmp_path_factory.mktemp("reading")))


@pytest.fixture
def bench(demo: Path) -> Workbench:
    """A workbench with the demo file open and the mass column drawn, as a click leaves it."""
    workbench = Workbench()
    workbench.open(demo)
    workbench.activate("demo.root:events/m")
    return workbench


@dataclass
class Reads:
    """What a viewer was asked for, one record per read: which verb, and how much of the tree."""

    made: list[tuple[str, Any]]

    def __len__(self) -> int:
        return len(self.made)


@contextmanager
def counting(viewer: Any) -> Iterator[Reads]:
    """Count the reads a viewer makes, at the four verbs the workbench reads it with.

    Each counted verb is the class's own function handed the viewer through a weak reference, and
    the class's own four are put back when the block is left. A recorder that closed over
    ``viewer.values`` - a bound method - would leave the viewer referring to itself, so the viewer,
    its tree and the file under it would wait for the collector instead of closing when the
    workbench was dropped.
    """
    seen = Reads([])
    target = weakref.ref(viewer)
    chunk, values = type(viewer).chunk, type(viewer).values
    rows_at, page = type(viewer).rows_at, type(viewer).page

    def counted_chunk(expressions: Any, start: int = 0, stop: Any = None) -> Any:
        seen.made.append(("chunk", (tuple(expressions), start, stop)))
        return chunk(target(), expressions, start, stop)

    def counted_values(expressions: Any, cut: Any = None, entries: Any = None) -> Any:
        seen.made.append(("values", (tuple(expressions), cut, entries)))
        return values(target(), expressions, cut, entries)

    def counted_rows(numbers: Any, columns: Any = None) -> Any:
        seen.made.append(("rows_at", len(np.asarray(numbers))))
        return rows_at(target(), numbers, columns)

    def counted_page(start: int = 0, stop: Any = None, columns: Any = None) -> Any:
        seen.made.append(("page", (start, stop)))
        return page(target(), start, stop, columns)

    viewer.chunk, viewer.values = counted_chunk, counted_values
    viewer.rows_at, viewer.page = counted_rows, counted_page
    try:
        yield seen
    finally:
        for name in ("chunk", "values", "rows_at", "page"):
            delattr(viewer, name)


# -- the reading, a chunk at a time --------------------------------------------------------------


def test_a_reading_steps_through_the_tree_a_chunk_at_a_time(bench: Workbench) -> None:
    """Each step reads one chunk and no more, and says how far through the tree it is."""
    bench._keep.forget()  # as a worker finds it: the click has drawn the picture and read nothing
    reading = bench.reading(chunk=CHUNK)
    assert (reading.entries_read, reading.total, reading.done) == (0, 20_000, False)
    with counting(bench.viewer) as reads:
        assert reading.step() is True
        assert reading.entries_read == CHUNK and reading.fraction == pytest.approx(0.05)
        assert reads.made == [("chunk", (("m",), 0, CHUNK))]
        assert reading.step() is True
        assert reading.entries_read == 2 * CHUNK and len(reads) == 2
    assert reading.partial and not reading.done


def test_the_statistics_box_says_how_many_entries_of_how_many_while_a_reading_comes_in(
    bench: Workbench,
) -> None:
    """A picture painted from the first slice says what it is a picture of, in its own box."""
    bench.try_cut("pt > 20")
    bench._keep.forget()
    reading = bench.reading(chunk=CHUNK)
    reading.step()
    shown = bench.plot_data
    assert bench.partial
    read = shown.stats[0][1].split(" of ")[0].replace(",", "")
    assert shown.stats[0][0] == "Entries" and 0 < int(read) < 20_000
    assert shown.stats[0][1].endswith(" of 20,000")
    assert int(shown.entries) == int(read)


def test_the_last_step_is_exactly_the_whole_picture(bench: Workbench) -> None:
    """A reading run to the end leaves the picture the engine draws, and no ``of`` in its box."""
    bench.try_cut("pt > 20")
    bench._keep.forget()
    reading = bench.reading(chunk=CHUNK)
    reading.run()
    assert reading.done and not reading.partial and not bench.partial
    shown = bench.plot_data
    engine = bench.viewer.plot("m", cut="pt > 20", record=False)
    assert np.array_equal(np.asarray(shown.bars[-1].values), np.asarray(engine.values()))
    assert np.array_equal(np.asarray(shown.bars[-1].edges), np.asarray(engine.edges()))
    assert shown.stats[0] == ("Entries", "3,632")


def test_a_cancelled_reading_keeps_what_it_read_and_a_later_one_resumes(
    bench: Workbench,
) -> None:
    """Cancelling is not undoing: the first slice stays kept and the next reading starts there."""
    bench._keep.forget()
    reading = bench.reading(chunk=CHUNK)
    reading.step()
    reading.step()
    reading.cancel()
    assert reading.cancelled and reading.step() is False
    assert reading.entries_read == 2 * CHUNK and bench.partial
    again = bench.reading(chunk=CHUNK)
    assert again.entries_read == 2 * CHUNK
    assert again.total == 20_000 and again.fraction == pytest.approx(0.1)
    with counting(bench.viewer) as reads:
        again.run()
    assert next(iter(reads.made))[1][1:] == (2 * CHUNK, 3 * CHUNK)
    assert again.done and not bench.partial


def test_a_paint_between_two_steps_reads_nothing(bench: Workbench) -> None:
    """The window draws what is held between the chunks a worker reads; drawing is not reading."""
    bench.try_cut("pt > 20")
    bench._keep.forget()
    reading = bench.reading(chunk=CHUNK)
    reading.step()
    with counting(bench.viewer) as reads:
        shown = bench.plot_data
        bench.preview("E1")
        bench.check()
    assert shown.stats[0][1].endswith(" of 20,000")  # a picture of what has been read so far
    assert reads.made == []
    with counting(bench.viewer) as reads:
        assert len(bench.rows(0, 3).rows) == 3
    assert reads.made == [("rows_at", 3)]  # the page is its own rows, and no pass for the rest


def test_a_reading_of_nothing_reads_nothing(bench: Workbench) -> None:
    """With no expression drawn and no cut there is nothing to read, and it says so at once."""
    reading = bench.reading(expressions=[])
    assert reading.done and reading.fraction == 1.0 and reading.entries_read == 0
    with counting(bench.viewer) as reads:
        assert reading.step() is False
        assert reading.run() == 0
    assert reads.made == []
    assert bench.reading(expressions=["eta"]).total == 20_000


def test_a_reading_needs_a_file_to_read() -> None:
    """The hook a worker drives has nothing to read before a tree is open, and says so."""
    with pytest.raises(UnsupportedFeatureError, match="no file is open"):
        Workbench().reading()


def test_a_gesture_on_a_branch_already_read_makes_no_read_at_all(bench: Workbench) -> None:
    """Another chart, another cut, a switch, a number, a drag and N-1: none of them reads."""
    bench.try_cut("pt > 20")
    bench.keep("hard")
    bench.add_region(4.0, 6.0)
    with counting(bench.viewer) as reads:
        assert bench.set_chart("E1").chart == "E1"
        bench.set_chart("HIST")
        bench.switch("hard", False)
        assert bench.check().passed == 20_000
        bench.switch("hard", True)
        bench.edit_cut("hard", expression="pt > 25")
        assert bench.check().passed < 20_000
        bench.move_region("band 1", 4.5, 6.5)
        assert bench.region_entries() > 0
        assert bench.n_minus_one("hard").entries > 0
        assert [one.passed for one in bench.cut_rows()] == [bench.check().passed]
        assert bench.plot_data.bars and bench.preview("E1").chart == "E1"
    assert reads.made == []


def test_a_cut_on_a_branch_already_read_reads_nothing(bench: Workbench) -> None:
    """``pt`` was read for the picture's statistics, so a cut on it is a mask of what is held."""
    bench.show("pt")
    assert bench.viewer.cut == ""
    with counting(bench.viewer) as reads:
        check = bench.try_cut("pt > 20")
        assert check.ok and check.passed < 20_000
        assert bench.keep("hard") == "hard"
        assert bench.check().passed == check.passed
    assert reads.made == []


def test_a_cut_on_a_new_branch_reads_that_branch_once(bench: Workbench) -> None:
    """One branch nobody has read costs that branch once, and is kept for the next question."""
    assert bench.check().passed == 20_000
    with counting(bench.viewer) as reads:
        assert bench.try_cut("eta < 0").ok
        assert bench.keep("left")
        bench.switch("left", False)
        bench.switch("left", True)
        bench.check()
    assert [one[0] for one in reads.made] == ["chunk"]
    assert reads.made[0][1][0] == ("eta",) and reads.made[0][1][2] == 20_000


def test_the_first_picture_of_a_branch_is_one_read_of_it(bench: Workbench) -> None:
    """A click on a branch reads that branch once: the frame, the outline and the box off it."""
    with counting(bench.viewer) as reads:
        bench.show("eta", bins=40, low=-4.0, high=4.0)
        assert bench.plot_data.stats[0][0] == "Entries"
    assert [one[0] for one in reads.made] == ["chunk"]
    assert reads.made[0][1][0] == ("eta",)


# -- the table reads the rows it shows ------------------------------------------------------------


def test_a_page_of_rows_reads_the_entries_it_shows_and_no_others(bench: Workbench) -> None:
    """Fifty rows out of the passing entries cost fifty rows: the mask says which ones."""
    bench.try_cut("pt > 20")
    bench.keep("hard")
    with counting(bench.viewer) as reads:
        page = bench.rows(100, 50)
    assert page.start == 100 and page.passing == bench.check().passed and len(page.rows) == 50
    assert [one[0] for one in reads.made] == ["rows_at"]
    assert reads.made[0][1] == 50
    passing = bench.viewer.tree.arrays(["m"], 0, None, cut="pt > 20")["m"]
    assert np.allclose(float(page.rows[0][0]), float(passing[100]))


def test_a_page_of_a_tree_with_nothing_cut_is_a_stretch_of_entry_numbers(bench: Workbench) -> None:
    """No cut means no mask to read: the page is fifty entry numbers and one read of them."""
    with counting(bench.viewer) as reads:
        page = bench.rows(0, 50)
    assert [one[0] for one in reads.made] == ["page"]
    assert reads.made[0][1] == (0, 50) and page.passing == 20_000 and len(page.rows) == 50


def test_a_page_under_a_cut_no_mask_can_describe_reads_the_table_the_old_way(
    tmp_path: Path,
) -> None:
    """A selection over a collection's elements is no entry mask: the page is still the right page.

    What it is read *from* changed in the build that made every step a slice of the tree - the cut
    is walked a slice at a time now and the page is those entries read on their own - so what is
    checked here is the page, and not the one call the old read happened to be.
    """
    path = tmp_path / "rows.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.arange(6.0),
                      "v": [np.arange(one % 3, dtype=float) for one in range(6)]}  # fmt: skip
    bench = Workbench()
    bench.open(path)
    bench.activate("rows.root:t/x")
    assert bench.try_cut("v > 0").ok
    page = bench.rows(0, 3)
    assert page.passing == len(bench.viewer.page(0, None, ["x"])["x"]) > 0
    assert len(page.rows) == min(3, page.passing)
    assert all(len(one) == len(page.columns) for one in page.rows)


def test_a_page_of_rows_is_asked_for_by_names_a_string_or_nothing_at_all(bench: Workbench) -> None:
    """The table's verb takes a list of names, ROOT's ``a:b`` spelling, or every column."""
    viewer = bench.viewer
    assert list(viewer.rows_at([0, 1], ["m", "pt"])) == ["m", "pt"]
    assert list(viewer.rows_at([0, 1], "m:pt")) == ["m", "pt"]
    assert list(viewer.rows_at([0, 1])) == [one.name for one in viewer.columns()]
    named = viewer.columns()
    assert list(viewer.rows_at([0, 1], named)) == [one.name for one in named]
    assert viewer.rows_at([0, 1], ["m"])["m"].tolist() == list(
        np.asarray(viewer.values(["m"], cut="")["m"], float)[:2])


def test_a_page_past_the_end_is_no_rows_and_a_workbench_with_no_file_has_no_page(
    bench: Workbench,
) -> None:
    """A page off the end of the table is empty, and a workbench with no file has no table."""
    assert bench.rows(99_000, 2).rows == ()
    assert Workbench().rows() == RowsPage(columns=(), rows=(), start=0, passing=0)


# -- the sparklines read a slice ------------------------------------------------------------------


def test_a_sparkline_of_every_branch_reads_a_slice_and_never_a_whole_branch(
    bench: Workbench,
) -> None:
    """Eighty-one rows scrolled past are eighty-one slices of twenty thousand entries."""
    bench._keep.forget()
    with counting(bench.viewer) as reads:
        for branch in ("m", "pt", "eta", "nj"):
            assert bench.sparkline(branch) is not None
    assert [one[0] for one in reads.made] == ["values"] * 4
    assert all(one[1][2] == SPARKLINE_ENTRIES for one in reads.made)
    assert all(one[1][1] == "" for one in reads.made)  # the whole tree, and not the selection


def test_a_sparkline_of_a_branch_already_drawn_reads_nothing(bench: Workbench) -> None:
    """The row's twenty-eight bars come off the first slice of the column the picture read."""
    bench.show("eta")
    with counting(bench.viewer) as reads:
        counts = bench.sparkline("eta")
    assert counts is not None and reads.made == []
    first = bench.viewer.values(["eta"], cut="", entries=SPARKLINE_ENTRIES)["eta"]
    assert np.array_equal(bench._sparkline_values("eta"), np.asarray(first, dtype=float))


# -- the budget, set on the workbench -------------------------------------------------------------


def test_a_frame_is_ranged_between_the_entries_read_so_far(bench: Workbench) -> None:
    """A picture drawn from the first slice is drawn in the frame those entries ask for.

    The ends a picture is ranged between are the middle 99.4% of the whole tree once it is read,
    and of what has been read while it is still coming in: the frame follows the data rather than
    being frozen at the first chunk's numbers and never moving again.
    """
    bench.show("pt:m")
    bench._keep.forget()
    bench._spans.clear()
    reading = bench.reading(expressions=["m", "pt"], chunk=CHUNK)
    reading.step()
    partial = bench.preview("SCAT")
    assert partial.points is not None
    first = np.asarray(bench.viewer.values(["m"], cut="", entries=CHUNK)["m"], float)
    assert partial.points.ranges[0] == robust(first)
    reading.run()
    bench._spans.clear()
    whole = bench.preview("SCAT")
    assert whole.points is not None
    everything = np.asarray(bench.viewer.values(["m"], cut="")["m"], float)
    assert whole.points.ranges[0] == robust(everything)


def test_a_workbench_with_no_file_warms_nothing_up(bench: Workbench) -> None:
    """Before a tree is open there is nothing to keep and no picture to call partial."""
    empty = Workbench()
    assert empty.partial is False and empty._live_texts() == ()
    assert empty._cut_branches() == ()
    empty._ensure(None, ["m"])
    assert empty._keep.bytes == 0
    assert bench.partial is False  # every entry of the demo tree is read


def test_the_budget_is_a_property_of_the_workbench(bench: Workbench) -> None:
    """A reader with a small machine says how much may be kept, and what does not fit is read."""
    assert bench.budget == BUDGET
    bench.budget = 4 * 20_000 * 8  # a column of the tree, its mask, and room to spare
    assert bench._keep.budget == 4 * 20_000 * 8
    bench.show("m")
    with counting(bench.viewer) as reads:
        bench.show("m")  # the column still fits, so the second draw of it reads nothing
    assert reads.made == []
    bench.budget = 1
    bench._keep.forget()
    with counting(bench.viewer) as reads:
        bench.show("m")  # nothing fits now, so the engine draws it from the tree
        assert bench._keep.bytes == 0
    assert [one[0] for one in reads.made] == ["chunk"]
    # One chunk, and the reading gives up on it; then the engine draws the picture, and the box
    # is the histogram's own moments - GetEntries, GetMean, GetStdDev - rather than a second read
    # of a column the budget will not hold, which is where ROOT's box reads them too.


def test_a_session_that_can_keep_nothing_answers_every_question_the_old_way(
    bench: Workbench,
) -> None:
    """With no room to keep a column, the outline, the counts, N-1 and the table are the engine's.

    Nothing is answered wrong when nothing can be kept: every one of these is a pass over the
    tree, which is what the window did before any of it was kept, and the numbers are its own.
    """
    bench.try_cut("pt > 20")
    bench.keep("hard")
    bench.budget = 1
    bench._keep.forget()
    assert bench.plot_data.bars[0].style == "before"  # the outline is a draw of its own again
    assert bench.check().ok and bench.check().passed == 3_632
    assert bench.n_minus_one("hard").entries == 20_000
    page = bench.rows(0, 5)
    assert page.passing == 3_632 and len(page.rows) == 5


def test_a_jagged_read_cancelled_half_way_is_carried_into_the_next_one(tmp_path: Path) -> None:
    """What a collection's reading already read goes into the next buffer, offsets and all."""
    path = tmp_path / "carried.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.arange(2_000.0),
                     "v": [np.arange(one % 4, dtype=float) for one in range(2_000)]}  # fmt: skip
    bench = Workbench()
    bench.open(path)
    bench.activate("carried.root:t/x")
    first = bench.reading(expressions=["x", "v"], chunk=500)
    first.step()
    first.cancel()
    carried = bench._keep.column(bench.viewer, "v")
    assert carried is not None and carried.rows == 500 and carried.loops
    again = bench.reading(expressions=["x", "v"], chunk=500)
    assert again.entries_read == 500  # the next reading begins where the first stopped
    with counting(bench.viewer) as reads:
        again.run()
    assert reads.made[0][1][1:] == (500, 1_000)  # and reads only what is not already kept
    whole = bench._keep.column(bench.viewer, "v")
    assert whole is not None and whole.rows == 2_000
    assert int(whole.offsets[-1]) == sum(one % 4 for one in range(2_000))
    assert np.array_equal(whole.content[int(whole.offsets[500]) : int(whole.offsets[1_000])],
                          carried.content)  # fmt: skip


def test_a_collection_that_grows_past_the_budget_stops_being_read(tmp_path: Path) -> None:
    """A tree whose entries are not all alike: the buffer grows, outgrows the budget, and is let go.

    The room a collection's buffer is given comes from the first chunk's own width, so a branch
    whose rows grow longer than that room makes it grow again - and once the grown buffer is over
    the budget there is nothing worth reading on for, and the picture is the engine's. Nothing is
    kept, and nothing is answered wrong.
    """
    path = tmp_path / "ramp.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.arange(2_000.0),
                     "v": [np.arange(one, dtype=float) for one in range(2_000)]}  # fmt: skip
    bench = Workbench()
    bench.budget = 8 << 20  # the first chunk's estimate fits; the whole of it does not
    bench.open(path)
    bench.activate("ramp.root:t/x")
    shown = bench.show("v")
    assert bench._keep.column(bench.viewer, "v") is None
    assert shown.entries == sum(range(2_000)) and shown.bars


def test_a_collection_whose_buffer_outgrows_the_budget_stops_the_reading(tmp_path: Path) -> None:
    """A buffer that grows past the budget is let go of, and the reading stops where it stands.

    The room a collection's buffer is given comes from the first chunk, and a branch whose rows
    grow longer than that rooms it out again - half as much again each time. Once the grown buffer
    is over the budget there is nothing worth reading on for: the reading cancels itself rather
    than filling a buffer the session has already said it will not hold.
    """
    path = tmp_path / "outgrown.root"
    with create(str(path)) as held:
        held["t"] = {"x": np.arange(2_000.0),
                     "v": [np.arange(one, dtype=float) for one in range(2_000)]}  # fmt: skip
    bench = Workbench()
    bench.budget = 2 << 20  # the first hundred entries' estimate fits; the whole of it does not
    bench.open(path)
    bench.activate("outgrown.root:t/x")
    reading = bench.reading(expressions=["v"], chunk=100)
    assert reading.step()  # the first chunk fits the budget and is kept
    assert bench._keep.column(bench.viewer, "v") is not None
    reading.run()
    assert reading.cancelled and not reading.done
    assert bench._keep.column(bench.viewer, "v") is None
