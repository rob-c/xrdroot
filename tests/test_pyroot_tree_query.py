"""``TTree::Query``: the entries selected, as rows of a result a program walks.

The expected fields are what ROOT 6.40 prints for the same trees and the same
expressions, taken from ``roottest/root/tree/query``'s own ``.ref`` files and from
``root -l -b -q``: nine characters of nine digits of a number, and a mantissa cut
before the exponent when it does not fit those nine.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import TNtuple, TTree


def _numbered(*values: float) -> TTree:
    """A tree of one ``x`` an entry, which carries a counted and a fixed array too."""
    x = np.zeros(1)
    tree = TTree("t", "query")
    tree.Branch("x", x, "x/D")
    for value in values:
        x[0] = value
        tree.Fill()
    return tree


def test_a_query_of_an_ntuple_prints_roots_own_fields() -> None:
    """``roottest/root/tree/query/execQuery.C``: ``ed->Query("pt:val:stat")->Next()`` and the
    three fields of that row, as ``execQuery.ref`` gives them."""
    ed = TNtuple("ed", "ed", "pt:val:stat")
    ed.Fill(1.0, 5.0, 4.0)
    result = ed.Query("pt:val:stat")
    row = result.Next()
    assert result.GetFieldCount() == 3 and result.GetRowCount() == 1
    assert [result.GetFieldName(at) for at in range(3)] == ["pt", "val", "stat"]
    assert [row.GetField(at) for at in range(3)] == ["        1", "        5", "        4"]
    assert row.GetFieldLength(0) == 9 and row.GetField(3) is None
    assert result.Next() is None  # the row after the last is no row, as ROOT's own loop has it


def test_a_query_of_a_branch_of_two_numbers_makes_a_row_for_each_element() -> None:
    """``roottest/root/tree/query/array.C``: ``Query("arr")`` over ``arr[2]/I`` is two rows,
    and a column of one value per entry is printed on both of them."""
    tree = TTree("T", "T")
    arr, k = np.zeros(2, dtype=np.int32), np.zeros(1, dtype=np.int32)
    tree.Branch("arr", arr, "arr[2]/I")
    tree.Branch("k", k, "k/I")
    arr[0], arr[1], k[0] = 1, 2, 7
    tree.Fill()
    result = tree.Query("k:arr")
    assert result.GetRowCount() == 2
    assert [result.Next().GetField(1) for _ in range(2)] == ["        1", "        2"]
    repeated = tree.Query("k:arr")
    assert [repeated.Next().GetField(0) for _ in range(2)] == ["        7", "        7"]


def test_a_query_prints_a_number_in_nine_characters_cutting_a_mantissa_too_long() -> None:
    """``TTreeFormula::PrintValue``'s ``decform`` is ``"9.9"``: nine characters, nine digits of
    the number in them, and a number needing an exponent loses the digits past the ninth."""
    big, long_enough = np.zeros(1, dtype=np.int64), np.zeros(1, dtype=np.int64)
    tree = TTree("big", "big")
    tree.Branch("l", big, "l/L")
    tree.Branch("n", long_enough, "n/L")
    for value in (1234567890123, 123456789, 4000000000):
        big[0], long_enough[0] = value, value
        tree.Fill()
    result = tree.Query("l")
    fields = [result.Next().GetField(0) for _ in range(3)]
    assert fields == ["1.234e+12", "123456789", "    4e+09"]
    small = _numbered(0.000123456789)
    assert small.Query("x").Next().GetField(0) == "0.000123456789"  # no exponent, no cutting


def test_a_query_prints_the_first_eight_leaves_and_all_of_them_for_a_star() -> None:
    """``TTreePlayer::Query``'s own default: ``ncols`` eight, capped at the tree's leaves, and
    every leaf when the expression is ``"*"``."""
    tree = TTree("wide", "wide")
    columns = [np.zeros(1) for _ in range(9)]
    for at, column in enumerate(columns):
        tree.Branch(f"x{at}", column, f"x{at}/D")
    tree.Fill()
    first = tree.Query()
    every = tree.Query("*")
    assert [first.GetFieldName(at) for at in range(first.GetFieldCount())] == [
        f"x{at}" for at in range(8)
    ]
    assert every.GetFieldCount() == 9 and every.GetFieldName(8) == "x8"


def test_a_query_names_a_computed_column_as_the_expression_that_made_it() -> None:
    """``Query("f+d:i")`` over ``f/F``, ``d/D`` and ``i/I`` is the two columns a program asked
    for, the computed one printed like any other field, as ROOT's own query prints them."""
    tree = TTree("computed", "computed")
    f, d, i = np.zeros(1, "f8"), np.zeros(1, "f8"), np.zeros(1, "i4")
    tree.Branch("f", f, "f/F")
    tree.Branch("d", d, "d/D")
    tree.Branch("i", i, "i/I")
    f[0], d[0], i[0] = 1.0, -2.5, 7
    tree.Fill()
    result = tree.Query("f+d:i")
    row = result.Next()
    assert [result.GetFieldName(at) for at in range(2)] == ["f+d", "i"]
    assert [row.GetField(at) for at in range(2)] == ["     -1.5", "        7"]


def test_a_query_keeps_the_entries_the_selection_and_the_limits_choose() -> None:
    tree = _numbered(1.0, 2.0, 3.0)
    selected = tree.Query("x", "x > 1")
    assert selected.GetRowCount() == 2
    assert selected.Next().GetField(0) == "        2"
    later = tree.Query("x", "", "", 1, 1)
    assert later.GetRowCount() == 1 and later.Next().GetField(0) == "        2"


def test_a_query_of_a_text_leaf_is_refused_with_the_read_that_shows_it() -> None:
    """A field is nine characters of a number; ROOT prints a text leaf whole, which this kit's
    ``TSQLRow`` cannot hold yet, so the query says so rather than print a character's code."""
    tree = TTree("text", "text")
    name = np.zeros(1, dtype=object)
    tree.Branch("name", name, "name/C")
    name[0] = "ab"
    tree.Fill()
    with pytest.raises(UnsupportedFeatureError, match="'name' holds text"):
        tree.Query("name")


def test_a_query_of_a_tree_of_no_leaves_is_a_result_of_no_columns() -> None:
    empty = TTree("empty", "nothing").Query()
    assert empty.GetFieldCount() == 0 and empty.Next() is None
