"""``TTree::Scan``: the table ROOT prints, character for character.

Every expected table here is what ROOT 6.40 prints for the same entries and
the same options, taken from ``root -l -b -q`` on this very file: the
eleven-star corner, ``* %8lld `` for the row, a column nine characters wide
- or as wide as ``colsize=`` or its own ``col=`` conversion makes it, a name
wider than its column cut off at the edge - numbers too wide for their
column trimmed before their exponent, and an ``Instance`` column whenever
any expression, the selection included, loops over a collection.
"""

from __future__ import annotations

import io
import pathlib
from types import SimpleNamespace

import numpy as np
import pytest

from xrdroot import chain, open_root
from xrdroot.formula.columns import WholeObjectColumn
from xrdroot.pyroot import TFile
from xrdroot.scan import Field, _printed, _results

DATA = pathlib.Path(__file__).parent / "data"

#: What ROOT 6.40's ``Scan("*")`` heads its table with for ``small-evnt-tree-fullsplit.root``:
#: ``evt`` member by member in the order its class holds them, no column of its own for the
#: ``P3`` inside it (nothing has a dictionary of the class, so no value of it can be asked), and
#: ``ArrayI16[10]`` short of the shape the reader lists that branch with.
ROOT_EVT = (
    "evt.Beg", "evt.I16", "evt.I32", "evt.I64", "evt.U16", "evt.U32",
    "evt.U64", "evt.F32", "evt.F64", "evt.Str", "evt.ArrayI16", "evt.ArrayI32",
    "evt.ArrayI64", "evt.ArrayU16", "evt.ArrayU32", "evt.ArrayU64", "evt.ArrayF32",
    "evt.ArrayF64", "evt.N", "evt.SliceI16", "evt.SliceI32", "evt.SliceI64",
    "evt.SliceU16", "evt.SliceU32", "evt.SliceU64", "evt.SliceF32", "evt.SliceF64",
    "evt.StdStr", "evt.StlVecI16", "evt.StlVecI32", "evt.StlVecI64", "evt.StlVecU16",
    "evt.StlVecU32", "evt.StlVecU64", "evt.StlVecF32", "evt.StlVecF64", "evt.StlVecStr",
    "evt.End",
)  # fmt: skip


@pytest.fixture
def flat():
    with open_root(str(DATA / "small-flat-tree.root")) as f:
        yield f["tree"]


def _table(text: str) -> str:
    return "\n".join(line.strip() for line in text.strip().splitlines()) + "\n"


def test_a_scan_of_numbers_and_strings_with_a_selection(flat):
    assert flat.scan("Int32:Float64:Str", "Int32 < 3") == _table("""
        ************************************************
        *    Row   *     Int32 *   Float64 *       Str *
        ************************************************
        *        0 *         0 *         0 *   evt-000 *
        *        1 *         1 *         1 *   evt-001 *
        *        2 *         2 *         2 *   evt-002 *
        ************************************************
        ==> 3 selected entries
    """)


def test_a_collection_prints_a_row_per_element_and_a_blank_for_none(flat):
    assert flat.scan("N:SliceFloat64", entries=4) == _table("""
        ***********************************************
        *    Row   * Instance *         N * SliceFloa *
        ***********************************************
        *        0 *        0 *         0 *           *
        *        1 *        0 *         1 *         1 *
        *        2 *        0 *         2 *         2 *
        *        2 *        1 *         2 *         2 *
        *        3 *        0 *         3 *         3 *
        *        3 *        1 *         3 *         3 *
        *        3 *        2 *         3 *         3 *
        ***********************************************
    """)


