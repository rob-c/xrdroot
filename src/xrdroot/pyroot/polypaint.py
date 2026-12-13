"""What ``THistPainter`` paints of a ``TH2Poly``, as its option says.

Every bin is a graph, or several, and is painted as one: filled in the palette's colour for
its content (``COL``, or no option at all; the empty ones left out by ``COL0``), outlined in
the graph's own line (``L``), filled in its own colour (``F``), marked at its corners (``P``),
and its content written in the middle of its box (``TEXT``, ``TEXT45`` turned, ``TEXTE`` with
the error under it and ``TEXTN`` the bin's name instead), which outlines the bins too.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, NamedTuple

from .core.contours import USER_CONTOUR

if TYPE_CHECKING:
    from .th2poly import TH2Poly

__all__ = ["Wanted", "pieces", "wanted"]

#: A corner, the sides of a frame - left, right, bottom and top - and a thing with its option.
Point = tuple[float, float]
Box = tuple[float, float, float, float]
Painted = tuple[Any, str]


class Wanted(NamedTuple):
    """What an option asks to be painted of the bins."""

    colour: bool = True
    #: Whether bins that hold nothing are left white.
    skips_empty: bool = False
    palette: bool = False
    fill: bool = False
    line: bool = False
    mark: bool = False
    #: ``""`` the content, ``"E"`` its error with it, ``"N"`` the bin's name, or no text at all.
    text: str | None = None
    angle: float = 0.0


def wanted(option: str) -> Wanted:
    """An option as ``THistPainter::MakeChopt`` reads it for a ``TH2Poly``."""
    words = re.sub("SAMES?", "", option.upper())
    text, words = _taken(r"TEXT(\d*)", words)
    coloured, words = _taken("COL(Z?)(0?)(Z?)", words)
    fill, line, mark = (letter in words for letter in "FLP")
    return Wanted(
        colour=bool(coloured[0]) or not any((text[0], fill, line, mark)),
        skips_empty=bool(coloured[2]),
        palette="Z" in words + coloured[0],
        fill=fill,
        line=line or bool(text[0]),
        mark=mark,
        text=next((kind for kind in "NE" if kind in words), "") if text[0] else None,
        angle=float(min(int(text[1] or 0), 90)),
    )


def _taken(pattern: str, words: str) -> tuple[re.Match[str], str]:
    """Where ``words`` has the pattern - or nothing, at its end - and the words without it."""
    found = next(re.finditer(f"{pattern}|$", words))
    return found, words[: found.start()] + words[found.end() :]


def _heights(h: TH2Poly, log: bool) -> tuple[float, float] | None:
    """The lowest and the highest content the palette spans, or their logarithms - or ``None``
    if there is nothing above zero to have one."""
    low, high = h.GetMinimum(), h.GetMaximum()
    if not log:
        return low, high
    if high <= 0:
        return None
    return math.log10(low if low > 0 else min(1.0, 0.001 * high)), math.log10(high)


def _level(h: TH2Poly, z: float, ends: tuple[float, float], log: bool) -> int | None:
    """Which of its levels a content is at: those given, or as many even ones between the ends."""
    from .graphics.style import gStyle

    low, high = ends
    if z < low:
        return None
    if h.TestBit(USER_CONTOUR):
        given = [math.log10(start) if log and start > 0 else start for start in h._level_array()]
        return sum(z >= start for start in given) - 1 if z >= given[0] else None
    divisions = h.GetContour() or gStyle.GetNumberContours()
    return int(0.01 + (z - low) * (divisions / (high - low))) if high > low else 0


def _colour(h: TH2Poly, level: int) -> int:
    """The palette's colour for a level, as ``PaintTH2PolyColorLevels`` picks it."""
    from .graphics.style import gStyle

    colours, divisions = gStyle.GetNumberOfColors(), h.GetContour() or gStyle.GetNumberContours()
    return int(gStyle.GetColorPalette(min(int((level + 0.99) * colours / divisions), colours - 1)))


def _cut(points: list[Point], box: Box, closed: bool) -> list[Point]:
    """An area's corners, or a side's two ends, with what is outside ``box`` cut off."""
    for at, edge, sign in ((0, box[0], 1), (0, box[1], -1), (1, box[2], 1), (1, box[3], -1)):
        kept: list[Point] = []
        before = [points[-1] if closed else None, *points[:-1]] if points else []
        for last, here in zip(before, points, strict=True):
            inside = sign * (here[at] - edge) >= 0
            if last is not None and inside != (sign * (last[at] - edge) >= 0):
                share = (edge - last[at]) / (here[at] - last[at])
                kept.append((last[0] + share * (here[0] - last[0]),
                             last[1] + share * (here[1] - last[1])))  # fmt: skip
            if inside:
                kept.append(here)
        points = kept
    return points


def _corners(graph: Any) -> list[Point]:
    return [(float(x), float(y)) for x, y in zip(graph.GetX(), graph.GetY(), strict=True)]


def _filled(graph: Any, colour: int, style: int, box: Box) -> list[Painted]:
    """The area inside the graph's points, as far as it is in the frame."""
    from .graphics.shapes import TPolyLine

    points = _cut(_corners(graph), box, closed=True)
    if not points:
        return []
    xs, ys = zip(*points, strict=True)
    area = TPolyLine(len(points), xs, ys, "f")
    area.SetFillColor(colour)
    area.SetFillStyle(style)
    return [(area, "f")]


