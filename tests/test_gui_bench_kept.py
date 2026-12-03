"""What is kept, and the promise that a picture off it is the picture the engine draws.

The whole of this build rests on one claim: a histogram binned from the values kept, under the
mask a cut keeps, is bin for bin - the same edges, the same contents, the same errors, the same
count of fills - the histogram ``TTree::Draw`` makes of the same selection. That claim is not argued
here, it is checked: every chart of the demo tree's branches is drawn both ways and the two are
compared array by array. Beside it are the rules that keep the memory bounded and the ones that say
when the kept path must stand aside, because a picture it cannot honour has to go to the engine
rather than be answered wrong.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.file import open_root
from xrdroot.gui.bench._demo import write_demo
from xrdroot.gui.bench._kept import (
    BUDGET,
    SLICE,
    WINDOW,
    Column,
    Held,
    Mask,
    histogram,
    keepable,
)
from xrdroot.gui.bench._picture import profile_of
from xrdroot.gui.bench._reading import Reading
from xrdroot.gui.bench._values import read, stats_rows
from xrdroot.gui.bench.workbench import Workbench
from xrdroot.jagged import Jagged
from xrdroot.treeview import TTreeViewer
from xrdroot.viewsession import join

#: The committed file whose tree holds a fixed-size array per entry, a split object's members, a
#: string column and rows of different lengths: the shapes the kept path has to stand aside for.
SPLIT = Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root"


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> TTreeViewer:
    """The demo file's tree, as the viewer reads it: ``m``, ``pt``, ``eta`` and ``nj``."""
    return TTreeViewer(open_root(write_demo(tmp_path_factory.mktemp("kept")))["events"])


@pytest.fixture(scope="module")
def split() -> TTreeViewer:
    """The committed split tree, opened read-only: the shapes a kept column cannot reproduce."""
    return TTreeViewer(open_root(str(SPLIT))["tree"])


@pytest.fixture
def many(tmp_path: Path) -> TTreeViewer:
    """A tree of rows of different lengths, and one column of one number per entry beside it."""
    path = tmp_path / "many.root"
    with create(str(path)) as held:
        held["t"] = {
            "x": np.arange(6.0),
            "v": [np.arange(one % 3, dtype=float) for one in range(6)],
        }
    return TTreeViewer(open_root(str(path))["t"])


@pytest.fixture
def two(tmp_path: Path) -> TTreeViewer:
    """A tree whose two collections are of different lengths entry by entry."""
    path = tmp_path / "two.root"
    with create(str(path)) as held:
        held["t"] = {
            "a": [np.arange(2.0), np.arange(2.0)],
            "b": [np.arange(1.0), np.arange(2.0)],
        }
    return TTreeViewer(open_root(str(path))["t"])


def _kept(viewer: TTreeViewer, expressions: Any, cut: str = "") -> Held:
    """A store holding ``expressions`` and the branches ``cut`` reads, each read to the end."""
    held = Held()
    names = [*[str(one) for one in expressions], *held.branches(viewer, cut)]
    Reading(viewer, names, held).run()
    return held


def _both(
    viewer: TTreeViewer, expression: str, cut: str = "", bins: Any = None, option: str = ""
) -> tuple[Any, Any]:
    """The engine's draw of one picture and the same picture from the values kept."""
    held = _kept(viewer, expression.split(":"), cut)
    engine = viewer.plot(expression, cut=cut, bins=bins, option=option, record=False)
    made = held.drawn(viewer, expression, (cut,) if cut else (), bins=bins, option=option,
                      selection=cut)  # fmt: skip
    return engine, made


# -- the two paths, held against each other ------------------------------------------------------