def test_numbers_too_wide_lose_digits_before_their_exponent_and_names_are_cut(flat):
    varexp = "Int32 * 123456789:Float64 / 7:SliceFloat64[3]:Sum$(SliceFloat64) + 0.5"
    assert flat.scan(varexp, "Int32 > 10", entries=14) == _table("""
        ************************************************************
        *    Row   * Int32 * 1 * Float64 / * SliceFloa * Sum$(Slic *
        ************************************************************
        *       11 * 1.358e+09 * 1.5714285 *           *      11.5 *
        *       12 * 1.481e+09 * 1.7142857 *           *      24.5 *
        *       13 * 1.604e+09 * 1.8571428 *           *      39.5 *
        ************************************************************
        ==> 3 selected entries
    """)


def test_a_selection_that_loops_takes_every_column_down_its_loop(flat):
    scanned = flat.scan("SliceFloat64:Iteration$:Int32", "SliceFloat64 > 0 && Iteration$ < 2",
                        entries=4)
    assert scanned == _table("""
        ***********************************************************
        *    Row   * Instance * SliceFloa * Iteration *     Int32 *
        ***********************************************************
        *        1 *        0 *         1 *         0 *         1 *
        *        2 *        0 *         2 *         0 *         2 *
        *        2 *        1 *         2 *         1 *         2 *
        *        3 *        0 *         3 *         0 *         3 *
        *        3 *        1 *         3 *         1 *         3 *
        ***********************************************************
        ==> 5 selected entries
    """)


def test_width_is_root_s_colsize_and_precision_its_precision(flat):
    assert flat.scan("Int32:Float64 / 3", "Int32 == 1", width=5) == _table("""
        ****************************
        *    Row   * Int32 * Float *
        ****************************
        *        1 *     1 * 0.333 *
        ****************************
        ==> 1 selected entry
    """)
    assert flat.scan("Float64 / 3", "Int32 == 1", precision=2) == _table("""
        ************************
        *    Row   * Float64 / *
        ************************
        *        1 *      0.33 *
        ************************
        ==> 1 selected entry
    """)


def test_a_column_takes_the_printf_conversion_its_col_entry_names(flat):
    """ROOT's ``col=::#x::c:``: ``Int64`` in hex, and a conversion is no size."""
    assert flat.scan("Int32:Float64:Int64:Int32:Str", "Int32 == 9",
                     conversions=["", "", "#x", "", "c"]) == _table("""
        ************************************************************************
        *    Row   *     Int32 *   Float64 *     Int64 *     Int32 *       Str *
        ************************************************************************
        *        9 *         9 *         9 *       0x9 *         9 *   evt-009 *
        ************************************************************************
        ==> 1 selected entry
    """)


def test_a_conversion_that_starts_with_a_number_fixes_the_column_and_its_digits(flat):
    """ROOT's ``col=::20.10`` names a third column, so the two here keep ROOT's nine."""
    assert flat.scan("Int32:Float64 / 3", "Int32 == 1", conversions=["", "", "20.10"]) == _table("""
        ************************************
        *    Row   *     Int32 * Float64 / *
        ************************************
        *        1 *         1 * 0.3333333 *
        ************************************
        ==> 1 selected entry
    """)


def test_a_number_is_printed_as_the_conversion_s_type_letter_names_it():
    """``PrintValue``'s conversions, each pinning the text it makes of a value."""
    assert [
        _printed(value, Field(9, conversion))
        for value, conversion in [
            (255, "#x"),
            (65, "c"),
            (-1, "d"),
            (-1, "u"),
            (70000, "hd"),
            (7, "5lld"),
            (0.5, "6.2f"),
            (1.23456789e20, "9.9"),
            (1234, ""),
            (3, "c"),
        ]
    ] == ["0xff", "A", "-1", "4294967295", "4464", "    7", "  0.50", "1.234e+20", "1234", "\x03"]
def test_an_empty_expression_is_the_first_eight_columns_and_a_star_is_all(flat):
    first = flat.scan("", entries=1).splitlines()
    assert first[1].split("*")[3:11] == [f" {name[:9]:>9} " for name in flat.readable()[:8]]
    assert len(first) == 3 + 10 + 1  # the array among them makes a row an element
    every = flat.scan(entries=1).splitlines()[1]
    assert all(name[:9] in every for name in flat.readable())


