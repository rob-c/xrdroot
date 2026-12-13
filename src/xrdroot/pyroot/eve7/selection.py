"""``REveSelection``: the elements picked, what is picked along with them, and who may object."""

from __future__ import annotations

from typing import Any

from .aunts import REveAunt, part_numbers
from .element import REveElement, live_manager

__all__ = ["REveSelection"]


class _Chosen:
    """The elements implied by another, as the ``std::set`` a macro inserts into."""

    def __init__(self) -> None:
        self.members: list[Any] = []

    def insert(self, element: Any) -> None:
        if not any(element is e for e in self.members):
            self.members.append(element)

    def __iter__(self) -> Any:
        return iter(self.members)

    def size(self) -> int:
        return len(self.members)

    __len__ = size


class Record:
    """One element picked: what is picked with it, and which of its parts."""

    def __init__(self, element: Any, secondary: bool, parts: Any) -> None:
        self.f_primary, self.f_is_sec = element, secondary
        self.f_sec_idcs = {int(i) for i in parts}
        self.f_implied: list[Any] = []

    def is_secondary(self) -> bool:
        return self.f_is_sec

    def imply(self) -> None:
        """Pick what is to be picked with the element, and let go of what no longer is."""
        chosen = _Chosen()
        self.f_primary.FillImpliedSelectedSet(chosen, part_numbers(self.f_sec_idcs))
        for element in chosen:
            element.IncImpliedSelected()
        self.release()
        self.f_implied = list(chosen)

    def release(self) -> None:
        for element in self.f_implied:
            element.DecImpliedSelected()
        self.f_implied = []


class Deviator:
    """``REveSelection::Deviator``: told of each pick before it is made, it may make another."""

    def DeviateSelection(self, selection: Any, element: Any, multi: bool, secondary: bool,
                         parts: Any) -> bool:  # fmt: skip
        raise NotImplementedError

    def ExecuteNewElementPicked(self, selection: Any, element: Any, multi: bool, secondary: bool,
                                parts: Any) -> None:  # fmt: skip
        selection.NewElementPickedInternal(element, multi, secondary, parts)


