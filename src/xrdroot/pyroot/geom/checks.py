"""``TGeoChecker``: which placed shapes share space, and which daughter leaves its mother.

ROOT's check samples the surface it draws a shape with - the vertices of the tessellation - in
the other shape's own frame, asks whether that shape holds the point by more than the tolerance
the check was given, and, for a daughter reaching out of its mother, how far past the mother's
surface it lies. This module does the same over :mod:`xrdroot.geom.inside`, which answers a whole
array of points in one pass, so a shape is sampled once rather than point by point.

Two shapes are only sampled when the boxes drawn about them meet, which is ROOT's own first
rejection: a pair known to be apart cannot share space, and most pairs in a real geometry are.

What a check finds is left in the geometry's list of overlaps, sorted and named ``ov00000``
upwards by :meth:`xrdroot.pyroot.geom.manager.TGeoManager.CheckOverlaps`, so a caller reads the
answer the way it reads ROOT's.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from itertools import combinations
from typing import Any

import numpy as np

from ...geom.inside import depth as _depth
from ...geom.inside import inside as _inside
from ...geom.navigate import TOLERANCE
from ...rdf.frame import GetThreadPoolSize, IsImplicitMTEnabled
from ..core.messages import message
from ..core.objects import TNamed, TObject
from .matrices import TGeoHMatrix, gGeoIdentity
from .polyshapes import TGeoCompositeShape, TGeoTessellated, _turned_box

__all__ = ["TGeoChecker", "TGeoOverlap"]

#: How many places ROOT records for one overlap: enough to draw the region, not all of a surface.
RECORDED = 100


def _to_world(matrix: Any, points: Any) -> np.ndarray[Any, Any]:
    """The points of a shape's own frame as the frame it is placed in has them."""
    return np.asarray((matrix or gGeoIdentity)._xrd.to_master(points), dtype=float)


def _in_frame(matrix: Any, points: Any) -> np.ndarray[Any, Any]:
    """The other way: points of the placing frame as a shape's own frame has them."""
    return np.asarray((matrix or gGeoIdentity)._xrd.inverse().to_master(points), dtype=float)


def _on_the_axis(points: np.ndarray[Any, Any], absolute: bool = False) -> np.ndarray[Any, Any]:
    """Which drawn points ROOT asks about at all.

    A tube, a cone or a polycone has every point of its axis in the same place, and a ray along
    that axis meets the surface they sit on at a tangent, so an answer there is the tessellation's
    rather than the shape's. ROOT tests them with ``TMath::Abs`` in the pass that looks for a
    daughter leaving its mother and without it in the three other passes, which also drops every
    point whose x and y are both below the tolerance; both tests are reproduced so the check
    answers what ROOT answers."""
    first, second = points[:, 0], points[:, 1]
    if absolute:
        return ~((np.abs(first) < TOLERANCE) & (np.abs(second) < TOLERANCE))
    return ~((first < TOLERANCE) & (second < TOLERANCE))


def _measured(placed: tuple[Any, Any, Any], other: tuple[Any, Any, Any], npoints: int,
              absolute: bool = False) -> Any:  # fmt: skip
    """One placed shape's sampled points, as the other shape sees them.

    Each of ``placed`` is a volume, its shape and the matrix that puts it where it is. Answers
    the points in the frame they are placed in - what an overlap record keeps, so that the region
    can be drawn - whether ``other`` holds each of them, and how far each is from ``other``'s
    surface, inside or out."""
    points = placed[1]._sampled(npoints)
    world = _to_world(placed[2], points[_on_the_axis(points, absolute)])
    local = _in_frame(other[2], world)
    surface = other[1]._surface()
    return world, _inside(surface, local), _depth(surface, local)


def _kept(deepest: float, where: list[Any], found: Any, world: Any, far: Any) -> Any:
    """The deepest find so far, and the places the points that made it sit."""
    if found.any():
        deepest = max(deepest, float(far[found].max()))
        where.append(world[found])
    return deepest, where


def _answer(deepest: float, where: list[Any]) -> Any:
    """What a candidate found: how far into the other shape it reaches, and where - ``None``
    when it reaches nowhere."""
    return None if not where else (deepest, np.concatenate(where)[:RECORDED])


def _meshed(placed: tuple[Any, Any, Any]) -> bool:
    """Whether a shape has a surface to sample at all.

    ROOT sizes the buffer it samples a shape into from ``GetMeshNumbers``, which a composite
    answers with none - it is a tree of shapes rather than a surface of its own - so a candidate
    with a composite on either side is dropped unasked. A tessellated shape and an assembly are
    skipped outright. A daughter of a composite mother is therefore never checked, and ROOT's
    own run of the GDML test that expects no extrusion finds its none that way."""
    volume, shape = placed[0], placed[1]
    if volume is not None and volume.IsAssembly():
        return False
    return not isinstance(shape, (TGeoCompositeShape, TGeoTessellated))


