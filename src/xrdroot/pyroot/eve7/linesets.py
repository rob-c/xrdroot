"""Separate straight lines, with markers on them: ``REveStraightLineSet`` and what is made of
them - one that can be scaled about a place, and the outline of an ellipsoid."""

from __future__ import annotations

import math
from typing import Any

from ...eve.algebra import added, minus, single, times
from ...eve.buffers import texture_size
from .aunts import REveSecondarySelectable
from .base import accessors
from .points import Marked, joined
from .projected import REveProjectable, REveProjected
from .vectors import REveVector, triple

__all__ = ["REveEllipsoid", "REveEllipsoidProjected", "REveScalableStraightLineSet",
           "REveStraightLineSet", "REveStraightLineSetProjected"]  # fmt: skip


class _Plex:
    """``REveChunkManager``, as far as it is asked how much is in it."""

    def __init__(self, held: list[Any]) -> None:
        self._held = held

    def Size(self) -> int:
        return len(self._held)

    def Atom(self, at: int) -> Any:
        return self._held[int(at)]


class _Line:
    """``REveStraightLineSet::Line_t``."""

    def __init__(self, number: int, start: Any, end: Any) -> None:
        self.fId = number
        self.fV1, self.fV2 = ([single(x) for x in end_] for end_ in (start, end))


class _Marker:
    """``REveStraightLineSet::Marker_t``."""

    def __init__(self, place: Any, line: int) -> None:
        self.fV, self.fLineId = [single(x) for x in place], line


@accessors(stamped=True, LineStyle=int, LineWidth=int, RnrMarkers=bool, RnrLines=bool,
           DepthTest=bool)  # fmt: skip
class REveStraightLineSet(REveSecondarySelectable, REveProjectable, Marked):
    """``REveStraightLineSet``: lines that do not join, and markers along them."""

    _COLOR_MEMBER = "fLineColor"
    fLineColor = fLineStyle = fLineWidth = 1

    def __init__(self, name: Any = "StraightLineSet", title: Any = "") -> None:
        super().__init__(name, title)
        self._lines: list[_Line] = []
        self._markers: list[_Marker] = []
        self.fRnrMarkers = self.fRnrLines = self.fDepthTest = True
        self.fTexX = self.fTexY = 0
        self.fLineColor, self.fMarkerColor = 4, 2
        self.fPickable = True
        self.InitMainTrans(False)

    def SetLineColor(self, color: Any) -> None:
        self.SetMainColor(color)

    def GetLineColor(self) -> int:
        return self.fLineColor

    def GetLinePlex(self) -> _Plex:
        return _Plex(self._lines)

    def GetMarkerPlex(self) -> _Plex:
        return _Plex(self._markers)

    def AddLine(self, *given: Any) -> _Line:
        self._lines.append(_Line(len(self._lines), *joined(*given)))
        return self._lines[-1]

    def SetLine(self, at: int, *given: Any) -> None:
        self._lines[int(at)] = _Line(int(at), *joined(*given))

    def AddMarker(self, *given: Any) -> _Marker:
        """``AddMarker``: a marker some part of the way along a line, or at a place, which a
        line's number may be given with."""
        if len(given) == 2 and not hasattr(given[0], "fX"):
            line = self._lines[int(given[0])]
            place = added(triple(line.fV1), times(minus(triple(line.fV2), triple(line.fV1)),
                                                  float(given[1])))  # fmt: skip
            number = int(given[0])
        else:
            vector = hasattr(given[0], "fX")
            place = triple(given[0]) if vector else triple(*given[:3])
            rest = given[1:] if vector else given[3:]
            number = int(rest[0]) if rest else -1
        self._markers.append(_Marker(place, number))
        return self._markers[-1]

    def _looks(self) -> tuple[str, ...]:
        return (*super()._looks(), "fLineStyle", "fLineWidth", "fRnrLines", "fRnrMarkers",
                "fDepthTest")  # fmt: skip

    def BuildRenderData(self) -> None:
        buffers = self._drawn_by("makeStraightLineSet")
        buffers.place(self.RefMainTrans().Array())
        for line in self._lines:
            buffers.add_vertices((*line.fV1, *line.fV2))
            buffers.add_indices((line.fId,))
        for marker in self._markers:
            buffers.add_vertices(marker.fV)
            buffers.add_indices((marker.fLineId,))
        if self._markers:
            self.fTexX, self.fTexY = texture_size(len(self._markers))

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.update(
            fLinePlexSize=len(self._lines), fMarkerPlexSize=len(self._markers),
            fLineWidth=self.fLineWidth, fLineStyle=self.fLineStyle, fTexX=self.fTexX,
            fTexY=self.fTexY, fSecondarySelect=self.fAlwaysSecSelect,
        )  # fmt: skip
        return size

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveStraightLineSetProjected


class REveStraightLineSetProjected(REveProjected, REveStraightLineSet):
    """``REveStraightLineSetProjected``: the lines on a plane."""

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)

    def UpdateProjection(self) -> None:
        self._lines, self._markers = [], []
        for line in self.fProjectable._lines:
            self._cut(self._placed(line.fV1), self._placed(line.fV2), line.fId)
        for marker in self.fProjectable._markers:
            self._markers.append(_Marker(self._project(marker.fV), marker.fLineId))

    def _placed(self, point: Any) -> Any:
        """A point of the model where its placement has it, not projected yet."""
        moved = list(point)
        self.fProjectable.RefMainTrans().MultiplyIP(moved)
        return triple(moved)

    def _cut(self, start: Any, end: Any, number: int) -> None:
        """Draw a line, in two where the plane has two halves and it goes from one to the other."""
        projection = self.fManager.GetProjection().engine
        a, b = (projection.project(p, self.fDepth) for p in (start, end))
        if projection.accepts(a, b):
            self._lines.append(_Line(number, a, b))
            return
        near, far = (projection.project(p, self.fDepth) for p in projection.bisect(start, end))
        self._lines += [_Line(number, a, near), _Line(number, far, b)]


class REveScalableStraightLineSet(REveStraightLineSet):
    """``REveScalableStraightLineSet``: lines that grow and shrink about a place, such as the
    bars a jet's energy is shown by. Its markers stay where they are."""

    def __init__(self, name: Any = "ScalableStraightLineSet", title: Any = "") -> None:
        super().__init__(name, title)
        self.fCurrentScale = 1.0
        self.fScaleCenter = (0.0, 0.0, 0.0)

    def SetScaleCenter(self, x: Any, y: Any, z: Any) -> None:
        self.fScaleCenter = (single(x), single(y), single(z))

    def GetScale(self) -> float:
        return self.fCurrentScale

    def SetScale(self, scale: Any) -> None:
        factor = float(scale) / self.fCurrentScale
        self.fCurrentScale = float(scale)
        for line in self._lines:
            line.fV1, line.fV2 = self._scaled(line.fV1, factor), self._scaled(line.fV2, factor)

    def _scaled(self, point: Any, factor: float) -> list[float]:
        away = minus(triple(point), self.fScaleCenter)
        return [single(x) for x in added(self.fScaleCenter, times(away, factor))]


class REveEllipsoid(REveStraightLineSet):
    """``REveEllipsoid``: three ellipses, each through two of the ellipsoid's axes."""

    def __init__(self, name: Any = "REveEllipsoid", title: Any = "") -> None:
        super().__init__(name, title)
        self.fV0, self.fV1, self.fV2 = REveVector(), REveVector(), REveVector()
        self.fPhiStep = single(0.01)

    def SetBaseVectors(self, v0: Any, v1: Any, v2: Any) -> None:
        self.fV0, self.fV1, self.fV2 = (REveVector(v) for v in (v0, v1, v2))

    def SetPhiStep(self, step: Any) -> None:
        self.fPhiStep = single(step)

    def Outline(self) -> None:
        """``Outline``: the lines of the three ellipses."""
        for a, b in ((self.fV0, self.fV1), (self.fV0, self.fV2), (self.fV1, self.fV2)):
            self._arch(a, b)

    def _arch(self, a: Any, b: Any) -> None:
        for start, end in _ellipse(triple(a), triple(b), self.fPhiStep):
            self.AddLine(*start, *end)

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveEllipsoidProjected


def _ellipse(a: Any, b: Any, step: float) -> list[tuple[Any, Any]]:
    """The lines round the ellipse of two axes, a step of the angle each."""
    points = [a]
    angle = 0.0
    while angle < single(2 * math.pi):
        points.append(added(times(a, math.cos(angle)), times(b, math.sin(angle))))
        angle = single(angle + step)
    return list(zip(points, [*points[1:], a], strict=True))


class REveEllipsoidProjected(REveStraightLineSetProjected):
    """``REveEllipsoidProjected``: of an ellipsoid's three ellipses, the one that covers most of
    the plane."""

    def UpdateProjection(self) -> None:
        self._lines = []
        self.OutlineProjected()

    def OutlineProjected(self) -> None:
        model = self.fProjectable
        projection = self.fManager.GetProjection().engine
        pairs = [(model.fV0, model.fV1), (model.fV0, model.fV2), (model.fV1, model.fV2)]

        def covered(pair: Any) -> float:
            (ax, ay, _), (bx, by, _) = (projection.project(triple(v)) for v in pair)
            return abs(float(ax * by - ay * bx))

        a, b = (triple(v) for v in max(pairs, key=covered))
        for start, end in _ellipse(a, b, model.fPhiStep):
            self._cut(self._placed(start), self._placed(end), len(self._lines))
