"""``TParallelCoord``: a tree's entries drawn as lines across one vertical axis per variable.

``TTree::Draw("x:y:z:u", "", "para")`` - four variables or more - draws every entry as a
polyline through one axis per variable, each axis spanning its variable's range and coloured
along its length by how many entries pass through it, with a bar histogram beside it. Ranges
put on an axis make a selection, whose entries are drawn again over the others in its colour.

The pieces are what ``TParallelCoord::Paint`` paints - a ``TPolyLine`` per entry, a ``TBox``
per bar, a ``TLine`` per stretch of an axis, a ``TLatex`` per label - so a pad holding one
draws as ROOT's does, and saving it is saving those. A candle chart - option ``candle`` - has
one scale for every axis, drawn at the left, and a box plot of each variable in the entries'
place. Only the vertical layout ROOT starts in is drawn; the horizontal one and logarithmic
axes are refused in a sentence.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ..core.collections import TList
from ..core.objects import TAttFill, TAttLine, TNamed, attribute_home
from .pads import current
from .parallelcandle import candle
from .shapes import TBox, TLine, TPolyLine
from .style import gStyle
from .text import TGaxis, TLatex

__all__ = [
    "TParallelCoord",
    "TParallelCoordRange",
    "TParallelCoordSelect",
    "TParallelCoordVar",
    "drawn_from",
]

#: ``kGreen-8``: the colour ``TParallelCoord::Init`` gives the entries' lines.
ENTRY_COLOUR = 416 - 8
#: ``kOrange+9``: the fill of an axis' bar histogram, hatched with ``3001``.
BAR_COLOUR = 800 + 9
#: ``kBlue``: a selection's colour until it is given one.
SELECTION_COLOUR = 4
#: The line style ``SetDotsSpacing`` draws the entries in, its dashes set in ``gStyle``.
DOTTED = 11
#: ``TParallelCoord``'s bits for one scale on every axis and for a candle chart, and
#: ``TParallelCoordVar``'s for a candle on its axis.
GLOBAL_SCALE, CANDLE_CHART, SHOW_BOX = 1 << 19, 1 << 20, 1 << 15
#: How far, in the pad's fractions, a range's slider reaches out from its axis.
SLIDER = 0.01



def _attributes(obj: Any, **members: Any) -> None:
    """Set ``TAttLine`` and ``TAttFill`` members of ``obj`` by name, as its setters do."""
    for member, value in members.items():
        group = "TAttFill" if member.startswith("fFill") else "TAttLine"
        attribute_home(obj, group)[member] = int(value)


def _attribute(obj: Any, member: str) -> Any:
    """One ``TAttLine`` or ``TAttFill`` member of ``obj``, as its getter reads it."""
    return attribute_home(obj, "TAttFill" if member.startswith("fFill") else "TAttLine")[member]

class TParallelCoordSelect(TList, TAttLine):
    """``TParallelCoordSelect``: the ranges an entry must be in to be drawn in its colour."""

    def __init__(self, title: Any = "Selection") -> None:
        super().__init__()
        self._title = str(title)
        _attributes(self, fLineColor=SELECTION_COLOUR)
        self._activated = True
        self._show_ranges = True

    def GetName(self) -> str:
        return "TParallelCoordSelect"

    def GetTitle(self) -> str:
        return self._title

    def SetTitle(self, title: Any) -> None:
        self._title = str(title)

    def SetActivated(self, on: bool) -> None:
        """``SetActivated``: whether its entries are drawn in its colour."""
        self._activated = bool(on)

    def SetShowRanges(self, on: bool) -> None:
        """``SetShowRanges``: whether its ranges' sliders are drawn on their axes."""
        self._show_ranges = bool(on)
        for held in self:
            held._shown = bool(on)

    def Contains(self, obj: Any) -> bool:
        return any(held is obj for held in self)

    def drawn(self) -> bool:
        """Whether painting draws its entries again: it has ranges and is switched on."""
        return self._activated and self.GetSize() > 0


