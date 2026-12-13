"""ROOT's windows, buttons and layouts, built and recorded as batch mode builds them.

With ``-b`` ROOT still makes every frame a macro asks for, over a window system that does
nothing: no window opens, nothing is clicked, and the macro goes on to its end. So here. Each
class is ROOT's - made from the same ones, with the same member functions, which
:mod:`.guimethods` lists - and keeps what it is told: a ``Set`` is what its ``Get`` answers,
and an action is written down in ``calls``. What a macro reads back to go on with - the canvas
in a frame, the entry in a number's, the tab just added - is made as ROOT makes it.

What depends on drawing is not made up. Nothing is laid out, for that needs the fonts of a
window system, so a frame's default size is the one it was given; a picture from ROOT's
``icons`` directory is not found, which is ROOT's null pointer; and the rest is refused.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from ...errors import UnsupportedFeatureError
from .guienums import SCOPED, values
from .guimethods import CLASSES
from .guirecords import _Widget
from .refs import store
from .strings import TString

__all__ = list(CLASSES)


def _whole(given: tuple[Any, ...]) -> list[int]:
    """The whole numbers among what a frame was made with: its width, height and options."""
    return [int(one) for one in given if isinstance(one, int) and not isinstance(one, bool)]


class _Dimension:
    """``TGDimension(w, h)``: a size, its members ROOT's."""

    def __init__(self, width: Any = 0, height: Any = 0) -> None:
        super().__init__(width, height)  # type: ignore[call-arg]
        self.fWidth, self.fHeight = int(width), int(height)


class _Words(str):
    """A label's or a button's text, which ROOT hands back as a ``TGString`` of its own."""

    def GetString(self) -> str:
        return str(self)

    Data = GetString

    def GetLength(self) -> int:
        return len(self)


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


class _Frame(_Widget):
    """What a frame does besides being recorded: its size and its options."""

    #: The options ROOT's constructor gives the class when the macro gives none, and those it
    #: adds to either.
    OPTIONS, ADDED = 0, 0
    #: Are its width, height and options what it is given after its parent?
    SIZED = False
    #: Which of the whole numbers it is given after its parent is its own, if any is.
    NUMBERED = -1

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        numbers = _whole(given[1:])
        self._id = numbers[self.NUMBERED] if len(numbers) > self.NUMBERED >= 0 else -1
        numbers = numbers if self.SIZED else []
        self._width, self._height = (*numbers[:2], 0, 0)[:2]
        options = numbers[2] if len(numbers) > 2 else self.OPTIONS
        self._kept = {"Options": options | self.ADDED}

    def WidgetId(self) -> int:
        """``WidgetId``: the number a macro gave it, to know it by when it is clicked."""
        return self._id

    def ChangeOptions(self, options: int) -> None:
        self._kept["Options"] = int(options)

    def Resize(self, width: Any = 0, height: Any = 0) -> None:
        """``Resize(w, h)``, or of a ``TGDimension``: the size it answers with from now on."""
        if isinstance(width, _Dimension):
            width, height = width.fWidth, width.fHeight
        self._width, self._height = int(width), int(height)

    def MoveResize(self, x: int, y: int, width: int = 0, height: int = 0) -> None:
        del x, y
        self.Resize(width, height)

    def GetDefaultWidth(self) -> int:
        return self._width

    def GetDefaultHeight(self) -> int:
        return self._height

    def GetDefaultSize(self) -> Any:
        """``GetDefaultSize``: the size it was given, since there are no fonts to lay it out by."""
        return globals()["TGDimension"](self._width, self._height)

    GetSize = GetDefaultSize

    def GetPicture(self) -> None:
        """``GetPicture``: the null pointer, of a picture ROOT's ``icons`` would have had."""

    def Print(self, option: Any = "") -> None:
        """Refused: it prints where each frame was laid out."""
        raise UnsupportedFeatureError(
            f"{self.ClassName}::Print lists where each frame was laid out, and xrdroot records "
            f"the frames a macro makes without laying them out, which needs a window system's "
            f"fonts; its list of frames says what was put in it"
        )


class _Sized(_Frame):
    """A frame given its width, height and options straight after its parent."""

    SIZED = True


class _Worded(_Frame):
    """A label: its text, which its parent or a font may come with."""

    def GetText(self) -> Any:
        return _Words(self._text)


