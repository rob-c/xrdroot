"""``REveCompound``: several elements that are picked and coloured as one."""

from __future__ import annotations

from typing import Any

from .element import REveElement
from .projected import REveProjectable, REveProjected

__all__ = ["REveCompound", "REveCompoundProjected"]


class REveCompound(REveProjectable, REveElement):
    """``REveCompound``: what is added while it is open is part of it, and answers with it."""

    def __init__(self, name: Any = "REveCompound", title: Any = "", color: Any = True,
                 transparent: Any = False) -> None:  # fmt: skip
        super().__init__(name, title)
        self.fCompoundOpen = 0
        self.fDoColor, self.fDoTransparency = bool(color), bool(transparent)
        if color:
            self.SetupDefaultColorAndTransparency(0, True, True)

    def OpenCompound(self) -> None:
        self.fCompoundOpen += 1

    def CloseCompound(self) -> None:
        self.fCompoundOpen -= 1

    def IsCompoundOpen(self) -> bool:
        return self.fCompoundOpen > 0

    def AddElement(self, element: Any) -> None:
        super().AddElement(element)
        if self.IsCompoundOpen() and element.GetCompound() is None:
            element.SetCompound(self)

    def RemoveElementLocal(self, element: Any) -> None:
        if element.GetCompound() is self:
            element.SetCompound(None)

    def RemoveElementsLocal(self) -> None:
        for child in self.fChildren:
            self.RemoveElementLocal(child)

    def _takes_after(self, child: Any, before: int, now: int, everyone: int, alike: int) -> bool:
        """Does a child take the compound's new colour? All do, or those that had its old one,
        as the compound is told, and those that are part of it and had the same."""
        if self.TestCSCBits(everyone):
            return True
        return before == now and (self.TestCSCBits(alike) or child.GetCompound() is self)

    def SetMainColor(self, color: Any) -> None:
        """``SetMainColor``: one made to have no colour gives its children none either."""
        if not self.fDoColor:
            return
        before = self.GetMainColor()
        super().SetMainColor(color)
        for child in self.fChildren:
            if self._takes_after(child, before, child.GetMainColor(),
                                 self.kCSCBApplyMainColorToAllChildren,
                                 self.kCSCBApplyMainColorToMatchingChildren):  # fmt: skip
                child.SetMainColor(color)

    def SetMainTransparency(self, percent: Any) -> None:
        """``SetMainTransparency``: which one is not made to have unless asked."""
        if not self.fDoTransparency:
            return
        before = self.GetMainTransparency()
        super().SetMainTransparency(percent)
        for child in self.fChildren:
            if self._takes_after(child, before, child.GetMainTransparency(),
                                 self.kCSCBApplyMainTransparencyToAllChildren,
                                 self.kCSCBApplyMainTransparencyToMatchingChildren):  # fmt: skip
                child.SetMainTransparency(percent)

    def FillImpliedSelectedSet(self, implied: Any, parts: Any) -> None:
        super().FillImpliedSelectedSet(implied, parts)
        for child in self.fChildren:
            if child.GetCompound() is self:
                implied.insert(child)
                child.FillImpliedSelectedSet(implied, parts)

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveCompoundProjected


class REveCompoundProjected(REveProjected, REveCompound):
    """``REveCompoundProjected``: a compound on a plane, coloured as the one it stands for."""

    def __init__(self) -> None:
        REveCompound.__init__(self)

    def SetMainColor(self, color: Any) -> None:
        REveElement.SetMainColor(self, color)
