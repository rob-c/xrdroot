"""The workbench: every rule the window follows, held without a window.

A gesture is one call and one list of topics; what it drew, what it kept and what it recorded
are the engine's own answers, so each test asks for those answers a second way - the count from
the tree, the peak from the data it was generated with, the pass read back out of the file it
wrote. The demo file is the one the welcome page offers, written into ``tmp_path``.
"""

from __future__ import annotations

import gc
import json
import subprocess
import sys
import weakref
from pathlib import Path

import numpy as np
import pytest

from xrdroot import create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.graph import Graph
from xrdroot.gui.bench import _fits, _format, _splines, functions
from xrdroot.gui.bench.charts import CHARTS
from xrdroot.gui.bench.workbench import (
    HISTORY,
    NO_EXPRESSION,
    NO_FILE,
    NO_REGION,
    NO_SELECTION,
    NO_ZOOM_PROFILE,
    NO_ZOOM_UNBINNED,
    NOTHING_TO_KEEP,
    NOTHING_UNDONE,
    STORED_CHART,
    Box,
    Workbench,
    model_of,
)
from xrdroot.hist import Histogram
from xrdroot.viewmacro import macro_text
from xrdroot.viewsession import MarkedRegion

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

#: The profile's tree: four entries at each of 0, 1 and 2 and three at 3, with values whose
#: mean and error each bin of a profile can be worked out on paper for.
PROFILE_A = np.array([0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3], dtype=float)
PROFILE_B = np.array([1, 2, 3, 4, 10, 20, 20, 30, 5, 6, 7, 8, 100, 100, 100], dtype=float)


#: How many entries the tree in a folder holds: enough for a cut to keep a countable share.
NESTED = 10

#: Where the project installs ROOT 6.40.04 for comparison (see AGENTS.md, "Setup").
ORACLE = Path.home() / ".local" / "root-oracle"
needs_root = pytest.mark.skipif(
    not (ORACLE / "bin" / "root").exists(),
    reason=f"no ROOT oracle at {ORACLE}: a macro of a folder's tree is checked by ROOT's own run",
)


def _demo(folder: Path) -> Path:
    """The demo file, written where the welcome page would write it."""
    from xrdroot.gui.bench._demo import write_demo

    return Path(write_demo(folder))


def _nested(folder: Path) -> Path:
    """A small file whose only tree is two folders in, as a real analysis file keeps its trees.

    ``Btree/DecayTree`` is where an LHCb ntuple puts the tree everyone wants, with nothing but
    the folders above it at the top level. Ten entries of ``x`` from nought to nine and ``y``
    twice that, so every number a replay prints is countable by hand.
    """
    path = folder / "nested.root"
    with create(str(path)) as held:
        held["a/b/deep"] = {"x": np.arange(NESTED, dtype=float),
                            "y": 2.0 * np.arange(NESTED, dtype=float)}  # fmt: skip
        held["a/h_a"] = Histogram.new("h_a", np.linspace(0.0, 10.0, 6), np.arange(5.0))
    return path


@pytest.fixture(scope="module")
def demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The demo file, written once for every test in this module."""
    return _demo(tmp_path_factory.mktemp("demo"))


@pytest.fixture(autouse=True)
def _time_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fit here is given all the time it needs: nothing is charged to the fitter's clock.

    A fit that takes more than a quarter of a second of this process's CPU time is abandoned as
    "does not fit", which is the right rule for a window and the wrong one for a test: a machine
    with a hundred other builds on it runs the same fit three times slower, and a test that asks
    which bins were fitted would then fail for the machine's sake and not the code's. The budget
    is checked where the fitter is, in ``test_gui_bench_fits``, against a clock made slow on
    purpose.
    """
    monkeypatch.setattr(_fits, "CLOCK", lambda: 0.0)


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
    two of them: every number a cut row shows can be worked out on paper. Two trees in a folder
    and one at the top level make it the file of several trees the open rule is checked on.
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


def test_the_demo_file_is_not_written_over_itself_when_the_window_already_has_it_open(
    tmp_path: Path,
) -> None:
    """The demo is written from nought, so the gesture that writes it would empty the very
    file the window is reading when that file is the demo one; it is refused in a sentence
    and the sample is left exactly as it was."""
    workbench = Workbench()
    assert workbench.open_demo(tmp_path) is not None
    before = (tmp_path / "demo.root").read_bytes()
    assert workbench.open_demo(tmp_path) is None
    assert "choose another name" in workbench.messages[-1]
    assert (tmp_path / "demo.root").read_bytes() == before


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


def test_a_file_of_several_trees_shows_the_largest_and_names_the_others(
    counted: Path,
) -> None:
    """The guarantee that used to hold here - several trees leave none current, so an empty pad
    and a question - is gone on purpose: the window now shows the largest and says so, naming
    what it did not show. ``test_a_file_whose_only_tree_is_in_a_folder_opens_on_it`` holds the
    other end of the same rule, and ``test_a_tree_named_on_the_command_line_still_wins`` holds
    that a reader who names one is not overruled."""
    workbench = Workbench()
    assert workbench.open(counted) is not None
    assert workbench.current == "counted.root:t"  # ten entries, where two/a holds four
    assert workbench.messages[-1] == (
        "This file holds 4 trees; showing t, the largest. The others are two/b, two/a and words."
    )
    workbench.activate("counted.root:two/a")
    assert workbench.current == "counted.root:two/a"


def test_a_file_whose_only_tree_is_in_a_folder_opens_on_it(tmp_path: Path) -> None:
    workbench = Workbench()
    assert workbench.open(_nested(tmp_path)) is not None
    assert workbench.current == "nested.root:a/b/deep"
    assert workbench.messages == []  # one tree is the ordinary case, and it says nothing
    assert workbench.viewer.entries == NESTED


def test_a_tree_named_on_the_command_line_still_wins(counted: Path) -> None:
    workbench = Workbench()
    workbench.open(counted)
    workbench.activate("counted.root:two/a")
    assert workbench.current == "counted.root:two/a"


def test_a_file_of_many_trees_names_five_of_them_and_counts_the_rest(tmp_path: Path) -> None:
    path = tmp_path / "many.root"
    with create(str(path)) as held:
        for at in range(8):
            held[f"many/t{at}"] = {"x": np.arange(float(at + 1))}
    workbench = Workbench()
    workbench.open(path)
    assert workbench.current == "many.root:many/t7"  # eight entries, the most there is
    assert workbench.messages[-1] == (
        "This file holds 8 trees; showing many/t7, the largest. The others are many/t6, "
        "many/t5, many/t4, many/t3 and many/t2 and 2 more."
    )


def test_a_search_that_stopped_looking_says_so(tmp_path: Path) -> None:
    path = tmp_path / "deep.root"
    with create(str(path)) as held:
        held["/".join(["d"] * 9) + "/t"] = {"x": np.arange(4.0)}
    workbench = Workbench()
    workbench.open(path)
    assert workbench.current is None  # nine folders in is further than the search looks
    assert "stopped" in workbench.messages[-1]
    assert "--tree" in workbench.messages[-1]


def test_a_file_that_holds_no_tree_at_all_says_nothing_and_shows_nothing(tmp_path: Path) -> None:
    path = tmp_path / "objects.root"
    with create(str(path)) as held:
        held["h"] = Histogram.new("h", np.linspace(0.0, 10.0, 11), np.arange(10.0))
    workbench = Workbench()
    workbench.open(path)
    assert workbench.current is None and workbench.messages == []


def test_a_tree_named_by_its_bare_name_becomes_current(tmp_path: Path) -> None:
    """``--tree DecayTree`` is how a reader who was told a tree's name asks for it: the name one
    tree of the file has, at any depth, is enough - and a path is still a path."""
    workbench = Workbench()
    workbench.open(_nested(tmp_path))
    workbench.choose_tree("nested.root", "deep")
    assert workbench.current == "nested.root:a/b/deep"
    workbench.choose_tree("nested.root", "a/b/deep")
    assert workbench.current == "nested.root:a/b/deep"
    workbench.close_file()


def test_two_trees_of_one_name_are_refused_with_their_paths(tmp_path: Path) -> None:
    path = tmp_path / "twice.root"
    with create(str(path)) as held:
        held["one/Btree"] = {"m": np.arange(4.0)}
        held["two/Btree"] = {"m": np.arange(3.0)}
    workbench = Workbench()
    workbench.open(path)
    workbench.choose_tree("twice.root", "Btree")
    said = workbench.messages[-1]
    assert "'Btree' names 2 trees" in said and "one/Btree, two/Btree" in said
    assert "--tree one/Btree" in said  # what does say which one was meant
    workbench.close_file()


def test_a_tree_name_no_tree_of_the_file_has_is_a_sentence(tmp_path: Path) -> None:
    workbench = Workbench()
    workbench.open(_nested(tmp_path))
    workbench.choose_tree("nested.root", "nope")
    assert "holds no tree called 'nope'" in workbench.messages[-1]
    assert "a/b/deep" in workbench.messages[-1]
    workbench.close_file()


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
    before = bench.current  # the tree the file opened on, which a folder must not move
    assert before == "counted.root:t"
    bench.activate("counted.root:two")
    assert bench.current == before  # a folder is nothing to show


def test_a_click_on_a_split_object_says_it_holds_branches() -> None:
    workbench = Workbench()
    workbench.open(SPLIT)
    workbench.activate("small-evnt-tree-fullsplit.root:tree/evt")
    assert "is a split object" in workbench.messages[-1]
    assert "open it in the Branches column" in workbench.messages[-1]
    workbench.close_file()


