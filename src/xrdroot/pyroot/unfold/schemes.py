"""``TUnfoldBinning``: bins in several variables, laid out as one row.

A node of the engine's tree (:class:`xrdroot.unfold.binning.Scheme`) has ROOT's names, makes
ROOT's histograms and *bin maps* - for each global bin, the histogram bin it belongs in - and is
written to a file with its axes, its bins' names and the function that weights its bins.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from itertools import pairwise
from typing import Any

import numpy as np

from ...unfold import Axis, Scheme
from ...unfold.binning import Layout
from ...unfold.inversion import Matrix
from ...writer import ObjString
from ..core.axes import TAxis
from ..core.collections import TObjArray, TObjString
from ..core.hists import TH1D, TH2D, TH3D
from ..core.objects import TNamed
from ..core.strings import TString
from ..core.wrapping import register_members, unwrap, wrap
from ..vectors import TVectorD
from .cells import add, cells, errors, give, plane

__all__ = ["TUnfoldBinning"]

#: The letters that steer which of a distribution's bins go into a histogram, and how.
STEERING = "CUO0123456789"


def _text(value: Any) -> str | None:
    """A ``const char*``: nothing for a null pointer."""
    return str(value) if isinstance(value, str) or value else None


def _edges_of(axis: TAxis) -> tuple[float, ...]:
    """The edges of a ``TAxis``, each bin's lower one and the last one's upper."""
    count = axis.GetNbins()
    return (*(float(axis.GetBinLowEdge(at + 1)) for at in range(count)),
            float(axis.GetBinUpEdge(count)))  # fmt: skip


class TUnfoldBinning(TNamed):
    """``TUnfoldBinning``: a node of a binning scheme, with its own bins and the nodes below."""

    CLASS_TITLE = "Complex binning schemes for TUnfoldDensity"

    #: The class a file calls it.
    classname = "TUnfoldBinning"

    #: ``MAXDIM``: the most axes one distribution may have.
    MAXDIM = 32

    def __init__(self, name: Any = None, *rest: Any) -> None:
        """``TUnfoldBinning(name, nBins, binNames)``, or of one axis and whether its flow bins
        are counted: ``TUnfoldBinning(axis, includeUnderflow, includeOverflow)``."""
        if isinstance(name, TAxis):
            super().__init__(name.GetName(), name.GetTitle())
            self._hang(Scheme(name.GetName()))
            self.AddAxis(name, *rest)
            return
        label = _text(name) or ""
        super().__init__(label, label)
        size = rest[0] if rest else 0
        names = rest[1] if len(rest) > 1 else None
        self._hang(Scheme(label, [each for each in (_text(names) or "").split(";") if each],
                          int(size)))  # fmt: skip

    def _hang(self, node: Scheme) -> None:
        """Stand for ``node``, and be found from it."""
        self._node = node
        self._factor: Any = None
        node.owner = self

    @property
    def scheme(self) -> Scheme:
        """The engine's node this one stands for."""
        return self._node

    # - building the tree

    def AddBinning(self, binning: Any, nBins: int = 0, binNames: Any = None) -> Any:
        """``AddBinning``: a node below this one, given or made of a name and its plain bins."""
        if not isinstance(binning, TUnfoldBinning):
            binning = TUnfoldBinning(binning, nBins, binNames)
        child: TUnfoldBinning = binning
        parent = child.GetParentNode()
        if parent is not None:
            self.Error("AddBinning", 'binning "%s" already has parent "%s", can not be added to %s',
                       child.GetName(), parent.GetName(), self.GetName())  # fmt: skip
            return None
        self._node.add_child(child.scheme)
        return child

    def AddAxis(self, name: Any, *rest: Any) -> bool:
        """``AddAxis``: one more variable, by its edges, by an even binning or as a ``TAxis``.

        A script may leave out whether it has an underflow and an overflow bin: it has neither.
        """
        if isinstance(name, TAxis):
            return self._add_axis(str(name.GetTitle()), _edges_of(name), *rest)
        count = int(rest[0])
        if count <= 0:
            self.Fatal("AddAxis", "number of bins %d is not positive", count)
        if len(rest) == 4:
            return self._add_axis(str(name), [float(rest[1][at]) for at in range(count + 1)],
                                  *rest[2:])  # fmt: skip
        low, high = float(rest[1]), float(rest[2])
        if not low < high or not math.isfinite(high - low):
            self.Fatal("AddAxis", "xmin=%f required to be smaller than xmax=%f", low, high)
        return self._add_axis(str(name), Axis.even("", count, low, high, False, False).edges,
                              *rest[3:])  # fmt: skip

    def _add_axis(self, name: str, edges: Sequence[float], under: Any = False,
                  over: Any = False) -> bool:  # fmt: skip
        if self.HasUnconnectedBins():
            self.Fatal("AddAxis", "node already has %d bins without axis", self._node.size)
        if len(edges) < 2:
            self.Fatal("AddAxis", "number of bins %d is not positive", len(edges) - 1)
        for at, (low, high) in enumerate(pairwise(edges), 1):
            if not low < high:
                self.Fatal("AddAxis", "bins not in order x[%d]=%f <= %f=x[%d]",
                           at, high, low, at - 1)  # fmt: skip
        self._node.add_axis(Axis(name, tuple(edges), bool(under), bool(over)))
        return True

    def SetBinFactorFunction(self, normalisation: float, userFunc: Any = None) -> None:
        """``SetBinFactorFunction``: weight each bin by a function of its centre."""
        self.SetBinFactor(normalisation, userFunc)

    def SetBinFactor(self, normalisation: float, factors: Any) -> None:
        """``SetBinFactor``: a constant, times a ``TF1`` - or a ``TVectorD``, bin by bin."""
        self._factor, self._node.constant = factors, float(normalisation)
        if isinstance(factors, TVectorD):
            self._node.weight = list(factors)
        elif factors is not None:
            self._node.weight = self._weigh
        else:
            self._node.weight = None

    def _weigh(self, centres: Sequence[float]) -> float:
        """The function at a bin's centre, with the parameters it has now."""
        return float(self._factor.EvalPar(list(centres), self._factor.GetParameters()))

    # - walking it

    def GetChildNode(self) -> Any:
        return next((child.owner for child in self._node.children), None)

    def GetParentNode(self) -> Any:
        return None if self._node.parent is None else self._node.parent.owner

    def _beside(self, step: int) -> Any:
        """The node before or after this one, among those of one parent."""
        if self._node.parent is None:
            return None
        family = self._node.parent.children
        at = family.index(self._node) + step
        return family[at].owner if 0 <= at < len(family) else None

    def GetPrevNode(self) -> Any:
        return self._beside(-1)

    def GetNextNode(self) -> Any:
        return self._beside(1)

    def FindNode(self, name: Any = None) -> Any:
        """``FindNode``: the first node of this name from here down, or this one for none."""
        found = self._node.find(_text(name))
        return None if found is None else found.owner

    # - the bins

    def GetStartBin(self) -> int:
        return self._node.first

    def GetEndBin(self) -> int:
        return self._node.last

    def GetDistributionNumberOfBins(self) -> int:
        return self._node.size

    def GetDistributionDimension(self) -> int:
        return len(self._node.axes)

    def GetDistributionBinning(self, axis: int) -> Any:
        """``GetDistributionBinning``: an axis's edges, as a ``TVectorD``."""
        edges = self._node.axes[int(axis)].edges
        return TVectorD(len(edges), list(edges))

    def GetDistributionAxisLabel(self, axis: int) -> TString:
        return TString(self._node.labels[int(axis)])

    def GetDistributionAverageBinSize(self, axis: int, includeUnderflow: bool,
                                      includeOverflow: bool) -> float:  # fmt: skip
        """``GetDistributionAverageBinSize``: the mean width of an axis's bins."""
        if not 0 <= axis < len(self._node.axes):
            self.Error("GetDistributionAverageBinSize", "axis %d does not exist", axis)
            return 0.0
        return self._node.axes[axis].mean_width(bool(includeUnderflow), bool(includeOverflow))

    def GetDistributionUnderflowBinWidth(self, axis: int) -> float:
        return self._node.axes[int(axis)].width(-1)

    def GetDistributionOverflowBinWidth(self, axis: int) -> float:
        return self._node.axes[int(axis)].width(self._node.axes[int(axis)].inner)

    def GetDistributionBinCenter(self, axis: int, bin: int) -> float:
        return self._node.axes[int(axis)].centre(int(bin))

    def HasUnderflow(self, axis: int) -> bool:
        return self._node.axes[int(axis)].underflow

    def HasOverflow(self, axis: int) -> bool:
        return self._node.axes[int(axis)].overflow

    def HasUnconnectedBins(self) -> bool:
        """``HasUnconnectedBins``: whether the node has bins that are on no axis."""
        return not self._node.axes and self._node.size > 0

    def GetUnconnectedBinName(self, bin: int) -> Any:
        """``GetUnconnectedBinName``: what a bin on no axis is called, if it has a name."""
        if not self.HasUnconnectedBins() or bin >= len(self._node.names):
            return None
        return TObjString(self._node.names[bin])

    def IsBinFactorGlobal(self) -> bool:
        return self._factor is None

    def GetGlobalFactor(self) -> float:
        return self._node.constant

    def GetBinName(self, iBin: int) -> TString:
        return TString(self._node.name_of(int(iBin)))

    def GetBinSize(self, iBin: int) -> float:
        return self._node.size_of(int(iBin))

    def GetBinFactor(self, iBin: int) -> float:
        return self._node.factor_of(int(iBin))

    def GetBinUnderflowOverflowStatus(self, iBin: int, *into: Any) -> tuple[int, int]:
        """``GetBinUnderflowOverflowStatus``: on which axes, as bits, a bin is outside."""
        found = self._node.outer_status(int(iBin))
        give(into, found[: len(into)])
        return found

    def GetBinNeighbours(self, globalBin: int, axis: int, prev: Any, distPrev: Any, next: Any,
                         distNext: Any, isPeriodic: bool = False) -> int:  # fmt: skip
        """``GetBinNeighbours``: the bins on either side along an axis, and how far they are."""
        *found, fault = self._node.neighbours(int(globalBin), int(axis), bool(isPeriodic))
        give((prev, distPrev, next, distNext), found)
        return int(fault)

    def GetGlobalBinNumber(self, x: Any, *rest: Any) -> int:
        """``GetGlobalBinNumber(x, y, ...)``, or of an array, with where to say what is outside.

        A place that is in no bin is in bin zero, which no node has.
        """
        node = self._node
        if not node.axes:
            self.Fatal("GetBinNumber", "no axes are defined for node %s", self.GetName())
        if isinstance(x, (int, float, np.number)):
            if 1 + len(rest) != len(node.axes):
                self.Fatal("GetBinNumber", "called with %d argument%s for %d dimensional "
                            "distribution", 1 + len(rest), "s" if rest else "",
                            len(node.axes))  # fmt: skip
            x, rest = (x, *rest), ()
        bins = [axis.find(float(x[at])) for at, axis in enumerate(node.axes)]
        give(rest, node.outside(bins)[: len(rest)])
        return max(node.ravel(bins), 0)

    # - histograms and bin maps

    def CreateEmptyBinMap(self) -> Matrix:
        """``CreateEmptyBinMap``: no global bin goes anywhere yet."""
        return self._node.empty_map()

    def SetBinMapEntry(self, binMap: Any, globalBin: int, destBin: int) -> None:
        """``SetBinMapEntry``: send one global bin to a histogram bin."""
        most = self._node.root.last + 1
        if not 0 <= globalBin < most:
            self.Error("SetBinMapEntry", "global bin number %d outside range (max=%d)",
                       globalBin, most)  # fmt: skip
            return
        binMap[globalBin] = destBin

    def FillBinMap1D(self, binMap: Any, axisSteering: Any, firstBinX: int) -> int:
        """``FillBinMap1D``: send this node's bins, and those below, to bins from ``firstBinX``."""
        text, at = _text(axisSteering), int(firstBinX)
        for node in self._node.walk():
            kept = len(node.kept_axes(text))
            if node.axes and kept != 1:
                self.Error("FillBinMap1D", "distribution %s with steering=%s is not 1D",
                           node.label, text)  # fmt: skip
                continue
            at += self._send(node, text, at, binMap)
        return at

    @staticmethod
    def _send(node: Scheme, text: str | None, start: int, into: Any) -> int:
        """One node's own bins put in a bin map from ``start``: how many there are."""
        found = node.empty_map()
        used = node.map_own(text, start, found)
        for at in np.flatnonzero(found >= 0):
            into[int(at)] = int(found[at])
        return used

    def DecodeAxisSteering(self, axisSteering: Any, options: str, isOptionGiven: Any) -> None:
        """``DecodeAxisSteering``: for each option, the axes it was given for, as bits."""
        found = self._steered(axisSteering, str(options))
        for at, option in enumerate(str(options)):
            isOptionGiven[at] = sum(1 << axis for axis in found[option])

    def _steered(self, text: Any, options: str) -> dict[str, frozenset[int]]:
        """For each option, the axes it was given for; a pattern that says nothing is named."""
        steering = self._node.steering(_text(text), options)
        for pattern in steering.malformed:
            self.Error("DecodeAxisSteering", 'steering "%s" does not end with [options]', pattern)
        return steering.axes

    def _complain(self, text: str | None) -> None:
        """Name a pattern that says nothing, once for each node ROOT reads the steering at."""
        times = 1 if self._node.only is not None else sum(1 for _ in self._node.walk())
        for _ in range(times):
            self._steered(text, "")

    def GetTH1xNumberOfBins(self, originalAxisBinning: bool = True,
                            axisSteering: Any = None) -> int:  # fmt: skip
        """``GetTH1xNumberOfBins``: how many bins a histogram of this node's bins has along x."""
        return self._node.layout(1 if originalAxisBinning else 0, _text(axisSteering)).bins[0]

    def layout(self, most: int, text: str | None) -> tuple[Layout, list[Any], list[str]]:
        """What histogram the bins fit in, its constructor's arguments, and its axis titles."""
        self._complain(text)
        found = self._node.layout(most, text)
        if not found.axes:
            count = found.bins[0]
            return found, [count, 0.5, count + 0.5], [self.GetName()]
        axes = [self._node.only.axes[at] for at in found.axes]
        spec = [part for axis in axes for part in (axis.inner, np.array(axis.edges))]
        return found, spec, [axis.name for axis in axes]

    def CreateHistogram(self, histogramName: Any, originalAxisBinning: bool = False,
                        binMap: Any = None, histogramTitle: Any = None,
                        axisSteering: Any = None) -> Any:  # fmt: skip
        """``CreateHistogram``: an empty histogram for this node's bins, and its bin map."""
        hist, found = self.booked(histogramName, originalAxisBinning, histogramTitle, axisSteering)
        self._mapped_to(binMap, found, axisSteering)
        return hist

    def _mapped_to(self, target: Any, found: Matrix, steering: Any) -> None:
        """The bin map, where one was asked for - for which ROOT reads the steering again."""
        if target is not None:
            self._complain(_text(steering))
        give([target], [found])

    def booked(self, name: Any, original: bool, title: Any, steering: Any) -> tuple[Any, Matrix]:
        """The histogram ``CreateHistogram`` makes, and its bin map."""
        text = _text(steering)
        found, spec, labels = self.layout(3 if original else 0, text)
        if original and not found.axes:
            self.Warning("CreateHistogram", "Original binning can not be represented as THxx")
        heading = _text(title)
        if heading is None:
            heading = ";".join([str(name), *labels])
        hist = {0: TH1D, 1: TH1D, 2: TH2D, 3: TH3D}[len(found.axes)](str(name), heading, *spec)
        return hist, self.mapped(hist, found, text)

    def mapped(self, hist: Any, found: Layout, text: str | None) -> Matrix:
        """Where each global bin goes in a histogram of this layout."""
        into = self._node.empty_map()
        if found.axes:
            self._node.map_axes(text, lambda bins: hist.GetBin(*bins), into)
        else:
            self._node.map_plain(text, self._node.root.first, into)
        return into

    def CreateErrorMatrixHistogram(self, histogramName: Any, originalAxisBinning: bool,
                                   binMap: Any = None, histogramTitle: Any = None,
                                   axisSteering: Any = None) -> Any:  # fmt: skip
        """``CreateErrorMatrixHistogram``: this node's bins along both axes, and the bin map."""
        hist, found = self.squared(histogramName, originalAxisBinning, histogramTitle, axisSteering)
        self._mapped_to(binMap, found, axisSteering)
        return hist

    def squared(self, name: Any, original: bool, title: Any, steering: Any) -> tuple[Any, Matrix]:
        """The histogram ``CreateErrorMatrixHistogram`` makes, and its bin map."""
        text = _text(steering)
        found, spec, labels = self.layout(1 if original else 0, text)
        if original and not found.axes:
            self.Info("CreateErrorMatrixHistogram",
                      "Original binning can not be represented on one axis")  # fmt: skip
        heading = _text(title)
        if heading is None:
            heading = ";".join([str(name), *labels])
        hist = TH2D(str(name), heading, *spec, *spec)
        into = self._node.empty_map()
        if found.axes:
            self._node.map_axes(text, lambda bins: int(bins[0]), into)
        else:
            self._node.map_plain(text, self._node.root.first, into)
        return hist, into

    @staticmethod
    def CreateHistogramOfMigrations(
        xAxis: TUnfoldBinning, yAxis: TUnfoldBinning, histogramName: Any,
        originalXAxisBinning: bool = False, originalYAxisBinning: bool = False,
        histogramTitle: Any = None,
    ) -> Any:  # fmt: skip
        """``CreateHistogramOfMigrations``: one scheme's bins along x and another's along y."""
        _, across, (xname, *_) = xAxis.layout(1 if originalXAxisBinning else 0, None)
        _, along, (yname, *_) = yAxis.layout(1 if originalYAxisBinning else 0, None)
        heading = _text(histogramTitle)
        if heading is None:
            heading = f"{histogramName};{xname};{yname}"
        return TH2D(str(histogramName), heading, *across, *along)

    def ExtractHistogram(self, histogramName: Any, globalBins: Any,
                         globalBinsEmatrix: Any = None, originalAxisBinning: bool = True,
                         axisSteering: Any = None) -> Any:  # fmt: skip
        """``ExtractHistogram``: this node's part of a histogram of all the global bins."""
        hist, sent = self.booked(histogramName, originalAxisBinning, None, axisSteering)
        source = np.arange(self._node.root.first, self._node.root.last)
        target = sent[source]
        source, target = source[target >= 0], target[target >= 0]
        if not len(source):
            return None
        add(hist, target, np.asarray(cells(globalBins), dtype=np.float64)[source])
        if globalBinsEmatrix is None:
            squares = errors(globalBins)[source]
        else:
            wanted = plane(globalBinsEmatrix, cells(globalBinsEmatrix)).T[np.ix_(source, source)]
            squares = np.where(target[:, None] == target, wanted, 0.0).sum(axis=1)
        total = np.bincount(target, squares)
        for at in np.flatnonzero(total > 0.0):
            hist.SetBinError(int(at), math.sqrt(total[at]))
        return hist

    # - what it looks like

    def PrintStream(self, out: Any, indent: int = 0, debug: int = 0) -> None:
        """``PrintStream``: the scheme, a node to a paragraph, on a C++ stream."""
        for piece in self._lines(int(indent), int(debug)):
            out << piece

    def _lines(self, indent: int, debug: int) -> Iterator[Any]:
        """What :meth:`PrintStream` writes, its numbers left to the stream to format."""
        node, margin = self._node, "  " * indent
        count = node.last - node.first
        yield (f'{margin}TUnfoldBinning "{self.GetName()}" has {count} bin{"s" * (count != 1)} '
               f"[{node.first},{node.last}] nTH1x={self.GetTH1xNumberOfBins()}\n")  # fmt: skip
        if node.size:
            yield f"{margin} distribution: {node.size} bins\n"
            yield from (f"{margin}{line}\n" for line in _described(node))
            if debug > 0:
                for at in range(node.first, node.last):
                    yield from (f"{margin}{node.name_of(at)} size=", node.size_of(at), " factor=",
                                node.factor_of(at), "\n")  # fmt: skip
        for child in node.children:
            yield from child.owner._lines(indent + 1, debug)

    # - in a file

    @property
    def members(self) -> dict[str, Any]:
        """The members ROOT writes, each node of the tree with pointers to those around it."""
        node = self._node
        axes, labels = TObjArray(), TObjArray()
        for axis in node.axes:
            axes.Add(TVectorD(len(axis.edges), list(axis.edges)))
        for label in node.labels:
            labels.Add(ObjString(label))
        under = sum(bool(axis.underflow) << at for at, axis in enumerate(node.axes))
        over = sum(bool(axis.overflow) << at for at, axis in enumerate(node.axes))
        return {
            "fName": self.GetName(), "fTitle": self.GetTitle(),
            "parentNode": self.GetParentNode(), "childNode": self.GetChildNode(),
            "nextNode": self.GetNextNode(), "prevNode": self.GetPrevNode(),
            "fAxisList": axes, "fAxisLabelList": labels,
            "fHasUnderflow": under, "fHasOverflow": over,
            "fDistributionSize": node.size, "fFirstBin": node.first, "fLastBin": node.last,
            "fBinFactorFunction": unwrap(self._factor), "fBinFactorConstant": node.constant,
        }  # fmt: skip

    @classmethod
    def read(cls, held: dict[str, Any]) -> TUnfoldBinning:
        """A node, and those below it, from the members a file holds.

        Each child points to the next, and every node back to the one it came from; those
        going back are the nodes already being made.
        """
        members = _flat(held)
        made = cls(*_distribution(members))
        made.SetTitle(members["TNamed"]["fTitle"])
        made._read_axes(members)
        made.SetBinFactor(members["fBinFactorConstant"], _weight(members["fBinFactorFunction"]))
        child = members["childNode"]
        while child is not None:
            made.AddBinning(_class_of(child).read(child))
            child = _flat(child)["nextNode"]
        return made

    def _read_axes(self, members: dict[str, Any]) -> None:
        """The axes a file holds, whose bins outside are a bit each of two numbers."""
        under, over = int(members["fHasUnderflow"]), int(members["fHasOverflow"])
        held = zip(_labels(members), members["fAxisList"], strict=False)
        for at, (name, edges) in enumerate(held):
            inner = [float(edge) for edge in edges["fElements"]]
            self._add_axis(name, inner, bool(under >> at & 1), bool(over >> at & 1))


