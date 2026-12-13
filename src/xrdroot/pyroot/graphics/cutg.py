"""``TCutG``: a closed polygon of a 2-D plane, and a histogram drawn only within one.

A ``TCutG`` is a graph whose points go round a region; ``IsInside`` says
whether a point is in it, by ``TMath::IsInside``'s crossing count. It is
kept by name among ``gROOT``'s specials, so a histogram drawn with the
cut's name in square brackets - ``"col [cut]"``, or ``"[-cut]"`` for what
is outside it - finds it, and is drawn with only the cells whose centres
the cut holds, as ``THistPainter`` draws it.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from ..core.graphs import TGraph
from ..core.messages import Warning as root_warning

__all__ = ["TCutG"]

#: A cut named in a draw option: ``[name]``, or ``[-name]`` for its outside.
CUT_NAME = re.compile(r"\[(-?)([^\]]*)\]")


def is_inside(xs: Any, ys: Any, x: Any, y: Any) -> Any:
    """``TMath::IsInside``: whether each ``(x, y)`` is inside the polygon, by crossings.

    ``TMath::IsInside`` counts the sides a ray along ``+x`` from the point
    crosses and calls the point inside when the count is odd. A side is in the
    ray's way when one of its ends is below the point and the other is level
    with it or above - the test ``TMath::IsInside`` makes, which is what puts a
    point on the left edge of a square out and one on its right edge in, and
    leaves a point level with a corner where ROOT leaves it. Every side is
    worked out over the whole batch at once, in ROOT's own order of arithmetic
    so that a point a hair off a side falls where ROOT puts it; a side whose
    ends share a height can cross nothing, and the division by that zero is what
    ROOT's arithmetic makes of it too.
    """
    px, py = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    x, y = (np.asarray(value, dtype=float) for value in np.broadcast_arrays(x, y))
    odd = np.zeros(np.shape(x), dtype=bool)
    below = [py[i] < y for i in range(len(px))]
    crossing = np.empty(np.shape(x), dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        for i in range(len(px)):
            j = i - 1
            np.subtract(y, py[i], out=crossing)
            crossing /= py[j] - py[i]
            crossing *= px[j] - px[i]
            crossing += px[i]
            odd ^= (below[i] ^ below[j]) & (crossing < x)
    return odd


class TCutG(TGraph):
    """``TCutG(name, n[, x, y])``: a polygon of ``n`` points, kept by name in ``gROOT``.

    The two variables the cut is read by are empty until ``SetVarX`` and
    ``SetVarY`` name them, as ROOT's ``TString`` members start: a cut with both
    is a region of that plane, one with only ``VarX`` is the band of its own
    extent in ``VarX``, and one with neither cannot be read at all.
    """

    CLASS_TITLE = "A Graphical cut."

    def __init__(self, name: Any = "", n: int = 0, *points: Any) -> None:
        from ..core.troot import gROOT

        super().__init__(int(n), *points)
        self.SetName(str(name))
        self._variables = ["", ""]
        specials = gROOT.GetListOfSpecials()
        old = specials.FindObject(str(name))
        if old is not None:
            root_warning("TCutG", f"Replacing existing TCutG: {name} (Potential memory leak).")
            specials.Remove(old)
        specials.Add(self)

    def IsInside(self, x: float, y: float) -> int:
        return int(is_inside(self.GetX(), self.GetY(), x, y))

    def SetVarX(self, name: str) -> None:
        self._variables[0] = str(name)

    def SetVarY(self, name: str) -> None:
        self._variables[1] = str(name)

    def GetVarX(self) -> str:
        return self._variables[0]

    def GetVarY(self) -> str:
        return self._variables[1]

    def Area(self) -> float:
        """The polygon's signed area, by ROOT's sum over its sides."""
        x, y = self.GetX(), self.GetY()
        return 0.5 * float(np.sum((x[:-1] - x[1:]) * (y[:-1] + y[1:])))

    def Center(self, cx: Any = None, cy: Any = None) -> tuple[float, float]:
        """The polygon's centre, by Stokes' theorem round its border, into ``cx`` and ``cy``."""
        from ..core.refs import store

        x, y = self.GetX(), self.GetY()
        t = 2 * x[:-1] * y[:-1] + y[:-1] * x[1:] + x[:-1] * y[1:] + 2 * x[1:] * y[1:]
        area = 6 * self.Area()
        found = (float(np.sum((x[:-1] - x[1:]) * t)) / area,
                 float(np.sum((y[1:] - y[:-1]) * t)) / area)  # fmt: skip
        store(cx, found[0])
        store(cy, found[1])
        return found

    def IntegralHist(self, h: Any, option: str = "") -> float:
        """The sum of ``h``'s cells whose centres are inside, times their areas with ``width``."""
        nx, ny = h.GetNbinsX(), h.GetNbinsY()
        xaxis, yaxis = h.GetXaxis(), h.GetYaxis()
        total = 0.0
        for i in range(1, nx + 1):
            for j in range(1, ny + 1):
                if self.IsInside(xaxis.GetBinCenter(i), yaxis.GetBinCenter(j)):
                    width = xaxis.GetBinWidth(i) * yaxis.GetBinWidth(j) if "width" in option else 1
                    total += h.GetBinContent(i, j) * width
        return total