class REveSelection(REveAunt, REveElement):
    """``REveSelection``: the aunt of every element picked."""

    (kPS_Ignore, kPS_Element, kPS_Projectable, kPS_Compound, kPS_PableCompound,
     kPS_Master) = range(6)  # fmt: skip
    Deviator = Deviator

    def __init__(self, name: Any = "REveSelection", title: Any = "", visible: int = 880,
                 hidden: int = 900) -> None:  # fmt: skip
        super().__init__(name, title)
        self.fVisibleEdgeColor, self.fHiddenEdgeColor = int(visible), int(hidden)
        self.fPickToSelect = [self.kPS_Master, self.kPS_PableCompound, self.kPS_Element]
        self.fActive, self.fIsMaster, self.fIsHighlight = True, True, False
        self.fMap: dict[int, Record] = {}
        self.fDeviator: Any = None

    def SetVisibleEdgeColorRGB(self, red: Any, green: Any, blue: Any) -> None:
        from ..graphics.colors import TColor

        self.fVisibleEdgeColor = TColor.GetColor(red, green, blue)

    def SetHiddenEdgeColorRGB(self, red: Any, green: Any, blue: Any) -> None:
        from ..graphics.colors import TColor

        self.fHiddenEdgeColor = TColor.GetColor(red, green, blue)

    def GetIsMaster(self) -> bool:
        return self.fIsMaster

    def SetIsMaster(self, on: Any) -> None:
        self.fIsMaster = bool(on)

    def GetIsHighlight(self) -> bool:
        return self.fIsHighlight

    def SetIsHighlight(self, on: Any) -> None:
        self.fIsHighlight = bool(on)

    def GetDeviator(self) -> Any:
        return self.fDeviator

    def SetDeviator(self, deviator: Any) -> None:
        self.fDeviator = deviator

    # -- the rules of what a pick selects

    def RefPickToSelect(self) -> list[int]:
        return self.fPickToSelect

    def ClearPickToSelect(self) -> None:
        self.fPickToSelect = []

    def AddPickToSelect(self, rule: int) -> None:
        self.fPickToSelect.append(int(rule))

    def MapPickedToSelected(self, element: Any) -> Any:
        """``MapPickedToSelected``: what picking ``element`` selects: the first of the rules
        that answers, or nothing where none does."""
        rules: dict[int, Any] = {
            self.kPS_Element: lambda e: e,
            self.kPS_Projectable: self._projectable,
            self.kPS_Compound: lambda e: e.GetCompound(),
            self.kPS_PableCompound: lambda e: self._projectable(e.GetCompound()),
            self.kPS_Master: lambda e: e.GetSelectionMaster(),
        }
        for rule in self.fPickToSelect if element is not None else ():
            if rule == self.kPS_Ignore:
                return None
            found = rules[rule](element)
            if found is not None:
                return found
        return None

    @staticmethod
    def _projectable(element: Any) -> Any:
        return getattr(element, "fProjectable", None)

    # -- what is selected

    def IsEmpty(self) -> bool:
        return not self.fMap

    def NotEmpty(self) -> bool:
        return bool(self.fMap)

    HasNieces = NotEmpty

    def HasNiece(self, element: Any) -> bool:
        return id(element) in self.fMap

    def AcceptNiece(self, element: Any) -> bool:
        return element is not self and not self.HasNiece(element)

    def AddNieceInternal(self, element: Any) -> None:
        if not self.HasNiece(element):
            self.fMap[id(element)] = Record(element, False, ())
            if self.fActive:
                self.fMap[id(element)].imply()
        self.StampObjProps()

    def RemoveNieceInternal(self, element: Any) -> None:
        self.fMap.pop(id(element)).release()
        self.StampObjProps()

    def RemoveNieces(self) -> None:
        for record in list(self.fMap.values()):
            record.release()
            record.f_primary.RemoveAunt(self)
        self.fMap = {}
        self.StampObjProps()

    def ActivateSelection(self) -> None:
        self.fActive = True
        for record in self.fMap.values():
            record.imply()

    def DeactivateSelection(self) -> None:
        for record in self.fMap.values():
            record.release()
        self.fActive = False

    def _select(self, element: Any, secondary: bool, parts: Any) -> None:
        self.AddNiece(element)
        record = self.fMap[id(element)]
        record.f_is_sec, record.f_sec_idcs = bool(secondary), {int(i) for i in parts}
        record.imply()

    def NewElementPicked(self, number: int, multi: Any, secondary: Any = False,
                         parts: Any = ()) -> None:  # fmt: skip
        """``NewElementPicked``: the element of that number was picked - or its ``parts`` -
        beside what is selected with ``multi``, else instead of it."""
        element = live_manager().FindElementById(number) if number else None
        picked = self.MapPickedToSelected(element)
        if self.fDeviator is not None and self.fDeviator.DeviateSelection(
                self, picked, multi, secondary, part_numbers(parts)):  # fmt: skip
            return
        self.NewElementPickedInternal(picked, multi, secondary, parts)

    def NewElementPickedInternal(self, element: Any, multi: Any, secondary: Any,
                                 parts: Any) -> None:  # fmt: skip
        record = self.fMap.get(id(element))
        if multi:
            if record is not None:
                self._picked_again(record, secondary, parts)
            elif element is not None:
                self._select(element, secondary, parts)
            return
        if record is not None and not secondary:
            self.RemoveNiece(element)  # what is picked twice is let go of, and nothing else
            return
        same = record is not None and record.f_sec_idcs == {int(i) for i in parts}
        self.RemoveNieces()
        if element is not None and not same:
            self._select(element, secondary, parts)

    def _picked_again(self, record: Record, secondary: Any, parts: Any) -> None:
        """An element picked again beside others: let go of, or its parts each turned over."""
        left = record.f_sec_idcs ^ {int(i) for i in parts} if secondary else set()
        self.RemoveNiece(record.f_primary)
        if left:
            self._select(record.f_primary, secondary, left)

    def ClearSelection(self) -> None:
        self.RemoveNieces()

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        super().WriteCoreJson(core, offset)
        core.update(
            fVisibleEdgeColor=self.fVisibleEdgeColor, fHiddenEdgeColor=self.fHiddenEdgeColor,
            fIsMater=self.fIsMaster, fIsHighlight=self.fIsHighlight,
            UT_PostStream="UT_Selection_Refresh_State",
            sel_list=[self._told(record) for record in self.fMap.values()],
        )  # fmt: skip
        return 0

    def _told(self, record: Record) -> dict[str, Any]:
        chosen = record.f_primary
        told = {"primary": chosen.GetElementId(),
                "implied": [e.GetElementId() for e in record.f_implied],
                "sec_idcs": sorted(record.f_sec_idcs)}  # fmt: skip
        if chosen.RequiresExtraSelectionData():
            told["extra"] = chosen.extra_selection(record.f_sec_idcs)
        if self.fIsHighlight:
            told["tooltip"] = chosen.GetHighlightTooltip(record.f_sec_idcs)
        return told