def test_a_scan_is_written_to_a_file_as_it_goes(flat):
    out = io.StringIO()
    text = flat.scan("Int32", "Int32 == 7", file=out)
    assert out.getvalue() == text and text.endswith("==> 1 selected entry\n")
    assert flat.scan("Int32", first_entry=98).count("\n") == 3 + 2 + 1


def test_a_selection_with_no_value_selects_nothing(flat):
    scanned = flat.scan("SliceFloat64", "SliceFloat64[8] > 0", entries=10)
    assert scanned.splitlines()[3:] == [
        "*        9 *        0 *         9 *",
        "*        9 *        1 *         9 *",
        "*        9 *        2 *         9 *",
        "*        9 *        3 *         9 *",
        "*        9 *        4 *         9 *",
        "*        9 *        5 *         9 *",
        "*        9 *        6 *         9 *",
        "*        9 *        7 *         9 *",
        "*        9 *        8 *         9 *",
        "***********************************",
        "==> 9 selected entries",
    ]
    assert "==> 0 selected entries" in flat.scan("Int32", "SliceFloat64[20] > 0")


def test_a_chain_is_scanned_across_its_files():
    files = [str(DATA / "chain.flat.1.root"), str(DATA / "chain.flat.2.root")]
    with chain("tree", files) as events:
        rows = events.scan("Entry$:LocalEntry$", "LocalEntry$ == 0").splitlines()[1:5]
        assert rows == [
            "*    Row   *    Entry$ * LocalEntr *",
            "************************************",
            "*        0 *         0 *         0 *",
            "*        5 *         5 *         0 *",
        ]


def test_a_star_scans_every_branch_of_a_tree_that_holds_no_objects():
    """``*`` of a tree of plain branches is each of them once, in the file's own order.

    The expansion is the player's, which is what ``TTree::Scan`` asks - the engine's ``scan``
    expands ``*`` to its readable columns itself - so the tree is reached the way a macro
    reaches it, through ``TFile``.
    """
    with TFile(str(DATA / "small-flat-tree.root")) as f:
        tree = f.Get("tree")
        names = tree._scan_names("*").split(":")
        readable = list(tree._source.readable())
    assert names == readable


def test_a_star_scans_a_whole_object_s_members_under_the_objects_name():
    """A branch the file wrote as one object is scanned member by member, ``evt.I16``.

    Three things make that less than a list of the branches: the branch holding a member of a
    split object is no column of its own, or ROOT's header would carry ``I16`` beside
    ``evt.I16``; a member no dictionary describes is left out, as the ``P3`` inside ``evt``
    is; and a fixed-size array member is named without the shape the reader lists it with.

    ROOT's header for this file is these eight-and-thirty names, then ``evt.P3.Px`` and its
    two: this reader also lists the split object as a branch of its own, ``P3``, and the
    three columns take that branch's name.
    """
    with TFile(str(DATA / "small-evnt-tree-fullsplit.root")) as f:
        names = f.Get("tree")._scan_names("*").split(":")
    assert [name for name in names if not name.startswith("P3.")] == list(ROOT_EVT)
    assert names[-3:] == ["P3.Px", "P3.Py", "P3.Pz"]


def test_a_star_leaves_out_a_branch_the_file_cannot_be_read_for():
    """A branch whose bytes this reader refuses would print the same empty cell every row, so
    a ``*`` that named it would spend the scan on it; ROOT lists no column it has no value for."""
    with TFile(str(DATA / "small-flat-tree.root")) as f:
        tree = f.Get("tree")
        every = tree._scan_names("*").split(":")
        tree._source.unreadable["Float64"] = "a shape no file has written"
        assert tree._scan_names("*").split(":") == [n for n in every if n != "Float64"]


