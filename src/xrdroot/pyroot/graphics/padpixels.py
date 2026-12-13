"""Where a pad's points are among its canvas's pixels, and back: ``XtoAbsPixel`` and its kin.

A pad counts pixels from its own top left corner, or - ``Abs`` - from the canvas's, in its
units (``X`` and ``Y``) or in fractions of itself (``U`` and ``V``). What is drawn in pixels,
and a ``TExec`` that follows the mouse, go through these.
"""

from __future__ import annotations

from typing import Any

from ..core.messages import message
from ..core.refs import store

__all__ = ["PadPixels"]

#: The pixel furthest off that ROOT will speak of: the largest whole number it has for one.
FURTHEST = 2**31 - 1


def _pixel(place: float) -> int:
    """``Nint`` of a place among the pixels, halves going to the even one."""
    return round(min(max(place, -FURTHEST), FURTHEST))


class PadPixels:
    """The conversions ``TPad`` keeps coefficients for, worked out as they are asked for."""

    _absolute: Any
    GetCanvas: Any
    members: dict[str, Any]
    RangeAxisChanged: Any

    def GetWw(self) -> int:
        """How many pixels across its canvas is: none, for a pad that is in no canvas."""
        canvas = self.GetCanvas()
        return 0 if canvas is self else int(canvas.GetWw())

    def GetWh(self) -> int:
        canvas = self.GetCanvas()
        return 0 if canvas is self else int(canvas.GetWh())

    def SetCanvasSize(self, ww: int, wh: int) -> bool:
        """The size of the canvas this pad is in, which is the one that has pixels."""
        return bool(self.GetCanvas().SetCanvasSize(ww, wh))

    def GetRange(self, *cells: Any) -> tuple[float, float, float, float]:
        """The pad's ends in its units: left, bottom, right and top."""
        from .snapshot import range_of

        ends = range_of(self)
        for cell, value in zip(cells, ends, strict=False):
            store(cell, value)
        return ends

    def GetX1(self) -> float:
        return self.GetRange()[0]

    def GetY1(self) -> float:
        return self.GetRange()[1]

    def GetX2(self) -> float:
        return self.GetRange()[2]

    def GetY2(self) -> float:
        return self.GetRange()[3]

    def RangeAxis(self, xmin: float, ymin: float, xmax: float, ymax: float) -> None:
        """The range the pad's frame is told its axes have."""
        if xmin >= xmax or ymin >= ymax:
            message("Error", "TPad::RangeAxis", "illegal axis coordinates range: xmin=%f, "
                    "ymin=%f, xmax=%f, ymax=%f", xmin, ymin, xmax, ymax)  # fmt: skip
            return
        self.members.update(fUxmin=float(xmin), fUymin=float(ymin), fUxmax=float(xmax),
                            fUymax=float(ymax))  # fmt: skip
        self.RangeAxisChanged()

    def _across(self) -> tuple[float, float, float, float]:
        """The pad's first pixel across and how many it has, and its ends in its units."""
        low, _, wide, _ = self._absolute()
        pixels = float(self.GetCanvas().GetWw())
        x1, _, x2, _ = self.GetRange()
        return low * pixels, wide * pixels, x1, x2

    def _down(self) -> tuple[float, float, float, float]:
        """The pad's last pixel down and how many it has up from there, and its ends."""
        _, low, _, high = self._absolute()
        pixels = float(self.GetCanvas().GetWh())
        _, y1, _, y2 = self.GetRange()
        return (1 - low) * pixels, -high * pixels, y1, y2

    def XtoAbsPixel(self, x: float) -> int:
        start, span, x1, x2 = self._across()
        return _pixel(start - span * x1 / (x2 - x1) + float(x) * (span / (x2 - x1)))

    def YtoAbsPixel(self, y: float) -> int:
        start, span, y1, y2 = self._down()
        return _pixel(start - span * y1 / (y2 - y1) + float(y) * (span / (y2 - y1)))

    def XtoPixel(self, x: float) -> int:
        _, span, x1, x2 = self._across()
        return _pixel(-span * x1 / (x2 - x1) + float(x) * (span / (x2 - x1)))

    def YtoPixel(self, y: float) -> int:
        _, span, y1, y2 = self._down()
        return _pixel(-span - span * y1 / (y2 - y1) + float(y) * (span / (y2 - y1)))

    def UtoAbsPixel(self, u: float) -> int:
        start, span, *_ = self._across()
        return _pixel(start + float(u) * span)

    def VtoAbsPixel(self, v: float) -> int:
        start, span, *_ = self._down()
        return _pixel(start + float(v) * span)

    def UtoPixel(self, u: float) -> int:
        return _pixel(float(u) * self._across()[1])

    def VtoPixel(self, v: float) -> int:
        span = self._down()[1]
        return _pixel(-span + float(v) * span)

    def AbsPixeltoX(self, px: float) -> float:
        start, span, x1, x2 = self._across()
        return x1 - start * (x2 - x1) / span + float(px) * ((x2 - x1) / span)

    def AbsPixeltoY(self, py: float) -> float:
        start, span, y1, y2 = self._down()
        return y1 - start * (y2 - y1) / span + float(py) * ((y2 - y1) / span)

    def PixeltoX(self, px: float) -> float:
        _, span, x1, x2 = self._across()
        return x1 + float(px) * ((x2 - x1) / span)

    def PixeltoY(self, py: float) -> float:
        """ROOT's, which counts from the pad's bottom though ``YtoPixel`` counts from its top:
        ``PixeltoY(YtoPixel(y) - VtoPixel(0))`` is ``y`` again."""
        _, span, y1, y2 = self._down()
        return y1 + float(py) * ((y2 - y1) / span)
