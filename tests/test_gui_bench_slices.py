"""A cut, a page and a picture as slices of work: what each step costs, and what it answers.

The rule this build is held to is that no step of a job is longer than a slice of the tree, and
that what a job answers is what the blocking verb answers - a picture bin for bin, a count for
count, a page row for row, a fit parameter for parameter. So each verb here is stepped on a tree
of several slices, and its answer is compared with the verb it stands for, and with the engine's
own draw of the same selection, which is the standard the kept path is held to everywhere else.

Two more rules are numbers rather than feelings. A cut over a collection answers per element and
keeps no mask of the entries, so a page of rows under one is *walked* - and what a walk costs is
the slices it read, which is what these tests count at the viewer's own ``chunk``. And *Keep*
after a count reads nothing at all, which is what makes a cut typed into the box cheap.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench import _kept
from xrdroot.gui.bench._jobs import PAGE_COLUMNS, Counting
from xrdroot.gui.bench._kept import SLICE, Column, Mask, Painting, Sweeping
from xrdroot.gui.bench._picture import counted
from xrdroot.gui.bench._reading import Reading, _wider, _width
from xrdroot.gui.bench._values import occupied
from xrdroot.gui.bench.workbench import NO_FILE, RowsPage, Workbench

#: How many entries the trees here hold: four slices of a read of a hundred entries each, so that
#: every verb has steps to be counted between and a page has to look past more than one of them.
ENTRIES = 400

#: How many entries one chunk of a read is asked for here: a hundred, which is four steps of the
#: tree above and never the whole of it.
CHUNK = 100

#: What a value of the collection is: a lepton's momentum, and the same for every entry's first.
LEPTONS = 3


def leptons(at: int) -> np.ndarray[Any, Any]:
    """The values one entry's collection holds: ``at``, ``at + 1``, and so on up to the width."""
    return np.arange(at, at + LEPTONS, dtype=np.float64)


@pytest.fixture(scope="module")
def jagged(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A tree of four slices whose ``lep_pt`` is a collection and whose ``met_et`` is a number.

    The shape every ATLAS ntuple has and every cut on a lepton is about: one entry holds several
    leptons, so a cut on ``lep_pt`` is true of some of an entry's leptons and not of others, and
    no mask of the entries stands for what it keeps.
    """
    path = tmp_path_factory.mktemp("slices") / "leptons.root"
    with create(str(path)) as held:
        held["t"] = {
            "met_et": np.linspace(0.0, 400.0, ENTRIES),
            "lep_pt": [leptons(at) for at in range(ENTRIES)],
        }
    return path


@pytest.fixture
def bench(jagged: Path) -> Workbench:
    """A workbench over the lepton tree, with nothing drawn and nothing cut."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/met_et")
    return workbench


@pytest.fixture(autouse=True)
def _a_small_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every slice a job takes is a hundred entries, so that a tree of four hundred has steps."""

    def small(self: Workbench, expressions: Any) -> Any:
        if self.viewer is None:
            raise UnsupportedFeatureError(NO_FILE)
        return Reading(self.viewer, list(expressions), self._keep, CHUNK)

    monkeypatch.setattr(Workbench, "_chunked", small)
    monkeypatch.setattr(Workbench, "_slice", lambda self: CHUNK)


@contextmanager
def reading(bench: Workbench) -> Iterator[list[tuple[str, Any]]]:
    """Count what the viewer is asked for, at the verbs the workbench reads it with."""
    seen: list[tuple[str, Any]] = []
    viewer = bench.viewer
    chunk, values = type(viewer).chunk, type(viewer).values
    rows_at, page = type(viewer).rows_at, type(viewer).page
    passing_at = type(viewer).passing_at

    def counted_chunk(expressions: Any, start: int = 0, stop: Any = None) -> Any:
        seen.append(("chunk", (start, stop)))
        return chunk(viewer, expressions, start, stop)

    def counted_values(expressions: Any, cut: Any = None, entries: Any = None) -> Any:
        seen.append(("values", (tuple(expressions), cut)))
        return values(viewer, expressions, cut, entries)

    def counted_rows(numbers: Any, columns: Any = None) -> Any:
        seen.append(("rows_at", len(np.asarray(numbers))))
        return rows_at(viewer, numbers, columns)

    def counted_passing(numbers: Any, columns: Any = None, cut: Any = None) -> Any:
        seen.append(("passing_at", len(np.asarray(numbers))))
        return passing_at(viewer, numbers, columns, cut)

    def counted_page(start: int = 0, stop: Any = None, columns: Any = None) -> Any:
        seen.append(("page", (start, stop)))
        return page(viewer, start, stop, columns)

    viewer.chunk, viewer.values = counted_chunk, counted_values
    viewer.rows_at, viewer.page = counted_rows, counted_page
    viewer.passing_at = counted_passing
    try:
        yield seen
    finally:
        for name in ("chunk", "values", "rows_at", "page", "passing_at"):
            delattr(viewer, name)


def ran(job: Any) -> Any:
    """Step a job to its end, and hand back its answer."""
    while job.step():
        continue
    assert job.done and not job.cancelled
    return job.result


# -- a cut, counted a slice at a time -------------------------------------------------------


def test_a_cut_over_a_collection_is_counted_a_slice_at_a_time_and_answers_what_the_engine_says(
    bench: Workbench,
) -> None:
    """``lep_pt > 100`` keeps fills and not entries, and the sliced count is the engine's number."""
    for text in ("lep_pt > 100", "met_et > 100", "lep_pt > 100 && met_et > 200"):
        engine = counted(bench.viewer, text)
        job = bench.cutting(text)
        assert isinstance(job, Counting)
        made = ran(job)
        assert (made.passed, made.total) == engine, text


