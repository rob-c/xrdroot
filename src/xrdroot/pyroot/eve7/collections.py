"""``REveDataCollection``: a macro's own objects, each shown or not as a filter of C++ says.

A collection holds pointers to objects of one class and knows nothing else of them. Which are
shown is a C++ expression of ``i``, one of them - ``i.Pt() > 4.1`` - compiled as ROOT compiles it,
so the filter sees the macro's classes. The items are one element between them, and what draws
them is a proxy builder's business (:mod:`.proxies`), told through the item list's delegates.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any

from ... import plugins
from ...cppstd.containers import std
from ...errors import UnsupportedFeatureError
from ..graphics.colors import TColor
from .aunts import REveSecondarySelectable
from .base import accessors
from .element import REveElement, live_manager

__all__ = ["REveDataCollection", "REveDataItem", "REveDataItemList", "expression"]

#: What ``std::function`` each kind of expression makes: the type it gives.
KINDS = ("double", "bool", "std::string")


def expression(text: str, cls: Any, kind: str) -> Callable[[Any], Any]:
    """The C++ expression ``text`` of ``i``, an object of ``cls``, as a function of a ``kind``."""
    source = f"{kind} eve7_expression({cls.GetName()} &i) {{\n   return ({text});\n}}\n"
    try:
        made = plugins.require("interpreter.run_source")(source, "<REve>", call=False, kept=False)
    except Exception as why:
        raise UnsupportedFeatureError(
            f"the event display's expression {text!r} is not supported: as a C++ function of "
            f"i, a {cls.GetName()}, it could not be translated - {why}") from why
    function: Callable[[Any], Any] = made["eve7_expression"]
    return function


@accessors(Filtered=bool, RnrSelf=bool)
class REveDataItem:
    """``REveDataItem``: one object of a collection: is it shown, and in which colour."""

    def __init__(self, data: Any, color: Any) -> None:
        self.fDataPtr, self.fColor = data, int(color)
        self.fRnrSelf, self.fFiltered = True, False

    def GetVisible(self) -> bool:
        return self.fRnrSelf and not self.fFiltered

    def GetDataPtr(self) -> Any:
        return self.fDataPtr

    def GetMainColor(self) -> int:
        return self.fColor

    def SetMainColor(self, color: Any) -> None:
        self.fColor = int(color)


class REveDataItemList(REveSecondarySelectable, REveElement):
    """``REveDataItemList``: the items of a collection, as the one element they are."""

    def __init__(self, name: Any = "Items", title: Any = "") -> None:
        super().__init__(name, title)
        self.fItems: list[Any] = []
        self.fTooltipExpressions: list[tuple[str, Callable[[Any], Any]]] = []
        self.fHandlerItemsChange: Callable[..., Any] = self.DummyItemsChange
        self.fHandlerFillImplied: Callable[..., Any] = self.DummyFillImpliedSelected
        self.SetAlwaysSecSelect(True)
        self.SetupDefaultColorAndTransparency(REveDataCollection.fgDefaultColor, True, True)

    def SingleRnrState(self) -> bool:
        return True

    @staticmethod
    def DummyItemsChange(items: Any, numbers: Any) -> None:
        """``DummyItemsChange``: what is told of a change before a delegate is set."""

    @staticmethod
    def DummyFillImpliedSelected(items: Any, implied: Any, numbers: Any) -> None:
        """``DummyFillImpliedSelected``: what is asked before a delegate is set."""

    def SetItemsChangeDelegate(self, told: Any) -> None:
        self.fHandlerItemsChange = told

    def SetFillImpliedSelectedDelegate(self, asked: Any) -> None:
        self.fHandlerFillImplied = asked

    def ItemChanged(self, item: Any) -> None:
        """``ItemChanged``: tell whoever draws them that one changed, by itself or its number."""
        if isinstance(item, REveDataItem):
            for number, known in enumerate(self.fItems):
                if known is item:
                    self._tell([number])
                    return
        else:
            self._tell([int(item)])

    def changed(self) -> None:
        """Tell whoever draws them that all of them did."""
        self._tell(range(len(self.fItems)))

    def _tell(self, numbers: Iterable[int]) -> None:
        """Call the delegate with the ``std::vector<int>`` of the items that changed."""
        self.fHandlerItemsChange(self, std.vector["int"](list(numbers)))

    def SetItemVisible(self, number: Any, on: Any) -> None:
        self.fItems[int(number)].SetRnrSelf(on)
        self.ItemChanged(number)
        self.StampObjProps()

    def SetItemColorRGB(self, number: Any, red: Any, green: Any, blue: Any) -> None:
        self.fItems[int(number)].SetMainColor(TColor.GetColor(red, green, blue))
        self.ItemChanged(number)
        self.StampObjProps()

    def SetRnrState(self, on: Any) -> bool:
        changed = super().SetRnrState(on)
        for item in self.fItems:
            item.SetRnrSelf(self.fRnrSelf)
        self.changed()
        return changed

    def FillImpliedSelectedSet(self, implied: Any, parts: Any) -> None:
        self.fHandlerFillImplied(self, implied, parts)

    def ProcessSelectionStr(self, selection: Any, multi: Any, secondary: Any, parts: Any) -> None:
        """``ProcessSelectionStr``: the same from the page, which sends the numbers as JSON."""
        self.ProcessSelection(selection, multi, secondary, set(json.loads(str(parts))))

    def ProcessSelection(self, selection: Any, multi: Any, secondary: Any, parts: Any) -> None:
        """``ProcessSelection``: the items of those numbers were picked."""
        del secondary  # an item is always a part
        numbers = {int(i) for i in parts}
        self.choose(numbers)
        live_manager().FindElementById(int(selection)).NewElementPicked(
            self.GetElementId(), multi, True, numbers)

    def AddTooltipExpression(self, title: Any, text: Any, init: Any = True) -> None:
        """``AddTooltipExpression``: a line of what is shown beside an item pointed at."""
        del init
        cls = self.fMother.GetItemClass()
        self.fTooltipExpressions.append((str(title), expression(str(text), cls, "double")))

    def GetHighlightTooltip(self, parts: Any) -> str:
        numbers = sorted(int(i) for i in parts)
        return "".join(map(self._tip, numbers)) if numbers else self.fName

    def _tip(self, number: int) -> str:
        data = self.fItems[number].GetDataPtr()
        name = self.fMother.GetName()
        lines = [f"{name[:-1] if name.endswith('s') else name} {number}"]
        lines += [f"  {title} = {value(data):.2f}" for title, value in self.fTooltipExpressions]
        return "".join(line + "\n" for line in lines)

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["items"] = [{"fFiltered": item.fFiltered, "fRnrSelf": item.fRnrSelf,
                          "fColor": item.fColor} for item in self.fItems]  # fmt: skip
        return size


@accessors(ItemClass=lambda cls: cls, Layer=int)
class REveDataCollection(REveElement):
    """``REveDataCollection``: objects of one class, with a filter saying which are shown."""

    #: The colour a collection has until it is given one: ``kBlue``.
    fgDefaultColor = 600

    def __init__(self, name: Any = "REveDataCollection", title: Any = "") -> None:
        super().__init__(name, title)
        self.fItemClass: Any = None
        self.fLayer = 0
        self.fFilterExpr = ""
        self.fFilterFoo: Callable[[Any], Any] | None = None
        self.fItemList = REveDataItemList(f"{self.fName}Items")
        self.AddElement(self.fItemList)
        self.SetupDefaultColorAndTransparency(self.fgDefaultColor, True, True)

    def SingleRnrState(self) -> bool:
        return True

    def GetItemList(self) -> REveDataItemList:
        return self.fItemList

    def ReserveItems(self, size: Any) -> None:
        """``ReserveItems``: room for as many, which a list does not need."""

    def AddItem(self, data: Any, name: Any = "", title: Any = "") -> None:
        """``AddItem``: one more object; ROOT keeps neither the name nor the title."""
        del name, title
        self.fItemList.fItems.append(REveDataItem(data, self.GetMainColor()))

    def ClearItems(self) -> None:
        self.fItemList.fItems.clear()

    def GetNItems(self) -> int:
        return len(self.fItemList.fItems)

    def GetDataPtr(self, number: Any) -> Any:
        return self.GetDataItem(number).GetDataPtr()

    def GetDataItem(self, number: Any) -> Any:
        return self.fItemList.fItems[int(number)]

    def SetFilterExpr(self, text: Any) -> None:
        """``SetFilterExpr``: the C++ condition on ``i``, one of the objects, to be shown."""
        if self.fItemClass is None:
            raise ValueError("REveDataCollection::SetFilterExpr item class has to be set before "
                             "the filter expression.")
        self.fFilterExpr = str(text)
        self.fFilterFoo = expression(self.fFilterExpr, self.fItemClass, "bool")

    def GetFilterExpr(self) -> str:
        return self.fFilterExpr

    def ApplyFilter(self) -> None:
        """``ApplyFilter``: ask the filter of every object, and tell who draws them."""
        for item in self.fItemList.fItems:
            kept = self.fFilterFoo is None or self.fFilterFoo(item.GetDataPtr())
            item.SetFiltered(not kept)
        self.StampObjProps()
        self.fItemList.StampObjProps()
        self.fItemList.changed()

    def SetMainColor(self, color: Any) -> None:
        for item in self.fItemList.fItems:
            item.SetMainColor(color)
        super().SetMainColor(color)
        self.fItemList.SetMainColor(color)
        self.fItemList.changed()

    def SetRnrState(self, on: Any) -> bool:
        changed = super().SetRnrState(on)
        for item in self.fItemList.fItems:
            item.SetRnrSelf(self.fRnrSelf)
        self.fItemList.StampObjProps()
        self.fItemList.changed()
        return changed

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["fFilterExpr"] = self.fFilterExpr
        return size