#: One case per way of drawing: a distribution, an integer branch, a formula, a cut, a binning the
#: boxes gave, two axes binned and drawn as a profile, and a two-axis picture under a cut.
CASES = [
    ("m", "", None, ""),
    ("nj", "", None, ""),
    ("eta", "abs(eta) < 1", None, ""),
    ("sqrt(pt)", "", None, ""),
    ("m", "pt > 20", None, ""),
    ("m", "", (37, 0.0, 12.0), ""),
    ("pt:m", "", ((20, 0.0, 60.0), (10, 3.0, 9.0)), ""),
    ("pt:m", "m > 4", ((20, 0.0, 60.0), (10, 3.0, 9.0)), ""),
    ("pt:m", "", (20, 0.0, 60.0), "PROF"),
    ("nj", "m > 4", (5, -0.5, 4.5), ""),
    ("m", "", None, "e"),
]


@pytest.mark.parametrize(("expression", "cut", "bins", "option"), CASES)
def test_a_picture_from_kept_values_is_the_engine_s_own_draw_bin_for_bin(
    demo: TTreeViewer, expression: str, cut: str, bins: Any, option: str
) -> None:
    """Edges, contents, errors and fills: every number a picture is made of, both ways."""
    engine, made = _both(demo, expression, cut, bins, option)
    assert made is not None
    for axis in range(len(engine.axes)):
        assert np.array_equal(np.asarray(engine.edges(axis), dtype=float),
                              np.asarray(made.edges(axis), dtype=float))  # fmt: skip
    assert np.array_equal(np.asarray(engine.values(), dtype=float),
                          np.asarray(made.values(), dtype=float))  # fmt: skip
    assert np.array_equal(np.asarray(engine.errors(), dtype=float),
                          np.asarray(made.errors(), dtype=float))  # fmt: skip
    assert int(engine.selected) == int(made.selected)


def test_a_profile_from_kept_values_holds_the_same_means_and_counts(demo: TTreeViewer) -> None:
    """A profile's bins hold a mean and the number of entries behind it, and both are the same."""
    engine, made = _both(demo, "pt:m", "", (20, 0.0, 60.0), "PROF")
    assert made is not None
    assert np.array_equal(np.asarray(engine.bin_entries(), dtype=float),
                          np.asarray(made.bin_entries(), dtype=float))  # fmt: skip


def test_the_outline_before_the_cut_is_the_same_column_binned_with_no_mask(
    demo: TTreeViewer,
) -> None:
    """The shape behind the bars is one histogram of one column, cut and uncut."""
    held = _kept(demo, ["m"], "pt > 20")
    axis = held.drawn(demo, "m", ("pt > 20",))  # type: ignore[union-attr]
    assert axis is not None
    booked = (int(axis.axes[0].nbins), float(axis.axes[0].low), float(axis.axes[0].high))
    before = held.drawn(demo, "m", (), bins=booked)
    engine = demo.plot("m", cut="", bins=booked, record=False)
    assert before is not None
    assert np.array_equal(np.asarray(before.values()), np.asarray(engine.values()))
    assert int(before.selected) == int(engine.selected) == demo.entries


def test_a_cut_kept_as_a_mask_keeps_what_the_engine_says_it_keeps(demo: TTreeViewer) -> None:
    """Every count the window shows is this number, so it is the engine's number."""
    held = _kept(demo, ["pt", "eta", "nj"])
    for cut in ("pt > 20", "nj >= 2 && pt > 20", "(4 <= pt && pt < 8) || eta < 0"):
        mask = held.mask(demo, cut)
        assert mask is not None
        assert mask.count == int(demo.plot("m", cut=cut, record=False).selected)


def test_two_cuts_anded_are_the_selection_they_spell(demo: TTreeViewer) -> None:
    """The live selection is the cuts joined with ``&&``, so its answer is their masks anded."""
    held = _kept(demo, ["pt", "eta", "nj"])
    both = held.passing(demo, ("pt > 20", "nj >= 2"))
    assert both is not None
    one = held.mask(demo, "pt > 20")
    assert one is not None
    assert both.count == np.count_nonzero(one.passing & held.mask(demo, "nj >= 2").passing)  # type: ignore[union-attr]
    assert both.count == int(demo.plot("m", cut="pt > 20 && nj >= 2", record=False).selected)


