"""``TPaletteAxis``: the scale of colours beside a histogram drawn ``COLZ``.

It is a pave, not an axis: the box the histogram's levels are painted up, with a ``TGaxis`` of
its own for the numbers. ROOT's painter makes one the first time it paints a histogram whose
option has a ``Z``, names it ``palette`` and keeps it first among the histogram's functions,
where a macro finds it to move it; one a macro puts there before is used in its place. Its
attributes are the histogram's z axis's, so setting them sets those.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, cast

from ..core.axes import TAxis
from .paves import TPave
from .style import gStyle
from .text import TGaxis

__all__ = ["TPaletteAxis"]

#: What a ``TGaxis`` takes of a ``TAxis``, and the name of its own setter for it.
IMPORTED = {
    "LabelColor": "LabelColor", "LabelFont": "LabelFont", "LabelOffset": "LabelOffset",
    "LabelSize": "LabelSize", "TitleOffset": "TitleOffset", "TitleSize": "TitleSize",
    "TitleColor": "TitleColor", "TitleFont": "TitleFont", "TickLength": "TickSize",
    "AxisColor": "LineColor", "Ndivisions": "Ndivisions",
}  # fmt: skip
#: The setters a palette hands to the histogram's z axis, or to its own axis without one.
HANDED = {f"Set{name}": f"Set{own}" for name, own in IMPORTED.items()}
HANDED["SetMaxDigits"] = "SetMaxDigits"


class TPaletteAxis(TPave):
    """``TPaletteAxis(x1, y1, x2, y2, h)``: the scale of ``h``, placed in the axes' units - or of
    the range ``(min, max)``, or with a ``TAxis``'s attributes, in place of ``h``."""

    classname = "TPaletteAxis"

    def __init__(self, x1: Any = None, y1: float = 0.0, x2: float = 0.0, y2: float = 0.0,
                 *graduated: Any) -> None:  # fmt: skip
        super().__init__(x1 or 0.0, y1, x2, y2)
        self._axis = TGaxis()
        self._axis.members.update(fWmax=0.0)
        self.members.update(fH=None, fLog=0, fName="" if x1 is None else "palette", fInit=0)
        if len(graduated) == 2:
            self._axis.members.update(fWmin=float(graduated[0]), fWmax=float(graduated[1]))
        elif graduated and isinstance(graduated[0], TAxis):
            _import(self._axis, graduated[0])
        elif graduated and graduated[0] is not None:
            self.members["fH"] = graduated[0]
            _import(self._axis, graduated[0].GetZaxis())

    def GetAxis(self) -> TGaxis:
        """The axis the numbers are drawn with."""
        return self._axis

    def GetHistogram(self) -> Any:
        """The histogram whose levels it shows, if it is one's."""
        return self.members["fH"]

    def SetHistogram(self, hist: Any) -> None:
        self.members["fH"] = hist

    def SetLog(self, log: int) -> None:
        """Whether the scale is logarithmic: ``2`` if it is, ``1`` if not, ``0`` as the pad's."""
        self.members["fLog"] = int(log)

    def GetLog(self) -> int:
        from . import gPad

        return int(self.members["fLog"]) - 1 if self.members["fLog"] else int(gPad.GetLogz())

    def GetBinColor(self, i: int, j: int) -> int:
        """The colour a bin of the histogram is drawn in."""
        hist = self.GetHistogram()
        return 0 if hist is None else self.GetValueColor(hist.GetBinContent(i, j))

    def GetValueColor(self, zc: float) -> int:
        """The colour a value is drawn in: its level's, as far along the palette as that is."""
        hist = self.GetHistogram()
        count = 0 if hist is None else abs(hist.GetContour())
        if not count:
            return 0
        low, high, log = hist.GetMinimum(), hist.GetMaximum(), bool(self.GetLog())
        if log:
            low = min(1.0, 0.001 * high) if low <= 0 else low
            low, high = math.log10(low), math.log10(high)
            zc = math.log10(zc) if hist.TestBit(1 << 10) else zc
        level = int(0.01 + (max(zc, low) - low) * count / (high - low))
        return int(gStyle.GetColorPalette(int((level + 0.99) * gStyle.GetNumberOfColors() / count)))

    def UnZoom(self) -> None:
        """Show the whole of the histogram's range again."""
        hist = self.GetHistogram()
        if hist is None:
            return
        hist.GetZaxis().SetRange(0, 0)
        if hist.GetDimension() == 2:
            hist.SetMinimum()
            hist.SetMaximum()

    def SetLineWidth(self, width: int) -> None:
        self._axis.SetLineWidth(width)

    def SetTitle(self, title: str = "") -> None:
        """The title of the numbers: the histogram's z axis's, or without one its own axis's."""
        hist = self.GetHistogram()
        (self._axis if hist is None else hist.GetZaxis()).SetTitle(title)

    def __getattr__(self, name: str) -> Callable[..., Any]:
        if name in HANDED and "_axis" in self.__dict__:
            hist = self.GetHistogram()
            if hist is None:
                return cast("Callable[..., Any]", getattr(self._axis, HANDED[name]))
            return cast("Callable[..., Any]", getattr(hist.GetZaxis(), name))
        return super().__getattr__(name)


def _import(axis: TGaxis, source: Any) -> None:
    """``TGaxis::ImportAxisAttributes``: ``source``'s look, title and divisions taken over."""
    for name, own in IMPORTED.items():
        getattr(axis, f"Set{own}")(getattr(source, f"Get{name}")())
    axis.SetTitle(source.GetTitle())