class _Button(_Worded):
    """A button: its text less the mark of the key that presses it."""

    NUMBERED = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._text = _unmarked(self._text)

    def SetText(self, text: Any) -> None:
        self._text = _unmarked(str(text))


class _Group(_Frame):
    """``TGGroupFrame``: a frame with a title in its border."""

    def GetTitle(self) -> str:
        return self._text

    def SetTitle(self, title: Any = "") -> None:
        self._text = str(title)


class _Hot:
    """``TGHotString``: the text of a menu's entry, which a key chooses."""

    def __init__(self, text: Any = "") -> None:
        super().__init__(_unmarked(str(text)))  # type: ignore[call-arg]

    def GetString(self: Any) -> str:
        return str(self._text)

    Data = GetString

    def GetLength(self: Any) -> int:
        return len(self._text)


def _held(made: str) -> Callable[..., Any]:
    """A member function that answers the ``made`` this frame has in it, always the same one."""

    def get(self: Any, *given: Any) -> Any:
        del given
        parts = self.__dict__.setdefault("_parts", {})
        if made not in parts:
            parts[made] = globals()[made](self)
        return parts[made]

    return get


class _Embedded(_Frame):
    """``TRootEmbeddedCanvas``: a frame with a canvas in it, which is as real as any other."""

    def __init__(self, name: Any = None, *given: Any) -> None:
        super().__init__(name, *given)
        from ..graphics.canvas import TCanvas  # drawn above this, and wanted only here

        numbers = _whole(given)
        self._width, self._height = (*numbers[:2], 10, 10)[:2]
        made: Any = TCanvas
        self._canvas = made(str(name), self._width, self._height, 0) if name else None

    def AdoptCanvas(self, canvas: Any) -> None:
        self._canvas = canvas

    def GetCanvasWindowId(self) -> int:
        """``GetCanvasWindowId``: 0, the number of a window there is not."""
        return 0


class _Number(_Frame):
    """``TGNumberEntry`` and its field: a number, typed or set."""

    NUMBERED = 1

    def __init__(self, parent: Any = None, value: float = 0, *given: Any) -> None:
        super().__init__(parent, *given)
        #: The number, in a list its field has too.
        self._held = [value if isinstance(value, (int, float)) else 0]

    def SetNumber(self, value: float, *given: Any) -> None:
        del given
        self._held[0] = value

    SetIntNumber = SetHexNumber = SetNumber

    def GetNumber(self) -> float:
        return float(self._held[0])

    def GetIntNumber(self) -> int:
        return int(self._held[0])

    GetHexNumber = GetIntNumber

    def GetNumberEntry(self) -> Any:
        """``GetNumberEntry``: the field the number is typed in, which holds the same one."""
        field = _held("TGNumberEntryField")(self)
        field._held = self._held
        return field


class _Buffer:
    """``TGTextBuffer``: the text of an entry or a label."""

    def AddText(self: Any, at: int, text: Any, length: int | None = None) -> None:
        """``AddText(pos, text)``: the text put in at ``pos``."""
        self._text = self._text[:at] + str(text)[:length] + self._text[at:]

    def RemoveText(self: Any, at: int, length: int) -> None:
        self._text = self._text[:at] + self._text[at + length :]

    def Clear(self: Any) -> None:
        self._text = ""

    def GetString(self: Any) -> str:
        return str(self._text)

    def GetTextLength(self: Any) -> int:
        return len(self._text)


class _Entry(_Frame):
    """``TGTextEntry``: the text in it, kept in the buffer it was made with or its own."""

    NUMBERED = 0

    def __init__(self, parent: Any = None, *given: Any) -> None:
        super().__init__(parent, *given)
        own: Any = next((one for one in given if isinstance(one, _Buffer)), None)
        self._buffer = own if own is not None else globals()["TGTextBuffer"](self._text)

    def GetBuffer(self) -> Any:
        return self._buffer

    def SetText(self, text: Any, emit: bool = True) -> None:
        del emit
        self._buffer.SetText(str(text))

    def GetText(self) -> str:
        return str(self._buffer.GetText())

    def GetDisplayText(self) -> TString:
        return TString(self.GetText())

    def AppendText(self, text: Any) -> None:
        self._buffer.AddText(self._buffer.GetTextLength(), text)


