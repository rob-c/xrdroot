"""``TH1``'s contour levels: worked out once, when they are set, and kept.

``SetContour(n)`` takes the lowest and highest content there are at that moment, and spreads
``n`` levels from the one up to below the other. What is filled afterwards does not move them,
so a histogram told before it is filled has ``n`` levels of nothing; what works them out again
is painting the histogram, or asking for all of them at once - unless a program gave them.
On a pad whose z scale is logarithmic they are spread evenly in the logarithm, and are the
logarithms themselves.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

__all__ = ["USER_CONTOUR", "Contoured"]

#: ``TH1::kUserContour``: the levels were given, and nothing works them out again.
USER_CONTOUR = 1 << 10
#: How many levels ``GetContour(levels)`` makes of a histogram that has none.
COUNT = 20


class Contoured:
    """The four methods, of a class with ROOT's bits, ``GetMinimum`` and ``GetMaximum``."""

    SetBit: Any
    ResetBit: Any
    TestBit: Callable[[int], bool]
    GetMinimum: Any
    GetMaximum: Any

    def _level_array(self) -> np.ndarray[Any, Any]:
        """``fContour``: the levels there are."""
        raise NotImplementedError

    def _keep_levels(self, levels: Any) -> None:
        raise NotImplementedError

    def SetContour(self, nlevels: int, levels: Any = None) -> None:
        """``SetContour(n, levels)``: the levels given, a user's, or ``n`` evenly from the lowest
        content there is now up to below the highest."""
        self.ResetBit(USER_CONTOUR)
        count = max(int(nlevels), 0)
        if count and levels is not None:
            self.SetBit(USER_CONTOUR)
            chosen = [float(levels[i]) for i in range(count)]
        else:
            chosen = self._spread(count) if count else []
        self._keep_levels(np.asarray(chosen, dtype=np.float64))

    def _spread(self, count: int) -> list[float]:
        low, high = self._levelled()
        step = (high - low) / count
        return [low + step * i for i in range(count)]

    def _levelled(self) -> tuple[float, float]:
        """The range levels are cut from: the contents', made a fiftieth wide when they are all
        one value - and on a pad with a logarithmic z scale its logarithms, or if it has none
        nothing."""
        from ..graphics import gPad

        low, high = float(self.GetMinimum()), float(self.GetMaximum())
        if low == high:
            low, high = low - 0.01 * abs(low), high + 0.01 * abs(high)
        if not gPad or not gPad.GetLogz():
            return low, high
        if high <= 0:
            return 0.0, 0.0
        return math.log10(low if low > 0 else 0.001 * high), math.log10(high)

    def GetContour(self, levels: Any = None) -> int:
        """``GetContour(levels)``: how many there are, and - asked for them - each, worked out
        from the contents as they are now unless they were given."""
        found = self._level_array()
        if levels is None:
            return len(found)
        if not (len(found) and self.TestBit(USER_CONTOUR)):
            self.SetContour(len(found) or COUNT)
        for i, level in enumerate(self._level_array()):
            levels[i] = float(level)
        return len(self._level_array())

    def GetContourLevel(self, level: int) -> float:
        found = self._level_array()
        return float(found[int(level)]) if 0 <= int(level) < len(found) else 0.0

    def SetContourLevel(self, level: int, value: float) -> None:
        """``SetContourLevel(i, value)``: one level given, which makes them all the user's."""
        self.SetBit(USER_CONTOUR)
        found = self._level_array().copy()
        if 0 <= int(level) < len(found):
            found[int(level)] = float(value)
            self._keep_levels(found)