def test_a_selection_that_cuts_nothing_is_the_mask_of_every_entry(demo: TTreeViewer) -> None:
    """No cut is a mask that keeps everyone, which is what an unselected draw fills."""
    held = Held()
    whole = held.mask(demo, "")
    assert whole is not None and whole.everything and whole.count == demo.entries
    assert held.mask(demo, None) is not None
    assert held.passing(demo, ()) is not None


def test_values_of_a_collection_are_its_elements_for_the_entries_the_cut_keeps(
    many: TTreeViewer,
) -> None:
    """A cut is over entries, so an entry that passes brings every element it holds with it."""
    held = _kept(many, ["v"], "x > 2")
    found = held.values(many, ["v"], "x > 2")
    assert found is not None
    rows = many.tree.arrays(["v"], 0, None, cut="x > 2")["v"]
    assert isinstance(rows, Jagged)
    assert np.array_equal(found["v"], rows.flat)


def test_a_column_of_one_number_per_entry_is_a_value_an_entry_and_no_offsets() -> None:
    """A plain column's entry counts itself, and its shaped form is the array it holds."""
    column = Column.of(np.arange(3.0), 3)
    assert not column.loops and column.lengths().tolist() == [1, 1, 1]
    assert np.array_equal(column.lengths(), np.ones(3, dtype=np.int64))


def test_a_column_of_a_collection_keeps_the_width_the_tree_stored_it_in() -> None:
    """The kept form of a collection is one flat array and where each entry's run begins.

    The values are five ``float32`` values and the offsets are four 64-bit numbers: what the file
    wrote four bytes each and what addresses them eight, which is what a column of a collection
    costs however wide a sum over it is taken.
    """
    column = Column.of(Jagged(np.arange(5.0, dtype=np.float32), np.array([0, 2, 2, 5])), 3)
    assert column.loops and column.rows == 3
    assert column.lengths().tolist() == [2, 0, 3]
    assert column.content.dtype == np.float32
    assert column.nbytes == 5 * 4 + 4 * 8
    assert isinstance(column.shaped(), Jagged)
    assert np.array_equal(column.take(np.array([True, False, True])), [0.0, 1.0, 2.0, 3.0, 4.0])


def test_a_column_costs_the_width_of_the_branch_and_not_the_width_of_a_sum() -> None:
    """One entry of a ``float32`` branch is four bytes kept and one of a ``bool`` branch one."""
    narrow = Column.of(np.zeros(1_000_000, dtype=np.float32), 1_000_000)
    wide = Column.of(np.zeros(1_000_000, dtype=np.float64), 1_000_000)
    flags = Column.of(np.zeros(1_000_000, dtype=bool), 1_000_000)
    assert narrow.nbytes == 4_000_000
    assert wide.nbytes == 8_000_000
    assert flags.nbytes == 1_000_000


def test_a_collection_is_taken_and_counted_a_slice_of_entries_at_a_time() -> None:
    """A picture binned in slices takes each slice's entries' elements, and counts them the same.

    The mask a cut keeps is over entries, so an entry that passes carries its answer to every one
    of its elements - a slice at a time, which is what keeps a collection's picture from being a
    copy of the whole of it.
    """
    column = Column.of(Jagged(np.arange(6.0, dtype=np.float32), np.array([0, 2, 2, 5, 6])), 4)
    keep = np.array([True, False, True, True])
    assert np.array_equal(column.slice(1, 3, keep), [2.0, 3.0, 4.0])  # entry 1 dropped
    assert np.array_equal(column.slice(1, 3), [2.0, 3.0, 4.0])
    assert column.count() == 6
    assert column.count(np.array([True, False, False, False])) == 2  # the entry of two, no other
    assert np.array_equal(column.take(keep), [0.0, 1.0, 2.0, 3.0, 4.0, 5.0])


