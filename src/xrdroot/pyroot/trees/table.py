"""``TTreeTableInterface``: a tree as the rows and columns a table - ``TGTable`` - shows.

A row is an entry the selection keeps and a column an expression over the tree's branches, so a
table is ``Scan`` one cell at a time, and needs no window. ROOT's reads a row's first column from
the entry after it when the row's header was asked for just before; here it is the row's own.
"""

from __future__ import annotations

from typing import Any

from ...formula import FormulaError
from ..core.messages import message
from ..core.plumbing import TVirtualTableInterface  # type: ignore[attr-defined]
from .entrylist import TEntryList
from .formula import TTreeFormula, refused_expression

__all__ = ["TTreeTableInterface"]

#: Whom ROOT's messages are from.
_WHERE = "TTreeTableInterface"


class TTreeTableInterface(TVirtualTableInterface):  # type: ignore[misc]
    """``TTreeTableInterface(tree, varexp, selection, option, nentries, firstentry)``: the
    columns ``varexp`` names with a ``:`` between them, or every leaf of the tree."""

    def __init__(self, tree: Any = None, varexp: Any = None, selection: Any = None,
                 option: Any = None, nentries: Any = 0, firstentry: Any = 0) -> None:  # fmt: skip
        super().__init__()
        self._tree = tree
        self._columns: list[TTreeFormula] = []
        self._entries = TEntryList()
        if tree is None:
            message("Error", _WHERE, "No tree supplied")
            return
        self._first, self._many = int(firstentry), int(nentries)
        if not self._many:
            message("Info", _WHERE, "nentries was 0, setting to maximum number available in "
                    "the tree")  # fmt: skip
            self._many = tree.GetEntries() - self._first
        for expression in _columns(tree, varexp):
            self.AddColumn(expression, len(self._columns))
        self.SetSelection(selection)

    # -- what the table shows

    def GetNRows(self) -> int:
        return self._entries.GetN()

    def GetNColumns(self) -> int:
        return len(self._columns)

    def GetValue(self, row: Any, column: Any) -> float:
        """``GetValue``: the number in a cell, and 0 for a cell there is not."""
        return self._at(int(row), int(column)) or 0.0

    def GetValueAsString(self, row: Any, column: Any) -> str | None:
        """``GetValueAsString``: the number as the table writes it, or null."""
        value = self._at(int(row), int(column))
        return None if value is None else f"{value:5.2f}"

    def _at(self, row: int, column: int) -> float | None:
        if not (self._there("Row", row, self.GetNRows())
                and self._there("Column", column, self.GetNColumns())):  # fmt: skip
            return None
        self._tree.LoadTree(self._entries.GetEntry(row))
        return self._columns[column].EvalInstance(0)

    def _there(self, what: str, index: int, many: int) -> bool:
        if 0 <= index < many:
            return True
        message("Error", _WHERE, f"{what} requested does not exist")
        return False

    def GetRowHeader(self, row: Any) -> str:
        """``GetRowHeader``: the number of the entry the row is."""
        row = int(row)
        there = self._there("Row", row, self.GetNRows())
        return str(self._entries.GetEntry(row)) if there else ""

    def GetColumnHeader(self, column: Any) -> str:
        """``GetColumnHeader``: the column's expression."""
        column = int(column)
        there = self._there("Column", column, self.GetNColumns())
        return str(self._columns[column].GetTitle()) if there else ""

    # -- the columns

    def AddColumn(self, formula: Any, position: Any) -> None:
        """``AddColumn``: an expression, or a ``TTreeFormula``, before the column at a position,
        or after them all."""
        if not isinstance(formula, TTreeFormula):
            formula = TTreeFormula(str(formula), str(formula), self._tree)
        self._columns.insert(int(position), formula)

    def SetFormula(self, formula: Any, position: Any) -> None:
        """``SetFormula``: another ``TTreeFormula`` in a column's place."""
        if self._is_column("SetFormula", "position", int(position)):
            self._columns[int(position)] = formula

    def RemoveColumn(self, position: Any) -> None:
        if self._is_column("RemoveColumn", "column", int(position)):
            del self._columns[int(position)]

    def _is_column(self, method: str, what: str, position: int) -> bool:
        if 0 <= position < len(self._columns):
            return True
        message("Error", f"{_WHERE}::{method}", f"Please specify a valid {what}.")
        return False

    # -- the rows

    def SetSelection(self, selection: Any) -> None:
        """``SetSelection``: the rows are the entries this keeps; an expression that will not
        compile is reported as ROOT reports it, and keeps none."""
        text = str(selection or "")
        kept = TEntryList()
        try:
            kept._enter_many(self._tree._kept(text, self._many, self._first))
        except FormulaError as refused:
            refused_expression(refused, text)
        self._entries = kept

    def SetEntryList(self, entrylist: Any = None) -> None:
        """``SetEntryList``: the rows are the entries of a list of the program's own."""
        self._entries = TEntryList() if entrylist is None else entrylist

    def GetEntryList(self) -> Any:
        return self._entries


def _columns(tree: Any, varexp: Any) -> list[str]:
    """The expressions ``varexp`` has, a ``::`` inside one being its own; or every leaf's."""
    text = str(varexp or "")
    if not text:
        return [str(leaf.GetName()) for leaf in tree.GetListOfLeaves()]
    return [part.replace("\0", "::") for part in text.replace("::", "\0").split(":")]