class _Slider(_Frame):
    """``TGSlider``: its range, which is as long as it is to begin with, and where it stands."""

    NUMBERED = 2

    def __init__(self, parent: Any = None, length: int = 1, *given: Any) -> None:
        super().__init__(parent, length, *given)
        self._ends, self._value = (0, int(length)), int(length) // 2

    def SetRange(self, low: int, high: int) -> None:
        self._ends = (int(low), int(high))

    def GetMinPosition(self) -> int:
        return self._ends[0]

    def GetMaxPosition(self) -> int:
        return self._ends[1]

    def SetPosition(self, position: int) -> None:
        self._value = position

    def GetPosition(self) -> int:
        return self._value


class _Double(_Frame):
    """``TGDoubleSlider``: a range within a range, its two ends set apart."""

    NUMBERED = 2

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._ends, self._marks = (0.0, 0.0), (0.0, 0.0)

    def SetRange(self, low: float, high: float) -> None:
        self._ends = (float(low), float(high))

    def SetPosition(self, low: float, high: float) -> None:
        self._marks = (float(low), float(high))

    def GetMinPosition(self) -> float:
        return self._marks[0]

    def GetMaxPosition(self) -> float:
        return self._marks[1]

    def GetPosition(self, low: Any, high: Any) -> None:
        """``GetPosition(min, max)``: its two ends, put in the two it is handed."""
        for held, mark in zip((low, high), self._marks, strict=True):
            store(held, mark)


class _Progress(_Frame):
    """``TGProgressBar``: how far between its ends something has got."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._ends, self._reached = (0.0, 100.0), 0.0

    def SetRange(self, low: float, high: float) -> None:
        self._ends = (float(low), float(high))

    def GetMin(self) -> float:
        return self._ends[0]

    def GetMax(self) -> float:
        return self._ends[1]

    def SetPosition(self, position: float) -> None:
        """``SetPosition``: how far, which is no further than either end."""
        self._reached = min(max(float(position), self._ends[0]), self._ends[1])

    def Increment(self, by: float) -> None:
        self.SetPosition(self._reached + by)

    def Reset(self) -> None:
        """``Reset``: to 0, wherever its ends are."""
        self._reached = 0.0

    def GetPosition(self) -> float:
        return self._reached


class _Tree(_Frame):
    """``TGListTree``: items, each under another or at the top."""

    def AddItem(self, parent: Any, text: Any, *given: Any) -> Any:
        """``AddItem(parent, text)``: the new item, under ``parent``."""
        item = globals()["TGListTreeItemStd"](str(text), *given)
        item._within, item._tops = parent or None, self._children
        (parent or self)._children.append(item)  # a macro writes the null pointer as 0
        return item

    def GetFirstItem(self) -> Any:
        return self._children[0] if self._children else None


class _Item(_Widget):
    """``TGListTreeItem``: one of them, and those under it."""

    #: The items at the top of its tree, which are beside it when it is one.
    _tops: list[Any]

    def GetParent(self) -> Any:
        """``GetParent``: the item it is under, the null pointer for one at the top."""
        return self._within

    def GetFirstChild(self) -> Any:
        return self._children[0] if self._children else None

    def _beside(self, step: int) -> Any:
        among = self._within._children if self._within is not None else self._tops
        at = among.index(self) + step
        return among[at] if 0 <= at < len(among) else None

    def GetNextSibling(self) -> Any:
        return self._beside(1)

    def GetPrevSibling(self) -> Any:
        return self._beside(-1)


class _Files:
    """``TGFileInfo``: what a file dialogue is told and what it answers, members ROOT's."""

    def __init__(self) -> None:
        super().__init__()
        self.fFilename = self.fIniDir = self.fFileTypes = self.fFileNamesList = None
        self.fFileTypeIdx, self.fOverwrite, self.fMultipleSelection = 0, False, False


class _Tab(_Frame):
    """``TGTab``: pages, each a frame added by name."""

    def AddTab(self, text: Any, *given: Any) -> Any:
        """``AddTab(text)``: the page, to put frames in."""
        del given
        page = globals()["TGCompositeFrame"](self, 10, 10)
        page.SetName(text)
        self._children.append(page)
        return page

    def GetTabContainer(self, which: Any) -> Any:
        """``GetTabContainer``: a page by its number or by its name."""
        pages = self._children
        if isinstance(which, int):
            return pages[which] if 0 <= which < len(pages) else None
        return next((page for page in pages if page.GetName() == str(which)), None)

    def GetNumberOfTabs(self) -> int:
        return len(self._children)

    def GetCurrent(self) -> int:
        return int(self._value)

    def SetTab(self, which: int, emit: bool = True) -> bool:
        del emit
        self._value = which
        return True


