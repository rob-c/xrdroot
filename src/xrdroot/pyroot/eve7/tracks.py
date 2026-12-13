"""``REveTrack``: the path of a particle through the field, and the same path on a plane."""

from __future__ import annotations

import math
from typing import Any

from ...eve.algebra import single
from ..core import messages
from ..particles import TParticle
from .base import Rooted, accessors
from .element import REveElement
from .points import Marked, REveLine
from .projected import REveProjectable, REveProjected
from .propagator import REveTrackPropagator
from .vectors import REveVectorD, REveVectorF

__all__ = ["REveMCTrack", "REvePathMark", "REvePathMarkD", "REvePathMarkF", "REveRecTrack",
           "REveRecTrackD", "REveRecTrackF", "REveTrack", "REveTrackList", "REveTrackListProjected",
           "REveTrackProjected"]  # fmt: skip

#: ``kMinInt``: an index or a label nobody has set.
UNSET = -(2**31)


class REvePathMarkD(Rooted):
    """``REvePathMarkD``: somewhere a track is known to have been, and with what momentum."""

    kReference, kDaughter, kDecay, kCluster2D, kLineSegment = range(5)
    _NAMES = ("Reference", "Daughter", "Decay", "Cluster2D", "LineSegment")
    _VECTOR: type = REveVectorD
    fType: int
    fTime: float
    fV: Any
    fP: Any
    fE: Any

    def __init__(self, kind: Any = 0, *given: Any) -> None:
        if isinstance(kind, REvePathMarkD):
            given, kind = (kind.fV, kind.fP, kind.fE, kind.fTime), kind.fType
        vectors = [one for one in given if hasattr(one, "__len__")]
        self.fType = int(kind)
        self.fV, self.fP, self.fE = (
            self._VECTOR(*(vectors[i] if i < len(vectors) else (0, 0, 0))) for i in range(3))
        self.fTime = float(given[-1]) if len(given) > len(vectors) else 0.0

    def TypeName(self) -> str:
        return self._NAMES[self.fType]


class REvePathMarkF(REvePathMarkD):
    """``REvePathMarkF``: the same in single precision."""

    _VECTOR = REveVectorF


REvePathMark = REvePathMarkF


class REveRecTrackF(Rooted):
    """``REveRecTrack``: a track as a detector's reconstruction gives it."""

    _VECTOR: type = REveVectorF

    def __init__(self) -> None:
        self.fLabel = self.fIndex = -1
        self.fStatus = self.fSign = 0
        self.fV, self.fP, self.fBeta = self._VECTOR(), self._VECTOR(), 0.0

    def Pt(self) -> float:
        return single(self.fP.Perp())


class REveRecTrackD(REveRecTrackF):
    """``REveRecTrackD``: the same in double precision."""

    _VECTOR = REveVectorD


REveRecTrack = REveRecTrackF


class REveMCTrack(TParticle):
    """``REveMCTrack``: a simulated particle, with its place in the event."""

    def __init__(self, *given: Any) -> None:
        super().__init__(*given)
        self.fLabel = self.fIndex = self.fEvaLabel = -1


@accessors(DpDs=float, Pdg=int, Charge=int, Label=int, Index=int, Status=int,
           LockPoints=bool)  # fmt: skip
