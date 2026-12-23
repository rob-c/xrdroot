"""A counted loop writing one tree a turn at a time, written as a fill of every turn at once.

Ten million turns of ``tree->Fill()`` and the same seven increments are what a micro
benchmark of the bulk read APIs writes, and a turn of Python is a microsecond: the file is
minutes of a 300 s test whatever the writer does with an entry. The values of a turn are
arithmetic on the turn rather than anything read off an address, so each branch's values are
worked out as one array - run to run between the conditional resets, in the turns' own order,
in the branch's own type - and the tree is filled from them. Anything the arrays could not
keep the same as the loop is written as the loop it was.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.treefill import TreeWritePlan, _stepped, _toggled, fill_tree_counted
from xrdroot.pyroot.trees.store import Store

WRITING = """TFile f("%s", "RECREATE");
   TTree t("t", "t");
   float r = 2.0; double d = 3.0; bool b = true; short s = 4;
   int i = 5; Long64_t ll = 6; char c = 7;
   int fixed = 9;
   t.Branch("r", &r, 32000, 1);
   t.Branch("d", &d, 32000, 1);
   t.Branch("b", &b, 32000, 1);
   t.Branch("s", &s, 32000, 1);
   t.Branch("i", &i, 32000, 1);
   t.Branch("ll", &ll, 32000, 1);
   t.Branch("c", &c, 32000, 1);
   t.Branch("fixed", &fixed, 32000, 1);