def test_a_column_of_whole_objects_scans_as_the_zero_pointer_root_prints():
    """ROOT does not stop a scan at a column it cannot ask a value of: it prints the pointer
    the object was written as, which for one nothing held is ``0``. This table is ROOT's own
    for ``object-branches-6.40.root``, from ``root -l -b -q``."""
    with open_root(str(DATA / "object-branches-6.40.root")) as f:
        assert f["t"].scan("tlv", entries=3) == _table("""
            ************************
            *    Row   *       tlv *
            ************************
            *        0 *         0 *
            *        1 *         0 *
            *        2 *         0 *
            ************************
        """)


class _Refusing:
    """A table whose read refuses one column of whole objects, as the engine's does."""

    def __init__(self, column: str) -> None:
        self.column = column
        self.asked: list[list[str]] = []

    def results(self, columns, read, total, missing):
        self.asked.append(sorted(columns))
        if isinstance(columns.get(self.column), np.ndarray):
            return columns
        raise WholeObjectColumn(self.column, "it holds whole objects one dictionary per value")


def test_a_refused_column_the_scan_asked_for_becomes_a_column_of_zeros():
    """The zeros go in the column the refusal names and the batch is read again, so a column
    refused for what it holds is what ROOT prints a zero pointer for, not the end of the scan."""
    refused = _Refusing("tlv")
    read = SimpleNamespace(numbers=np.zeros(2))
    given = _results(refused, {"tlv": object(), "n": object()}, read, 2, SimpleNamespace())
    assert list(given["tlv"]) == [0.0, 0.0]
    assert refused.asked == [["n", "tlv"], ["n", "tlv"]]  # the same columns, read again


def test_a_refusal_naming_a_column_the_scan_never_asked_for_is_raised():
    """The zeros are for a column the scan named, so a refusal naming anything else - an
    expression's own, which no column of the scan is - has nowhere to go and is raised."""
    read = SimpleNamespace(numbers=np.zeros(2))
    with pytest.raises(WholeObjectColumn, match="one dictionary per value"):
        _results(_Refusing("unasked"), {"tlv": object()}, read, 2, SimpleNamespace())


def test_what_a_scan_cannot_mean_is_refused(flat):
    with pytest.raises(ValueError, match="negative"):
        flat.scan("Int32", first_entry=-1)
    with pytest.raises(ValueError, match="at least one character"):
        flat.scan("Int32", width=0)


def test_a_star_scans_two_objects_of_one_class_and_one_whose_name_ends_in_a_dot(capsys):
    """ROOT gives each split object's member one column, and a branch named ``sdot1.`` holds
    its member under the dot the name already ends in: ``sdot1.value``, printed ``sdot1.val``.

    Both went wrong at once. A class's first object wrote its member branch bare, ``value``,
    and its second prefixed its own name, ``s2.value``, so ``*`` found ``s2.value`` twice -
    once as the branch and once as the member. And ``_object_columns`` added a second dot to
    a name that held one already, giving ``sdot1..sdot1.value``, which no formula compiles.

    ROOT prints these three columns and these three values for the same tree, taken from
    ``roottest/root/treeformula/parse/nodot.ref``, whose own tree adds three more objects.
    """
    import xrdroot.pyroot as ROOT

    ROOT.gInterpreter.Declare(
        """
class ScanDottedMember {
public:
   ScanDottedMember(int i = -1) : value(i) {}
   int value;
};
"""
    )
    tree = ROOT.TTree("tree", "title")
    held = {}
    for name, number in (("s1", 22), ("s2", 33), ("sdot1.", 44)):
        held[name] = ROOT.ScanDottedMember(number)
        tree.Branch(name, held[name])
    tree.Fill()

    assert tree._scan_names("*") == "s1.value:s2.value:sdot1.value"
    tree.Scan("*", "", "")
    assert capsys.readouterr().out == (
        "************************************************\n"
        "*    Row   *  s1.value *  s2.value * sdot1.val *\n"
        "************************************************\n"
        "*        0 *        22 *        33 *        44 *\n"
        "************************************************\n"
    )
