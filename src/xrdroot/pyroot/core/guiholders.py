"""ROOT's widgets that are made of others: each with the frames ROOT builds it of, in their places.

A list is a window over a longer frame and a scroll bar beside it, a tab is a row of names over
a page, a number is a field and two buttons. Those parts are what ``Print`` lists and what a
macro asks for by name, so they are made here as ROOT makes them and laid out as it lays them
out, each class in its own way where ROOT gives it no layout manager.
"""

from __future__ import annotations

from typing import Any

from ...gui.arrange import SANE, Pair, unsigned
from ...gui.plaintext import HEIGHT, WIDTH
from .guiplaces import (
    ACROSS,
    DOWN,
    FIXED_HEIGHT,
    FIXED_WIDTH,
    MADE,
    RAISED,
    _Composite,
    _Frame,
    _pair,
    _Place,
    _whole,
)
from .guirecords import _Widget
from .guiwidgets import SCROLL
from .messages import Error

__all__: list[str] = []

#: ROOT's layout hints, as ``TGLayoutHints`` is given them.
LEFT, RIGHT, TOP, WIDE, HIGH = 1, 4, 8, 64, 128


def _hints(flags: int, *pads: int) -> Any:
    return MADE["TGLayoutHints"](flags, *pads)


def _unmarked(text: str) -> str:
    """``"&Open"`` without the mark of the key that chooses it, up to which ``&&`` is one ``&`` to
    be read; what is after it is left as it is."""
    read, at = "", 0
    while (found := text.find("&", at)) >= 0:
        read += text[at:found]
        if text[found + 1 : found + 2] != "&":
            return read + text[found + 1 :]
        read, at = read + "&", found + 2
    return read + text[at:]


class _Own:
    """The layout manager of a class that lays itself out."""

    def __init__(self, main: Any = None) -> None:
        super().__init__(main)  # type: ignore[call-arg]
        self._main = main

    def Layout(self) -> None:
        self._main.Layout()

    def GetDefaultSize(self) -> Any:
        return self._main.GetDefaultSize()