def _outlined(graph: Any, box: Box) -> list[Painted]:
    """The graph's line round its points and back to the first, where it is in the frame."""
    from .graphics.shapes import TPolyLine

    points = _corners(graph)
    points.append(points[0])
    runs = [points]
    if any(not (box[0] <= x <= box[1] and box[2] <= y <= box[3]) for x, y in points):
        runs = [side for side in (_cut([*ends], box, closed=False)
                                  for ends in itertools.pairwise(points)) if side]  # fmt: skip
    made = []
    for run in runs:
        xs, ys = zip(*run, strict=True)
        line = TPolyLine(len(run), xs, ys)
        line.SetLineColor(graph.GetLineColor())
        line.SetLineStyle(graph.GetLineStyle())
        line.SetLineWidth(graph.GetLineWidth())
        made.append((line, ""))
    return made


def _marked(graph: Any, box: Box) -> list[Painted]:
    """The graph's marker at each of its points that is in the frame."""
    from .graphics.shapes import TPolyMarker

    points = [point for point in _corners(graph) if _cut([point], box, closed=False)]
    marks = TPolyMarker(len(points), *(zip(*points, strict=True) if points else ((), ())))
    marks.SetMarkerColor(graph.GetMarkerColor())
    marks.SetMarkerStyle(graph.GetMarkerStyle())
    marks.SetMarkerSize(graph.GetMarkerSize())
    return [(marks, "")]


def _coloured(h: TH2Poly, asked: Wanted, log: bool, box: Box) -> list[Painted]:
    """Each bin filled in the colour of its content, unless that is under the lowest level."""
    ends = _heights(h, log)
    if ends is None:
        return []
    made: list[Painted] = []
    for number in range(1, h.GetNumberOfBins() + 1):
        z = h.GetBinContent(number)
        if z == 0 and asked.skips_empty:
            continue
        if log:
            z = math.log10(z) if z > 0 else ends[0]
        level = _level(h, z, ends, log)
        if level is not None:
            shade = _colour(h, level)
            made += _all(_filled(graph, shade, 1001, box) for graph in h.bin_graphs(number))
    return made


def _written(h: TH2Poly, number: int, kind: str) -> str:
    """What is written in a bin: its content in ``gStyle``'s format, or its name."""
    from .core.cformat import c_format
    from .graphics.style import gStyle

    form = f"%{gStyle.GetPaintTextFormat()}"
    if kind == "N":
        return h.GetBinName(number)
    said = c_format(form, h.GetBinContent(number))
    if kind == "E":
        return f"#splitline{{{said}}}{{#pm {c_format(form, h.GetBinError(number))}}}"
    return said


def _texts(h: Any, asked: Wanted, box: Box) -> list[Painted]:
    """A text in the middle of each bin that holds something, in the marker's colour."""
    from .graphics.style import gStyle
    from .graphics.text import TLatex

    made, lowest = [], h.GetMinimum()
    for number in range(1, h.GetNumberOfBins() + 1):
        z = h.GetBinContent(number)
        x, y = h.GetBinCenter(number)
        if z == 0 or z < lowest or not _cut([(x, y)], box, closed=False):
            continue
        text = TLatex(x, y, _written(h, number, asked.text or ""))
        text.SetTextAlign(22)
        text.SetTextAngle(asked.angle)
        text.SetTextFont(gStyle.GetTextFont())
        text.SetTextColor(h.GetMarkerColor())
        text.SetTextSize(0.02 * h.GetMarkerSize())
        made.append((text, ""))
    return made


def pieces(h: TH2Poly, option: str, log: bool = False) -> list[Painted]:
    """What painting ``h`` with ``option`` paints inside its frame, in ROOT's order.

    ``log`` is a pad whose z is logarithmic, which only the colours are of.
    """
    asked, box = wanted(option), _box(h)
    graphs = [graph for at in range(1, h.GetNumberOfBins() + 1) for graph in h.bin_graphs(at)]
    parts: tuple[tuple[bool, Callable[[], list[Painted]]], ...] = (
        (asked.fill, lambda: _all(_shaded(graph, box) for graph in graphs)),
        (asked.colour, lambda: _coloured(h, asked, log, box)),
        (asked.text is not None, lambda: _texts(h, asked, box)),
        (asked.line, lambda: _all(_outlined(graph, box) for graph in graphs)),
        (asked.mark, lambda: _all(_marked(graph, box) for graph in graphs)),
    )
    return _all(painted() for asked_for, painted in parts if asked_for)


def _shaded(graph: Any, box: Box) -> list[Painted]:
    """The graph's area in its own fill."""
    return _filled(graph, graph.GetFillColor(), graph.GetFillStyle(), box)


def _all(each: Iterable[list[Painted]]) -> list[Painted]:
    return [one for some in each for one in some]


def _box(h: TH2Poly) -> Box:
    """The frame: the axes, or the range each was given."""
    x, y = h.GetXaxis(), h.GetYaxis()
    return (x.GetBinLowEdge(x.GetFirst()), x.GetBinUpEdge(x.GetLast()),
            y.GetBinLowEdge(y.GetFirst()), y.GetBinUpEdge(y.GetLast()))  # fmt: skip