def _kept(histogram: Any, cut: TCutG, outside: bool) -> Any:
    """A copy of a 2-D histogram with the cells the cut excludes emptied."""
    made = histogram.copy()
    xs, ys = (np.concatenate(([0.0], axis.centers(), [0.0])) for axis in made.axes[:2])
    cx, cy = np.meshgrid(xs, ys)  # rows y, columns x: ROOT's global bins in order
    inside = is_inside(cut.GetX(), cut.GetY(), cx, cy)
    inner = np.zeros(inside.shape, dtype=bool)
    inner[1:-1, 1:-1] = True
    cells = made._cells()
    cells[(inner & (inside == outside)).ravel()] = 0
    return made


def _outside(histogram: Any, cut: TCutG, outside: bool) -> Any:
    """Which of a histogram's bins, by x and y, the cut leaves out."""
    cx, cy = np.meshgrid(*(axis.centers() for axis in histogram.axes), indexing="ij")
    return is_inside(cut.GetX(), cut.GetY(), cx, cy) == outside


def _in_depth(xrd: Any, cuts: list[tuple[TCutG, bool]]) -> Any:
    """``LEGO`` or ``SURF`` within the cuts: the bins outside them left out of the picture,
    while the box is still as high as the highest of all."""
    from ...canvas.cutout import CutOut

    return CutOut(xrd, np.any([_outside(xrd, cut, flag) for cut, flag in cuts], axis=0))


def _surface(obj: Any) -> Any:
    """The two-dimensional histogram ``obj`` is drawn as - a ``TF2`` the one it fills - or
    none if it has no such thing."""
    from ...canvas.data import function_surface

    xrd = getattr(obj, "_xrd", obj)
    if getattr(xrd, "dimensions", 0) == 2 and hasattr(xrd, "evaluate"):
        return function_surface(xrd)
    return xrd if len(getattr(xrd, "axes", ())) == 2 else None


def _named(option: str) -> list[tuple[TCutG, bool]]:
    """The cuts an option names that there are, and whether each is drawn outside of."""
    from ..core.troot import gROOT

    specials = gROOT.GetListOfSpecials()
    found = ((specials.FindObject(name.strip()), sign == "-")
             for sign, name in CUT_NAME.findall(option))  # fmt: skip
    return [(cut, outside) for cut, outside in found if cut is not None]


def cut_drawn(obj: Any, option: str) -> tuple[Any, str]:
    """What is drawn of ``obj`` with ``option``: the cells of a 2-D histogram, or of a
    ``TF2``'s, within the cuts its option names - ``[cut]``, or ``[-cut]`` for outside - and
    the option without them."""
    from ...canvas.legoplot import three_d_kind

    stripped, cuts = CUT_NAME.sub("", option), _named(option)
    xrd = _surface(obj) if cuts else None
    if xrd is None:
        return obj, stripped
    if three_d_kind(stripped):
        return _in_depth(xrd, cuts), stripped
    for cut, outside in cuts:
        xrd = _kept(xrd, cut, outside)
    return xrd, stripped
