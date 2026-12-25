"""``TH2Poly``: a 2-D histogram whose bins are polygons, drawn as ``THistPainter`` draws one;
``TProfile2Poly``, its profile.

Bins are added one by one - a rectangle, a polygon, a ``TGraph`` or the
graphs of a ``TMultiGraph`` - or a honeycomb of hexagons at once, and a fill
goes to the first bin holding its point (:mod:`xrdroot.polybins`). Drawn,
the histogram is its frame and axes, then each bin as its option says:
filled in the palette's colour for its content (``COL``, with the palette
beside it for ``Z``), outlined (``L``), its content written in it
(``TEXT``), marked (``P``). What it paints is made afresh each time its pad
is painted. The frame carries the histogram's name, entries and moments,
which the statistics box is made of.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..hist import Histogram
from ..polybins import REGIONS, PolyBins
from ._pythonization._uhi import UnifiedHistogram
from ._pythonization._uhi.indexing import _compute_common_index
from ._pythonization._uhi.plotting import _grid_by_copy
from .core.contours import USER_CONTOUR, Contoured
from .core.objects import TAttFill, TAttLine, TAttMarker, TNamed, TObject

__all__ = ["TH2Poly", "TH2PolyBin", "TProfile2Poly", "TProfile2PolyBin",
           "kERRORMEAN", "kERRORSPREAD", "kERRORSPREADI",
           "kERRORSPREADG"]  # fmt: skip

#: ``EErrorType``, the option a profile's ``SetErrorOption`` takes, as ``TProfile.h``
#: declares it. A ``TProfile2Poly`` keeps the spread of the means for ``kERRORSPREAD``
#: and the error on each mean for anything else, as ROOT's ``GetBinError`` does.
kERRORMEAN = 0
kERRORSPREAD = 1
kERRORSPREADI = 2
kERRORSPREADG = 3

#: The contents ``GetMinimum`` and ``GetMaximum`` answer when none were set.
UNSET = -1111.0
#: ``TH1::kNoStats``: the frame draws no statistics box.
NO_STATS = 1 << 9
#: The moments ``GetStats`` reports, per axis: where x's, y's and z's sum of weights is.
AXIS_SUM = (2, 4, 7)
#: The sums an empty profile bin holds: ``fSumw``, ``fSumvw``, ``fSumwv2`` and ``fSumw2``.
_EMPTY = [0.0, 0.0, 0.0, 0.0]


def _points(given: Any) -> list[tuple[Any, Any]]:
    """The polygons of a ``TGraph``, a ``TMultiGraph``, or a wrapper of either."""
    graphs = given.GetListOfGraphs() if hasattr(given, "GetListOfGraphs") else [given]
    return [(np.array(g.GetX()), np.array(g.GetY())) for g in graphs]


def _hexagon(x0: float, y0: float, a: float, vertical: bool) -> tuple[list[float], list[float]]:
    """One of ``Honeycomb``'s hexagons, corners in ROOT's order from ``(x0, y0)``."""
    h = a * math.sqrt(3) / 2
    if vertical:
        return ([x0, x0, x0 + h, x0 + 2 * h, x0 + 2 * h, x0 + h],
                [y0, y0 + a, y0 + 1.5 * a, y0 + a, y0, y0 - a / 2])  # fmt: skip
    return ([x0, x0 + a / 2, x0 + 1.5 * a, x0 + 2 * a, x0 + 1.5 * a, x0 + a / 2],
            [y0, y0 + h, y0 + h, y0, y0 - h, y0 - h])  # fmt: skip


def _mean(sums: list[float]) -> float:
    """The mean of the values whose sums these are, 0 of none: ``UpdateAverage``."""
    return sums[1] / sums[0] if sums[0] else 0.0


def _spread(sums: list[float]) -> float:
    """The spread of those values about their mean: ``UpdateError``.

    Never below zero: ROOT takes the root of a difference that rounding can leave just
    short of it, and its spread of one value filled alone is then not a number.
    """
    if not sums[0]:
        return 0.0
    mean = _mean(sums)
    return math.sqrt(max(sums[2] / sums[0] - mean * mean, 0.0))


class TH2Poly(TNamed, TAttLine, TAttFill, TAttMarker, Contoured):
    """``TH2Poly()``, or ``TH2Poly(name, title, xlow, xup, ylow, yup)``: bins of any shape."""

    #: What it is to ROOT: a ``TH2`` whose cells are never used, which is not how it is made here.
    _root_bases_ = ("TH2",)

    #: The cells of the fixed grid ROOT gives a ``TH2Poly``'s x and y axes.
    GRID = 100

    #: ``TH1::kNoStats``: set by ``SetStats(kFALSE)``, and what a macro writes as ``SetStats(0)``.
    kNoStats = 1 << 9

    #: The bins, what they hold, and the regions round the range.
    _xrd_bins: PolyBins
    #: ``fCellX, xmin, xmax, fCellY, ymin, ymax``: what the constructor was told, which a macro
    #: is written with.
    _xrd_cells: tuple[int, float, float, int, float, float]

    #: How many moments ``GetStats`` gives: a profile has its values' two besides.
    _MOMENTS = 7

    def __init__(self, name: Any = "NoName", title: Any = "NoTitle", *ranges: float) -> None:
        source = name if isinstance(name, TH2Poly) else None
        super().__init__(*self._called(source, name, title))
        #: ``TH2Poly(h2p)`` copies the bins, as ROOT's copy constructor copies them.
        self._xrd_bins = source._xrd_bins.copy() if source else PolyBins(*self._booked(ranges))
        #: ``fCellX``/``fCellY`` and the two ranges, as the constructor was given them: ROOT's
        #: macro writes them back, and a floating histogram has no cell count of its own.
        self._xrd_cells = source._xrd_cells if source else self._cell_counts(ranges)
        self._titled(source, title)
        self._extremes, self._stats = [UNSET, UNSET], True
        #: What each bin was added as, where that was an object: its name is the bin's.
        self._xrd_shapes: dict[int, Any] = dict(source._xrd_shapes) if source else {}
        self._contours: np.ndarray[Any, Any] = source._contours.copy() if source else np.zeros(0)
        self.SetBit(USER_CONTOUR, source is not None and source.TestBit(USER_CONTOUR))
        self._made: list[tuple[Any, str]] = []
        self._pad: Any = None
        if self._xrd_cells[0]:  # ``nx`` and ``ny`` are the cells a fill's bin is looked for in
            self._xrd_bins.partition(self._xrd_cells[0], self._xrd_cells[3])
        self._copied(source)

    def _titled(self, source: TH2Poly | None, title: Any) -> None:
        """The axes of the one being copied, or else none yet but those the title names."""
        #: ``fXaxis``, ``fYaxis`` and ``fZaxis``, each made as it is first asked for.
        self._xrd_axes: dict[str, Any] = copy.deepcopy(source._xrd_axes) if source else {}
        if source is None:
            self.SetTitle(title)

    @staticmethod
    def _called(source: TH2Poly | None, name: Any, title: Any) -> tuple[str, str]:
        """The name and title of a new histogram, or those of the one being copied."""
        if source is None:
            return str(name), str(title)
        return str(source.GetName()), str(source.GetTitle())

    @staticmethod
    def _cell_counts(ranges: tuple[float, ...]) -> tuple[int, float, float, int, float, float]:
        """``fCellX, xmin, xmax, fCellY, ymin, ymax``: what ``TH2Poly(name, title, nx, xlow, xup,
        ny, ylow, yup)`` was told, and nothing but the two ends for a floating one."""
        given = [float(v) for v in ranges]
        if len(given) >= 6:
            return int(given[0]), given[1], given[2], int(given[3]), given[4], given[5]
        return 0, 0.0, 0.0, 0, 0.0, 0.0

    @staticmethod
    def _booked(ranges: tuple[float, ...]) -> tuple[tuple[float, ...], tuple[float, ...], bool]:
        """The ranges and whether they float, from ``TH2Poly(name, title, xlow, ...)``."""
        given = [float(v) for v in ranges]
        if len(given) >= 6:  # (name, title, nx, xlow, xup, ny, ylow, yup)
            given = [given[1], given[2], given[4], given[5]]
        return tuple(given[:2] or (0.0, 0.0)), tuple(given[2:4] or (0.0, 0.0)), not given

    def _copied(self, source: TH2Poly | None) -> None:
        """What a subclass keeps beyond the bins, carried over by ``TH2Poly(h)``.

        ROOT's copy constructor copies the whole object, so a subclass that keeps
        sums of its own puts them back here, once the bins are in place.
        """

    # -- bins ----------------------------------------------------------------------------

    def SavePrimitive(self, out: list[str], option: str = "") -> None:
        """``TH2Poly::SavePrimitive``: the statements a macro needs to remake this histogram.

        ROOT's own order: the constructor with the cell counts and ranges it was given, a
        ``TGraph`` per polygon of a bin - a ``SetPoint`` a point is not how a polygon goes into a
        macro, and the graph is added with ``AddBin`` - then the contents, the look and a
        ``Draw``. A bin holds a list of polygons, and each of them is a graph of its own.
        """
        from .core.graphs import TGraph
        from .core.hists import _appearance, _cpp_text, _number, _save_name, _written
        from .core.objects import TObject

        name = _save_name(self, str(option), testfdir=True)
        out.append("   ")
        given = [f'"{_cpp_text(self.GetName())}"', f'"{_cpp_text(self.GetTitle())}"']
        given += [_number(value) for value in self._xrd_cells]
        TObject.SavePrimitiveConstructor(out, "TH2Poly", name, ", ".join(given))
        for polygons in self._xrd_bins.polygons:
            for xs, ys in polygons:
                TGraph(len(xs), xs, ys).SavePrimitive(out, f"th2poly{name}")
        out.append("   ")
        bins = range(1, int(self.GetNumberOfBins()) + 1)
        _written(out, name, "SetBinContent", [self.GetBinContent(at) for at in bins], first=1)
        if self.GetSumw2N():
            _written(out, name, "SetBinError", [self.GetBinError(at) for at in bins], first=1)
        _appearance(self, out, name)
        TObject.SavePrimitiveDraw(out, name, str(option))

    def AddBin(self, *args: Any) -> int:
        """``AddBin(x1, y1, x2, y2)``, ``AddBin(n, x, y)`` or ``AddBin(graph)``: its number."""
        if len(args) == 4:
            x1, y1, x2, y2 = (float(v) for v in args)
            return self._xrd_bins.add([([x1, x1, x2, x2, x1], [y1, y2, y2, y1, y1])])
        if len(args) == 3:
            n = int(args[0])
            return self._xrd_bins.add([(np.asarray(args[1])[:n], np.asarray(args[2])[:n])])
        number = self._xrd_bins.add(_points(args[0]))
        self._xrd_shapes[number] = args[0]
        name = self.GetBinName(number)
        if name:
            self.SetBinName(number, name)
        return number

    def ChangePartition(self, n: int, m: int) -> None:
        """``ChangePartition``: the cells of the grid a fill's bin is looked for in."""
        self._xrd_bins.partition(n, m)

    def GetBinName(self, bin: int) -> str:
        """``GetBinName``: the name of the graph a bin is - ``Graph``, the one ROOT makes of a
        bin given by its corners - or an empty string if there is no such bin."""
        shape: Any = self._shape(int(bin))
        return str(shape.GetName()) if hasattr(shape, "GetName") else ""

    def GetBinTitle(self, bin: int) -> str:
        """``GetBinTitle``: the title of the graph a bin is, or an empty string for none."""
        shape: Any = self._shape(int(bin))
        return str(shape.GetTitle()) if hasattr(shape, "GetTitle") else ""

    def _shape(self, number: int) -> Any:
        """The graph a bin was added as, or the one ROOT makes of the corners it was given."""
        from .core.graphs import TGraph

        shape = self._xrd_shapes.get(number)
        if shape is None and 1 <= number <= self.GetNumberOfBins():
            ((xs, ys),) = self._xrd_bins.polygons[number - 1]
            shape = TGraph(len(xs), xs, ys)
            shape.SetNameTitle("Graph", "Graph")
        return shape

    def GetBins(self) -> Any:
        """``GetBins``: a list of the bins, each a ``TH2PolyBin``."""
        from .core.collections import TList

        made = TList()
        for number in range(1, self.GetNumberOfBins() + 1):
            made.Add(TH2PolyBin._of(self, number))
        return made

    def bin_graphs(self, number: int) -> list[Any]:
        """The graphs a bin is: one, or those of its ``TMultiGraph``."""
        shape = self._shape(number)
        if hasattr(shape, "GetListOfGraphs"):
            return list(shape.GetListOfGraphs())
        return [shape]

    # -- contours ------------------------------------------------------------------------

    def _level_array(self) -> np.ndarray[Any, Any]:
        return self._contours

    def _keep_levels(self, levels: Any) -> None:
        self._contours = levels

    def _painted_levels(self) -> None:
        """The levels made again, as painting in colours does unless they were given."""
        from .graphics.style import gStyle

        if not self.TestBit(USER_CONTOUR):
            self.SetContour(self.GetContour() or gStyle.GetNumberContours())

    def SetFloat(self, flag: Any = True) -> None:
        """``SetFloat``: whether a bin added outside the axes widens them.

        ROOT's float bins are the ones a ``TH2Poly`` given no range of its own starts with:
        a bin that reaches past the frame widens it, so no bin is booked before the data it
        will hold is known. A histogram whose frame was chosen up front keeps it instead,
        as ROOT's ``TH2Poly(name, title, xlow, xup, ylow, yup)`` does.
        """
        self._xrd_bins.floating = bool(flag)

    def Honeycomb(self, xstart: float, ystart: float, a: float, k: int, s: int,
                  option: str = "v") -> None:  # fmt: skip
        """``Honeycomb``: ``s`` rows of hexagons of side ``a``, ``k`` and ``k - 1`` by turns."""
        vertical = "v" in str(option).lower()
        step, shift = (a * math.sqrt(3), a * math.sqrt(3) / 2)
        along, across = (xstart, ystart + a / 2) if vertical else (ystart + a * math.sqrt(3) / 2,
                                                                    xstart)  # fmt: skip
        for row in range(int(s)):
            for i in range(int(k) if row % 2 == 0 else int(k) - 1):
                x0, y0 = (along + i * step, across) if vertical else (across, along + i * step)
                self._xrd_bins.add([_hexagon(x0, y0, a, vertical)])
            along += shift if row % 2 == 0 else -shift
            across += 1.5 * a

    # -- filling and asking --------------------------------------------------------------

    def Fill(self, x: Any, y: float = 1.0, w: float = 1.0) -> int:
        """``Fill(x, y[, w])``, or ``Fill(name, w)`` into the bin of that name: its number."""
        if isinstance(x, str):
            return self._fill_named(x, float(y))
        return self._xrd_bins.fill(float(x), float(y), float(w))

    def _fill_named(self, name: str, w: float) -> int:
        names = self.__dict__.get("_names", {})
        found = names.get(name)
        if found is None:
            return 0
        self._xrd_bins.contents[found - 1] += w
        # ROOT's ``Fill(name, w)`` counts an entry, and keeps no moments and no squared weight
        self._xrd_bins.sums[6] += 1
        return int(found)

    def FindBin(self, x: Any, y: Any, z: Any = 0.0) -> int:
        """``FindBin(x, y)``: the bin holding the point, or the region it fell in.

        A point outside every polygon is on ROOT's "sea" and answers the same region
        numbers a ``Fill`` there would: -5 inside the frame and -1 to -9 round it.
        """
        return self._xrd_bins.find(float(x), float(y))

    def Add(self, other: Any, c: float = 1.0) -> bool:
        """``Add(h, c)``: ``c`` times a ``TH2Poly`` of the same bins added, bin by bin.

        The bins must be the same polygons in the same order, not only as many: ROOT
        compares each one's box, so a polygon with one vertex moved is not that bin.
        The moments add as ROOT's do - the sum of squared weights by ``c``
        squared, the others by ``|c|`` - and the entries by ``c``.
        """
        theirs, mine = other._xrd_bins, self._xrd_bins
        if len(theirs.contents) != len(mine.contents):
            self.Error("Add", "Attempt to add histograms with different number of bins")
            return False
        if not np.array_equal(mine.boxes, theirs.boxes):
            self.Error("Add", "Attempt to add histograms with different bin limits")
            return False
        c = float(c)
        mine.contents += c * theirs.contents
        mine.overflow += c * theirs.overflow
        factors = [abs(c), c * c, abs(c), abs(c), abs(c), abs(c), 0.0, abs(c), abs(c), abs(c)]
        entries = abs(mine.sums[6] + c * theirs.sums[6])
        for at, (factor, value) in enumerate(zip(factors, theirs.sums, strict=True)):
            mine.sums[at] += factor * value
        mine.sums[6] = entries
        if mine.squares is not None or theirs.squares is not None:
            # ``TH2Poly::Add`` keeps the squared weights of both, times ``c`` squared.
            mine.sumw2()
            theirs.sumw2()
            mine.squares = mine.squares + c * c * theirs.squares
        return True

    def Merge(self, coll: Any) -> int:
        """``Merge``: each ``TH2Poly`` of the collection added in turn, as ROOT does.

        ROOT works this out as one :meth:`Add` after another, so a histogram whose bins differ
        from these - one bin more, or one outline moved - stops the merge there with ROOT's
        warning, and the ones after it are left out. The answer is the entries added up, or
        ``0`` where it stopped.
        """
        for other in coll:
            if not self.Add(other, 1.0):
                self.Warning("Merge", "An issue was encountered during the merge operation.")
                return 0
        return int(self.GetEntries())

    def SetDirectory(self, directory: Any) -> None:
        """``SetDirectory``: a ``TH2Poly`` here belongs to no directory, so there is none to
        leave or join."""

    def GetDirectory(self) -> Any:
        """``GetDirectory``: always nothing, as :meth:`SetDirectory` says."""
        return None

    def SetBinName(self, number: int, name: str) -> None:
        self.__dict__.setdefault("_names", {})[str(name)] = int(number)

    def IsInsideBin(self, binnr: int, x: float, y: float) -> bool:
        """``TH2Poly::IsInsideBin``: whether ``(x, y)`` is in the bin at ``binnr`` of its list.

        The list's places count from 0, so this is the bin ``GetBinContent`` numbers one
        higher - ROOT looks its argument up in ``fBins`` as it stands.
        """
        return self._xrd_bins.inside(int(binnr) + 1, float(x), float(y))

    def GetStats(self, stats: Any) -> None:
        """``GetStats``: the fills' moments put into the caller's array, as ROOT orders them."""
        found = self._stats_array()
        for at in range(self._MOMENTS):
            stats[at] = float(found[at])

    def GetNumberOfBins(self) -> int:
        return len(self._xrd_bins.polygons)

    # -- the grid ROOT draws it on -------------------------------------------------------
    #
    # A ``TH2Poly`` has no axis of its own: ROOT keeps a fixed 100-cell x and y axis and a
    # one-cell z, only so that the frame, the range and ``TAxis::kAxisRange`` have something
    # to be asked of. The bins are *not* these cells - a bin is a polygon by number.

    def GetDimension(self) -> int:
        return 2

    def _axis(self, letter: str, count: int, ends: Any) -> Any:
        """An axis, made once and kept - a macro titles it, and gives it a range - with the
        ends the bins have: a histogram told to float moves them as a bin is added."""
        kept = self._xrd_axes.get(letter)
        if kept is None:
            from ..booking import axis_members
            from .core.axes import TAxis

            row = axis_members(f"{letter}axis", count, 0.0, 0.0, [])
            kept = self._xrd_axes[letter] = TAxis._of(row, None)
        # Not by ``Set``, which refuses the axis of a histogram with no bins yet: 0 to 0.
        kept._row.update(fXmin=float(ends[0]), fXmax=float(ends[1]))
        return kept

    def GetXaxis(self) -> Any:
        return self._axis("x", self.GRID, self._xrd_bins.xrange)

    def GetYaxis(self) -> Any:
        return self._axis("y", self.GRID, self._xrd_bins.yrange)

    def GetZaxis(self) -> Any:
        return self._axis("z", 1, (0.0, 1.0))

    def SetTitle(self, title: Any = "") -> None:
        """``SetTitle``: the histogram's, and its axes' after a ``;`` each, as ``TH1``'s is."""
        said, *rest = str(title).replace("#;", "#semicolon").split(";", 3)
        super().SetTitle(said.replace("#semicolon", ";"))
        axes = (self.GetXaxis, self.GetYaxis, self.GetZaxis)
        for axis, called in zip(axes, rest, strict=False):
            axis().SetTitle(called.replace("#semicolon", ";"))

    def GetNcells(self) -> int:
        """ROOT's cell count: the bins, then the nine under/overflow regions round them."""
        return self.GetNumberOfBins() + REGIONS

    def GetBinContent(self, number: int) -> float:
        """A bin's content by number from 1, or a region's, -1 to -9."""
        return self._xrd_bins.content(int(number))

    def SetBinContent(self, number: int, content: float) -> None:
        number = int(number)
        if number < 0:
            self._xrd_bins.overflow[-number - 1] = float(content)
        elif 0 < number <= len(self._xrd_bins.contents):
            self._xrd_bins.contents[number - 1] = float(content)

    def GetBinError(self, number: int) -> float:
        """``GetBinError``: the root of the squared weights kept, or of the content.

        Bins are numbered from 1 and regions -1 to -9, as ``GetBinContent`` numbers them;
        0, a bin beyond the last and a region beyond the ninth have no error.
        """
        number = int(number)
        if number == 0 or number > len(self._xrd_bins.contents) or number < -REGIONS:
            return 0.0
        return self._xrd_bins.error(number)

    def SetBinError(self, number: int, error: float) -> None:
        """``SetBinError``: the squared error kept for that bin, which starts the sums.

        Setting a content afresh does not set its error, as ROOT's does not: a histogram
        that keeps squared weights keeps the ones it was given.
        """
        number = int(number)
        if number == 0 or number > len(self._xrd_bins.contents) or number < -REGIONS:
            return
        self._xrd_bins.sumw2()[self._xrd_bins.slot(number)] = float(error) ** 2

    def Sumw2(self, flag: bool = True) -> None:
        """``Sumw2``: keep the sum of squared weights per bin; ``Sumw2(false)`` drops them."""
        if not flag:
            self._xrd_bins.squares = None
        else:
            self._xrd_bins.sumw2()

    def GetSumw2N(self) -> int:
        """The length of the array of squared weights, zero while none is kept."""
        kept = self._xrd_bins.squares
        return 0 if kept is None else len(kept)

    def ClearBinContents(self) -> None:
        """``ClearBinContents``: the bins and the moments emptied. What fell outside the bins
        stays, and so do the squared weights, as ROOT leaves them."""
        self._xrd_bins.contents[:] = 0.0
        self._xrd_bins.sums[:] = [0.0] * len(self._xrd_bins.sums)

    def Reset(self, option: str = "") -> None:
        """``Reset``: :meth:`ClearBinContents`, and the squared weights too."""
        self.ClearBinContents()
        if self._xrd_bins.squares is not None:
            self._xrd_bins.squares[:] = 0.0

    def GetEntries(self) -> float:
        return float(self._xrd_bins.sums[6])

    def Integral(self, option: str = "") -> float:
        return float(self._xrd_bins.contents.sum())

    def GetMean(self, axis: int = 1) -> float:
        """``GetMean(axis)``: 1, 2, 3 for x, y, z; 11, 12, 13 for the error on each."""
        if not 1 <= axis <= 3 and not 11 <= axis <= 13:
            return 0.0
        if axis > 10:
            return self.GetMeanError(axis - 10)
        found = self._stats_array()
        return float(found[AXIS_SUM[axis - 1]] / found[0]) if found[0] else 0.0

    def GetStdDev(self, axis: int = 1) -> float:
        """``GetStdDev(axis)``: the spread, never below zero, and the error on it past 10."""
        if not 1 <= axis <= 3 and not 11 <= axis <= 13:
            return 0.0
        found = self._stats_array()
        if not found[0]:
            return 0.0
        at = AXIS_SUM[axis % 10 - 1]
        variance = max(found[at + 1] / found[0] - (found[at] / found[0]) ** 2, 0.0)
        if axis < 10:
            return math.sqrt(variance)
        count = self.GetEffectiveEntries()
        return math.sqrt(variance / (2 * count)) if count > 0 else 0.0

    GetRMS = GetStdDev

    def GetMeanError(self, axis: int = 1) -> float:
        """``GetMeanError``: the spread over the root of the effective entries."""
        count = self.GetEffectiveEntries()
        return self.GetStdDev(axis) / math.sqrt(count) if count > 0 else 0.0

    def GetStdDevError(self, axis: int = 1) -> float:
        return self.GetStdDev(axis + 10)

    def GetEffectiveEntries(self) -> float:
        """``GetEffectiveEntries``: ``(sum w) ** 2 / sum w ** 2``: the count the weights hold."""
        found = self._stats_array()
        return float(found[0] * found[0] / found[1]) if found[1] else abs(float(found[0]))

    def _stats_array(self) -> np.ndarray[Any, Any]:
        """``GetStats``' numbers from the sums: the moments, the cross term, the value's."""
        sums = self._xrd_bins.sums
        return np.array([*sums[:6], sums[7], sums[8], sums[9]])

    def GetMinimum(self, *args: Any) -> float:
        contents = self._xrd_bins.contents
        low = self._extremes[0]
        return low if low != UNSET else float(contents.min()) if len(contents) else 0.0

    def GetMaximum(self, *args: Any) -> float:
        contents = self._xrd_bins.contents
        high = self._extremes[1]
        return high if high != UNSET else float(contents.max()) if len(contents) else 0.0

    def SetMinimum(self, minimum: float = UNSET) -> None:
        self._extremes[0] = float(minimum)

    def SetMaximum(self, maximum: float = UNSET) -> None:
        self._extremes[1] = float(maximum)

    def SetStats(self, stats: bool = True) -> None:
        self._stats = bool(stats)
        self.SetBit(self.kNoStats, not stats)

    def GetOption(self) -> str:
        """``GetOption``: the draw option a saved histogram carries, which is none here."""
        return ""

    def GetBinCenter(self, number: int) -> tuple[float, float]:
        """The middle of a bin's box: where its content is written."""
        x1, x2, y1, y2 = self._xrd_bins.boxes[int(number) - 1]
        return 0.5 * (x1 + x2), 0.5 * (y1 + y2)

    # -- drawing -------------------------------------------------------------------------

    def Draw(self, option: str = "") -> None:
        """``Draw``: into the current pad - cleared first unless ``same``."""
        from .graphics.canvas import default_canvas
        from .graphics.pads import current

        self._pad = current() or default_canvas()
        if "SAME" not in str(option).upper():
            self._pad.Clear()
        self._pad.add(self, str(option))

    def _frame(self, option: str, log: bool = False) -> tuple[Any, str]:
        """The frame the bins are drawn in: the axes as they are, and the palette for ``Z``."""
        from .polypaint import wanted

        asked, axes = wanted(option), (self.GetXaxis(), self.GetYaxis())
        shown = [(1, axis.GetBinLowEdge(axis.GetFirst()), axis.GetBinUpEdge(axis.GetLast()))
                 for axis in axes]  # fmt: skip
        frame = Histogram.book(self.GetName(), *shown, title=self.GetTitle())
        for name, axis in zip(("fXaxis", "fYaxis"), axes, strict=True):
            frame._core[name].update(TNamed=dict(axis._row["TNamed"]),
                                     TAttAxis=dict(axis._row["TAttAxis"]))  # fmt: skip
        low, high = self.GetMinimum(), self.GetMaximum()
        frame._core.update(fMinimum=low, fMaximum=high)
        if asked.colour:
            self._painted_levels()
        frame._core["fContour"] = self._contours.copy()
        # Its one cell has no colour: an empty one has none, or one below a minimum below zero.
        frame._cells()[:] = 0.0 if log or low >= 0 else low - 1.0
        self._counted(frame)
        return frame, "COLZ" if asked.colour and asked.palette else "AXIS"

    def _counted(self, frame: Histogram) -> None:
        """What the statistics box is made of: the entries and the moments, which are the fills'
        and not the frame's one cell's - or that there is to be none."""
        sums, core = self._xrd_bins.sums, frame._core
        core.update(zip(("fTsumw", "fTsumw2", "fTsumwx", "fTsumwx2"), sums, strict=False),
                    fEntries=sums[6])  # fmt: skip
        frame.members["TH2"].update(fTsumwy=sums[4], fTsumwy2=sums[5], fTsumwxy=sums[7])
        if not self._stats:
            core["TNamed"]["fBits"] = int(core["TNamed"].get("fBits", 0) or 0) | NO_STATS

    def _pieces(self, option: str, log: bool = False) -> list[tuple[Any, str]]:
        """What the option paints of each bin, on a logarithmic z or not."""
        from .polypaint import pieces

        return pieces(self, option, log)

    def paint_pad(self) -> None:
        """The frame, then each bin as the option says, in place of what was painted last."""
        from .graphics.polar import replace_made

        option = next((opt for obj, opt in self._pad.primitives if obj is self), "").upper()
        log = bool(self._pad.GetLogz())
        frame, drawn = self._frame(option, log)
        axes = (frame, "AXIS SAME")  # painted again, over the bins
        replace_made(self._pad, self, [(frame, drawn), *self._pieces(option, log), axes])