class _Bar(_Frame):
    """``TGMenuBar``: the menus added to it."""

    def AddPopup(self, name: Any, menu: Any = None, *given: Any) -> Any:
        """``AddPopup(name, menu, layout)``; or, without a menu, one made and handed back."""
        del given
        made = menu if isinstance(menu, _Widget) else globals()["TGPopupMenu"](self)
        made.SetName(_unmarked(str(name)))
        self._children.append(made)
        return made

    def GetPopup(self, name: Any) -> Any:
        """``GetPopup(name)``: the menu of that name, or the null pointer."""
        return next((one for one in self._children if one.GetName() == str(name)), None)


class _Holder(_Frame):
    """A frame with another in it that a macro asks for and adds to."""

    GetContainer = _held("TGCompositeFrame")


class _Windows(_Holder):
    """``TGMdiMainFrame``: windows within a window, listed in a menu of it."""

    GetWinListMenu = _held("TGPopupMenu")


class _Entries(_Frame):
    """``TGListBox``: lines, each with the number the macro chose, and the one selected."""

    NUMBERED = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._lines: dict[int, str] = {}
        self._chosen = -1

    def AddEntry(self, text: Any, number: int) -> None:
        self._lines[int(number)] = str(text)

    def RemoveEntry(self, number: int) -> None:
        self._lines.pop(int(number), None)

    def RemoveAll(self) -> None:
        self._lines.clear()

    def GetNumberOfEntries(self) -> int:
        return len(self._lines)

    def Select(self, number: int, on: bool = True) -> None:
        self._chosen = int(number) if on else -1

    def GetSelected(self) -> int:
        """``GetSelected``: the number of the line selected, -1 for none."""
        return self._chosen

    def FindEntry(self, text: Any) -> Any:
        """``FindEntry(text)``: the line that says so, or the null pointer."""
        found = (number for number, line in self._lines.items() if line == str(text))
        return next(map(self.GetEntry, found), None)

    def GetEntry(self, number: int) -> Any:
        """``GetEntry(id)``: the line of that number, as a ``TGTextLBEntry``."""
        if number not in self._lines:
            return None
        return globals()["TGTextLBEntry"](self, self._lines[number], number)

    def GetSelectedEntry(self) -> Any:
        return self.GetEntry(self._chosen)


class _Line(_Worded):
    """``TGTextLBEntry``: a line of a list."""

    def __init__(self, parent: Any = None, text: Any = "", number: int = -1, *given: Any) -> None:
        super().__init__(parent, str(text), *given)
        self._number = int(number)

    def EntryId(self) -> int:
        return self._number


class _Combo(_Entries):
    GetListBox = _held("TGListBox")
    GetTextEntry = _held("TGTextEntry")


class _Canvas(_Holder):
    """``TGCanvas``: a frame seen through a window smaller than it, which scrolls."""

    SIZED = True
    GetViewPort = _held("TGViewPort")


class _Map(_Frame):
    """``TGImageMap``: regions of a picture, each with a menu of its own by its number."""

    def CreatePopup(self, region: int) -> Any:
        """``CreatePopup(id)``: the menu of the region ``id``, made the first time."""
        menus = self.__dict__.setdefault("_menus", {})
        if region not in menus:
            menus[region] = globals()["TGPopupMenu"](self)
        return menus[region]

    def GetPopup(self, region: int) -> Any:
        """``GetPopup(id)``: the region's menu, or the null pointer."""
        return self.__dict__.get("_menus", {}).get(region)


class _Recordings(_Widget):
    """``TRecorder``: a session's clicks, written to a file and played again."""

    def Replay(self, *given: Any) -> Any:
        """Refused: it plays clicks and keys into windows."""
        raise UnsupportedFeatureError(
            "TRecorder::Replay plays recorded clicks and keys into ROOT's windows, and "
            "xrdroot.pyroot opens none of them; run the macro that was recorded instead"
        )


class _Font(_Widget):
    """``TGFont``: a font asked for by name, of a window system there is not."""

    def GetFontStruct(self) -> int:
        """``GetFontStruct``: 0, the number of a font that is not loaded."""
        return 0

    GetFontHandle = GetFontStruct


