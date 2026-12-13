"""The planes faces are in, the lines planes meet along, and where a line meets a face.

It is what cutting one solid with another is made of. Faces often touch exactly - two boxes on
one floor - and then which side of a plane a corner is on is the last bit of a sum, so each sum
is fused where the display's own compiled code fuses it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise
from typing import NamedTuple

from ..cppstd.contraction import fmuladd
from .algebra import Vector, across, along, minus, times

__all__ = ["FAR", "Plane", "hit_along_x", "line_of", "plane_of", "span", "spans_meet"]

#: As good as nothing: a length squared, a sine, a step over the end of an edge.
NOTHING = 1e-10
#: As good as infinitely far.
FAR = 1e50
#: The two coordinates left when the one a plane faces most is dropped.
LEFT = ((1, 2), (0, 2), (0, 1))

#: A line: a place on it and the way it goes.
Line = tuple[Vector, Vector]


class Plane(NamedTuple):
    """The points ``p`` with ``normal . p + offset`` zero; positive is outside."""

    normal: Vector
    offset: float

    def distance(self, point: Vector) -> float:
        return along(self.normal, point) + self.offset

    def turned(self) -> Plane:
        a, b, c = self.normal
        return Plane((-a, -b, -c), -self.offset)


def _unit(a: Vector) -> Vector:
    size = math.sqrt(along(a, a))
    return times(a, 1.0 / size) if size >= NOTHING else (1.0, 0.0, 0.0)


def plane_of(points: Sequence[Vector]) -> Plane:
    """The plane of a face: of its last corner, the first that is not there too, and the first
    after those that is off the line through them."""
    last = points[-1]
    edge = None
    for point in points:
        if edge is None:
            side = minus(point, last)
            if along(side, side) < NOTHING:
                continue
            edge, corner = side, point
        normal = across(edge, minus(point, corner))
        if along(normal, normal) >= NOTHING:
            normal = _unit(normal)
            return Plane(normal, -along(normal, corner))
    return Plane((1.0, 0.0, 0.0), 0.0)


def line_of(one: Plane, other: Plane) -> Line | None:
    """The line two planes meet along; ``None`` where they are parallel."""
    ahead = across(one.normal, other.normal)
    if along(ahead, ahead) < NOTHING:
        return None
    a, b = across(other.normal, ahead), across(ahead, one.normal)
    share = 1.0 / along(one.normal, a)
    x, y, z = (fmuladd(-(p * share), one.offset, (q * share) * -other.offset)
               for p, q in zip(a, b, strict=True))  # fmt: skip
    return (x, y, z), ahead


def _facing(normal: Vector) -> int:
    """The axis a plane faces most; the first of two it faces alike."""
    x, y, z = map(abs, normal)
    if x < y:
        return 2 if y < z else 1
    return 2 if x < z else 0


def span(line: Line, points: Sequence[Vector], plane: Plane) -> tuple[float, float] | None:
    """From where to where along a line it is in a face of its plane, as seen along the axis
    the plane faces most; ``None`` where it misses the face."""
    a, b = LEFT[_facing(plane.normal)]
    start, ahead = line
    found = [at for p, q in pairwise((points[-1], *points))
             if (at := _crossing(start, ahead, p, minus(q, p), a, b)) is not None]  # fmt: skip
    return (min(found), max(found)) if found else None


def _crossing(start: Vector, ahead: Vector, corner: Vector, side: Vector, a: int, b: int
              ) -> float | None:  # fmt: skip
    """How far along a line it crosses a side of a face, in the coordinates ``a`` and ``b``."""
    turn = fmuladd(ahead[a], side[b], -(ahead[b] * side[a]))
    if abs(turn) < NOTHING:
        return None
    up, right = corner[b] - start[b], corner[a] - start[a]
    within = fmuladd(ahead[b], right, -(ahead[a] * up)) / turn
    if not (within > -NOTHING and within + NOTHING < 1.0):
        return None
    return fmuladd(side[b], right, -(up * side[a])) / turn


def spans_meet(one: tuple[float, float], other: tuple[float, float]) -> bool:
    return max(one[0], other[0]) <= min(one[1], other[1])


def hit_along_x(start: Vector, points: Sequence[Vector], plane: Plane) -> float | None:
    """How far from ``start`` along x a face is met; ``None`` where it is not, or is behind."""
    slope = plane.normal[0]
    if abs(slope) < NOTHING:
        return None
    far = (-plane.offset - along(plane.normal, start)) / slope
    if not far > 0.0:
        return None
    return far if _seen(start, (far + start[0], start[1], start[2]), points, plane) else None


def _seen(eye: Vector, point: Vector, points: Sequence[Vector], plane: Plane) -> bool:
    """Is the point in the face, as seen from ``eye``: on the inner side of every plane through
    the eye and a side?"""
    outside = plane.distance(eye) >= 0.0
    for p, q in pairwise((points[-1], *points)):
        normal = _unit(across(minus(p, eye), minus(q, p)))
        if (along(normal, point) - along(normal, eye) <= 0.0) != outside:
            return False
    return True
