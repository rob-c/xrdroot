"""ROOT's menus: the entries of a ``TGPopupMenu``, and the names of several in a ``TGMenuBar``.

An entry has a state - enabled, checked, hidden - that a macro sets and asks for, and a size the
menu is as large as all of them by. A bar too narrow for its menus puts the last of them in one
of its own, ``>>``, and takes them out again when it is made wider.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ...gui.plaintext import HEIGHT, WIDTH
from .collections import TList
from .guiholders import LEFT, RIGHT, TOP, _hints, _unmarked
from .guiplaces import MADE, _Composite, _Frame, _Place
from .guirecords import _Widget
from .guiwidgets import PICTURE

__all__: list[str] = []

#: ``kMenuEnableMask`` and the rest: the bits of an entry's state.
ENABLED, DEFAULT, CHECKED, RADIO, HIDDEN, RADIOED = 2, 4, 8, 16, 32, 64
#: ``EMenuEntryType``: the kinds of entry.
SEPARATOR, LABEL, ENTRY, POPUP = range(4)
#: The room for an entry's words and around them, and what a shortcut or the mark of a menu adds.
AROUND, SHORTCUT, MARK = WIDTH + 30, 10, 8
#: A menu's size with nothing in it, and how far apart its entries are.
EMPTY, GAP = (8, 6), 3


class _Entry:
    """``TGMenuEntry``: a line of a menu."""

    def __init__(self, kind: int = SEPARATOR, label: Any = None, number: int = -1) -> None:
        super().__init__()
        self.kind, self.number, self.status = kind, int(number), ENABLED
        words, _, short = str(label or "").partition("\t")
        self.words, self.shortcut = _unmarked(words), short
        self.menu: Any = None
        self.data: Any = None
        self.place, self.size = (2, 0), (0, 4 if kind == SEPARATOR else HEIGHT + GAP)

    def GetEntryId(self) -> int:
        return self.number

    def GetName(self) -> str:
        return self.words

    def GetLabel(self) -> Any:
        return MADE["TGHotString"](self.words)

    def GetShortcutText(self) -> Any:
        return self.shortcut or None

    GetShortcut = GetShortcutText

    def GetStatus(self) -> int:
        return self.status

    def GetType(self) -> int:
        return self.kind

    def GetPopup(self) -> Any:
        return self.menu

    def GetPic(self) -> None:
        """``GetPic``: the null pointer, of a picture ROOT's ``icons`` would have had."""

    def GetUserData(self) -> Any:
        return self.data

    def GetEx(self) -> int:
        return self.place[0]

    def GetEy(self) -> int:
        return self.place[1]

    def GetEw(self) -> int:
        return self.size[0]

    def GetEh(self) -> int:
        return self.size[1]