def _flat(held: dict[str, Any]) -> dict[str, Any]:
    """A node's members, whichever class it was: one read from a document keeps them in its base."""
    return {**held, **(held.get("TUnfoldBinning") or {})}


def _class_of(held: dict[str, Any]) -> type[TUnfoldBinning]:
    """The class of a node below another: one read from a document has this one for its base."""
    from .xml import TUnfoldBinningXML

    return TUnfoldBinningXML if "TUnfoldBinning" in held else TUnfoldBinning


def _labels(members: dict[str, Any]) -> list[str]:
    """The names of the axes a file holds, or - without axes - of the bins."""
    return [str(each["fString"]) for each in members["fAxisLabelList"]]


def _distribution(members: dict[str, Any]) -> tuple[Any, ...]:
    """A node's name, with how many bins it has and their names where it has no axes."""
    name = members["TNamed"]["fName"]
    if len(members["fAxisList"]):
        return (name,)
    return name, int(members["fDistributionSize"]), ";".join(_labels(members))


def _weight(held: Any) -> Any:
    """What weights the bins, as a file holds it: a function, or a vector's members."""
    return TVectorD(len(held["fElements"]), held["fElements"]) if isinstance(held, dict) else (
        wrap(held))  # fmt: skip


def _described(node: Scheme) -> Iterator[str]:
    """A node's axes, or the names of its bins, a line each."""
    for axis in node.axes:
        flows = " plus underflow" * axis.underflow + " plus overflow" * axis.overflow
        yield f'  "{axis.name}" nbin={axis.inner}{flows}'
    if not node.axes:
        yield " no axis"
        yield " names: " + ";".join(node.names[: node.size])



register_members("TUnfoldBinning", TUnfoldBinning.read)