def test_a_click_on_a_number_under_a_split_object_draws_it_by_the_name_root_uses() -> None:
    """A member of a split object is a branch of the tree under the name ``TTree::Draw`` takes
    for it, so a click on the member row draws exactly what a click on a top-level branch does.
    """
    workbench = Workbench()
    workbench.open(SPLIT)
    workbench.activate("small-evnt-tree-fullsplit.root:tree/P3.Py")
    shown = workbench.plot_data
    assert shown.x_label == "P3.Py" and shown.message == ""
    assert shown.entries == 100  # every entry of the tree, filled from the member's own column
    assert "P3.Py" in [one.name for one in workbench.viewer.columns()]
    assert workbench.status().startswith("small-evnt-tree-fullsplit.root · tree · "
                                          "100 entries · 100 pass (100.0%)")  # fmt: skip
    workbench.close_file()


def test_a_click_on_a_branch_nothing_can_be_drawn_from_names_its_class_and_the_way_out() -> None:
    """The whole-object branch is not a column of numbers, and the answer a reader gets is about
    the branch and its class - never the expression parser complaining about a character."""
    workbench = Workbench()
    workbench.open(Path(__file__).parent / "data" / "vector-of-class-6.40.root")
    workbench.activate("vector-of-class-6.40.root:tree/whole")
    said = workbench.messages[-1]
    assert "'whole'" in said and "an object of class vector<VectorItem>" in said
    assert "draw a branch of this tree that holds a number an entry" in said
    assert "character" not in said
    workbench.close_file()


def test_a_click_on_a_word_says_it_is_not_a_number() -> None:
    workbench = Workbench()
    workbench.open(SPLIT)
    workbench.activate("small-evnt-tree-fullsplit.root:tree/Beg")
    assert "'Beg'" in workbench.messages[-1] and "holds str" in workbench.messages[-1]
    workbench.close_file()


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


def test_zooming_needs_a_file_open_and_a_column_drawn(small: Workbench) -> None:
    nothing = Workbench()
    nothing.zoom()
    assert nothing.messages[-1] == NO_FILE
    small.zoom()  # a tree current and nothing drawn
    assert small.messages[-1] == NO_EXPRESSION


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
    numbers = dict(fitted.summary)
    assert float(numbers["p1"]) == pytest.approx(5.0, abs=0.02)
    assert float(numbers["p2"]) == pytest.approx(0.25, abs=0.02)
    assert float(rows[_format.ENTRIES]) == pytest.approx(3_000, rel=0.05)
    assert float(dict(fitted.summary)[_format.ENTRIES]) == pytest.approx(3_000, rel=0.05)
    # the shape's own words, with ROOT's numbering beside them as its printout spells it
    assert "chi2/ndf" in rows and _format.row_name("Mean", 1, True) in rows
    assert "background p0" not in rows and "p3" not in rows
    assert [name for name, _ in fitted.plot.notes] == [
        _format.row_name("Mean", 1, True),
        _format.row_name("Sigma", 2, True),
        _format.ENTRIES,
    ]
    assert drawn.plot_data.curves[0].label == "gaus(0)+expo(3)"


def test_every_fitted_parameter_is_listed_beside_the_error_on_it(drawn: Workbench) -> None:
    """A number without its error cannot be compared with another study's, so the card has both.

    The peak's own area is the exception and is listed as the count it is: it is the integral of
    a formula and not one of its parameters, and no fit puts an error on it here.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    fitted = drawn.fit(ON_A_BACKGROUND)
    rows, numbers = dict(fitted.rows), dict(fitted.summary)
    value, error = rows[_format.row_name("Mean", 1, True)].split(" ± ")
    assert float(value) == pytest.approx(numbers["p1"]) and 0.0 < float(error) < 0.05
    assert dict(fitted.plot.stats)[_format.row_name("Sigma", 2, True)] == rows[
        _format.row_name("Sigma", 2, True)
    ]
    assert rows[_format.ENTRIES] == f"{numbers[_format.ENTRIES]:.6g}"
    assert " ± " not in rows["chi2/ndf"]  # a figure of merit is not a fitted parameter


def test_a_fit_by_formula_is_the_fit_the_menu_label_names(drawn: Workbench) -> None:
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.select(*FIT)
    by_label = drawn.fit(ON_A_BACKGROUND)
    by_formula = drawn.fit("gaus(0)+expo(3)")
    assert dict(by_label.rows)[_format.row_name("Mean", 1, True)] == dict(by_formula.rows)[
        _format.row_name("Mean", 1, True)
    ]
    assert len(drawn.plot_data.curves[0].x) == 400


def test_a_fit_with_no_range_dragged_reads_the_whole_axis(drawn: Workbench) -> None:
    """With nothing dragged the range is the axis, so *Fit* works before any drag is made.

    The curve is drawn over that whole range and not over a window nobody chose - what the
    buttons in the plot's own bar promise when they light up with no selection on the plot. The
    model has to be one these bins can carry: a bare Gaussian asked to describe a peak on a
    falling background widens until its own centre leaves the axis, and that refusal is
    ``test_a_peak_the_bins_cannot_carry_is_refused_rather_than_reported``'s business.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    fitted = drawn.fit(ON_A_BACKGROUND)
    assert fitted.kind == "fit" and fitted.plot is not None
    assert drawn.selection is None
    assert fitted.plot.curves[0].x[0] == pytest.approx(0.0)
    assert fitted.plot.curves[0].x[-1] == pytest.approx(20.0)
    assert float(dict(fitted.rows)[_format.ENTRIES]) > 0.0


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
    drawn.show("m", bins=200, low=0.0, high=20.0, record=True)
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


def test_a_pass_may_not_be_saved_over_the_file_it_is_showing(
    small: Workbench, counted: Path
) -> None:
    """The source is not a destination: Messages says so in a sentence, nothing is recorded,
    and the sample is exactly the file it was."""
    before = counted.read_bytes()
    assert small.save_pass(counted) is None
    assert "the file this view is reading" in small.messages[-1]
    assert counted.read_bytes() == before
    assert small.steps() == []


def test_a_session_and_a_macro_may_not_be_saved_over_the_file_they_replay(
    small: Workbench, counted: Path, tmp_path: Path
) -> None:
    """Every spelling of the sample - its path, a link to it, the ``file://`` URL that wraps
    it - is refused for the session and the macro, and the sample is left as it was."""
    before = counted.read_bytes()
    link = tmp_path / "link.root"
    link.symlink_to(counted)
    for spelling in (counted, link, counted.as_uri()):
        assert small.save_session(spelling) is None
        assert "choose another name" in small.messages[-1]
        assert small.export_macro(spelling) is None
        assert "choose another name" in small.messages[-1]
    assert counted.read_bytes() == before


def test_a_pass_may_not_be_saved_over_another_file_the_window_has_open(
    small: Workbench, tmp_path: Path
) -> None:
    """Two samples are open at once and either may be the destination of the other's save,
    so the window hands the viewer every file it has open and not only the one shown."""
    other = _nested(tmp_path)
    small.open(other)
    small.activate(f"{other.name}:a/b/deep")
    small.activate("counted.root:t")  # back to the first sample, both of them still open
    before = other.read_bytes()
    for write in (small.save_pass, small.save_session, small.export_macro):
        assert write(other) is None
        assert "choose another name" in small.messages[-1]
        assert other.read_bytes() == before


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


def test_a_session_of_a_tree_in_a_folder_reopens_on_it(tmp_path: Path) -> None:
    """A session names its tree by its path, so a tree two folders deep is reopened where it
    was and not at the top level, which holds no key of that name."""
    bench = Workbench()
    bench.open(_nested(tmp_path))
    bench.show("x", record=True)
    saved = bench.save_session(tmp_path / "deep.json")
    assert json.loads(Path(str(saved)).read_text(encoding="utf-8"))["tree"] == "a/b/deep"
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.current == "nested.root:a/b/deep"
    assert reopened.viewer.entries == NESTED
    assert reopened.steps() == bench.steps()
    assert reopened.macro() == bench.macro()


@needs_root
def test_the_macro_for_a_tree_in_a_folder_runs_in_root_with_the_same_numbers(
    tmp_path: Path,
) -> None:
    """The macro opens the tree by ``Btree/DecayTree`` and not by ``DecayTree``: ROOT finds a
    tree in a folder by that path and by nothing else, so a macro written with the name alone
    printed no tree at all - and ROOT 6.40.04 is the one that says so here."""
    bench = Workbench()
    bench.open(_nested(tmp_path))
    drawn = bench.show("x", bins=5, low=0.0, high=10.0, record=True)
    counts = np.asarray(drawn.bars[0].values, dtype=float)
    assert counts.tolist() == [2, 2, 2, 2, 2]  # nought to nine, five bins of two
    assert bench.try_cut("x > 4").ok
    bench.keep("above four")
    macro = bench.export_macro(tmp_path / "analysis.C")
    assert macro is not None
    assert 'const char *tree = "a/b/deep",' in Path(str(macro)).read_text(encoding="utf-8")
    done = subprocess.run([str(ORACLE / "bin" / "root"), "-l", "-b", "-q", str(macro)],
                          capture_output=True, text=True, timeout=120, cwd=tmp_path,
                          check=False)  # fmt: skip
    assert done.returncode == 0, done.stderr and done.stdout
    assert "cut above four" in done.stdout and "passed 5 failed 5" in done.stdout
    assert bench.check().passed == 5
    with open_root(str(tmp_path / "analysis_out.root")) as root:
        written = root["h0_x"]
        assert written.entries == NESTED
        assert np.array_equal(np.asarray(written.counts(), dtype=float), counts)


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


def test_the_status_line_of_a_tree_with_nothing_to_count_gives_its_entries(tmp_path: Path
                                                                           ) -> None:  # fmt: skip
    """A tree whose branches are all objects or words has no column to fill a histogram with, so
    there is no share passing to report: ``0 pass (0.0%)`` would be a failure invented by the
    sentence rather than found in the file - the DST that showed it holds 73,275 entries."""
    path = tmp_path / "words.root"
    with create(str(path)) as held:
        held["words"] = {"word": np.array(["a", "b", "c"])}
    workbench = Workbench()
    workbench.open(path)
    assert workbench.status() == "words.root · words · 3 entries"
    assert "pass" not in workbench.status()
    assert not workbench.check().ok  # and Messages is not given a sentence for merely looking
    assert workbench.messages == []
    workbench.close_file()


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


