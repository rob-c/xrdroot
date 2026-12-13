"""How big ROOT makes its buttons, labels and bars, where every word is five pixels wide.

Each is as large as what it says and the room around that, which is different for each and is
ROOT's here. A picture is one pixel by one in batch mode, whichever it is, so a button that shows
one is as big as its border. What is made of several frames is in :mod:`.guiholders`.
"""

from __future__ import annotations

from typing import Any

from ...gui.arrange import Pair
from ...gui.plaintext import HEIGHT, WIDTH, block
from .guiplaces import _Frame, _pair, _sized, _whole

__all__: list[str] = []

#: How wide and how high every picture is with no window system to load one.
PICTURE = 1
#: How thick sliders and scroll bars are.
SLIDER, SCROLL = 24, 16


class _Told(_Frame):
    """A frame with words in it: how they are measured, and the margins round them."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._wrap = -1
        #: Left, right, top and bottom.
        self._margins = (0, 0, 0, 0)

    def _words(self) -> Pair:
        """The width and height of what it says."""
        return block(self._text, self._wrap)

    def SetMargins(self, left: int = 0, right: int = 0, top: int = 0, bottom: int = 0) -> None:
        self._margins = (int(left), int(right), int(top), int(bottom))

    def SetWrapLength(self, length: int) -> None:
        """``SetWrapLength``: how wide its words may be before they go on to another line."""
        self._wrap = int(length)

    def GetWrapLength(self) -> int:
        return self._wrap

    def _around(self, across: int, down: int) -> Pair:
        """The words, their margins, and so much more, where it keeps no size of its own."""
        (width, height), (left, right, top, bottom) = self._words(), self._margins
        return self._keeping(width + left + right + across, height + top + bottom + down)


class _LabelSize(_Told):
    """``TGLabel``."""

    STYLED = 2

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = self._wants()

    def _wants(self) -> Pair:
        return self._around(0, 1)


class _TextButtonSize(_Told):
    """``TGTextButton``, which is the size of its words until it is laid out."""

    STYLED = 3
    #: What is across and down besides its words.
    BORDER = (8, 7)

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = self._words()

    def _wants(self) -> Pair:
        return self._around(*self.BORDER)


class _CheckSize(_TextButtonSize):
    """``TGCheckButton``: a picture before its words, and nothing but that without any."""

    #: The room between the picture and the words.
    BETWEEN = 9

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = self._wants()

    def _wants(self) -> Pair:
        width, height = self._words()
        return self._keeping(width + PICTURE + self.BETWEEN if width else PICTURE, height + 2)


class _RadioSize(_CheckSize):
    """``TGRadioButton``."""

    BETWEEN = 10


class _ColorSize(_CheckSize):
    """``TGColorSelect``: a patch of a colour, always as big."""

    def _wants(self) -> Pair:
        return self._keeping(43, 21)


class _PictureSize(_Frame):
    """``TGPictureButton``: a picture within three borders."""

    STYLED = 2

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = PICTURE + 3 * self._edge + 1, PICTURE + 3 * self._edge


class _EntrySize(_Frame):
    """``TGTextEntry``: as it is made and then as it is told to be, not as what it says."""

    STYLED = 3

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = WIDTH + 8, HEIGHT + 7
        self._told = (0, 0)

    def SetDefaultSize(self, width: int, height: int) -> None:
        """``SetDefaultSize``: what it would like to be, 0 for the size it has."""
        self._told = _pair(width, height)

    def _wants(self) -> Pair:
        width, height = self._told
        return self._keeping(width or self._width, height or self._height)


class _SliderSize(_Frame):
    """``TGSlider`` and ``TGDoubleSlider``: so long, and as thick as any other."""

    STYLED = 3
    #: Is it up and down?
    UPRIGHT = False
    #: How much longer ``Resize`` makes it than it is asked to.
    ENDS = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        long = (*_sized(given[1:2]), 1)[0]
        self._width, self._height = (SLIDER, long) if self.UPRIGHT else (long, SLIDER)

    def _wants(self) -> Pair:
        return (SLIDER, self._height) if self.UPRIGHT else (self._width, SLIDER)

    def Resize(self, width: Any = 0, height: Any = 0) -> None:
        """``Resize``: ROOT's adds the room for the ends of the slider to the length."""
        size = list(_pair(width, height))
        own = (self._width, self._height)
        size[self.UPRIGHT] = (size[self.UPRIGHT] or own[self.UPRIGHT]) + self.ENDS
        super().Resize(*size)


class _SliderAcross(_SliderSize):
    ENDS = 16


class _SliderUpright(_SliderSize):
    UPRIGHT, ENDS = True, 16


class _DoubleUpright(_SliderSize):
    UPRIGHT = True


