"""The candle of one variable in ``TParallelCoord``'s candle chart.

``TTree::Draw("x:y:z:u", "", "candle")`` stands the variables side by side on one scale, with
a box on each from its first quartile to its third, crossed at the median, dashed whiskers to
its least and greatest values, and a circle at its mean. What :func:`candle` hands back is what
``TParallelCoordVar::PaintBoxPlot`` paints.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .shapes import TBox, TLine, TMarker

__all__ = ["candle", "quartiles"]

#: The widest half of a box, in the pad's fractions.
WIDEST = 0.03
#: The whiskers' line style, long dashes, and the circle at the mean.
DASHED, CIRCLE = 7, 24


def quartiles(var: Any) -> Any:
    """``GetQuantiles``: the quartiles and the median of the entries shown.

    With only some entries shown ROOT leaves out those under the axis, when the variable's
    range is not all above nought.
    """
    parallel, values = var.GetParallel(), var.shown_values()
    some = parallel.GetCurrentFirst() != 0 or parallel.GetCurrentN() != parallel.GetNentries()
    if some and var.GetMinInit() <= 0:
        values = values[values >= var.GetCurrentMin()]
    return np.quantile(values, (0.25, 0.5, 0.75)) if len(values) else np.zeros(3)


def candle(var: Any, colour: int) -> list[tuple[Any, str]]:
    """The pieces of a variable's candle, in ``colour``, the order they are painted in."""
    parallel = var.GetParallel()
    half = min(var.GetHistogramHeight() * parallel.spacing(), WIDEST)
    levels = (var.GetMinInit(), var.GetMaxInit(), *quartiles(var), var.GetMean())
    least, most, low, middle, high, mean = var.heights(np.asarray(levels)).tolist()
    x, foot, head = var.GetX(), parallel.frame[1], parallel.frame[3]
    return [
        _line(x - half, least, x + half, least, colour),
        _line(x - half, most, x + half, most, colour),
        _line(x, max(least, foot), x, low, colour, DASHED),
        _line(x, high, x, min(most, head), colour, DASHED),
        _box(x - half, low, x + half, high, colour),
        _line(x - half, middle, x + half, middle, colour),
        (TMarker(x, mean, CIRCLE), ""),
    ]


def _line(
    x1: float, y1: float, x2: float, y2: float, colour: int, style: int = 1
) -> tuple[Any, str]:
    line = TLine(x1, y1, x2, y2)
    line.SetLineColor(colour)
    line.SetLineWidth(1)
    line.SetLineStyle(style)
    return line, ""


def _box(x1: float, y1: float, x2: float, y2: float, colour: int) -> tuple[Any, str]:
    box = TBox(x1, y1, x2, y2)
    box.SetLineColor(colour)
    box.SetLineWidth(1)
    box.SetLineStyle(1)
    box.SetFillStyle(0)
    return box, ""