def test_a_dropped_workbench_has_closed_its_file_before_the_collector_is_asked(
    demo: Path,
) -> None:
    """A window that is dropped lets go of its file at once, not when the collector next runs.

    What a gesture is answered from is held by the workbench, and the reader of those values was
    a bound method of the workbench itself: the workbench referred to itself through its own
    cache, so dropping it freed nothing until the cycle collector happened to run, and its file
    stayed open until then - a ``ResourceWarning`` in whichever test the collection landed on.
    The collector is disabled here, so only a release that needs no collection at all passes: the
    tree is gone the moment the workbench is, and the handle under it has been closed.
    """
    collector = gc.isenabled()
    gc.disable()
    try:
        workbench = Workbench()
        workbench.open(demo)
        workbench.activate("demo.root:events/m")
        workbench.try_cut("pt > 20")
        assert workbench.plot_data.bars and workbench.sparkline("eta") is not None
        handle = workbench.viewer.tree._source.handle  # the file object the tree is read through
        viewer_ref = weakref.ref(workbench.viewer)
        del workbench
        assert viewer_ref() is None, "the tree is still held, so its file is still open"
        assert handle.closed
    finally:
        if collector:
            gc.enable()


def test_closing_a_file_lets_go_of_every_value_it_kept(drawn: Workbench) -> None:
    """Closing a file lets go of its columns, masks, ends and sparklines, not only its viewer."""
    drawn.try_cut("pt > 20")
    drawn.keep("hard")
    drawn.add_region(4.0, 6.0)
    assert drawn.region_entries() > 0 and drawn.sparkline("pt") is not None
    assert len(drawn._keep) > 0 and len(drawn._held._kept) > 0
    handle = drawn.viewer.tree._source.handle
    assert drawn.close_file() == "demo.root"
    assert handle.closed
    assert len(drawn._keep) == 0 and drawn._keep.bytes == 0
    assert not drawn._held._kept  # nor the values a region's count is answered from
    assert not [one for one in drawn._sparklines if one[0] == "demo.root:events"]
    assert not [one for one in drawn._spans if one[0] == "demo.root:events"]


def test_opening_another_file_lets_go_of_every_value_kept_for_the_last_tree(
    demo: Path, tmp_path: Path,
) -> None:
    """Another file is another tree: the values of the last one spend no more of the budget."""
    other = tmp_path / "other.root"
    with create(str(other)) as held:
        held["t"] = {"x": np.arange(10.0)}
    workbench = Workbench()
    workbench.open(demo)
    workbench.show("m")
    workbench.add_region(4.0, 6.0)
    assert workbench.region_entries() > 0 and workbench.sparkline("pt") is not None
    assert len(workbench._keep) > 0 and len(workbench._held._kept) > 0
    workbench.open(other)
    assert workbench.current == "other.root:t"
    assert len(workbench._keep) == 0 and workbench._keep.bytes == 0
    assert not workbench._held._kept
    assert not [one for one in workbench._sparklines if one[0] == "demo.root:events"]
    assert not [one for one in workbench._spans if one[0] == "demo.root:events"]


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


# -- the ways of drawing ---------------------------------------------------------------------
#
# A chart is ROOT's own draw option, so what is held here is what each one draws of *this*
# data: the bars and their statistics box, the cells of a heat map, a reproducible sample of
# the entries, a profile's means, the ends a picture is ranged between and the cut a dragged
# rectangle writes. The numbers are the engine's and NumPy's, asked a second way each time.


def _listed(rows: tuple[tuple[str, str], ...]) -> dict[str, str]:
    """The statistics box as a panel reads it: a name and the value beside it."""
    return dict(rows)


def _profiled(folder: Path) -> Workbench:
    """A workbench over the profile's tree, its tree current and ``b:a`` drawn."""
    path = folder / "profiled.root"
    with create(str(path)) as held:
        held["t"] = {"a": PROFILE_A, "b": PROFILE_B}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("profiled.root:t")
    workbench.show("b:a")
    return workbench


@pytest.fixture
def profiled(tmp_path: Path) -> Workbench:
    """The profile's tree, drawn as ``b:a``: a picture of two expressions, nothing else done."""
    return _profiled(tmp_path)


def test_a_distribution_carries_root_s_statistics_box_and_the_cut_it_is_drawn_under(
    small: Workbench,
) -> None:
    small.activate("counted.root:t/x")
    shown = small.plot_data
    assert (shown.chart, shown.x_label, shown.y_label) == ("HIST", "x", "entries")
    assert _listed(shown.stats) == {"Entries": "10", "Mean": "4.5", "Std Dev": "2.87228"}
    assert shown.cut == ""  # nothing is cut, so the title has no braces to draw
    small.try_cut("x > 3")
    assert small.plot_data.cut == "x > 3"
    assert _listed(small.plot_data.stats) == {
        "Entries": "6", "Mean": "6.5", "Std Dev": "1.70783"
    }


def test_an_axis_with_nothing_in_it_has_no_mean_to_show(small: Workbench) -> None:
    small.activate("counted.root:t/x")
    small.try_cut("x > 100")
    assert _listed(small.plot_data.stats)["Entries"] == "0"
    assert _listed(small.plot_data.stats)["Mean"] == _format.cell(None)


def test_a_picture_of_two_expressions_names_both_axes_and_the_height_that_is_counted(
    small: Workbench,
) -> None:
    shown = small.show("y:x")
    assert small.axes == ("x", "y") and shown.chart == "COLZ"
    assert (shown.x_label, shown.y_label, shown.z_label) == ("x", "y", "entries")
    assert shown.points is None and shown.profile is None and shown.cells is not None
    assert _listed(shown.stats) == {
        "Entries": "10", "Mean x": "4.5", "Mean y": "-4.5",
        "Std Dev x": "2.87228", "Std Dev y": "2.87228",
    }  # fmt: skip


def test_the_axes_are_read_the_way_root_writes_them_the_last_one_first(drawn: Workbench) -> None:
    cases = (
        ("pt:m", ("m", "pt")),
        ("sqrt(pt)*cosh(eta):pt:m", ("m", "pt", "sqrt(pt)*cosh(eta)")),
        ("TMath::Sqrt(pt):m", ("m", "TMath::Sqrt(pt)")),  # a scope is not a separator
        ("x > 0 ? 1 : 0 : m", ("m", "x > 0 ? 1 : 0")),  # nor is a ternary's colon
        ("TMath::Max(a, b) ? c : d", ("TMath::Max(a, b) ? c : d",)),  # nor one in brackets
    )
    for written, wanted in cases:
        drawn.show(written)
        assert drawn.axes == wanted


def test_each_way_of_drawing_two_expressions_bins_them_as_the_design_says(
    drawn: Workbench,
) -> None:
    drawn.show("pt:m")
    counted = {
        option: drawn.set_chart(option).cells.values.shape
        for option in ("COLZ", "BOX", "CONT", "LEGO2", "SURF1")
    }
    assert counted == {
        "COLZ": (44, 44), "BOX": (22, 22), "CONT": (40, 40),
        "LEGO2": (30, 30), "SURF1": (34, 34),
    }  # fmt: skip
    assert drawn.show("pt:m", bins=12).cells.values.shape == (12, 12)  # the boxes win


#: The field of a :class:`~xrdroot.gui.bench.plotdata.PlotData` each way of drawing is read from,
#: which is what a face paints and what no other chart fills.
READ_FROM: dict[str, str] = {
    "HIST": "bars", "E1": "bars", "COLZ": "cells", "SCAT": "points", "BOX": "cells",
    "CONT": "cells", "LEGO2": "cells", "SURF1": "cells", "PROF": "profile",
    "P": "points", "PCOL": "points",
}  # fmt: skip

#: One expression of each count, on the demo file and on the hand-checked tree: what a card is
#: asked to draw a picture of - a column, two columns, and a cloud in space.
SPELLED: dict[str, dict[int, str]] = {
    "demo": {1: "m", 2: "pt:m", 3: "sqrt(pt)*cosh(eta):pt:m"},
    "counted": {1: "x", 2: "y:x", 3: "n:y:x"},
}


def test_every_way_of_drawing_fills_the_field_its_chart_is_read_from(
    drawn: Workbench, small: Workbench,
) -> None:
    """Eleven cards, each asked on the twenty-thousand-entry demo file and again on the tree of
    ten: a card that draws nothing is a card that lies about what the window can do."""
    for workbench, written in ((drawn, SPELLED["demo"]), (small, SPELLED["counted"])):
        for card in CHARTS:
            workbench.show(written[card.expressions])
            shown = workbench.set_chart(card.option)
            assert shown.chart == card.option and not shown.empty
            assert shown.x_label and shown.stats[0][0] == "Entries"
            assert getattr(shown, READ_FROM[card.option]) is not None
            assert shown.cut == "" and shown.log_y is False
            assert shown.points is None or card.option in ("SCAT", "P", "PCOL")


def test_the_ends_a_picture_is_drawn_between_are_round_and_a_cut_does_not_move_them(
    drawn: Workbench,
) -> None:
    """A cut moves the data inside the frame and not the frame around the data: watching a
    shape change is what a cut is for, and a frame that follows the selection hides it."""
    drawn.show("pt:m")
    before = drawn.plot_data.cells
    ends = ((float(before.x_edges[0]), float(before.x_edges[-1])),
            (float(before.y_edges[0]), float(before.y_edges[-1])))
    assert ends == ((0.0, 16.0), (0.0, 100.0))
    drawn.try_cut("pt > 20")
    after = drawn.plot_data.cells
    assert ((float(after.x_edges[0]), float(after.x_edges[-1])),
            (float(after.y_edges[0]), float(after.y_edges[-1]))) == ends
    assert after.values.sum() < before.values.sum()


