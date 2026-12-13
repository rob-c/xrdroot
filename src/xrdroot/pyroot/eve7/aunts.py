"""What an element may be besides a branch of the tree: known by others, selected in parts.

An element has one mother, but others may hold it too - a selection, a list - and are its aunts.
"""

from __future__ import annotations

from functools import cache
from typing import Any

__all__ = ["REveAunt", "REveAuntAsList", "REveSecondarySelectable"]


class REveAunt:
    """``REveAunt``: whoever holds an element without being its mother."""

    def AcceptNiece(self, element: Any) -> bool:
        del element
        return True

    def AddNiece(self, element: Any) -> None:
        element.AddAunt(self)
        self.AddNieceInternal(element)

    def RemoveNiece(self, element: Any) -> None:
        self.RemoveNieceInternal(element)
        element.RemoveAunt(self)

    def AddNieceInternal(self, element: Any) -> None:
        raise NotImplementedError

    def RemoveNieceInternal(self, element: Any) -> None:
        raise NotImplementedError


class REveAuntAsList(REveAunt):
    """``REveAuntAsList``: an aunt that keeps its nieces in a list."""

    def __init__(self) -> None:
        self.fNieces: list[Any] = []

    def HasNiece(self, element: Any) -> bool:
        return any(element is n for n in self.fNieces)

    def HasNieces(self) -> bool:
        return bool(self.fNieces)

    def AddNieceInternal(self, element: Any) -> None:
        self.fNieces.append(element)

    def RemoveNieceInternal(self, element: Any) -> None:
        self.fNieces = [n for n in self.fNieces if n is not element]

    def RemoveNieces(self) -> None:
        for element in self.fNieces:
            element.RemoveAunt(self)
        self.fNieces = []


def part_numbers(parts: Any) -> Any:
    """The numbers of an element's parts as the ``std::set<int>`` a macro's method is given."""
    made = _part_set()()
    made._assign(int(i) for i in parts)
    return made


@cache
def _part_set() -> type:
    """``std::set<int>``, with the assignment a set held by an element needs: in place."""
    from ..stl import std

    class PartSet(std.set["int"]):  # type: ignore[misc, name-defined]
        def _assign(self, numbers: Any) -> None:
            kept = list(numbers)
            self.clear()
            for number in kept:
                self.insert(number)

    return PartSet


class REveSecondarySelectable:
    """``REveSecondarySelectable``: an element whose parts - points, towers - are selected one
    by one, each by its number."""

    fAlwaysSecSelect = False

    def GetAlwaysSecSelect(self) -> bool:
        return self.fAlwaysSecSelect

    def SetAlwaysSecSelect(self, on: Any) -> None:
        self.fAlwaysSecSelect = bool(on)

    def _parts(self, which: str) -> Any:
        """The set of parts chosen, the C++ ``std::set`` a macro iterates and assigns."""
        if which not in self.__dict__:
            self.__dict__[which] = _part_set()()
        return self.__dict__[which]

    def choose(self, numbers: Any) -> None:
        """Have those parts, and no others, be the ones selected."""
        self.RefSelectedSet()._assign(numbers)

    def RefSelectedSet(self) -> Any:
        return self._parts("fSelectedSet")

    def RefHighlightedSet(self) -> Any:
        return self._parts("fHighlightedSet")
