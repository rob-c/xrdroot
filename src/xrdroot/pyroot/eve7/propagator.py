"""``REveTrackPropagator``: how tracks are followed, and the magnetic fields they bend in."""

from __future__ import annotations

from itertools import pairwise
from typing import Any

from ...eve.algebra import length, minus
from ...eve.propagate import Limits, Propagator, Stepper, outside
from ..core import messages
from ..graphics import TMarker
from .base import Rooted, accessors
from .element import REveElement
from .vectors import REveVectorD, triple

__all__ = ["REveMagField", "REveMagFieldConst", "REveMagFieldDuo", "REveTrackPropagator"]


class REveMagField(Rooted):
    """``REveMagField``: what a field of a macro's own derives from, giving ``GetField``."""

    fFieldConstant = False

    def IsConst(self) -> bool:
        return self.fFieldConstant

    def PrintField(self, x: Any, y: Any, z: Any) -> None:
        bx, by, bz = triple(self.GetField(x, y, z))
        print(f"v({float(x):f}, {float(y):f}, {float(z):f}) B({bx:f}, {by:f}, {bz:f}) ")

    def GetMaxFieldMag(self) -> float:
        raise NotImplementedError("REveMagField::GetMaxFieldMag is for a field's own class to say")

    def GetField(self, *place: Any) -> Any:
        raise NotImplementedError("REveMagField::GetField is for a field's own class to say")


class REveMagFieldConst(REveMagField):
    """``REveMagFieldConst``: the same field everywhere."""

    fFieldConstant = True

    def __init__(self, x: Any, y: Any, z: Any) -> None:
        self.fB = REveVectorD(x, y, z)

    def GetMaxFieldMag(self) -> float:
        return float(self.fB.Mag())

    def GetField(self, *place: Any) -> Any:
        return self.fB


class REveMagFieldDuo(REveMagField):
    """``REveMagFieldDuo``: a field along z inside a radius, and another outside it."""

    def __init__(self, radius: Any, inside: Any, beyond: Any) -> None:
        self.fBIn, self.fBOut = REveVectorD(0, 0, inside), REveVectorD(0, 0, beyond)
        self.fR2 = float(radius) ** 2

    def GetMaxFieldMag(self) -> float:
        return float(max(self.fBIn.Mag(), self.fBOut.Mag()))

    def GetField(self, *place: Any) -> Any:
        x, y, _ = triple(*place)
        return self.fBIn if x * x + y * y < self.fR2 else self.fBOut


def _marker(color: int, style: int, size: float) -> Any:
    made = TMarker()
    made.SetMarkerColor(color)
    made.SetMarkerStyle(style)
    made.SetMarkerSize(size)
    return made


def _limited(member: str) -> tuple[Any, Any]:
    """The getter and the setter of one of the limits tracks are followed within."""

    def get(self: Any) -> Any:
        return getattr(self.limits, member)

    def put(self: Any, value: Any) -> None:
        setattr(self.limits, member, float(value))
        self.RebuildTracks()

    return get, put