def test_a_heat_map_on_the_hand_checked_tree_counts_the_entries_it_was_given(
    small: Workbench,
) -> None:
    """Ten entries of ``x`` from nought to nine against ``y`` of minus the same: every cell of a
    heat map can be counted from the list, so the total is ten and the cell at the crossing of
    four and minus four holds the one entry that is both."""
    small.activate("counted.root:t")
    cells = small.show("y:x").cells
    assert cells is not None and cells.values.sum() == COUNTED
    inside = (cells.x_edges[:-1] <= 4.0) & (cells.x_edges[1:] > 4.0)
    up = (cells.y_edges[:-1] <= -4.0) & (cells.y_edges[1:] > -4.0)
    assert cells.values[np.ix_(inside, up)].sum() == 1
    small.try_cut("x > 3")
    cut_cells = small.plot_data.cells
    assert cut_cells is not None and cut_cells.values.sum() == 6  # four to nine kept


def test_a_range_of_one_value_still_has_two_ends(tmp_path: Path) -> None:
    path = tmp_path / "flat.root"
    with create(str(path)) as held:
        held["t"] = {"flat": np.zeros(5), "other": np.arange(5.0)}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("flat.root:t/flat")
    cells = workbench.show("other:flat").cells
    assert float(cells.y_edges[0]) < float(cells.y_edges[-1])


def test_a_scatter_is_a_reproducible_sample_of_at_most_nine_thousand_entries(
    drawn: Workbench, small: Workbench,
) -> None:
    drawn.show("pt:m")
    drawn.set_chart("SCAT")
    first = drawn.plot_data.points
    again = drawn.plot_data.points
    assert first is not None and len(first.x) == 9_000 and first.total == 20_000
    assert np.array_equal(first.x, again.x) and np.array_equal(first.y, again.y)
    assert first.z is None and first.ranges == ((0.0, 16.0), (0.0, 100.0))
    small.activate("counted.root:t/x")
    small.show("y:x")
    few = small.set_chart("SCAT").points
    assert few is not None and few.total == COUNTED and len(few.x) == COUNTED


def test_the_profile_is_the_mean_of_one_expression_in_bins_of_the_other(
    profiled: Workbench,
) -> None:
    shown = profiled.set_chart("PROF")
    assert (shown.x_label, shown.y_label) == ("a", "mean of b")
    profile = shown.profile
    assert profile is not None and profile.label == "mean of b"
    # four entries at 0, 1 and 2 and three at 3: one bin each, and each mean by hand
    assert np.asarray(profile.mean) == pytest.approx([2.5, 20.0, 6.5, 100.0])
    assert np.asarray(profile.error) == pytest.approx([0.559017, 3.535534, 0.559017, 0.0],
                                                      abs=1e-6)


def test_a_bin_too_empty_for_a_mean_is_left_out_of_a_profile(tmp_path: Path) -> None:
    """Ten entries spread over forty bins leave every bin holding one entry, and the mean of one
    entry is that entry: nothing in this picture is a mean, so the profile has no points at
    all rather than a line through the ten entries it was made of."""
    path = tmp_path / "sparse.root"
    with create(str(path)) as held:
        held["t"] = {"a": np.arange(10.0), "b": np.arange(10.0) * 2.0}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("sparse.root:t")
    workbench.show("b:a")
    profile = workbench.set_chart("PROF").profile
    assert profile is not None and profile.x.size == 0
    assert profile.mean.size == profile.error.size == 0


def test_the_profile_means_what_numpy_means_over_the_same_bins(drawn: Workbench) -> None:
    drawn.show("pt:m")
    profile = drawn.set_chart("PROF").profile
    mass = np.asarray(drawn.viewer.page(0, None, ["m"])["m"], dtype=float)
    hard = np.asarray(drawn.viewer.page(0, None, ["pt"])["pt"], dtype=float)
    edges = np.linspace(0.0, 16.0, 41)  # the picture's own forty bins across mass
    inside = (mass >= edges[0]) & (mass < edges[-1])
    which = np.digitize(mass, edges) - 1
    filled = [at for at in range(40) if (inside & (which == at)).sum() >= 3]
    assert profile is not None
    assert np.asarray(profile.mean) == pytest.approx(
        [hard[inside & (which == at)].mean() for at in filled]
    )
    assert np.asarray(profile.x) == pytest.approx(
        [(edges[at] + edges[at + 1]) / 2 for at in filled]
    )


def test_three_expressions_are_drawn_as_a_cloud_in_space(small: Workbench) -> None:
    small.activate("counted.root:t")
    shown = small.plot_axes("x", "y", "n")
    assert small.axes == ("x", "y", "n") and shown.chart == "P"
    assert (shown.x_label, shown.y_label, shown.z_label) == ("x", "y", "n")
    points = shown.points
    assert points is not None and points.z is not None and len(points.z) == COUNTED
    assert points.total == COUNTED and len(points.ranges) == 3
    assert [name for name, _one in shown.stats] == [
        "Entries", "Mean x", "Mean y", "Mean z",
        "Std Dev x", "Std Dev y", "Std Dev z",
    ]  # fmt: skip
    assert small.set_chart("PCOL").z_label == "n"


def test_the_axis_wells_write_the_expression_the_plot_anything_box_reads(
    drawn: Workbench,
) -> None:
    drawn.plot_axes("m", "pt")
    assert drawn.expression == "pt:m" and drawn.axes == ("m", "pt")
    assert drawn.plot_axes("m").chart == "HIST"
    assert drawn.plot_axes("", "pt").empty and "across the x axis" in drawn.messages[-1]
    assert drawn.plot_axes("m", "", "eta").empty
    assert "needs an expression up the y axis" in drawn.messages[-1]


def test_choosing_a_chart_is_a_gesture_that_is_undone_and_kept_in_the_session(
    drawn: Workbench, tmp_path: Path,
) -> None:
    drawn.show("pt:m")
    heard = _topics(drawn)
    assert drawn.set_chart("LEGO2").chart == "LEGO2"
    assert heard == ["plot", "history"]
    assert drawn.plot_data.cells.values.shape == (30, 30)
    drawn.undo()
    assert drawn.chart == "COLZ" and drawn.plot_data.cells.values.shape == (44, 44)
    drawn.redo()
    assert drawn.chart == "LEGO2"
    saved = drawn.save_session(tmp_path / "session.json")
    assert json.loads(Path(str(saved)).read_text(encoding="utf-8"))["chart"] == "LEGO2"


def test_a_reopened_session_draws_the_chart_it_was_left_in(
    drawn: Workbench, tmp_path: Path,
) -> None:
    drawn.show("pt:m")
    drawn.set_chart("LEGO2")
    reopened = Workbench()
    reopened.open_session(drawn.save_session(tmp_path / "session.json"))
    assert reopened.viewer.session.chart == "LEGO2"  # kept, though nothing is drawn yet
    assert reopened.show("pt:m").chart == "LEGO2"
    undos = len(reopened._undo)
    assert reopened.set_chart("LEGO2").chart == "LEGO2"  # the card already outlined
    assert len(reopened._undo) == undos


def test_a_chart_that_does_not_draw_this_many_expressions_is_a_sentence(
    small: Workbench,
) -> None:
    small.activate("counted.root:t/x")
    undos = len(small._undo)
    shown = small.set_chart("LEGO2")
    assert shown.empty and "not a way of drawing 1 expression" in shown.message
    assert "Histogram HIST" in shown.message and "Lego LEGO2" not in shown.message
    assert small.chart == "HIST" and len(small._undo) == undos


def test_a_picture_of_expressions_root_has_no_draw_for_is_refused_by_name(
    drawn: Workbench,
) -> None:
    drawn.show("a:b:c:d")
    assert drawn.set_chart("COLZ").message.endswith("the cards for a:b:c:d are none at all")
    assert Workbench().chart == "HIST"  # nothing drawn, drawn as the first card


def test_a_chosen_chart_belongs_to_the_number_of_expressions_it_was_chosen_for(
    drawn: Workbench,
) -> None:
    drawn.show("pt:m")
    drawn.set_chart("SURF1")
    drawn.show("m")
    assert drawn.chart == "HIST"  # a surface of two expressions says nothing about one
    drawn.set_chart("E1")
    assert drawn.chart == "E1"
    drawn.show("pt:m")
    assert drawn.chart == "COLZ"


def test_a_preview_is_the_picture_at_a_card_s_size(drawn: Workbench) -> None:
    """A card in the gallery is a hundred pixels wide, so its picture carries half the bins and a
    fifth of the points a canvas of the same data would."""
    drawn.show("pt:m", record=True)
    small = drawn.preview("LEGO2")
    assert small.chart == "LEGO2" and small.cells is not None
    assert small.cells.values.shape == (15, 15)  # half of a lego's thirty bins
    scatter = drawn.preview("SCAT")
    assert scatter.points is not None and len(scatter.points.x) == 1_800  # a fifth of nine


def test_a_preview_records_notifies_and_remembers_nothing(drawn: Workbench) -> None:
    drawn.show("pt:m", record=True)
    session = drawn.viewer.session.to_json()
    heard = _topics(drawn)
    undos, redos, steps = drawn.can_undo, drawn.can_redo, drawn.steps()
    before = drawn.plot_data
    drawn.preview("LEGO2")
    drawn.preview("SCAT")
    assert heard == []  # no panel is told to redraw
    assert drawn.viewer.session.to_json() == session
    assert (drawn.can_undo, drawn.can_redo, drawn.steps()) == (undos, redos, steps)
    after = drawn.plot_data
    assert drawn.chart == "COLZ" and after.chart == before.chart
    assert (after.entries, after.stats, after.cut) == (before.entries, before.stats, before.cut)
    assert after.cells is not None and before.cells is not None
    assert np.array_equal(after.cells.values, before.cells.values)  # the picture is as it was


def test_a_preview_of_a_chart_that_does_not_fit_is_a_sentence_and_nothing_else(
    drawn: Workbench, small: Workbench,
) -> None:
    heard = _topics(drawn)
    assert drawn.preview("PROF").empty
    assert "not a way of drawing 1 expression" in drawn.preview("PROF").message
    assert heard == [] and drawn.messages == []
    assert small.preview("COLZ").message == NO_EXPRESSION  # a tree current, nothing drawn
    assert Workbench().preview("COLZ").message == NO_FILE