class TH2PolyBin(TObject):
    """``TH2PolyBin``: one bin of a ``TH2Poly`` - its polygon, its box and what it holds.

    The bins :meth:`TH2Poly.GetBins` gives are the histogram's own, so filling one is seen in
    it; one made of a polygon alone belongs to no histogram but one of its own.
    """

    def __init__(self, poly: Any = None, bin_number: int = 0) -> None:
        super().__init__()
        self._in, self._at, self._number = TH2Poly(), 1, int(bin_number)
        if poly is not None:
            self._in.AddBin(poly)

    @classmethod
    def _of(cls, histogram: TH2Poly, number: int) -> TH2PolyBin:
        made = cls()
        made._in, made._at, made._number = histogram, number, number
        return made

    def GetPolygon(self) -> Any:
        """``GetPolygon``: the ``TGraph`` or the ``TMultiGraph`` the bin is."""
        return self._in._shape(self._at)

    def GetBinNumber(self) -> int:
        return self._number

    def GetContent(self) -> float:
        return self._in.GetBinContent(self._at)

    def SetContent(self, content: float) -> None:
        self._in.SetBinContent(self._at, content)

    def ClearContent(self) -> None:
        self.SetContent(0.0)

    def Fill(self, w: float) -> None:
        """``Fill``: added to what the bin holds, and to nothing else of the histogram."""
        self.SetContent(self.GetContent() + float(w))

    def GetArea(self) -> float:
        """``GetArea``: that of the polygon, or of all of them together."""
        return sum(float(graph.Integral()) for graph in self._in.bin_graphs(self._at))

    def IsInside(self, x: float, y: float) -> bool:
        return any(bool(graph.IsInside(x, y)) for graph in self._in.bin_graphs(self._at))

    def _side(self, at: int) -> float:
        return float(self._in._xrd_bins.boxes[self._at - 1][at])

    def GetXMin(self) -> float:
        return self._side(0)

    def GetXMax(self) -> float:
        return self._side(1)

    def GetYMin(self) -> float:
        return self._side(2)

    def GetYMax(self) -> float:
        return self._side(3)