class REveTrack(REveLine):
    """``REveTrack``: where a particle starts and how it moves; ``MakeTrack`` follows it."""

    kBPTDefault, kBPTAlways, kBPTNever = 0, 1, 2

    def __init__(self, source: Any = None, *rest: Any) -> None:
        super().__init__()
        self.fV, self.fP, self.fPEnd = REveVectorD(), REveVectorD(), REveVectorD()
        self.fBeta = self.fDpDs = 0.0
        self.fPdg = self.fCharge = self.fStatus = self.fLastPMIdx = 0
        self.fLabel = self.fIndex = UNSET
        self.fLockPoints = False
        self.fPathMarks: list[REvePathMarkD] = []
        self.fPropagator: Any = None
        if isinstance(source, TParticle):
            self._simulated(source, rest[0] if not isinstance(source, REveMCTrack) else None)
        elif isinstance(source, REveRecTrackF):
            self._measured(source)
        elif isinstance(source, REveTrack):
            self._copied(source)
        if rest and not isinstance(rest[-1], int):
            self.SetPropagator(rest[-1])

    def _simulated(self, particle: Any, label: Any) -> None:
        self.fV.Set(particle.Vx(), particle.Vy(), particle.Vz())
        self.fP.Set(particle.Px(), particle.Py(), particle.Pz())
        self.fBeta = particle.P() / particle.Energy() if particle.Energy() else math.inf
        self.fLabel = int(particle.fLabel if label is None else label)
        if label is None:
            self.fIndex = int(particle.fIndex)
        known = particle.GetPDG()
        if known:
            self.fPdg = 0 if label is None else int(known.PdgCode())  # as ROOT leaves it
            self.fCharge = round(known.Charge() / 3)
        self.fName = particle.GetName()

    def _measured(self, track: Any) -> None:
        self.fV.Set(track.fV)
        self.fP.Set(track.fP)
        self.fBeta, self.fCharge = track.fBeta, track.fSign
        self.fLabel, self.fIndex, self.fStatus = track.fLabel, track.fIndex, track.fStatus

    def _copied(self, track: Any) -> None:
        self.fName, self.fTitle = track.fName, track.fTitle
        self.SetTrackParams(track)
        self.fStatus = track.fStatus
        self.SetPathMarks(track)
        self.CopyVizParams(track)
        self.ClonePoints(track)

    def SetTrackParams(self, track: Any) -> None:
        """``SetTrackParams``: start as another does, with no marks, and the other's propagator
        where this has none yet."""
        for name in ("fBeta", "fPdg", "fCharge", "fLabel", "fIndex"):
            setattr(self, name, getattr(track, name))
        self.fV.Set(track.fV)
        self.fP.Set(track.fP)
        self.fPathMarks = []
        if self.fPropagator is None:
            self.SetPropagator(track.fPropagator)

    def SetStdTitle(self) -> None:
        """``SetStdTitle``: what a track is, as its tooltip says it."""
        index, label = ("<undef>" if n == UNSET else str(n) for n in (self.fIndex, self.fLabel))
        x, y, z = self.fV
        self.SetTitle(f"Index={index}, Label={label}\nChg={self.fCharge}, Pdg={self.fPdg}\n"
                      f"pT={self.fP.Perp():.3f}, pZ={self.fP.fZ:.3f}\n"
                      f"V=({x:.3f}, {y:.3f}, {z:.3f})")  # fmt: skip

    def GetPropagator(self) -> Any:
        return self.fPropagator

    def SetPropagator(self, propagator: Any) -> None:
        if self.fPropagator is not None:
            self.fPropagator.DecRefCount(self)
        self.fPropagator = propagator
        if propagator is not None:
            propagator.IncRefCount(self)

    def GetVertex(self) -> Any:
        return self.fV

    def GetMomentum(self) -> Any:
        return self.fP

    def GetEndMomentum(self) -> Any:
        return self.fPEnd

    def GetLastPMIdx(self) -> int:
        return self.fLastPMIdx

    def SetAttLineAttMarker(self, tracks: Any) -> None:
        for name in ("fLineColor", "fLineStyle", "fLineWidth", "fRnrLine", "fRnrPoints",
                     "fMarkerColor", "fMarkerSize", "fMarkerStyle"):  # fmt: skip
            setattr(self, name, getattr(tracks, name))

    # -- the marks on its way

    def AddPathMark(self, mark: Any) -> None:
        self.fPathMarks.append(REvePathMarkD(mark))

    def RefPathMarks(self) -> list[REvePathMarkD]:
        return self.fPathMarks

    def SetPathMarks(self, track: Any) -> None:
        self.fPathMarks += track.fPathMarks

    def SortPathMarksByTime(self) -> None:
        self.fPathMarks.sort(key=lambda mark: mark.fTime)

    def PrintPathMarks(self) -> None:
        print(f"REveTrack '{self.fName}', number of path marks {len(self.fPathMarks)}, "
              f"label {self.fLabel}")  # fmt: skip
        for mark in self.fPathMarks:
            momentum = " ".join(f"{x:f}" for x in mark.fP)
            place = " ".join(f"{x:e}" for x in mark.fV)
            first, *others = mark.fE
            extra = " ".join(f"{x:f}" for x in (*others, mark.fTime))
            print(f"  {mark.TypeName():<9s}  p: {momentum} Vertex: {place} {first:g} Extra:{extra}")

    # -- following it

    def MakeTrack(self, recurse: Any = True) -> None:
        """``MakeTrack``: follow the track through its marks and on to the edge, unless its
        points are locked; its children's after it where that is asked for."""
        if not self.fLockPoints:
            self.Reset()
            self.fLastPMIdx = 0
            rule = self.fPropagator or default_propagator()
            if not rule.IsOutsideBounds(self.fV, rule.GetMaxR() ** 2, rule.GetMaxZ()):
                self._followed(rule)
        for child in self.fChildren if recurse else ():
            if isinstance(child, REveTrack):
                child.MakeTrack(recurse)

    def _followed(self, rule: Any) -> None:
        momentum = REveVectorD(self.fP)
        rule.InitTrack(self.fV, self.fCharge)
        if not self._decays(rule, momentum):
            rule.GoToBounds(momentum)
        self.fPEnd.Set(momentum)
        rule.FillPointSet(self)
        rule.ResetTrack()

    def _decays(self, rule: Any, momentum: Any) -> bool:
        """Go through the marks, until one is the particle's end or is not reached."""
        for mark in self.fPathMarks:
            passed = _PASSES[mark.fType](rule, mark, momentum)
            if not passed:
                return False
            self.fLastPMIdx += 1
            if mark.fType == mark.kDecay and rule.GetFitDecay():
                return True
        return False

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveTrackProjected


def _inside(rule: Any, place: Any) -> bool:
    return not rule.IsOutsideBounds(place, rule.GetMaxR() ** 2, rule.GetMaxZ())


def _reference(rule: Any, mark: Any, momentum: Any) -> bool:
    """A place the particle was in, with the momentum it had there."""
    if not _inside(rule, mark.fV):
        return False
    if rule.GetFitReferences():
        if not rule.GoToVertex(mark.fV, momentum):
            return False
        momentum.Set(mark.fP)
    return True


def _daughter(rule: Any, mark: Any, momentum: Any) -> bool:
    """A place something left the particle, with the momentum it took."""
    if not _inside(rule, mark.fV):
        return False
    if rule.GetFitDaughters():
        if not rule.GoToVertex(mark.fV, momentum):
            return False
        momentum -= mark.fP
    return True


def _decay(rule: Any, mark: Any, momentum: Any) -> bool:
    if not _inside(rule, mark.fV):
        return False
    if rule.GetFitDecay():
        rule.GoToVertex(mark.fV, momentum)
    return True


def _cluster(rule: Any, mark: Any, momentum: Any) -> bool:
    """A flat cluster: the plane it is in is crossed as near its middle as it is long."""
    if not rule.GetFitCluster2Ds():
        return _inside(rule, mark.fV)
    crossing = REveVectorD()
    if not rule.IntersectPlane(momentum, mark.fV, mark.fP, crossing):
        what = "Failed to intersect plane for Cluster2D. Ignoring path-mark."
        messages.Warning("REveTrack::MakeTrack", what)
        return True
    along = mark.fE.Dot(crossing - mark.fV)
    target = mark.fV + mark.fE * along
    return _inside(rule, target) and bool(rule.GoToVertex(target, momentum))


def _segment(rule: Any, mark: Any, momentum: Any) -> bool:
    if not _inside(rule, mark.fV):
        return False
    return not rule.GetFitLineSegments() or bool(
        rule.GoToLineSegment(mark.fV, mark.fE, momentum))


#: How a track goes through each kind of mark: whether it goes on.
_PASSES = (_reference, _daughter, _decay, _cluster, _segment)

#: The propagator of a track that was given none, made when one is first wanted.
_DEFAULT: list[REveTrackPropagator] = []


def default_propagator() -> REveTrackPropagator:
    """``REveTrackPropagator::fgDefault``."""
    if not _DEFAULT:
        _DEFAULT.append(REveTrackPropagator())
    return _DEFAULT[0]


def _one_sided(points: list[Any], side: float | None) -> list[Any]:
    """The points, all of them on one side of the beam where there is a side to keep to."""
    if side is None:
        return points
    return [(x, math.copysign(y, side), z) for x, y, z in points]