def test_a_branch_s_sparkline_is_twenty_eight_bars_read_once_and_kept(small: Workbench) -> None:
    counts = small.sparkline("x")
    assert counts is not None and len(counts) == 28 and counts.sum() == COUNTED
    assert small.sparkline("x") is counts  # read once for the tree and the branch
    assert small.sparkline("v") is None  # an array per entry is nothing to bin
    assert small.sparkline("nosuchbranch") is None
    assert Workbench().sparkline("x") is None


def test_a_branch_of_no_numbers_has_a_sparkline_of_no_bars(tmp_path: Path) -> None:
    path = tmp_path / "quiet.root"
    with create(str(path)) as held:
        held["t"] = {"nan": np.full(4, np.nan), "x": np.arange(4.0)}
    workbench = Workbench()
    workbench.open(path)
    workbench.activate("quiet.root:t")
    counts = workbench.sparkline("nan")
    assert counts is not None and counts.sum() == 0


def test_a_box_dragged_on_a_picture_selects_both_its_ranges(small: Workbench) -> None:
    small.activate("counted.root:t")
    small.show("y:x")
    small.select(1.0, 2.0)
    small.select_box(6.5, 0.0, -3.0, -9.0)  # a drag up and to the left selects the same box
    assert small.box_selection == Box(0.0, 6.5, -9.0, -3.0)
    assert small.selection is None  # one selection at a time: a rectangle or a range
    assert small.plot_data.bands == ()
    small.clear_selection()
    assert small.box_selection is None


def test_cutting_to_a_box_writes_one_cut_of_both_conditions(small: Workbench) -> None:
    small.activate("counted.root:t")
    small.show("y:x")
    small.select_box(0.0, 6.5, -9.0, -3.0)
    assert small.cut_to_selection() == "x and y box"
    assert small.viewer.cuts[0].expression == "0 <= x && x < 6.5 && -9 <= y && y < -3"
    assert small.box_selection is None and small.check().passed == 3


def test_the_cut_a_box_writes_is_the_text_the_design_spells(drawn: Workbench) -> None:
    drawn.show("pt:m")
    drawn.select_box(0.0, 6.5, 20.0, 80.0)
    assert drawn.cut_to_selection() == "m and pt box"
    assert drawn.viewer.cuts[0].expression == "0 <= m && m < 6.5 && 20 <= pt && pt < 80"


def test_zooming_a_box_sets_both_ranges(small: Workbench) -> None:
    small.activate("counted.root:t")
    small.show("y:x")
    small.select_box(2.0, 6.0, -8.0, -2.0)
    small.zoom()
    cells = small.plot_data.cells
    assert small.box_selection is None and small.selection is None
    assert (float(cells.x_edges[0]), float(cells.x_edges[-1])) == (2.0, 6.0)
    assert (float(cells.y_edges[0]), float(cells.y_edges[-1])) == (-8.0, -2.0)
    assert cells.values.shape == (44, 44)  # the count of bins it was drawn with
    assert small.binning == (44, 2.0, 6.0)


def test_a_box_on_a_distribution_or_of_things_that_are_not_numbers_is_a_sentence(
    small: Workbench,
) -> None:
    small.activate("counted.root:t/x")
    small.select_box(1.0, 2.0, 3.0, 4.0)
    assert small.box_selection is None and "draws one axis" in small.messages[-1]
    small.show("y:x")
    small.select_box("left", 2.0, 3.0, 4.0)
    assert "a rectangle is four numbers" in small.messages[-1]
    assert small.box_selection is None


def test_zooming_a_box_needs_a_picture_with_bins_in_it(small: Workbench) -> None:
    small.activate("counted.root:t")
    small.show("y:x")
    small.set_chart("SCAT")
    small.select_box(2.0, 6.0, -8.0, -2.0)
    small.zoom()
    assert small.messages[-1] == NO_ZOOM_UNBINNED
    assert small.box_selection is not None  # the box is still there to try again with


def test_zooming_a_box_on_a_profile_says_what_a_profile_is(
    profiled: Workbench,
) -> None:
    """A reader told their profile is "the entries themselves" would look for a picture that is
    not on the screen: a profile is binned across, and only across."""
    profiled.set_chart("PROF")
    profiled.select_box(0.5, 2.5, 10.0, 30.0)
    profiled.zoom()
    assert profiled.messages[-1] == NO_ZOOM_PROFILE
    assert "a mean in each bin across" in profiled.messages[-1]
    assert profiled.box_selection is not None


def test_the_steps_name_the_chart_a_picture_was_drawn_as(drawn: Workbench) -> None:
    drawn.show("pt:m")
    drawn.set_chart("LEGO2")
    drawn.show("pt:m", record=True)
    assert drawn.steps() == ["plot pt:m drawn as LEGO2"]
    heard = _topics(drawn)
    drawn.set_chart("SURF1")
    assert drawn.steps() == ["plot pt:m drawn as SURF1"]
    assert heard == ["plot", "history", "macro", "steps"]
    assert [one for one in drawn.macro("cuts").splitlines() if "drawn as" in one] == [
        '    // drawn as: tree->Draw("pt:m", s0.Data(), "SURF1");'
    ]


def test_a_distribution_drawn_as_points_is_named_in_the_step_list(drawn: Workbench) -> None:
    drawn.show("m", record=True)
    assert drawn.steps() == ["plot m"]  # the way a distribution is always drawn, unsaid
    drawn.set_chart("E1")
    assert drawn.steps() == ["plot m drawn as E1"]
    drawn.set_chart("HIST")
    assert drawn.steps() == ["plot m"]


def test_a_bare_picture_of_two_expressions_is_a_look_and_not_a_step(drawn: Workbench) -> None:
    drawn.show("pt:m", record=True)
    assert drawn.steps() == [] and "drawn as" not in drawn.macro("cuts")


def test_a_study_made_after_the_plot_is_not_the_step_a_chart_renames(drawn: Workbench) -> None:
    drawn.show("m", record=True)
    drawn.show("pt:m")  # another picture, drawn in a chart and recorded nowhere
    heard = _topics(drawn)
    drawn.set_chart("LEGO2")
    assert drawn.steps() == ["plot m"]
    assert heard == ["plot", "history"]  # the last step is not this picture's step
    drawn.show("m", record=True)
    drawn.select(*FIT)
    drawn.fit("Gaussian")
    drawn.set_chart("E1")
    assert drawn.steps()[:1] == ["plot m"]  # a fit's step after it is left as it was


def test_a_stored_histogram_is_drawn_as_it_was_stored_and_not_as_a_chart(
    bench: Workbench, counted: Path,
) -> None:
    bench.open(counted)
    bench.activate("counted.root:h_x")
    assert bench.set_chart("E1").message == STORED_CHART
    assert bench.preview("E1").message == STORED_CHART


def test_a_session_saved_before_the_charts_existed_still_opens(
    bench: Workbench, counted: Path, tmp_path: Path,
) -> None:
    old = tmp_path / "old.json"
    old.write_text(
        json.dumps({"file": str(counted), "tree": "t", "cuts": [], "steps": []}),
        encoding="utf-8",
    )
    bench.open_session(old)
    assert bench.chart == "HIST"
    bench.show("y:x")
    assert bench.chart == "COLZ"


# -- regions -----------------------------------------------------------------------------------

#: The two side bands of the RapidFit study, and the gap between them where the peak is.
LOW_BAND, HIGH_BAND = (5203.0, 5318.0), (5424.0, 5551.0)
GAP = "Between 5318 and 5424"


def test_a_drag_marks_a_region_and_a_second_drag_marks_another(drawn: Workbench) -> None:
    """Two bands are two: named in the order they are dragged, kept in the order they lie."""
    first = drawn.add_region(4.0, 4.5)
    second = drawn.add_region(5.5, 6.0)
    assert first is not None and first.name == "band 1"
    assert second is not None and second.name == "band 2"
    assert [(one.low, one.high) for one in drawn.regions] == [(4.0, 4.5), (5.5, 6.0)]


def test_a_region_marks_the_plot_with_its_own_name(drawn: Workbench) -> None:
    """A region is drawn as a band of the style the note names, labelled with its own name."""
    drawn.add_region(4.0, 4.5)
    bands = [one for one in drawn.plot_data.bands if one.style == "region"]
    assert [(one.low, one.high, one.label) for one in bands] == [(4.0, 4.5, "band 1")]


def test_a_region_dragged_over_another_joins_it(drawn: Workbench) -> None:
    """Two overlapping bands are one band drawn twice, and the one it met names it."""
    drawn.add_region(4.0, 5.0)
    joined = drawn.add_region(4.8, 6.0)
    assert [(one.name, one.low, one.high) for one in drawn.regions] == [("band 1", 4.0, 6.0)]
    assert joined is not None and joined.name == "band 1"


def test_a_region_is_moved_renamed_and_taken_off_by_name(drawn: Workbench) -> None:
    """Every gesture on a region is by name, and each is undone like any other."""
    drawn.add_region(4.0, 4.5)
    drawn.move_region("band 1", 4.2, 4.7)
    drawn.rename_region("band 1", "low side")
    assert [(one.name, one.low, one.high) for one in drawn.regions] == [("low side", 4.2, 4.7)]
    drawn.remove_region("low side")
    assert drawn.regions == ()
    drawn.undo()
    assert [one.name for one in drawn.regions] == ["low side"]


def test_a_region_that_is_not_marked_cannot_be_moved(drawn: Workbench) -> None:
    """A refusal names the regions that are marked, because that is what a reader wants next."""
    drawn.add_region(4.0, 4.5)
    drawn.move_region("band 9", 0.0, 1.0)
    assert "no region called 'band 9' is marked" in drawn.messages[-1]
    assert drawn.regions == (drawn.regions[0],)


