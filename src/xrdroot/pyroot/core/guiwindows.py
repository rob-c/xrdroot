"""ROOT's windows, buttons and layouts, built and recorded as batch mode builds them.

With ``-b`` ROOT still makes every frame a macro asks for, over a window system that does
nothing: no window opens, nothing is clicked, and the macro goes on to its end. So here. Each
class is ROOT's - made from the same ones, with the same member functions, which
:mod:`.guimethods` lists - and keeps what it is told: a ``Set`` is what its ``Get`` answers,
and an action is written down in ``calls``. What a macro reads back to go on with - the canvas
in a frame, the entry in a number's, the tab just added - is made as ROOT makes it.

A frame is as big and where batch mode puts it, which :mod:`.guiplaces` and :mod:`.guilayouts`
work out; how big each widget is and what it is made of is in :mod:`.guiwidgets`,
:mod:`.guiholders` and :mod:`.guimenus`. What depends on drawing is not made up: a picture from
ROOT's ``icons`` directory is not found, which is ROOT's null pointer, and the rest is refused.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from ...errors import UnsupportedFeatureError
from ...gui.plaintext import HEIGHT, WIDTH
from . import guiholders, guilayouts, guimenus, guipictures, guiwidgets
from .guienums import SCOPED, values
from .guiholders import _unmarked
from .guimethods import CLASSES
from .guiplaces import MADE, _Composite, _Dimension, _Element, _Frame
from .guirecords import _Widget
from .refs import store
from .strings import TString

__all__ = list(CLASSES)


class _Words(str):
    """A label's or a button's text, which ROOT hands back as a ``TGString`` of its own."""

    def GetString(self) -> str:
        return str(self)

    Data = GetString

    def GetLength(self) -> int:
        return len(self)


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
        if isinstance(self._within, guiholders._Buttons):
            self._within.Insert(self, self._id)

    def SetText(self, text: Any) -> None:
        self._text = _unmarked(str(text))


class _Group(_Frame):
    """``TGGroupFrame``: a frame with a title in its border, which is as high as a line of it."""

    STYLED = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._edge = HEIGHT + 1

    def ChangeOptions(self, options: int) -> None:
        """``ChangeOptions``: everything but the border, which is for the title."""
        edge = self._edge
        super().ChangeOptions(options)
        self._edge = edge

    def _wants(self) -> tuple[int, int]:
        width, height = super()._wants()
        return max(WIDTH + 24, width), height

    def GetTitle(self) -> str:
        return self._text

    def SetTitle(self, title: Any = "") -> None:
        self._text = str(title)


class _Unstyled:
    """A widget that is given no options, whatever else it is given."""

    STYLED = -1


class _String:
    """``TGString``: the text a widget is handed."""

    def GetString(self: Any) -> str:
        return str(self._text)

    Data = __str__ = GetString

    def GetLength(self: Any) -> int:
        return len(self._text)


class _Hot:
    """``TGHotString``: the text of a menu's entry, which a key chooses."""

    def __init__(self, text: Any = "") -> None:
        super().__init__(_unmarked(str(text)))  # type: ignore[call-arg]


def _held(made: str) -> Callable[..., Any]:
    """A member function that answers the ``made`` this frame has in it, always the same one."""

    def get(self: Any, *given: Any) -> Any:
        del given
        parts = self.__dict__.setdefault("_parts", {})
        if made not in parts:
            parts[made] = MADE[made](self)
        return parts[made]

    return get


class _NumberField:
    """``TGNumberEntry`` and its field: a number, typed or set."""

    _held: list[Any]

    def SetNumber(self, value: float, *given: Any) -> None:
        del given
        self._held[0] = value

    SetIntNumber = SetHexNumber = SetNumber

    def GetNumber(self) -> float:
        return float(self._held[0])

    def GetIntNumber(self) -> int:
        return int(self._held[0])

    GetHexNumber = GetIntNumber


class _Field(_Unstyled, _NumberField):
    """``TGNumberEntryField``: what the number is typed in."""

    def __init__(self, parent: Any = None, number: int = -1, value: float = 0,
                 *given: Any) -> None:  # fmt: skip
        super().__init__(parent, number, *given)  # type: ignore[call-arg]
        self._held = [value]


