"""``REveCaloData``: what is in a calorimeter, in slices, and which of its cells are selected."""

from __future__ import annotations

import math
from typing import Any, TypeAlias

import numpy as np

from ...cppstd.containers import std
from ...eve.algebra import single
from ...eve.calo import Cell
from ...eve.calo import theta_of as _theta_of
from ..core.strings import TString
from .aunts import REveAuntAsList, REveSecondarySelectable
from .base import Rooted, accessors
from .element import REveElement, live_manager

__all__ = ["REveCaloData", "REveCaloDataHist", "REveCaloDataSelector",
           "REveCaloDataSliceSelector", "REveCaloDataVec"]  # fmt: skip

#: The bits of a selected cell's number that say which tower it is; those above say the slice.
TOWER_BITS = 24


class CellId_t(Rooted):
    """``REveCaloData::CellId_t``: a tower, a slice, and how much of the cell is meant."""

    def __init__(self, tower: Any = 0, piece: Any = 0, fraction: Any = 1.0) -> None:
        self.fTower, self.fSlice, self.fFraction = int(tower), int(piece), float(fraction)


class CellData_t(Rooted):
    """``REveCaloData::CellData_t``: where a cell is and what is in it."""

    def __init__(self) -> None:
        self.take(Cell(0, 0, 0.0, (0.0, 0.0), (0.0, 0.0)))

    def take(self, cell: Cell) -> None:
        self.cell = cell
        self.fValue = cell.value
        self.fEtaMin, self.fEtaMax = cell.eta
        self.fPhiMin, self.fPhiMax = cell.phi
        self.fThetaMin, self.fThetaMax = cell.theta

    def Value(self, transverse: Any) -> float:
        return self.cell.measured(bool(transverse))

    def IsUpperRho(self) -> bool:
        return self.cell.upper

    def Dump(self) -> None:
        print(f"{self.fEtaMin:f}, {self.fEtaMax:f} {self.fPhiMin:f}, {self.fPhiMax:f} ")


def _spanned(axis: str) -> dict[str, Any]:
    """``EtaMin``, ``EtaMax``, ``Eta`` and ``EtaDelta``, or those of another angle."""
    low, high = f"f{axis}Min", f"f{axis}Max"
    return {
        f"{axis}Min": lambda self: getattr(self, low),
        f"{axis}Max": lambda self: getattr(self, high),
        axis: lambda self: (getattr(self, low) + getattr(self, high)) * 0.5,
        f"{axis}Delta": lambda self: getattr(self, high) - getattr(self, low),
    }


for _axis in ("Eta", "Phi", "Theta"):
    for _name, _told in _spanned(_axis).items():
        setattr(CellData_t, _name, _told)


class SliceInfo_t(Rooted):
    """``REveCaloData::SliceInfo_t``: a slice's name, colour, and the least a cell must hold."""

    def __init__(self) -> None:
        self.fName, self.fThreshold = TString(""), 0.0
        self.fColor, self.fTransparency = 632, 0

    def Setup(self, name: Any, threshold: Any, color: Any, transparency: Any = 101) -> None:
        self.fName, self.fThreshold = TString(name), single(threshold)
        self.fColor = int(color)
        if int(transparency) <= 100:
            self.fTransparency = int(transparency)


class REveCaloDataSliceSelector(Rooted):
    """``REveCaloDataSliceSelector``: what one slice's cells stand for, told by a macro."""

    def __init__(self, piece: int) -> None:
        self.fSliceIdx = int(piece)

    def GetSliceIndex(self) -> int:
        return self.fSliceIdx

    def ProcessSelection(self, cells: Any, selection: int, multi: Any) -> None:
        raise NotImplementedError("a slice selector's own class says what a cell selects")

    def GetCellsFromSecondaryIndices(self, parts: Any, cells: Any) -> None:
        raise NotImplementedError("a slice selector's own class says which cells are selected")


