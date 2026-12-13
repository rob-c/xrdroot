"""Points and the lines through them: ``REvePointSet``, ``REveLine``, and both on a plane."""

from __future__ import annotations

from typing import Any

from ...eve.algebra import added, length, minus, single, times
from ...eve.buffers import texture_size
from .aunts import REveSecondarySelectable
from .base import accessors
from .element import REveElement
from .projected import REveProjectable, REveProjected
from .vectors import REveVector, triple

__all__ = ["Marked", "REveLine", "REveLineProjected", "REvePointSet", "REvePointSetProjected"]


@accessors(stamped=True, MarkerStyle=int, MarkerSize=single, MarkerColor=int)
class Marked(REveElement):
    """An element with a marker: ``TAttMarker``'s members."""

    fMarkerColor, fMarkerStyle, fMarkerSize = 1, 20, 1.0

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(fMarkerSize=self.fMarkerSize, fMarkerColor=self.fMarkerColor,
                    fMarkerStyle=self.fMarkerStyle)  # fmt: skip
        return size

    def _looks(self) -> tuple[str, ...]:
        return (*super()._looks(), "fMarkerColor", "fMarkerSize", "fMarkerStyle")


@accessors(stamped=True, projected=True, MarkerStyle=int, MarkerSize=single)
class REvePointSet(REveSecondarySelectable, REveProjectable, Marked):
    """``REvePointSet``: points, each a marker."""

    _COLOR_MEMBER = "fMarkerColor"
    fPoints: list[Any]
    fCapacity: int

    def __init__(self, name: Any = "", title: Any = "", points: Any = 0) -> None:
        if isinstance(name, REvePointSet):
            super().__init__(name.fName, name.fTitle)
            self.CopyVizParams(name)
            self.ClonePoints(name)
        else:
            super().__init__(name, title)
            self.Reset(points)
        self.fMarkerSize = single(self.fMarkerSize)
        self.fPickable = True
        self.fTexX = self.fTexY = 0

    def SetMarkerColor(self, color: Any) -> None:
        self.SetMainColor(color)

    def ClonePoints(self, other: REvePointSet) -> None:
        self.fPoints = [triple(point) for point in other.fPoints]
        self.fCapacity = other.fCapacity

    def CloneElement(self) -> Any:
        return type(self)(self)

    def Reset(self, points: Any = 0) -> None:
        """``Reset``: no points, with room for as many as given."""
        self.fPoints = []
        self.fCapacity = int(points)

    def GetCapacity(self) -> int:
        return self.fCapacity

    def GrowFor(self, more: Any) -> int:
        """``GrowFor``: make room for so many more than there was room for; how many that was."""
        before = self.fCapacity
        self.fCapacity += int(more)
        return before

    def GetSize(self) -> int:
        return len(self.fPoints)

    def SetNextPoint(self, x: Any, y: Any, z: Any) -> int:
        return self.SetPoint(len(self.fPoints), x, y, z)

    def SetPoint(self, at: int, x: Any, y: Any, z: Any) -> int:
        """``SetPoint``: put point ``at`` where it is; the points before it that were not there
        are at the origin. How many there are."""
        if int(at) >= self.fCapacity:
            self.fCapacity = max(2 * self.fCapacity, int(at) + 1)
        missing = int(at) + 1 - len(self.fPoints)
        self.fPoints += [(0.0, 0.0, 0.0)] * missing
        self.fPoints[int(at)] = (single(x), single(y), single(z))
        return len(self.fPoints)

    def RefPoint(self, at: int) -> REveVector:
        """``RefPoint``: the point itself: what is written to it moves it."""
        point = self.fPoints[int(at)] = REveVector(*self.fPoints[int(at)])
        return point

    def _through(self, points: Any) -> None:
        """Have the points given instead of those there are."""
        self.fPoints = [(single(x), single(y), single(z)) for x, y, z in points]

    def _textured(self) -> None:
        self.fTexX, self.fTexY = texture_size(len(self.fPoints)) if self.fPoints else (0, 0)

    def BuildRenderData(self) -> None:
        if not self.fPoints:
            return
        self._textured()
        buffers = self._drawn_by("makeHit")
        if self.fMainTrans is not None:
            buffers.place(self.fMainTrans.Array())
        for point in self.fPoints:
            buffers.add_vertices((*point, 0.0))
        buffers.fit(4 * self.fTexX * self.fTexY)
        for values in zip(*self.fPoints, strict=True):  # the box they are in
            buffers.add_normals((min(values), max(values)))

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(fSize=len(self.fPoints), fTexX=self.fTexX, fTexY=self.fTexY,
                    fSecondarySelect=self.fAlwaysSecSelect)  # fmt: skip
        return size

    def ProjectedClass(self, projection: Any) -> type | None:
        return REvePointSetProjected


