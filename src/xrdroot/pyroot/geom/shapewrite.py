"""Each ``TGeo`` solid as a file keeps it: ROOT's members, for the writer.

Every solid derives from its bounding box, and most from another solid besides: a
``TGeoTubeSeg`` is a ``TGeoTube`` with two angles, an elliptic ``TGeoEltu`` one whose radii
are its two axes. A file keeps what the constructors leave, which is more than they were
given: sines and cosines of a segment's ends, the corners of a trapezoid, the two numbers of a
paraboloid - and a word of bits that say which solids it is.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from itertools import combinations
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...writer import Record
from ..core.objects import TNamed
from ..core.records import tobject_members

__all__ = ["SHAPES", "named", "shape_bits", "shape_id"]

Members = dict[str, Any]
#: What makes the record of another object, or finds the one made already.
Teller = Callable[[Any], "Record | None"]

#: ``EShapeType``'s bits, by each class that sets one; a solid has those of its bases too.
BITS = {
    "TGeoBBox": 1 << 10, "TGeoPara": 1 << 11, "TGeoSphere": 1 << 12, "TGeoTube": 1 << 13,
    "TGeoTubeSeg": 1 << 14, "TGeoCone": 1 << 15, "TGeoConeSeg": 1 << 16, "TGeoPcon": 1 << 17,
    "TGeoPgon": 1 << 18, "TGeoArb8": 1 << 19, "TGeoEltu": 1 << 20, "TGeoCtub": 1 << 22,
    "TGeoTrd1": 1 << 23, "TGeoTrd2": 1 << 24, "TGeoCompositeShape": 1 << 25, "TGeoXtru": 1 << 27,
    "TGeoParaboloid": 1 << 28, "TGeoHype": 1 << 30, "TGeoTorus": 1 << 9,
}  # fmt: skip
#: ``kGeoClosedShape``, which a solid of sections or corners sets once its box is known.
CLOSED = 1 << 26
#: ``kGeoRSeg``, ``kGeoPhiSeg`` and ``kGeoThetaSeg``: what there is less of than a whole ball.
HOLLOW, SLICED, CAPPED = 1 << 1, 1 << 2, 1 << 3
#: The steps a ball is drawn in round its axis, however many the geometry says.
ROUND = 20
#: What each solid derives from after its box, the furthest first.
BASES: dict[str, tuple[str, ...]] = {
    "TGeoTubeSeg": ("TGeoTube",), "TGeoCtub": ("TGeoTube", "TGeoTubeSeg"),
    "TGeoEltu": ("TGeoTube",), "TGeoHype": ("TGeoTube",), "TGeoConeSeg": ("TGeoCone",),
    "TGeoPgon": ("TGeoPcon",), "TGeoTrap": ("TGeoArb8",), "TGeoGtra": ("TGeoArb8",),
}  # fmt: skip
#: Two sides of a facet with less than this between them, squared, are in line.
NO_AREA = 1e-20
#: The room a geometry's list of shapes starts with; it doubles as it fills.
ROOM = 256


def named(obj: Any, bits: int = 0) -> Members:
    """The ``TNamed`` an object is, its bits with it and any more that ``bits`` says."""
    held = tobject_members(obj)
    held["fBits"] |= bits
    return {**held, "fName": obj.GetName(), "fTitle": obj.GetTitle()}


def shape_id(index: int) -> int:
    """A shape's number: the room in the list it was about to become entry ``index`` of."""
    room = ROOM
    while room < index:
        room *= 2
    return room


def shape_bits(obj: Any) -> int:
    """The solids ``obj`` is, and what of a ball is missing from it."""
    kind = obj.ClassName()
    bits = BITS["TGeoBBox"]
    for one in (*BASES.get(kind, ()), kind):
        bits |= BITS.get(one, 0)
    if bits & (BITS["TGeoPcon"] | BITS["TGeoArb8"]):
        bits |= CLOSED
    return bits | _missing(obj) if kind == "TGeoSphere" else bits


def _missing(ball: Any) -> int:
    rmin, _, above, below, start, end = ball._values
    return (HOLLOW if rmin > 0 else 0) | (CAPPED if below - above < 180.0 else 0) | (
        SLICED if abs(abs(end - start) - 360.0) > 1e-10 else 0)  # fmt: skip


def _box(obj: Any, tell: Any) -> Members:
    """The ``TGeoBBox`` under every solid: its name, what it is, and how far it reaches."""
    half, origin = obj._box()
    shape = {"TNamed": {**named(obj), "fName": TNamed.GetName(obj)},
             "fShapeId": tell.shape_id(obj), "fShapeBits": shape_bits(obj)}  # fmt: skip
    return {"TGeoShape": shape, "fDX": float(half[0]), "fDY": float(half[1]),
            "fDZ": float(half[2]), "fOrigin": np.array(origin, dtype=float)}  # fmt: skip


