"""Shapes drawn filled: boxes, jets' cones, and both on a plane."""

from __future__ import annotations

from typing import Any

import numpy as np

from ...cppstd.containers import std
from ...eve.algebra import single
from ...eve.boxes import turned_right
from ...eve.cones import Cone
from ...eve.polygons import convex_hull
from .base import accessors
from .element import REveElement
from .projected import REveProjectable, REveProjected
from .vectors import REveVector, REveVector2, triple

__all__ = ["REveBox", "REveBoxProjected", "REveJetCone", "REveJetConeProjected", "REveShape"]


@accessors(stamped=True, FillColor=int, LineColor=int, FillAlpha=int, LineAlpha=int,
           LineWidth=single, DrawFrame=bool, HighlightFrame=bool, MiniFrame=bool)  # fmt: skip
class REveShape(REveElement):
    """``REveShape``: filled with one colour and framed with another."""

    _COLOR_MEMBER = "fFillColor"
    #: ``REveShape::vVector2_t``: the corners of a polygon.
    vVector2_t = std.vector["ROOT::Experimental::REveVector2"]
    fFillColor, fLineColor, fFillAlpha, fLineAlpha, fLineWidth = 7, 12, 255, 255, 1.0
    fDrawFrame, fHighlightFrame, fMiniFrame = True, False, True

    def __init__(self, name: Any = "REveShape", title: Any = "") -> None:
        super().__init__(name, title)
        self.fCanEditMainColor = self.fCanEditMainTransparency = True

    def SetMainColor(self, color: Any) -> None:
        """``SetMainColor``: of the fill, and of the frame where the two were of one colour."""
        if self.fLineColor == self.fFillColor:
            self.fLineColor = int(color)
        super().SetMainColor(color)

    def _looks(self) -> tuple[str, ...]:
        return (*super()._looks(), "fLineColor", "fFillAlpha", "fLineAlpha", "fLineWidth",
                "fDrawFrame", "fHighlightFrame", "fMiniFrame")  # fmt: skip

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        for name in ("fFillColor", "fLineColor", "fFillAlpha", "fLineAlpha", "fLineWidth",
                     "fDrawFrame"):  # fmt: skip
            core[name] = getattr(self, name)
        return size

    @staticmethod
    def CheckAndFixBoxOrientationFv(corners: Any) -> None:
        """``CheckAndFixBoxOrientationFv``: put eight corners in the order a box's are drawn in;
        they may be one array of their twenty-four coordinates."""
        flat = len(corners) != 8
        points = np.reshape(corners, (8, 3)) if flat else [triple(c) for c in corners]
        for at, right in enumerate(turned_right([triple(point) for point in points])):
            for i, x in enumerate(right):
                (corners if flat else corners[at])[3 * at + i if flat else i] = x

    CheckAndFixBoxOrientationEv = CheckAndFixBoxOrientationFv

    @staticmethod
    def FindConvexHull(points: Any, hull: Any, caller: Any = None) -> int:
        """``FindConvexHull``: the points the others are inside of; how many."""
        del caller
        found = convex_hull([(float(p[0]), float(p[1])) for p in points])
        hull.clear()
        for corner in found:
            hull.push_back(REveVector2(*corner))
        return len(found)


class _Framed(REveShape):
    """A solid of which the page is told its frame's colour, and not the rest of a shape's."""

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = REveElement.WriteCoreJson(self, core, offset)
        core["fLineColor"] = self.fLineColor
        return size


class REveBox(REveProjectable, _Framed):
    """``REveBox``: a solid of eight corners, the four of one face and the four behind them."""

    def __init__(self, name: Any = "REveBox", title: Any = "") -> None:
        super().__init__(name, title)
        self.fVertices = [(0.0, 0.0, 0.0)] * 8

    def SetVertex(self, at: int, *given: Any) -> None:
        x, y, z = triple(*given)
        self.fVertices[int(at)] = (single(x), single(y), single(z))

    def SetVertices(self, values: Any) -> None:
        for i in range(8):
            self.SetVertex(i, *(values[3 * i + k] for k in range(3)))

    def GetVertex(self, at: int) -> REveVector:
        return REveVector(*self.fVertices[int(at)])

    def BuildRenderData(self) -> None:
        buffers = self._drawn_by("makeBox")
        for corner in self.fVertices:
            buffers.add_vertices(corner)

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveBoxProjected


def _halves(drawn: list[Any], split: bool) -> list[list[Any]]:
    """The corners on each half of a plane that has two, or all of them on one that has not."""
    if not split:
        return [drawn]
    halves = [p for p in drawn if p[1] >= 0], [p for p in drawn if p[1] < 0]
    return [half for half in halves if half]


class REveBoxProjected(REveProjected, REveShape):
    """``REveBoxProjected``: the outline of a box on a plane - two outlines, where the plane has
    two halves and the box is in both."""

    def __init__(self, name: Any = "REveBoxProjected", title: Any = "") -> None:
        REveShape.__init__(self, name, title)
        self.fPoints: list[Any] = []
        self.fBreakIdx = 0

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def UpdateProjection(self) -> None:
        projection = self.fManager.GetProjection().engine
        drawn = [self._project(corner) for corner in self.fProjectable.fVertices]
        hulls = [convex_hull([p[:2] for p in half]) for half in _halves(drawn, projection.split)]
        self.fPoints = [p for hull in hulls for p in hull]
        self.fBreakIdx = len(hulls[0]) if len(hulls) > 1 else 0

    def BuildRenderData(self) -> None:
        buffers = self._drawn_by("makeBoxProjected")
        for x, y in self.fPoints:
            buffers.add_vertices((x, y, self.fDepth))

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["fBreakIdx"] = self.fBreakIdx
        return size


class REveJetCone(REveProjectable, _Framed):
    """``REveJetCone``: a jet, from where it starts to the calorimeter's cylinder."""

    fFillColor = 416

    def __init__(self, name: Any = "REveJetCone", title: Any = "") -> None:
        super().__init__(name, title)
        self.fApex = REveVector()
        self.cone = Cone()
        self.fNDiv = 36
        self.fPickable = True

    def SetApex(self, apex: Any) -> None:
        self.fApex = REveVector(apex)

    def SetCylinder(self, radius: Any, depth: Any) -> None:
        """``SetCylinder``: how far the cone goes: to a cylinder of a radius and half-length."""
        self.cone.radius, self.cone.depth, self.cone.round = single(radius), single(depth), False

    def SetRadius(self, radius: Any) -> None:
        self.cone.radius, self.cone.depth, self.cone.round = single(radius), 0.0, True

    def GetNDiv(self) -> int:
        return self.fNDiv

    def SetNDiv(self, parts: Any) -> None:
        self.fNDiv = max(4, int(parts))

    def AddCone(self, eta: Any, phi: Any, radius: Any, length: Any = 0) -> int:
        return self.AddEllipticCone(eta, phi, radius, radius, length)

    def AddEllipticCone(self, eta: Any, phi: Any, half_eta: Any, half_phi: Any,
                        length: Any = 0) -> int:  # fmt: skip
        """``AddEllipticCone``: the cone about a direction, its half widths in pseudorapidity
        and azimuth; -1 where nothing says how far it goes."""
        if length:
            self.SetRadius(length)
        if self.cone.unlimited:
            return -1
        self.cone.eta, self.cone.phi = single(eta), single(phi)
        self.cone.half_eta, self.cone.half_phi = single(half_eta), single(half_phi)
        return 0

    def BuildRenderData(self) -> None:
        buffers = self._drawn_by("makeJet")
        buffers.add_vertices(triple(self.fApex))
        for point in self.cone.rim(self.fNDiv):
            buffers.add_vertices(point)

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core["fNDiv"] = self.fNDiv
        return size

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveJetConeProjected


class REveJetConeProjected(REveProjected, REveShape):
    """``REveJetConeProjected``: the triangle a jet's cone is on a plane along or across the
    beam, and the rim of its end on any other."""

    def __init__(self, name: Any = "REveJetConeProjected", title: Any = "") -> None:
        REveShape.__init__(self, name, title)

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def BuildRenderData(self) -> None:
        model = self.fProjectable
        seen = {"RPhi": model.cone.across, "RhoZ": model.cone.along}
        kind = self.fManager.GetProjection().engine.kind
        if kind in seen:
            buffers = self._drawn_by("makeJetProjected")
            corners, start = seen[kind](), self._project(triple(model.fApex))
        else:  # drawn as the cone itself, whose point ROOT leaves where it is
            buffers = self._drawn_by("makeJet")
            corners, start = model.cone.rim(model.GetNDiv()), triple(model.fApex)
        buffers.add_vertices(start)
        for point in corners:
            buffers.add_vertices(self._project(point))