class REveCaloDataSelector(Rooted):
    """``REveCaloDataSelector``: hands what is picked of each slice to that slice's selector."""

    def __init__(self) -> None:
        self.fActiveSlice = -1
        self.fSliceSelectors: list[Any] = []

    def AddSliceSelector(self, selector: Any) -> None:
        self.fSliceSelectors.append(selector)

    def SetActiveSlice(self, piece: int) -> None:
        self.fActiveSlice = int(piece)

    def ProcessSelection(self, cells: Any, selection: int, multi: Any) -> None:
        """``ProcessSelection``: the first cell's slice says whose the picked cells are."""
        chosen = REveCaloData.vCellId_t(list(cells))
        if not len(chosen):
            return
        self.SetActiveSlice(chosen[0].fSlice)
        for selector in self._active():
            selector.ProcessSelection(chosen, selection, multi)

    def GetCellsFromSecondaryIndices(self, parts: Any, cells: Any) -> None:
        for selector in self._active():
            selector.GetCellsFromSecondaryIndices(parts, cells)

    def _active(self) -> list[Any]:
        return [one for one in self.fSliceSelectors if one.GetSliceIndex() == self.fActiveSlice]


def within(low: float, high: float, start: float, stop: float, eps: float) -> bool:
    return start >= low - eps and stop <= high + eps


def turned_within(low: float, high: float, start: float, stop: float, eps: float) -> bool:
    """The same on a circle, where a range may go past the end and on from the beginning."""
    return any(within(low, high, start + turn, stop + turn, eps)
               for turn in (0.0, 2 * math.pi, -2 * math.pi))  # fmt: skip


#: The share of a tower in a range that is worth showing there.
LEAST_SHARE = 1e-3


def overlap(a: tuple[float, float], b: tuple[float, float], turns: bool = False) -> float:
    """How much two ranges have in common - on a circle, where that is nothing as they stand,
    with one of them a turn further on."""
    for turn in (0.0, 2 * math.pi, -2 * math.pi) if turns else (0.0,):
        common = min(a[1] + turn, b[1]) - max(a[0] + turn, b[0])
        if common > 0:
            return common
    return 0.0


def _edges_of(places: list[float], share: float) -> list[float]:
    """The edges of bins that ``places``, sorted, are at, those together within a ``share`` of
    the whole range at their average; the first and the last stay where they are."""
    groups: list[list[float]] = []
    for place in places:
        near = share * (places[-1] - places[0])
        if groups and place - sum(groups[-1]) / len(groups[-1]) <= near:
            groups[-1].append(place)
        else:
            groups.append([place])
    middle = [sum(group) / len(group) for group in groups[:-1]]
    return [places[0], *(x for x in middle if x > places[0]), places[-1]]


#: Those classes by names that :class:`REveCaloData` has no members of.
Slice: TypeAlias = SliceInfo_t
CellNumber: TypeAlias = CellId_t