def test_a_page_of_rows_finds_its_numbers_a_window_of_the_mask_at_a_time() -> None:
    """The numbers a page shows are found by windows of the mask, and never all of them at once."""
    passing = np.zeros(3 * WINDOW, dtype=bool)  # nothing passes in the first window at all
    passing[WINDOW + 2] = True
    passing[2 * WINDOW + 7] = True
    mask = Mask(passing)
    assert mask.count == 2 and mask.rows == 3 * WINDOW
    assert mask.numbers(1).tolist() == [WINDOW + 2]
    assert mask.numbers(2).tolist() == [WINDOW + 2, 2 * WINDOW + 7]
    assert mask.numbers(5).tolist() == [WINDOW + 2, 2 * WINDOW + 7]  # no more to find


def test_a_chunk_added_to_a_column_is_the_column_one_read_would_have_given() -> None:
    """A reading is many reads, and what it holds has to be what one read would have held."""
    whole = Column.of(np.arange(6.0), 6)
    first, second = Column.of(np.arange(3.0), 3), Column.of(np.arange(3.0, 6.0), 3)
    assert np.array_equal(first.grown(np.arange(3.0, 6.0)).content, whole.content)
    assert first.grown(np.arange(3.0, 6.0)).rows == 6 and second.rows == 3
    first_rows = Column.of(Jagged(np.arange(2.0), np.array([0, 1, 2])), 2)
    joined = first_rows.grown(Jagged(np.arange(2.0, 4.0), np.array([0, 2])))
    assert np.array_equal(joined.offsets, [0, 1, 2, 4]) and joined.rows == 3


def test_a_chunk_of_another_shape_is_refused_rather_than_joined() -> None:
    """Half a collection and half a column are not one column: the reading says so."""
    plain = Column.of(np.arange(2.0), 2)
    rows = Jagged(np.arange(2.0), np.array([0, 2]))
    with pytest.raises(Exception, match="cannot be joined into one column"):
        plain.grown(rows)
    with pytest.raises(Exception, match="cannot be joined into one column"):
        Column.of(rows, 1).grown(np.arange(2.0))


# -- what is not kept ----------------------------------------------------------------------------


def test_a_branch_of_a_fixed_size_array_is_left_to_the_engine(split: TTreeViewer) -> None:
    """Its ten numbers per entry are not a column a formula can be handed back unchanged."""
    held = Held()
    assert keepable(split, "ArrayF32[10]", held) is False
    assert keepable(split, "F64", held) is True
    assert held.mask(split, "ArrayI32[0] > 1") is None
    assert held.values(split, ["ArrayF32[10]"]) is None
    held.keep(split, "ArrayF32[10]",
              Column(np.arange(split.entries, dtype=float), None, split.entries))  # fmt: skip
    assert held.values(split, ["ArrayF32[10]"]) is None  # held, and still not a column of one


def test_a_column_of_strings_is_left_to_the_engine(split: TTreeViewer) -> None:
    """A string is not a number, and a picture of one is nothing this window draws either."""
    assert keepable(split, "Beg", Held()) is False


def test_a_member_of_a_split_object_is_a_plain_column_of_numbers(split: TTreeViewer) -> None:
    """A split object's member is read off its branch, so it is kept like any other column."""
    held = _kept(split, ["P3.Px"])
    found = held.values(split, ["P3.Px"])
    assert keepable(split, "P3.Px", held) and found is not None
    assert np.array_equal(found["P3.Px"], np.asarray(split.values(["P3.Px"])["P3.Px"], float))


def test_a_scatter_and_a_normalised_draw_are_the_engine_s_own_pictures(demo: TTreeViewer) -> None:
    """A graph keeps every point in order and a normalised draw divides: neither is a binning."""
    held = _kept(demo, ["pt", "m"])
    whole = held.mask(demo, "")
    assert whole is not None
    assert histogram(demo, "pt:m", held, whole, option="p") is None
    assert histogram(demo, "m", held, whole, option="norm") is None


