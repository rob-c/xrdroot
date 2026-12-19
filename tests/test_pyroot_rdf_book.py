"""``Book`` with no column list: ROOT defaults it to none, and refuses a helper it cannot fit.

``RInterface::Book(helper, columns = {})`` - a macro writes ``Book<>(ch)`` - and ROOT calls
the helper's ``Exec`` with no columns at all only when it is callable with none: a helper
whose ``Exec`` takes more than the slot is refused with a ``std::logic_error`` whose
sentence names the helper's type (``RInterface.hxx``, ``CallCreateActionWithoutColsIfPossible``).
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.cells import Cell


class Counter:
    """ROOT's ``CounterHelper``: every entry the action is told of is one more."""

    def __init__(self) -> None:
        self.count = Cell(0)

    def GetResultPtr(self) -> Cell:
        return self.count

    def Initialize(self) -> None:
        """Nothing to set up before the loop."""

    def InitTask(self, reader: object, slot: int) -> None:
        """No task of its own to initialise."""

    def Exec(self, slot: int) -> None:
        self.count.value = self.count.value + 1

    def Finalize(self) -> None:
        """Nothing to do once the loop is done."""

    def GetActionName(self) -> str:
        return "ThreadSafeCounter"


class MaxSlot:
    """ROOT's ``MaxSlotHelper``: its ``Exec`` is told a column as well as the slot."""

    def GetResultPtr(self) -> Cell:
        return self.count

    count = Cell(0)

    def Initialize(self) -> None:
        """Nothing to set up before the loop."""

    def InitTask(self, reader: object, slot: int) -> None:
        """No task of its own to initialise."""

    def Exec(self, slot: int, other: int) -> None:
        self.count.value = max(self.count.value, other)

    def Finalize(self) -> None:
        """Nothing to do once the loop is done."""

    def GetActionName(self) -> str:
        return "MaxSlot"


def test_book_with_no_column_list_fills_a_helper_whose_exec_takes_only_the_slot():
    assert ROOT.RDataFrame(3).Book(Counter()).GetValue() == 3


def test_book_with_no_column_list_refuses_a_helper_that_needs_a_column():
    with pytest.raises(RuntimeError, match=r"booked with no input columns"):
        ROOT.RDataFrame(3).Book(MaxSlot())


def test_a_books_template_argument_names_the_actions_result_type():
    """``Book<int>(helper, {"x"})``: ROOT's helper is templated on the result's type, and the
    action booked is the same one - the type is only how the macro spells it."""
    booked = ROOT.RDataFrame(3).Book["int"](Counter(), [])
    assert booked.GetValue() == 3