def _plain(*names: str) -> Callable[[Any, Any], Members]:
    """A solid that keeps just the constructor's numbers, as ``names`` in their order."""

    def members(obj: Any, tell: Any) -> Members:
        return {"TGeoBBox": _box(obj, tell), **dict(zip(names, obj._values, strict=True))}

    return members


def _tube(obj: Any, tell: Any, rmin: float, rmax: float, dz: float) -> Members:
    return {"TGeoBBox": _box(obj, tell), "fRmin": rmin, "fRmax": rmax, "fDz": dz}


def _ends(phi1: float, phi2: float) -> Members:
    """A segment's two angles, with the sines and cosines of them, of the middle, and the
    cosine of half the way between."""
    low, high = math.radians(phi1), math.radians(phi2)
    middle, half = 0.5 * (low + high), 0.5 * (high - low)
    return {"fPhi1": phi1, "fPhi2": phi2, "fS1": math.sin(low), "fC1": math.cos(low),
            "fS2": math.sin(high), "fC2": math.cos(high), "fSm": math.sin(middle),
            "fCm": math.cos(middle), "fCdfi": math.cos(half)}  # fmt: skip


def _turned(phi1: float, phi2: float) -> tuple[float, float]:
    """A segment's angles as its constructor leaves them: from nought up, the end after the
    start."""
    start = phi1 + 360.0 if phi1 < 0 else phi1
    end = phi2
    while end <= start:
        end += 360.0
    return start, end


def _segment(obj: Any, tell: Any) -> Members:
    rmin, rmax, dz, phi1, phi2 = obj._values[:5]
    return {"TGeoTube": _tube(obj, tell, rmin, rmax, dz), **_ends(*_turned(phi1, phi2))}


def _cut(obj: Any, tell: Any) -> Members:
    return {"TGeoTubeSeg": _segment(obj, tell), "fNlow": np.array(obj._values[5:8]),
            "fNhigh": np.array(obj._values[8:11])}  # fmt: skip


def _hype(obj: Any, tell: Any) -> Members:
    rmin, inner, rmax, outer, dz = obj._values
    tin, tout = math.tan(math.radians(inner)), math.tan(math.radians(outer))
    return {"TGeoTube": _tube(obj, tell, rmin, rmax, dz), "fStIn": inner, "fStOut": outer,
            "fTin": tin, "fTout": tout, "fTinsq": tin * tin, "fToutsq": tout * tout}  # fmt: skip


#: A cone's numbers, in the order its constructor is given them.
CONE = ("fDz", "fRmin1", "fRmax1", "fRmin2", "fRmax2")


def _cone_segment(obj: Any, tell: Any) -> Members:
    cone = {"TGeoBBox": _box(obj, tell), **dict(zip(CONE, obj._values, strict=False))}
    return {"TGeoCone": cone, **_ends(*_turned(*obj._values[5:]))}


def _sphere(obj: Any, tell: Any) -> Members:
    rmin, rmax, above, below, *phi = obj._values
    phi1, phi2 = _turned(*phi)
    rings = int(ROUND * (below - above) / (phi2 - phi1)) + 1
    return {"TGeoBBox": _box(obj, tell), "fNz": max(rings, 2), "fNseg": ROUND, "fRmin": rmin,
            "fRmax": rmax, "fTheta1": above, "fTheta2": below, "fPhi1": phi1,
            "fPhi2": phi2}  # fmt: skip


def _para(obj: Any, tell: Any) -> Members:
    names = ("fX", "fY", "fZ", "fAlpha", "fTheta", "fPhi")
    alpha, theta, phi = (math.radians(angle) for angle in obj._values[3:])
    lean = math.tan(theta)
    return {"TGeoBBox": _box(obj, tell), **dict(zip(names, obj._values, strict=True)),
            "fTxy": math.tan(alpha), "fTxz": lean * math.cos(phi),
            "fTyz": lean * math.sin(phi)}  # fmt: skip


def _paraboloid(obj: Any, tell: Any) -> Members:
    rlo, rhi, dz = obj._values
    inverse = 1.0 / (rhi * rhi - rlo * rlo)
    return {"TGeoBBox": _box(obj, tell), "fRlo": rlo, "fRhi": rhi, "fDz": dz,
            "fA": 2.0 * dz * inverse, "fB": -dz * (rlo * rlo + rhi * rhi) * inverse}  # fmt: skip


def _corners(obj: Any, tell: Any) -> Members:
    """The eight corners a solid between two planes has, four on each."""
    return {"TGeoBBox": _box(obj, tell), "fDz": obj._values[0],
            "fXY": obj._mesh(0).points[:8, :2].reshape(16)}  # fmt: skip


#: A trapezoid's numbers after its half length, in the order its constructor is given them.
FACES = ("fTheta", "fPhi", "fH1", "fBl1", "fTl1", "fAlpha1", "fH2", "fBl2", "fTl2", "fAlpha2")


