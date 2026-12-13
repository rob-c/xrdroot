"""ROOT's layout managers and hints: the names a macro calls over :mod:`xrdroot.gui.arrange`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...gui.arrange import Details, Grid, Hints, Line, Pair, Row, Rubber, Scaled, Slot, Tiles
from ...gui.cells import CellHints, Table, complaints
from ...gui.plaintext import HEIGHT, WIDTH
from .guiplaces import MADE
from .messages import Error

__all__: list[str] = []

#: The hints in the order ``TGLayoutHints::Print`` names them, each a bit higher than the last.
SAID = ("Left", "CenterX", "Right", "Top", "CenterY", "Bottom", "ExpandX", "ExpandY")

#: How big ``TGXYLayout`` takes a character to be: a tenth of what ten of them measure, which is
#: nothing where any text measures the same, and as high as one is above the line.
CHARACTER = (WIDTH // 10, HEIGHT // 2)


class _Hints:
    """``TGLayoutHints``: how a frame sits where it is added, and the space around it."""

    def __init__(self, flags: Any = 9, left: int = 0, right: int = 0, top: int = 0,
                 bottom: int = 0) -> None:  # fmt: skip
        super().__init__()
        #: What the arithmetic is done with.
        self.hints: Any = Hints(int(flags), int(left), int(right), int(top), int(bottom))

    def GetLayoutHints(self) -> int:
        return int(self.hints.flags)

    def SetLayoutHints(self, flags: int) -> None:
        self.hints.flags = int(flags)

    def GetPadLeft(self) -> int:
        return int(self.hints.left)

    def GetPadRight(self) -> int:
        return int(self.hints.right)

    def GetPadTop(self) -> int:
        return int(self.hints.top)

    def GetPadBottom(self) -> int:
        return int(self.hints.bottom)

    def SetPadLeft(self, left: int) -> None:
        self.hints.left = int(left)

    def SetPadRight(self, right: int) -> None:
        self.hints.right = int(right)

    def SetPadTop(self, top: int) -> None:
        self.hints.top = int(top)

    def SetPadBottom(self, bottom: int) -> None:
        self.hints.bottom = int(bottom)

    def Print(self, option: Any = "") -> None:
        """``Print``: the names of its hints, and the space to leave."""
        del option
        flags, own = self.hints.flags, self.hints
        names = [f"kLHints{name}" for bit, name in enumerate(SAID) if flags >> bit & 1]
        said = " | ".join(names if flags else ["kLHintsNoHints"])
        print(f"{said}, fPadtop={own.top}, fPadbottom={own.bottom}, "
              f"fPadleft={own.left}, fPadright={own.right}")  # fmt: skip


class _CellHints(_Hints):
    """``TGTableLayoutHints``: the lines of the table a frame lies between, before the rest."""

    def __init__(self, left: int, right: int, top: int, bottom: int, *given: Any) -> None:
        super().__init__(*given)
        own = self.hints
        self.hints = CellHints(own.flags, own.left, own.right, own.top, own.bottom,
                               ((int(left), int(right)), (int(top), int(bottom))))  # fmt: skip

    def GetAttachLeft(self) -> int:
        return int(self.hints.spans[0][0])

    def GetAttachRight(self) -> int:
        return int(self.hints.spans[0][1])

    def GetAttachTop(self) -> int:
        return int(self.hints.spans[1][0])

    def GetAttachBottom(self) -> int:
        return int(self.hints.spans[1][1])


class _SheetHints(_Hints):
    """``TGXYLayoutHints``: where a frame is and how big, in characters of the label's font."""

    def __init__(self, x: float, y: float, width: float, height: float, grows: int = 3) -> None:
        super().__init__(0)
        self.hints = Scaled(0, box=(float(x), float(y), float(width), float(height)),
                            grows=int(grows))  # fmt: skip

    def GetX(self) -> float:
        return float(self.hints.box[0])

    def GetY(self) -> float:
        return float(self.hints.box[1])

    def GetW(self) -> float:
        return float(self.hints.box[2])

    def GetH(self) -> float:
        return float(self.hints.box[3])

    def GetFlag(self) -> int:
        return int(self.hints.grows)

    def SetFlag(self, grows: int) -> None:
        self.hints.grows = int(grows)

    def _set(self, at: int, length: float) -> None:
        box = list(self.hints.box)
        box[at] = float(length)
        self.hints.box = tuple(box)

    def SetX(self, x: float) -> None:
        self._set(0, x)

    def SetY(self, y: float) -> None:
        self._set(1, y)

    def SetW(self, width: float) -> None:
        self._set(2, width)

    def SetH(self, height: float) -> None:
        self._set(3, height)