class REveTrackProjected(REveProjected, REveTrack):
    """``REveTrackProjected``: a track on a plane, cut where it would cross from one half of the
    plane to the other."""

    def __init__(self, *given: Any) -> None:
        super().__init__(*given)
        self.fBreakPoints: list[int] = []

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)
        self.SetTrackParams(model)
        self.SetLockPoints(model.GetLockPoints())

    def UpdateProjection(self) -> None:
        self.MakeTrack(False)

    def MakeTrack(self, recurse: Any = True) -> None:
        """``MakeTrack``: the model's points, or those of the same track made here, more of
        them where a step is too long to be drawn straight on the plane."""
        self.fBreakPoints = []
        self.fPathMarks = list(self.fProjectable.fPathMarks)
        if self.fLockPoints or self.fProjectable.GetSize() > 0:
            self.ClonePoints(self.fProjectable)
            self.fLastPMIdx = self.fProjectable.GetLastPMIdx()
        else:
            super().MakeTrack(recurse)
        if self.fPoints:
            self.ReduceSegmentLengths(self.fManager.GetProjection().GetMaxTrackStep())
            self._cut_up()

    def _cut_up(self) -> None:
        """Project the points, with two more wherever two are on two sides of the beam."""
        engine = self.fManager.GetProjection().engine
        placed = [self._placed(point) for point in self.fPoints]
        drawn = [engine.project(point, self.fDepth) for point in placed]
        near = (self.fPropagator or default_propagator()).GetDelta()
        made = drawn[:1]
        for at in range(1, len(drawn)):
            if not engine.accepts(drawn[at - 1], drawn[at], near):
                left, right = engine.bisect(placed[at - 1], placed[at])
                made.append(engine.project(left, self.fDepth))
                self.fBreakPoints.append(len(made))
                made.append(engine.project(right, self.fDepth))
            made.append(drawn[at])
        self.fBreakPoints.append(len(made))
        self._through(_one_sided(made, self._side(made)))

    def _side(self, drawn: list[Any]) -> float | None:
        """The side of the beam the whole track is drawn on, where its propagator wants it on
        that of its first point or of its last and the plane has two."""
        ends = {REveTrackPropagator.kPTB_UseFirstPointPos: 0,
                REveTrackPropagator.kPTB_UseLastPointPos: -1}  # fmt: skip
        rule = self.fPropagator or default_propagator()
        end = ends.get(rule.GetProjTrackBreaking())
        if end is None or not self.fManager.GetProjection().HasSeveralSubSpaces():
            return None
        return float(drawn[end][1])

    def PrintLineSegments(self) -> None:
        """``PrintLineSegments``: each piece of the track, and from where to where it goes."""
        print(f"{self.fName} LineSegments:")
        first = 0
        for at, last in enumerate(self.fBreakPoints):
            start, end = ("({:f}, {:f}, {:f})".format(*self.fPoints[i]) for i in (first, last - 1))
            print(f"seg {at} size {last - first} start {first} ::{start} {end}")
            first = last

    def BuildRenderData(self) -> None:
        super().BuildRenderData()
        if self.fRenderData is not None:
            self.fRenderData.add_indices(self.fBreakPoints)

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        size = super().WriteCoreJson(core, offset)
        core.setdefault("render_data", {})["break_point_size"] = len(self.fBreakPoints)
        return size


def _spread(name: str, member: str) -> Any:
    """``SetX(value)`` of a list: its own, and that of the tracks under it that had the same."""

    def put(self: Any, value: Any, under: Any = None) -> None:
        before = getattr(self, member)
        for child in (under or self).RefChildren():
            if getattr(child, member, None) == before:
                getattr(child, name)(value)
            if self.fRecurse and child.HasChildren():
                put(self, value, child)
        if under is None:
            own = getattr(super(REveTrackList, self), name, None)
            own(value) if own is not None else setattr(self, member, value)
            self.StampObjProps()

    put.__name__ = name
    return put


def _nice(limit: float) -> float:
    """A momentum rounded up to two figures."""
    if limit < 1e-3:
        return 1e-3
    factor = 10.0 ** (1 - math.floor(math.log10(limit)))
    return math.ceil(factor * limit) / factor