def test_regions_need_a_plot_and_a_tree() -> None:
    """Marking a region before anything is drawn is a sentence and not a mistake."""
    workbench = Workbench()
    assert workbench.add_region(1.0, 2.0) is None and workbench.messages[-1] == NO_FILE
    assert workbench.move_region("band 1", 1.0, 2.0) is None
    assert workbench.keep_regions("only") is None
    assert workbench.region_cut == "" and workbench.region_cut() == ""
    assert workbench.region_entries() == 0


def test_a_region_needs_an_expression(bench: Workbench) -> None:
    """A region belongs to a column, and a plot with no column has nothing to belong to."""
    assert bench.add_region(1.0, 2.0) is None and bench.messages[-1] == NO_EXPRESSION


def test_the_cut_a_region_stands_for_is_the_line_the_macro_reads(drawn: Workbench) -> None:
    """Character for character the note's, and it is the crop the plot's title carries.

    The same text is what a face shows beside the regions and what a caller asks for, so the
    note's ``region_cut()`` and the region line's value are one object and not two spellings.
    """
    drawn.add_region(4.0, 6.0)
    assert drawn.region_cut == "(4 <= m && m < 6)" and drawn.region_cut() == drawn.region_cut
    drawn.try_cut(drawn.region_cut)
    assert drawn.check().ok and drawn.check().passed > 0


def test_a_region_is_marked_from_a_clicked_peak(drawn: Workbench) -> None:
    """``Mark this peak as a region``: the window the same click fits a peak in, named ``peak``."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    marked = drawn.mark_peak(5.0)
    assert marked is not None and marked.name == "peak"
    assert marked.low < 5.0 < marked.high


def test_a_click_that_is_not_on_a_peak_marks_nothing(drawn: Workbench) -> None:
    """A plateau is not a peak, and a window round it would be a window of noise."""
    drawn.show("m", bins=20, low=0.0, high=20.0)
    assert drawn.mark_peak(12.0) is None
    assert "no peak stands there" in drawn.messages[-1]
    assert Workbench().mark_peak(1.0) is None


def test_keep_regions_keeps_the_three_cuts_the_line_offers(drawn: Workbench) -> None:
    """Only these, these cut out, and what lies between: each one cut, kept by its own name."""
    drawn.add_region(4.0, 4.5)
    drawn.add_region(5.5, 6.0)
    assert drawn.keep_regions("only") == "m regions"
    assert drawn.keep_regions("between") == "m between the regions"
    assert drawn.keep_regions("out") == "m outside the regions"
    kept = {one.name: one.expression for one in drawn.viewer.cuts}
    assert kept["m regions"] == "(4 <= m && m < 4.5) || (5.5 <= m && m < 6)"
    assert kept["m between the regions"] == "(4.5 <= m && m < 5.5)"
    assert kept["m outside the regions"].startswith("!(")


def test_keep_regions_says_what_it_cannot_do(drawn: Workbench) -> None:
    """Nothing marked, and a word that is not one of the three, are both sentences."""
    assert drawn.keep_regions("only") is None and drawn.messages[-1] == NO_REGION
    drawn.add_region(4.0, 4.5)
    assert drawn.keep_regions("nonsense") is None
    assert "is not one of the three things the region line offers" in drawn.messages[-1]
    assert drawn.keep_regions("between") is None
    assert "needs two of them" in drawn.messages[-1]


def test_regions_are_cleared_in_one_gesture_and_come_back_by_undo(drawn: Workbench) -> None:
    """Escape is a gesture like any other: the bands are state, so they are undone like one."""
    drawn.add_region(4.0, 4.5)
    drawn.add_region(5.5, 6.0)
    drawn.clear_regions()
    assert drawn.regions == ()
    drawn.undo()
    assert [one.name for one in drawn.regions] == ["band 1", "band 2"]


def test_a_region_belongs_to_its_expression_and_is_there_when_it_comes_back(
    drawn: Workbench,
) -> None:
    """Two side bands marked on ``m`` are still there after ``pt`` is drawn and undone."""
    drawn.add_region(4.0, 4.5)
    drawn.show("pt")
    assert drawn.regions == ()
    drawn.show("m")
    assert [one.name for one in drawn.regions] == ["band 1"]


def test_regions_are_saved_in_the_session_and_read_back(drawn: Workbench, tmp_path: Path) -> None:
    """A session is what a window did: a region marked yesterday is marked today."""
    drawn.add_region(4.0, 4.5)
    saved = drawn.save_session(tmp_path / "session.json")
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.show("m").bars
    assert [(one.name, one.low, one.high) for one in reopened.regions] == [("band 1", 4.0, 4.5)]


def test_the_region_count_is_the_entries_the_regions_hold(drawn: Workbench) -> None:
    """Counted on the live selection, so a cut narrows what the region line says it holds."""
    drawn.add_region(4.0, 6.0)
    inside = drawn.region_entries()
    drawn.try_cut("pt > 20")
    assert 0 < drawn.region_entries() < inside


def test_the_region_count_is_the_entries_the_cut_passes_and_costs_no_pass_over_the_tree(
    drawn: Workbench,
) -> None:
    """The count is exact, and asking again or moving an edge reads nothing.

    The note promises that the number beside the region line is the number of entries the cut
    passes - not the sum of the bars the picture happens to draw - and that it follows a dragged
    edge from values already read, because a drag is a stream of gestures. Both are checked here:
    the count is the tree's own answer for the cut, read a second way, and the reads are counted
    at the viewer's own verbs - ``values`` and ``chunk``, which are where a pass over the file
    would show. (This replaces the bar-summed count this test used to pin; the note now says
    exact. It once allowed one read for the values; the count is now answered from the column the
    picture itself was drawn from, so it is no read at all.)
    """
    drawn.add_region(4.0, 6.0)
    viewer, reads = drawn.viewer, []
    target = weakref.ref(viewer)
    reading, chunking = type(viewer).values, type(viewer).chunk

    def recorded(*a: object, **k: object) -> object:
        """The same read, counted: the viewer is held weakly, so counting does not cycle it."""
        reads.append(a)
        return reading(target(), *a, **k)

    def stepped(*a: object, **k: object) -> object:
        """The same chunk of a reading, counted: the verb the kept path reads the file with."""
        reads.append(a)
        return chunking(target(), *a, **k)

    viewer.values = recorded  # type: ignore[method-assign]
    viewer.chunk = stepped  # type: ignore[method-assign]
    counts = [drawn.region_entries() for _ in range(3)]
    drawn.move_region("band 1", 4.5, 6.5)
    moved = drawn.region_entries()
    assert counts == [counts[0]] * 3 and counts[0] > 0
    assert moved != counts[0] and reads == []
    # The same number by a different road: the whole column, read and tested in one mask.
    column = drawn.viewer.tree.arrays(["m"], 0, None)["m"]
    assert moved == int(np.count_nonzero((column >= 4.5) & (column < 6.5)))
    del viewer.values  # the counted verbs go back to the viewer's own, as a window would leave them
    del viewer.chunk


def test_a_region_count_can_be_read_for_regions_nobody_has_marked(drawn: Workbench) -> None:
    """The line under the pad reads a drag in flight, so the count comes before the marking.

    ``entries_in`` is the same exact count from the same kept values as ``region_entries`` - a
    set of regions that is merely intended counts exactly like a set that is kept - and it marks
    nothing: the drag is still one gesture when the button is let go.
    """
    drawn.add_region(4.0, 6.0)
    marked = drawn.region_entries()
    would = drawn.entries_in((MarkedRegion("band 9", 4.0, 6.0),))
    assert would == marked > 0
    assert drawn.entries_in(()) == 0  # nothing intended holds nothing
    assert [one.name for one in drawn.regions] == ["band 1"]  # and nothing was marked
    # An edge inside a bin: the count in flight is the cut's own and not the bars' sum.
    column = drawn.viewer.tree.arrays(["m"], 0, None)["m"]
    inside = drawn.entries_in((MarkedRegion("band 9", 4.03, 6.01),))
    assert inside == int(np.count_nonzero((column >= 4.03) & (column < 6.01)))


def test_a_drag_with_no_file_open_holds_nothing() -> None:
    assert Workbench().entries_in((MarkedRegion("band 1", 4.0, 6.0),)) == 0


# -- the function explorer ---------------------------------------------------------------------

def test_explore_offers_one_entry_per_function_cheapest_first(drawn: Workbench) -> None:
    """Every function of the table, the cheap ones first so the tiles arrive as they are made."""
    tried = drawn.explore()
    assert len(tried) == len(functions.FUNCTIONS) + 1
    assert [one.name for one in tried] == [
        "Constant", "Exponential", "Line", "Gaussian", "Landau", "Breit-Wigner", "Parabola",
        "Cubic", "Crystal Ball", "Spline",
    ]  # fmt: skip
    assert tried[-1].spline and already_fitted(tried[-1])
    assert drawn.steps() == [] and not drawn.macro("cuts").count("Fit(")


def already_fitted(tried: _fits.Attempt) -> bool:
    """Whether a tile is a fitted spline with a chi-square, an ndf and knots on its curve."""
    return bool(tried.ok and tried.curve is not None and tried.curve.knots is not None
                and tried.ndf >= 0)  # fmt: skip


def test_explore_fits_every_function_when_the_bins_and_the_background_allow_it(
    drawn: Workbench,
) -> None:
    """Nine tiles fitted, on a picture binned finely enough and a background of the right shape.

    The table offers nine, and on the demo's own hundred-bin picture two of them are refused: a
    bin 0.34 wide cannot resolve a peak 0.25 wide, and a line cannot describe a background that
    falls by a factor of e over thirty units. Both are the note's own refusals and both are told
    in words - so the tiles that *can* be trusted are asked for here, and each carries the
    numbers and the preview curve a tile is drawn from.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    tried = drawn.explore("an exponential")
    assert [one.name for one in tried if not one.ok] == []
    best = {one.name: one for one in tried}["Gaussian"]
    assert best.ok and best.prob > 0.0 and best.function is not None
    assert [one.name for one in best.parameters][:3] == ["p0", "p1", "p2"]
    assert best.entries == pytest.approx(3_000, rel=0.3)
    assert best.curve is not None and best.curve.preview
    assert best.curve.ranges == ()  # fitted over an axis and not over regions