@accessors(WrapTwoPi=bool, Eps=single)
class REveCaloData(REveAuntAsList, REveSecondarySelectable, REveElement):
    """``REveCaloData``: slices of cells, and the calorimeters that show them as nieces."""

    SliceInfo_t, CellId_t, CellData_t = SliceInfo_t, CellId_t, CellData_t

    def __init__(self, name: Any = "REveCaloData", title: Any = "") -> None:
        REveAuntAsList.__init__(self)
        REveElement.__init__(self, name, title)
        self.fSliceInfos: list[Slice] = []
        self.fEtaAxis: Any = None
        self.fPhiAxis: Any = None
        self.fWrapTwoPi = True
        self.fMaxValEt = self.fMaxValE = 0.0
        self.fEps = 1e-5
        self.fSelector: Any = None

    #: ``REveCaloData::vCellId_t``: cells, in the order they were found.
    vCellId_t = std.vector["ROOT::Experimental::REveCaloData::CellId_t"]

    # -- its slices

    def GetNSlices(self) -> int:
        return len(self.fSliceInfos)

    def RefSliceInfo(self, piece: int) -> Slice:
        return self.fSliceInfos[int(piece)]

    def GetSliceThreshold(self, piece: int) -> float:
        return self.fSliceInfos[int(piece)].fThreshold

    def SetSliceThreshold(self, piece: int, threshold: Any) -> None:
        self.fSliceInfos[int(piece)].fThreshold = single(threshold)
        self.InvalidateUsersCellIdCache()

    def GetSliceColor(self, piece: int) -> int:
        return self.fSliceInfos[int(piece)].fColor

    def SetSliceColor(self, piece: int, color: Any) -> None:
        self.fSliceInfos[int(piece)].fColor = int(color)
        for calorimeter in self.fNieces:
            calorimeter.AddStamp(self.kCBObjProps)

    def GetSliceTransparency(self, piece: int) -> int:
        return self.fSliceInfos[int(piece)].fTransparency

    def SetSliceTransparency(self, piece: int, percent: Any) -> None:
        self.fSliceInfos[int(piece)].fTransparency = int(percent)

    # -- its cells

    def cells(self, eta: tuple[float, float], phi: tuple[float, float]) -> list[Cell]:
        """The cells over their slices' thresholds that are in the two ranges."""
        raise NotImplementedError("the kind of data says where its cells are")

    def cell(self, tower: int, piece: int, fraction: float = 1.0) -> Cell:
        """One cell of one slice."""
        raise NotImplementedError("the kind of data says where its cells are")

    def limits(self) -> tuple[float, float, float, float]:
        """The ends of the range of each angle that the data covers."""
        raise NotImplementedError("the kind of data says where its cells are")

    def GetEtaLimits(self, low: Any, high: Any) -> None:
        low.value, high.value = self.limits()[:2]

    def GetPhiLimits(self, low: Any, high: Any) -> None:
        low.value, high.value = self.limits()[2:]

    def covers(self, cell: Cell, eta: tuple[float, float], phi: tuple[float, float]) -> bool:
        """Is a cell in the two ranges?"""
        about = turned_within if self.fWrapTwoPi else within
        return within(*eta, *cell.eta, self.fEps) and about(*phi, *cell.phi, self.fEps)

    def GetCellList(self, eta: Any, eta_range: Any, phi: Any, phi_range: Any,
                    out: Any) -> None:  # fmt: skip
        """``GetCellList``: the cells in a range of each angle, given by its middle and how wide
        it is, added to a list."""
        ends = [(single(single(at) - single(wide) / 2), single(single(at) + single(wide) / 2))
                for at, wide in ((eta, eta_range), (phi, phi_range))]  # fmt: skip
        for cell in self.cells(*ends):
            out.push_back(CellId_t(cell.tower, cell.slice, cell.fraction))

    def GetCellData(self, which: Any, data: Any) -> None:
        data.take(self.cell(which.fTower, which.fSlice, which.fFraction))

    def GetMaxVal(self, transverse: Any) -> float:
        return self.fMaxValEt if transverse else self.fMaxValE

    def Empty(self) -> bool:
        return self.fMaxValEt < 1e-5

    def _greatest(self, sums: Any, thetas: Any) -> None:
        """Keep the most any one tower holds in all its slices, by both measures."""
        self.fMaxValEt = single(max(np.max(sums, initial=0.0), 0.0))
        whole = np.abs(np.asarray(sums) / np.sin(np.asarray(thetas)))
        self.fMaxValE = single(np.max(whole, initial=0.0))

    def GetEtaBins(self) -> Any:
        return self.fEtaAxis

    def SetEtaBins(self, axis: Any) -> None:
        self.fEtaAxis = axis

    def GetPhiBins(self) -> Any:
        return self.fPhiAxis

    def SetPhiBins(self, axis: Any) -> None:
        self.fPhiAxis = axis

    @staticmethod
    def EtaToTheta(eta: Any) -> float:
        return single(_theta_of(float(eta)))

    def InvalidateUsersCellIdCache(self) -> None:
        for calorimeter in self.fNieces:
            calorimeter.InvalidateCellIdCache()
            calorimeter.StampObjProps()

    def DataChanged(self) -> None:
        """``DataChanged``: tell every calorimeter that shows the data that it is not the same."""
        for calorimeter in self.fNieces:
            calorimeter.DataChanged()
            calorimeter.StampObjProps()

    # -- selecting them

    def GetSelector(self) -> Any:
        return self.fSelector

    def SetSelector(self, selector: Any) -> None:
        self.fSelector = selector

    def ProcessSelection(self, cells: Any, selection: int, multi: Any) -> None:
        """``ProcessSelection``: cells were picked: the macro's selector takes it from there,
        or they are selected themselves, by a number that says the tower and the slice."""
        if self.fSelector is not None:
            self.fSelector.ProcessSelection(cells, selection, multi)
            return
        parts = {one.fTower | one.fSlice << TOWER_BITS for one in cells}
        chosen = live_manager().FindElementById(selection)
        chosen.NewElementPicked(self.fElementId, multi, True, parts)

    def _chosen(self, parts: Any) -> list[CellNumber]:
        """The cells that the numbers of a selection say."""
        if self.fSelector is not None:
            found: list[CellNumber] = self.vCellId_t()
            self.fSelector.GetCellsFromSecondaryIndices(parts, found)
            return found
        mask = (1 << TOWER_BITS) - 1
        return [CellId_t(int(i) & mask, int(i) >> TOWER_BITS) for i in sorted(parts)]

    def FillImpliedSelectedSet(self, implied: Any, parts: Any = ()) -> None:
        del parts
        for calorimeter in self.fNieces:
            implied.insert(calorimeter)

    def RequiresExtraSelectionData(self) -> bool:
        return True

    def extra_selection(self, parts: Any) -> Any:
        """For each calorimeter, the cells it is to light up."""
        cells = self._chosen(parts)
        return [calorimeter.lit(cells) for calorimeter in self.fNieces]

    def GetHighlightTooltip(self, parts: Any) -> str:
        """``GetHighlightTooltip``: what each cell holds and where it is, and what all do."""
        chosen = [self.cell(one.fTower, one.fSlice) for one in self._chosen(parts)]
        told = [f"{self.fSliceInfos[c.slice].fName} {c.value:.2f} "
                f"({c.middle[0]:.3f}, {c.middle[1]:.3f})" for c in chosen]  # fmt: skip
        if len(chosen) == 1:
            return told[0]
        return "\n".join([*told, f"Sum = {sum(c.value for c in chosen):.2f}"])

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["sliceInfos"] = [{"name": str(one.fName), "threshold": one.fThreshold,
                               "color": one.fColor} for one in self.fSliceInfos]  # fmt: skip
        return size