@accessors(Recurse=bool, LineStyle=int, LineWidth=int)
class REveTrackList(REveProjectable, Marked):
    """``REveTrackList``: tracks of one propagator, with the looks they have in common."""

    _COLOR_MEMBER = "fLineColor"
    fLineColor = fLineStyle = fLineWidth = 1

    def __init__(self, name: Any = "", propagator: Any = None) -> None:
        if isinstance(name, REveTrackPropagator):
            name, propagator = "", name
        super().__init__(name or "")
        self.fRecurse = self.fRnrLine = True
        self.fRnrPoints = False
        self.fMinPt = self.fMaxPt = self.fLimPt = self.fMinP = self.fMaxP = self.fLimP = 0.0
        self.fPropagator = propagator or REveTrackPropagator()
        self.fPropagator.IncRefCount(self)
        self.SetChildClass(REveTrack.Class())

    SetMainColor = SetLineColor = _spread("SetMainColor", "fLineColor")
    SetLineWidth = _spread("SetLineWidth", "fLineWidth")
    SetLineStyle = _spread("SetLineStyle", "fLineStyle")
    SetMarkerColor = _spread("SetMarkerColor", "fMarkerColor")
    SetMarkerSize = _spread("SetMarkerSize", "fMarkerSize")
    SetMarkerStyle = _spread("SetMarkerStyle", "fMarkerStyle")
    SetRnrLine = _spread("SetRnrLine", "fRnrLine")
    SetRnrPoints = _spread("SetRnrPoints", "fRnrPoints")

    def GetMinPt(self) -> float:
        return self.fMinPt

    def GetMaxPt(self) -> float:
        return self.fMaxPt

    def GetLimPt(self) -> float:
        return self.fLimPt

    def GetMinP(self) -> float:
        return self.fMinP

    def GetMaxP(self) -> float:
        return self.fMaxP

    def GetLimP(self) -> float:
        return self.fLimP

    def GetLineColor(self) -> int:
        return self.fLineColor

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        """What a page is told: what it is of any element, and nothing of the looks, which the
        tracks have."""
        return REveElement.WriteCoreJson(self, core, offset)

    def GetRnrLine(self) -> bool:
        return bool(self.fRnrLine)

    def GetRnrPoints(self) -> bool:
        return bool(self.fRnrPoints)

    def GetPropagator(self) -> Any:
        return self.fPropagator

    def SetPropagator(self, propagator: Any) -> None:
        self.fPropagator.DecRefCount(self)
        self.fPropagator = propagator
        propagator.IncRefCount(self)

    def tracks(self, under: Any = None) -> list[Any]:
        """Every track under the list, the branches of a track included where it recurses."""
        found = []
        for child in (under or self).RefChildren():
            found += [child] if isinstance(child, REveTrack) else []
            found += self.tracks(child) if self.fRecurse and child.HasChildren() else []
        return found

    def MakeTracks(self, recurse: Any = True) -> None:
        for child in self.fChildren:
            if isinstance(child, REveTrack):
                child.MakeTrack(recurse)
        self._limited(self.tracks())

    def FindMomentumLimits(self, *how: Any) -> None:
        """``FindMomentumLimits``: the largest momenta of the tracks, rounded up, as the range
        a cut may have."""
        del how
        if self.fChildren:
            self._limited(self.tracks())
        else:
            self.fMinPt = self.fMaxPt = self.fLimPt = self.fMinP = self.fMaxP = self.fLimP = 0.0

    def _limited(self, tracks: list[Any]) -> None:
        """Take the limits from the tracks, and bring the cuts there are within them."""
        self.fLimPt = _nice(max((t.fP.Perp() for t in tracks), default=0.0))
        self.fLimP = _nice(max((t.fP.Mag() for t in tracks), default=0.0))
        self.fMaxPt = min(self.fMaxPt or self.fLimPt, self.fLimPt)
        self.fMaxP = min(self.fMaxP or self.fLimP, self.fLimP)
        self.fMinPt, self.fMinP = min(self.fMinPt, self.fMaxPt), min(self.fMinP, self.fMaxP)

    def SelectByPt(self, low: Any, high: Any, under: Any = None) -> None:
        """``SelectByPt``: show the tracks of a range of transverse momentum, and no others."""
        self.fMinPt, self.fMaxPt = float(low), float(high)
        for track in self.tracks(under):
            track.SetRnrState(low <= track.fP.Perp() <= high)

    def SelectByP(self, low: Any, high: Any, under: Any = None) -> None:
        self.fMinP, self.fMaxP = float(low), float(high)
        for track in self.tracks(under):
            track.SetRnrState(low <= track.fP.Mag() <= high)

    def FindTrackByLabel(self, label: int) -> Any:
        return next((t for t in self.tracks() if t.fLabel == int(label)), None)

    def FindTrackByIndex(self, index: int) -> Any:
        return next((t for t in self.tracks() if t.fIndex == int(index)), None)

    def _looks(self) -> tuple[str, ...]:
        return (*super()._looks(), "fLineStyle", "fLineWidth", "fRnrLine", "fRnrPoints")

    def ProjectedClass(self, projection: Any) -> type | None:
        return REveTrackListProjected


class REveTrackListProjected(REveProjected, REveTrackList):
    """``REveTrackListProjected``: the list the tracks on a plane are under."""

    def SetProjection(self, manager: Any, model: Any) -> None:
        super().SetProjection(manager, model)
        self.CopyVizParams(model)
        self.SetPropagator(model.GetPropagator())

    def SetDepth(self, depth: Any, under: Any = None) -> None:
        super().SetDepth(depth)
        for child in (under or self).RefChildren():
            if hasattr(child, "SetDepth"):
                child.SetDepth(depth)
