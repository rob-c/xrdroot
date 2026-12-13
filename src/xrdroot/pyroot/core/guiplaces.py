"""Where ROOT's frames are: their places, their sizes, and what ``Print`` lists of them.

Batch mode lays a macro's windows out all the same: every frame has a place in the one it is
in, worked out over a window system that measures any text as five pixels wide. These are the
frames that know theirs. The arithmetic is :mod:`xrdroot.gui.arrange`'s; here are ROOT's calls,
and when it lays out again, which shows in the numbers: ``Resize`` does nothing for a frame that
is already that size, and ``MoveResize`` always does.

A frame whose class is made of parts that are not modelled here is laid out around, as a frame
of the size it was given, and refused by ``Print``, which would have to say where they are.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ...errors import UnsupportedFeatureError
from ...gui.arrange import Hints, Pair, Slot, signed, unsigned
from .collections import TList
from .guirecords import _Widget
from .messages import Error

__all__: list[str] = []

#: Every recorded class by its name, put here as each is made, for a frame to make its parts of.
MADE: dict[str, Any] = {}

#: ROOT's frame options: the ways a border is drawn, and which way its frames go.
RAISED, SUNKEN, DOUBLE = 1 << 4, 1 << 3, 1 << 5
DOWN, ACROSS = 1 << 1, 1 << 2
#: A frame that keeps the width or the height it has.
FIXED_WIDTH, FIXED_HEIGHT = 1 << 7, 1 << 9
#: ``kIsVisible`` and ``kIsArranged``: what a frame's element says of it.
VISIBLE, ARRANGED = 1, 2


def _whole(given: tuple[Any, ...]) -> list[int]:
    """The whole numbers among what a frame was made with: its width, height and options."""
    return [int(one) for one in given if isinstance(one, int) and not isinstance(one, bool)]


def _sized(given: tuple[Any, ...]) -> list[int]:
    """Its numbers, where a width that C++ would cut to a whole one is cut to it."""
    return [
        int(one) for one in given if isinstance(one, (int, float)) and not isinstance(one, bool)
    ]


class _Dimension:
    """``TGDimension(w, h)``: a size, its members ROOT's."""

    def __init__(self, width: Any = 0, height: Any = 0) -> None:
        super().__init__(width, height)  # type: ignore[call-arg]
        self.fWidth, self.fHeight = int(width), int(height)


def _pair(width: Any, height: Any) -> Pair:
    """A size given as ROOT's overloads take one: two numbers, or a ``TGDimension``."""
    if isinstance(width, _Dimension):
        width, height = width.fWidth, width.fHeight
    return unsigned(int(width)), unsigned(int(height))


class _Place:
    """A frame as :mod:`xrdroot.gui.arrange` moves it: by ROOT's calls, which a macro's own class
    may have put others in place of."""

    def __init__(self, frame: Any) -> None:
        self._frame = frame

    def measure(self) -> Pair:
        return _pair(self._frame.GetDefaultSize(), None)

    def move(self, x: int, y: int) -> None:
        self._frame.Move(x, y)

    def place(self, x: int, y: int, width: int, height: int) -> None:
        self._frame.MoveResize(x, y, width, height)

    def settle(self) -> None:
        self._frame.Layout()

    def widen(self, width: int) -> None:
        self._frame.Resize(width, self.measure()[1])


