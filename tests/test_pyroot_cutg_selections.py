"""A ``TCutG``'s name in a ``TTree`` selection, and ``GetMinimum`` with ``GetMaximum``.

ROOT keeps a graphical cut by name among ``gROOT``'s specials, and a selection
may write that name: ``TTree::Draw("pt:m", "cutg1")`` fills only the entries
inside the polygon, ``"!cutg1"`` the rest of them, and ``"cutg1 && m > 25"`` the
part of it above a threshold. The counts here are ROOT 6.40.04's own, committed
in ``tests/data/cutg-selection-6.40.json`` for the cuts that file describes:
both engines read ``tests/data/cutg-selection-6.40.root``, so what is compared
is the polygon and the reading of it, and never a random number generator.
"""

from __future__ import annotations

import json
import pathlib
import time
from collections.abc import Iterator
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.formula import compile_formula
from xrdroot.limits import DBL_MAX
from xrdroot.pyroot.stl import std
from xrdroot.pyroot.trees.cuts import WITHOUT_VARIABLES, cut_function, selection_aliases

DATA = pathlib.Path(__file__).parent / "data"
REFERENCE = json.loads((DATA / "cutg-selection-6.40.json").read_text())
SELECTIONS = sorted(REFERENCE["counts"])

#: A square inside the tree's plane whose sides fall between its values, so no entry of it
#: lies on an edge - which a plain formula counts the same way, edge rules and all.
BOX = [(2.25, 1.625), (7.75, 1.625), (7.75, 3.375), (2.25, 3.375), (2.25, 1.625)]
BOXED = "m > 2.25 && m < 7.75 && pt > 1.625 && pt < 3.375"
#: The whole plane, as a cut that would keep every entry if it were the one read.
EVERYTHING = [(-1e9, -1e9), (1e9, -1e9), (1e9, 1e9), (-1e9, 1e9), (-1e9, -1e9)]
#: An eight-cornered star, for the cost of asking one polygon of a batch of points.
STAR = [(0.0, 9.0), (3.0, 3.0), (9.0, 2.0), (4.0, -2.0), (5.0, -9.0)]
STAR += [(-5.0, -9.0), (-4.0, -2.0), (-9.0, 2.0), (0.0, 9.0)]


@pytest.fixture(autouse=True)
def _no_cuts_from_another_test() -> Iterator[None]:
    """A cut is kept by ``gROOT``, which every test shares: leave none behind either way."""
    specials = ROOT.gROOT.GetListOfSpecials()
    del specials[:]
    yield
    del specials[:]


def polygon(name: str, points: list[tuple[float, float]], varx: str, vary: str) -> Any:
    """A cut as a macro makes one: named, a point at a time, its two variables named."""
    cut = ROOT.TCutG(name, len(points))
    for at, (x, y) in enumerate(points):
        cut.SetPoint(at, x, y)
    cut.SetVarX(varx)
    cut.SetVarY(vary)
    return cut


@pytest.fixture
def cuts() -> dict[str, Any]:
    """The cuts the reference counts were printed from, made again from that file."""
    return {
        name: polygon(name, declared["points"], declared["varx"], declared["vary"])
        for name, declared in REFERENCE["cuts"].items()
    }


@pytest.fixture
def tree(cuts: dict[str, Any]) -> Iterator[Any]:
    """The tree both engines read, with those cuts in the session beside it.

    The aliases the reference names are ROOT's ``SetAlias`` on the tree, which a cut's
    ``VarX`` may be written in: the reference file carries them because the counts were
    printed with them set.
    """
    opened = ROOT.TFile.Open(str(DATA / "cutg-selection-6.40.root"))
    held = opened.Get("cuts")
    for name, expression in REFERENCE["aliases"].items():
        held.SetAlias(name, expression)
    yield held
    opened.Close()


def test_a_cut_written_in_an_alias_of_the_tree_reads_the_alias_as_root_does(tree: Any) -> None:
    """ROOT expands a ``SetAlias`` name inside a cut's variable, as it does anywhere else."""
    wanted = REFERENCE["counts"]["expralias"]["entries"]
    points = REFERENCE["cuts"]["expralias"]["points"]
    spelled = polygon("spelled", points, "2*m", "pt")
    found = (tree.GetEntries("expralias"), tree.GetEntries("spelled"))
    expect(found, (wanted, wanted))
    assert spelled.GetVarX() == "2*m"
    assert wanted != REFERENCE["counts"]["cutg1"]["entries"]  # a shifted region


