"""``TGraphQQ``: a data set's quantiles against a distribution's, or another data set's.

``TGraphQQ(n, x, f)`` sorts the data and puts each value over the quantile the density ``f``
would have it at; ``TGraphQQ(nx, x, ny, y)`` puts two data sets over each other, the longer one
interpolated down to the shorter. If one distributed as the other the points lie on a straight
line, and the line through both's quartiles is painted with them, dashed beyond the quartiles.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...canvas.frame import extent, owner
from ...cppstd.contraction import fmuladd
from ..core.graphs import TGraph
from ..core.messages import message
from ..core.tmaths import NormQuantile
from .shapes import TLine
from .snapshot import _bare, data_of, is_data

__all__ = ["TGraphQQ"]

#: The two quantiles the line goes through.
QUARTILES = (0.25, 0.75)


def _between(values: Any, positions: Any) -> Any:
    """The values at fractional positions among them, on the straight lines between."""
    below = np.minimum(np.floor(positions).astype(int), len(values) - 2)
    part = positions - below
    return fmuladd(1 - part, values[below], part * values[below + 1])


def _sorted(n: int, values: Any) -> Any:
    return np.sort(np.asarray(getattr(values, "value", values), dtype=np.float64)[: int(n)])


def _frame(pad: Any) -> tuple[float, float, float, float]:
    """What the pad's axes run over, by whatever in it draws them: from nought to one, if
    nothing does."""
    bare = _bare(pad, [(data_of(obj), text) for obj, text in pad.primitives if is_data(obj)])
    found = owner(bare)
    return (0.0, 0.0, 1.0, 1.0) if found is None else extent(*found, bare)


class TGraphQQ(TGraph):
    """``TGraphQQ(n, x[, f])`` or ``TGraphQQ(nx, x, ny, y)``."""

    CLASS_TITLE = "to create and to draw quantile-quantile plots"

    def __init__(self, *args: Any) -> None:
        super().__init__(*(args[:1] if len(args) < 4 else ()))
        self._density: Any = None
        self._longer: Any = None
        self._quartiles = (0.0, 0.0, 0.0, 0.0)
        if len(args) > 3:
            self._against(*args)
        elif args:
            self._points = (np.zeros(int(args[0])), _sorted(*args[:2]))
            if args[2:]:
                self.SetFunction(args[2])

    def _against(self, nx: int, x: Any, ny: int, y: Any) -> None:
        """Two data sets: the shorter is the points' ``y``, the longer their ``x``.

        ROOT keeps the second in the order it came when it is the longer, and interpolates that
        as if it were in order; its numbers are reproduced here.
        """
        if nx > ny:
            data, longer = _sorted(ny, y), _sorted(nx, x)
        else:
            data, longer = _sorted(nx, x), np.array(y, dtype=np.float64)[: int(ny)]
        across = np.sort(longer) if nx == ny else None
        if across is None:
            self._longer = longer
            positions = (len(longer) - 1) * np.arange(len(data)) / (len(data) - 1)
            across = np.append(_between(longer, positions[:-1]), longer[-1])
        self._points = (across, data)
        self._find_quartiles()

    def SetFunction(self, f: Any) -> None:
        """The density the data are held to; its quantiles become the points' ``x``."""
        self._density = f
        if f is None:
            return
        n = self.GetN()
        # Where each value stands in its sample: the positions that suit a normal one best, or
        # a small one, and otherwise the middle of its share.
        suited = (np.arange(1, n + 1) - 0.375) / (n + 0.25)
        usual = suited if self._is_normal() or n <= 10 else (np.arange(1, n + 1) - 0.5) / n
        self._points = (self._quantiles(usual), self._points[1])
        self._changed()
        self._find_quartiles()

    def _is_normal(self) -> bool:
        title = str(self._density.GetTitle())
        return "TMath::Gaus" in title or "gaus" in title

    def _quantiles(self, chances: Any) -> Any:
        """The density's quantiles: the standard normal's for anything titled as a Gaussian."""
        if self._is_normal():
            return np.array([NormQuantile(float(p)) for p in chances])
        found = [0.0] * len(chances)
        self._density.GetQuantiles(len(found), found, [float(p) for p in chances])
        return np.array(found)

    def _find_quartiles(self) -> None:
        x, y = self._points
        if self._density is not None and self._longer is None:
            across = self._quantiles(QUARTILES)
        else:
            kept = x if self._longer is None else self._longer
            across = _between(kept, (len(kept) - 1) * np.array(QUARTILES))
        up = _between(y, (len(y) - 1) * np.array(QUARTILES))
        self._quartiles = (float(across[0]), float(across[1]), float(up[0]), float(up[1]))

    def GetXq1(self) -> float:
        return self._quartiles[0]

    def GetXq2(self) -> float:
        return self._quartiles[1]

    def GetYq1(self) -> float:
        return self._quartiles[2]

    def GetYq2(self) -> float:
        return self._quartiles[3]

    def GetF(self) -> Any:
        return self._density

    # -- painting -----------------------------------------------------------------------------

    def pieces(self, pad: Any) -> list[tuple[Any, str]]:
        """``PaintGraphQQ``: the graph, and the line through the quartiles over it."""
        option = next(text for obj, text in pad.primitives if obj is self)
        if not self.GetN():
            message("Error", "TGraphQQ::Paint",
                    "2nd dataset or theoretical function not specified")  # fmt: skip
            return []
        if self._density is not None:
            self.GetXaxis().SetTitle("theoretical quantiles")
            self.GetYaxis().SetTitle("data quantiles")
        return [(self, option), *((line, "") for line in self._lines(*_frame(pad)))]

    def _lines(self, xmin: float, ymin: float, xmax: float, ymax: float) -> list[Any]:
        """The line from the frame's one side to its other, whole between the quartiles."""
        x1, x2, y1, y2 = self._quartiles
        if x1 == x2 or y1 == y2:
            return []
        first, last = (max(xmin, x1), max(ymin, y1)), (min(xmax, x2), min(ymax, y2))

        def end(x: float, y: float, past: bool) -> tuple[float, float]:
            """Where the line leaves the frame: through its side, or past that its top or foot."""
            return ((x2 - x1) * (y - y1) / (y2 - y1) + x1, y) if past else (x, up(x))

        def up(x: float) -> float:
            return (y2 - y1) * (x - x1) / (x2 - x1) + y1

        made = [TLine(*end(xmin, ymin, up(xmin) < ymin), *first), TLine(*first, *last),
                TLine(*last, *end(xmax, ymax, up(xmax) > ymax))]  # fmt: skip
        made[0].SetLineStyle(2)
        made[2].SetLineStyle(2)
        return made