class _ViewPort(_Composite):
    """``TGViewPort``: a window over a frame that may be larger than it."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._container: Any = None
        self._seen = [0, 0]

    def GetContainer(self) -> Any:
        return self._container

    def SetContainer(self, frame: Any) -> None:
        """``SetContainer``: the first frame it is given, until it is given the null pointer."""
        if not frame:
            self.RemoveFrame(self._container)
            self._container = None
        elif self._container is None:
            self._container = frame
            self.AddFrame(frame)

    def _moved(self, way: int, to: int) -> None:
        """The frame in it moved; but a ``TGContainer`` is drawn from further on instead."""
        if self._container is not None:
            self._seen[way] = int(to)
            if not isinstance(self._container, _Container):
                self._container.Move(*self._seen)

    def SetHPos(self, x: int) -> None:
        self._moved(0, x)

    def SetVPos(self, y: int) -> None:
        self._moved(1, y)

    def SetPos(self, x: int, y: int) -> None:
        self._moved(0, x)
        self._moved(1, y)

    def Layout(self, *given: Any) -> None:
        """``Layout``: nothing, for where the frame in it goes is for what scrolls it to say."""
        del given

    def GetHPos(self) -> int:
        return self._seen[0]

    def GetVPos(self) -> int:
        return self._seen[1]


class _Container(_Composite):
    """``TGContainer``: what a canvas scrolls over, put in the one it is made with."""

    def __init__(self, parent: Any = None, *given: Any) -> None:
        canvas = parent if isinstance(parent, _Canvas) else None
        if canvas is not None:
            given = (canvas.GetWidth(), canvas.GetHeight(), *given)
            parent = canvas.GetViewPort()
        super().__init__(parent, *given)
        if canvas is not None:
            canvas.SetContainer(self)


class _Canvas(_Frame):
    """``TGCanvas``: a frame seen through a window smaller than it, which scrolls."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        width, height = unsigned(self._width - 4), unsigned(self._height - 4)
        self._view = MADE["TGViewPort"](self, width, height)
        self._view.Move(self._edge, self._edge)
        self._bars = (
            MADE["TGHScrollBar"](self, width, SCROLL),
            MADE["TGVScrollBar"](self, SCROLL, height),
        )
        self._spare: Any = None
        #: ``kCanvasScrollBoth``: a bit for each way it may scroll.
        self._scrolls = 3

    def _ours(self) -> bool:
        """Is what it scrolls made here, as ROOT makes it, and so missed where there is none?"""
        return self.LISTED and bool(self._view.LISTED)

    def _complain(self, member: str) -> None:
        if self._ours():
            Error(f"TGCanvas::{member}", "no canvas container set yet")

    def GetViewPort(self) -> Any:
        return self._view

    def GetHScrollbar(self) -> Any:
        return self._bars[0]

    def GetVScrollbar(self) -> Any:
        return self._bars[1]

    def SetContainer(self, frame: Any) -> None:
        self._view.SetContainer(frame)
        self._children[:] = [frame] if frame else []

    def GetContainer(self) -> Any:
        """``GetContainer``: the frame it was given, or the null pointer. One of the classes
        whose own frames are not made here hands back one to put things in, as ROOT's would."""
        inside = self._view.GetContainer()
        if inside is None and not self._ours():
            self._spare = self._spare or MADE["TGCompositeFrame"](self)
            return self._spare
        return inside

    def AddFrame(self, frame: Any, hints: Any = None, *given: Any) -> Any:
        """``AddFrame``: to the frame it scrolls over."""
        del given
        inside = self._view.GetContainer()
        if isinstance(inside, _Composite):
            return inside.AddFrame(frame, hints)
        self._complain("AddFrame")
        return super().AddFrame(frame)

    def SetScrolling(self, ways: int) -> None:
        if int(ways) != self._scrolls:
            self._scrolls = int(ways)
            self.Layout()

    def GetScrolling(self) -> int:
        return self._scrolls

    def SetHsbPosition(self, position: int) -> None:
        """``SetHsbPosition``: back to the start, as ROOT goes when the bar is not on a screen."""
        del position
        self._view.SetHPos(0)

    def SetVsbPosition(self, position: int) -> None:
        del position
        self._view.SetVPos(0)

    def GetHsbPosition(self) -> int:
        """``GetHsbPosition``: 0, the place of a bar that is not on a screen."""
        return 0

    GetVsbPosition = GetHsbPosition

    def MapSubwindows(self) -> None:
        inside = self._view.GetContainer()
        if inside is not None:
            inside.MapSubwindows()
            self.Layout()
        else:
            self._complain("MapSubwindows")

    def Layout(self, *given: Any) -> None:
        """``Layout``: the frame in it as big as the window or as it needs to be, and a bar each
        way that it is bigger."""
        del given
        inside = self._view.GetContainer()
        if inside is None:
            self._complain("Layout")
            return
        keeps = tuple(
            inside.IsLayoutBroken() or bool(inside.GetOptions() & fixed)
            for fixed in (FIXED_WIDTH, FIXED_HEIGHT)
        )
        room = [unsigned(self._width - 2 * self._edge), unsigned(self._height - 2 * self._edge)]
        needs = self._needed(inside, keeps, room)
        self._view.MoveResize(self._edge, self._edge, *room)
        wanted = _Place(inside).measure()
        inside.SetWidth(0)  # so that it is laid out, whatever size it was
        height = inside.GetDefaultHeight() if keeps[1] else max(wanted[1], room[1])
        inside.Resize(wanted[0] if keeps[0] else max(wanted[0], room[0]), height)
        for way in (0, 1):
            (self._barred if needs[way] else self._bare)(way, inside, room)

    def _needed(self, inside: Any, keeps: tuple[bool, ...], room: list[int]) -> list[bool]:
        """The ways it needs a bar, the room made smaller by each it has."""
        needs, sets = [False, False], (inside.SetWidth, inside.SetHeight)
        for way in (0, 1):
            if not keeps[way]:
                sets[way](room[way])
        for way in (0, 1, 0):
            may = self._scrolls >> way & 1 and not needs[way]
            if may and _Place(inside).measure()[way] > room[way]:
                needs[way], other = True, 1 - way
                room[other] = room[other] - SCROLL if room[other] >= SCROLL else 10
                if not keeps[other]:
                    sets[other](room[other])
        return needs

    def _barred(self, way: int, inside: Any, room: list[int]) -> None:
        """A bar along one side, its range what there is to see that way."""
        far, bar = room[1 - way] + self._edge, self._bars[way]
        if way:
            bar.MoveResize(far, self._edge, SCROLL, room[1])
            bar.SetRange(inside.GetHeight(), self._view.GetHeight())
        else:
            bar.MoveResize(self._edge, far, room[0], SCROLL)
            bar.SetRange(inside.GetWidth(), self._view.GetWidth())

    def _bare(self, way: int, inside: Any, room: list[int]) -> None:
        del room
        self._bars[way].SetPosition(0)
        if inside.IsLayoutBroken():
            size = [inside.GetWidth(), inside.GetHeight()]
            size[way] = (self._view.GetWidth(), self._view.GetHeight())[way]
            inside.Resize(*size)


