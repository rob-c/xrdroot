"""The workbench: every rule the window follows, held without a window.

A gesture is one call and one list of topics; what it drew, what it kept and what it recorded
are the engine's own answers, so each test asks for those answers a second way - the count from
the tree, the peak from the data it was generated with, the pass read back out of the file it
wrote. The demo file is the one the welcome page offers, written into ``tmp_path``.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from xrdroot import create, open_root
from xrdroot.graph import Graph
from xrdroot.gui.bench import _format
from xrdroot.gui.bench.workbench import (
    HISTORY,
    NO_EXPRESSION,
    NO_FILE,
    NO_SELECTION,
    NOTHING_TO_KEEP,
    NOTHING_UNDONE,
    Workbench,
    model_of,
)
from xrdroot.hist import Histogram
from xrdroot.viewmacro import macro_text

#: The committed file whose tree's branches are split objects, written by real ROOT: the one
#: shape xrdroot's own writer cannot make, so the one fixture here not written by ``create``.
SPLIT = Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root"

#: Where the demo's peak is, as wide as it was generated: the window a study reads off.
WINDOW = (4.5, 5.5)

#: The range a peak is fitted over: wide enough that the background under the peak is fitted
#: too, which is what a peak on a falling background is read with.
FIT = (4.0, 6.0)

#: The model that reads this data honestly: a Gaussian peak standing on the background's own
#: falling shape, which is what the file was generated as.
ON_A_BACKGROUND = "Gaussian + exponential"

#: How many entries the hand-checked tree holds, all of them countable by hand.
COUNTED = 10


def _demo(folder: Path) -> Path:
    """The demo file, written where the welcome page would write it."""
    from xrdroot.gui.bench._demo import write_demo

    return Path(write_demo(folder))


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return _demo(tmp_path_factory.mktemp("demo"))


@pytest.fixture
def bench(demo: Path) -> Workbench:
    """A workbench with the demo file open and nothing else done, fresh per test."""
    workbench = Workbench()
    workbench.open(demo)
    return workbench


@pytest.fixture
def drawn(bench: Workbench) -> Workbench:
    """The same workbench with the mass column drawn, which is what a click on it does."""
    bench.activate("demo.root:events/m")
    return bench


def _counted(folder: Path) -> Path:
    """Ten entries of ``x`` from nought to nine, and a histogram, a graph and a word beside them.

    The flag is on the even entries, so a flow of ``even`` then ``small`` keeps five and then
    two of them: every number a cut row shows can be worked out on paper.
    """
    path = folder / "counted.root"
    with create(str(path)) as held:
        held["t"] = {
            "x": np.arange(COUNTED, dtype=float),
            "y": -np.arange(COUNTED, dtype=float),
            "n": np.arange(COUNTED).astype(np.int32),
            "ok": np.arange(COUNTED) % 2 == 0,
            "v": [np.arange(one % 3, dtype=float) for one in range(COUNTED)],
        }
        held["h_x"] = Histogram.new("h_x", np.linspace(0.0, 10.0, 11), np.arange(10.0))
        held["g"] = Graph.new("g", np.arange(4.0), np.arange(4.0) ** 2)
        held["note"] = "a word"
        held["words"] = {"s": np.array(["a", "b", "c"])}
        held["two/a"] = {"q": np.arange(4.0)}
        held["two/b"] = {"q": np.arange(6.0)}
    return path


@pytest.fixture
def counted(tmp_path: Path) -> Path:
    """The hand-checked file, written fresh per test so a saved pass lands beside it."""
    return _counted(tmp_path)


@pytest.fixture
def small(counted: Path) -> Workbench:
    """A workbench over the hand-checked file, its tree current and its ``x`` column drawn."""
    workbench = Workbench()
    workbench.open(counted)
    workbench.activate("counted.root:t")
    return workbench


def test_the_workbench_needs_no_window_toolkit() -> None:
    """The workbench is imported in a process of its own: no Qt, no Dash, nothing to draw with.

    A face brings its own toolkit; what the workbench decides must be reachable - and testable -
    without one, which is a claim only a fresh interpreter can check, since the suite itself has
    both installed and other tests import them.
    """
    code = "import sys, xrdroot.gui.bench.workbench; print(sorted(sys.modules))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          check=True)
    assert "PySide6" not in done.stdout and "'dash" not in done.stdout


def _peak_share(workbench: Workbench) -> float:
    """The share of the passing entries in the mass window: what a cut did to the peak."""
    mass = np.asarray(workbench.viewer.page(0, None, ["m"])["m"], dtype=float)
    return float(((mass >= WINDOW[0]) & (mass < WINDOW[1])).mean())


def _passing(workbench: Workbench) -> int:
    """How many entries the live selection keeps, read from the tree and not the workbench."""
    return len(workbench.viewer.page(0, None, ["m"])["m"])


def _topics(workbench: Workbench) -> list[str]:
    """What the listeners are told, in the order they are told it."""
    heard: list[str] = []
    workbench.listeners.append(heard.append)
    return heard


# -- the spellings ---------------------------------------------------------------------------


def test_a_count_is_grouped_in_threes_and_one_thing_is_written_singular() -> None:
    assert _format.count(20000) == "20,000" and _format.count(0) == "0"
    assert _format.sized(1, "key", "keys") == "1 key"
    assert _format.sized(0, "key", "keys") == "0 keys"


def test_a_number_keeps_six_figures_and_a_whole_number_stays_whole() -> None:
    assert _format.number(3) == "3" and _format.number(np.int32(4)) == "4"
    assert _format.number(1.23456789) == "1.23457"
    assert _format.number(True) == "yes" and _format.number(False) == "no"
    assert _format.number("expo") == "expo"


def test_a_cut_is_spelled_as_a_half_open_range_of_the_dragged_ends() -> None:
    assert _format.cut_text("m", 4.0, 6.5) == "4 <= m && m < 6.5"
    assert _format.trimmed(4.0) == "4" and _format.trimmed(0.5) == "0.5"


def test_a_cut_on_an_expression_that_is_not_a_name_parenthesises_it() -> None:
    assert _format.cut_text("pt * 2", 10.0, 20.0) == "10 <= (pt * 2) && (pt * 2) < 20"


def test_a_cell_shows_a_number_a_word_and_the_first_four_items_of_an_array() -> None:
    assert _format.cell(None) == "—"
    assert _format.cell(True) == "true" and _format.cell(False) == "false"
    assert _format.cell("a word") == "a word"
    assert _format.cell(np.int32(7)) == "7"
    assert _format.cell(0.123456789) == "0.123457"
    assert _format.cell(np.arange(2.0)) == "0, 1"
    assert _format.cell([1.0, 2.0, 3.0, 4.0, 5.0]) == "1, 2, 3, 4…"


def test_a_range_cut_names_its_ends_and_another_shape_names_none() -> None:
    assert _format.range_of("m", "4 <= m && m < 6.5") == (4.0, 6.5)
    assert _format.range_of("pt * 2", "4 <= (pt * 2) && (pt * 2) < 6.5") == (4.0, 6.5)
    assert _format.range_of("pt * 2", "4 <= ((pt * 2)) && ((pt * 2)) < 6.5") == (4.0, 6.5)
    assert _format.range_of("m", "m > 4 && m < 6") is None
    assert _format.range_of("m", "4 <= pt * 2 && (pt * 2) < 6.5") is None
    assert _format.range_of("m", "m > 4") is None
    assert _format.range_of("m", "4 <= n && n < 6") is None


def test_the_menu_says_the_plain_words_and_the_macro_says_the_formula() -> None:
    assert model_of("Gaussian + exponential") == "gaus(0)+expo(3)"
    assert model_of("Exponential") == "expo"
    assert model_of("gaus") == "gaus"


# -- the files -------------------------------------------------------------------------------


def test_the_demo_file_is_a_peak_on_a_falling_background_with_three_more_columns(
    demo: Path,
) -> None:
    tree = open_root(str(demo))["events"]
    assert tree.num_entries == 20_000
    assert dict(tree.typenames()) == {"m": "float64", "pt": "float64", "eta": "float64",
                                      "nj": "int32"}
    mass = np.asarray(tree.arrays(["m"])["m"], dtype=float)
    inside = ((mass >= WINDOW[0]) & (mass < WINDOW[1])).sum()
    assert 3_000 <= inside <= 5_000


def test_cutting_on_pt_keeps_a_larger_share_of_the_peak_than_of_the_background(
    drawn: Workbench,
) -> None:
    before = _peak_share(drawn)
    assert drawn.try_cut("pt > 20").ok
    drawn.keep("hard")
    assert _peak_share(drawn) > before + 0.1


def test_opening_a_file_with_one_tree_makes_it_current_and_twice_is_once(
    bench: Workbench, demo: Path
) -> None:
    assert bench.current == "demo.root:events"
    assert bench.viewer.entries == 20_000
    assert bench.open(demo) is not None
    assert [one.key for one in bench.explorer.roots()] == ["demo.root"]


def test_the_demo_file_is_written_where_the_welcome_page_asks_and_its_tree_becomes_current(
    tmp_path: Path,
) -> None:
    workbench = Workbench()
    item = workbench.open_demo(tmp_path)
    assert item is not None and (tmp_path / "demo.root").exists()
    assert workbench.current == "demo.root:events"
    assert workbench.plot_data.message == NO_EXPRESSION  # a tree, and nothing drawn yet


def test_the_demo_file_that_cannot_be_written_is_a_sentence(tmp_path: Path) -> None:
    unwritable = tmp_path / "a-file"
    unwritable.write_text("not a folder")
    workbench = Workbench()
    assert workbench.open_demo(unwritable) is None
    assert workbench.messages[-1]


def test_every_plotting_gesture_says_so_when_no_file_is_open() -> None:
    workbench = Workbench()
    assert workbench.plot_data.message == NO_FILE
    assert workbench.show("m").message == NO_FILE
    assert workbench.n_minus_one("c").message == NO_FILE
    assert workbench.fit("gaus").message == NO_FILE
    assert workbench.sideband().message == NO_FILE
    assert workbench.subtract("pt").message == NO_FILE
    assert workbench.compare().message == NO_FILE
    assert all(one == NO_FILE for one in workbench.messages)


def test_every_cut_gesture_says_so_when_no_file_is_open() -> None:
    workbench = Workbench()
    assert workbench.try_cut("x > 1").message == NO_FILE
    assert workbench.keep("c") is None and workbench.cut_to_selection() is None
    workbench.switch("c", True)
    workbench.edit_cut("c", expression="x > 1")
    workbench.remove_cut("c")
    workbench.move_cut("c", 0)
    assert workbench.cut_rows() == [] and workbench.check().message == NO_FILE
    assert all(one == NO_FILE for one in workbench.messages)


def test_every_export_says_so_when_no_file_is_open(tmp_path: Path) -> None:
    workbench = Workbench()
    assert workbench.remove_step(0) is None
    assert workbench.export_macro(tmp_path / "cuts.C") is None
    assert workbench.save_pass(tmp_path / "pass.root") is None
    assert workbench.save_session(tmp_path / "session.json") is None
    assert workbench.macro() == "" and workbench.steps() == []
    assert workbench.rows().passing == 0
    assert all(one == NO_FILE for one in workbench.messages)


def test_a_gesture_that_needs_a_column_says_so_when_none_is_drawn(bench: Workbench) -> None:
    assert bench.plot_data.message == NO_EXPRESSION
    assert bench.fit("gaus").message == NO_EXPRESSION
    assert bench.n_minus_one("c").message == NO_EXPRESSION
    assert bench.show("m").bars  # a column can always be drawn on demand
    bench.show("")
    assert bench.messages[-1] == NO_EXPRESSION


def test_cutting_to_a_range_needs_a_column_before_it_needs_a_range(bench: Workbench) -> None:
    bench.select(1.0, 2.0)
    assert bench.cut_to_selection() is None
    assert NO_SELECTION not in bench.messages[-1]
    assert bench.cut_to_selection("named") is None


def test_a_file_with_two_trees_chooses_neither_until_one_is_clicked(counted: Path) -> None:
    workbench = Workbench()
    assert workbench.open(counted) is not None
    assert workbench.current is None
    workbench.activate("counted.root:two/a")
    assert workbench.current == "counted.root:two/a"


def test_a_file_that_cannot_be_read_is_a_sentence_in_messages(tmp_path: Path) -> None:
    broken = tmp_path / "broken.root"
    broken.write_text("not a ROOT file")
    workbench = Workbench()
    assert workbench.open(broken) is None
    assert "bytes were expected" in workbench.messages[0]


def test_a_path_that_is_not_there_is_a_sentence_and_not_an_errno(tmp_path: Path) -> None:
    workbench = Workbench()
    assert workbench.open(tmp_path / "nowhere.root") is None
    said = workbench.messages[0]
    assert "could not be opened: there is no file of that name" in said
    assert "Errno" not in said and said.endswith("open the demo file instead")


def test_a_folder_is_refused_as_a_folder_and_not_as_a_file(tmp_path: Path) -> None:
    workbench = Workbench()
    assert workbench.open(tmp_path) is None
    assert "could not be opened: that is a folder and not a file" in workbench.messages[0]


def test_a_path_whose_parent_is_a_file_says_which_part_went_wrong(tmp_path: Path) -> None:
    (tmp_path / "held.root").write_bytes(b"x")
    workbench = Workbench()
    assert workbench.open(tmp_path / "held.root" / "tree.root") is None
    assert "part of that path is a file and not a folder" in workbench.messages[0]


def test_a_file_the_account_may_not_read_is_a_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: str) -> None:
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr("xrdroot.gui.bench.explorer.open_root", refuse)
    workbench = Workbench()
    assert workbench.open(tmp_path / "kept.root") is None
    assert "could not be opened: this account is not allowed to use it" in workbench.messages[0]


def test_a_failure_the_system_does_not_explain_is_still_a_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(path: str) -> None:
        raise OSError("Input/output error")

    monkeypatch.setattr("xrdroot.gui.bench.explorer.open_root", refuse)
    workbench = Workbench()
    assert workbench.open(tmp_path / "held.root") is None
    assert workbench.messages[0] == (
        "the file could not be opened: the system refused it, saying Input/output error"
    )


def test_a_click_on_a_branch_plots_it_and_on_its_tree_makes_it_current(
    bench: Workbench,
) -> None:
    bench.activate("demo.root:events/pt")
    assert bench.current == "demo.root:events" and bench.plot_data.x_label == "pt"
    bench.activate("demo.root:events")
    assert bench.plot_data.x_label == "pt"  # the tree becoming current draws nothing new


def test_a_click_on_a_histogram_or_a_graph_shows_it_as_it_was_stored(
    bench: Workbench, counted: Path
) -> None:
    bench.open(counted)
    bench.activate("counted.root:h_x")
    shown = bench.plot_data
    assert shown.title == "TH1D · 45 entries" and shown.bars[0].label == "h_x"
    bench.activate("counted.root:g")
    assert bench.plot_data.curves[0].label == "g"


def test_a_click_on_a_class_the_window_cannot_draw_says_so(
    bench: Workbench, counted: Path
) -> None:
    bench.open(counted)
    bench.activate("counted.root:note")
    assert "nothing else a file holds" in bench.messages[-1]
    bench.activate("counted.root:two")
    assert bench.current == "demo.root:events"  # a folder is nothing to show


def test_a_click_on_a_split_object_says_it_holds_branches() -> None:
    workbench = Workbench()
    workbench.open(SPLIT)
    workbench.activate("small-evnt-tree-fullsplit.root:tree/evt")
    assert "is a split object" in workbench.messages[-1]


def test_a_click_on_a_key_no_file_has_is_a_sentence(bench: Workbench) -> None:
    bench.activate("elsewhere.root:events")
    assert "names nothing" in bench.messages[-1]


def test_the_expression_box_completes_branches_and_tmath_functions(drawn: Workbench) -> None:
    assert drawn.completions("nj") == ["nj"]
    assert "TMath::Sqrt" in drawn.completions("TMath::Sq")
    assert Workbench().completions("m") == []


# -- the plot --------------------------------------------------------------------------------


def test_the_plot_is_the_bars_of_the_histogram_the_engine_booked(drawn: Workbench) -> None:
    bars = drawn.plot_data.bars[0]
    assert bars.style == "data" and bars.label == "m"
    assert len(bars.edges) == len(bars.values) + 1 == len(bars.errors) + 1
    assert drawn.plot_data.entries == 20_000


def test_a_live_cut_draws_the_distribution_before_it_behind_the_bars(drawn: Workbench) -> None:
    assert [one.style for one in drawn.plot_data.bars] == ["data"]
    drawn.try_cut("pt > 20")
    assert [one.style for one in drawn.plot_data.bars] == ["before", "data"]
    assert drawn.plot_data.bars[0].values.sum() > drawn.plot_data.bars[1].values.sum()


def test_a_two_dimensional_expression_gives_cells(drawn: Workbench) -> None:
    shown = drawn.show("pt:m")
    assert shown.cells is not None and not shown.bars
    assert shown.cells.values.shape == (len(shown.cells.x_edges) - 1,
                                        len(shown.cells.y_edges) - 1)


def test_a_refused_expression_is_a_sentence_in_the_plot_and_in_messages(drawn: Workbench) -> None:
    shown = drawn.show("nosuchbranch")
    assert shown.empty and "nosuchbranch" in shown.message
    assert drawn.messages[-1] == shown.message
    assert "nosuchbranch" in drawn.plot_data.message  # the box keeps it, the plot explains
    assert drawn.show("m").bars


def test_a_binning_box_that_is_not_a_number_is_a_sentence(drawn: Workbench) -> None:
    assert "holds a number" in drawn.show("m", bins="many").message
    assert "whole number of bins" in drawn.show("m", bins=0).message
    assert "whole number of bins" in drawn.show("m", bins=1.5).message
    shown = drawn.show("m", bins=10, low=0, high=10)
    assert len(shown.bars[0].values) == 10
    assert "holds a number" in drawn.show("m", low="left").message


def test_the_selection_is_shaded_and_zooming_redraws_over_it_with_the_same_bins(
    drawn: Workbench,
) -> None:
    booked = len(drawn.plot_data.bars[-1].values)
    drawn.select(4.5, 5.5)
    assert [one.style for one in drawn.plot_data.bands] == ["selection"]
    drawn.zoom()
    assert drawn.selection is None
    assert len(drawn.plot_data.bars[-1].values) == booked
    assert drawn.plot_data.bars[-1].edges[0] == pytest.approx(4.5)


def test_zooming_says_why_when_there_is_nothing_to_zoom_to(drawn: Workbench) -> None:
    drawn.zoom()
    assert drawn.messages[-1] == NO_SELECTION
    drawn.show("pt:m")
    drawn.select(1.0, 2.0)
    drawn.zoom()
    assert "two axes" in drawn.messages[-1]
    drawn.show("nosuchbranch")
    drawn.select(1.0, 2.0)
    drawn.zoom()
    assert "nosuchbranch" in drawn.messages[-1]


def test_log_y_is_kept_on_the_plot_and_on_a_stored_histogram(
    bench: Workbench, counted: Path
) -> None:
    bench.open(counted)
    bench.activate("counted.root:h_x")
    bench.set_log_y(True)
    assert bench.plot_data.log_y
    bench.set_log_y(False)
    assert not bench.plot_data.log_y
    bench.activate("demo.root:events/m")
    bench.set_log_y(True)
    assert bench.plot_data.log_y
    Workbench().set_log_y(True)  # nothing to scale, and nothing to say about it


def test_a_drag_of_two_things_that_are_not_numbers_is_a_sentence(drawn: Workbench) -> None:
    drawn.select("left", "right")
    assert "a range is two numbers" in drawn.messages[-1]
    assert drawn.selection is None
    drawn.clear_selection()  # nothing selected, and nothing to say about it
    assert drawn.selection is None
    drawn.select(4.0, 5.0)
    drawn.clear_selection()
    assert drawn.selection is None and "selection" not in str(drawn.plot_data.bands)


# -- the selection ---------------------------------------------------------------------------


def test_a_cut_that_reads_becomes_the_selection_and_one_that_does_not_changes_nothing(
    drawn: Workbench,
) -> None:
    check = drawn.try_cut("pt > 20")
    assert check.ok and check.passed == _passing(drawn) and check.total == 20_000
    assert check.fraction == pytest.approx(check.passed / 20_000)
    refused = drawn.try_cut("nosuchbranch > 1")
    assert not refused.ok and "nosuchbranch" in refused.message
    assert drawn.viewer.cut == "pt > 20"


def test_keep_names_an_unnamed_cut_cut_one_and_then_cut_two(drawn: Workbench) -> None:
    assert drawn.keep() is None and drawn.messages[-1] == NOTHING_TO_KEEP
    drawn.try_cut("pt > 20")
    assert drawn.keep() == "cut 1"
    drawn.try_cut("eta > 0")
    assert drawn.keep("cut 3") == "cut 3"
    drawn.try_cut("nj > 1")
    assert drawn.keep() == "cut 4"


def test_cutting_to_the_selection_spells_the_range_of_the_plotted_expression(
    drawn: Workbench,
) -> None:
    drawn.select(4.0, 6.0)
    assert drawn.cut_to_selection() == "m range"
    assert drawn.viewer.cuts[0].expression == "4 <= m && m < 6"
    assert drawn.selection is None


def test_cutting_to_the_selection_needs_a_range_and_a_column(drawn: Workbench) -> None:
    assert drawn.cut_to_selection() is None and drawn.messages[-1] == NO_SELECTION
    drawn.select(4.0, 6.0)
    assert Workbench().cut_to_selection() is None


def test_the_cut_rows_are_the_flow_the_list_shows(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    for name, expression in (("even", "x % 2 == 0"), ("small", "x < 4"),
                             ("low", "x < 1"), ("big", "x > 1")):
        small.viewer.add_cut(name, expression)
    small.switch("low", False)
    rows = small.cut_rows()
    assert [one.name for one in rows] == ["even", "small", "low", "big"]
    assert [(one.passed, one.kept, one.of_total) for one in rows] == [
        (5, 0.5, 0.5),          # the flag keeps five of ten
        (2, 0.4, 0.2),          # and two of those five are below four
        (1, 0.5, 0.1),          # switched off: what it would keep of the two it was given
        (1, 0.5, 0.1),          # one of the two, because the switched-off cut gave none forward
    ]


def test_switching_a_cut_off_keeps_its_place_and_the_pass_answers_to_it(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    small.viewer.add_cut("even", "x % 2 == 0")
    small.switch("even", False)
    assert small.viewer.cuts[0].enabled is False
    assert small.check().passed == COUNTED
    small.switch("even", True)
    assert small.check().passed == 5


def test_a_cut_can_be_edited_renamed_moved_and_removed(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    small.viewer.add_cut("even", "x % 2 == 0")
    small.viewer.add_cut("small", "x < 4")
    small.edit_cut("small", expression="x < 6")
    assert small.viewer.cuts[1].expression == "x < 6"
    small.edit_cut("small", new_name="tight")
    assert [one.name for one in small.viewer.cuts] == ["even", "tight"]
    small.move_cut("tight", 0)
    assert [one.name for one in small.viewer.cuts] == ["tight", "even"]
    small.move_cut("even", 99)
    assert [one.name for one in small.viewer.cuts] == ["tight", "even"]
    small.move_cut("even", -5)
    assert [one.name for one in small.viewer.cuts] == ["even", "tight"]
    small.remove_cut("tight")
    assert [one.name for one in small.viewer.cuts] == ["even"]


def test_a_cut_change_that_cannot_be_made_is_a_sentence(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    small.viewer.add_cut("even", "x % 2 == 0")
    small.viewer.add_cut("small", "x < 4")
    small.switch("nope", True)
    assert "no cut called 'nope'" in small.messages[-1]
    small.edit_cut("nope", expression="x > 1")
    assert "no cut called 'nope'" in small.messages[-1]
    small.edit_cut("small", new_name="even")
    assert "already kept" in small.messages[-1]
    small.edit_cut("small", expression="nosuchbranch > 1")
    assert "nosuchbranch" in small.messages[-1]
    assert small.viewer.cuts[1].expression == "x < 4"
    small.edit_cut("small")  # nothing asked for, and nothing changed
    assert small.viewer.cuts[1].expression == "x < 4"


def test_n_minus_one_draws_under_the_other_cuts_and_shades_the_one_left_out(
    drawn: Workbench,
) -> None:
    drawn.select(4.0, 6.0)
    drawn.cut_to_selection()
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    shown = drawn.n_minus_one("m range")
    assert [(one.low, one.high) for one in shown.bands] == [(4.0, 6.0)]
    assert shown.entries > _passing(drawn)
    drawn.n_minus_one("hard")
    assert drawn.n_minus_one("nope").empty
    assert "no cut called 'nope'" in drawn.messages[-1]


def test_n_minus_one_needs_a_column_and_a_cut(drawn: Workbench) -> None:
    assert Workbench().n_minus_one("hard").message == NO_FILE
    assert drawn.n_minus_one("hard").message


# -- the studies -------------------------------------------------------------------------------


def test_a_fit_by_menu_label_names_the_peak_the_data_was_made_of(drawn: Workbench) -> None:
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.select(*FIT)
    fitted = drawn.fit(ON_A_BACKGROUND)
    assert fitted.kind == "fit" and fitted.plot is not None
    rows = dict(fitted.rows)
    assert float(rows["mean"]) == pytest.approx(5.0, abs=0.02)
    assert float(rows["sigma"]) == pytest.approx(0.25, abs=0.02)
    assert float(rows["yield"]) == pytest.approx(3_000, rel=0.05)
    # the background's parameters read by the term's own numbering, not the model's offset one
    assert "chi2/ndf" in rows and "background p0" in rows and "p3" not in rows
    assert [name for name, _ in fitted.plot.notes] == ["mean", "sigma", "yield"]
    assert drawn.plot_data.curves[0].label == "gaus(0)+expo(3)"


def test_a_fit_by_formula_is_the_fit_the_menu_label_names(drawn: Workbench) -> None:
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.select(*FIT)
    by_label = drawn.fit(ON_A_BACKGROUND)
    by_formula = drawn.fit("gaus(0)+expo(3)")
    assert dict(by_label.rows)["mean"] == dict(by_formula.rows)["mean"]
    assert len(drawn.plot_data.curves[0].x) == 400


def test_a_fit_with_no_range_dragged_reads_the_whole_axis(drawn: Workbench) -> None:
    """With nothing dragged the range is the axis, so *Fit* works before any drag is made.

    The curve is drawn over that whole range and not over a window nobody chose - what the
    buttons in the plot's own bar promise when they light up with no selection on the plot.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    fitted = drawn.fit("Gaussian")
    assert fitted.kind == "fit" and fitted.plot is not None
    assert drawn.selection is None
    assert fitted.plot.curves[0].x[0] == pytest.approx(0.0)
    assert fitted.plot.curves[0].x[-1] == pytest.approx(20.0)
    assert float(dict(fitted.rows)["yield"]) > 0.0


