"""``TClassMenuItem`` and the list of them a class keeps: what a right click on an object offers.

``TClass::GetMenuList`` is one item at first, which stands for every function ROOT's headers
mark for a menu; ``MakeCustomMenuList`` writes them out one by one (:mod:`.menulists`), and a
macro adds its own, renames them or takes them away. No menu is opened here, so the list is
what a macro made of it and nothing more - which is what it is in ROOT without a window.
"""

from __future__ import annotations

from typing import Any

from .collections import TList
from .guienums import SCOPED, values
from .menulists import entries
from .objects import TObject

__all__ = ["TClassMenuItem"]


class TClassMenuItem(TObject):
    """One line of a class's menu: a function to call, a line between, or the standard ones."""

    EClassMenuItemType = int

    def __init__(self, kind: int = 0, parent: Any = None, title: Any = "", function: Any = "",
                 called: Any = None, args: Any = "", position: int = -1,
                 of_itself: bool = False) -> None:  # fmt: skip
        super().__init__()
        self._kind, self._parent, self._toggled = int(kind), parent, False
        self._title, self._self = str(title), bool(of_itself)
        self.SetCall(called, function, args, position)

    def SetCall(self, called: Any, function: Any, args: Any = "", position: int = 0) -> None:
        """``SetCall(obj, method, args, selfobjposition)``: what choosing it calls, and which of
        its arguments - counted from one - is the object the menu was opened on."""
        self._called = called or None  # a macro writes the null pointer as 0
        self._function, self._args, self._position = str(function), str(args), int(position)

    def GetTitle(self) -> str:
        return self._title

    def SetTitle(self, title: Any = "") -> None:
        self._title = str(title)

    def GetFunctionName(self) -> str:
        return self._function

    def GetArgs(self) -> str:
        """``GetArgs``: its arguments' types, with commas between."""
        return self._args

    def GetCalledObject(self) -> Any:
        return self._called

    def GetType(self) -> int:
        """``GetType``: ``kPopupUserFunction``, ``kPopupSeparator`` or ``kPopupStandardList``."""
        return self._kind

    def SetType(self, kind: int) -> None:
        self._kind = int(kind)

    def GetSelfObjectPos(self) -> int:
        return self._position

    def IsCallSelf(self) -> bool:
        """``IsCallSelf``: is it called on the object the menu was opened on?"""
        return self._self

    def SetSelf(self, of_itself: bool) -> None:
        self._self = bool(of_itself)

    def IsToggle(self) -> bool:
        return self._toggled

    def SetToggle(self, toggled: bool = True) -> None:
        self._toggled = bool(toggled)

    def IsSeparator(self) -> bool:
        return self._kind == SEPARATOR

    def IsStandardList(self) -> bool:
        return self._kind == STANDARD


_NUMBERS = {one: number for listed in SCOPED["TClassMenuItem"].values()
            for one, number in values(listed).items()}  # fmt: skip
for _name, _number in _NUMBERS.items():
    setattr(TClassMenuItem, _name, _number)
#: The two kinds of item that call nothing: a line between others, and ROOT's standard menu.
SEPARATOR, STANDARD = _NUMBERS["kPopupSeparator"], _NUMBERS["kPopupStandardList"]


#: The menu of every class that was asked for one, by its name: a class has one, however many
#: ``TClass`` are made of it.
_MENUS: dict[str, TList] = {}


def menu_of(owner: Any) -> TList:
    """``TClass::GetMenuList``: the class's items, at first the one standing for ROOT's menu."""
    name = owner.GetName()
    if name not in _MENUS:
        _MENUS[name] = TList()
        _MENUS[name].Add(TClassMenuItem(STANDARD, owner))
    return _MENUS[name]


def write_out(owner: Any) -> None:
    """``TClass::MakeCustomMenuList``: every function of ``owner``'s menu in its list, instead of
    what was there, with a separator before those of each class that marks them."""
    listed, menu = entries(owner.GetName()), menu_of(owner)
    menu.Clear()
    marks = None
    for one in listed:
        if one.owner != marks:
            menu.Add(TClassMenuItem(SEPARATOR, owner))
            marks = one.owner
        item = TClassMenuItem(0, owner, one.name, one.name, None, one.args, -1, True)
        item.SetToggle(one.toggled)
        menu.Add(item)
