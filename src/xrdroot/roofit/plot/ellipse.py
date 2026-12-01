"""``RooEllipse``: a fit's error ellipse, the curve a two-parameter plot puts on its frame.

A measurement of ``(x1, x2)`` with standard deviations ``(s1, s2)`` and
correlation ``rho`` scatters inside an ellipse; at ``k = 1`` its 39% contour
is the "one sigma" one a fit result draws
(``RooFitResult::plotOn(frame, par1, par2, "E")``). The points are ROOT's
own - the angular spacing of each is adjusted for the ellipse's aspect
ratio, so a stretched ellipse is no coarser along its long side than its
round one - and the last point repeats the first to close the curve.

It is an :class:`xrdroot.Graph`, as ROOT's ``RooEllipse`` is a ``TGraph``,
so a frame draws it with the ``"LP"`` ROOT gives a graph with no option of
its own.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...graph import Graph
from ..messages import ERROR, log
from .points import GraphAccess

__all__ = ["RooEllipse"]


class RooEllipse(GraphAccess, Graph):
    """``RooEllipse``: the ``k``-sigma contour of a ``(x1, x2)`` measurement, its errors and
    correlation - ``points`` points of it, closed into a curve."""

    def __init__(
        self, name: str, x1: float, x2: float, s1: float, s2: float, rho: float,
        points: int = 100, k: float = 1.0,
    ) -> None:  # fmt: skip
        if s1 <= 0 or s2 <= 0 or k <= 0:
            log(None, ERROR, "InputArguments",
                "RooEllipse::RooEllipse: bad parameter s1, s2 or k <= 0")
            xs = np.zeros(0)
            ys = np.zeros(0)
        else:
            xs, ys = _points(x1, x2, s1, s2, rho, int(points), float(k))
        made = Graph.new(name, xs, ys, title=name)
        super().__init__("TGraph", made.members)
        self._name = name
        self.y_label = str(name)

    def GetName(self) -> str:
        return self._name

    def SetName(self, name: str) -> None:
        self._name = str(name)
        self._core["TNamed"]["fName"] = str(name)

    def GetTitle(self) -> str:
        return str(self._core["TNamed"]["fTitle"])

    def SetTitle(self, title: str) -> None:
        self._core["TNamed"]["fTitle"] = str(title)

    def ClassName(self) -> str:
        return "RooEllipse"

    def SetLineWidth(self, width: float) -> None:
        self._core["TAttLine"]["fLineWidth"] = float(width)

    def SetLineColor(self, colour: float) -> None:
        self._core["TAttLine"]["fLineColor"] = float(colour)

    def SetLineStyle(self, style: float) -> None:
        self._core["TAttLine"]["fLineStyle"] = float(style)


def _point(
    x1: float, x2: float, s1: float, s2: float, rho: float, tmp: float, phi: float
) -> tuple[float, float]:
    """One contour point at angle ``phi``, its spacing adjusted for the ellipse's aspect ratio."""
    psi = math.atan2(s2 * math.sin(phi), s1 * math.cos(phi))
    u1, u2 = math.cos(psi) / s1, math.sin(psi) / s2
    r = math.sqrt(tmp / (u1 * u1 - 2 * rho * u1 * u2 + u2 * u2))
    return x1 + r * u1 * s1, x2 + r * u2 * s2


def _points(
    x1: float, x2: float, s1: float, s2: float, rho: float, points: int, k: float
) -> tuple[Any, Any]:
    """ROOT's own points of the contour: the degenerate ``|rho| = 1`` a straight line."""
    tmp = k * k * (1 - rho * rho)
    if tmp < 0:
        log(None, ERROR, "InputArguments", "RooEllipse::RooEllipse: bad parameter |rho| > 1")
        return np.zeros(0), np.zeros(0)
    if tmp == 0:
        return np.array([x1 - s1, x1 + s1]), np.array([x2 - s2, x2 + s2])
    xs, ys = [], []
    dphi = 2.0 * math.pi / points
    for index in range(points):
        one, two = _point(x1, x2, s1, s2, rho, tmp, index * dphi)
        xs.append(one)
        ys.append(two)
    xs.append(xs[0])  # an extra segment closes the curve
    ys.append(ys[0])
    return np.array(xs), np.array(ys)