def test_a_fit_of_nothing_is_a_sentence() -> None:
    workbench = Workbench()
    assert workbench.fit("Gaussian").message == NO_FILE
    assert workbench.sideband().kind == "none"
    assert workbench.subtract("pt").kind == "none"
    assert workbench.compare().kind == "none"


def test_a_side_band_needs_a_window_and_counts_the_signal_inside_one(drawn: Workbench) -> None:
    assert drawn.sideband().message == NO_SELECTION
    drawn.select(*WINDOW)
    study = drawn.sideband("Exponential")
    assert study.kind == "sideband"
    rows = dict(study.rows)
    mass = np.asarray(drawn.viewer.page(0, None, ["m"])["m"], dtype=float)
    inside = ((mass >= WINDOW[0]) & (mass < WINDOW[1])).sum()
    assert float(rows["observed"]) == pytest.approx(inside)
    assert float(rows["signal"]) == pytest.approx(float(rows["observed"]) - float(rows["expected"]))
    assert rows["model"] == "expo"
    assert [one.style for one in study.plot.bands] == ["window", "sideband", "sideband"]


def test_a_side_band_named_by_hand_shades_only_where_it_was_fitted(drawn: Workbench) -> None:
    drawn.select(*WINDOW)
    study = drawn.sideband("expo", sidebands=((2.0, 4.0),))
    assert [(one.low, one.high) for one in study.plot.bands] == [(4.5, 5.5), (2.0, 4.0)]