class REveCaloDataHist(REveCaloData):
    """``REveCaloDataHist``: a histogram of the two angles for each slice."""

    def __init__(self) -> None:
        super().__init__()
        from ..core.stacks import THStack

        self.fHStack = THStack()
        self._hists: list[Any] = []
        self._eta, self._phi = [0.0], [0.0]

    def GetStack(self) -> Any:
        return self.fHStack

    def GetHist(self, piece: int) -> Any:
        return self._hists[int(piece)]

    def AddHistogram(self, hist: Any) -> int:
        """``AddHistogram``: another slice, named and coloured as its histogram; which it is."""
        if not self._hists:
            self.fEtaAxis, self.fPhiAxis = hist.GetXaxis(), hist.GetYaxis()
        self.fHStack.Add(hist)
        self._hists.append(hist)
        info = SliceInfo_t()
        info.fName, info.fColor = TString(hist.GetName()), hist.GetLineColor()
        self.fSliceInfos.append(info)
        self.DataChanged()
        return len(self._hists) - 1

    @staticmethod
    def _edges(axis: Any) -> list[float]:
        return [single(axis.GetBinLowEdge(i)) for i in range(1, axis.GetNbins() + 2)]

    def DataChanged(self) -> None:
        """``DataChanged``: look again at what the histograms hold and where their bins are."""
        self._eta, self._phi = self._edges(self.fEtaAxis), self._edges(self.fPhiAxis)
        shape = len(self._eta) - 1, len(self._phi) - 1
        self._values = [np.array([[single(hist.GetBinContent(i, j))
                                   for j in range(1, shape[1] + 1)]
                                  for i in range(1, shape[0] + 1)]) for hist in self._hists]
        middles = [(a + b) / 2 for a, b in zip(self._eta, self._eta[1:], strict=False)]
        thetas = np.array([_theta_of(eta) for eta in middles])[:, None]
        self._greatest(sum(self._values), thetas)
        super().DataChanged()

    def cell(self, tower: int, piece: int, fraction: float = 1.0) -> Cell:
        row = len(self._eta) + 1  # a histogram has a bin before its first and one after its last
        i, j = int(tower) % row, int(tower) // row
        return Cell(int(tower), int(piece), float(self._values[piece][i - 1, j - 1]),
                    (self._eta[i - 1], self._eta[i]), (self._phi[j - 1], self._phi[j]),
                    fraction)  # fmt: skip

    def cells(self, eta: tuple[float, float], phi: tuple[float, float]) -> list[Cell]:
        if not self._hists:
            return []
        row = len(self._eta) + 1
        over = np.array([values > info.fThreshold for values, info in
                         zip(self._values, self.fSliceInfos, strict=True)])  # fmt: skip
        found = (self.cell(i + 1 + row * (j + 1), piece)
                 for i, j, piece in np.argwhere(np.moveaxis(over, 0, -1)).tolist())
        return [cell for cell in found if self.covers(cell, eta, phi)]

    def limits(self) -> tuple[float, float, float, float]:
        return self._eta[0], self._eta[-1], self._phi[0], self._phi[-1]


