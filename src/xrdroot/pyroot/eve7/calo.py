"""``REveCalo3D`` and ``REveCalo2D``: a calorimeter's data as towers, and as bars on a plane."""

from __future__ import annotations

import math
from dataclasses import replace
from itertools import product
from typing import Any

from ...eve.algebra import single
from ...eve.calo import Cell, Surface
from .base import accessors
from .calodata import CellId_t, REveCaloData, overlap, within
from .element import REveElement
from .palette import REveRGBAPalette
from .projected import REveProjectable, REveProjected

__all__ = ["REveCalo2D", "REveCalo3D", "REveCaloViz"]


@accessors(MaxTowerH=single, MaxValAbs=single, ValueIsColor=bool, AutoRange=bool)
class REveCaloViz(REveProjectable, REveElement):
    """``REveCaloViz``: what every picture of the data has: its ranges, its scale, its surface."""

    def __init__(self, data: Any = None, name: Any = "REveCaloViz", title: Any = "") -> None:
        super().__init__(name, title)
        self.fData: Any = None
        self.fEtaMin, self.fEtaMax = -10.0, 10.0
        self.fPhi, self.fPhiOffset = 0.0, math.pi
        self.fAutoRange, self.fPlotEt = True, True
        self.surface = Surface()
        self.fMaxTowerH = self.fMaxValAbs = 100.0
        self.fScaleAbs = self.fValueIsColor = False
        self.fPalette: Any = None
        self.fPickable = True
        self._cells: list[Any] | None = None
        if data is not None:
            self.SetData(data)

    # -- the data

    def GetData(self) -> Any:
        return self.fData

    def SetData(self, data: Any) -> None:
        """``SetData``: show other data; it knows who shows it, and tells them when it changes."""
        if data is self.fData:
            return
        if self.fData is not None:
            self.fData.RemoveNiece(self)
        self.fData = data
        if data is not None:
            data.AddNiece(self)
            self.DataChanged()

    def DataChanged(self) -> None:
        """``DataChanged``: take the ranges the data has, or keep to them."""
        eta0, eta1, phi0, phi1 = self.fData.limits()
        if self.fAutoRange:
            self.fEtaMin, self.fEtaMax = eta0, eta1
            self.fPhi, self.fPhiOffset = 0.5 * (phi0 + phi1), 0.5 * (phi1 - phi0)
        else:
            self.fEtaMin, self.fEtaMax = max(self.fEtaMin, eta0), min(self.fEtaMax, eta1)
        self.InvalidateCellIdCache()

    def InvalidateCellIdCache(self) -> None:
        self._cells = None

    def AssertCellIdCache(self) -> bool:
        """``AssertCellIdCache``: look for the cells now, if that is still to be done; whether
        it was."""
        if self._cells is not None:
            return False
        self._cells = self._found()
        return True

    def cells(self) -> list[Any]:
        """The cells shown, as this kind of picture keeps them."""
        self.AssertCellIdCache()
        assert self._cells is not None
        return self._cells

    def _found(self) -> list[Any]:
        raise NotImplementedError("the kind of calorimeter says how it keeps its cells")

    def _ranges(self) -> tuple[tuple[float, float], tuple[float, float]]:
        return (self.fEtaMin, self.fEtaMax), (self.GetPhiMin(), self.GetPhiMax())

    def GetDataSliceColor(self, piece: int) -> int:
        return int(self.fData.GetSliceColor(piece))

    def SetDataSliceColor(self, piece: int, color: Any) -> None:
        self.fData.SetSliceColor(piece, color)

    def GetDataSliceThreshold(self, piece: int) -> float:
        return float(self.fData.GetSliceThreshold(piece))

    def SetDataSliceThreshold(self, piece: int, threshold: Any) -> None:
        self.fData.SetSliceThreshold(piece, threshold)

    # -- the ranges

    def SetEta(self, low: Any, high: Any) -> None:
        self.fEtaMin, self.fEtaMax = single(low), single(high)
        self.InvalidateCellIdCache()

    def GetEta(self) -> float:
        return 0.5 * (self.fEtaMin + self.fEtaMax)

    def GetEtaMin(self) -> float:
        return self.fEtaMin

    def GetEtaMax(self) -> float:
        return self.fEtaMax

    def GetEtaRng(self) -> float:
        return self.fEtaMax - self.fEtaMin

    def SetPhiWithRng(self, phi: Any, reach: Any) -> None:
        """``SetPhiWithRng``: the middle of the range, and how far it goes to each side."""
        self.fPhi, self.fPhiOffset = single(phi), single(reach)
        self.InvalidateCellIdCache()

    def SetPhi(self, phi: Any) -> None:
        self.SetPhiWithRng(phi, self.fPhiOffset)

    def SetPhiRng(self, reach: Any) -> None:
        self.SetPhiWithRng(self.fPhi, reach)

    def GetPhi(self) -> float:
        return self.fPhi

    def GetPhiMin(self) -> float:
        return self.fPhi - self.fPhiOffset

    def GetPhiMax(self) -> float:
        return self.fPhi + self.fPhiOffset

    def GetPhiRng(self) -> float:
        return 2.0 * self.fPhiOffset

    # -- the surface

    def GetBarrelRadius(self) -> float:
        return self.surface.radius

    def SetBarrelRadius(self, radius: Any) -> None:
        self.surface.radius = single(radius)

    def GetForwardEndCapPos(self) -> float:
        return self.surface.forward

    GetEndCapPos = GetForwardEndCapPos

    def GetBackwardEndCapPos(self) -> float:
        return self.surface.backward

    def SetForwardEndCapPos(self, z: Any) -> None:
        self.surface.forward = single(z)

    def SetBackwardEndCapPos(self, z: Any) -> None:
        self.surface.backward = single(z)

    def SetEndCapPos(self, z: Any) -> None:
        self.SetForwardEndCapPos(z)
        self.SetBackwardEndCapPos(-z)

    def GetTransitionThetaForward(self) -> float:
        return single(self.surface.thetas()[0])

    GetTransitionTheta = GetTransitionThetaForward

    def GetTransitionThetaBackward(self) -> float:
        return single(self.surface.thetas()[1])

    def GetTransitionEtaForward(self) -> float:
        return single(self.surface.etas()[0])

    GetTransitionEta = GetTransitionEtaForward

    def GetTransitionEtaBackward(self) -> float:
        return single(self.surface.etas()[1])

    # -- the scale

    def GetPlotEt(self) -> bool:
        return self.fPlotEt

    def SetPlotEt(self, on: Any) -> None:
        self.fPlotEt = bool(on)
        self.InvalidateCellIdCache()

    def GetScaleAbs(self) -> bool:
        return self.fScaleAbs

    def SetScaleAbs(self, on: Any) -> None:
        self.fScaleAbs = bool(on)

    def GetMaxVal(self) -> float:
        return float(self.fData.GetMaxVal(self.fPlotEt))

    def _tallest(self) -> float:
        """The most that is drawn as one tower, which is as high as a tower gets."""
        return self.GetMaxVal()

    def GetValToHeight(self) -> float:
        """``GetValToHeight``: how high a tower is for each unit of energy."""
        most = self.fMaxValAbs if self.fScaleAbs else self._tallest()
        return self.fMaxTowerH / most if most else 0.0

    def height(self, value: float) -> float:
        """How high the tower of a value is; all are the same where values are colours."""
        return self.GetValToHeight() * (self.GetMaxVal() if self.fValueIsColor else value)

    def GetPalette(self) -> Any:
        return self.fPalette

    def SetPalette(self, palette: Any) -> None:
        self.fPalette = palette

    def AssertPalette(self) -> Any:
        """``AssertPalette``: the palette, made for the most there is where there was none."""
        if self.fPalette is None:
            most = math.ceil(self.GetMaxVal())
            made = REveRGBAPalette(0, most)
            made.SetDefaultColor(4)
            self.fPalette = made
        return self.fPalette

    def ForwardSelection(self) -> Any:
        return self.fData

    ForwardEdit = ForwardSelection

    # -- what the page is sent

    def RequiresExtraSelectionData(self) -> bool:
        return False

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveCalo2D

    def _pick(self, found: list[Cell], selection: int, multi: Any) -> None:
        self.fData.ProcessSelection([CellId_t(c.tower, c.slice, c.fraction) for c in found],
                                    selection, multi)  # fmt: skip

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        pieces = range(self.fData.GetNSlices())
        core.update(dataId=self.fData.GetElementId(), fSecondarySelect=True,
                    sliceColors=[self.fData.GetSliceColor(i) for i in pieces])  # fmt: skip
        return size