class REvePointSetProjected(REveProjected, REvePointSet):
    """``REvePointSetProjected``: the points on a plane."""

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def UpdateProjection(self) -> None:
        self._through(self._project(p) for p in self.fProjectable.fPoints)


@accessors(stamped=True, projected=True, LineStyle=int, LineWidth=int, RnrLine=bool,
           RnrPoints=bool, Smooth=bool, MarkerColor=int)  # fmt: skip
class REveLine(REvePointSet):
    """``REveLine``: points joined one to the next, shown as a line, as markers, or both."""

    _COLOR_MEMBER = "fLineColor"
    fLineColor = fLineStyle = fLineWidth = 1
    fMarkerColor = 416

    def __init__(self, name: Any = "", title: Any = "", points: Any = 0) -> None:
        self.fRnrLine, self.fRnrPoints, self.fSmooth = True, False, False
        super().__init__(name, title, points)

    def SetLineColor(self, color: Any) -> None:
        self.SetMainColor(color)

    def GetLineColor(self) -> int:
        return self.fLineColor

    def _looks(self) -> tuple[str, ...]:
        return (*super()._looks(), "fLineStyle", "fLineWidth", "fRnrLine", "fRnrPoints", "fSmooth")

    def ReduceSegmentLengths(self, most: Any) -> None:
        """``ReduceSegmentLengths``: put points in until none is further than ``most`` from the
        one before it, so that the line stays one where a projection bends it."""
        made = self.fPoints[:1]
        for before, point in zip(self.fPoints, self.fPoints[1:], strict=False):
            step = minus(point, before)
            parts = int(length(step) / float(most)) + 1 if length(step) > most else 1
            made += [added(before, times(step, k / parts)) for k in range(1, parts)]
            made.append(point)
        self._through(made)

    def CalculateLineLength(self) -> float:
        pairs = zip(self.fPoints, self.fPoints[1:], strict=False)
        return single(sum(length(minus(b, a)) for a, b in pairs))

    def GetLineStart(self) -> REveVector:
        return REveVector(*self.fPoints[0]) if self.fPoints else REveVector()

    def GetLineEnd(self) -> REveVector:
        return REveVector(*self.fPoints[-1]) if self.fPoints else REveVector()

    def BuildRenderData(self) -> None:
        if not self.fPoints:
            return
        self._textured()
        buffers = self._drawn_by("makeTrack")
        for point in self.fPoints:
            buffers.add_vertices(point)

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(fLineColor=self.fLineColor, fLineWidth=self.fLineWidth,
                    fLineStyle=self.fLineStyle)  # fmt: skip
        return size

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveLineProjected


class REveLineProjected(REveProjected, REveLine):
    """``REveLineProjected``: the line on a plane."""

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def UpdateProjection(self) -> None:
        self._through(self._project(p) for p in self.fProjectable.fPoints)


def joined(*given: Any) -> tuple[Any, Any]:
    """The two ends of a line, as six numbers or as two vectors."""
    if len(given) == 2:
        return triple(given[0]), triple(given[1])
    return triple(*given[:3]), triple(*given[3:])