class _Embedded(guiholders._Canvas):
    """``TRootEmbeddedCanvas``: a frame with a canvas in it, which is as real as any other."""

    def __init__(self, name: Any = None, *given: Any) -> None:
        super().__init__(name, *given)
        from ..graphics.canvas import TCanvas  # drawn above this, and wanted only here

        made: Any = TCanvas
        self._canvas = made(str(name), self._width, self._height, 0) if name else None

        self._view.LISTED = False  # what ROOT puts in it belongs to the canvas

    def Layout(self, *given: Any) -> None:
        """``Layout``: nothing, for the canvas in it is as big as it is."""
        del given

    def AdoptCanvas(self, canvas: Any) -> None:
        self._canvas = canvas

    def GetCanvasWindowId(self) -> int:
        """``GetCanvasWindowId``: 0, the number of a window there is not."""
        return 0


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
        self._buffer = own if own is not None else MADE["TGTextBuffer"](self._text)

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

    def _wants(self) -> tuple[int, int]:
        """What it would like, which ROOT works out as it draws the items, and never does here."""
        return 1, 1

    def AddItem(self, parent: Any, text: Any, *given: Any) -> Any:
        """``AddItem(parent, text)``: the new item, under ``parent``."""
        item = MADE["TGListTreeItemStd"](str(text), *given)
        item._within, item._tops = parent or None, self._children
        (parent or self)._children.append(item)  # a macro writes the null pointer as 0
        return item

    def GetFirstItem(self) -> Any:
        return self._children[0] if self._children else None

    def OpenItem(self, item: Any) -> None:
        """``OpenItem``: those under it are shown."""
        if item:
            item.SetOpen(True)

    def CloseItem(self, item: Any) -> None:
        if item:
            item.SetOpen(False)

    def SetToolTipItem(self, item: Any, text: Any) -> None:
        """``SetToolTipItem``: what is said of it where the mouse rests."""
        if item:
            item.SetTipText(text)


class _Item(_Widget):
    """``TGListTreeItem``: one of them, and those under it."""

    #: The items at the top of its tree, which are beside it when it is one.
    _tops: list[Any]

    def __init__(self, text: Any = "", data: Any = None, *given: Any) -> None:
        super().__init__(text, *given)
        self._about, self._tip, self._opened = data or None, "", False
        #: ``kIsDNDSource`` and ``kIsDNDTarget``: may it be dragged, and may another be dropped
        #: on it?
        self._dragged, self._dropped = False, False

    def GetUserData(self) -> Any:
        return self._about

    def SetUserData(self, data: Any, own: bool = False) -> None:
        del own
        self._about = data

    def GetTipText(self) -> str:
        return self._tip

    def GetTipTextLength(self) -> int:
        return len(self._tip)

    def SetTipText(self, text: Any) -> None:
        self._tip = str(text)

    def IsOpen(self) -> bool:
        return self._opened

    def SetOpen(self, on: bool) -> None:
        self._opened = bool(on)

    def IsDNDSource(self) -> bool:
        return self._dragged

    def SetDNDSource(self, on: bool) -> None:
        self._dragged = bool(on)

    def IsDNDTarget(self) -> bool:
        return self._dropped

    def SetDNDTarget(self, on: bool) -> None:
        self._dropped = bool(on)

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


class _Line(_Worded):
    """``TGTextLBEntry``: a line of a list."""

    def __init__(self, parent: Any = None, text: Any = "", number: int = -1, *given: Any) -> None:
        super().__init__(parent, str(text), *given)
        self._number = int(number)

    def EntryId(self) -> int:
        return self._number


class _Windows(_Frame):
    """``TGMdiMainFrame``: windows within a window, listed in a menu of it."""

    GetWinListMenu = _held("TGPopupMenu")


class _Map(_Frame):
    """``TGImageMap``: regions of a picture, each with a menu of its own by its number."""

    def CreatePopup(self, region: int) -> Any:
        """``CreatePopup(id)``: the menu of the region ``id``, made the first time."""
        menus = self.__dict__.setdefault("_menus", {})
        if region not in menus:
            menus[region] = MADE["TGPopupMenu"](self)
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


#: What a class does that ROOT's own does, over being recorded, the first first; a class after it
#: in :data:`CLASSES` that is made from it does the same.
BEHAVIOUR: dict[str, tuple[type, ...]] = {
    **{name: (made,) for name, made in guilayouts.BEHAVIOUR.items()},
    **{name: (made,) for name, made in guiwidgets.SIZES.items()},
    **{name: (made,) for name, made in guipictures.PICTURES.items()},
    "TGDimension": (_Dimension,),
    "TGFrame": (_Frame,),
    "TGFrameElement": (_Element,),
    "TGButton": (_Button,),
    "TGLabel": (guiwidgets._LabelSize, _Worded),
    "TGString": (_String,),
    "TGHotString": (_Hot,),
    "TGCompositeFrame": (_Composite,),
    "TGViewPort": (guiholders._ViewPort,),
    "TGContainer": (guiholders._Container,),
    "TGCanvas": (guiholders._Canvas,),
    "TGTab": (guiholders._Tab,),
    "TGTabLayout": (guiholders._Own,),
    "TRootEmbeddedCanvas": (_Embedded,),
    "TGNumberEntry": (guiholders._NumberBox, _NumberField),
    "TGNumberEntryField": (_Field,),
    "TGNumberEntryLayout": (guiholders._Own,),
    "TGTextBuffer": (_Buffer,),
    "TGTextEntry": (guiwidgets._EntrySize, _Entry),
    "TGSlider": (_Slider,),
    "TGDoubleSlider": (_Double,),
    "TGProgressBar": (_Progress,),
    "TGListTree": (_Tree,),
    "TGListTreeItem": (_Item,),
    "TGFileInfo": (_Files,),
    "TGMenuEntry": (guimenus._Entry,),
    "TGPopupMenu": (guimenus._Menu,),
    "TGMenuBar": (guimenus._MenuBar,),
    "TGMdiMainFrame": (_Windows,),
    "TGDockableFrame": (guiholders._Dock,),
    "TGImageMap": (_Map,),
    "TGFont": (_Font,),
    "TRecorder": (_Recordings,),
    "TGLBContainer": (guiholders._Lines,),
    "TGComboBox": (guiholders._Combo,),
    "TGListBox": (guiholders._ListBox,),
    "TGTextLBEntry": (guiwidgets._LineSize, _Line),
    "TGGroupFrame": (_Group,),
    "TGButtonGroup": (guiholders._Buttons,),
    "TGHButtonGroup": (_Unstyled,),
    "TGVButtonGroup": (_Unstyled,),
    "TGStatusBar": (guiholders._Status,),
    "TGShutter": (guiholders._Shutter,),
    "TGShutterItem": (guiholders._ShutterItem,),
    "TGToolBar": (guiholders._Tools,),
    "ToolBarData_t": (guiholders._ToolData,),
    "TGTransientFrame": (guiholders._Over,),
}

