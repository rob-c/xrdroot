"""``TTreeTableInterface``: a tree's entries as the rows of a table."""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import cint

DATA = Path(__file__).parent / "data"


@pytest.fixture
def tree():
    """Four entries, ``x`` counting them."""
    made = ROOT.TNtuple("counted", "", "x:y")
    for number in range(4):
        made.Fill(number, -number)
    return made


def test_a_table_shows_what_roots_shows(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    cint.run(str(DATA / "tree_table.C"))
    printed = [line for line in capsys.readouterr().out.splitlines() if line]
    assert printed == (DATA / "tree_table-6.40.txt").read_text().splitlines()


def test_a_row_is_its_own_entry_whether_or_not_its_header_was_asked_for(tree):
    table = ROOT.TTreeTableInterface(tree, "x", "x>0")
    assert [(table.GetRowHeader(row), table.GetValue(row, 0)) for row in range(3)] == [
        ("1", 1.0), ("2", 2.0), ("3", 3.0),
    ]  # fmt: skip


def test_columns_are_formulas_put_in_replaced_and_taken_out(tree, capfd):
    table = ROOT.TTreeTableInterface(tree, "x", "", "", 2, 1)
    table.AddColumn(ROOT.TTreeFormula("f", "TMath::Max(x,2)", tree), 1)
    table.SetFormula(ROOT.TTreeFormula("g", "y*2", tree), 0)
    assert (table.GetColumnHeader(0), table.GetValue(1, 0), table.GetValue(0, 1)) == ("y*2", -4, 2)
    capfd.readouterr()
    table.SetFormula(None, 5)
    table.RemoveColumn(-1)
    assert capfd.readouterr().err.splitlines() == [
        "Error in <TTreeTableInterface::SetFormula>: Please specify a valid position.",
        "Error in <TTreeTableInterface::RemoveColumn>: Please specify a valid column.",
    ]
    table.RemoveColumn(0)
    assert table.GetNColumns() == 1


def test_the_rows_are_a_lists_or_what_a_selection_keeps(tree, capfd):
    table = ROOT.TTreeTableInterface(tree, "TMath::Abs(y):x", "", "", 4)
    mine = ROOT.TEntryList("mine", "")
    mine.Enter(0)
    mine.Enter(3)
    table.SetEntryList(mine)
    assert (table.GetNRows(), table.GetValueAsString(1, 0)) == (2, " 3.00")
    assert table.GetEntryList() is mine
    table.SetSelection("nope>1")
    assert table.GetNRows() == 0
    assert 'Bad numerical expression : "nope"' in capfd.readouterr().err
    table.SetEntryList()
    assert table.GetNRows() == 0


def test_a_table_of_no_tree_is_empty(capfd):
    table = ROOT.TTreeTableInterface()
    assert (table.GetNRows(), table.GetNColumns()) == (0, 0)
    assert capfd.readouterr().err == "Error in <TTreeTableInterface>: No tree supplied\n"