@pytest.mark.parametrize("selection", SELECTIONS)
def test_a_cut_s_name_selects_the_entries_root_selects(tree: Any, selection: str) -> None:
    """Every selection of the reference: drawn, and counted, as ROOT counted it."""
    wanted = REFERENCE["counts"][selection]
    expect((tree.GetEntries(), 4000), (tree.Draw("pt:m", selection, "goff"), wanted["draw"]))
    assert tree.GetEntries(selection) == wanted["entries"]


def test_a_cut_with_one_variable_is_the_band_of_its_own_extent(tree: Any) -> None:
    """ROOT's 1-D cut: with only ``VarX`` set it is the polygon's x extent, and no y at all."""
    band = REFERENCE["counts"]["halfcut"]["entries"]
    expect((tree.GetEntries("halfcut"), band), (tree.GetEntries("m >= 10 && m <= 60"), band))


def test_a_cut_with_no_variables_is_refused_naming_the_cut_and_root_s_own_report(
    tree: Any,
) -> None:
    """ROOT reports a cut it cannot read and its formula compiles to nothing; this says so."""
    polygon("plaincut", BOX, "", "")
    assert tree.GetEntries() == 4000  # a cut no selection names spoils no other selection
    with pytest.raises(UnsupportedFeatureError) as refused:
        tree.Draw("pt:m", "plaincut", "goff")
    said = str(refused.value)
    expect((said.startswith("'plaincut' has no SetVarX"), True),
           ("Found a TCutG without leaf information" in said, True))  # fmt: skip


def test_a_cut_with_var_y_alone_is_refused_as_root_refuses_a_cut_without_leaf_information(
    tree: Any,
) -> None:
    """ROOT reads a cut by ``VarX``: with only ``VarY`` set it is a cut without leaf
    information too, and answers the whole tree for a selection it could not compile."""
    polygon("yonly", BOX, "", "pt")
    with pytest.raises(UnsupportedFeatureError) as refused:
        tree.GetEntries("yonly")
    said = str(refused.value)
    expect((said.startswith("'yonly' has no SetVarX"), True),
           ("Found a TCutG without leaf information" in said, True))  # fmt: skip


def test_a_refusal_names_every_cut_of_the_session_that_has_no_var_x(tree: Any) -> None:
    """A selection naming one such cut is refused, and the sentence says which cuts are."""
    polygon("first", BOX, "", "")
    polygon("second", BOX, "", "pt")
    with pytest.raises(UnsupportedFeatureError) as refused:
        tree.GetEntries("first")
    assert str(refused.value).startswith("'first' and 'second' have no SetVarX")


def test_a_cut_given_its_variables_after_the_formula_was_built_leaves_the_refusal_unnamed(
    tree: Any,
) -> None:
    """The formula holds the refusal the name stood for when it was compiled, so the cut that
    has since been given its variables is no longer one the sentence can point at."""
    polygon("gone", BOX, "", "")
    formula = ROOT.TTreeFormula("f", "gone", tree)
    polygon("gone", BOX, "m", "pt")
    tree.GetEntry(0)
    with pytest.raises(UnsupportedFeatureError, match=r"^a graphical cut has no SetVarX"):
        formula.EvalInstance(0)


def test_a_cut_replaced_by_a_new_one_of_its_name_is_read_as_the_new_polygon(tree: Any) -> None:
    """The name is bound to the polygon the cut holds now, not to the one it held before."""
    before = tree.GetEntries("cutg1")
    polygon("cutg1", BOX, "m", "pt")
    expect((before, REFERENCE["counts"]["cutg1"]["entries"]),
           (tree.GetEntries("cutg1"), tree.GetEntries(BOXED)))  # fmt: skip


def test_a_cut_read_off_a_collection_is_the_polygon_its_two_elements_name(tree: Any) -> None:
    """``SetVarX("vs[0]")`` reads an array's first element per entry, as any name does."""
    inside = REFERENCE["counts"]["cutg1"]["entries"]
    expect((tree.GetEntries("arraycut"), inside), (tree.GetEntries("exprcut"), inside))