class _Tab(_Composite):
    """``TGTab``: pages, each a frame added by name, and the name of each over them."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._manager = MADE["TGTabLayout"](self)
        self._edge, self._tall, self._value = 2, HEIGHT + 6, 0
        self._frame = MADE["TGCompositeFrame"](
            self, self._width, unsigned(self._height - self._tall), DOWN | RAISED
        )
        self._put(self._frame)

    def GetContainer(self) -> Any:
        return self._frame

    def GetTabHeight(self) -> int:
        return self._tall

    def AddTab(self, text: Any, page: Any = None, *given: Any) -> Any:
        """``AddTab(text)``: the page, to put frames in; or one a macro made itself."""
        del given
        self._put(MADE["TGTabElement"](self, text))
        if not isinstance(page, _Frame):
            page = MADE["TGCompositeFrame"](self, self._width, unsigned(self._height - 21))
            page.SetName(text)
        self._put(page)
        self._children.append(page)
        return page

    def NewTab(self, text: Any = None) -> None:
        self.AddTab(text or f"tab{self.GetNumberOfTabs() + 1}")
        self.Layout()

    def _pairs(self) -> list[tuple[Any, Any]]:
        """The name and the page of each."""
        frames = [element.fFrame for element in self._elements[1:]]
        return list(zip(frames[::2], frames[1::2], strict=True))

    def _which(self, which: Any) -> int:
        """The number of a page, told by that or by its name; -1 for none there is."""
        if isinstance(which, int):
            return which if 0 <= which < len(self._children) else -1
        names = [name.GetString() for name, _ in self._pairs()]
        return names.index(str(which)) if str(which) in names else -1

    def GetTabContainer(self, which: Any) -> Any:
        """``GetTabContainer``: a page by its number or by its name."""
        at = self._which(which)
        return self._pairs()[at][1] if at >= 0 else None

    def GetTabTab(self, which: Any) -> Any:
        """``GetTabTab``: the name over a page, which is a frame of its own."""
        at = self._which(which)
        return self._pairs()[at][0] if at >= 0 else None

    def GetCurrentTab(self) -> Any:
        return self.GetTabTab(self._value)

    def GetCurrentContainer(self) -> Any:
        return self.GetTabContainer(self._value)

    def GetNumberOfTabs(self) -> int:
        return len(self._children)

    def GetCurrent(self) -> int:
        return int(self._value)

    def SetTab(self, which: Any, emit: bool = True) -> bool:
        """``SetTab``: the page shown, whose name stands out over the others'."""
        del emit
        at = self._which(which)
        if at >= 0:
            self._value = at
            self._headed()
        return at >= 0

    def RemoveTab(self, which: int = -1, kept: bool = True) -> None:
        """``RemoveTab``: the page of that number gone, or the one shown for -1."""
        del kept
        at = self._value if which < 0 else int(which)
        if at < len(self._children):
            for frame in self._pairs()[at]:
                self.RemoveFrame(frame)
            self._value = 0 if at == self._value else self._value - 1
        self.Layout()

    def SetText(self, text: Any) -> None:
        """``SetText``: the name of the page shown."""
        if self.GetCurrentTab() is not None:
            self.GetCurrentTab().SetText(text)
        self.Layout()

    def _headed(self) -> None:
        """The names in a row, the one of the page shown two pixels larger all round."""
        at = 2
        for number, (name, _) in enumerate(self._pairs()):
            width = name.GetDefaultWidth()
            if number == self._value:
                name.MoveResize(at - 2, 0, width + 3, self._tall + 1)
            else:
                name.MoveResize(at, 2, width, self._tall - 1)
            at += width

    def Layout(self, *given: Any) -> None:
        del given
        edge, down = self._edge, self._tall
        self._frame.MoveResize(0, down, self._width, unsigned(self._height - down))
        self._headed()
        room = unsigned(self._width - 2 * edge), unsigned(self._height - down - 2 * edge)
        sizes = [1 if one > SANE else one for one in room]
        for _, page in self._pairs():
            page.MoveResize(edge, down + edge, *sizes)
            page.Layout()

    def _wants(self) -> Pair:
        pairs = [(_Place(name).measure(), _Place(page).measure()) for name, page in self._pairs()]
        across = max([sum(name[0] for name, _ in pairs), *(page[0] for _, page in pairs)])
        down = max((page[1] for _, page in pairs), default=0)
        return across + 2 * self._edge, down + self._tall + 2 * self._edge