def test_a_cut_that_weighs_an_entry_is_counted_but_never_drawn_from(demo: TTreeViewer) -> None:
    """``Draw`` multiplies a fill by the selection's value, so a mask cannot stand for it.

    A count is the same either way - a weight of nought is not a fill - and a picture is not, so
    the picture goes to the engine that weighs each entry by what the cut says.
    """
    held = _kept(demo, ["m"], "nj")
    mask = held.mask(demo, "nj")
    assert mask is not None and mask.weighs
    assert mask.count == int(demo.plot("m", cut="nj", record=False).selected)
    assert held.drawn(demo, "m", ("nj",)) is None
    both = held.passing(demo, ("nj", "m > 4"))
    assert both is not None and both.weighs is False  # ``&&`` answers nought or one
    assert held.drawn(demo, "m", ("nj", "m > 4")) is not None


def test_a_picture_of_a_column_nobody_read_is_not_answered_from_nothing(demo: TTreeViewer) -> None:
    """The kept path never reads the tree itself: what is not held is the engine's picture."""
    assert Held().drawn(demo, "m", ()) is None
    assert Held().values(demo, ["m"]) is None
    held = _kept(demo, ["m"])
    whole = held.mask(demo, "")
    assert whole is not None
    assert histogram(demo, "pt:m", held, whole) is None  # ``pt`` is not held, so neither is it
    assert histogram(demo, "pt", Held(), whole) is None  # nothing of it is held at all


def test_a_picture_of_a_shape_the_kept_path_cannot_hold_is_the_engine_s_own(
    split: TTreeViewer,
) -> None:
    """A fixed-size array is not a column a picture can be binned from here."""
    held = Held()
    whole = Mask.whole(split.entries)
    assert histogram(split, "ArrayF32[10]", held, whole) is None


def test_a_cut_against_values_that_do_not_answer_for_it_is_left_to_the_engine(
    many: TTreeViewer,
) -> None:
    """A kept column that cannot be read as the cut reads it is no answer, and no crash either."""
    held = Held()
    broken = Column(np.arange(3.0), np.array([0, 2, 9]), 2)  # offsets past the values
    held.keep(many, "v", broken)
    assert held.mask(many, "v > 1") is None


def test_a_chunk_already_held_is_not_read_into_the_column_twice(demo: TTreeViewer) -> None:
    """A reading that overlaps what is kept leaves the column as it was rather than doubling it."""
    held = Held()
    assert held.remember(demo, "m", np.arange(3.0), 3) is not None
    again = held.remember(demo, "m", np.arange(3.0), 3)
    assert again is not None and again.rows == 3 and np.array_equal(again.content, [0.0, 1.0, 2.0])
    longer = held.remember(demo, "m", np.arange(3.0, 6.0), 6)
    assert longer is not None and longer.rows == 6
    assert np.array_equal(longer.content, np.arange(6.0))


def test_a_cut_that_answers_per_element_is_not_a_mask_over_the_entries(
    many: TTreeViewer,
) -> None:
    """A selection over a collection's elements is the engine's own loop, not an entry mask."""
    held = _kept(many, ["v"])
    assert held.mask(many, "v > 0") is None


def test_a_cut_the_engine_refuses_to_read_leaves_the_mask_to_the_engine(demo: TTreeViewer) -> None:
    """A cut that compiles and then does not read is no mask: the draw below says why."""
    held = _kept(demo, ["m"])
    assert held.mask(demo, "m[10] > 1") is None
    assert held.values(demo, ["m"], "nosuchbranch > 1") is None


def test_a_cut_over_values_that_are_not_numbers_is_left_to_the_engine(split: TTreeViewer) -> None:
    """A condition over a column of text is no mask over entries: the engine reads it."""
    held = Held()
    held.keep(split, "Str", Column(np.arange(split.entries, dtype=float), None, split.entries))
    assert held.mask(split, 'Str == "a"') is None


def test_two_columns_read_to_different_entries_are_not_one_selection(demo: TTreeViewer) -> None:
    """A cut's branches have to cover the same entries, or its answer is not over them."""
    held = Held()
    Reading(demo, ["m"], held).run()
    held.keep(demo, "pt", Column.of(np.arange(4.0), 4))
    assert held.mask(demo, "m > pt") is None