class _ProgressSize(_Frame):
    """``TGProgressBar``: as long as it is told, and as thick as its kind or as it is told."""

    UPRIGHT = False
    #: How thick the plain kind is and the one with a border.
    KINDS = (16, 24)

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        numbers = _whole(given[1:])
        # (type, length) is told from (width, height) by a type being 0 or 1, as no width is
        if len(numbers) > 1 and numbers[0] in (0, 1):
            thick, long = self.KINDS[numbers[0]], numbers[1]
        elif self.UPRIGHT:
            thick, long = (*numbers[:2], *(24, 4)[len(numbers) :])[:2]
        else:
            long, thick = (*numbers[:2], *(4, 24)[len(numbers) :])[:2]
        self._thick = thick
        self._width, self._height = (thick, long) if self.UPRIGHT else (long, thick)

    def _wants(self) -> Pair:
        return (self._thick, self._height) if self.UPRIGHT else (self._width, self._thick)


class _ProgressUpright(_ProgressSize):
    UPRIGHT = True


class _IconSize(_Frame):
    """``TGIcon``: its picture's size, when it is asked for one."""

    def _wants(self) -> Pair:
        return PICTURE, PICTURE


class _LineSize(_Frame):
    """``TGTextLBEntry``: a line of a list."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width, self._height = self._wants()

    def _wants(self) -> Pair:
        return WIDTH, HEIGHT + 1


class _TitleSize(_Frame):
    """``TGMenuTitle``: a menu's name in a menu bar."""

    def __init__(self, parent: Any = None, text: Any = "", menu: Any = None, *given: Any) -> None:
        super().__init__(parent, *given)
        self._text, self._menu = str(text), menu
        self._width, self._height = WIDTH + 8, HEIGHT + 7

    def GetName(self) -> str:
        return self._text

    def GetMenu(self) -> Any:
        return self._menu


class _ScrollBar(_Frame):
    """``TGScrollBar``: what there is to see, how much of it is seen, and from where."""

    #: 0 for one across and 1 for one that is up and down.
    WAY = 0

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        long = (self._width, self._height)[self.WAY]
        self._range = max(long - 2 * SCROLL, 1)
        self._page, self._at = self._range >> 1, 0

    def _wants(self) -> Pair:
        return (SCROLL, self._height) if self.WAY else (self._width, SCROLL)

    @staticmethod
    def GetScrollBarWidth() -> int:
        return SCROLL

    def GetRange(self) -> int:
        return self._range

    def GetPageSize(self) -> int:
        return self._page

    def GetPosition(self) -> int:
        return self._at

    def SetRange(self, length: int, page: int) -> None:
        """``SetRange(range, page)``: how much there is and how much of it is seen at once."""
        self._range, self._page = max(int(length), 1), max(int(page), 0)
        self.SetPosition(self._at)

    def SetPosition(self, position: int) -> None:
        """``SetPosition``: from where, which is no further than leaves a page to see. The frame
        it scrolls is told by a message through the window system, so here it stays."""
        self._at = min(max(int(position), 0), self._range - self._page)


class _ScrollUpright(_ScrollBar):
    WAY = 1


class _Grip(_Frame):
    """``TGDockButton``: what a dockable frame is dragged off by."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._width = 10


class _Fold(_Grip):
    """``TGDockHideButton``: what folds one away."""

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        self._height = 8


class _TabSize(_Frame):
    """``TGTabElement``: the name of a page, over it."""

    def __init__(self, parent: Any = None, text: Any = "", *given: Any) -> None:
        super().__init__(parent, *given)
        self._text, self._edge, self._closes = str(text), 0, False
        self._width, self._height = self._wants()

    def ShowClose(self, on: bool = True) -> None:
        self._closes = bool(on)

    def IsCloseShown(self) -> bool:
        return self._closes

    def GetString(self) -> str:
        return self._text

    def SetText(self, text: Any) -> None:
        self._text = str(text)

    def _wants(self) -> Pair:
        return max(WIDTH + (30 if self._closes else 12), 45), HEIGHT + 6


#: What each does over being recorded, by ROOT's name.
SIZES: dict[str, type] = {
    "TGLabel": _LabelSize,
    "TGTextButton": _TextButtonSize,
    "TGCheckButton": _CheckSize,
    "TGRadioButton": _RadioSize,
    "TGColorSelect": _ColorSize,
    "TGPictureButton": _PictureSize,
    "TGTextEntry": _EntrySize,
    "TGHSlider": _SliderAcross,
    "TGVSlider": _SliderUpright,
    "TGDoubleHSlider": _SliderSize,
    "TGDoubleVSlider": _DoubleUpright,
    "TGHProgressBar": _ProgressSize,
    "TGVProgressBar": _ProgressUpright,
    "TGIcon": _IconSize,
    "TGTextLBEntry": _LineSize,
    "TGMenuTitle": _TitleSize,
    "TGScrollBar": _ScrollBar,
    "TGVScrollBar": _ScrollUpright,
    "TGDockButton": _Grip,
    "TGDockHideButton": _Fold,
    "TGTabElement": _TabSize,
}