def _trap(obj: Any, tell: Any) -> Members:
    return {"TGeoArb8": _corners(obj, tell), **dict(zip(FACES, obj._values[1:], strict=True))}


def _twisted(obj: Any, tell: Any) -> Members:
    _, theta, phi, twist, *faces = obj._values
    trap = {"TGeoArb8": _corners(obj, tell),
            **dict(zip(FACES, (theta, phi, *faces), strict=True))}  # fmt: skip
    return {"TGeoTrap": trap, "fTwistAngle": twist}


def _polycone(obj: Any, tell: Any) -> Members:
    z, rmin, rmax = np.array(obj._sections, dtype=float).T
    start, turn = obj._values[:2]
    return {"TGeoBBox": _box(obj, tell), "fNz": len(z), "fPhi1": start % 360.0, "fDphi": turn,
            "fRmin": rmin, "fRmax": rmax, "fZ": z}  # fmt: skip


def _polygon(obj: Any, tell: Any) -> Members:
    return {"TGeoPcon": _polycone(obj, tell), "fNedges": int(obj._values[2])}


def _extruded(obj: Any, tell: Any) -> Members:
    x, y = np.array(obj._polygon, dtype=float).T
    z, x0, y0, scale = np.array(obj._sections, dtype=float).T
    return {"TGeoBBox": _box(obj, tell), "fNvert": len(x), "fNz": len(z), "fZcurrent": 0.0,
            "fX": x, "fY": y, "fZ": z, "fScale": scale, "fX0": x0, "fY0": y0}  # fmt: skip


def _joined(obj: Any, tell: Any) -> Members:
    """A composite, titled with the expression it was made by, and the node that joins it."""
    node = obj.GetBoolNode()
    if node is None:
        raise UnsupportedFeatureError(
            f"the composite shape {obj.GetName()!r} joins no two shapes, so there is no "
            f"TGeoBoolNode of it for a ROOT file to hold; make it of an expression with a +, "
            f"a - or a * in it, or use the one shape it names instead"
        )
    return {"TGeoBBox": _box(obj, tell), "fNode": tell(node)}


def _faceted(obj: Any, tell: Any) -> Members:
    """The facets by the corners each has, with the way each looks."""
    points = np.array(obj._vertices, dtype=float).reshape(-1, 3)
    normals = [_facing(points[list(facet)]) for facet in obj._facets]
    return {"TGeoBBox": _box(obj, tell), "fNfacets": len(obj._facets), "fNvert": len(points),
            "fNseg": sum(len(facet) for facet in obj._facets), "fClosedBody": obj.IsClosedBody(),
            "fVertices": points, "fFacets": obj._facets, "fOutwardNormals": normals}  # fmt: skip


def _facing(corners: Any) -> Any:
    """The unit vector at right angles to a facet of these corners, from the first two of its
    sides that are not in line; nothing of one with no such sides."""
    sides = np.roll(corners, -1, axis=0) - corners
    for one, other in combinations(sides, 2):
        across = np.cross(one, other)
        if float(across @ across) > NO_AREA:
            return across / np.linalg.norm(across)
    return np.zeros(3)


def _assembled(obj: Any, tell: Any) -> Members:
    """What an assembly's daughters take up; it is in no list, so it has no number."""
    return {"TGeoBBox": _box(obj, tell), "fVolume": tell(obj._volume), "fBBoxOK": True}



#: How each class is made into members, by the name ROOT gives it.
SHAPES: dict[str, Callable[[Any, Any], Members]] = {
    "TGeoBBox": _box,
    "TGeoPara": _para,
    "TGeoTrd1": _plain("fDx1", "fDx2", "fDy", "fDz"),
    "TGeoTrd2": _plain("fDx1", "fDx2", "fDy1", "fDy2", "fDz"),
    "TGeoArb8": _corners,
    "TGeoTrap": _trap,
    "TGeoGtra": _twisted,
    "TGeoTube": lambda obj, tell: _tube(obj, tell, *obj._values),
    "TGeoTubeSeg": _segment,
    "TGeoCtub": _cut,
    "TGeoEltu": lambda obj, tell: {"TGeoTube": _tube(obj, tell, *obj._values)},
    "TGeoHype": _hype,
    "TGeoCone": _plain(*CONE),
    "TGeoConeSeg": _cone_segment,
    "TGeoSphere": _sphere,
    "TGeoTorus": _plain("fR", "fRmin", "fRmax", "fPhi1", "fDphi"),
    "TGeoParaboloid": _paraboloid,
    "TGeoPcon": _polycone,
    "TGeoPgon": _polygon,
    "TGeoXtru": _extruded,
    "TGeoTessellated": _faceted,
    "TGeoCompositeShape": _joined,
    "TGeoShapeAssembly": _assembled,
}