def _shared(first: tuple[Any, Any, Any], second: tuple[Any, Any, Any], ovlp: float,
            npoints: int) -> Any:  # fmt: skip
    """How far two sisters put their own surfaces inside one another, and where.

    ROOT samples both ways round, since either shape can be the one whose points happen to land
    in the other: a small box straddling a large one's wall is caught by the box's points or by
    the wall's, and not always by both."""
    deepest, where = 0.0, []  # type: tuple[float, list[np.ndarray[Any, Any]]]
    for placed, other in ((first, second), (second, first)):
        world, held, far = _measured(placed, other, npoints)
        deepest, where = _kept(deepest, where, held & (far >= ovlp), world, far)
    return _answer(deepest, where)


def _reaching_out(mother: tuple[Any, Any, Any], daughter: tuple[Any, Any, Any],
                  ovlp: float, npoints: int) -> Any:  # fmt: skip
    """How far a daughter leaves its mother, and where.

    ROOT asks it both ways round. Of the daughter's own points, the ones beyond the mother's
    surface by more than the tolerance are places it has come out, and the distance beyond is how
    far it reaches. Of the mother's own points, the ones the daughter holds are places the
    daughter has come out into: a daughter wholly outside has no mother point within it, and one
    wholly inside has none beyond, so the two passes between them catch every way a solid can
    extrude. The mother's side is weighed by how near that point already is to the mother's own
    surface, which every point of that surface is by construction."""
    world, held, far = _measured(daughter, mother, npoints, True)
    deepest, where = _kept(0.0, [], ~held & (far >= ovlp), world, far)
    world, held, far = _measured(mother, daughter, npoints)
    deepest, where = _kept(deepest, where, held & (far >= ovlp), world, far)
    return _answer(deepest, where)


def _meet(first: Any, second: Any) -> bool:
    """Whether the boxes drawn about two placed shapes have any space in common."""
    (low, high), (below, above) = first, second
    return bool((low <= above).all() and (below <= high).all())


class TGeoOverlap(TNamed):
    """``TGeoOverlap``: two volumes that share space, or a daughter that leaves its mother.

    ROOT names one ``""`` until the check has finished, when it renames it ``ov00000`` upwards,
    and keeps what was found in the title - so a printed list reads as sentences, which is the
    whole of what the record is for. The points it sampled are kept as a marker, which is what
    ROOT draws the region with; ROOT makes that marker in its constructor, and it is made here
    when it is first asked for, since drawing an overlap is the only thing that needs it."""

    def __init__(self, name: str = "", vol1: Any = None, vol2: Any = None, matrix1: Any = None,
                 matrix2: Any = None, isovlp: bool = True, ovlp: float = 0.01) -> None:  # fmt: skip
        super().__init__("", str(name))
        self._overlap = float(ovlp)
        self._volumes = (vol1, vol2)
        self._matrices = (_copied(matrix1), _copied(matrix2))
        self._is_overlap = bool(isovlp)
        self._marker: Any = None

    def GetPolyMarker(self) -> Any:
        """``GetPolyMarker``: the sampled places, as ROOT keeps them for drawing."""
        if self._marker is None:
            from ..graphics.views3d import TPolyMarker3D

            self._marker = TPolyMarker3D()
            self._marker.SetMarkerColor(2)
            self._marker.SetMarkerStyle(6)
        return self._marker

    def SetNextPoint(self, x: float, y: float, z: float) -> None:
        """``SetNextPoint``: one more place where the two were found to share space."""
        self.GetPolyMarker().SetNextPoint(x, y, z)

    def GetFirstVolume(self) -> Any:
        """``GetFirstVolume``: the mother in an extrusion, the first of two sisters."""
        return self._volumes[0]

    def GetSecondVolume(self) -> Any:
        """``GetSecondVolume``: the daughter in an extrusion, the second of two sisters."""
        return self._volumes[1]

    def GetFirstMatrix(self) -> Any:
        """``GetFirstMatrix``: where the first volume sits. ROOT keeps a copy of the placement,
        so moving the volume afterwards leaves the record where it was found."""
        return self._matrices[0]

    def GetSecondMatrix(self) -> Any:
        """``GetSecondMatrix``: where the second volume sits."""
        return self._matrices[1]

    def SetFirstVolume(self, volume: Any) -> None:
        self._volumes = (volume, self._volumes[1])

    def SetSecondVolume(self, volume: Any) -> None:
        self._volumes = (self._volumes[0], volume)

    def SetFirstMatrix(self, matrix: Any) -> None:
        self._matrices = (_copied(matrix), self._matrices[1])

    def SetSecondMatrix(self, matrix: Any) -> None:
        self._matrices = (self._matrices[0], _copied(matrix))

    def GetOverlap(self) -> float:
        """``GetOverlap``: how far the two were found to be into one another."""
        return self._overlap

    def SetOverlap(self, ovlp: float) -> None:
        self._overlap = float(ovlp)

    def IsOverlap(self) -> bool:
        """``IsOverlap``: two volumes sharing space, rather than a daughter leaving its mother."""
        return self._is_overlap

    def IsExtrusion(self) -> bool:
        """``IsExtrusion``: a daughter reaching out of the volume it was placed in."""
        return not self._is_overlap

    def SetIsOverlap(self, flag: bool = True) -> None:
        self._is_overlap = bool(flag)

    def SetIsExtrusion(self, flag: bool = True) -> None:
        self._is_overlap = not flag

    def Compare(self, other: Any) -> int:
        """``Compare``: ROOT's own order - an extrusion before an overlap, and within each the
        farther-reaching first, so that the worst of a geometry is what a list starts with."""
        if self.IsExtrusion():
            if not other.IsExtrusion():
                return -1
        elif other.IsExtrusion():
            return 1
        return 1 if self._overlap <= other.GetOverlap() else -1

    def PrintInfo(self) -> None:
        """``PrintInfo``: one line, as ROOT's checker prints each of them."""
        print(f" = Overlap {self.GetName()}: {self.GetTitle()} ovlp={self._overlap:g}")


