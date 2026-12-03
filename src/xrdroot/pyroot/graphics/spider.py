"""``TSpider``: entries of a tree as polygons across one spoke per variable.

A spider view divides its canvas into ``nx`` by ``ny`` pads, and draws in each one entry of
the tree: a polar grid of a spoke per variable, the entry's polygon through each spoke at
where its value lies between the variable's smallest and largest, and - with ``average`` -
the polygon of the averages over it. Painting labels the spokes by their variables, the
first pad with each variable's range too, and each pad with its entry's number.

The entries shown are the first ``nx*ny`` the selection keeps, from ``firstentry``; the
ranges and averages are over every entry it keeps. The segment view, ``segment``, draws
arcs in place of polygons.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...drawspec import split_names
from ..core.objects import TAttFill, TAttLine, TObject, attribute_home
from .pads import current
from .polar import TGraphPolargram
from .shapes import TArc, TPolyLine
from .text import TLatex

__all__ = ["TSpider"]

#: ``kBlue``: the average's polygon and arcs.
AVERAGE_COLOUR = 4
#: The pixels of canvas a pad of a spider view takes when the view makes its own canvas.
PAD_PIXELS = 256



def _attributes(obj: Any, **members: Any) -> None:
    """Set ``TAttLine`` and ``TAttFill`` members of ``obj`` by name, as its setters do."""
    for member, value in members.items():
        group = "TAttFill" if member.startswith("fFill") else "TAttLine"
        attribute_home(obj, group)[member] = int(value)


def _attribute(obj: Any, member: str) -> Any:
    """One ``TAttLine`` or ``TAttFill`` member of ``obj``, as its getter reads it."""
    return attribute_home(obj, "TAttFill" if member.startswith("fFill") else "TAttLine")[member]

class TSpider(TObject, TAttFill, TAttLine):
    """``TSpider(tree, varexp, selection, option, nentries, firstentry)``: the spider view
    of ``varexp``'s variables, one entry a pad."""

    def __init__(self, tree: Any = None, varexp: Any = "", selection: Any = "",
                 option: Any = "", nentries: int = 0, firstentry: int = 0) -> None:  # fmt: skip
        super().__init__()
        _attributes(self, fFillColor=2, fFillStyle=3003, fLineColor=1, fLineStyle=1, fLineWidth=1)
        lowered = str(option).lower()
        self._average, self._segments = "average" in lowered, "segment" in lowered
        self._tree, self._selection = tree, str(selection or "")
        self._nx = self._ny = 2
        self._first, self._count = max(int(firstentry), 0), int(nentries) if nentries > 0 else None
        self._names = split_names(str(varexp)) if varexp else []
        self._pads: list[Any] = []
        self._average_style = (AVERAGE_COLOUR, 1, 1, AVERAGE_COLOUR, 3002 if self._segments else 0)
        self._read()

    def _read(self) -> None:
        """``InitVariables``: each variable's values over the entries the selection keeps,
        and their smallest, largest and average."""
        if self._tree is None or not self._names:
            self._values, self._entries = np.zeros((0, 0)), np.zeros(0, dtype=np.int64)
            return
        found = self._tree._evaluated(":".join([*self._names, "Entry$"]), self._selection,
                                      self._count, self._first)  # fmt: skip
        self._values = np.asarray(found[:-1], dtype=np.float64)
        self._entries = np.asarray(found[-1], dtype=np.int64)

    def GetNx(self) -> int:
        return self._nx

    def GetNy(self) -> int:
        return self._ny

    def SetNx(self, nx: int) -> None:
        self._nx = max(int(nx), 1)

    def SetNy(self, ny: int) -> None:
        self._ny = max(int(ny), 1)

    def GetDisplayAverage(self) -> bool:
        return self._average

    def SetDisplayAverage(self, disp: bool) -> None:
        self._average = bool(disp)

    def GetSegmentDisplay(self) -> bool:
        return self._segments

    def SetSegmentDisplay(self, seg: bool) -> None:
        self._segments = bool(seg)

    def GetNcols(self) -> int:
        return len(self._names)

    def shown(self) -> np.ndarray[Any, Any]:
        """The entries the pads show: the first of those the selection keeps, one a pad."""
        return self._entries[: self._nx * self._ny]

    def _ranges(self) -> tuple[np.ndarray[Any, Any], ...]:
        if not self._values.size:
            return np.zeros(0), np.ones(0), np.zeros(0)
        return self._values.min(axis=1), self._values.max(axis=1), self._values.mean(axis=1)

    def _scaled(self, values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """Where each variable's value lies between its smallest and largest, 0 to 1."""
        low, high, _ = self._ranges()
        return (values - low) / (high - low)

    def _slice(self) -> float:
        return 2 * math.pi / max(len(self._names), 1)

    def Draw(self, option: str = "") -> None:
        """``Draw``: the canvas divided a pad an entry, each with its grid, polygons and this
        - a canvas of its own, 256 pixels a pad, when there is no pad to draw in."""
        canvas = current()
        if canvas is None:
            from .canvas import TCanvas

            canvas = TCanvas("screen", "Spider Plot", self._nx * PAD_PIXELS,
                             self._ny * PAD_PIXELS)  # fmt: skip
        canvas.Divide(self._nx, self._ny)
        canvas.cd()
        canvas.add(self, str(option))
        self._pads = []
        for at, entry in enumerate(self.shown()):
            pad = canvas.cd(at + 1)
            self._draw_entry(pad, at)
            pad.add(self, "")
            self._pads.append((pad, int(entry)))
        canvas.cd()

    def _draw_entry(self, pad: Any, at: int) -> None:
        grid = TGraphPolargram("fPolargram")
        grid.SetNdivPolar(len(self._names))
        grid.SetNdivRadial(0)
        grid.draw_in(pad, "pn")
        drawn = self._arcs if self._segments else self._polygon
        if self._average:
            pad.primitives += drawn(self._ranges()[2], self._average_style, average=True)
        pad.primitives += drawn(self._values[:, at], self._style(), average=False)

    def _style(self) -> tuple[int, int, int, int, int]:
        members = ("fLineColor", "fLineStyle", "fLineWidth", "fFillColor", "fFillStyle")
        return tuple(_attribute(self, member) for member in members)

    def _polygon(self, values: Any, style: tuple[int, ...], average: bool) -> list[Any]:
        """``DrawPoly``: the polygon through each spoke at the value's place - outlined then
        filled for the average, filled then outlined for an entry."""
        reach = self._scaled(np.asarray(values, dtype=np.float64))
        turns = np.arange(len(reach)) * self._slice()
        xs = np.append(reach * np.cos(turns), reach[0])
        ys = np.append(reach * np.sin(turns), 0.0)
        poly = _styled(TPolyLine(len(xs), xs, ys), style)
        return [(poly, option) for option in (("", "f") if average else ("f", ""))]

    def _arcs(self, values: Any, style: tuple[int, ...], average: bool) -> list[Any]:
        """``DrawSlices``: an arc about each spoke as far out as the value - half a slice
        wide for an entry, a whole one for the average."""
        reach = self._scaled(np.asarray(values, dtype=np.float64))
        half = 0.5 if average else 0.25
        degrees = math.degrees(self._slice())
        return [
            (_styled(TArc(0.0, 0.0, float(radius), (at - half) * degrees, (at + half) * degrees),
                     style), "")
            for at, radius in enumerate(reach)
        ]  # fmt: skip

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """``Paint``: in a pad of the view, its entry's number and the spokes' labels - the
        first pad's with each variable's range."""
        found = next((at for at, (held, _) in enumerate(self._pads) if held is pad), None)
        if found is None:
            return []
        made = [_text(-1.2, 1.2, 13, 0.0, 0.08, f"#{self._pads[found][1]}")]
        low, high, _ = self._ranges()
        for var, name in enumerate(self._names):
            made += self._spoke_labels(found, var, name, (float(low[var]), float(high[var])))
        return made

    def _spoke_labels(self, pad: int, var: int, name: str, span: tuple[float, float]) -> list[Any]:
        turn = var * self._slice()
        align, angle = _align(turn), _angle(turn)
        if pad == 0:
            ranged = f"[{span[0]:5.3f},{span[1]:5.3f}]"
            return [_spoke(turn, 1.09 + 0.035, align, angle, name),
                    _spoke(turn, 1.03, align, angle, ranged)]  # fmt: skip
        out = 1.13 + 0.035 if 0 <= turn <= math.pi else 1.09 + 0.035
        return [_spoke(turn, out, align, angle, name)]


def _styled(shape: Any, style: tuple[int, ...]) -> Any:
    colour, line, width, fill, pattern = style
    shape.SetLineColor(colour)
    shape.SetLineStyle(line)
    shape.SetLineWidth(width)
    shape.SetFillColor(fill)
    shape.SetFillStyle(pattern)
    return shape


def _spoke(turn: float, out: float, align: int, angle: float, text: str) -> tuple[Any, str]:
    return _text(out * math.cos(turn), out * math.sin(turn), align, angle, 0.035, text)


def _text(x: float, y: float, align: int, angle: float, size: float, text: str) -> tuple[Any, str]:
    made = TLatex(x, y, text)
    made.SetTextAlign(align)
    made.SetTextAngle(angle)
    made.SetTextSize(size)
    return made, ""


def _align(turn: float) -> int:
    """``FindTextAlign`` of labels along their spokes: centred above them on the upper half,
    below on the lower."""
    return 21 if 0 <= turn % (2 * math.pi) < math.pi else 23


def _angle(turn: float) -> float:
    """``FindTextAngle``: a label turned along its spoke, read from outside the circle."""
    turn %= 2 * math.pi
    degrees = math.degrees(turn)
    if turn <= math.pi / 2:
        return degrees - 90
    if turn <= math.pi:
        return math.degrees(turn + math.pi) + 90
    if turn <= 3 * math.pi / 2:
        return math.degrees(turn - math.pi) - 90
    return degrees + 90