class _Frame(_Widget):
    """What a frame does besides being recorded: its place, its size and its options."""

    #: The options ROOT's constructor gives the class when the macro gives none, and those it
    #: adds to either.
    OPTIONS, ADDED = 0, 0
    #: The width and height it is made with when it is given none after its parent; ``None`` for
    #: one whose numbers there are something else.
    SIZED: Pair | None = None
    #: Which of the whole numbers it is given after its parent is its own, and which its
    #: options, if any is.
    NUMBERED, STYLED = -1, -1
    #: Is everything in it where ROOT has it?
    LISTED = False

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        numbers, lengths = _whole(given[1:]), _sized(given[1:])
        self._id = numbers[self.NUMBERED] if len(numbers) > self.NUMBERED >= 0 else -1
        at = 2 if self.SIZED else self.STYLED
        options = lengths[at] if len(lengths) > at >= 0 else self.OPTIONS
        sizes = lengths if self.SIZED else []
        self._width, self._height = (*sizes[:2], *(self.SIZED or (1, 1))[len(sizes) :])[:2]
        #: The size the macro gave it, which is what a picture of it is drawn at.
        self._meant = (*sizes[:2], 0, 0)[:2]
        self._x, self._y, self._element, self._edge = 0, 0, None, 0
        self._kept = {"Options": 0}
        _Frame.ChangeOptions(self, (options | self.ADDED) & ~DOUBLE)

    def WidgetId(self) -> int:
        """``WidgetId``: the number a macro gave it, to know it by when it is clicked."""
        return self._id

    def ChangeOptions(self, options: int) -> None:
        """``ChangeOptions``: how it is drawn, which says how wide its border is."""
        was, now = self._kept["Options"], int(options)
        if (was ^ now) & (RAISED | SUNKEN | DOUBLE):
            self._edge = int(bool(now & (RAISED | SUNKEN)))
        self._kept["Options"] = now

    def GetBorderWidth(self) -> int:
        return self._edge

    def Resize(self, width: Any = 0, height: Any = 0) -> None:
        """``Resize(w, h)``, or of a ``TGDimension``: its default size where that is nothing."""
        size = _pair(width, height)
        if 0 not in size and size != _Place(self).measure():
            self._meant = size
        if size != (self._width, self._height):
            self._resized(*size)
            self.Layout()

    def SetSize(self, size: Any, height: Any = 0, *given: Any) -> None:
        """``SetSize``: the size it answers with from now on, with nothing laid out again."""
        del given
        self._width, self._height = self._meant = _pair(size, height)

    def _resized(self, width: int, height: int) -> None:
        wanted = _Place(self).measure()
        self._width, self._height = width or wanted[0], height or wanted[1]

    def MoveResize(self, x: int, y: int, width: Any = 0, height: Any = 0) -> None:
        self._x, self._y = signed(int(x)), signed(int(y))
        self._resized(*_pair(width, height))
        if isinstance(self._within, _Frame) and self._within.IsLayoutBroken():
            self._meant = (self._width, self._height)
        self.Layout()

    def Move(self, x: int, y: int, *given: Any) -> None:
        del given
        self._x, self._y = signed(int(x)), signed(int(y))

    def GetX(self) -> int:
        return self._x

    def GetY(self) -> int:
        return self._y

    def SetX(self, x: int) -> None:
        self._x = int(x)

    def SetY(self, y: int) -> None:
        self._y = int(y)

    def SetWidth(self, width: int) -> None:
        self._width = int(width)

    def SetHeight(self, height: int) -> None:
        self._height = int(height)

    def _wants(self) -> Pair:
        """The size it would like: ROOT's frame likes the one it has."""
        return self._width, self._height

    def _keeping(self, width: int, height: int) -> Pair:
        """A size it would like, but for what it was told to keep of the one it has."""
        options = self.GetOptions()
        return (
            self._width if options & FIXED_WIDTH else unsigned(width),
            self._height if options & FIXED_HEIGHT else unsigned(height),
        )

    def GetOptions(self) -> int:
        return int(self._kept["Options"])

    def GetDefaultSize(self) -> Any:
        return MADE["TGDimension"](*self._wants())

    def GetDefaultWidth(self) -> int:
        return _Place(self).measure()[0]

    def GetDefaultHeight(self) -> int:
        return _Place(self).measure()[1]

    def GetSize(self) -> Any:
        return MADE["TGDimension"](self._width, self._height)

    def IsLayoutBroken(self) -> bool:
        return False

    def IsComposite(self) -> bool:
        return False

    def GetFrameElement(self) -> Any:
        """``GetFrameElement``: what says where it is in the frame it was last added to."""
        return self._element

    def SetFrameElement(self, element: Any) -> None:
        self._element = element

    def MapSubwindows(self) -> None:
        """``MapSubwindows``: shows what is in it, which is nothing."""
        return None

    def GetPicture(self) -> None:
        """``GetPicture``: the null pointer, of a picture ROOT's ``icons`` would have had."""

    def _above(self) -> Iterator[Any]:
        """The windows it is in, from the nearest, less the screen."""
        one = self._within
        while isinstance(one, _Frame):
            yield one
            one = one._within

    def _line(self, option: str) -> str:
        """What ROOT lists of it: every window is number 0 with no window system to number it."""
        if not self.LISTED:
            raise UnsupportedFeatureError(
                f"{self.ClassName}::Print lists where every part of it was laid out, and xrdroot "
                f"makes a {self.ClassName} without the parts ROOT builds it of; print the frames "
                f"put in it instead"
            )
        return (
            f"{option}{self.ClassName}:\tid=0 parent=0 x={self._x} y={self._y} "
            f"w={self._width} h={self._height}"
        )

    def _listed(self, option: str) -> None:
        print(self._line(option))

    def Print(self, option: Any = "") -> None:
        """``Print``: where it is and how big; or, asked for the ``"tree"``, what it is in."""
        if "tree" not in str(option):
            self._listed(str(option))
            return
        print(f"{self.ClassName}:\t0")
        for above in self._above():
            print(f"\t{above.ClassName}:\t0")