def test_a_cut_written_on_a_whole_array_keeps_the_elements_the_polygon_holds(
    tree: Any,
) -> None:
    """``SetVarX("vs")`` reads every element of the array, so ROOT keeps those elements
    rather than their entries: the draw has one row per kept element, and ``GetV1`` and
    ``GetV2`` are those rows, one value of each expression apiece."""
    held = REFERENCE["arrays"]
    assert tree.Draw("vs:m", held["cut"], "goff") == held["draw"]
    expect((tree.GetSelectedRows(), held["rows"]), (len(tree.GetV1()), held["rows"]),
           (len(tree.GetV2()), held["rows"]), (tree.GetEntries(held["cut"]), held["entries"]),
           (tree.CopyTree(held["cut"]).GetEntries(), held["copied"]))  # fmt: skip


def test_a_branch_of_the_tree_keeps_a_name_a_cut_was_given(tree: Any) -> None:
    """ROOT reads a leaf before it asks the specials, so the branch is what ``m`` means."""
    polygon("m", EVERYTHING, "pt", "pt")
    expect((tree.GetEntries("m"), tree.GetEntries("m != 0")), (tree.GetEntries("m != 0"), 3980))


def test_an_alias_of_the_tree_s_keeps_a_name_a_cut_was_given(tree: Any) -> None:
    """``SetAlias`` is ROOT's own name for an expression, and it is read before the specials."""
    tree.SetAlias("cutg1", "m > 90")
    expect((tree.GetEntries("cutg1"), 380), (tree.GetEntries("m > 90"), 380))


def test_a_cut_of_no_points_holds_nothing_as_root_s_crossing_count_finds(tree: Any) -> None:
    """A polygon with no corner has no side for a ray to cross, which selects nothing."""
    polygon("empty", [], "m", "pt")
    expect((tree.Draw("pt:m", "empty", "goff"), 0), (tree.GetEntries("empty"), 0))