#: The width and height of a class that is given its own after its parent, when it is given
#: none; ``None`` for one whose numbers there are something else. One made from
#: ``TGCompositeFrame`` that is not here is as that is, and any other frame has none.
SIZES: dict[str, tuple[int, int] | None] = {
    "TGFrame": (1, 1),
    "TGCompositeFrame": (1, 1),
    "TGCanvas": (1, 1),
    "TGIcon": (1, 1),
    "TGSplitter": (2, 4),
    "TGVSplitter": (4, 4),
    "TGHSplitter": (4, 4),
    "TGHorizontal3DLine": (4, 2),
    "TGVertical3DLine": (2, 4),
    "TGScrollBar": (1, 1),
    "TGHScrollBar": (4, 2),
    "TGVScrollBar": (2, 4),
    "TGScrollBarElement": (16, 16),
    "TGMenuBar": (60, 20),
    "TGStatusBar": (4, 2),
    "TRootEmbeddedCanvas": (10, 10),
    "TGGroupFrame": None,
    "TGNumberEntry": None,
    "TGListBox": None,
    "TGComboBox": None,
    "TGDockableFrame": None,
    "TGShutter": None,
    "TGShutterItem": None,
}

#: The classes that are made of what ROOT makes them of, so that ``Print`` may list it.
LISTED = frozenset(
    """TGFrame TGCompositeFrame TGHorizontalFrame TGVerticalFrame TGMainFrame TGTransientFrame
    TGGroupFrame TGButton TGTextButton TGCheckButton TGRadioButton TGPictureButton TGColorSelect
    TGLabel TGTextEntry TGNumberEntry TGNumberEntryField TGHorizontal3DLine TGVertical3DLine
    TGSplitter TGVSplitter TGHSplitter TGHSlider TGVSlider TGDoubleHSlider TGDoubleVSlider
    TGHProgressBar TGVProgressBar TGHScrollBar TGVScrollBar TGScrollBarElement TGIcon TGCanvas
    TRootEmbeddedCanvas TGViewPort TGContainer TGListTree TGLBContainer TGListBox TGComboBox
    TGTextLBEntry TGButtonGroup TGHButtonGroup TGVButtonGroup TGMenuBar TGMenuTitle TGPopupMenu
    TGDockableFrame TGDockButton TGDockHideButton TGTab TGTabElement TGStatusBar TGShutter
    TGShutterItem TGToolBar""".split()
)


#: The options of a class made with none, and those its constructor adds to any it is given,
#: where they are not its base's: what ``GetOptions`` answers in ROOT of each.
OPTIONS: dict[str, tuple[int, int]] = {
    "TGMainFrame": (0x2, 0x1),
    "TGTransientFrame": (0x2, 0x801),
    "TGHorizontalFrame": (0, 0x4),
    "TGVerticalFrame": (0, 0x2),
    "TGGroupFrame": (0x2, 0),
    "TGHButtonGroup": (0x4, 0),
    "TGVButtonGroup": (0x2, 0),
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
    bases = tuple(MADE[base] for base in CLASSES[name][0].split()) or (_Widget,)
    return (*BEHAVIOUR.get(name, ()), *bases)


def _window(name: str) -> type[_Widget]:
    """The class ``name``: made from ROOT's bases of it, with ROOT's member functions."""
    listed = CLASSES[name][1]
    bases = _made_from(name)
    members = _enumerators(name) | {"ClassName": name}
    if name in OPTIONS:
        members["OPTIONS"], members["ADDED"] = OPTIONS[name]
    if name in SIZES or "TGFrame" in CLASSES[name][0].split():
        members["SIZED"] = SIZES.get(name)
    members["LISTED"] = name in LISTED
    members.update({one: _Recorder(one) for one in listed.split()
                    if not any(hasattr(base, one) for base in bases)})  # fmt: skip
    return type(name, bases, members)


for _name in CLASSES:
    globals()[_name] = MADE[_name] = _window(_name)
del _name