@accessors(EditPathMarks=bool)
class REveTrackPropagator(REveElement):
    """``REveTrackPropagator``: the field and the limits; a track it is of is made again when
    they change."""

    kHelix, kRungeKutta = 0, 1
    kPTB_Break, kPTB_UseFirstPointPos, kPTB_UseLastPointPos = 0, 1, 2
    fgDefMagField = 0.5

    def __init__(self, name: Any = "REveTrackPropagator", title: Any = "", field: Any = None,
                 own: Any = True) -> None:  # fmt: skip
        del own
        super().__init__(name, title)
        self.limits = Limits()
        self.fMagFieldObj = field or REveMagFieldConst(0.0, 0.0, self.fgDefMagField)
        self.fEditPathMarks = self.fRnrDaughters = self.fRnrReferences = self.fRnrDecay = False
        self.fRnrCluster2Ds = self.fRnrFV = self.fRnrPTBMarkers = False
        self.fFitDaughters = self.fFitReferences = self.fFitDecay = True
        self.fFitCluster2Ds = self.fFitLineSegments = True
        self.fProjTrackBreaking = self.kPTB_Break
        self.fPMAtt, self.fFVAtt = _marker(400, 2, 2), _marker(632, 4, 1.5)
        self.fPTBAtt = _marker(600, 4, 0.8)
        self.fBackRefs: list[Any] = []
        self.fLastPoints: list[Any] = []
        self.path: Propagator | None = None
        self.stepper = Stepper()

    # -- the tracks it is of

    def IncRefCount(self, track: Any = None) -> None:
        """``IncRefCount``: one more holds it: a track, to be made again when it changes, or a
        macro, of which there is nothing to know."""
        if track is not None:
            self.fBackRefs.append(track)

    def DecRefCount(self, track: Any = None) -> None:
        self.fBackRefs = [one for one in self.fBackRefs if one is not track]

    def RebuildTracks(self) -> None:
        for one in self.fBackRefs:
            if hasattr(one, "MakeTrack"):
                one.MakeTrack()
                one.StampObjProps()

    def StampAllTracks(self) -> None:
        for one in self.fBackRefs:
            one.StampObjProps()

    # -- the field

    def SetMagField(self, *b: Any) -> None:
        """``SetMagField``: the same field everywhere: along z, or three numbers."""
        self.SetMagFieldObj(REveMagFieldConst(*((0, 0, *b) if len(b) == 1 else b)))

    def SetMagFieldObj(self, field: Any, own: Any = True) -> None:
        del own
        self.fMagFieldObj = field
        self.RebuildTracks()

    def GetMagField(self, x: Any, y: Any, z: Any) -> Any:
        return self.fMagFieldObj.GetField(x, y, z)

    def PrintMagField(self, x: Any, y: Any, z: Any) -> None:
        self.fMagFieldObj.PrintField(x, y, z)

    # -- the limits

    GetMaxR, SetMaxR = _limited("radius")
    GetMaxZ, SetMaxZ = _limited("depth")
    GetMaxOrbs, SetMaxOrbs = _limited("orbits")
    GetMaxAng, SetMaxAng = _limited("angle")
    GetMaxStep, SetMaxStep = _limited("step")
    GetDelta, SetDelta = _limited("delta")

    def GetStepper(self) -> int:
        return int(self.limits.runge_kutta)

    def SetStepper(self, stepper: int) -> None:
        self.limits.runge_kutta = int(stepper) == self.kRungeKutta

    @staticmethod
    def IsOutsideBounds(point: Any, radius_squared: float, depth: float) -> bool:
        return outside(triple(point), Limits(float(radius_squared) ** 0.5, float(depth)))

    def RefPMAtt(self) -> Any:
        return self.fPMAtt

    def RefFVAtt(self) -> Any:
        return self.fFVAtt

    def RefPTBAtt(self) -> Any:
        return self.fPTBAtt

    # -- following one track

    def InitTrack(self, vertex: Any, charge: int) -> None:
        """``InitTrack``: a track starts from here. The helix is still that of the one before,
        until it is first taken afresh."""
        self.path = Propagator(lambda v: triple(self.fMagFieldObj.GetField(*v)),
                               bool(self.fMagFieldObj.IsConst()), self.limits, int(charge),
                               triple(vertex), stepper=self.stepper)  # fmt: skip

    def ResetTrack(self) -> None:
        """``ResetTrack``: the track is done with; where it went is still ``GetLastPoints``."""
        self.fLastPoints = [REveVectorD(*v) for v in self._path().points]
        self.path = None

    def _path(self) -> Propagator:
        if self.path is None:
            raise ValueError("REveTrackPropagator is following no track: InitTrack starts one")
        return self.path

    def GetCurrentPoint(self) -> int:
        return len(self._path().points) - 1

    def GetLastPoints(self) -> list[Any]:
        return self.fLastPoints

    def GetTrackLength(self, first: int = 0, last: int = -1) -> float:
        """``GetTrackLength``: how long the line drawn is between two of its points."""
        points = self._path().points[first : None if last < 0 else last + 1]
        return float(sum(length(minus(b, a)) for a, b in pairwise(points)))

    def GoToBounds(self, momentum: Any) -> None:
        momentum.Set(*self._path().to_bounds(triple(momentum)))

    def GoToVertex(self, vertex: Any, momentum: Any) -> bool:
        return _moved(momentum, self._path().to_vertex(triple(vertex), triple(momentum)))

    def GoToLineSegment(self, start: Any, way: Any, momentum: Any) -> bool:
        there = self._path().to_segment(triple(start), triple(way), triple(momentum))
        return _moved(momentum, there)

    def IntersectPlane(self, momentum: Any, point: Any, normal: Any, crossing: Any) -> bool:
        """``IntersectPlane``: where the track crosses a plane, put into ``crossing``."""
        path = self._path()
        found = path.to_crossing(triple(point), triple(normal), triple(momentum))
        if found is not None:
            crossing.Set(*found)
        elif path.charge:
            messages.Warning("HelixIntersectPlane", "going away from the plane.")
        return found is not None

    def FillPointSet(self, points: Any) -> None:
        points._through(self._path().points)


def _moved(momentum: Any, reached: tuple[Any, bool]) -> bool:
    """Give the caller the momentum the track has now; whether it got where it was to go."""
    momentum.Set(*reached[0])
    return reached[1]


def _remaking(member: str, kind: type) -> tuple[Any, Any]:
    """The getter and the setter of something the tracks are made again for when it changes:
    which marks they are made to pass, which are shown, and how they are cut on a plane."""

    def get(self: Any) -> Any:
        return kind(getattr(self, member))

    def put(self: Any, value: Any) -> None:
        setattr(self, member, kind(value))
        self.RebuildTracks()

    return get, put


for _name in ("FitDaughters", "FitReferences", "FitDecay", "FitCluster2Ds", "FitLineSegments",
              "RnrDaughters", "RnrReferences", "RnrDecay", "RnrCluster2Ds", "RnrFV",
              "RnrPTBMarkers", "ProjTrackBreaking"):  # fmt: skip
    _get, _put = _remaking(f"f{_name}", int if _name == "ProjTrackBreaking" else bool)
    setattr(REveTrackPropagator, f"Get{_name}", _get)
    setattr(REveTrackPropagator, f"Set{_name}", _put)