def test_a_scan_a_copy_and_an_entry_list_keep_the_entries_the_cut_keeps(
    tree: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every other way a selection reads a tree reads the cut as ``Draw`` does."""
    kept = REFERENCE["counts"]["cutg1"]["entries"]
    assert tree.Scan("m", "cutg1", "colsize=8") == REFERENCE["scan_selected"]
    capsys.readouterr()
    listed = tree.Draw(">>kept", "cutg1", "entrylist")
    expect((tree.CopyTree("cutg1").GetEntries(), kept),
           (listed, REFERENCE["entrylist"]["drawn"]))  # fmt: skip


def test_a_tree_formula_reads_a_cut_s_name_for_one_entry_at_a_time(tree: Any) -> None:
    """A ``TTreeFormula`` is a formula of the cut too, and answers entry for entry."""
    tree.Draw("Entry$", "cutg1", "goff")
    kept = {int(entry) for entry in tree.GetV1()}
    formula = ROOT.TTreeFormula("f", "cutg1", tree)
    one_by_one = set()
    for entry in range(tree.GetEntries()):
        tree.GetEntry(entry)
        if formula.EvalInstance(0):
            one_by_one.add(entry)
    expect((len(kept), REFERENCE["counts"]["cutg1"]["entries"]), (one_by_one, kept))


def test_the_smallest_and_largest_value_of_a_leaf_are_the_trees_own(tree: Any) -> None:
    """``GetMinimum`` and ``GetMaximum`` read a leaf, every element of it, over every entry."""
    for name, wanted in REFERENCE["extremes"].items():
        assert [tree.GetMinimum(name), tree.GetMaximum(name)] == wanted


def test_the_extremes_follow_the_entry_list_the_tree_holds(tree: Any) -> None:
    """ROOT walks the entries its own entry list selects, and this walks the same ones."""
    tree.Draw(">>kept", "cutg1", "entrylist")
    tree.SetEntryList(ROOT.gDirectory.Get("kept"))
    held = REFERENCE["entrylist"]
    expect(([tree.GetMinimum("m"), tree.GetMaximum("m")], held["m"]),
           ([tree.GetMinimum("pt"), tree.GetMaximum("pt")], held["pt"]))  # fmt: skip


def test_a_name_that_is_no_leaf_answers_zero_as_roots_getleaf_does(tree: Any) -> None:
    """ROOT's ``GetLeaf`` finds nothing for an expression, and the extremes are then 0."""
    expect((tree.GetMinimum("m*2"), 0.0), (tree.GetMaximum("m*2"), 0.0),
           (tree.GetMinimum("nope"), 0.0), (tree.GetMaximum("nope"), 0.0))  # fmt: skip


def test_a_friend_s_leaf_is_an_extreme_of_the_tree_it_was_added_to() -> None:
    """ROOT's ``GetLeaf`` reads through the friends, so their leaves have extremes too."""
    main = ROOT.TTree("main", "")
    x = np.zeros(1, dtype=np.float64)
    main.Branch("x", x, "x/D")
    for value in (0.0, 1.0, 2.0):
        x[0] = value
        main.Fill()
    friend = ROOT.TTree("friend", "")
    y = np.zeros(1, dtype=np.float64)
    friend.Branch("y", y, "y/D")
    for value in (-1.0, 3.5, -7.25):
        y[0] = value
        friend.Fill()
    main.AddFriend(friend)
    expect((main.GetMinimum("y"), -7.25), (main.GetMaximum("y"), 3.5),
           (main.GetMinimum("x"), 0.0))  # fmt: skip


def test_a_tree_with_no_entries_answers_the_greatest_and_smallest_double() -> None:
    """With nothing read the running answer is where ROOT starts it, not zero."""
    x = np.zeros(1, dtype=np.float64)
    tree = ROOT.TTree("t", "")
    tree.Branch("x", x, "x/D")
    expect((tree.GetMinimum("x"), DBL_MAX), (tree.GetMaximum("x"), -DBL_MAX))


def test_a_leaf_of_text_has_no_extremes_and_says_how_to_get_some() -> None:
    """``GetMinimum`` reads a leaf as a number, and a string has no smallest one."""
    text = std.string()
    tree = ROOT.TTree("t", "")
    tree.Branch("s", text)
    text.assign("a")
    tree.Fill()
    for name in ("GetMinimum", "GetMaximum"):
        with pytest.raises(UnsupportedFeatureError, match="holds text"):
            getattr(tree, name)("s")


def _timed(formula: Any, line: np.ndarray[Any, Any]) -> float:
    """What one batch of a polygon test costs in CPU time."""
    start = time.process_time()
    formula.evaluate({"m": line, "pt": line})
    return time.process_time() - start


def test_ten_million_entries_through_a_polygon_are_selected_in_under_a_second() -> None:
    """The polygon is asked of the whole batch at once: no entry is visited by Python."""
    polygon("eight", STAR, "m", "pt")
    aliases = selection_aliases(None)
    assert aliases is not None
    formula = compile_formula("eight", {"m": 0, "pt": 0}, aliases=aliases)
    entries = 10_000_000
    line = np.linspace(-9.0, 9.0, entries)
    # the best of three, so that a machine busy with other builds is not what is timed
    spent = min(_timed(formula, line) for _ in range(3))
    kept = formula.evaluate({"m": line, "pt": line})
    # the middle of the line is the star's own centre and the end is outside its points
    expect((bool(kept[entries // 2]), True), (bool(kept[-1]), False),
           (0 < int(np.count_nonzero(kept)) < entries, True), (spent < 1.0, True))  # fmt: skip


def test_the_polygon_test_is_a_function_a_selection_may_call_by_name() -> None:
    """What a cut's name stands for is a function of the language, and these are its names."""
    assert cut_function(WITHOUT_VARIABLES) is not None
    expect((cut_function("TMath::Abs"), None), (cut_function("xrdroot_no_such_function"), None))


def test_only_a_cut_with_a_name_of_its_own_becomes_a_name_a_selection_may_write() -> None:
    """A cut of no name cannot be written, and one a tree already answers is left to the tree."""
    polygon("", BOX, "m", "pt")  # nameless: nothing a selection could spell
    expect((selection_aliases(None), None),)
    ROOT.gROOT.GetListOfSpecials().Add(ROOT.TNamed("other", "not a cut"))
    expect((selection_aliases(None), None),)
    polygon("named", BOX, "m", "pt")
    expect((selection_aliases(None, {"named": "1"}), {"named": "1"}),
           (sorted(selection_aliases(None) or {}), ["named"]))  # fmt: skip