class _Element:
    """``TGFrameElement``: a frame in another, with its hints and whether it is shown."""

    def __init__(self, frame: Any = None, hints: Any = None) -> None:
        super().__init__()
        self.fFrame, self.fLayout, self.fState = frame, hints, VISIBLE
        if isinstance(frame, _Frame):
            frame.SetFrameElement(self)

    def slot(self) -> Slot:
        hints = getattr(self.fLayout, "hints", None)
        return Slot(_Place(self.fFrame), hints or Hints(), bool(self.fState & VISIBLE))


class _Composite(_Frame):
    """``TGCompositeFrame``: a frame with others in it, where its layout manager puts them."""

    SIZED = (1, 1)

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        #: The elements of the frames in it, in the order they were added.
        self._elements: list[Any] = []
        self._broken = False
        way = "TGHorizontalLayout" if self.GetOptions() & ACROSS else "TGVerticalLayout"
        self._manager = MADE[way](self)

    def IsComposite(self) -> bool:
        return True

    def AddFrame(self, frame: Any, hints: Any = None, *given: Any) -> Any:
        """``AddFrame(frame, hints)``: to the left and at the top where it is given no hints."""
        del given
        super().AddFrame(frame)
        self._put(frame, hints)
        return frame

    def _put(self, frame: Any, hints: Any = None) -> None:
        """A frame laid out here, whether a macro added it or it is a part of this one."""
        if isinstance(frame, _Frame):
            self._elements.append(
                MADE["TGFrameElement"](frame, hints or MADE["TGLayoutHints"]())
            )
        else:  # one of Eve's, whose size is not known here: a list would be wrong of them all
            self.LISTED = False

    def FindFrameElement(self, frame: Any) -> Any:
        return next((one for one in self._elements if one.fFrame is frame), None)

    def GetList(self) -> TList:
        """``GetList``: the elements of the frames in it, as it has them now."""
        listed = TList()
        for element in self._elements:
            listed.Add(element)
        return listed

    def RemoveFrame(self, frame: Any) -> None:
        self._elements = [one for one in self._elements if one.fFrame is not frame]
        self._children[:] = [one for one in self._children if one is not frame]

    def RemoveAll(self) -> None:
        self._elements.clear()
        self._children.clear()

    Cleanup = RemoveAll

    def _show(self, frame: Any, state: int) -> None:
        element = self.FindFrameElement(frame)
        if element is not None:
            element.fState = state
            self.Layout()

    def HideFrame(self, frame: Any) -> None:
        self._show(frame, 0)

    def ShowFrame(self, frame: Any) -> None:
        self._show(frame, VISIBLE)

    def GetState(self, frame: Any = None) -> Any:
        """``GetState(frame)``: is a frame in it shown?"""
        element = self.FindFrameElement(frame)
        return element.fState if element is not None else 0 if frame else super().GetState()

    def IsVisible(self, frame: Any) -> bool:
        return bool(self.GetState(frame) & VISIBLE)

    def IsArranged(self, frame: Any) -> bool:
        return bool(self.GetState(frame) & ARRANGED)

    def MapSubwindows(self) -> None:
        """``MapSubwindows``: shows every frame in it, hidden or not, and those in them."""
        for element in self._elements:
            element.fFrame.MapSubwindows()
            element.fState |= VISIBLE

    def ChangeOptions(self, options: int) -> None:
        """``ChangeOptions``: one told which way its frames go is laid out anew, that way."""
        super().ChangeOptions(options)
        if int(options) & (ACROSS | DOWN):
            way = "TGHorizontalLayout" if int(options) & ACROSS else "TGVerticalLayout"
            self.SetLayoutManager(MADE[way](self))

    def SetLayoutManager(self, manager: Any = None, *given: Any) -> None:
        del given
        if manager:
            self._manager = manager
        else:
            where = f"{type(self).__name__}::SetLayoutManager"
            Error(where, "no layout manager specified")

    def GetLayoutManager(self) -> Any:
        return self._manager

    def SetLayoutBroken(self, on: bool = True) -> None:
        """``SetLayoutBroken``: its frames stay where the macro puts them."""
        self._broken = bool(on)

    def IsLayoutBroken(self) -> bool:
        return self._broken

    def Layout(self, *given: Any) -> None:
        del given
        if not self.IsLayoutBroken():
            self._manager.Layout()

    def _wants(self) -> Pair:
        if self.IsLayoutBroken():
            return super()._wants()
        return _pair(self._manager.GetDefaultSize(), None)

    def slots(self) -> list[Slot]:
        """The frames in it, as a layout manager arranges them."""
        return [element.slot() for element in self._elements]

    def _listed(self, option: str) -> None:
        super()._listed(option)
        for element in self._elements:
            element.fFrame.Print(f"{option}   ")
