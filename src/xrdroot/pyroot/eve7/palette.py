"""``REveRGBAPalette``: the colour a number is shown in, and what becomes of one out of range."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...eve.algebra import single
from ..graphics.colors import color_object
from ..graphics.style import gStyle
from .aunts import REveAuntAsList
from .base import accessors
from .element import REveElement

__all__ = ["REveRGBAPalette", "colored", "rgba_of"]

#: Red, green, blue and how opaque, each up to 255.
RGBA = tuple[int, int, int, int]


def _channels(color: int) -> list[float]:
    """A colour's red, green and blue, each up to 255; none where there is no such colour."""
    found = color_object(int(color))
    shares = (found.GetRed(), found.GetGreen(), found.GetBlue()) if found else (0.0, 0.0, 0.0)
    return [round(255 * x, 3) for x in shares]


def rgba_of(color: int, transparency: int = 0) -> RGBA:
    """A colour's four bytes; black where there is no such colour."""
    red, green, blue = (int(x) for x in _channels(color))
    return red, green, blue, 255 * (100 - int(transparency)) // 100


def colored(which: str, changed: Callable[[Any], None]) -> tuple[Any, Any, Any, Any]:
    """The getters and the setters of a colour that is kept as one of ROOT's and as four bytes:
    ``GetX``, ``GetXRGBA``, ``SetX`` and ``SetXRGBA``; ``changed`` is told of what was set."""
    member, bytes_member = f"f{which}Color", f"f{which}RGBA"

    def get(self: Any) -> int:
        return int(getattr(self, member))

    def get_bytes(self: Any) -> RGBA:
        made: RGBA = getattr(self, bytes_member)
        return made

    def put(self: Any, color: Any) -> None:
        setattr(self, member, int(color))
        setattr(self, bytes_member, rgba_of(color))
        changed(self)

    def put_bytes(self: Any, red: int, green: int, blue: int, alpha: int = 255) -> None:
        from ..graphics.colors import TColor

        setattr(self, member, TColor.GetColor(int(red), int(green), int(blue)))
        setattr(self, bytes_member, (int(red), int(green), int(blue), int(alpha)))
        changed(self)

    return get, get_bytes, put, put_bytes


def _colored(which: str) -> tuple[Any, Any, Any, Any]:
    """One of the colours beside the palette's own, which those that use the palette show."""
    return colored(which, lambda palette: palette.StampNieces())