def test_a_count_says_which_slice_of_the_entries_it_has_reached(
    bench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Between two slices the count so far is what a face paints, and the share is the count's."""
    monkeypatch.setattr(
        Workbench, "_slicing",
        lambda self, text: self._keep.sliced(self.viewer, text, CHUNK))  # fmt: skip
    job = bench.cutting("lep_pt > 100")
    job.step()  # the first chunk of the branch the cut reads
    assert job.fraction == pytest.approx(CHUNK / ENTRIES) and job.detail  # the read's own count
    while job._slices is None:  # the read runs out, and the count begins
        assert job.step()
    assert job.fraction == pytest.approx(CHUNK / ENTRIES)
    assert job.detail == "100 of 400 entries"  # the count's own share, in its own words
    while job.step():
        continue
    assert job.done and job.fraction == 1.0 and job.detail == ""  # an answer, and no count beside


def test_keeping_a_cut_that_was_just_counted_reads_nothing(bench: Workbench) -> None:
    """*Keep* adopts the answer the count made: the cut box's own branches are read for neither."""
    bench.try_cut("met_et > 100")
    with reading(bench) as reads:
        name = bench.keep("kept")
    assert name == "kept" and reads == []


def test_a_count_the_kept_values_cannot_make_is_the_engine_s_count(
    bench: Workbench, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A selection whose values cannot be sliced is counted as it always was, in its own words."""

    class Broken:
        """A walk that cannot work one slice out, as a value a formula cannot read would not."""

        @property
        def fraction(self) -> float:
            return 0.0

        @property
        def detail(self) -> str:
            return ""

        def step(self) -> bool:
            raise ValueError("this selection cannot be worked out a slice at a time")

        @property
        def count(self) -> int:
            return 0

    monkeypatch.setattr(Workbench, "_slicing", lambda self, text: Broken())
    made = bench.try_cut("met_et > 100")
    assert made.ok and made.passed == counted(bench.viewer, "met_et > 100")[0]


# -- a page, read from where a walk found it ------------------------------------------------


def test_a_page_of_rows_under_a_cut_over_a_collection_reads_only_its_rows(
    bench: Workbench,
) -> None:
    """A page is the entries a walk found, read on their own - never the table read whole.

    The walk is a slice of the cut's own branch a step, and the page is one read of the entry
    numbers it reached: no read of the whole table, and no read of a column of a million entries
    to show fifty of them.
    """
    assert bench.try_cut("lep_pt > 100").ok  # which reads the branch the cut is over, once
    with reading(bench) as reads:
        page = bench.rows(0, 10)
    assert reads == [("passing_at", 10)]  # the page's own ten rows, and nothing else at all
    assert page.passing == 301 and len(page.rows) == 10
    assert page.rows[0][-1] == "101"  # the tallest lepton the first entry has that passes


def test_a_page_walks_the_tree_a_slice_a_step_when_the_values_are_not_kept(
    bench: Workbench,
) -> None:
    """Nothing kept, and the walk reads the cut's own branch a slice at a time, never the table."""
    assert bench.try_cut("lep_pt > 100").ok
    bench._keep.forget()
    with reading(bench) as reads:
        page = bench.rows(0, 10)
    assert _nothing_whole(reads)  # never the whole table, nor one column of it
    assert [one[1] for one in reads if one[0] == "passing_at"] == [10]  # and the page's own rows
    assert page.passing == 301 and len(page.rows) == 10


def _nothing_whole(reads: list[tuple[str, Any]]) -> bool:
    """Whether every read was a slice of one branch: no page of the table and no whole column."""
    assert "page" not in [one[0] for one in reads]
    assert "values" not in [one[0] for one in reads]
    slices = [one[1] for one in reads if one[0] == "chunk"]
    return bool(slices) and all(stop - start <= SLICE for start, stop in slices)


def test_a_second_page_of_the_same_cut_walks_nothing(bench: Workbench) -> None:
    """What the walk found is kept, so the page after it is a lookup and its own rows."""
    assert bench.try_cut("lep_pt > 100").ok
    first = bench.rows(0, 10)
    with reading(bench) as reads:
        second = bench.rows(10, 10)
    assert [one[0] for one in reads] == ["passing_at"]
    assert second.passing == first.passing and len(second.rows) == 10
    assert second.rows[0] != first.rows[0]


def test_a_page_past_the_entries_a_walk_found_is_no_rows(bench: Workbench) -> None:
    """A page off the end of a walked selection is empty, and the table still knows its length."""
    assert bench.try_cut("lep_pt > 100").ok
    bench.rows(0, 1)
    page = bench.rows(10_000, 10)
    assert page.rows == () and page.passing > 0


def test_a_page_under_a_selection_no_walk_can_describe_is_the_engine_s(
    tmp_path: Path,
) -> None:
    """A tree of words has no number to slice, so a page under a cut is the engine's own read.

    The engine reads the table whole and the page is cut down from it - one ``page`` call, and
    the one page of a tree this build never slices, because there is no number in it to slice.
    """
    path = tmp_path / "words.root"
    with create(str(path)) as held:
        held["t"] = {"word": np.array([f"w{at}" for at in range(20)])}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("words.root:t/word")
    workbench.viewer.scratch = 'word != "w3"'
    with reading(workbench) as reads:
        page = workbench.rows(0, 5)
    assert [one[0] for one in reads] == ["page"]
    assert isinstance(page, RowsPage) and len(page.rows) == 5


def test_a_page_with_no_live_cut_at_all_is_a_stretch_of_entry_numbers() -> None:
    """A blank cut is no selection, and a page under one is the engine's page and nothing else."""
    assert Workbench()._live_texts() == ()
    empty = Workbench()
    assert empty._walked(None, "") is None


# -- a picture, binned a slice at a time ----------------------------------------------------


def test_a_picture_read_in_slices_is_the_picture_the_engine_draws(jagged: Path) -> None:
    """Every chunk is binned into the picture already booked, and the whole is the engine's own."""
    one, two = Workbench(), Workbench()
    for workbench in (one, two):
        workbench.open(jagged)
        workbench.activate("leptons.root:t/lep_pt")
    stepped = ran(two.showing("lep_pt"))
    blocking = one.show("lep_pt")
    assert np.array_equal(stepped.bars[-1].edges, blocking.bars[-1].edges)
    assert np.array_equal(stepped.bars[-1].values, blocking.bars[-1].values)
    assert stepped.entries == blocking.entries


def test_the_partial_pictures_of_a_read_are_accumulated_and_never_re_binned(
    jagged: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each entry is handed to the binner once, however often a face paints between the steps.

    A picture made from every entry read *so far* on every step is a read of seventy-two million
    entries binning a hundred million of them; a picture filled a chunk at a time bins each entry
    once, and the pictures between the steps are the histogram as it stands.
    """
    handed = 0
    original = Painting.feed

    def watched(self: Painting, values: Any, keep: Any = None) -> None:
        nonlocal handed
        handed += len(values[next(iter(values))])
        return original(self, values, keep)

    monkeypatch.setattr(Painting, "feed", watched)
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    job = workbench.showing("lep_pt")
    while job.step():
        painted = workbench.plot_data  # what a face paints between a step, for no binning at all
        assert painted.entries <= ENTRIES
    assert handed == ENTRIES  # every entry once, however often the picture was painted
    assert workbench.plot_data.entries == ENTRIES * LEPTONS  # a fill per lepton of them


def test_a_picture_that_nothing_can_be_kept_of_is_the_engine_s(
    jagged: Path,
) -> None:
    """A budget no column fits is the engine's own draw, and the painting is abandoned."""
    workbench = Workbench()
    workbench.budget = 1
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    shown = workbench.show("lep_pt")
    assert workbench._keep.column(workbench.viewer, "lep_pt") is None
    assert shown.entries == ENTRIES * LEPTONS and shown.bars


def test_a_picture_under_a_cut_nobody_has_counted_is_the_engine_s(jagged: Path) -> None:
    """A cut whose answer is not held is the engine's own draw of the picture."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    workbench.show("lep_pt")
    workbench.viewer.scratch = "met_et > 200"
    assert workbench._painting_for() is None


@pytest.mark.parametrize("model", ["exponential"])
def test_a_painting_of_a_selection_that_weighs_an_entry_is_refused(
    bench: Workbench, model: str,
) -> None:
    """A weight of two is not a mask of booleans, and a picture of one is the engine's."""
    with pytest.raises(Exception, match="drawn by the engine"):
        Painting(bench.viewer, bench._keep, "met_et", Mask(np.ones(ENTRIES, bool), weighs=True))


# -- the walk's own answers -----------------------------------------------------------------


def test_a_walk_says_how_far_through_the_entries_it_has_reached(bench: Workbench) -> None:
    """A walk of a selection over a collection decides a slice of the entries at a step."""
    walk = bench._keep.sliced(bench.viewer, "lep_pt > 100", CHUNK, collect=True)
    assert walk is not None and not walk.done
    assert walk.rows == ENTRIES and walk.detail == "0 of 400 entries"
    assert walk.step()  # one slice: a hundred entries decided
    assert walk.fraction == pytest.approx(0.25) and walk.count > 0
    assert walk.detail == "100 of 400 entries"
    assert walk.numbers(10).tolist() == [99]  # the one entry of the slice whose leptons pass
    assert walk.mask is None  # a selection per element keeps no mask of the entries


def test_a_walk_that_is_over_keeps_the_entries_that_have_a_element_kept(
    bench: Workbench,
) -> None:
    """What the walk keeps is the entries with any element kept, and it is asked for once."""
    walk = bench._keep.sliced(bench.viewer, "lep_pt > 100", CHUNK, collect=True)
    assert walk is not None
    while walk.step():
        continue
    assert walk.done and not walk.step() and walk.fraction == 1.0
    assert walk.passing == 301  # the entries whose leptons reach the threshold: 400 - 99
    assert walk.entries_mask().count == walk.passing


def test_a_walk_that_is_not_a_page_says_it_keeps_no_numbers(bench: Workbench) -> None:
    """A count of a selection over a collection keeps fills and not numbers: no page of them."""
    walk = bench._keep.sliced(bench.viewer, "lep_pt > 100", CHUNK)  # four slices of the tree
    assert walk is not None
    assert walk.run() is None  # no mask of the entries, for the reason the docstring gives
    assert walk.passing == 0 and walk.numbers(10).size == 0


def test_a_page_whose_walk_is_several_slices_says_how_far_it_has_reached(
    jagged: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A page of a tree nothing is kept of walks the branch a slice a step, and says which."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/met_et")
    assert workbench.try_cut("lep_pt > 100").ok
    workbench._keep.forget()
    monkeypatch.setattr(
        Workbench, "_walking",
        lambda self, need: self._keep.sliced(self.viewer, self._live_cut(), CHUNK, collect=True),
    )  # fmt: skip
    job = workbench.paging(0, 10)
    assert job.fraction is None and job.detail == "Reading rows 0 to 10"
    job.step()
    assert job.fraction == pytest.approx(CHUNK / ENTRIES) and job.detail == "100 of 400 entries"
    while job.step():
        continue
    assert job.fraction == 1.0 and job.detail == "Reading rows 0 to 10"
    assert len(job.result.rows) == 10


def test_where_a_column_s_entries_are_is_nothing_when_none_of_them_is_a_number() -> None:
    """A column of nothing but NaN and infinity occupies nowhere, and says so rather than answer."""
    empty = Column(np.array([np.nan, np.inf, -np.inf, np.nan]), None, 4)
    assert occupied(empty) is None
    assert occupied(empty, moment=2) is None  # and a slice at a time is the same answer


def test_a_page_of_a_tree_with_no_number_in_it_is_the_engine_s(tmp_path: Path) -> None:
    """A tree of words has no number to slice, so a page under a cut is read the old way."""
    path = tmp_path / "words.root"
    with create(str(path)) as held:
        held["t"] = {"word": np.array([f"w{at}" for at in range(20)])}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("words.root:t/word")
    workbench.viewer.scratch = 'word != "w3"'
    page = workbench.rows(0, 5)
    assert len(page.rows) == 5 and page.passing == 19


def test_a_page_of_rows_is_read_from_names_as_root_spells_them(bench: Workbench) -> None:
    """A page is asked for by a list, by ``a:b`` or by nothing, and the viewer reads all three."""
    viewer = bench.viewer
    assert list(viewer.passing_at([0, 1], "met_et:lep_pt")) == ["met_et", "lep_pt"]
    assert list(viewer.passing_at([0, 1], ["met_et"])) == ["met_et"]
    assert set(viewer.passing_at([0, 1])) == {one.name for one in viewer.columns()}


def test_a_status_bar_after_a_count_is_the_count_it_made(bench: Workbench) -> None:
    """The status bar's share is the number the count left behind, and not a second pass."""
    assert bench.try_cut("lep_pt > 100").ok
    with reading(bench) as reads:
        check = bench.check()
        said = bench.status()
    assert reads == []  # the count is a number in hand, and the sentence reads it
    fills = counted(bench.viewer, "lep_pt > 100")[0]
    assert check.ok and check.passed == fills
    assert f"{fills:,} pass" in said


def test_a_cut_row_is_the_count_its_try_made(bench: Workbench) -> None:
    """A cut over a collection's row in the list is its count, not a pass over the tree."""
    assert bench.try_cut("lep_pt > 100").ok
    bench.keep("hard")
    with reading(bench) as reads:
        rows = bench.cut_rows()
    assert reads == []
    assert [one.passed for one in rows] == [counted(bench.viewer, "lep_pt > 100")[0]]


def test_a_collection_s_offsets_are_kept_in_the_narrowest_integer_that_holds_them() -> None:
    """An offset is a count of values: four bytes hold a tree's, and eight are half a column."""
    assert _width(400) is np.int32
    assert _width(np.iinfo(np.int32).max) is np.int32
    assert _width(np.iinfo(np.int32).max + 1) is np.int64
    narrow = np.zeros(3, dtype=np.int32)
    assert _wider(None, 2**31) is None  # a plain column keeps no offsets at all
    assert _wider(narrow, 4) is narrow  # and one that fits is not copied
    wider = _wider(narrow, 2**31)
    assert wider is not None and wider.dtype == np.int64 and wider.size == 3


def test_a_jagged_column_kept_from_a_read_holds_its_offsets_in_four_bytes(jagged: Path) -> None:
    """A read of a collection keeps an offset table four bytes an entry wide, not eight."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    workbench.show("lep_pt")
    held = workbench._keep.column(workbench.viewer, "lep_pt")
    assert held is not None and held.offsets is not None
    assert held.offsets.dtype == np.int32
    assert int(held.offsets[-1]) == ENTRIES * LEPTONS


# -- a step of each verb, counted at the viewer -------------------------------------------------


def test_a_showing_step_touches_one_slice_of_the_entries(bench: Workbench) -> None:
    """A picture's step reads one chunk of the tree, and never more of it than the chunk."""
    with reading(bench) as reads:
        job = bench.showing("lep_pt")
        while job.step():
            continue
    touched = [one for one in reads if one[0] == "chunk"]
    assert len(touched) == ENTRIES // CHUNK  # four slices of a tree of four hundred entries
    assert all(stop - start == CHUNK for _, (start, stop) in touched)
    assert job.done


def test_a_cutting_step_touches_one_slice_of_the_entries(bench: Workbench) -> None:
    """A cut's step reads one chunk, and then counts one slice of the values it already has."""
    with reading(bench) as reads:
        job = bench.cutting("lep_pt > 100")
        while job.step():
            continue
    chunks = [one for one in reads if one[0] == "chunk"]
    assert chunks and all(stop - start <= CHUNK for _, (start, stop) in chunks)
    assert job.done and ran(job).passed == counted(bench.viewer, "lep_pt > 100")[0]


def test_a_keeping_step_touches_no_entry_of_the_tree(bench: Workbench) -> None:
    """*Keep* after a count is the answer the count kept: not one entry is asked for again."""
    assert bench.try_cut("met_et > 100").ok
    with reading(bench) as reads:
        page = bench.paging(0, 1)  # any gesture after it, and the teller is the reads it makes
        while page.step():
            continue
    assert [one[0] for one in reads] == ["rows_at"]  # its own rows, and no pass for the count
    with reading(bench) as reads:
        assert bench.keep("kept") == "kept"
    assert reads == []


def test_a_paging_step_touches_a_group_of_the_page_s_columns(wide: Path) -> None:
    """A page's rows come in a few columns a step, so no step is eighty-one baskets at once."""
    workbench = Workbench()
    workbench.open(wide)
    workbench.activate("wide.root:t/a0")
    with reading(workbench) as reads:
        job = workbench.paging(0, 10)
        while job.step():
            continue
    groups = [one for one in reads if one[0] == "page"]
    assert len(groups) == -(-WIDE // PAGE_COLUMNS)  # twelve columns, eight to a step
    assert len(job.result.rows) == 10 and len(job.result.columns) == WIDE
    assert job.done


#: How many columns the wide tree holds: more than one step of a page reads.
WIDE = 12


@pytest.fixture
def wide(tmp_path: Path) -> Path:
    """A tree of twelve numeric columns: a page of it is two reads, one of eight and one of four."""
    path = tmp_path / "wide.root"
    with create(str(path)) as held:
        held["t"] = {f"a{at}": np.arange(200.0) + at for at in range(WIDE)}
    return path


def test_a_page_asked_for_again_reads_nothing(bench: Workbench) -> None:
    """The page just read is kept while nothing it was read under changed: it is a lookup."""
    assert bench.try_cut("lep_pt > 100").ok
    first = bench.rows(0, 5)
    with reading(bench) as reads:
        again = bench.rows(0, 5)
    assert reads == [] and again == first
    with reading(bench) as reads:
        assert bench.rows(0, 6) != first  # another page is another read
    assert [one[0] for one in reads] == ["passing_at"]


# -- a picture painted a slice at a time under a selection over a collection ------------------


def test_a_picture_under_a_cut_over_a_collection_is_painted_a_slice_at_a_time(
    bench: Workbench,
) -> None:
    """The one picture no read fills is filled a slice of entries a step, and says how far it is."""
    assert bench.try_cut("lep_pt > 100").ok
    painting = Painting(bench.viewer, bench._keep, "lep_pt", None, bins=None,
                        selection=bench._live_cut())  # fmt: skip
    sweep = Sweeping(bench.viewer, bench._keep, painting, "lep_pt > 100", chunk=CHUNK)
    assert sweep.rows == ENTRIES and not sweep.done and sweep.fraction == 0.0
    assert sweep.detail == "0 of 400 entries"
    steps = 0
    while sweep.step():
        steps += 1
    assert steps == ENTRIES // CHUNK - 1  # a slice a step, and the last one ends it
    assert sweep.done and sweep.fraction == 1.0 and sweep.step() is False
    assert painting.histogram().selected == counted(bench.viewer, "lep_pt > 100")[0]


def test_a_picture_under_a_cut_over_a_collection_is_bit_for_bit_the_engine_s(jagged: Path) -> None:
    """The fills are the engine's own, in its own order: the picture is the one it draws."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    workbench.viewer.scratch = "lep_pt > 100"
    painted = workbench._painting_wanted()
    assert isinstance(painted, Sweeping)
    while painted.step():
        continue
    stepped = painted.painting.histogram()
    engine = workbench._draw("lep_pt")
    assert np.array_equal(np.asarray(stepped.edges()), np.asarray(engine.edges()))
    assert np.array_equal(np.asarray(stepped.values()), np.asarray(engine.values()))
    assert stepped.selected == engine.selected


def test_a_selection_that_weighs_an_entry_gives_up_the_painting(jagged: Path) -> None:
    """A weight of two is not a fill of weight one, and the picture is the engine's instead."""
    workbench = Workbench()
    workbench.open(jagged)
    workbench.activate("leptons.root:t/lep_pt")
    workbench.viewer.scratch = "lep_pt"  # true of every element, and a weight of its own value
    painting = Painting(workbench.viewer, workbench._keep, "lep_pt", None)
    sweep = Sweeping(workbench.viewer, workbench._keep, painting, "lep_pt", chunk=CHUNK)
    with pytest.raises(UnsupportedFeatureError, match="weighs each entry"):
        sweep.step()


def test_a_picture_and_a_selection_of_two_shapes_are_refused(bench: Workbench) -> None:
    """Values that pair with neither the entries nor the fills are not one picture, and say so."""
    painting = Painting(bench.viewer, bench._keep, "met_et", None)
    with pytest.raises(UnsupportedFeatureError, match="do not pair"):
        painting.feed_elements({"met_et": np.arange(3.0)}, np.ones(4, dtype=bool))
    painting.feed_elements({"met_et": np.arange(3.0)}, np.zeros(3, dtype=bool))
    assert painting.histogram().selected == 0  # a slice the selection keeps none of fills nothing
    # A column of one value per entry, under a selection that answers once per element: the entry
    # is repeated over its elements, which is what the engine's own fill of it does.
    runs = np.array([2, 1, 1])
    painting.feed_elements({"met_et": np.array([1.0, 2.0, 3.0])}, np.ones(4, dtype=bool), runs)
    assert painting.histogram().selected == 4


def test_an_explore_paints_the_picture_under_its_cut_a_slice_at_a_time(
    bench: Workbench,
) -> None:
    """A fit is made to bars that are up: the picture is painted first, a slice a step."""
    bench.activate("leptons.root:t/lep_pt")
    assert bench.try_cut("lep_pt > 100").ok
    job = bench.exploring()
    job.step()
    assert job.fraction is not None and job.detail.endswith("entries")  # the picture's own words
    seen = 0
    while job.step():
        if bench._outline is not None and not seen:
            # The shape the cut took away, while it is being painted behind the bars.
            assert next(iter(bench.plot_data.bars)).label.endswith("before the cut")
            seen += 1
    assert seen == 1  # the outline is a sweep of its own, and a face reads it as it comes
    assert job.done and job.fraction == 1.0 and job.detail == "10 of 10 functions"
    assert bench.tiles and bench._painting is None and bench._paint is not None


def test_an_explore_whose_picture_cannot_be_painted_draws_the_engine_s(bench: Workbench) -> None:
    """A selection the fill cannot honour is given up at the step, and the bars are the engine's."""
    bench.activate("leptons.root:t/lep_pt")
    bench.viewer.scratch = "lep_pt"  # weighs every entry by its own momentum
    job = bench.exploring()
    while job.step():
        continue
    assert job.done and bench._painting is None and bench._outline is None
    assert bench._paint is not None and bench._paint[1][-1].values.sum() > 0


def test_the_outline_behind_the_bars_is_filled_once_and_then_looked_up(bench: Workbench) -> None:
    """The shape a cut took away is a pass over the column: drawn once, and then a lookup."""
    bench.activate("leptons.root:t/lep_pt")
    bench.show("lep_pt")
    assert bench.try_cut("lep_pt > 100").ok
    bars = bench._bars_of(bench._draw("lep_pt"))
    assert next(one.label for one in bars).endswith("before the cut")
    with reading(bench) as reads:
        again = bench._bars_of(bench._draw("lep_pt"))
    assert reads == [] and np.array_equal(bars[0].values, again[0].values)


def test_a_picture_a_read_is_filling_is_not_painted_a_second_time(bench: Workbench) -> None:
    """A read that is filling this very picture is the painting: nothing else starts one."""
    assert bench.try_cut("met_et > 100").ok
    filling = Painting(bench.viewer, bench._keep, "met_et", None)  # a read's own picture
    bench._painting = filling
    try:
        assert bench._painting_wanted() is None
    finally:
        bench._painting = None
    bench._paint = (bench._paint_state(), (), filling)  # the bars for this state, on the pad
    assert bench._painting_wanted() is None
    bench._paint = None


def test_a_picture_with_no_cut_at_all_is_the_draw_it_always_was(bench: Workbench) -> None:
    """Nothing is selected, so nothing is painted here: the draw of a whole column is a read's."""
    bench._paint = None  # the state has moved on since the picture was drawn, and nothing is cut
    assert bench._live_texts() == () and bench._painting_wanted() is None


def test_a_cut_the_fill_cannot_read_is_not_painted_at_all(bench: Workbench) -> None:
    """A selection that does not compile is the engine's own refusal, and no picture of ours."""
    bench.viewer.scratch = "met_et >>"
    assert bench._painting_wanted() is None


def test_an_outline_that_cannot_be_painted_is_the_engine_s(bench: Workbench) -> None:
    """Where the fill cannot make the shape behind the bars, the bars keep the shape they had."""
    bench.activate("leptons.root:t/lep_pt")
    bench.show("lep_pt")
    assert bench.try_cut("lep_pt > 100").ok
    drawn = bench._draw("lep_pt")
    bench._before_kept = None

    def refuse(*_args: Any, **_named: Any) -> Any:
        raise ValueError("this outline cannot be filled a slice at a time")

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(_kept, "Painting", refuse)
        assert bench._outline_wanted(bench._painting, drawn) is None
    finally:
        monkeypatch.undo()
    assert bench._slice() == CHUNK  # a slice of a job is the chunk this test reads with


def test_a_painting_of_values_the_budget_did_not_hold_reads_the_tree(bench: Workbench) -> None:
    """No kept column is no reason to give up: the slice is read from the tree, one at a time."""
    bench.activate("leptons.root:t/lep_pt")
    assert bench.try_cut("lep_pt > 100").ok
    bench.budget = 1  # nothing is held, so there is no column to paint from
    bench._keep.forget()
    sweep = bench._painting_wanted()
    assert isinstance(sweep, Sweeping)
    with reading(bench) as reads:
        sweep.step()
    assert [one[0] for one in reads] == ["chunk"]  # one slice of the tree, and not the tree
    assert sweep.fraction == pytest.approx(CHUNK / ENTRIES)


def test_an_outline_that_fails_half_way_is_dropped(bench: Workbench) -> None:
    """An outline the fill cannot finish is let go of, and the bars keep the shape they had."""
    painting = Painting(bench.viewer, bench._keep, "met_et", None)
    bench._painting = painting
    bench._outline = painting  # a sweep that raises on its own first step
    original = Sweeping.step
    assert bench.try_cut("met_et > 100").ok

    def broken(self: Sweeping) -> bool:
        raise ValueError("this outline cannot be filled")

    try:
        Sweeping.step = broken  # type: ignore[method-assign]
        assert list(bench._outline_steps()) == []
    finally:
        Sweeping.step = original  # type: ignore[method-assign]
        bench._painting, bench._outline = None, None
    assert bench._outline is None


def test_a_fitted_parameter_of_the_bars_equals_the_one_the_blocking_fit_gives(
    tmp_path: Path,
) -> None:
    """A fit is made to the picture's own bars, so a picture read in slices is fitted the same.

    The parameter of the fit is the number a reader acts on, and it is the one thing in this
    window that is not a count of entries: if the picture a read paints differed from the picture
    a draw paints by one entry in one bin, the width of the peak would be a different number.
    """
    path = tmp_path / "peak.root"
    drawn_at = np.random.default_rng(7).normal(50.0, 4.0, 4_000)
    with create(str(path)) as held:
        held["t"] = {"m": drawn_at}
    stepped, blocking = Workbench(), Workbench()
    for workbench in (stepped, blocking):
        workbench.open(path)
        workbench.activate("peak.root:t/m")
    ran(stepped.showing("m"))
    blocking.show("m")
    sliced, drawn = stepped.fit("gaus"), blocking.fit("gaus")
    assert sliced.kind == drawn.kind == "fit"
    assert len(sliced.summary) >= 3 and tuple(sliced.summary) == tuple(drawn.summary)
    assert sliced.rows == drawn.rows