def _copied(matrix: Any) -> Any:
    """A placement as a matrix of its own, which is what an overlap record keeps."""
    return TGeoHMatrix() if matrix is None else TGeoHMatrix(matrix)


def _every_volume(volume: Any) -> Iterator[Any]:
    """Each volume of a tree once, from the top down - ROOT walks the nodes the same way and
    marks a volume it has already asked about, so a shape placed in two places is sampled once."""
    seen: set[int] = set()
    waiting = [volume]
    while waiting:
        here = waiting.pop()
        if here is None or id(here) in seen:
            continue
        seen.add(id(here))
        yield here
        waiting.extend(here.GetNode(at).GetVolume() for at in range(here.GetNdaughters()))


def _extrusions(volume: Any, mother: Any, daughters: list[Any], ovlp: float,
                npoints: int) -> list[Any]:  # fmt: skip
    """Each daughter asked whether it fits inside the volume it was placed in, which is the only
    question a mother and its daughter can be asked: nothing else of one is inside the other."""
    found = []
    for node in daughters:
        found.append(_Candidate(f"{volume.GetName()} extruded by: "
                                f"{volume.GetName()}/{node.GetName()}",
                                (volume, mother, gGeoIdentity),
                                (node.GetVolume(), node.GetVolume().GetShape(), node.GetMatrix()),
                                False, ovlp, npoints))  # fmt: skip
    return found


def _sisters(volume: Any, daughters: list[Any], ovlp: float, npoints: int) -> list[Any]:
    """Each pair of sisters, once their turned boxes meet: a pair whose boxes miss cannot
    overlap, and sampling one would cost more than it could find."""
    found = []
    for first, second in combinations(daughters, 2):
        boxes = [_turned_box(one.GetVolume().GetShape(), one.GetMatrix())
                 for one in (first, second)]  # fmt: skip
        if not _meet(*boxes):
            continue
        found.append(_Candidate(
            f"{volume.GetName()}/{first.GetName()} overlapping "
            f"{volume.GetName()}/{second.GetName()}",
            (first.GetVolume(), first.GetVolume().GetShape(), first.GetMatrix()),
            (second.GetVolume(), second.GetVolume().GetShape(), second.GetMatrix()),
            True, ovlp, npoints))  # fmt: skip
    return found


def _pairs(volume: Any, ovlp: float, npoints: int) -> list[Any]:
    """Every pair of shapes in one volume worth sampling: each daughter against the volume it
    sits in, which can only be an extrusion, and each daughter against each of its sisters."""
    mother = volume.GetShape()
    if mother is None:
        return []
    daughters = [volume.GetNode(at) for at in range(volume.GetNdaughters())]
    daughters = [node for node in daughters if node.GetVolume().GetShape() is not None]
    return [*_extrusions(volume, mother, daughters, ovlp, npoints),
            *_sisters(volume, daughters, ovlp, npoints)]  # fmt: skip