#: What a class does that ROOT's own does, over being recorded; a class after it in
#: :data:`CLASSES` that is made from it does the same.
BEHAVIOUR: dict[str, type] = {
    "TGDimension": _Dimension,
    "TGFrame": _Frame,
    "TGButton": _Button,
    "TGLabel": _Worded,
    "TGHotString": _Hot,
    "TGCompositeFrame": _Sized,
    "TGCanvas": _Canvas,
    "TGTab": _Tab,
    "TRootEmbeddedCanvas": _Embedded,
    "TGNumberEntry": _Number,
    "TGNumberEntryField": _Number,
    "TGTextBuffer": _Buffer,
    "TGTextEntry": _Entry,
    "TGSlider": _Slider,
    "TGDoubleSlider": _Double,
    "TGProgressBar": _Progress,
    "TGListTree": _Tree,
    "TGListTreeItem": _Item,
    "TGFileInfo": _Files,
    "TGMenuBar": _Bar,
    "TGMdiMainFrame": _Windows,
    "TGDockableFrame": _Holder,
    "TGImageMap": _Map,
    "TGFont": _Font,
    "TRecorder": _Recordings,
    "TGComboBox": _Combo,
    "TGListBox": _Entries,
    "TGTextLBEntry": _Line,
    "TGGroupFrame": _Group,
}


#: The options of a class made with none, and those its constructor adds to any it is given,
#: where they are not its base's: what ``GetOptions`` answers in ROOT of each.
OPTIONS: dict[str, tuple[int, int]] = {
    "TGMainFrame": (0x2, 0x1),
    "TGTransientFrame": (0x2, 0x801),
    "TGHorizontalFrame": (0, 0x4),
    "TGVerticalFrame": (0, 0x2),
    "TGGroupFrame": (0x2, 0),
    "TGTextButton": (0x10, 0),
    "TGPictureButton": (0x10, 0),
    "TGCheckButton": (0, 0),
    "TGTextEntry": (0x408, 0),
    "TGMenuBar": (0x14, 0),
    "TGHSlider": (0x4, 0),
    "TGDoubleHSlider": (0x4, 0),
    "TGVSlider": (0x2, 0),
    "TGDoubleVSlider": (0x2, 0),
    "TGToolBar": (0x4, 0),
    "TGShutter": (0x8, 0),
    "TGListBox": (0x8, 0),
    "TGComboBox": (0x40C, 0),
    "TGCanvas": (0x8, 0),
    "TGPopupMenu": (0x400, 0),
    "TGStatusBar": (0xC, 0),
    "TGProgressBar": (0x408, 0),
    "TGView": (0x8, 0),
}


class _Recorder:
    """A member function of a recorded class. Some of ROOT's are static, as
    ``TGFrame::GetWhitePixel()``, and are asked of one that was told nothing."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __get__(self, window: Any, owner: Any = None) -> Callable[..., Any]:
        if window is None:  # not one of the class itself, which a macro may say ends with a call
            window = _Widget()
            window.ClassName = owner.__name__
        return partial(_Widget._asked, window, self._name)


def _enumerators(name: str) -> dict[str, Any]:
    """The enumerations ROOT's class declares, and every enumerator's number."""
    members: dict[str, Any] = {}
    for enumeration, listed in SCOPED.get(name, {}).items():
        members.update(values(listed))
        if enumeration:
            members[enumeration] = int
    return members


def _made_from(name: str) -> tuple[type, ...]:
    """The classes ``name`` is made from: ROOT's bases, after what it does over being recorded."""
    bases = tuple(globals()[base] for base in CLASSES[name][0].split()) or (_Widget,)
    return (BEHAVIOUR[name], *bases) if name in BEHAVIOUR else bases


def _window(name: str) -> type[_Widget]:
    """The class ``name``: made from ROOT's bases of it, with ROOT's member functions."""
    listed = CLASSES[name][1]
    bases = _made_from(name)
    members = _enumerators(name) | {"ClassName": name}
    if name in OPTIONS:
        members["OPTIONS"], members["ADDED"] = OPTIONS[name]
    members.update({one: _Recorder(one) for one in listed.split()
                    if not any(hasattr(base, one) for base in bases)})  # fmt: skip
    return type(name, bases, members)


for _name in CLASSES:
    globals()[_name] = _window(_name)
del _name