class TProfile2Poly(UnifiedHistogram, TH2Poly):
    """``TProfile2Poly``: a ``TH2Poly`` whose bins are the means of a value filled into them.

    ``Fill(x, y, value[, w])`` averages ``value`` in the bin holding the
    point; a fill missing every bin is not kept. Like every ``TH2`` it also
    lays a grid of 100 by 100 bins over its range, and UHI's protocols see it
    through that grid, as ROOT's do: a cell's ROOT number names a polygon
    only by chance, so through the grid its bins are empty, and it cannot be
    sliced, set or serialized.
    """

    #: ROOT's ``TProfile2Poly`` bin-layout constants, as the oracle's own values give them.
    kAutoBinPTwo = 1048576
    kDifferentBinLimits = 2
    kDifferentNumberOfBins = 8

    #: The bins ``TH2Poly`` lays along each axis of its range.
    GRID = 100
    _MOMENTS = 9

    def __init__(self, name: Any = "NoName", title: Any = "NoTitle", *ranges: float) -> None:
        #: Each bin's sum of weights, of weighted values, of weighted squared values and
        #: of squared weights - ROOT's ``fSumw, fSumvw, fSumwv2, fSumw2``.
        self._sums: dict[int, list[float]] = {}
        #: The slice content of each bin, as ``SetSliceContent`` was told it.
        self._slice_contents: dict[int, float] = {}
        self._error_mode = 0
        super().__init__(name, title, *ranges)

    def _copied(self, source: TH2Poly | None) -> None:
        """Each bin's sums too: a copy of a profile is a profile of the same fills."""
        if isinstance(source, TProfile2Poly):
            self._sums = {number: list(sums) for number, sums in source._sums.items()}
            self._error_mode = source._error_mode

    def ClassName(self) -> str:
        return "TProfile2Poly"

    def Fill(  # type: ignore[override]  # a profile's fill takes the value averaged too
        self, x: Any, y: float = 1.0, value: float = 1.0, w: float = 1.0
    ) -> int:
        """``Fill(x, y, value[, w])``: ``value`` averaged into every bin holding ``(x, y)``.

        The region round the axes the point is in - the middle one when it is within them,
        whether a bin holds it or not - averages the value too, and its number is what is
        answered. Every fill adds to the moments; only those a bin took are entries.
        """
        x, y, value, w = float(x), float(y), float(value), float(w)
        bins = self._xrd_bins
        region = 0
        if bins.polygons:
            region = bins.region(x, y)
            self._filled(region, value, w)
        taken = bins.holding(x, y)
        for number in taken:
            self._filled(number, value, w)
        bins.moments(w, x, y)
        sums = bins.sums
        sums[6] += len(taken) - 1
        sums[7] += w * x * y
        sums[8] += w * value
        sums[9] += w * value * value
        return region

    def SetSliceContent(self, binnr: int, value: float) -> None:
        """``SetSliceContent``: the slice histogram's content for one bin, kept as ROOT keeps it.

        ROOT stores one slice histogram per bin; the content is what a caller reads back, so it
        is what is stored here.
        """
        self._slice_contents[int(binnr)] = float(value)

    def GetSliceContent(self, binnr: int) -> float:
        """The slice content set for one bin, 0 when nothing was set."""
        return self._slice_contents.get(int(binnr), 0.0)

    def _filled(self, number: int, value: float, weight: float) -> None:
        """One fill of one bin's - or one region's - sums, and the mean it now holds."""
        sums = self._sums.setdefault(number, [0.0, 0.0, 0.0, 0.0])
        sums[0] += weight
        sums[1] += weight * value
        sums[2] += weight * value * value
        sums[3] += weight * weight
        self._shown(number, _mean(sums))

    def _shown(self, number: int, content: float) -> None:
        """What one bin - or one region - is drawn with, and answers as its content."""
        bins = self._xrd_bins
        if number > 0:
            bins.contents[number - 1] = content
        else:
            bins.overflow[-number - 1] = content

    def SetContentToAverage(self) -> None:
        """``SetContentToAverage``: each bin's content is the mean of its values, as it is
        after every fill."""
        for number, sums in self._sums.items():
            self._shown(number, _mean(sums))

    def SetContentToError(self) -> None:
        """``SetContentToError``: each bin's content is the spread of its values, until the
        next fill puts that bin's mean back."""
        for number, sums in self._sums.items():
            self._shown(number, _spread(sums))

    def Reset(self, option: str = "") -> None:
        """``Reset``: the bins' contents and sums back to nothing, and the moments.

        ROOT's does not know of what a profile adds to a ``TH2Poly``: the regions round
        the axes keep their means, and the sums of the values theirs.
        """
        self._sums = {number: sums for number, sums in self._sums.items() if number < 0}
        bins = self._xrd_bins
        bins.contents[:] = 0.0
        bins.sums = [0.0] * 8 + bins.sums[8:]

    def Merge(self, collection: Any) -> int:
        """``Merge``: every profile of ``collection`` added bin by bin into this one.

        A profile is its bins' sums, so those add - the mean a bin then holds is
        recomputed - and so do the moments and the regions' sums. The answer is 1, or -1
        with a line on standard output when there is nothing to add or it is binned
        otherwise - a profile with other bins than the collection's, which ROOT reads past
        the end of, is told so too.
        """
        others = [getattr(one, "value", one) for one in collection]  # of an array's, pointers
        if not others:
            return self._unmerged("No objects to be merged ")
        if {one.GetNumberOfBins() for one in others} != {self.GetNumberOfBins()}:
            return self._unmerged("Bin numbers of TProfile2Polys to be merged differ!")
        for other in others:
            for at, value in enumerate(list(other._xrd_bins.sums)):
                self._xrd_bins.sums[at] += value
            self._merged(other)
        self.SetContentToAverage()
        return 1

    @staticmethod
    def _unmerged(why: str) -> int:
        print(f"[FAIL] TProfile2Poly::Merge: {why}")
        return -1

    def _merged(self, other: TProfile2Poly) -> None:
        """The sums of another's bins and regions added to this one's."""
        for number, sums in list(other._sums.items()):
            mine = self._sums.setdefault(number, [0.0, 0.0, 0.0, 0.0])
            for at, value in enumerate(list(sums)):
                mine[at] += value

    def GetOverflowContent(self, idx: int) -> float:
        """``GetOverflowContent``: the weights filled in one of the nine regions, from 0."""
        return self._sums.get(-int(idx) - 1, _EMPTY)[0]

    def PrintOverflowRegions(self) -> None:
        """``PrintOverflowRegions``: the nine regions' weights as they lie round the axes."""
        weights = [self.GetOverflowContent(at) for at in range(REGIONS)]
        for at in range(0, REGIONS, 3):
            print("".join(f"\t{weight:g}\t" for weight in weights[at : at + 3]))
        print(f"Total: {sum(weights):g}")

    # -- the grid every TH2 has ---------------------------------------------------------

    def GetDimension(self) -> int:
        return 2

    def GetNbinsX(self) -> int:
        return self.GRID

    GetNbinsY = GetNbinsX

    def GetNcells(self) -> int:
        return (self.GRID + 2) ** 2

    def GetSumw2N(self) -> int:
        return 0

    def GetBin(self, binx: int, biny: int = 0, binz: int = 0) -> int:
        """``TH2::GetBin``: the grid cell's ROOT number, x running fastest."""
        return int(binx) + (self.GRID + 2) * int(biny)

    def FindBin(self, x: float, y: float = 0.0, z: float = 0.0) -> int:
        """The bin holding ``(x, y)``, or the region round the range it fell in."""
        return self._xrd_bins.find(float(x), float(y))

    def GetBinContent(self, *args: Any) -> float:
        """``GetBinContent(bin)``, or of the grid cell ``(binx, biny)``: a bin's mean.

        A profile that has no bins reads 0, as ROOT's does: ``TProfile2Poly``'s constructor
        with a range registers no bins at all - the 6.40 oracle answers
        ``GetNumberOfBins() == 0`` and 0.0 in every bin, regions included, after 10 000
        fills - while a profile built from ``AddBin`` has them and keeps what it is given
        (the oracle: ``GetNumberOfBins() == 100``, a region holding 2.0 from the values 1
        and 3, and its entries).
        """
        number = self.GetBin(*args) if len(args) > 1 else int(args[0])
        if self.GetNumberOfBins() == 0:
            return 0.0
        return TH2Poly.GetBinContent(self, number)

    def GetBinEntries(self, bin: int) -> float:
        return self._sums.get(int(bin), _EMPTY)[0]

    def GetBinEntriesW2(self, bin: int) -> float:
        """``GetBinEntriesW2``: the sum of the squared weights filled into that bin."""
        return self._sums.get(int(bin), _EMPTY)[3]

    def GetBinEntriesVW(self, bin: int) -> float:
        """``GetBinEntriesVW``: the sum of the values filled into that bin, weighted."""
        return self._sums.get(int(bin), _EMPTY)[1]

    def GetBinEntriesWV2(self, bin: int) -> float:
        """``GetBinEntriesWV2``: the sum of the squared values, weighted."""
        return self._sums.get(int(bin), _EMPTY)[2]

    def GetBinEffectiveEntries(self, bin: int) -> float:
        """``GetBinEffectiveEntries``: ``(sum w) ** 2 / sum w ** 2`` in that bin."""
        weight, _, _, squares = self._sums.get(int(bin), _EMPTY)
        return weight * weight / squares if squares else 0.0

    def GetBinError(self, *args: Any) -> float:
        """The error on a bin's mean, or on the spread of its values, as the option says.

        ROOT's ``kERRORSPREAD`` (``SetErrorOption("s")``) is the root of the mean of the
        squared deviations - the spread of what was filled - and the default is that over
        the root of the bin's effective entries, the error on the mean. A bin nothing was
        filled into has none, rather than ROOT's division by zero.
        """
        number = self.GetBin(*args) if len(args) > 1 else int(args[0])
        spread = _spread(self._sums.get(number, _EMPTY))
        if self._error_mode == kERRORSPREAD:
            return spread
        count = self.GetBinEffectiveEntries(number)
        return spread / math.sqrt(count) if count > 0 else 0.0

    def SetErrorOption(self, option: Any) -> None:
        """``SetErrorOption``: ``kERRORSPREAD``, or ``"s"``, for the spread of the means;
        anything else - ``kERRORMEAN``, ``""`` - for the error on each mean."""
        if isinstance(option, str):
            self._error_mode = kERRORSPREAD if option.strip().lower() == "s" else kERRORMEAN
        else:
            self._error_mode = kERRORSPREAD if int(option) == kERRORSPREAD else kERRORMEAN

    def GetErrorOption(self) -> str:
        return "s" if self._error_mode == kERRORSPREAD else ""

    # -- UHI, through the grid -----------------------------------------------------------

    def variances(self, flow: bool = False) -> Any:
        return _grid_by_copy(self, lambda *cell: self.GetBinError(*cell) ** 2, flow)

    def counts(self, flow: bool = False) -> Any:
        return _grid_by_copy(self, lambda *cell: self.GetBinEntries(self.GetBin(*cell)), flow)

    def __getitem__(self, index: Any) -> Any:
        cells = _compute_common_index(self, index)
        if not all(isinstance(cell, int) for cell in cells):
            raise UnsupportedFeatureError(
                "A TProfile2Poly cannot be sliced: its bins are polygons, not the grid a "
                "slice would cut. Index one bin at a time, or ask GetBinContent."
            )
        return self.GetBinContent(*cells)

    def __setitem__(self, index: Any, value: Any) -> None:
        raise UnsupportedFeatureError(
            "A TProfile2Poly's bins cannot be set: each is the mean of what was filled into "
            "it, which a mean alone does not say. Fill it instead."
        )

    def _to_uhi_(self) -> dict[str, Any]:
        raise UnsupportedFeatureError(
            "A TProfile2Poly cannot be written as UHI's histogram: its bins are polygons, "
            "which UHI's serialization has no axis for."
        )


class TProfile2PolyBin(TH2PolyBin):
    """``TProfile2PolyBin``: one polygon bin of a :class:`TProfile2Poly` with weighted moments."""

    def __init__(self, poly: Any = None, bin_number: int = 0) -> None:
        super().__init__(poly, bin_number)
        self._sumw = 0.0
        self._sumvw = 0.0
        self._sumw2 = 0.0
        self._sumwv2 = 0.0
        self._average = 0.0
        self._error = 0.0
        self._error_mode = kERRORMEAN

    def ClassName(self) -> str:
        return "TProfile2PolyBin"

    def GetSumw(self) -> float:
        return self._sumw

    def GetSumvw(self) -> float:
        return self._sumvw

    def GetSumw2(self) -> float:
        return self._sumw2

    def GetSumwv2(self) -> float:
        return self._sumwv2

    def GetAverage(self) -> float:
        return self._average

    def GetError(self) -> float:
        return self._error

    def ClearContent(self) -> None:
        super().ClearContent()
        self._sumw = self._sumvw = self._sumw2 = self._sumwv2 = 0.0
        self._average = self._error = 0.0