class _Menu(_Frame):
    """``TGPopupMenu``: entries, and as large as they are."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._edge = 3
        self._width = self._height = 10
        self._lines: list[Any] = []

    def _added(self, entry: Any, before: Any, wide: int) -> None:
        """An entry put in the menu, with ``wide`` besides its words and the room around them."""
        if entry.kind != SEPARATOR:
            entry.size = (wide + AROUND, entry.size[1])
        self._lines.insert(self._lines.index(before) if before else len(self._lines), entry)
        self._reposition()

    def _reposition(self) -> None:
        wide, down = EMPTY
        for entry in self._lines:
            if not entry.status & HIDDEN:
                entry.place = (2, down - 2)
                wide, down = max(wide, entry.size[0]), down + entry.size[1]
        self.Resize(wide, down)

    def AddEntry(self, text: Any, number: int = -1, data: Any = None, picture: Any = None,
                 before: Any = None) -> None:  # fmt: skip
        """``AddEntry("&Open\\tCtrl+O", id)``: a line to choose, with a key for it or not."""
        entry = MADE["TGMenuEntry"](ENTRY, text, number)
        entry.data = data or None
        wide = SHORTCUT if entry.shortcut else 0
        self._added(entry, before, wide + (PICTURE if picture else 0))

    def AddLabel(self, text: Any, picture: Any = None, before: Any = None) -> None:
        entry = MADE["TGMenuEntry"](LABEL, text)
        entry.status |= DEFAULT
        self._added(entry, before, PICTURE if picture else 0)

    def AddSeparator(self, before: Any = None) -> None:
        self._added(MADE["TGMenuEntry"](SEPARATOR), before, 0)

    def AddPopup(self, text: Any, menu: Any, before: Any = None, picture: Any = None) -> None:
        """``AddPopup(name, menu)``: another menu, that opens beside this one."""
        entry = MADE["TGMenuEntry"](POPUP, text, -2)
        entry.menu = menu
        self._children.append(menu)
        self._added(entry, before, PICTURE if picture else MARK)

    def GetListOfEntries(self) -> TList:
        listed = TList()
        for entry in self._lines:
            listed.Add(entry)
        return listed

    def GetEntry(self, which: Any) -> Any:
        """``GetEntry``: the first line of that number or that says so, or the null pointer."""
        if isinstance(which, int):
            return next((one for one in self._lines if one.number == which), None)
        return next((one for one in self._lines if one.words == str(which)), None)

    def DeleteEntry(self, which: Any) -> None:
        """``DeleteEntry``: a line gone, by its number or itself."""
        entry = self.GetEntry(which) if isinstance(which, int) else which
        if entry in self._lines:
            self._lines.remove(entry)
            self._reposition()

    def _mark(self, entry: Any, on: int = 0, off: int = 0) -> None:
        if entry is not None:
            entry.status = entry.status & ~off | on

    def HideEntry(self, number: int) -> None:
        self._mark(self.GetEntry(int(number)), HIDDEN, ENABLED)
        self._reposition()

    def EnableEntry(self, number: int) -> None:
        self._mark(self.GetEntry(int(number)), ENABLED, HIDDEN)
        self._reposition()

    def DisableEntry(self, number: int) -> None:
        self._mark(self.GetEntry(int(number)), off=ENABLED)

    def DefaultEntry(self, number: int) -> None:
        """``DefaultEntry``: the one line shown in bold."""
        for entry in self._lines:
            self._mark(entry, *((DEFAULT, 0) if entry.number == int(number) else (0, DEFAULT)))

    def CheckEntry(self, number: int) -> None:
        self._mark(self.GetEntry(int(number)), CHECKED)

    def UnCheckEntry(self, number: int) -> None:
        self._mark(self.GetEntry(int(number)), off=CHECKED)

    def UnCheckEntries(self) -> None:
        for entry in self._lines:
            self._mark(entry, off=CHECKED)

    def _of(self, data: Any) -> Any:
        return next((one for one in self._lines if one.data is data), None)

    def CheckEntryByData(self, data: Any) -> None:
        self._mark(self._of(data), CHECKED)

    def UnCheckEntryByData(self, data: Any) -> None:
        self._mark(self._of(data), off=CHECKED)

    def RCheckEntry(self, number: int, first: int, last: int) -> None:
        """``RCheckEntry``: the one of a range that is chosen, and none of the others."""
        for entry in self._lines:
            if entry.number == int(number):
                self._mark(entry, RADIO | RADIOED)
            elif int(first) <= entry.number <= int(last):
                self._mark(entry, RADIOED, RADIO)

    def _is(self, number: int, bit: int) -> bool:
        entry = self.GetEntry(int(number))
        return entry is not None and bool(entry.status & bit)

    def IsEntryEnabled(self, number: int) -> bool:
        return self._is(number, ENABLED)

    def IsEntryHidden(self, number: int) -> bool:
        return self._is(number, HIDDEN)

    def IsEntryChecked(self, number: int) -> bool:
        return self._is(number, CHECKED)

    def IsEntryRChecked(self, number: int) -> bool:
        return self._is(number, RADIO)


class _MenuBar(_Composite):
    """``TGMenuBar``: the names of menus, side by side."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        #: The menu of those there is no room for, with the hints and width each had in the bar.
        self._more = MADE["TGPopupMenu"](None)
        self._more.AddLabel("Hidden Menus")
        self._more.AddSeparator()
        self._out: list[tuple[Any, int]] = []

    def AddPopup(self, name: Any, menu: Any = None, hints: Any = None, *given: Any) -> Any:
        """``AddPopup(name, menu, hints, before)``; or ``AddPopup(name, left, right, top,
        bottom)``, whose menu is made here and handed back."""
        if isinstance(menu, _Widget):
            title = MADE["TGMenuTitle"](self, _unmarked(str(name)), menu)
            return self.AddTitle(title, hints, *given)
        pads = [int(one or 0) for one in (menu, hints, *given)]
        made = MADE["TGPopupMenu"](None)
        side = LEFT if pads[0] else RIGHT
        return self.AddTitle(MADE["TGMenuTitle"](self, _unmarked(str(name)), made),
                             _hints(TOP | side, *pads))  # fmt: skip

    def AddTitle(self, title: Any, hints: Any = None, before: Any = None) -> Any:
        """``AddTitle``: a name made already, before another menu's or after them all."""
        menu = title.GetMenu()
        menu.SetName(title.GetName())
        menus = self._menus()
        at = menus.index(before) if before in menus else len(menus)
        self._put(title, hints)
        self._elements.insert(at, self._elements.pop())
        self._children.append(menu)
        return menu

    def _menus(self) -> list[Any]:
        return [element.fFrame.GetMenu() for element in self._elements]

    def GetTitles(self) -> TList:
        listed = TList()
        for element in self._elements:
            listed.Add(element.fFrame)
        return listed

    def GetPopup(self, name: Any) -> Any:
        """``GetPopup(name)``: the menu of that name, or the null pointer."""
        return next((one.fFrame.GetMenu() for one in self._titled(name)), None)

    def _titled(self, name: Any) -> Iterable[Any]:
        return (one for one in self._elements if one.fFrame.GetName() == str(name))

    def RemovePopup(self, name: Any) -> Any:
        """``RemovePopup(name)``: the menu taken out of the bar, or the null pointer."""
        element = next(iter(self._titled(name)), None)
        if element is None:
            return None
        self._elements.remove(element)
        menu = element.fFrame.GetMenu()
        self._children[:] = [one for one in self._children if one is not menu]
        return menu

    def GetLastOnLeft(self) -> Any:
        """``GetLastOnLeft``: the first of those put on the right, or else the last of all."""
        right = (one for one in self._elements
                 if one.fLayout.GetLayoutHints() & RIGHT and one.fFrame.GetMenu() is not self._more)
        return next(right, self._elements[-1] if self._elements else None)

    def Layout(self, *given: Any) -> None:
        """``Layout``: those that fit, and a menu of those that do not."""
        self._put_away()
        self._bring_back()
        if not self._out:
            self.RemovePopup(">>")
        elif self._more not in self._menus():
            self.AddPopup(">>", self._more, _hints(TOP | RIGHT), self._menus()[0])
        self.MapSubwindows()
        super().Layout(*given)

    def _wide(self) -> int:
        return _Place(self).measure()[0]

    def _put_away(self) -> None:
        """Out of the bar and into the menu until there is room to spare."""
        if self._wide() <= self._width:
            return
        while self._wide() >= self._width and len(self._elements) > 1:
            element = self.GetLastOnLeft()
            title, hints = element.fFrame, element.fLayout
            wide = title.GetWidth() + hints.GetPadLeft() + hints.GetPadRight()
            self._out.append((hints, wide))
            self._more.AddPopup(title.GetName(), title.GetMenu())
            self.RemovePopup(title.GetName())

    def _bring_back(self) -> None:
        """Back into the bar, the last put away first, while there is room."""
        while self._out and self._wide() + self._out[-1][1] + self._spare() < self._width:
            hints, _ = self._out.pop()
            entry = self._more._lines[-1]
            last = self.GetLastOnLeft() if hints.GetLayoutHints() & RIGHT else None
            self._more.DeleteEntry(entry)
            self.AddPopup(entry.GetName(), entry.GetPopup(), hints,
                          last.fFrame.GetMenu() if last is not None else None)  # fmt: skip

    def _spare(self) -> int:
        """What ROOT wants besides: the ``>>`` goes from the bar with the last one out."""
        return 5 if len(self._out) > 1 else -7