class _Lines(_Container):
    """``TGLBContainer``: the lines of a list, in the order of it."""

    def Layout(self, *given: Any) -> None:
        super().Layout(*given)
        window: Any = self._within
        _Frame.Resize(self, window.GetWidth(), self._height)


class _ListBox(_Composite):
    """``TGListBox``: lines, each with the number the macro chose, and the one selected."""

    NUMBERED, STYLED = 0, 1

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width = self._height = 10
        #: The height of the highest line, and is it to show only whole ones?
        self._high, self._whole = 1, True
        self._chosen: Any = None
        self._view = MADE["TGViewPort"](self, 6, 6)
        self._bar = MADE["TGVScrollBar"](self, SCROLL, 6)
        self._lines = MADE["TGLBContainer"](self._view, 10, 10, DOWN)
        self._view.SetContainer(self._lines)
        self._put(self._view)
        self._put(self._bar)

    def GetViewPort(self) -> Any:
        return self._view

    def GetContainer(self) -> Any:
        return self._lines

    def GetScrollBar(self) -> Any:
        return self._bar

    GetVScrollbar = GetScrollBar

    def GetItemVsize(self) -> int:
        return self._high

    def IntegralHeight(self, whole: bool) -> None:
        self._whole = bool(whole)

    def _entries(self) -> list[Any]:
        return [element.fFrame for element in self._lines._elements]

    def _new(self, text: Any, number: Any) -> tuple[Any, Any]:
        """A line to add and its hints, made of text or given as a line of the macro's own."""
        if isinstance(text, _Frame):
            hints = number if isinstance(number, _Widget) else None
        else:
            text = MADE["TGTextLBEntry"](self._lines, text, int(number))
            hints = _hints(WIDE | TOP)
        self._high = max(self._high, text.GetDefaultHeight())
        return text, hints

    def AddEntry(self, text: Any, number: Any = None) -> None:
        """``AddEntry(text, id)``; or, of a line made already, with its hints."""
        self._lines._put(*self._new(text, number))

    def NewEntry(self, text: Any = "Entry") -> None:
        """``NewEntry``: after the line selected, numbered after how many there are."""
        count, chosen = self.GetNumberOfEntries(), self.GetSelected()
        self.InsertEntry(text, count + 1, chosen if chosen >= 0 else -2)
        self.Layout()

    def _insert(self, at: int, text: Any, number: Any) -> None:
        """A line put in where the one of that place is, or at the end."""
        self._lines._put(*self._new(text, number))
        elements = self._lines._elements
        elements.insert(at, elements.pop())

    def AddEntrySort(self, text: Any, number: Any = None) -> None:
        """``AddEntrySort``: among the others by its number."""
        line: Any = text if isinstance(text, _Frame) else None
        own = line.EntryId() if line is not None else int(number)
        numbers = [one.EntryId() for one in self._entries()]
        self._insert(next((at for at, one in enumerate(numbers) if one > own), len(numbers)),
                     text, number)  # fmt: skip

    def InsertEntry(self, text: Any, number: Any, after: int) -> None:
        """``InsertEntry(text, id, after)``: after the line of that number, first of all for -1,
        or last where there is none of it."""
        numbers = [-1, *(one.EntryId() for one in self._entries())]
        at = numbers.index(int(after)) if int(after) in numbers else len(numbers)
        self._insert(at, text, number)

    def RemoveEntries(self, first: int, last: int) -> None:
        for entry in self._entries():
            if int(first) <= entry.EntryId() <= int(last):
                self._lines.RemoveFrame(entry)
                self._chosen = None if entry is self._chosen else self._chosen
        self.Layout()

    def RemoveEntry(self, number: int = -1) -> None:
        """``RemoveEntry``: the line of that number, or the one selected."""
        number = int(number) if int(number) >= 0 else self.GetSelected()
        self.RemoveEntries(number, number)

    def RemoveAll(self) -> None:
        self._chosen = None
        self._lines.RemoveAll()
        self.Layout()

    def GetNumberOfEntries(self) -> int:
        return len(self._entries())

    def Select(self, number: int, on: bool = True) -> Any:
        line = self.GetEntry(number)
        self._chosen = line if on else None
        return line

    def GetSelected(self) -> int:
        """``GetSelected``: the number of the line selected, -1 for none."""
        return int(self._chosen.EntryId()) if self._chosen is not None else -1

    def FindEntry(self, text: Any) -> Any:
        """``FindEntry(text)``: the line that says so, or the null pointer."""
        return next((one for one in self._entries() if str(one.GetText()) == str(text)), None)

    def GetEntry(self, number: int) -> Any:
        """``GetEntry(id)``: the line of that number, or the null pointer."""
        return next((one for one in self._entries() if one.EntryId() == int(number)), None)

    def GetSelectedEntry(self) -> Any:
        return self._chosen

    def _fitted(self, height: int) -> int:
        """``height`` less the part of a line at its end, and one line at least."""
        edge = 2 * self._edge
        if not self._whole:
            return height
        return max(self._high, unsigned(height - edge) // self._high * self._high) + edge

    def Resize(self, width: Any = 0, height: Any = 0) -> None:
        width, height = _pair(width, height)
        super().Resize(width, self._fitted(height))

    def MoveResize(self, x: int, y: int, width: Any = 0, height: Any = 0) -> None:
        width, height = _pair(width, height)
        super().MoveResize(x, y, width, self._fitted(height))

    def _wants(self) -> Pair:
        return self._width, self._fitted(self._height)

    def Layout(self, *given: Any) -> None:
        """``Layout``: its lines as wide as it is, less a bar where they are too many for it."""
        del given
        edge, lines = self._edge, self._lines
        width, height = unsigned(self._width - 2 * edge), unsigned(self._height - 2 * edge)
        lines._width, lines._height = width, height
        barred = lines.GetDefaultHeight() > height
        if barred:
            width = width - SCROLL if width >= SCROLL else 10
            lines._width = width
        self._view.MoveResize(edge, edge, width, height)
        lines.Layout()
        wanted = max(lines.GetDefaultHeight(), height)
        lines._height = 0  # so that it is laid out, whatever size it was
        lines.Resize(width, wanted)
        if barred:
            self._bar.MoveResize(width + edge, edge, SCROLL, height)
        else:
            self._bar.SetPosition(0)
        high = self._high
        self._bar.SetRange(-(-lines.GetHeight() // high), self._view.GetHeight() // high)


class _Combo(_Composite):
    """``TGComboBox``: the line chosen, and the list it is chosen from when that is opened."""

    STYLED = 1

    def __init__(self, parent: Any = None, *given: Any) -> None:
        super().__init__(parent, *given)
        self._width = self._height = 10
        numbers = _whole(given)
        self._id = numbers[0] if numbers else -1
        typed = bool(given) and not isinstance(given[0], int)
        self._box = MADE["TGListBox"](None, self._id, 0)
        self._box.Resize(100, 100)
        self._shown: Any = None
        self._says(typed, self._text)
        self._put(MADE["TGScrollBarElement"](self, SCROLL, SCROLL, RAISED), _hints(RIGHT | HIGH))

    def _says(self, typed: bool, text: str) -> None:
        """The field that shows what is chosen: one to type in, or a line of text."""
        self._typed = typed
        if self._shown is not None:
            self.RemoveFrame(self._shown)
        made = MADE["TGTextEntry" if typed else "TGTextLBEntry"]
        self._shown = made(self, text, self._id if typed else 0)
        self._put(self._shown, _hints(LEFT | HIGH | WIDE))

    def _wants(self) -> Pair:
        return self._width, self._height

    def EnableTextInput(self, on: bool) -> None:
        """``EnableTextInput``: may what is chosen be typed?"""
        if bool(on) != self._typed:
            self._says(bool(on), str(self._shown.GetText()))
        self.MapSubwindows()
        self.Layout()

    def IsTextInputEnabled(self) -> bool:
        return self._typed

    def GetTextEntry(self) -> Any:
        return self._shown if self._typed else None

    def GetListBox(self) -> Any:
        return self._box

    def AddEntry(self, text: Any, number: Any = None) -> None:
        """``AddEntry``: a line for the list; ROOT makes the box its default size at each."""
        self._box.AddEntry(text, number)
        self.Resize()

    def NewEntry(self, text: Any = "Entry") -> None:
        self._box.NewEntry(text)
        self.Resize()

    def InsertEntry(self, text: Any, number: Any, after: int) -> None:
        self._box.InsertEntry(text, number, after)
        self.Resize()

    def RemoveEntries(self, first: int, last: int) -> None:
        self._box.RemoveEntries(first, last)

    def RemoveEntry(self, number: int = -1) -> None:
        self._box.RemoveEntry(number)
        self.Resize()

    def RemoveAll(self) -> None:
        self._box.RemoveAll()
        self._shown.SetText("")

    def GetNumberOfEntries(self) -> int:
        return int(self._box.GetNumberOfEntries())

    def FindEntry(self, text: Any) -> Any:
        return self._box.FindEntry(text)

    def GetSelected(self) -> int:
        return int(self._box.GetSelected())

    def GetSelectedEntry(self) -> Any:
        return self._box.GetSelectedEntry()

    def Select(self, number: int, emit: bool = True) -> None:
        """``Select``: the line of that number chosen, and shown."""
        del emit
        if int(number) != self._box.GetSelected():
            line = self._box.Select(number)
            if line is not None:
                self._shown.SetText(str(line.GetText()))
                self.Layout()


class _NumberBox(_Composite):
    """``TGNumberEntry``: the field a number is typed in, and two buttons that step it."""

    NUMBERED = 1

    def __init__(self, parent: Any = None, value: float = 0, digits: int = 5,
                 *given: Any) -> None:  # fmt: skip
        super().__init__(parent, int(digits), *given)
        self._field = MADE["TGNumberEntryField"](self, self._id, value)
        #: The number, in a list its field has too.
        self._held = self._field._held
        self._manager = MADE["TGNumberEntryLayout"](self)
        self._steps = [MADE["TGPictureButton"](self, None, number) for number in (1, 2)]
        for part in (self._field, *self._steps):
            self._put(part)
        height = HEIGHT + 7
        self.Resize(WIDTH * abs(int(digits)) // 10 + 8 + 2 * height // 3, height)

    def GetNumberEntry(self) -> Any:
        """``GetNumberEntry``: the field the number is typed in, which holds the same one."""
        return self._field

    def GetButtonUp(self) -> Any:
        return self._steps[0]

    def GetButtonDown(self) -> Any:
        return self._steps[1]

    def _wants(self) -> Pair:
        return self._width, self._height

    def GetDefaultHeight(self) -> int:
        return int(self._field.GetDefaultHeight())

    def Layout(self, *given: Any) -> None:
        """``Layout``: the buttons one over the other at the end, or out of sight of a box that
        is too narrow for them."""
        del given
        width, height = self._width, self._height
        across, half = 2 * height // 3, height // 2
        fits = width > height
        at = width - across if fits else -1000
        self._field.MoveResize(0, 0, width - across if fits else width, height)
        self._steps[0].MoveResize(at, 0, across, half)
        self._steps[1].MoveResize(at, half, across, height - half)


class _Dock(_Composite):
    """``TGDockableFrame``: a frame with another in it that may be dragged off or folded away."""

    NUMBERED = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self.ChangeOptions(ACROSS)
        self._width = self._height = 10
        self._grips = MADE["TGCompositeFrame"](self, 10, 10, DOWN)
        self._fold = MADE["TGDockHideButton"](self._grips)
        self._drag = MADE["TGDockButton"](self._grips)
        self._grips._put(self._fold, _hints(TOP | LEFT))
        self._grips._put(self._drag, _hints(HIGH | LEFT))
        self._frame = MADE["TGCompositeFrame"](self, 10, 10)
        self._put(self._grips, _hints(HIGH | LEFT, 0, 2, 0, 0))
        self._put(self._frame, _hints(HIGH | WIDE))
        #: May it be folded away, and dragged off?
        self._folds, self._drags = True, True
        self.Resize(self.GetDefaultSize())

    def GetContainer(self) -> Any:
        return self._frame

    def AddFrame(self, frame: Any, hints: Any = None, *given: Any) -> Any:
        """``AddFrame``: to the frame in it."""
        del given
        self._children.append(frame)
        self._frame.AddFrame(frame, hints)
        self._frame.Layout()
        return frame

    def _enabled(self, button: Any, on: bool) -> None:
        (self._grips.ShowFrame if on else self._grips.HideFrame)(button)
        self.Layout()

    def EnableUndock(self, on: bool) -> None:
        self._drags = bool(on)
        self._enabled(self._drag, on)

    def EnableHide(self, on: bool) -> None:
        self._folds = bool(on)
        self._enabled(self._fold, on)

    def IsHidden(self) -> bool:
        return not self.IsVisible(self._frame)

    def HideContainer(self) -> None:
        """``HideContainer``: folded away, if it may be."""
        if self._folds and not self.IsHidden():
            self.HideFrame(self._frame)
            self._grips.HideFrame(self._drag)
            self._again()

    def ShowContainer(self) -> None:
        if self.IsHidden():
            self.ShowFrame(self._frame)
            if self._drags:
                self._grips.ShowFrame(self._drag)
            self._again()

    def _again(self) -> None:
        """What it is in laid out again, around the size it is now."""
        if isinstance(self._within, _Composite):
            self._within.Layout()


class _Buttons(_Composite):
    """``TGButtonGroup``: a frame that buttons made in it are added to."""

    def __init__(self, parent: Any = None, *given: Any) -> None:
        super().__init__(parent, *given)
        numbers = _whole(given)
        #: Each button's number, by which it is found again.
        self._numbers: dict[int, Any] = {}
        if given and isinstance(given[0], int) and len(numbers) > 1:
            self.SetLayoutManager(MADE["TGMatrixLayout"](self, *numbers[:4]))
        elif not self.GetOptions() & DOWN:
            self.SetLayoutManager(MADE["TGHorizontalLayout"](self))

    def Insert(self, button: Any, number: int = -1) -> int:
        """``Insert``: a button with the number it is to be found by, or the next there is."""
        self.Remove(button)
        number = len(self._numbers) + 1 if int(number) == -1 else int(number)
        self._numbers[number] = button
        self.AddFrame(button)
        return number

    def Remove(self, button: Any) -> None:
        self._numbers = {at: one for at, one in self._numbers.items() if one is not button}
        self.RemoveFrame(button)

    def GetButton(self, number: int) -> Any:
        return self._numbers.get(int(number))

    Find = GetButton

    def GetCount(self) -> int:
        return len(self._numbers)

    def SetLayoutHints(self, hints: Any, button: Any = None) -> None:
        """``SetLayoutHints``: of one button, or of them all."""
        for element in self._elements:
            if button is None or element.fFrame is button:
                element.fLayout = hints or _hints(LEFT | TOP)
        self.Layout()

    def Show(self, *given: Any) -> None:
        del given
        self.MapSubwindows()
        self.Resize()


class _Status(_Composite):
    """``TGStatusBar``: a line of text along the foot of a window, or several side by side."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._edge = 2
        self._says: list[str] = []
        self._parted(1, HEIGHT)
        self.Resize(self._width, HEIGHT + 5)

    def _parted(self, count: int, height: int) -> None:
        """So many parts of it, with nothing said in any."""
        self._says = [""] * count
        self._elements.clear()
        for _ in self._says:
            part = MADE["TGHorizontalFrame"](self, 5, 5)
            part.SetHeight(height)
            self._put(part)

    def SetParts(self, parts: Any, count: int | None = None) -> None:
        """``SetParts(parts, n)``: the share of each in hundredths; or, of a number alone, that
        many as wide as each other. The shares are for drawing, so none is kept here."""
        self._parted(int(parts if count is None else count), self._height)

    def GetBarPart(self, at: int) -> Any:
        return self._elements[int(at)].fFrame if 0 <= int(at) < len(self._elements) else None

    def SetText(self, text: Any, at: int = 0) -> None:
        if 0 <= int(at) < len(self._says):
            self._says[int(at)] = str(text)
            self._text = " ".join(self._says)

    AddText = SetText

    def GetText(self, at: int = 0) -> Any:
        if 0 <= int(at) < len(self._says):
            return self._says[int(at)]
        Error("TGStatusBar::GetText", f"partidx out of range (0,{len(self._says) - 1})")
        return None

    def _wants(self) -> Pair:
        highest = max(_Place(element.fFrame).measure()[1] for element in self._elements)
        return self._width, max(self._height, highest + 1)


class _Shutter(_Composite):
    """``TGShutter``: frames under one another, each behind a button, one of them open."""

    STYLED = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width = self._height = 10
        self._told, self._open = (0, 0), None

    def AddItem(self, item: Any) -> None:
        self.AddFrame(item, _hints(WIDE | HIGH))
        self._open = self._open or item

    def AddPage(self, name: Any) -> Any:
        """``AddPage(name)``: a new one, added and laid out with the others."""
        item = MADE["TGShutterItem"](self, name)
        self.AddItem(item)
        self.Layout()
        return item

    def GetItem(self, name: Any) -> Any:
        items = (element.fFrame for element in self._elements)
        return next((one for one in items if one.GetButton().GetText() == str(name)), None)

    def GetSelectedItem(self) -> Any:
        return self._open

    def SetSelectedItem(self, item: Any) -> None:
        """``SetSelectedItem``: the one that is open, or its name."""
        item = item if isinstance(item, _Frame) else self.GetItem(item)
        if item is not None:
            self._open = item
            self.Layout()

    def RemoveItem(self, name: Any) -> None:
        """``RemoveItem(name)``: one of them gone, but never the last."""
        item, items = self.GetItem(name), [element.fFrame for element in self._elements]
        if item is not None and len(items) > 1:
            at = items.index(item)
            if item is self._open:
                self.SetSelectedItem(items[at - 1 if at else 1])
            self.RemoveFrame(item)
            self.Layout()

    def RemovePage(self) -> None:
        if self._open is not None:
            self.RemoveItem(self._open.GetButton().GetText())

    def SetDefaultSize(self, width: int, height: int) -> None:
        self._told = _pair(width, height)

    def _wants(self) -> Pair:
        width, height = self._told
        return self._keeping(width or self._width, height or self._height)

    def Layout(self, *given: Any) -> None:
        """``Layout``: the buttons of them all, and what is left for the one that is open."""
        del given
        items = [element.fFrame for element in self._elements]
        edge = self._edge
        highs = [item.GetButton().GetDefaultHeight() for item in items]
        left, at = self._height - 2 * edge - sum(highs), edge
        for item, high in zip(items, highs, strict=True):
            opened = item is self._open
            if opened:
                item.GetCanvas().SetScrolling(2)
                item.ShowFrame(item.GetCanvas())
            size = left + high if opened else high
            item.MoveResize(edge, at, self._width - 2 * edge, size)
            if not opened:
                item.HideFrame(item.GetCanvas())
            at += size


class _ShutterItem(_Composite):
    """``TGShutterItem``: a button, and a frame that scrolls behind it."""

    NUMBERED, STYLED = 0, 1

    def __init__(self, parent: Any = None, name: Any = "", *given: Any) -> None:
        super().__init__(parent, *given)
        self._width = self._height = 10
        self._button = MADE["TGTextButton"](self, str(name), self._id)
        self._canvas = MADE["TGCanvas"](self, 10, 10, 0)
        self._frame = MADE["TGVerticalFrame"](self._canvas.GetViewPort(), 10, 10)
        self._canvas.SetContainer(self._frame)
        self._put(self._button, _hints(TOP | WIDE))
        self._put(self._canvas, _hints(HIGH | WIDE))
        self._children += [self._button, self._frame]

    def GetButton(self) -> Any:
        return self._button

    def GetContainer(self) -> Any:
        return self._frame


class _ToolData:
    """``ToolBarData_t``: what a button of a tool bar is made from, its members ROOT's."""

    def __init__(self, pixmap: Any = None, tip: Any = None, stays: bool = False, number: int = 0,
                 button: Any = None) -> None:  # fmt: skip
        super().__init__()
        self.fPixmap, self.fTipText, self.fStayDown = pixmap, tip, stays
        self.fId, self.fButton = number, button


class _Tools(_Composite):
    """``TGToolBar``: buttons with pictures, side by side."""

    def AddButton(self, window: Any, button: Any, gap: int = 0) -> Any:
        """``AddButton(window, data, spacing)``: a button made from what a ``ToolBarData_t`` says
        of it, or one made already."""
        del window
        if not isinstance(button, _Frame):
            data, button = button, MADE["TGPictureButton"](self, None, int(button.fId))
            data.fButton = button
        self.AddFrame(button, _hints(TOP | LEFT, int(gap), 0, 2, 2))
        return button


class _Over(_Composite):
    """``TGTransientFrame``: a window of another's."""

    def GetMain(self) -> Any:
        return next((one for one in self._given[1:] if isinstance(one, _Widget)), None)

    def CenterOnParent(self, croot: bool = True, where: int = 0) -> None:
        """``CenterOnParent``: over the window it is of. With no window system to say where that
        is, ROOT takes it to be at the corner of the screen, and keeps ten pixels from one edge
        of that and twenty from the other wherever it was asked to go."""
        del croot, where
        self.Move(10, 20)