class TParallelCoordRange(TNamed, TAttLine):
    """``TParallelCoordRange``: an interval on one axis, belonging to a selection."""

    def __init__(self, var: Any, min: float = 0.0, max: float = 0.0, sel: Any = None) -> None:
        super().__init__("Range", "Range")
        low, high = float(min), float(max)
        if low == high:  # ROOT's empty range is the whole axis
            low, high = var.GetCurrentMin(), var.GetCurrentMax()
        self._min, self._max, self._var = low, high, var
        self._select = sel if sel is not None else var.GetParallel().GetCurrentSelection()
        self._shown = True
        if self._select is not None:
            _attributes(self, fLineColor=_attribute(self._select, "fLineColor"))

    def GetMin(self) -> float:
        return self._min

    def GetMax(self) -> float:
        return self._max

    def SetMin(self, min: float) -> None:
        self._min = float(min)

    def SetMax(self, max: float) -> None:
        self._max = float(max)

    def GetVar(self) -> Any:
        return self._var

    def GetSelection(self) -> Any:
        return self._select

    def IsIn(self, evtval: float) -> bool:
        return self._min <= float(evtval) <= self._max

    def inside(self, values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """``IsIn`` of every value at once."""
        return (values >= self._min) & (values <= self._max)

    def pieces(self) -> list[tuple[Any, str]]:
        """``Paint``: a slider at each end, filled white and hatched in the selection's colour."""
        if not self._shown:
            return []
        return [*self._slider(self._min), *self._slider(self._max)]

    def _slider(self, value: float) -> list[tuple[Any, str]]:
        x, y = self._var.place_of(value)
        if x is None:
            return []
        xs = [x, x - SLIDER, x - 2 * SLIDER, x - 2 * SLIDER, x - SLIDER]
        ys = [y, y, y + SLIDER, y - SLIDER, y]
        white = TPolyLine(4, xs[1:], ys[1:])
        white.SetFillColor(0)
        white.SetFillStyle(1001)
        hatched = TPolyLine(4, xs[1:], ys[1:])
        hatched.SetFillColor(_attribute(self._select, "fLineColor"))
        hatched.SetFillStyle(3001)
        outline = TPolyLine(5, xs, ys)
        for line in (white, hatched, outline):
            line.SetLineColor(1)
            line.SetLineStyle(1)
            line.SetLineWidth(1)
        return [(white, "f"), (hatched, "f"), (outline, "")]


class TParallelCoordVar(TNamed, TAttLine, TAttFill):
    """``TParallelCoordVar``: one variable's axis, its values, and the histogram along it."""

    def __init__(self, val: Any, title: Any, id: int, parallel: Any) -> None:
        super().__init__(str(title), str(title))
        _attributes(self, fLineColor=1, fFillColor=BAR_COLOUR, fFillStyle=3001)
        self._id, self._parallel = int(id), parallel
        self._values = np.array(val, dtype=np.float64)[: parallel.GetNentries()]
        self._ranges = TList()
        self._x1 = self._x2 = self._y1 = self._y2 = 0.0
        self._nbins, self._bar_height, self._line_width = 100, 0.5, 2
        self._limits()

    def _limits(self) -> None:
        """``GetMinMaxMean``: the range of the entries drawn, which the axis spans."""
        shown = self.shown_values()
        low, high = (float(shown.min()), float(shown.max())) if shown.size else (0.0, 0.0)
        self._min = self._min_init = low
        self._max = self._max_init = high
        self._mean = float(shown.mean()) if shown.size else 0.0

    def shown_values(self) -> np.ndarray[Any, Any]:
        """The values of the entries drawn."""
        first = self._parallel.GetCurrentFirst()
        return self._values[first : first + self._parallel.GetCurrentN()]

    def GetParallel(self) -> Any:
        return self._parallel

    def GetValues(self) -> np.ndarray[Any, Any]:
        return self._values

    def GetNentries(self) -> int:
        return len(self._values)

    def GetMean(self) -> float:
        return self._mean

    def GetMinInit(self) -> float:
        return self._min_init

    def GetMaxInit(self) -> float:
        return self._max_init

    def GetCurrentMin(self) -> float:
        return self._min

    def GetCurrentMax(self) -> float:
        return self._max

    def SetCurrentMin(self, min: float) -> None:
        self._min = float(min)

    def SetCurrentMax(self, max: float) -> None:
        self._max = float(max)

    def SetCurrentLimits(self, min: float, max: float) -> None:
        """``SetCurrentLimits``: the values the axis spans, low end first, whichever is given."""
        low, high = sorted((float(min), float(max)))
        self._min, self._max = low, high

    def GetHistBinning(self) -> int:
        return self._nbins

    def SetHistogramBinning(self, n: int) -> None:
        if int(n) >= 0:
            self._nbins = int(n)

    def GetHistogramHeight(self) -> float:
        return self._bar_height

    def SetHistogramHeight(self, h: float) -> None:
        """``SetHistogramHeight``: how far the bars reach towards the next axis; 0 for none."""
        self._bar_height = float(h)

    def GetHistLineWidth(self) -> int:
        return self._line_width

    def SetHistogramLineWidth(self, lw: int) -> None:
        """``SetHistogramLineWidth``: the width of the axis coloured by the palette; 0 plain."""
        self._line_width = int(lw)

    def SetBoxPlot(self, box: bool) -> None:
        """``SetBoxPlot``: a candle on the axis, or the axis coloured along its length again."""
        self.SetBit(SHOW_BOX, bool(box))
        self.SetHistogramHeight(0.5 if box else 0.0)
        if not box:
            self.SetHistogramLineWidth(2)

    def SetLogScale(self, log: bool) -> None:
        if log:
            raise UnsupportedFeatureError(
                "a parallel coordinates axis on a logarithmic scale is not drawn here; "
                "draw the logarithm of the variable instead, as log(x) in the expression"
            )

    def GetRanges(self) -> TList:
        return self._ranges

    def AddRange(self, range: Any = None) -> None:
        """``AddRange``: a range on this axis, in the selection it was made for - the whole
        axis, in the current selection, when none is given."""
        if range is None:
            if self._parallel.GetCurrentSelection() is None:
                from ..core.messages import Error

                Error("AddRange", "You must create a selection before adding ranges.")
                return
            range = TParallelCoordRange(self, 0.0, 0.0)
        self._ranges.Add(range)
        range.GetSelection().Add(range)

    def GetX(self) -> float:
        return self._x1

    def GetY(self) -> float:
        return self._y1

    def GetVert(self) -> bool:
        return True

    def SetX(self, x: float, gl: bool = False) -> None:
        """``SetX``: the axis stood upright at ``x``, from the frame's foot to its head."""
        self._x1 = self._x2 = float(x)
        self._y1, self._y2 = self._parallel.frame[1], self._parallel.frame[3]

    def heights(self, values: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """``GetEntryXY``'s height for each value: where it meets the axis."""
        if self._min == self._max:
            return np.full(values.shape, self._y1 + 0.5 * (self._y2 - self._y1))
        return self._y1 + (self._y2 - self._y1) * (values - self._min) / (self._max - self._min)

    def place_of(self, value: float) -> tuple[float | None, float]:
        """``GetXYfromValue``: where ``value`` is on the axis - nowhere, past its ends."""
        if not self._min <= value <= self._max:
            return None, 0.0
        return self._x1, float(self.heights(np.asarray([value]))[0])

    def Eval(self, evtidx: int, select: Any) -> bool:
        return bool(self.passing(select)[int(evtidx)])

    def passing(self, select: Any) -> np.ndarray[Any, Any]:
        """``Eval`` of every entry: in one of this axis' ranges of ``select``, or this axis
        has none of its ranges."""
        owned = [held for held in self._ranges if select.Contains(held)]
        if not owned:
            return np.ones(len(self._values), dtype=bool)
        return np.logical_or.reduce([held.inside(self._values) for held in owned])

    def histogram(self) -> np.ndarray[Any, Any]:
        """``GetHistogram``'s contents: the entries drawn, in ``fNbins`` bins over the axis,
        the last bin stretched by a ten-thousandth of the range to hold the largest value."""
        shown = self.shown_values()
        shown = shown[(shown >= self._min) & (shown <= self._max)]
        high = self._max + 0.0001 * (self._max - self._min)
        width = (high - self._min) / self._nbins if high > self._min else 1.0
        bins = np.floor((shown - self._min) / width).astype(np.int64)
        return np.bincount(np.clip(bins, 0, self._nbins - 1), minlength=self._nbins).astype(float)

    def pieces(self) -> list[tuple[Any, str]]:
        """``Paint``: the ranges' sliders, the histogram along the axis, and the labels."""
        made = [piece for held in self._ranges for piece in held.pieces()]
        if self._nbins > 0:
            made += self._bars() + self._body()
        if self.TestBit(SHOW_BOX):
            made += candle(self, _attribute(self, "fLineColor"))
        return made + self._labels()

    def _bars(self) -> list[tuple[Any, str]]:
        """The bar histogram beside the axis, as tall as ``fHistoHeight`` of the gap to the
        next axis at its fullest bin."""
        if self._bar_height == 0:
            return []
        counts = self.histogram()
        scaled = _scaled(counts)
        reach = self._bar_height * self._parallel.spacing()
        edges = np.linspace(self._y1, self._y2, self._nbins + 1)
        made = []
        for at, share in enumerate(scaled):
            box = TBox(self._x1, edges[at], self._x1 + share * reach, edges[at + 1])
            box.SetFillStyle(_attribute(self, "fFillStyle"))
            box.SetFillColor(_attribute(self, "fFillColor"))
            box.SetLineColor(_attribute(self, "fFillColor"))
            box.SetLineStyle(1)
            box.SetLineWidth(1)
            made.append((box, "l"))
        return made

    def _body(self) -> list[tuple[Any, str]]:
        """The axis itself: a plain line, or each bin's stretch in the palette's colour for
        how full the bin is - or nothing, where a candle's whiskers are the axis."""
        if self._line_width == 0 and self.TestBit(SHOW_BOX):
            return []
        if self._line_width == 0:
            line = TLine(self._x1, self._y1, self._x2, self._y2)
            line.SetLineWidth(_attribute(self, "fLineWidth"))
            line.SetLineColor(_attribute(self, "fLineColor"))
            return [(line, "")]
        colours = gStyle.GetNumberOfColors()
        scaled = _scaled(self.histogram())
        edges = np.linspace(self._y1, self._y2, self._nbins + 1)
        made = []
        for at, share in enumerate(scaled):
            stretch = TLine(self._x1, edges[at], self._x1, edges[at + 1])
            stretch.SetLineWidth(self._line_width)
            stretch.SetLineColor(gStyle.GetColorPalette(int(share * (colours - 1))))
            made.append((stretch, ""))
        return made

    def _labels(self) -> list[tuple[Any, str]]:
        """``PaintLabels``: the name under the axis, its largest value over it and its
        smallest under its foot - which in a candle chart the one scale says."""
        foot, head = self._parallel.frame[1], self._parallel.frame[3]
        name = _label(self._x1, foot - 0.04 - 0.03, 21, 0.03, self.GetName())
        if self._parallel.candles():
            return [name]
        return [
            name,
            _label(self._x1, head + 0.005, 21, 0.025, f"{self._max:g}"),
            _label(self._x1, foot - 0.005, 23, 0.025, f"{self._min:g}"),
        ]


def _scaled(counts: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Each bin's share of the way from the emptiest bin to the fullest, as ROOT scales the
    histogram's bars and colours."""
    low, high = float(counts.min()), float(counts.max())
    return (counts - low) / (high - low) if high > low else np.zeros(counts.shape)


def _label(x: float, y: float, align: int, size: float, text: str) -> tuple[Any, str]:
    made = TLatex(x, y, text)
    made.SetTextAlign(align)
    made.SetTextSize(size)
    return made, ""


class TParallelCoord(TNamed, TAttLine):
    """``TParallelCoord``: the entries of a tree, one polyline each across the variables'
    axes - what ``TTree::Draw`` with option ``para`` makes and draws."""

    def __init__(self, tree: Any = None, nentries: int = 0) -> None:
        if isinstance(tree, (int, np.integer)):
            tree, nentries = None, int(tree)
        super().__init__("ParaCoord", "ParaCoord")
        _attributes(self, fLineColor=ENTRY_COLOUR, fLineWidth=1)
        self._tree, self._nentries = tree, int(nentries)
        self._first, self._count = 0, int(nentries)
        self._vars, self._selections = TList(), TList()
        self._current: Any = TParallelCoordSelect()
        self._selections.Add(self._current)
        self._dots = 0
        #: The scale every axis shares, drawn at the left, while they do.
        self._scale: Any = None
        #: ``TFrame``'s corners: where the axes stand, in the pad's fractions.
        self.frame = (0.1, 0.1, 0.9, 0.9)
        #: The tree's entries drawn, in order - its own first ``nentries`` unless a draw
        #: with a selection says which: what ROOT's ``TEntryList`` of them holds.
        self.drawn_entries: Any = None

    def entries(self) -> np.ndarray[Any, Any]:
        """The numbers of the tree's entries each line is, in the order they are drawn."""
        if self.drawn_entries is None:
            return np.arange(self._nentries, dtype=np.int64)
        return np.asarray(self.drawn_entries, dtype=np.int64)

    def GetTree(self) -> Any:
        return self._tree

    def GetNentries(self) -> int:
        return self._nentries

    def GetNvar(self) -> int:
        return self._vars.GetSize()

    def GetVarList(self) -> TList:
        return self._vars

    def GetSelectList(self) -> TList:
        return self._selections

    def GetCurrentFirst(self) -> int:
        return self._first

    def GetCurrentN(self) -> int:
        return self._count

    def SetCurrentFirst(self, f: int) -> None:
        """``SetCurrentFirst``: the first entry drawn, the count kept within the entries."""
        if 0 <= int(f) <= self._nentries:
            self._first = int(f)
            self._count = min(self._count, self._nentries - self._first)

    def SetCurrentN(self, n: int) -> None:
        if 0 <= int(n) <= self._nentries - self._first:
            self._count = int(n)

    def GetDotsSpacing(self) -> int:
        return self._dots

    def SetDotsSpacing(self, s: int) -> None:
        """``SetDotsSpacing``: the entries drawn dotted, ``s`` apart - which the pad of a
        canvas that draws transparency, as an image here does not, would ignore."""
        self._dots = int(s)
        if self._dots:
            gStyle.SetLineStyleString(DOTTED, f"4 {self._dots * 8}")

    def AddVariable(self, val: Any, title: Any = "") -> None:
        """``AddVariable``: an axis for ``val`` - its values, or an expression of the tree's,
        which the tree is drawn for."""
        if isinstance(val, str):
            val, title = self._evaluated(val), val
            if val is None:
                return
        self._vars.Add(TParallelCoordVar(val, title, self._vars.GetSize(), self))

    def _evaluated(self, varexp: str) -> Any:
        from ..core.messages import Warning as warn

        if self._tree is None:
            return None
        if ":" in varexp or ">>" in varexp or "<<" in varexp:
            warn("AddVariable", "Only a single variable can be added at a time.")
            return None
        self._tree.Draw(varexp, "", "goff", self._count, self._first)
        return self._tree.GetV1()

    def RemoveVariable(self, var: Any) -> Any:
        """``RemoveVariable``: the axis given, or the one of that title, taken out."""
        found = self._vars.FindObject(var) if isinstance(var, str) else var
        if found is None:
            return False
        self._vars.Remove(found)
        for selection in self._selections:
            for held in list(found.GetRanges()):
                selection.Remove(held)
        return True

    def GetVariable(self, which: Any) -> Any:
        found = self._vars.FindObject(which) if isinstance(which, str) else self._vars.At(which)
        return None if found is None else found.GetValues()

    def AddSelection(self, title: Any) -> None:
        """``AddSelection``: a new selection, the current one from now on."""
        self._current = TParallelCoordSelect(title)
        self._selections.Add(self._current)

    def GetCurrentSelection(self) -> Any:
        """``GetCurrentSelection``: the one ranges are added to - the first, if none is."""
        if self._current is None and self._selections.GetSize():
            self._current = self._selections.At(0)
        return self._current

    def GetSelection(self, title: Any) -> Any:
        return next((one for one in self._selections if one.GetTitle() == str(title)), None)

    def SetCurrentSelection(self, sel: Any) -> Any:
        """``SetCurrentSelection``: the selection given, or the one of that title, current."""
        found = self.GetSelection(sel) if isinstance(sel, str) else sel
        if found is not None:
            self._current = found
        return found

    def DeleteSelection(self, sel: Any) -> None:
        self._selections.Remove(sel)
        self._current = self._selections.At(0) if self._selections.GetSize() else None

    def SetAxisHistogramHeight(self, h: float) -> None:
        for var in self._vars:
            var.SetHistogramHeight(h)

    def SetAxisHistogramBinning(self, n: int) -> None:
        for var in self._vars:
            var.SetHistogramBinning(n)

    def SetAxisHistogramLineWidth(self, lw: int) -> None:
        for var in self._vars:
            var.SetHistogramLineWidth(lw)

    def SetLiveRangesUpdate(self, on: bool) -> None:
        """``SetLiveRangesUpdate``: redraw as a range is dragged - which, with no mouse here,
        as in batch, never happens."""

    def SetVertDisplay(self, vert: bool = True) -> None:
        _refuse_unless(vert, "horizontal axes")

    def candles(self) -> bool:
        """Whether this is a candle chart, with none of the entries' lines."""
        return bool(self.TestBit(CANDLE_CHART))

    def GetGlobalMin(self) -> float:
        return min(float(var.GetCurrentMin()) for var in self._vars)

    def GetGlobalMax(self) -> float:
        return max(float(var.GetCurrentMax()) for var in self._vars)

    def SetCandleChart(self, can: bool) -> None:
        """``SetCandleChart``: a box plot of each variable on one scale, or the entries again
        - over plain axes, and still on the one scale, as ROOT leaves them."""
        self.SetBit(CANDLE_CHART, bool(can))
        self.SetGlobalScale(can)
        for var in self._vars:
            var.SetBoxPlot(can)
            var.SetHistogramLineWidth(0)

    def SetGlobalScale(self, gl: bool) -> None:
        """``SetGlobalScale``: every axis over the range of them all, with a scale drawn at
        the left; without it the axes keep the range they have and the scale goes."""
        pad = current()
        if pad is not None:
            pad.primitives[:] = [held for held in pad.primitives if held[0] is not self._scale]
        self._scale = None
        self.SetBit(GLOBAL_SCALE, bool(gl))
        if gl:
            low, high = self.GetGlobalMin(), self.GetGlobalMax()
            for var in self._vars:
                var.SetCurrentLimits(low, high)
            self._draw_scale(pad)

    def _draw_scale(self, pad: Any) -> None:
        self._scale = TGaxis(0.05, 0.1, 0.05, 0.9, self.GetGlobalMin(), self.GetGlobalMax())
        if pad is not None:
            pad.add(self._scale, "")

    def SetGlobalLogScale(self, lt: bool) -> None:
        _refuse_unless(not lt, "logarithmic axes")

    def Draw(self, option: str = "") -> None:
        """``Draw``: the pad cleared and set to its own fractions, an empty frame drawn in it
        the colour of the pad, then this, and its title in a pave at the top left - drawn
        with the pave's own option, as ``TPave::Draw`` draws one."""
        from .canvas import default_canvas
        from .decorations import TFrame
        from .paves import TPaveText

        if "candle" in str(option).lower():
            self.SetCandleChart(True)
        pad = current() or default_canvas()
        pad.Clear()
        pad.Range(0.0, 0.0, 1.0, 1.0)
        frame = TFrame(*self.frame)
        frame.members.update(fBorderSize=0, fBorderMode=0, fFillStyle=0,
                             fLineColor=pad.members["fFillColor"])  # fmt: skip
        pad.add(frame, "")
        pad.add(self, str(option))
        title = TPaveText(0.05, 0.95, 0.35, 1.0)
        title.AddText(self.GetTitle())
        pad.add(title, title.GetOption())
        self._place()
        if self._scale is not None:
            self._draw_scale(pad)

    def spacing(self) -> float:
        """The gap between neighbouring axes, in the pad's fractions."""
        return (self.frame[2] - self.frame[0]) / max(self.GetNvar() - 1, 1)

    def _place(self) -> None:
        """``SetAxesPosition``: the frame narrowed to leave a gap's width at each side, and
        each axis stood at its place across it."""
        count = self.GetNvar()
        if count == 1:
            self.frame = (0.1, 0.1, 0.9, 0.9)
            self._vars.At(0).SetX(0.5)
            return
        left = 1.0 / (count + 1)
        self.frame = (left, 0.1, 1.0 - left, 0.9)
        for at, var in enumerate(self._vars):
            var.SetX(left + at * self.spacing())

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """``Paint``: every entry drawn, each selection's entries drawn again over them in
        its colour, and then the axes."""
        self._place()
        made: list[tuple[Any, str]] = []
        if not self.candles():
            for selection in (None, *self._selections):
                if selection is None or selection.drawn():
                    made += self._entries(selection)
        for var in self._vars:
            made += var.pieces()
        return made

    def _entries(self, selection: Any) -> list[tuple[Any, str]]:
        """``PaintEntries``: a polyline across the axes for each entry drawn - those in every
        axis' ranges of ``selection``, when one is given."""
        if self.GetNvar() < 2:
            return []
        rows = self._rows(selection)
        xs = np.asarray([var.GetX() for var in self._vars])
        ys = np.column_stack([var.heights(var.GetValues()[rows]) for var in self._vars])
        style = self._entry_style(selection)
        return [(_polyline(xs, ys[at], style), "") for at in range(len(rows))]

    def _rows(self, selection: Any) -> np.ndarray[Any, Any]:
        rows = np.arange(self._first, self._first + self._count)
        if selection is None:
            return rows
        kept = np.logical_and.reduce([var.passing(selection)[rows] for var in self._vars])
        return rows[kept]

    def _entry_style(self, selection: Any) -> tuple[int, int, int]:
        """The colour, width and style an entry's line is drawn in."""
        held = self if selection is None else selection
        dashes = DOTTED if self._dots else 1
        return _attribute(held, "fLineColor"), _attribute(held, "fLineWidth"), dashes


def drawn_from(
    tree: Any, parts: list[str], values: list[Any], selection: str, entries: Any = None,
    option: str = "",
) -> Any:  # fmt: skip
    """``TParallelCoord::BuildParallelCoord``: an axis for each expression a tree's draw
    evaluated, titled by them and the selection, and drawn - ``entries`` the numbers of the
    tree's entries the selection kept - with option ``candle`` as a candle chart."""
    made = TParallelCoord(tree, len(values[0]) if values else 0)
    made.drawn_entries = entries
    for part, column in zip(parts, values, strict=True):
        made.AddVariable(np.asarray(column, dtype=np.float64), part)
    made.SetTitle(":".join(parts) + (f"{{{selection}}}" if selection else ""))
    made.Draw(option)
    return made


def _polyline(
    xs: np.ndarray[Any, Any], ys: np.ndarray[Any, Any], style: tuple[int, int, int]
) -> Any:
    line = TPolyLine(len(xs), xs, ys)
    colour, width, dashes = style
    line.SetLineColor(colour)
    line.SetLineWidth(width)
    line.SetLineStyle(dashes)
    return line


def _refuse_unless(fine: bool, what: str) -> None:
    if not fine:
        raise UnsupportedFeatureError(
            f"parallel coordinates are drawn here with vertical axes on linear scales, "
            f"and {what} is not drawn; draw the variables with option para as they are"
        )