def test_a_tile_that_cannot_be_trusted_says_why_and_shows_no_numbers(drawn: Workbench) -> None:
    """On the demo's own hundred bins a line under the peak cannot describe the background."""
    tried = {one.name: one for one in drawn.explore()}
    refused = tried["Gaussian"]
    assert not refused.ok and refused.reason in (
        _fits.ON_A_LIMIT, _fits.NARROW, _fits.NO_SETTLE
    )
    assert refused.parameters == () and refused.function is None and refused.chi2 == 0.0


def test_explore_needs_something_to_fit() -> None:
    """No file, no column: an explorer with nothing to look at says nothing rather than raising."""
    assert Workbench().explore() == ()


def test_a_formula_a_reader_typed_is_one_more_tile_of_its_own(drawn: Workbench) -> None:
    """The box under the tiles takes any formula of ``TF1``'s, and it is fitted like the rest.

    It comes after the table's own tiles because it is not the table's, and it is named by the
    text that was typed — so a reader who writes ``[0]*exp(-[1]*x)`` sees that text on a tile
    with a chi-square beside it, and the same formula goes to the macro unchanged.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    tried = drawn.explore(also="[0]*exp(-[1]*x)")
    assert len(tried) == len(functions.FUNCTIONS) + 2
    typed = tried[-1]
    assert typed.formula == "[0]*exp(-[1]*x)" and typed.name == typed.formula
    assert typed.ok and typed.ndf > 0 and typed.curve is not None
    assert [one.name for one in typed.parameters] == ["p0", "p1"]
    assert [one.formula for one in drawn.explore(also="   ")] == [
        one.formula for one in drawn.explore()
    ]


def test_explore_fits_inside_the_regions_when_there_are_some(drawn: Workbench) -> None:
    """With regions marked, every function is fitted to the bins inside them and no others."""
    drawn.add_region(4.0, 6.0)
    tried = {one.name: one for one in drawn.explore()}
    assert tried["Gaussian"].fitted is not None
    assert tried["Gaussian"].fitted.sum() < len(tried["Gaussian"].fitted)
    assert tried["Gaussian"].curve is not None
    assert tried["Gaussian"].curve.ranges == ((4.0, 6.0),)


def test_a_kept_fit_that_describes_its_bins_poorly_says_so(drawn: Workbench) -> None:
    """A ``chi2/ndf`` above three is written in the region colour beside the figures.

    The note's third bullet: a reader shown a ratio of eight is told what it means rather than
    left to judge a number, and the words travel with the figures so that a face paints them.
    """
    drawn.show("m", bins=400, low=0.0, high=20.0)
    kept = drawn.fit("Line")
    assert kept.kind == "fit" and kept.plot is not None
    assert float(dict(kept.rows)["chi2/ndf"]) > 3.0
    assert (_format.POOR, "") in kept.plot.notes
    assert _format.POOR not in [name for name, _ in drawn.fit(ON_A_BACKGROUND).plot.notes]


def test_a_kept_fit_is_drawn_measured_and_recorded(drawn: Workbench) -> None:
    """The curve, the pulls, the figures in the box and one step the macro replays."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    kept = drawn.fit(ON_A_BACKGROUND)
    assert kept.kind == "fit"
    curve = kept.plot.curves[0]
    assert curve.label == "gaus(0)+expo(3)" and not curve.preview
    assert kept.plot.pulls is not None and kept.plot.pulls.fitted is not None
    assert dict(kept.plot.stats)["chi2/ndf"] == dict(kept.rows)["chi2/ndf"]
    assert drawn.steps() == ["fit gaus(0)+expo(3) to m"]
    assert "expo" in drawn.macro("cuts")


def test_a_fit_over_regions_is_solid_inside_them_and_dashed_between(drawn: Workbench) -> None:
    """The curve's ranges are the regions, which is the fit's own account of where it is a fit."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.add_region(3.5, 4.5)
    drawn.add_region(5.5, 6.5)
    kept = drawn.fit("Exponential")
    assert kept.plot.curves[0].ranges == ((3.5, 4.5), (5.5, 6.5))
    assert [one for one in kept.plot.bands if one.style == "region"]


def test_two_regions_and_a_smooth_function_give_the_side_band_estimate(drawn: Workbench) -> None:
    """Observed, the background the fit predicts, and what is left, each with its error."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.add_region(3.5, 4.5)
    drawn.add_region(5.5, 6.5)
    kept = dict(drawn.fit("Exponential").rows)
    estimate = kept["Between 4.5 and 5.5"]
    assert estimate.startswith("observed ")
    assert "background " in estimate and "±" in estimate and "signal " in estimate


def test_a_peak_over_two_regions_gives_no_side_band_estimate(drawn: Workbench) -> None:
    """A peak fitted to the side bands predicts a peak between them, and that is not a signal."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.add_region(3.5, 4.5)
    drawn.add_region(5.5, 6.5)
    kept = dict(drawn.fit(ON_A_BACKGROUND).rows)
    assert not [one for one in kept if one.startswith("Between")]


def test_a_fit_that_cannot_be_trusted_is_a_sentence_and_no_numbers(drawn: Workbench) -> None:
    """A bare Gaussian over a falling background widens until its centre leaves the axis.

    This is the brief's own reproduction: a mean outside the range and a yield of minus twelve
    million, reported as if it were an answer. It is a refusal with its reason now, and the
    numbers appear nowhere - not in the table, not in the plot, not in the macro.
    """
    refused = drawn.fit("Gaussian")
    assert refused.kind == "none" and "does not fit" in refused.message
    assert refused.rows == () and refused.plot is None
    assert drawn.steps() == []
    assert "fit" not in drawn.macro("cuts")


def test_a_kept_fit_is_fitted_again_when_a_cut_is_typed(drawn: Workbench) -> None:
    """A fit is a fit to what is shown, so a cut that changes what is shown changes the fit."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    kept = dict(drawn.fit(ON_A_BACKGROUND).rows)
    drawn.try_cut("pt > 15")
    refitted = dict(drawn.study.summary) if drawn.study else {}
    assert refitted and refitted[_format.ENTRIES] != float(kept[_format.ENTRIES])
    assert drawn.steps() == ["fit gaus(0)+expo(3) to m"]


def test_a_clicked_peak_is_fitted_over_the_window_the_bins_describe(drawn: Workbench) -> None:
    """``A Gaussian peak here``: the peak's own width at half maximum, 2.6 either side."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    kept = drawn.fit_at(5.0, "Gaussian")
    assert kept.kind == "fit"
    assert dict(kept.summary)["p1"] == pytest.approx(5.0, abs=0.03)
    assert dict(kept.rows)[_format.row_name("Mean", 1, True)].startswith(
        f"{dict(kept.summary)['p1']:.6g} ± "
    )
    curve = kept.plot.curves[0]
    assert curve.x[0] > 3.0 and curve.x[-1] < 7.0


def test_a_clicked_peak_stands_on_a_background_unless_told_otherwise(drawn: Workbench) -> None:
    """A bare Gaussian in a window answers about the window's slope, not about the peak."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    kept = drawn.fit_at(5.0, "Gaussian")
    assert "pol1" in drawn.steps()[-1]
    assert dict(kept.summary)["p1"] == pytest.approx(5.0, abs=0.03)


def test_a_click_that_is_not_on_a_peak_fits_nothing(drawn: Workbench) -> None:
    """A refusal with its sentence, and nothing drawn: what a window of noise would not be."""
    drawn.show("m", bins=20, low=0.0, high=20.0)
    refused = drawn.fit_at(12.0, "Gaussian")
    assert refused.kind == "none" and "no peak stands there" in refused.message
    assert Workbench().fit_at(1.0) .kind == "none"


def test_keep_regions_needs_an_expression(bench: Workbench) -> None:
    """With a file open and nothing drawn there is no column for a region to be on."""
    assert bench.keep_regions("only") is None and bench.messages[-1] == NO_EXPRESSION


def test_a_kept_fit_that_a_cut_makes_untrustworthy_says_nothing(drawn: Workbench) -> None:
    """A cut typed character by character must not put a sentence in Messages per keystroke."""
    drawn.show("m", bins=400, low=0.0, high=20.0)
    drawn.fit(ON_A_BACKGROUND)
    drawn.try_cut("abs(m - 5) > 100")
    assert drawn.study is not None and drawn.study.kind == "none"
    assert drawn.plot_data.curves == () and drawn.plot_data.pulls is None


def test_a_study_with_nothing_drawn_has_no_plot_to_read(bench: Workbench) -> None:
    """The guard every study goes through: no column drawn, no study to make of it."""
    with pytest.raises(UnsupportedFeatureError, match=NO_EXPRESSION):
        bench._needs_plot()


# -- the spline tile ---------------------------------------------------------------------------

def _fitted_bins(workbench: Workbench) -> int:
    """How many bins a spline is fitted to here: one knot each is as many as there are."""
    return workbench.spline_knot_limits[1]


def _spline_tile(workbench: Workbench, stand: str = functions.DEFAULT_STAND) -> _fits.Attempt:
    """The spline tile as ``explore()`` offers it, so that a test reads a tile and not a guess."""
    return next(one for one in workbench.explore(stand) if one.name == functions.SPLINE.plain)