class REveCaloDataVec(REveCaloData):
    """``REveCaloDataVec``: towers of any size, each with a value in each slice."""

    def __init__(self, slices: int) -> None:
        super().__init__()
        self.fGeomVec: list[tuple[tuple[float, float], tuple[float, float]]] = []
        self.fSliceVec: list[list[float]] = []
        self.fTower = 0
        for _ in range(int(slices)):
            self.AddSlice()

    def AddSlice(self) -> int:
        """``AddSlice``: another slice, with nothing in it yet; which it is."""
        self.fSliceInfos.append(SliceInfo_t())
        self.fSliceVec.append([0.0] * len(self.fGeomVec))
        return len(self.fSliceInfos) - 1

    def AddTower(self, *ranges: Any) -> int:
        """``AddTower``: a tower of the two ranges given; the calls after this are about it."""
        eta0, eta1, phi0, phi1 = (single(x) for x in ranges)
        self.fGeomVec.append(((eta0, eta1), (phi0, phi1)))
        for values in self.fSliceVec:
            values.append(0.0)
        self.fTower = len(self.fGeomVec) - 1
        return self.fTower

    def FillSlice(self, piece: int, *given: Any) -> None:
        """``FillSlice``: what a slice holds in a tower: one of a number, or the last added."""
        tower = int(given[0]) if len(given) == 2 else self.fTower
        self.fSliceVec[int(piece)][tower] = single(given[-1])

    def GetNCells(self) -> int:
        return len(self.fGeomVec)

    def GetSliceVals(self, piece: int) -> list[float]:
        return self.fSliceVec[int(piece)]

    def DataChanged(self) -> None:
        sums = np.array(self.fSliceVec).sum(axis=0) if self.fGeomVec else np.zeros(0)
        self._greatest(sums, [_theta_of((a + b) / 2) for (a, b), _ in self.fGeomVec])
        super().DataChanged()

    def SetAxisFromBins(self, eps_eta: Any = 0.001, eps_phi: Any = 0.001) -> None:
        """``SetAxisFromBins``: axes whose bins are the towers', edges nearer than a share of the
        whole range taken for one where they are on average.

        ROOT 6.40 puts the edges of the angle about the beam on the axis of the other, whose
        first two are then one and the same, and leaves its own axis as it was; here each axis
        has its own.
        """
        from ..core.axes import TAxis

        made = []
        for at, share in ((0, float(eps_eta)), (1, float(eps_phi))):
            kept = _edges_of(sorted(x for tower in self.fGeomVec for x in tower[at]), share)
            made.append(TAxis(len(kept) - 1, np.array(kept)))
        self.fEtaAxis, self.fPhiAxis = made

    def cell(self, tower: int, piece: int, fraction: float = 1.0) -> Cell:
        eta, phi = self.fGeomVec[int(tower)]
        return Cell(int(tower), int(piece), self.fSliceVec[piece][tower], eta, phi, fraction)

    def cells(self, eta: tuple[float, float], phi: tuple[float, float]) -> list[Cell]:
        """The cells with any part in the two ranges, and what share of each is in them."""
        found = []
        for tower in range(len(self.fGeomVec)):
            share = self._share(tower, eta, phi)
            for piece, info in enumerate(self.fSliceInfos) if share else ():
                cell = self.cell(tower, piece, share)
                if cell.value > info.fThreshold:
                    found.append(cell)
        return found

    def _share(self, tower: int, eta: tuple[float, float], phi: tuple[float, float]) -> float:
        of_eta, of_phi = self.fGeomVec[tower]
        area = (of_eta[1] - of_eta[0]) * (of_phi[1] - of_phi[0])
        share = overlap(of_eta, eta) * overlap(of_phi, phi, self.fWrapTwoPi) / (area or 1.0)
        return share if share > LEAST_SHARE else 0.0

    def covers(self, cell: Cell, eta: tuple[float, float], phi: tuple[float, float]) -> bool:
        return self._share(cell.tower, eta, phi) > 0

    def limits(self) -> tuple[float, float, float, float]:
        etas, phis = zip(*self.fGeomVec, strict=True) if self.fGeomVec else (((0.0, 0.0),),) * 2
        return (min(a for a, _ in etas), max(b for _, b in etas),
                min(a for a, _ in phis), max(b for _, b in phis))  # fmt: skip