@accessors(FrameWidth=single, RnrEndCapFrame=bool, RnrBarrelFrame=bool, FrameTransparency=int)
class REveCalo3D(REveCaloViz):
    """``REveCalo3D``: a tower for each cell, on the barrel or an end cap."""

    _COLOR_MEMBER = "fFrameColor"

    def __init__(self, data: Any = None, name: Any = "REveCalo3D", title: Any = "") -> None:
        super().__init__(data, name, title)
        self.fRnrEndCapFrame = self.fRnrBarrelFrame = True
        self.fFrameWidth, self.fFrameColor, self.fFrameTransparency = 0.5, 921, 80

    def SetRnrFrame(self, ends: Any, barrel: Any) -> None:
        self.fRnrEndCapFrame, self.fRnrBarrelFrame = bool(ends), bool(barrel)

    def GetRnrFrame(self, ends: Any, barrel: Any) -> None:
        """``GetRnrFrame``: whether each is framed, put into the two given."""
        ends.value, barrel.value = self.fRnrEndCapFrame, self.fRnrBarrelFrame

    def _found(self) -> list[Cell]:
        found: list[Cell] = self.fData.cells(*self._ranges())
        return found

    def BuildRenderData(self) -> None:
        if self.fData is None:
            return
        buffers = self._drawn_by("makeCalo3D")
        before, offset = -1, 0.0
        for cell in self.cells():
            if cell.tower != before:
                before, offset = cell.tower, 0.0
            height = self.height(cell.measured(self.fPlotEt))
            corners, offset = self.surface.tower(cell, height, offset)
            for corner in corners:
                buffers.add_vertices(corner)
            buffers.add_normals((cell.measured(self.fPlotEt),))
            buffers.add_indices((cell.slice, cell.tower))

    def NewTowerPicked(self, tower: int, piece: int, selection: int, multi: Any) -> None:
        """``NewTowerPicked``: the page says which cell was picked."""
        self._pick([self.fData.cell(int(tower), int(piece))], selection, multi)

    def lit(self, cells: Any) -> Any:
        """What the page is to light up for the cells selected: those in the ranges shown."""
        shown = [c for c in cells if self.fData.covers(self.fData.cell(c.fTower, c.fSlice),
                                                       *self._ranges())]  # fmt: skip
        return {"caloVizId": self.fElementId,
                "cells": [{"t": c.fTower, "s": c.fSlice, "f": c.fFraction} for c in shown]}