def test_the_tile_is_root_s_own_spline_and_it_stands_for_the_whole_distribution(
    drawn: Workbench,
) -> None:
    """``Spline`` is the tenth tile, fitted with ``TSpline3``, and what a peak stands on is not
    its business: a spline describes the distribution itself and not a peak on something."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    plain = _spline_tile(drawn)
    on_a_line = _spline_tile(drawn, "a line")
    assert plain.formula == on_a_line.formula == "TSpline3"
    assert (plain.chi2, plain.ndf) == (on_a_line.chi2, on_a_line.ndf)
    assert plain.ok and plain.curve is not None and plain.curve.knots is not None
    xs, heights = plain.curve.knots
    assert len(xs) == len(heights) == drawn.spline_knots > 2
    assert plain.curve.preview and plain.curve.label == "TSpline3"


def test_the_starting_knot_count_is_the_smallest_whose_fit_describes_the_bins(
    drawn: Workbench,
) -> None:
    """The fewest knots that describe the bins: the first count whose chi-square probability is
    above one per cent, and never more than a knot per fitted bin.

    Checked against the fits themselves, count by count, so a test that fails says the search
    went wrong and not the arithmetic: every count below the one the workbench starts at has a
    probability of one per cent or less.
    """
    drawn.show("m", bins=120, low=0.0, high=20.0)
    edges, values, occupied = drawn._fit_bars()
    count = drawn.spline_knots
    assert drawn.spline_knot_limits == (3, _fitted_bins(drawn))
    assert 3 <= count <= _fitted_bins(drawn)
    here = _spline_tile(drawn)
    assert here.ndf == _fitted_bins(drawn) - count
    assert here.prob > _splines.PROBABILITY
    for fewer in range(3, count):
        shaped = _splines.attempt("m", edges, values, (0.0, 20.0), None, fewer,
                                  _splines.CUBIC, occupied)  # fmt: skip
        assert shaped.prob <= _splines.PROBABILITY


def test_moving_the_slider_refits_the_kept_spline_and_tells_the_panels(drawn: Workbench) -> None:
    """A count the reader chose is fitted at once, and both panels are told to draw it again."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    fitted = _fitted_bins(drawn)
    kept = drawn.fit("Spline")
    assert dict(kept.rows)["ndf"] == str(fitted - drawn.spline_knots)
    heard = _topics(drawn)
    drawn.set_spline_knots(7)
    assert drawn.spline_knots == 7 and heard == ["plot", "study"]
    assert drawn.study is not None and dict(drawn.study.rows)["ndf"] == str(fitted - 7)
    assert drawn.steps() == ["fit a cubic spline of 7 knots to m"]


def test_the_number_found_from_the_data_comes_back_when_the_reader_unsets_it(
    drawn: Workbench,
) -> None:
    """``set_spline_knots(None)`` is the slider's own "from the data again"."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    found = drawn.spline_knots
    drawn.set_spline_knots(5)
    assert drawn.spline_knots == 5
    drawn.set_spline_knots(None)
    assert drawn.spline_knots == found


def test_a_knot_on_every_bin_goes_through_the_points_and_says_so(drawn: Workbench) -> None:
    """A knot per fitted bin is the spreadsheet's line: ndf 0, and no ratio to quote."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    fitted = _fitted_bins(drawn)
    drawn.set_spline_knots(fitted)
    kept = drawn.fit("Spline")
    rows = dict(kept.rows)
    assert rows["ndf"] == "0" and "chi2/ndf" not in rows and _format.THROUGH in rows
    assert kept.plot is not None
    assert ("Knots", str(fitted)) in kept.plot.stats
    assert _format.THROUGH in dict(kept.plot.stats)
    assert drawn.macro("cuts").count("TSpline3 spline0(") == 1


def test_a_spline_kept_over_the_axis_carries_its_figures_and_a_row_per_knot(
    drawn: Workbench,
) -> None:
    """The card: chi-square, ndf, probability, and every knot with where it stands and its error."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    kept = drawn.fit("Spline")
    names = [name for name, _ in kept.rows]
    assert names[:4] == ["chi2", "ndf", "chi2/ndf", "prob"]
    knots = [one for one in kept.rows if one[0].startswith("knot at ")]
    assert len(knots) == drawn.spline_knots
    assert all("±" in one[1] for one in knots)


def test_a_kept_spline_is_drawn_with_its_knots_over_the_bins_it_was_fitted_to(
    drawn: Workbench,
) -> None:
    """The curve is solid, its knots are on it as ROOT's ``P`` marks them, and the pulls follow."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    kept = drawn.fit("Spline")
    assert kept.plot is not None and kept.plot.pulls is not None
    assert kept.plot.pulls.fitted is not None
    assert int(kept.plot.pulls.fitted.sum()) == _fitted_bins(drawn)
    assert kept.plot.curves[0].knots is not None and not kept.plot.curves[0].preview
    assert ("Knots", str(drawn.spline_knots)) in kept.plot.stats


def test_a_kept_spline_is_drawn_between_its_own_knots_and_so_are_its_pulls(
    drawn: Workbench,
) -> None:
    """The kept curve and the pull strip both stop at the outermost knot, and go no further.

    The axis runs from nought to twenty and the knots stand on the bins, so the two ends of the
    picture's range are exactly where a spline stops being a fit: a cubic carried on past the last
    knot leaves the pad, and - drawn as pulls - would set the strip's scale to its own excursion
    and make every pull that is a pull look like nought.
    """
    drawn.show("m", bins=120, low=0.0, high=20.0)
    kept = drawn.fit("Spline")
    assert kept.plot is not None and kept.plot.pulls is not None
    curve = kept.plot.curves[0]
    assert curve.knots is not None
    xs, _heights = curve.knots
    assert (curve.x[0], curve.x[-1]) == (xs[0], xs[-1])
    assert xs[0] > 0.0 and xs[-1] < 20.0  # the axis is wider than the knots either side
    pulls = kept.plot.pulls
    assert (pulls.x[0], pulls.x[-1]) == (xs[0], xs[-1])
    assert len(pulls.x) == len(pulls.value) == len(pulls.fitted)


def test_a_spline_over_two_regions_keeps_its_knots_in_them_and_predicts_the_gap(
    drawn: Workbench,
) -> None:
    """Knots stand only inside the regions, and the gap gets the side-band estimate.

    A knot in the gap would be a knot fitted to no bin at all, so the gap is left to the spline's
    own interpolation - and what the curve says is in it is the background, with an error made of
    the covariance of the knot heights, which is the fit's own answer and not a guess at one.
    """
    drawn.show("m", bins=120, low=0.0, high=20.0)
    drawn.add_region(3.5, 4.5)
    drawn.add_region(5.5, 6.5)
    kept = drawn.fit("Spline")
    assert kept.plot is not None and kept.plot.curves[0].knots is not None
    curve = kept.plot.curves[0]
    xs = curve.knots[0]
    assert ((xs >= 3.5) & (xs <= 4.5)).any() and ((xs >= 5.5) & (xs <= 6.5)).any()
    assert not [one for one in xs if 4.5 < one < 5.5]
    assert curve.ranges == ((3.5, 4.5), (5.5, 6.5))
    assert (curve.x[0], curve.x[-1]) == (xs[0], xs[-1])  # drawn between the knots and no further
    assert ((curve.x > 4.5) & (curve.x < 5.5)).any()  # and across the gap, where it is a prediction
    estimate = dict(kept.rows)["Between 4.5 and 5.5"]
    assert estimate.startswith("observed ") and "background " in estimate
    background, error = _estimate_numbers(estimate)
    assert background > 0.0 and error > 0.0


def _estimate_numbers(estimate: str) -> tuple[float, float]:
    """The background and its error, read back out of a side-band estimate's sentence."""
    background = estimate.split("background ")[1].split("±")[0]
    error = estimate.split("±")[1].split("·")[0]
    return (float(background.strip().replace(",", "")), float(error.strip().replace(",", "")))


def test_a_spline_of_fewer_than_three_bins_is_a_sentence_and_no_numbers(drawn: Workbench) -> None:
    """Three knots need three bins; one bin inside a region is a sentence, not a curve."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    drawn.add_region(4.99, 5.01)  # narrower than a bin, so it holds one bin at most
    refused = drawn.fit("Spline")
    assert refused.kind == "none" and "does not fit" in refused.message
    assert "three knots" in refused.message
    assert refused.rows == () and refused.plot is None and drawn.steps() == []


def test_a_quintic_is_root_s_tspline5_and_a_count_the_bins_cannot_hold_is_a_sentence(
    drawn: Workbench,
) -> None:
    """The order is a switch on the tile, and the slider's ends are the fitted bins and three."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    kept = drawn.fit("Spline")
    assert kept.kind == "fit" and "TSpline3" in drawn.macro("cuts")
    heard = _topics(drawn)
    drawn.set_spline_kind("quintic")
    count = drawn.spline_knots
    assert heard == ["plot", "study"] and "TSpline5" in drawn.macro("cuts")
    assert drawn.steps() == [f"fit a quintic spline of {count} knots to m"]
    assert "TSpline3 spline0(" not in drawn.macro("cuts")
    for refused, sentence in (
        (drawn.spline_knot_limits[1] + 1, "between 3 and "),
        (2, "between 3 and "),
        ("seven", "whole number"),
    ):
        drawn.set_spline_knots(refused)
        assert drawn.spline_knots == count and sentence in drawn.messages[-1]
    drawn.set_spline_kind("biquadratic")
    assert drawn.spline_knots == count and "cubic or quintic" in drawn.messages[-1]


def test_a_spline_has_three_knots_and_no_more_until_something_is_drawn(bench: Workbench) -> None:
    """A slider on a picture that is not drawn has nothing to be a number of: three, and three."""
    assert bench.spline_knots == _splines.LEAST == 3
    assert bench.spline_knot_limits == (3, 3)
    assert bench.spline_kind == "cubic"


def test_a_session_that_kept_a_spline_reopens_with_its_count_and_its_order(
    drawn: Workbench, tmp_path: Path
) -> None:
    """The count and the order are the reader's answer about this data, so they are kept."""
    drawn.show("m", bins=120, low=0.0, high=20.0)
    drawn.set_spline_knots(9)
    drawn.set_spline_kind("quintic")
    drawn.fit("Spline")
    saved = tmp_path / "spline.json"
    assert drawn.save_session(saved) is not None
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.spline_knots == 9
    assert reopened.spline_kind == "quintic"