def test_a_subtraction_takes_the_backgrounds_share_off_the_target(drawn: Workbench) -> None:
    drawn.select(*WINDOW)
    made = drawn.subtract("pt")
    assert made.kind == "subtract" and made.plot is not None
    assert made.plot.bars[0].style == "subtracted"
    assert float(dict(made.rows)["scale"]) > 0


def test_a_comparison_lists_the_most_sculpted_column_first(drawn: Workbench) -> None:
    drawn.try_cut("abs(eta) < 1")
    made = drawn.compare()
    assert made.kind == "compare" and len(made.panels) == 4
    assert made.panels[0].title.startswith("eta")
    assert next(name for name, _ in made.rows) == "eta"


def test_a_comparison_of_a_tree_with_no_number_in_it_is_a_sentence(
    bench: Workbench, counted: Path
) -> None:
    bench.open(counted)
    bench.activate("counted.root:words")
    assert bench.compare().kind == "none"
    assert bench.check().ok is False


# -- rows, the macro, the session ---------------------------------------------------------------


def test_rows_page_among_the_entries_that_pass(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    page = small.rows(0, 3)
    assert page.columns[:4] == ("x", "y", "n", "ok") and "v" in page.columns
    assert page.start == 0 and page.passing == COUNTED and len(page.rows) == 3
    assert page.rows[0][0] == "0" and page.rows[0][3] == "true"
    later = small.rows(8, 5)
    assert later.start == 8 and len(later.rows) == 2
    assert small.rows(99, 2).rows == ()
    assert Workbench().rows() == type(page)(columns=(), rows=(), start=0, passing=0)


def test_rows_are_numbered_among_the_entries_a_cut_keeps(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    small.viewer.add_cut("big", "x > 5")
    page = small.rows(0, 2)
    assert page.passing == 4 and page.rows[0][0] == "6"


def test_the_macro_tab_is_the_text_an_export_writes(drawn: Workbench, tmp_path: Path) -> None:
    drawn.select(*WINDOW)
    drawn.fit("Gaussian")
    assert drawn.macro("cuts") == macro_text(drawn.viewer.session, "cuts")
    written = drawn.export_macro(tmp_path / "cuts.C")
    assert Path(str(written)).read_text(encoding="utf-8") == drawn.macro("cuts")
    assert "wrote the macro to" in drawn.messages[-1]
    assert Workbench().macro() == ""


def test_a_macro_called_after_a_reserved_word_is_a_sentence(drawn: Workbench) -> None:
    assert drawn.macro("class") == ""
    assert "C++ keyword" in drawn.messages[-1]
    assert drawn.export_macro(Path("/tmp") / "class.C") is None


def test_a_step_can_be_removed_and_the_macro_no_longer_replays_it(drawn: Workbench) -> None:
    drawn.show("m", record=True)
    assert drawn.steps() == ["plot m"]
    drawn.select(*WINDOW)
    drawn.fit("Gaussian")
    assert drawn.steps() == ["plot m", "fit gaus to m"]
    drawn.remove_step(1)
    assert "fit" not in drawn.macro("cuts")
    assert drawn.steps() == ["plot m"]
    drawn.remove_step(5)
    assert "there is no step 5" in drawn.messages[-1]
    drawn.remove_step("first")
    assert "there is no step first" in drawn.messages[-1]
    assert Workbench().steps() == []


def test_a_pass_is_saved_and_reads_back_with_the_entries_the_cut_kept(
    small: Workbench, tmp_path: Path
) -> None:
    small.activate("counted.root:t/x")
    small.viewer.add_cut("big", "x > 5")
    written = small.save_pass(tmp_path / "pass.root")
    assert open_root(str(written))["t"].num_entries == 4
    assert "wrote the pass to" in small.messages[-1]
    assert small.steps() == [f"saved {written}"]
    assert Workbench().save_pass(tmp_path / "pass.root") is None


def test_a_pass_that_cannot_be_written_is_a_sentence(small: Workbench, tmp_path: Path) -> None:
    assert small.save_pass(tmp_path) is None
    assert "could not be written: that is a folder and not a file" in small.messages[-1]
    assert small.steps() == []


def test_a_session_round_trip_reopens_the_file_the_cuts_and_the_steps(
    drawn: Workbench, tmp_path: Path
) -> None:
    drawn.select(*WINDOW)
    drawn.cut_to_selection()
    drawn.fit("Gaussian")
    saved = drawn.save_session(tmp_path / "session.json")
    assert json.loads(Path(str(saved)).read_text(encoding="utf-8"))["cuts"][0]["name"] == "m range"
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.current == "demo.root:events"
    assert [one.name for one in reopened.viewer.cuts] == ["m range"]
    assert reopened.steps() == drawn.steps()
    assert reopened.macro("cuts") == drawn.macro("cuts")
    assert "wrote the session to" in drawn.messages[-1]


def test_a_session_that_cannot_be_reopened_is_a_sentence(
    bench: Workbench, tmp_path: Path
) -> None:
    bench.open_session(tmp_path / "nowhere.json")
    assert "could not be opened: there is no file of that name" in bench.messages[-1]
    blank = tmp_path / "blank.json"
    blank.write_text(json.dumps({"file": "", "tree": "", "cuts": [], "steps": []}))
    bench.open_session(blank)
    assert "names no file" in bench.messages[-1]
    missing = tmp_path / "missing.json"
    missing.write_text(json.dumps({"file": str(tmp_path / "no.root"), "tree": "t"}))
    bench.open_session(missing)
    assert bench.messages[-1]


def test_a_cut_a_reopened_session_names_that_no_longer_reads_is_a_sentence(
    bench: Workbench, counted: Path, tmp_path: Path
) -> None:
    stale = tmp_path / "stale.json"
    stale.write_text(json.dumps({
        "file": str(counted), "tree": "t",
        "cuts": [{"name": "gone", "expression": "nosuchbranch > 1", "enabled": True}],
        "steps": [],
    }))
    bench.open_session(stale)
    assert [one.name for one in bench.viewer.cuts] == ["gone"]
    assert bench.try_cut("x > 5").ok  # the cut reads on its own
    assert bench.show("x").bars == ()  # and the two together do not
    assert "nosuchbranch" in bench.plot_data.message
    assert bench.cut_rows()[0].passed == 0
    assert bench.compare().kind == "none"


# -- history and the status line ---------------------------------------------------------------


def test_undo_and_redo_walk_back_over_a_cut(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    assert not small.can_undo and not small.can_redo
    small.viewer.scratch = "x > 5"
    small.keep("big")
    assert small.can_undo
    small.undo()
    assert small.viewer.cuts == [] and small.can_redo
    small.redo()
    assert [one.name for one in small.viewer.cuts] == ["big"]


def test_a_new_gesture_clears_what_could_have_been_redone(drawn: Workbench) -> None:
    drawn.select(1.0, 2.0)
    drawn.undo()
    assert drawn.can_redo
    drawn.select(3.0, 4.0)
    assert not drawn.can_redo and drawn.selection == (3.0, 4.0)


def test_a_plot_a_zoom_and_a_log_scale_can_each_be_undone(drawn: Workbench) -> None:
    drawn.show("m", bins=20, record=True)
    assert len(drawn.plot_data.bars[-1].values) == 20
    drawn.undo()
    assert len(drawn.plot_data.bars[-1].values) != 20
    drawn.select(4.0, 5.0)
    drawn.zoom()
    drawn.undo()
    assert drawn.selection == (4.0, 5.0)
    drawn.set_log_y(True)
    drawn.undo()
    assert drawn.plot_data.log_y is False


def test_the_history_remembers_a_hundred_gestures_and_no_more(drawn: Workbench) -> None:
    for at in range(HISTORY + 5):
        drawn.select(float(at), float(at) + 1.0)
    undone = 0
    while drawn.can_undo:
        drawn.undo()
        undone += 1
    assert undone == HISTORY and drawn.can_redo


def test_a_session_that_cannot_be_saved_is_a_sentence(small: Workbench, tmp_path: Path) -> None:
    assert small.save_session(tmp_path) is None
    assert small.messages[-1]


def test_undo_and_redo_with_no_tree_open_walk_back_over_what_was_asked_for(
) -> None:
    workbench = Workbench()
    workbench.select(1.0, 2.0)
    assert workbench.selection == (1.0, 2.0)
    workbench.undo()
    assert workbench.selection is None
    workbench.redo()
    assert workbench.selection == (1.0, 2.0)


def test_undo_and_redo_with_nothing_to_do_say_so(drawn: Workbench) -> None:
    drawn.undo()
    assert drawn.messages[-1] == NOTHING_UNDONE
    drawn.redo()
    assert "nothing to redo" in drawn.messages[-1]


def test_a_gesture_tells_every_listener_what_changed_once_each(drawn: Workbench) -> None:
    heard = _topics(drawn)
    drawn.try_cut("pt > 20")
    assert heard == ["plot", "cuts", "rows", "status"]
    heard.clear()
    drawn.keep("hard")
    assert heard == ["cuts", "plot", "rows", "status", "macro", "history"]
    heard.clear()
    drawn.select(4.0, 5.0)
    assert heard == ["plot", "history"]
    heard.clear()
    drawn.show("m", record=True)
    assert heard == ["plot", "status", "macro", "steps", "history"]


def test_the_status_line_says_the_file_the_tree_the_entries_the_pass_and_the_cut(
    drawn: Workbench,
) -> None:
    assert drawn.status() == "demo.root · events · 20,000 entries · 20,000 pass (100.0%)"
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    kept = _passing(drawn)
    assert drawn.status() == (
        f"demo.root · events · 20,000 entries · {kept:,} pass "
        f"({kept / 20_000:.1%}) · cut pt > 20"
    )
    assert Workbench().status() == NO_FILE


# -- what a window reads back out of the workbench ----------------------------------------------


def test_the_workbench_hands_back_what_a_window_has_to_show(drawn: Workbench) -> None:
    """The expression, the binning and the log scale are what the boxes beside the plot say, and
    none of them is the window's to remember: a zoom writes the binning, an undo puts it back."""
    assert drawn.expression == "m"
    assert drawn.binning == (None, None, None)
    drawn.select(4.0, 5.0)
    drawn.zoom()
    assert drawn.binning == (100, 4.0, 5.0)  # the bars' own count, and the range dragged
    assert drawn.log_y is False
    drawn.set_log_y(True)
    assert drawn.log_y is True


def test_the_study_a_window_shows_is_the_last_one_and_belongs_to_its_expression(
    drawn: Workbench,
) -> None:
    assert drawn.study is None
    drawn.select(*FIT)
    drawn.fit(ON_A_BACKGROUND)
    assert drawn.study is not None and drawn.study.kind == "fit"
    drawn.show("pt")  # another expression: the fitted curve does not belong to it
    assert drawn.study is None


def test_a_comparison_is_what_the_study_panel_is_showing_too(drawn: Workbench) -> None:
    made = drawn.compare()
    assert made.kind == "compare" and made.panels
    assert drawn.study is made  # the panel reads it back the way it reads a fit


def test_a_file_is_closed_and_its_cuts_and_steps_go_with_it(drawn: Workbench) -> None:
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    assert drawn.current is not None
    assert drawn.close_file() == "demo.root"
    assert drawn.viewer is None and drawn.explorer.roots() == []
    assert drawn.plot_data.message == NO_FILE and drawn.status() == NO_FILE
    assert not drawn.can_undo and not drawn.can_redo
    assert drawn.close_file() is None and drawn.messages[-1] == NO_FILE


def test_closing_a_file_that_is_not_open_says_which_ones_are(bench: Workbench) -> None:
    assert bench.close_file("nosuch.root") is None
    assert "no file called 'nosuch.root' is open" in bench.messages[-1]


def test_a_sentence_a_face_refuses_with_goes_to_messages_too(bench: Workbench) -> None:
    heard = _topics(bench)
    bench.say("a window dropped something that is not a file")
    assert bench.messages[-1] == "a window dropped something that is not a file"
    assert heard == ["messages"]


def test_closing_a_file_that_is_not_the_current_one_leaves_the_plot_alone(
    demo: Path, tmp_path: Path,
) -> None:
    other = tmp_path / "other.root"
    with create(str(other)) as held:
        held["events"] = {"m": np.linspace(0.0, 3.0, 10)}
    workbench = Workbench()
    workbench.open(other)
    workbench.open(demo)  # the demo file's only tree becomes current
    workbench.show("m")
    assert workbench.close_file("other.root") == "other.root"
    assert workbench.current == "demo.root:events"  # what was being shown is still shown
    assert workbench.expression == "m"


def test_asking_for_the_log_scale_it_already_has_is_not_a_second_gesture(drawn: Workbench) -> None:
    """The menu's checkbox and the plot's own box are one state, so each reads the other back
    and both ask for the same thing: the second ask must not be a second step of the history."""
    drawn.set_log_y(True)
    undos = len(drawn._undo)
    drawn.set_log_y(True)
    assert len(drawn._undo) == undos and drawn.log_y is True
    drawn.set_log_y(False)
    assert drawn.log_y is False