def test_two_collections_of_different_lengths_are_the_engine_s_own_pairing(
    two: TTreeViewer,
) -> None:
    """``Draw`` pairs two loops of the same length its own way; two kept columns cannot guess it."""
    held = _kept(two, ["a", "b"])
    whole = held.mask(two, "")
    assert whole is not None
    assert histogram(two, "a:b", held, whole) is None


def test_a_column_read_further_than_the_mask_reaches_is_not_one_selection(
    demo: TTreeViewer,
) -> None:
    """Two reads that stop at different entries cannot be put in one picture together."""
    held = Held()
    held.keep(demo, "m", Column.of(np.arange(float(demo.entries)), demo.entries))
    held.keep(demo, "pt", Column.of(np.arange(float(demo.entries)), demo.entries))
    half = Column.of(np.arange(float(demo.entries // 2)), demo.entries // 2)
    held.keep(demo, "m", half)
    assert held.values(demo, ["m"], "pt > 20") is None
    assert held.drawn(demo, "m", ("pt > 20",)) is None


# -- the budget -----------------------------------------------------------------------------------


def test_what_is_kept_costs_bytes_and_the_budget_is_a_byte_count(demo: TTreeViewer) -> None:
    """A column of n entries costs eight bytes each, and the session knows what it holds."""
    held = Held()
    assert held.budget == BUDGET
    assert held.bytes == 0 and len(held) == 0
    Reading(demo, ["m"], held).run()
    assert held.bytes == demo.entries * 8
    assert len(held) == 1 and held.column(demo, "m") is not None


def test_the_least_recently_used_goes_first_when_the_budget_is_full(demo: TTreeViewer) -> None:
    """Three columns of this tree do not fit in the room two take, so the oldest goes."""
    held = Held(budget=3 * demo.entries * 8)
    for branch in ("m", "pt", "eta"):
        Reading(demo, [branch], held).run()
    assert held.bytes == 3 * demo.entries * 8
    Reading(demo, ["nj"], held).run()
    assert held.column(demo, "m") is None  # asked for longest ago, so let go first
    assert held.column(demo, "pt") is not None and held.column(demo, "nj") is not None
    assert held.bytes <= held.budget


def test_asking_for_what_is_held_makes_it_the_last_to_go(demo: TTreeViewer) -> None:
    """A column read again is the one a reader is looking at, so it outlives the other."""
    held = Held(budget=3 * demo.entries * 8)
    for branch in ("m", "pt", "eta"):
        Reading(demo, [branch], held).run()
    assert held.column(demo, "m") is not None  # used last, so it is now the newest
    Reading(demo, ["nj"], held).run()
    assert held.column(demo, "pt") is None
    assert held.column(demo, "m") is not None


def test_a_column_larger_than_the_budget_is_not_kept_and_the_picture_is_the_engine_s(
    demo: TTreeViewer,
) -> None:
    """Half a column is worse than none: the gesture reads the tree again instead."""
    held = Held(budget=demo.entries * 4)
    Reading(demo, ["m"], held).run()
    assert held.column(demo, "m") is None and held.bytes == 0
    assert held.drawn(demo, "m", ()) is None
    tiny = Held(budget=0)
    assert tiny.mask(demo, "") is None or tiny.bytes <= 0


def test_a_mask_costs_its_booleans_and_goes_like_a_column(demo: TTreeViewer) -> None:
    """A mask is one byte an entry, and the budget holds it as it holds any other answer."""
    held = Held()
    mask = held.mask(demo, "")
    assert mask is not None
    assert held.bytes == demo.entries and mask.nbytes == demo.entries
    held.forget()
    assert held.bytes == 0 and len(held) == 0


def test_a_tree_that_is_closed_takes_its_values_with_it(demo: TTreeViewer) -> None:
    """The arrays are another file's entries when another file is open, and are let go."""
    held = Held()
    Reading(demo, ["m"], held).run()
    held.forget(demo)
    assert held.column(demo, "m") is None and held.bytes == 0
    assert held.branches(demo, "m") == ("m",)  # an expression compiles again; a value does not


def test_the_first_slice_is_one_chunk_of_a_read() -> None:
    """The chunk a reading starts with is the slice a sparkline and a thumbnail are drawn from."""
    assert SLICE == 200_000


# -- the pad, held against the engine --------------------------------------------------------------


@pytest.fixture
def pad(tmp_path: Path) -> Workbench:
    """A workbench over the demo file with nothing drawn yet."""
    workbench = Workbench()
    workbench.open(write_demo(tmp_path))
    return workbench


def test_the_picture_on_the_pad_is_the_engine_s_draw_of_the_same_selection(
    pad: Workbench,
) -> None:
    """The bars, the outline behind them, the count and the box: the engine's own numbers."""
    pad.activate("demo.root:events/m")
    pad.try_cut("pt > 20")
    shown = pad.plot_data
    engine = pad.viewer.plot("m", cut="pt > 20", record=False)
    assert np.array_equal(np.asarray(shown.bars[-1].values), np.asarray(engine.values()))
    assert np.array_equal(np.asarray(shown.bars[-1].edges), np.asarray(engine.edges()))
    assert np.array_equal(np.asarray(shown.bars[-1].errors), np.asarray(engine.errors()))
    assert shown.entries == int(engine.selected) == pad.check().passed
    axis = engine.axes[0]
    booked = (int(axis.nbins), float(axis.low), float(axis.high))
    before = pad.viewer.plot("m", cut="", bins=booked, record=False)
    assert np.array_equal(np.asarray(shown.bars[0].values), np.asarray(before.values()))
    assert shown.bars[0].style == "before"
    assert shown.stats == stats_rows(["m"], read(pad.viewer, ["m"]))


def test_the_cells_and_the_profile_of_two_expressions_are_the_engine_s_own(
    pad: Workbench,
) -> None:
    """A flat picture's cells and a profile's means are binned the engine's way, not twice."""
    pad.activate("demo.root:events/m")
    pad.show("pt:m", bins=40)
    shown = pad.plot_data
    assert shown.cells is not None
    across, up = shown.cells.x_edges, shown.cells.y_edges
    engine = pad.viewer.plot(
        "pt:m", cut="", record=False,
        bins=((len(across) - 1, across[0], across[-1]), (len(up) - 1, up[0], up[-1])))  # fmt: skip
    assert np.array_equal(np.asarray(shown.cells.values), np.asarray(engine.values()))
    pad.set_chart("PROF")
    profile = pad.plot_data
    assert shown.chart == "COLZ" and profile.profile is not None
    drawn = pad.viewer.plot("pt:m", cut="", option="PROF", record=False,
                            bins=(len(across) - 1, across[0], across[-1]))  # fmt: skip
    means = profile_of(drawn, "mean of pt")
    assert np.array_equal(profile.profile.mean, means.mean)
    assert np.array_equal(profile.profile.error, means.error)


def test_every_count_the_window_shows_is_the_engine_s_count(pad: Workbench) -> None:
    """The region line, the cut rows, the status bar and the table are one number, counted once."""
    pad.activate("demo.root:events/m")
    pad.add_region(4.0, 6.0)
    pad.try_cut("pt > 20")
    pad.keep("hard")
    first = "m"  # the column a cut is counted on: the first one a histogram can be filled with
    cut = join([pad.viewer.cut, str(pad.region_cut)])  # the region's count is under the live cut
    assert pad.region_entries() == int(pad.viewer.plot(first, cut=cut, record=False).selected)
    assert pad.check().passed == int(pad.viewer.plot(first, cut=pad.viewer.cut,
                                                     record=False).selected)  # fmt: skip
    assert [one.passed for one in pad.cut_rows()] == [pad.check().passed]
    assert pad.rows(0, 1).passing == pad.check().passed
    assert pad.check().total == pad.viewer.entries