class REveCalo2D(REveProjected, REveCaloViz):
    """``REveCalo2D``: the cells of each range of one angle together, as a bar on a plane."""

    def __init__(self, name: Any = "REveCalo2D", title: Any = "") -> None:
        super().__init__(None, name, title)

    def SetProjection(self, manager: Any, model: Any) -> None:
        """``SetProjection``: show the data of the calorimeter projected, in the same ranges and
        on the same surface; how high its bars are is its own."""
        super().SetProjection(manager, model)
        self.SetData(model.GetData())
        for name in ("fEtaMin", "fEtaMax", "fPhi", "fPhiOffset", "fPalette"):
            setattr(self, name, getattr(model, name))
        self.surface = model.surface

    def IsRPhi(self) -> bool:
        return bool(self.fManager.GetProjection().GetType() == 2)

    def UpdateProjection(self) -> None:
        self.InvalidateCellIdCache()

    def SetScaleAbs(self, on: Any) -> None:
        super().SetScaleAbs(on)
        self.InvalidateCellIdCache()

    def _found(self) -> list[list[Cell]]:
        """The cells of each bin of one axis: of the angle about the beam, or of that to it."""
        return [[], *(self._in_bin(one, self.IsRPhi()) for one in self._bins()[1:])]

    def _bins(self) -> list[tuple[float, float]]:
        """The bins of the axis the bars are along, each where its number is: there is none of
        number 0."""
        axis = self.fData.GetPhiBins() if self.IsRPhi() else self.fData.GetEtaBins()
        count = axis.GetNbins()
        return [(axis.GetBinLowEdge(i), axis.GetBinUpEdge(i)) for i in range(count + 1)]

    def _in_bin(self, one: tuple[float, float], about: bool) -> list[Cell]:
        """The cells of one bin: one of the angle about the beam is shown whole where any of it
        is in the range, and one of the angle to it only where all of it is."""
        eta, phi = self._ranges()
        found: list[Cell] = []
        if about and overlap(one, phi, True):
            found = self.fData.cells(eta, one)
        elif not about and within(*eta, *one, self.fData.GetEps()):
            found = self.fData.cells(one, phi)
        return found

    def _bars(self) -> list[tuple[int, list[tuple[bool, Cell, list[float]]]]]:
        """The bars of each bin that has any, above the beam before below it: the side each is
        on, a cell as wide as the bin to say where it is, and what its cells hold in each
        slice."""
        made = []
        for at, (one, cells) in enumerate(zip(self._bins(), self.cells(), strict=True)):
            pair = [(upper, self._as_wide(held[-1], one), self._sums(held))
                    for upper, held in self._sides(cells) if held]  # fmt: skip
            made += [(at, pair)] if pair else []
        return made

    def _as_wide(self, cell: Cell, one: tuple[float, float]) -> Cell:
        return replace(cell, phi=one) if self.IsRPhi() else replace(cell, eta=one)

    def _sides(self, cells: list[Cell]) -> list[tuple[bool, list[Cell]]]:
        """The cells of a bin on each side of the beam: all on one where the bin is about it."""
        if self.IsRPhi():
            return [(True, cells)]
        return [(upper, [c for c in cells if c.upper == upper]) for upper in (True, False)]

    def _sums(self, cells: list[Cell]) -> list[float]:
        """What the cells hold in each slice."""
        sums = [0.0] * self.fData.GetNSlices()
        for cell in cells:
            sums[cell.slice] += cell.measured(self.fPlotEt) * cell.fraction
        return sums

    def _tallest(self) -> float:
        return max((sum(sum(sums) for _, _, sums in pair) for _, pair in self._bars()),
                   default=0.0)  # fmt: skip

    def BuildRenderData(self) -> None:
        if self.fData is None:
            return
        buffers = self._drawn_by("makeCalo2D")
        for corners, value, piece, at in self._drawn():
            for corner in corners:
                buffers.add_vertices(corner)
            buffers.add_normals((value,))
            buffers.add_indices((piece, at))

    def _drawn(self) -> Any:
        """Each slice of each bar: its corners on the plane, what it holds, and which it is. A
        bar about the beam has all its slices, and one along it those that hold anything."""
        project = self.fManager.GetProjection().engine.project
        for at, pair in self._bars():
            offsets = [0.0] * len(pair)
            for piece, side in product(range(self.fData.GetNSlices()), range(len(pair))):
                upper, cell, sums = pair[side]
                height = self.height(sums[piece])
                corners = self._corners(cell, upper, height, offsets[side])
                offsets[side] += height
                if sums[piece] or self.IsRPhi():
                    drawn = [project(corner, self.fDepth) for corner in corners]
                    yield drawn, sums[piece], piece, at

    def _corners(self, cell: Cell, upper: bool, height: float, offset: float) -> Any:
        """The corners of one slice of a bar, as high as it is and as far out as it begins."""
        if self.IsRPhi():
            return self.surface.wedge(cell.phi, height, offset)
        return self.surface.slab(cell, upper, height, offset)

    def GetBinLists(self) -> list[Any]:
        return [REveCaloData.vCellId_t([CellId_t(c.tower, c.slice, c.fraction) for c in cells])
                for cells in self.cells()]  # fmt: skip

    def NewBinPicked(self, at: int, piece: int, selection: int, multi: Any) -> None:
        """``NewBinPicked``: the page says which bar was picked, its number below zero for one
        under the beam."""
        upper = int(at) > 0
        found = [c for c in self.cells()[abs(int(at))] if c.slice == int(piece)]
        if not self.IsRPhi():
            found = [c for c in found if (c.middle[1] > 0) == upper]
        self._pick(found, selection, multi)

    def lit(self, cells: Any) -> Any:
        """What the page is to light up for the cells selected: the bars they are in, each as
        far up as their share of it. A bar below the beam has a number below zero."""
        chosen = {(c.fTower, c.fSlice): c.fFraction for c in cells}
        pieces = range(self.fData.GetNSlices())
        bars = [{"b": at if upper else -at, "s": piece, "f": self._part_lit(held, chosen)}
                for (at, found), piece in product(enumerate(self.cells()), pieces)
                for upper, held in self._sides([c for c in found if c.slice == piece])]  # fmt: skip
        return {"caloVizId": self.fElementId, "cells": [bar for bar in bars if bar["f"]]}

    def _part_lit(self, cells: list[Cell], chosen: dict[tuple[int, int], float]) -> float:
        """How much of what a bar's cells hold is in those chosen, which is nothing of none."""
        part = sum(c.measured(self.fPlotEt) * chosen.get((c.tower, c.slice), 0.0) for c in cells)
        whole = sum(c.measured(self.fPlotEt) * c.fraction for c in cells)
        return single(part / whole) if part else 0.0

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["isRPhi"] = self.IsRPhi()
        return size