"""


def program(body: str, name: str, turns: int = 1000) -> str:
    """The C++ of a program writing ``name`` in the loop ``body``, one entry a turn."""
    return (f'int t() {{\n{WRITING % name}for (int ev = 0; ev < {turns}; ev++) {{ {body} }}\n'
            'f.Write();\nreturn i; }\n')


def written(body: str, name: str, turns: int = 1000) -> str:
    """The Python that program is translated into."""
    return translate(program(body, name, turns), "t.C")


FULL = "t.Fill(); r++; d++; b = !b; s++; i++; ll++; c++;"


def test_a_counted_loop_filling_one_tree_is_one_fill_of_every_turn() -> None:
    text = written(FULL, "one.root")
    assert "bulk_2 = fill_tree_counted(t, count_1, range(0, 1000)" in text
    assert "(r, None, None, 'add', 1)" in text and "(b, None, None, 'not', None)" in text
    #: The loop as written is still there, behind the test, and is what runs when the tree
    #: or a branch is not one a fill of arrays can write.
    assert "if bulk_2 is None:" in text and "t.Fill()" in text
    assert "r.value = bulk_2[0]" in text
    compile(text, "t.C", "exec")


def test_a_conditional_reset_is_a_mask_of_the_turns_it_holds_at() -> None:
    text = written("t.Fill(); if (ev && (ev % 100) == 0) { r = 1.0; } r++;", "masked.root")
    assert "lambda ev: masked_and(ev, ((ev % 100) == 0)), 1.0, 'add', 1)" in text


def test_the_counter_is_left_at_the_turn_the_loop_left_it_at() -> None:
    text = written(FULL, "counter.root")
    assert "if count_1: ev = range(0, 1000)[count_1 - 1]" in text


@pytest.mark.parametrize(
    "body",
    [
        # a Fill that takes a value
        "t.Fill(7); r++;",
        # the Fill is not the first statement, so the value filled is not the turn's start
        "r++; t.Fill();",
        # two fills a turn
        "t.Fill(); t.Fill(); r++;",
        # nothing but the fill: no branch of the tree is a value of the turn
        "t.Fill();",
        # a reset whose condition names a branch the loop updates
        "t.Fill(); if (i > 3) { r = 1.0; } r++; i++;",
        # two resets of one branch
        "t.Fill(); if (ev > 3) { r = 1.0; } if (ev > 5) { r = 2.0; } r++;",
        # two steps of one branch
        "t.Fill(); r++; r++;",
        # a step by something that is not a number
        "t.Fill(); i += i;",
        # a reset to something that is not a number
        "t.Fill(); if (ev > 3) { i = i; } i++;",
        # an `if` with an `else`, which is two branches of the loop and not one mask
        "t.Fill(); if (ev > 3) { i = 1; } else { i = 2; }",
        # a draw, which is the ntuple's shape and not this one
        "t.Fill(); r = gRandom->Rndm();",
        # a statement that is not an update of a branch
        "t.Fill(); int k = 3;",
        # a branch stepped through a member of something
        "t.Fill(); holder.r++;",
    ],
)
def test_a_loop_this_cannot_write_as_arrays_runs_as_the_loop_it_is(body: str) -> None:
    assert "fill_tree_counted" not in written(body, "other.root")


LEAVES = ("r", "d", "b", "s", "i", "ll", "c")


def columns(name: str, body: str = FULL, turns: int = 1000) -> dict[str, list[object]]:
    """Every branch of the tree a program writing ``name`` leaves, one list an entry."""
    run_source(program(body, name, turns), "t.C")
    tree = ROOT.TFile.Open(name).Get("t")
    reader = ROOT.TTreeReader(tree)
    values = {leaf: ROOT.TTreeReaderValue(reader, leaf) for leaf in LEAVES}
    read: dict[str, list[object]] = {leaf: [] for leaf in LEAVES}
    while reader.Next():
        for leaf, value in values.items():
            read[leaf].append(value.value)
    return read


def test_the_entries_a_fused_loop_writes_are_the_entries_its_turns_would(
    tmp_path: pytest.TempPathFactory,
) -> None:
    fused = columns(str(tmp_path / "fused.root"))
    #: The same loop with a statement the arrays cannot take, so it runs a turn at a time.
    turns = columns(str(tmp_path / "turns.root"), FULL + " r = r + 0;")
    assert len(fused["r"]) == len(turns["r"]) == 1000
    assert fused == turns
    #: A `char` wraps as C's does and a `bool` toggles once a turn, which the last entry says.
    assert (fused["s"][-1], fused["c"][-1], fused["b"][-1]) == (4 + 999, 7 + 999 - 1024, False)


def test_a_float_branch_is_added_up_in_its_own_precision() -> None:
    #: Ten turns of 0.1: one add at a time in float32 is not the exact sum rounded once, so
    #: an accumulate that promoted to float64 would leave another last bit here.
    delta = np.full(10, np.float32(0.1), dtype=np.float32)
    filled, last = _stepped(delta, np.float32(0), None, None, np.dtype("float32"))
    one_at_a_time = np.empty(10, dtype=np.float32)
    value = np.float32(0)
    for turn in range(10):
        one_at_a_time[turn] = value
        value = np.float32(value + np.float32(0.1))
    assert np.array_equal(filled, one_at_a_time)
    assert last == value


def test_a_reset_restarts_the_running_value_and_stays_inside_the_branch_type() -> None:
    delta = np.ones(5, dtype=np.int16)
    resets = np.array([False, False, True, False, False])
    filled, last = _stepped(delta, np.int16(2), resets, 10, np.dtype("int16"))
    #: turn 2 fills 4; then the reset puts it at 10 and the turn's own add makes 11.
    assert filled.tolist() == [2, 3, 4, 11, 12]
    assert last == 13


def test_a_branch_that_toggles_fills_the_start_with_the_parity_of_the_turns() -> None:
    filled, last = _toggled(np.arange(5), True, np.dtype("bool"))
    assert filled.tolist() == [True, False, True, False, True]
    assert not last


def test_the_bulk_fill_refuses_a_column_that_is_not_a_number_of_the_tree() -> None:
    store = Store()
    assert store.fill_bulk({"nope": [1, 2]}) is None
    assert store.fill_bulk({}) is None


def test_the_bulk_fill_of_no_turns_answers_nothing() -> None:
    name = "empty.root"
    run_source(program("t.Fill(); i++;", name, 0).replace("f.Write();", ""), "t.C")
    tree = ROOT.TFile.Open(name).Get("t")
    assert fill_tree_counted(tree, 0, range(0), ()) is None


def test_a_fill_loop_of_a_tree_of_objects_keeps_the_loop_it_is() -> None:
    #: A branch of an object is read off an address no array holds: the plan refuses it.
    text = (
        'struct P { int v; };\n'
        'int t() { TFile f("obj.root", "RECREATE"); TTree t("t", "t"); P p{1};'
        ' t.Branch("p", &p); for (int ev = 0; ev < 10; ev++) { t.Fill(); p.v++; } return p.v; }\n'
    )
    assert "fill_tree_counted" not in translate(text, "t.C")


def test_a_plan_says_what_a_loop_does_to_one_branch() -> None:
    plan = TreeWritePlan(ROOT.TH1F("h", "", 1, 0, 1), None, None, "add", 1)
    assert plan.step == "add" and plan.reset is None