class _Candidate:
    """One pair of placed shapes to sample, and whether the second should fit in the first."""

    __slots__ = ("first", "is_overlap", "name", "npoints", "ovlp", "second")

    def __init__(self, name: str, first: tuple[Any, Any, Any], second: tuple[Any, Any, Any],
                 is_overlap: bool, ovlp: float, npoints: int) -> None:  # fmt: skip
        self.name = name
        self.first = first
        self.second = second
        self.is_overlap = is_overlap
        self.ovlp = ovlp
        self.npoints = npoints

    def found(self) -> Any:
        """The overlap it makes, or ``None`` when the two do not share space."""
        if not (_meshed(self.first) and _meshed(self.second)):
            return None
        ask = _shared if self.is_overlap else _reaching_out
        shared = ask(self.first, self.second, self.ovlp, self.npoints)
        if shared is None:
            return None
        deepest, where = shared
        overlap = TGeoOverlap(self.name, self.first[0], self.second[0], self.first[2],
                              self.second[2], self.is_overlap, deepest)  # fmt: skip
        for x, y, z in where:
            overlap.SetNextPoint(float(x), float(y), float(z))
        return overlap


class TGeoChecker(TObject):
    """``TGeoChecker``: the sampling check, over the geometry that asked for it."""

    def __init__(self, manager: Any) -> None:
        super().__init__()
        self._manager = manager
        self._nmesh_points = 1000

    def GetNmeshPoints(self) -> int:
        """``GetNmeshPoints``: how many points of a shape ROOT samples the surface at."""
        return self._nmesh_points

    def SetNmeshPoints(self, npoints: int) -> None:
        self._nmesh_points = int(npoints)

    def CheckOverlaps(self, node: Any, ovlp: float = 0.1, option: str = "") -> None:
        """``CheckOverlaps``: every daughter of every volume below ``node``, against its mother
        and against its sisters.

        ROOT collects the points of every shape in a pass of its own and then checks them; they
        are sampled here as each pair is asked about, because a shape's surface is drawn once and
        kept. The list of what was found is left in the geometry, as ROOT leaves it."""
        if "s" in str(option).lower():
            message(
                "Info",
                "TGeoNode::CheckOverlaps",
                "Option 's' deprecated. Use CheckOverlapsBySampling() instead.",
            )
            return
        volume = node.GetVolume()
        self._manager.ClearOverlaps()
        self._manager.SetCheckingOverlaps(True)
        message(
            "Info",
            "TGeoNode::CheckOverlaps",
            f"Checking overlaps for {volume.GetName()} and daughters within {ovlp:g}",
        )
        started = time.perf_counter()
        candidates = self._candidates(volume, float(ovlp))
        message(
            "Info",
            "TGeoNode::CheckOverlaps",
            f"--- found {len(candidates)} candidates in {time.perf_counter() - started:g}",
        )
        nthreads = max(1, int(GetThreadPoolSize()))
        if IsImplicitMTEnabled():
            checking = f"--- checking candidates with {nthreads} threads..."
        else:
            checking = (f"--- checking candidates with {nthreads} threads "
                        f"(use ROOT::EnableImplicitMT(N) to change)...")  # fmt: skip
        message("Info", "TGeoNode::CheckOverlaps", checking)
        if nthreads > 1:
            self._manager.SetMaxThreads(nthreads)
        self._manager.GetCurrentNavigator()
        started = time.perf_counter()
        for candidate in candidates:
            overlap = candidate.found()
            if overlap is not None:
                self._manager.AddOverlap(overlap)
        self._manager.SetCheckingOverlaps(False)
        self._manager.SortOverlaps()
        overlaps = list(self._manager.GetListOfOverlaps())
        for at, overlap in enumerate(overlaps):
            overlap.SetName(f"ov{at:05d}")
        message("Info", "TGeoNode::CheckOverlaps",
                f"Number of illegal overlaps/extrusions : {len(overlaps)} found in "
                f"{time.perf_counter() - started:g} [sec]")  # fmt: skip

    def PrintOverlaps(self) -> None:
        """``PrintOverlaps``: every overlap the last check found, one to a line."""
        for overlap in self._manager.GetListOfOverlaps():
            overlap.PrintInfo()

    def _candidates(self, volume: Any, ovlp: float) -> list[Any]:
        """Every pair worth sampling below one volume, each volume of the tree asked once."""
        found: list[Any] = []
        for below in _every_volume(volume):
            found.extend(_pairs(below, ovlp, self._nmesh_points))
        return found
