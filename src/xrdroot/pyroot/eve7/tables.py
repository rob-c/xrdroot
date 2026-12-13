"""Tables of a collection: which columns a class has, and the cells they come to.

``REveTableViewInfo`` knows the columns of each class - a name, how many digits and a C++
expression of ``i`` - and which collection is on show. A table is an element whose children are its
columns, and what a page is told of it is every row's text.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from .base import Rooted, accessors
from .collections import KINDS, expression
from .element import REveElement, live_manager

__all__ = ["REveDataColumn", "REveDataTable", "REveTableEntry", "REveTableHandle",
           "REveTableViewInfo"]  # fmt: skip


class REveDataColumn(REveElement):
    """``REveDataColumn``: a column: a C++ expression of ``i``, and how its value is written.

    The expression is text until what draws the table has it compiled, and the column writes
    ``ErrFunc`` until then, as ROOT's does."""

    FT_Double, FT_Bool, FT_String = range(3)

    def __init__(self, name: Any = "REveDataColumn", title: Any = "") -> None:
        super().__init__(name, title)
        self.fExpression = ""
        self.fType = self.FT_Double
        self.fPrecision = 2
        self.fClassType: Any = None
        self.fTrue, self.fFalse = "*", " "
        self._value: Any = None

    def SetExpressionAndType(self, text: Any, kind: int, cls: Any = None) -> None:
        """``SetExpressionAndType``: what the column holds; the class of ``i`` is that of the
        collection the column's table shows, where it is not said."""
        self.fExpression, self.fType = str(text), int(kind)
        self.fClassType = self.fMother.GetCollection().GetItemClass() if cls is None else cls

    def compiled(self) -> None:
        """Make a function of the expression, which is what gives the column its values."""
        self._value = expression(self.fExpression, self.fClassType, KINDS[self.fType])

    def SetPrecision(self, digits: Any) -> None:
        self.fPrecision = int(digits)

    def hasValidExpression(self) -> bool:
        return self._value is not None

    def EvalExpr(self, data: Any) -> str:
        """``EvalExpr``: the column's text for one object."""
        if self._value is None:
            return "ErrFunc"
        value = self._value(data)
        if self.fType == self.FT_Double:
            return f"{float(value):.{self.fPrecision}f}"
        if self.fType == self.FT_Bool:
            return self.fTrue if value else self.fFalse
        return str(value)


@accessors(Collection=lambda collection: collection)
class REveDataTable(REveElement):
    """``REveDataTable``: a collection's objects as rows, a column for each child."""

    def __init__(self, name: Any = "REveDataTable", title: Any = "") -> None:
        super().__init__(name, title)
        self.fCollection: Any = None
        self.SetChildClass(REveDataColumn.Class())

    def _rows(self) -> list[dict[str, str]]:
        """Each object's cells, by the name of the column."""
        data = map(self.fCollection.GetDataPtr, range(self.fCollection.GetNItems()))
        return [{c.GetName(): c.EvalExpr(one) for c in self.fChildren} for one in data]

    def PrintTable(self) -> None:
        for row in self._rows():
            print("".join(f" {cell:>10} |" for cell in row.values()))

    def AddNewColumn(self, text: Any, title: Any, digits: Any = 2) -> None:
        """``AddNewColumn``: one column more, of a number."""
        column = REveDataColumn(title)
        self.AddElement(column)
        column.SetPrecision(digits)
        column.SetExpressionAndType(text, REveDataColumn.FT_Double)
        column.compiled()
        self.StampObjProps()

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["body"] = self._rows()
        core["fCollectionId"] = self.fCollection.GetElementId()
        return size


class REveTableEntry(Rooted):
    """``REveTableEntry``: what a column of a class is: its name, its digits, its expression."""

    def __init__(self, name: Any = "unknown", digits: Any = 2, text: Any = "") -> None:
        self.fName, self.fPrecision, self.fExpression = str(name), int(digits), str(text)
        self.fType = REveDataColumn.FT_Double

    def Print(self, option: Any = "") -> None:
        del option
        print("TableEntry")
        print(f"name: {self.fName} expression: {self.fExpression}")


class REveTableHandle(Rooted):
    """``REveTableHandle``: where the columns of one class are added, one after another."""

    def __init__(self, name: Any, specs: dict[str, list[REveTableEntry]]) -> None:
        self.fClassName, self.fSpecs = str(name), specs

    def column(self, name: Any, digits: Any, text: Any = None) -> REveTableHandle:
        entry = REveTableEntry(name, digits, name if text is None else text)
        self.fSpecs.setdefault(self.fClassName, []).append(entry)
        return self

    def clearColumnDefinitions(self) -> None:
        self.fSpecs[self.fClassName] = []


class REveTableViewInfo(REveElement):
    """``REveTableViewInfo``: the columns of each class, and the collection a table shows."""

    def __init__(self, name: Any = "TableViewManager", title: Any = "") -> None:
        super().__init__(name, title)
        self.fDisplayedCollection = 0
        self.fConfigChanged = False
        self.fDelegates: list[Any] = []
        self.fSpecs: dict[str, list[REveTableEntry]] = {}

    def GetDisplayedCollection(self) -> int:
        return self.fDisplayedCollection

    def GetConfigChanged(self) -> bool:
        return self.fConfigChanged

    def RefSpecs(self) -> dict[str, list[REveTableEntry]]:
        return self.fSpecs

    def AddDelegate(self, told: Any) -> None:
        self.fDelegates.append(told)

    def _changed(self) -> None:
        """Tell the tables that what they show, or how, is another."""
        self.fConfigChanged = True
        for told in self.fDelegates:
            told()
        self.fConfigChanged = False
        self.StampObjProps()

    def SetDisplayedCollection(self, number: Any) -> None:
        self.fDisplayedCollection = int(number)
        self._changed()

    def table(self, name: Any) -> REveTableHandle:
        return REveTableHandle(name, self.fSpecs)

    def RefTableEntries(self, name: Any) -> list[REveTableEntry]:
        """``RefTableEntries``: the columns of a class. One never described is refused, where
        ROOT asks the interpreter for the class's methods and makes a column of each number."""
        if str(name) not in self.fSpecs:
            raise UnsupportedFeatureError(
                f"REveTableViewInfo::RefTableEntries has no columns for the class {name}, and "
                "making them from its methods, as ROOT does, is not supported: describe them "
                f'with table("{name}").column(...).')
        return self.fSpecs[str(name)]

    def AddNewColumnToCurrentCollection(self, text: Any, title: Any, digits: Any = 2) -> None:
        """``AddNewColumnToCurrentCollection``: one column more of what is on show."""
        if not self.fDisplayedCollection:
            return
        shown = live_manager().FindElementById(self.fDisplayedCollection)
        if not hasattr(shown, "GetItemClass"):
            print("REveTableViewInfo::AddNewColumnToCurrentCollection error: collection not found")
            return
        self.table(shown.GetItemClass().GetName()).column(title, digits, text)
        self._changed()

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["fDisplayedCollection"] = self.fDisplayedCollection
        return size