@accessors(ShowDefValue=bool)
class REveRGBAPalette(REveAuntAsList, REveElement):
    """``REveRGBAPalette``: the style's palette over a range of whole numbers."""

    kLA_Cut, kLA_Mark, kLA_Clip, kLA_Wrap = range(4)

    def __init__(self, low: Any = 0, high: Any = None, interpolate: Any = True,
                 show_default: Any = True, fixed: Any = False) -> None:  # fmt: skip
        REveAuntAsList.__init__(self)
        REveElement.__init__(self, "RGBAPalette", "Palette")
        self.fLowLimit = self.fMinVal = int(low)
        self.fHighLimit, self.fMaxVal = (1024, 512) if high is None else (int(high), int(high))
        self.fInterpolate, self.fShowDefValue = bool(interpolate), bool(show_default)
        self.fFixColorRange = bool(fixed)
        self.fUnderflowAction, self.fOverflowAction = self.kLA_Cut, self.kLA_Clip
        self.fUIDoubleRep, self.fUIf, self.fUIc = False, 1.0, 0.0
        self.SetDefaultColor(0)
        self.SetUnderColor(1)
        self.SetOverColor(2)

    GetDefaultColor, GetDefaultRGBA, SetDefaultColor, SetDefaultColorRGBA = _colored("Default")
    GetUnderColor, GetUnderRGBA, SetUnderColor, SetUnderColorRGBA = _colored("Under")
    GetOverColor, GetOverRGBA, SetOverColor, SetOverColorRGBA = _colored("Over")

    def StampNieces(self) -> None:
        """``StampNieces``: what is drawn by the palette has changed with it."""
        self.StampObjProps()
        for element in self.fNieces:
            element.StampObjProps()

    # -- its range

    def GetMinVal(self) -> int:
        return self.fMinVal

    def GetMaxVal(self) -> int:
        return self.fMaxVal

    def GetLowLimit(self) -> int:
        return self.fLowLimit

    def GetHighLimit(self) -> int:
        return self.fHighLimit

    def SetLimits(self, low: Any, high: Any) -> None:
        """``SetLimits``: how far the range may go, which the range is kept within."""
        self.fLowLimit, self.fHighLimit = int(low), int(high)
        within = [min(max(x, self.fLowLimit), self.fHighLimit)
                  for x in (self.fMinVal, self.fMaxVal)]  # fmt: skip
        self.SetMinMax(*within)

    def SetLimitsScaleMinMax(self, low: Any, high: Any) -> None:
        """``SetLimitsScaleMinMax``: other limits, the range the same part of them."""
        scale = single((int(high) - int(low)) / (self.fHighLimit - self.fLowLimit))
        ends = [round((x - self.fLowLimit) * scale) + int(low) for x in (self.fMinVal,
                                                                         self.fMaxVal)]
        self.fLowLimit, self.fHighLimit = int(low), int(high)
        self.SetMinMax(*ends)

    def SetMinMax(self, low: Any, high: Any) -> None:
        self.fMinVal, self.fMaxVal = int(low), int(high)
        self.StampNieces()

    def SetMin(self, low: Any) -> None:
        self.SetMinMax(min(int(low), self.fMaxVal), self.fMaxVal)

    def SetMax(self, high: Any) -> None:
        self.SetMinMax(self.fMinVal, max(int(high), self.fMinVal))

    def GetInterpolate(self) -> bool:
        return self.fInterpolate

    def SetInterpolate(self, on: Any) -> None:
        self.fInterpolate = bool(on)
        self.StampNieces()

    def GetFixColorRange(self) -> bool:
        return self.fFixColorRange

    def SetFixColorRange(self, on: Any) -> None:
        self.fFixColorRange = bool(on)
        self.StampNieces()

    def GetUnderflowAction(self) -> int:
        return self.fUnderflowAction

    def SetUnderflowAction(self, action: int) -> None:
        self.fUnderflowAction = int(action)
        self.StampNieces()

    def GetOverflowAction(self) -> int:
        return self.fOverflowAction

    def SetOverflowAction(self, action: int) -> None:
        self.fOverflowAction = int(action)
        self.StampNieces()

    def GetUIDoubleRep(self) -> bool:
        return self.fUIDoubleRep

    def SetUIDoubleRep(self, on: Any, factor: Any = 1, offset: Any = 0) -> None:
        self.fUIDoubleRep = bool(on)
        self.fUIf, self.fUIc = (float(factor), float(offset)) if on else (1.0, 0.0)

    # -- its colours

    def WithinVisibleRange(self, value: int) -> bool:
        """``WithinVisibleRange``: is a digit of this value shown at all?"""
        if value < self.fMinVal:
            return self.fUnderflowAction != self.kLA_Cut
        return value <= self.fMaxVal or self.fOverflowAction != self.kLA_Cut

    def shows(self, value: int) -> bool:
        """Is a digit of this value drawn? Where one past an end is cut off, ROOT cuts off one
        at the end too, which ``WithinVisibleRange`` says is shown."""
        return ((value > self.fMinVal or self.fUnderflowAction != self.kLA_Cut)
                and (value < self.fMaxVal or self.fOverflowAction != self.kLA_Cut))

    def ColorFromValue(self, value: int) -> RGBA:
        """``ColorFromValue``: the colour of a value, one past an end marked by a colour of its
        own, taken for the end, or counted round from the other."""
        value = int(value)
        turns = self.fMaxVal - self.fMinVal + 1
        if value < self.fMinVal:
            if self.fUnderflowAction == self.kLA_Wrap:
                value = self.fMaxVal - (self.fMinVal - 1 - value) % turns
            elif self.fUnderflowAction != self.kLA_Clip:
                return self._edge("Under")
        elif value > self.fMaxVal:
            if self.fOverflowAction == self.kLA_Wrap:
                value = self.fMinVal + (value - 1 - self.fMaxVal) % turns
            elif self.fOverflowAction != self.kLA_Clip:
                return self._edge("Over")
        return self._shade(min(max(value, self.fMinVal), self.fMaxVal))

    def _edge(self, which: str) -> RGBA:
        """The colour that marks a value past an end."""
        made: RGBA = getattr(self, f"Get{which}RGBA")()
        return made

    def _shade(self, value: int) -> RGBA:
        """The style's palette at a value of the range, between two of its colours or not."""
        low, high = ((self.fLowLimit, self.fHighLimit) if self.fFixColorRange
                     else (self.fMinVal, self.fMaxVal))  # fmt: skip
        last = gStyle.GetNumberOfColors() - 1
        at = min(max((value - low) / max(1, high - low), 0.0), 1.0) * last
        if not self.fInterpolate:
            return rgba_of(gStyle.GetColorPalette(int(at + 0.5)))
        first = int(at)
        pair = [_channels(gStyle.GetColorPalette(i)) for i in (first, min(first + 1, last))]
        red, green, blue = (
            int(a * (first + 1 - at) + b * (at - first)) for a, b in zip(*pair, strict=True))
        return red, green, blue, 255

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        super().WriteCoreJson(core, offset)
        core.update(
            lowLimit=self.fLowLimit, highLimit=self.fHighLimit, min=self.fMinVal,
            max=self.fMaxVal, interpolate=self.fInterpolate, fixRng=self.fFixColorRange,
            uAction=self.fUnderflowAction, oAction=self.fOverflowAction,
            uColor=self.fUnderColor, oColor=self.fOverColor,
        )  # fmt: skip
        return 0
