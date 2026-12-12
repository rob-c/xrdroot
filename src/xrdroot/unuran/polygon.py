"""The ratio of uniforms in a polygon round its region: ``arou``.

A point ``(v, u)`` spread evenly over the region ``0 < u <= sqrt(f(v/u))`` has a ratio ``v/u``
that is distributed as ``f``. Where ``-1/sqrt(f)`` is concave the region is convex, so triangles
from the origin to points of its edge lie inside it, and the edge's tangents bound it outside.
One uniform number picks the triangle and then the place in it.
"""

from __future__ import annotations

import itertools
import math
from typing import NamedTuple

from .setup import LEAST, Density, SetupError, Uniform, derivative_of, picked, starts, summed

__all__ = ["Polygon"]

#: A point, or a direction, of the plane the region is in.
Point = tuple[float, float]

#: How far on the wrong side of a chord a tangent at its end may be, as a part of its length:
#: the rounding of a density's numerical slope, and not a region that is not convex.
SLACK = 1e-5


class _Edge(NamedTuple):
    """A point of the region's edge, and the direction the edge has there."""

    x: float
    point: Point
    along: Point


class _Segment(NamedTuple):
    """The edge between two of its points: they, and where the tangents at them meet."""

    left: _Edge
    tip: Point
    right: _Edge
    inside: float
    outside: float


def _cross(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _less(a: Point, b: Point) -> Point:
    return a[0] - b[0], a[1] - b[1]


class Polygon:
    """``arou``: a generator for a density whose region of ratios is convex."""

    def __init__(
        self, density: Density, uniform: Uniform, *, domain: tuple[float, float],
        center: float = 0.0, slope: Density | None = None, ratio: float = 0.99, most: int = 100,
    ) -> None:  # fmt: skip
        self._density, self._uniform = density, uniform
        self._slope = slope or derivative_of(density)
        edges = [edge for x in starts(domain, center) if (edge := self._edge(x)) is not None]
        if not edges:
            raise SetupError("the density is zero wherever the set-up looked for it")
        self._fitted([_corner(domain[0], 1.0), *edges, _corner(domain[1], -1.0)], ratio, most)

    def _fitted(self, edges: list[_Edge], ratio: float, most: int) -> None:
        """Add points of the edge where the polygon is furthest outside, until it is close."""
        self._built(edges)
        while self.squeeze < ratio * self.area and len(self._segments) < most:
            more = self._with_more(edges)
            if len(more) == len(edges):  # nothing of the density is where it loses most
                break
            edges = more
            self._built(edges)
        if math.isinf(self.area):
            raise SetupError("the density's region of ratios has no finite polygon round it")

    def _edge(self, x: float) -> _Edge | None:
        """The region's edge where the ratio is ``x``, or none where the density is zero."""
        f = self._density(x)
        if not LEAST < f < math.inf:
            return None
        root = math.sqrt(f)
        turn = 0.5 * self._slope(x) / root
        return _Edge(x, (x * root, root), (root + x * turn, turn))

    def _with_more(self, edges: list[_Edge]) -> list[_Edge]:
        """A point more in every segment that loses more than the mean between its triangles."""
        mean = (self.area - self.squeeze) / len(self._segments)
        more = [self._edge(math.tan(0.5 * (math.atan(one.left.x) + math.atan(one.right.x))))
                for one in self._segments if one.outside >= mean]  # fmt: skip
        return sorted([*edges, *(edge for edge in more if edge is not None)])

    def _built(self, edges: list[_Edge]) -> None:
        self._segments = [_segment(a, b) for a, b in itertools.pairwise(edges)]
        self._sums = summed([one.inside + one.outside for one in self._segments])
        self.area = self._sums[-1]
        self.squeeze = sum(one.inside for one in self._segments)

    def __call__(self) -> float:
        """A number: the ratio of a point of the polygon, kept if it is of the region too."""
        while True:
            part, into = picked(self._sums, self._uniform() * self.area)
            one = self._segments[part]
            if into < one.inside:  # any point on a ray from the origin has the one ratio
                across = into / one.inside
                return _ratio((0.0, 0.0), one.left.point, one.right.point, across, 0.0)[0]
            down = math.sqrt((into - one.inside) / one.outside)
            along = self._uniform() * down
            x, u = _ratio(one.tip, one.left.point, one.right.point, along, 1.0 - down)
            if u * u <= self._density(x):
                return x

    @property
    def segments(self) -> int:
        """How many segments the region's edge is in."""
        return len(self._segments)


def _corner(end: float, way: float) -> _Edge:
    """The origin, where the region's edge begins and ends: along the ray whose ratio is the
    domain's ``end``, out from the origin or back to it. An end at infinity is a level ray."""
    return _Edge(end, (0.0, 0.0), (-1.0, 0.0) if math.isinf(end) else (end * way, way))


def _segment(left: _Edge, right: _Edge) -> _Segment:
    """Two points of the edge with the point their tangents meet in, and the triangles' areas.

    The edge is followed clockwise, so each tangent is on its own side of the chord. Where the
    two do not meet beyond the chord, the triangle has no tip yet, and is the first to be parted.
    """
    chord = _less(right.point, left.point)
    inside = 0.5 * abs(_cross(left.point, right.point))
    rise = _cross(chord, left.along) / math.hypot(*left.along)
    fall = -_cross(chord, right.along) / math.hypot(*right.along)
    slack = SLACK * math.hypot(*chord)
    if min(rise, fall) < -slack:
        raise SetupError("the density's region of ratios is not convex")
    opposed = _dot(left.along, right.along) < -0.5 * math.hypot(*left.along) * math.hypot(
        *right.along)  # fmt: skip
    if min(rise, fall) <= slack and not opposed:  # the edge is straight here
        return _Segment(left, left.point, right, inside, 0.0)
    turn = _cross(left.along, right.along)
    if turn >= 0.0:
        return _Segment(left, left.point, right, inside, math.inf)
    far = _cross(chord, right.along) / turn
    step = far * left.along[0], far * left.along[1]
    tip = left.point[0] + step[0], left.point[1] + step[1]
    return _Segment(left, tip, right, inside, 0.5 * _cross(chord, step))


def _dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _ratio(tip: Point, left: Point, right: Point, along: float, rest: float) -> tuple[float, float]:
    """The ratio at a place in a triangle - ``along`` its base and ``rest`` towards its tip -
    and the place's height."""
    v, u = ((1.0 - along - rest) * a + along * b + rest * c
            for a, b, c in zip(left, right, tip, strict=True))  # fmt: skip
    return v / u, u
