"""What ``"CONT LIST"`` leaves behind: a drawn histogram's contours, as graphs.

Painting a two-dimensional histogram with ``LIST`` among its options puts a ``TObjArray``
named ``contours`` into ``gROOT->GetListOfSpecials()``, with a ``TList`` for each level - those
below zero first - and in it a ``TGraph`` for each curve of that level. It is made when the pad
is painted, so a macro asks for it after ``Update``, and each painting replaces the last one's.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from ...canvas.contourlist import contour_curves
from ..core.collections import TList, TObjArray
from ..core.graphs import TGraph
from ..core.troot import gROOT
from .style import gStyle

__all__ = ["keep_contours"]

#: ``TH1::kUserContour``: the histogram's levels were given, and painting leaves them.
USER_CONTOUR = 1 << 10
#: The ``CONT`` options that make lists, by the digit after ``CONT`` - none is the filled one.
LISTED = ("", "1", "2", "3")


def _mode(option: str) -> str | None:
    """The digit after ``CONT`` in an option that asks for lists, or ``None`` if it does not."""
    said = option.upper().replace("LIST", "    ", 1)
    found = re.search(r"CONT(\d?)", said)
    asked = said != option.upper() and found is not None and found[1] in LISTED
    return found[1] if asked and found is not None else None


def keep_contours(pad: Any, corner: Any) -> None:
    """The contours of each histogram ``pad`` draws with ``LIST``; ``corner`` says where the
    frame's lower left corner is, and is asked only if there is one."""
    for obj, option in pad.primitives:
        mode = _mode(str(option))
        if mode is not None and getattr(obj, "GetDimension", int)() == 2:
            _kept(_curves(pad, obj, corner()), obj, mode)


def _levels(pad: Any, histogram: Any) -> list[float]:
    """The levels painted: the user's, or as many even ones as there were or ``gStyle`` has."""
    count = histogram.GetContour() or gStyle.GetNumberContours()
    if not histogram.TestBit(USER_CONTOUR):
        histogram.SetContour(count)
    levels = [histogram.GetContourLevel(i) for i in range(count)]
    if not pad.GetLogz():
        return levels
    if histogram.TestBit(USER_CONTOUR):
        return [math.log10(level) if level > 0 else 0.0 for level in levels]
    high = histogram.GetMaximum()
    low = _least(histogram)
    return [low + (math.log10(high) - low) / count * i for i in range(count)]


def _least(histogram: Any) -> float:
    """Where the levels of a logarithmic axis start: at the lowest content, or a thousandth of
    the highest, and then no further up than one, where that is not above zero."""
    low, high = histogram.GetMinimum(), histogram.GetMaximum()
    return math.log10(low if low > 0 else min(1.0, 0.001 * high))


def _curves(pad: Any, histogram: Any, corner: tuple[float, float]) -> list[Any]:
    """Each level's place and its curves, over the bins the axes show, as the pad's axes go."""
    along, up = _seen(histogram.GetXaxis()), _seen(histogram.GetYaxis())
    values = np.array([[histogram.GetBinContent(i, j) for j in up] for i in along])
    if pad.GetLogz():
        least = _least(histogram) + math.log10(0.5)  # the axis starts at half of that
        values = np.where(values > 0, np.log10(np.where(values > 0, values, 1.0)), least)
    scales = (bool(pad.GetLogx()), bool(pad.GetLogy()))
    edge = _place(corner[0], scales[0]), _place(corner[1], scales[1])
    xs, ys = list(along.values()), list(up.values())
    found = contour_curves(xs, ys, values, _levels(pad, histogram), edge)
    return [(level, [_shown(curve, scales) for curve in curves]) for level, curves in found]


def _seen(axis: Any) -> dict[int, float]:
    """The bins an axis shows, and the centre of each."""
    return {at: axis.GetBinCenter(at) for at in range(axis.GetFirst(), axis.GetLast() + 1)}


def _place(at: float, logarithmic: bool) -> float:
    """A place on a pad's axis, as the axis's own number: the power of ten of a logarithm."""
    return 10.0**at if logarithmic else at


def _shown(curve: list[Any], logarithmic: tuple[bool, bool]) -> Any:
    """A curve's points as two arrays, in the pad's units: powers of ten where an axis is
    logarithmic."""
    ends = np.array(curve, dtype=np.float64).T
    return [np.log10(one) if log else one for one, log in zip(ends, logarithmic, strict=True)]


def _kept(found: list[Any], histogram: Any, mode: str) -> None:
    """The curves as ROOT's array of lists of graphs, in the place of any made before."""
    specials = gROOT.GetListOfSpecials()
    before = specials.FindObject("contours")
    if before is not None:
        specials.Remove(before)
    contours = TObjArray(len(found))
    contours.SetName("contours")
    specials.Add(contours)
    for level, curves in found:
        made = TList()
        contours.Add(made)
        for xs, ys in curves:
            graph = TGraph(len(xs), xs, ys)
            _looking(graph, level, len(found), mode, histogram.GetLineWidth())
            made.Add(graph)


def _looking(graph: Any, level: int, count: int, mode: str, width: int) -> None:
    """The palette's colour for the level, or the style ``CONT2`` draws in the place of one,
    and the histogram's width of line."""
    graph.SetLineWidth(width)
    shade = int((level + 0.99) * len(gStyle.palette()) / count)
    colour = gStyle.GetColorPalette(shade)
    if mode == "":
        graph.SetFillColor(colour)
    elif mode == "1":
        graph.SetLineColor(colour)
    elif mode == "2":
        graph.SetLineStyle(colour % 5 or 5)