class _Inside:
    """The frame a layout manager works for, as :class:`xrdroot.gui.arrange.Host` has it."""

    def __init__(self, frame: Any) -> None:
        self.frame = frame

    def extent(self) -> Pair:
        return self.frame.GetWidth(), self.frame.GetHeight()

    def edge(self) -> int:
        return int(self.frame.GetBorderWidth())

    def options(self) -> int:
        return int(self.frame.GetOptions())

    def slots(self) -> list[Slot]:
        return list(self.frame.slots())


class _Manager:
    """``TGLayoutManager``: what puts the frames of one frame in their places."""

    _modified = True

    def IsModified(self) -> bool:
        return self._modified

    def SetModified(self, flag: bool = True) -> None:
        self._modified = bool(flag)


class _Ruled(_Manager):
    """One of ROOT's own, whose rule is made from what comes after the frame it is for."""

    RULE: Callable[..., Any]

    def __init__(self, main: Any, *given: Any) -> None:
        super().__init__(main, *given)  # type: ignore[call-arg]
        self._inside = _Inside(main)
        self._rule = type(self).RULE(self._inside, *given)

    def _places(self) -> list[tuple[int, int, int, int]]:
        frames = [element.fFrame for element in self._inside.frame._elements]
        return [(one.GetX(), one.GetY(), one.GetWidth(), one.GetHeight()) for one in frames]

    def Layout(self) -> None:
        """``Layout``: each in its place, with a note of whether any of them was not there."""
        were = self._places()
        self._rule.lay()
        self._modified = self._places() != were

    def GetDefaultSize(self) -> Any:
        return MADE["TGDimension"](*self._rule.size())


class _Tiled(_Ruled):
    """``TGTileLayout`` and the two made from it."""

    def SetModified(self, flag: bool = True) -> None:
        """``SetModified``: of no effect, for ROOT's tiles answer by a note of their own."""


class _Details(_Tiled):
    """``TGListDetailsLayout``, whose width may be said."""

    def SetDefaultWidth(self, width: int) -> None:
        self._rule.width = int(width)


class _Cells(_Ruled):
    """``TGTableLayout``, which says what is wrong with the hints of the frames in it."""

    def Layout(self) -> None:
        columns, rows = self._rule.columns, self._rule.rows
        said: list[str] = []
        for slot in self._inside.slots():
            if not isinstance(slot.hints, CellHints):
                Error("TGTableLayout::CheckSanity", "didn't get TGTableLayoutHints")
                return
            said += complaints(slot.hints, columns, rows)
        for words in [*said, f"errors in {columns} x {rows} table"] if said else []:
            Error("TGTableLayout::CheckSanity", words)
        super().Layout()


class _Sheet(_Ruled):
    """``TGXYLayout``: the frame it is for was sized in characters, and is made that many."""

    def __init__(self, main: Any, *given: Any) -> None:
        super().__init__(main, *given)
        main.Resize(main.GetWidth() * CHARACTER[0], main.GetHeight() * CHARACTER[1])


def _by(rule: Callable[..., Any], base: type = _Ruled) -> type:
    """What a manager does that lays out by ``rule``."""
    return type(base.__name__, (base,), {"RULE": staticmethod(rule)})


def _table(host: Any, rows: int, columns: int, even: bool = False, gap: int = 0,
           *given: Any) -> Table:  # fmt: skip
    return Table(host, int(rows), int(columns), bool(even), int(gap))


#: What each does over being recorded, by ROOT's name.
BEHAVIOUR: dict[str, type] = {
    "TGLayoutHints": _Hints,
    "TGTableLayoutHints": _CellHints,
    "TGXYLayoutHints": _SheetHints,
    "TGLayoutManager": _Manager,
    "TGVerticalLayout": _by(lambda host: Line(host, 1)),
    "TGHorizontalLayout": _by(lambda host: Line(host, 0)),
    "TGRowLayout": _by(lambda host, gap=0: Row(host, 0, gap)),
    "TGColumnLayout": _by(lambda host, gap=0: Row(host, 1, gap)),
    "TGMatrixLayout": _by(lambda host, *shape: Grid(host, *shape[:3])),
    "TGTileLayout": _by(lambda host, gap=0: Tiles(host, 0, gap), _Tiled),
    "TGListLayout": _by(lambda host, gap=0: Tiles(host, 1, gap), _Tiled),
    "TGListDetailsLayout": _by(lambda host, gap=0, width=0: Details(host, gap, width), _Details),
    "TGTableLayout": _by(_table, _Cells),
    "TGXYLayout": _by(lambda host: Rubber(host, CHARACTER), _Sheet),
}
