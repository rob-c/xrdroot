"""``TBuffer3D``: a geometry's solid as points, segments and polygons, in ROOT's order.

The solids ROOT's event display is mostly given - boxes and what has eight corners, tubes, cones,
balls and polycones, whole or in part - are made as ROOT makes them, point for point. Any other is
the surface xrdroot draws it by, whose corners are in another order.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ...eve import meshes as engine
from ...eve.algebra import single
from ...eve.meshes import Mesh

__all__ = ["SEGMENTS", "mesh_of"]

#: The parts a circle is cut in where an element does not say.
SEGMENTS = 20


def _between(first: float, last: float, parts: int) -> list[float]:
    """``parts`` + 1 angles from one to the other, both given in degrees."""
    step = (last - first) / parts
    return [math.radians(first + step * i) for i in range(parts + 1)]


def _singly_between(first: float, last: float, parts: int) -> list[float]:
    """The same angles as ROOT has them for a part of a cone, which alone it works out in single
    precision: enough to tell a point at the whole turn from one just short of it."""
    step = single(single(last - first) / parts)
    return [single(math.radians(single(first + step * i))) for i in range(parts + 1)]


def _corners(shape: Any, parts: int) -> Mesh:
    points = [(float(x), float(y), float(z)) for x, y, z in shape._mesh(parts).points]
    return engine.box(points)


def _tube(shape: Any, parts: int) -> Mesh:
    inner, outer, half = shape._values[:3]
    if inner == 0:
        return engine.solid_tube(outer, half, parts)
    return engine.tube((inner, outer, -half), (inner, outer, half), parts)


def _tube_part(shape: Any, parts: int) -> Mesh:
    inner, outer, half, first, last = shape._values[:5]
    return engine.tube_part((inner, outer, -half), (inner, outer, half),
                            _between(first, last, parts))  # fmt: skip


def _cut_tube(shape: Any, parts: int) -> Mesh:
    """A part of a tube whose ends are cut askew, each by a plane through its middle."""
    made = _tube_part(shape, parts)
    half = shape._values[2]
    low, high = shape._values[5:8], shape._values[8:11]

    def cut(x: float, y: float, z: float) -> tuple[float, float, float]:
        a, b, c = low if z < 0 else high
        return x, y, math.copysign(half, z) - (a * x + b * y) / c

    made.points = [cut(*point) for point in made.points]
    return made


def _cone(shape: Any, parts: int) -> Mesh:
    half, inner, outer, above_inner, above_outer = shape._values[:5]
    ends = (inner, outer, -half), (above_inner, above_outer, half)
    if len(shape._values) == 5:
        return engine.tube(*ends, parts, conical=True)
    angles = _singly_between(shape._values[5], shape._values[6], parts)
    return engine.tube_part(*ends, angles)


def _ball(shape: Any, parts: int) -> Mesh | None:
    """A whole ball, which ROOT cuts in as many parts as the ball itself was told."""
    del parts
    inner, outer, *angles = shape._values
    whole = angles[:2] == [0.0, 180.0] and angles[3] - angles[2] == 360.0
    if not whole:
        return None
    rows = SEGMENTS // 2
    return engine.shell(outer, rows, SEGMENTS,
                        inner=engine.hole(inner, rows, SEGMENTS) if inner else None)  # fmt: skip


def _polycone(shape: Any, parts: int) -> Mesh | None:
    first, turn = shape.GetPhi1(), shape.GetDphi()
    sections = [(inner, outer, z) for z, inner, outer in shape._sections]
    whole = turn == 360.0
    if whole and all(inner == 0 for inner, _, _ in sections):
        return None
    flat = hasattr(shape, "GetNedges")
    if flat:
        parts = int(shape.GetNedges())
        stretch = 1.0 / math.cos(math.radians(turn / parts / 2))
        sections = [(a * stretch, b * stretch, z) for a, b, z in sections]
    return engine.polycone(sections, _between(first, first + turn, parts), whole=whole,
                           flat=flat)  # fmt: skip


#: How each solid's buffer is made; ``None`` where it is one of those that are not.
MADE: dict[str, Callable[[Any, int], Mesh | None]] = {
    **dict.fromkeys(("TGeoBBox", "TGeoTrd1", "TGeoTrd2", "TGeoPara", "TGeoTrap", "TGeoArb8",
                     "TGeoGtra"), _corners),
    "TGeoTube": _tube, "TGeoTubeSeg": _tube_part, "TGeoCtub": _cut_tube,
    "TGeoCone": _cone, "TGeoConeSeg": _cone, "TGeoSphere": _ball, "TGeoPcon": _polycone,
    "TGeoPgon": _polycone,
}  # fmt: skip


def mesh_of(shape: Any, parts: int = SEGMENTS) -> Mesh:
    """The buffer of a geometry's solid, its circles cut in ``parts``."""
    maker = MADE.get(shape.ClassName())
    made = maker(shape, parts) if maker is not None else None
    if made is not None:
        return made
    surface = shape._mesh(parts)
    return engine.from_faces(surface.points, surface.faces)
