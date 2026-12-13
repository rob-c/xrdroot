"""Solids as points, edges and faces, in the order a geometry's painters hold them.

A solid's buffer is its points, the edges between them as pairs of points, and its faces as
lists of edges. What reads one goes round a face from its last edge to its first, and the order
decides the points' numbers and the triangles a page is sent, so the orders here are those of
the geometry the display is of. A solid for which there is none is taken from its faces alone.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .algebra import Vector

__all__ = ["Mesh", "box", "from_faces", "polycone", "prism", "shell", "solid_tube", "tube",
           "tube_part"]  # fmt: skip

Edge = tuple[int, int]
Rows = Iterable[Iterable[int]]


@dataclass
class Mesh:
    """A solid's surface: its points, its edges, and its faces as indices of edges."""

    points: list[Vector]
    edges: list[Edge]
    faces: list[list[int]]

    def rings(self) -> list[list[int]]:
        """The faces as points, gone round from each one's last edge back to its first."""
        return [_around([self.edges[i] for i in reversed(face)]) for face in self.faces]

    def placed(self, matrix: Sequence[Sequence[float]]) -> Mesh:
        """The same solid with its points taken through a 4 by 4 placement."""
        (a, b, c, d), (e, f, g, h), (i, j, k, m) = (tuple(map(float, r)) for r in matrix[:3])
        points = [(a * x + b * y + c * z + d, e * x + f * y + g * z + h,
                   i * x + j * y + k * z + m) for x, y, z in self.points]  # fmt: skip
        return Mesh(points, self.edges, self.faces)


def _around(edges: list[Edge]) -> list[int]:
    """The points a chain of edges goes through, the last edge's end being the first point."""
    (a, b), following = edges[0], edges[1]
    ring = [b, a] if a in following else [a, b]
    for x, y in edges[1:-1]:
        ring.append(y if x == ring[-1] else x)
    return ring


def _made(points: Iterable[Vector], edges: Iterable[Edge], *faces: Rows) -> Mesh:
    return Mesh(list(points), list(edges), [list(face) for group in faces for face in group])


def from_faces(points: Iterable[Sequence[float]], faces: Iterable[Sequence[int]]) -> Mesh:
    """A solid from its faces as points, every edge numbered as it is first met."""
    numbers: dict[frozenset[int], int] = {}
    edges: list[Edge] = []
    made: list[list[int]] = []
    for face in faces:
        ring = []
        for a, b in zip(face, [*face[1:], face[0]], strict=True):
            if a != b and frozenset((a, b)) not in numbers:
                numbers[frozenset((a, b))] = len(edges)
                edges.append((a, b))
            if a != b:
                ring.append(numbers[frozenset((a, b))])
        if len(ring) > 2:
            made.append(ring[::-1])
    return Mesh([(float(x), float(y), float(z)) for x, y, z in points], edges, made)


def prism(points: Iterable[Vector], corners: int) -> Mesh:
    """A solid between two polygons of as many ``corners``, the lower one's points first."""
    n = range(corners)
    after = [(i + 1) % corners for i in n]
    edges = [(i, after[i]) for i in n] + [(corners + i, corners + after[i]) for i in n]
    edges += [(i, corners + i) for i in n]
    sides = ([i, 2 * corners + after[i], corners + i, 2 * corners + i] for i in n)
    return _made(points, edges, sides, [[*reversed(n)], [corners + i for i in n]])


def box(points: Iterable[Vector]) -> Mesh:
    """A solid with eight corners - the four lower ones first, then those above them."""
    made = prism(points, 4)
    made.faces[4] = [0, 3, 2, 1]
    return made


def _circle(radius: float, z: float, angles: Sequence[float]) -> list[Vector]:
    return [(radius * math.cos(a), radius * math.sin(a), z) for a in angles]


def _rings(count: int, size: int) -> list[Edge]:
    """The edges round ``count`` circles of ``size`` points each."""
    return [(r * size + i, r * size + (i + 1) % size) for r in range(count) for i in range(size)]


def _turns(parts: int) -> list[float]:
    return [math.radians(i * (360.0 / parts)) for i in range(parts)]


def _ends_points(low: Vector, high: Vector, angles: Sequence[float]) -> list[Vector]:
    """The inner and outer circles of a tube's two ends, the lower end's first."""
    return [p for a, b, z in (low, high) for r in (a, b) for p in _circle(r, z, angles)]


def _ends_joined(n: int) -> list[Edge]:
    """The edges along a tube - the inner circles joined, then the outer - and across its ends."""
    starts = ((2 * n, 0), (2 * n, n), (n, 0), (n, 2 * n))
    return [(start + i, start + i + step) for step, start in starts for i in range(n)]


def _next(n: int) -> list[Edge]:
    """Each point round a circle with the one after it."""
    return [(i, (i + 1) % n) for i in range(n)]


def _across(ring: list[Edge], low: int, across: int, high: int, *, back: bool) -> list[list[int]]:
    """The faces between two circles of edges begun at ``low`` and ``high``, joined by those
    begun at ``across``, gone round one way or ``back`` the other."""
    if back:
        return [[low + i, across + j, high + i, across + i] for i, j in ring]
    return [[low + i, across + i, high + i, across + j] for i, j in ring]


def _begun_next(faces: list[list[int]]) -> list[list[int]]:
    """The same faces, each begun one edge on."""
    return [face[1:] + face[:1] for face in faces]


def tube(low: Vector, high: Vector, parts: int, *, conical: bool = False) -> Mesh:
    """A tube or a cone with a hole: ``low`` and ``high`` are the inner radius, the outer one
    and the height of its two ends."""
    n, ring = parts, _next(parts)
    inner = _across(ring, 0, 4 * n, 2 * n, back=True)
    outer = _across(ring, n, 5 * n, 3 * n, back=False)
    bottom = _across(ring, 0, 6 * n, n, back=False)
    top = _across(ring, 2 * n, 7 * n, 3 * n, back=True)
    if conical:
        inner, top = _begun_next(inner), _begun_next(top)
    points = _ends_points(low, high, _turns(n))
    return _made(points, _rings(4, n) + _ends_joined(n), inner, outer, bottom, top)


def _spokes(ring: list[Edge], rim: int, spoke: int, *, back: bool) -> list[list[int]]:
    """The three-sided faces between a circle of edges and the point all its spokes meet at."""
    if back:
        return [[rim + i, spoke + j, spoke + i] for i, j in ring]
    return [[rim + i, spoke + i, spoke + j] for i, j in ring]


def solid_tube(radius: float, half: float, parts: int) -> Mesh:
    """A tube with no hole: the middles of its two ends, then the circles round them."""
    n, angles = parts, _turns(parts)
    middles: list[Vector] = [(0.0, 0.0, -half), (0.0, 0.0, half)]
    edges = [(a + 2, b + 2) for a, b in _rings(2, n)]
    edges += _solid_joined(n)
    ring = _next(n)
    return _made(
        middles + _circle(radius, -half, angles) + _circle(radius, half, angles), edges,
        _across(ring, 0, 2 * n, n, back=False),
        _spokes(ring, 0, 3 * n, back=True), _spokes(ring, n, 4 * n, back=False),
    )  # fmt: skip


def _solid_joined(n: int) -> list[Edge]:
    """The edges along a tube with no hole, then the spokes of its two ends."""
    along = [(2 + i, 2 + n + i) for i in range(n)]
    return along + [(end, 2 + end * n + i) for end in (0, 1) for i in range(n)]


def _wedge_faces(n: int, low: int, across: int, high: int, *, back: bool) -> list[list[int]]:
    """The faces between two rows of edges that do not go all the way round."""
    if back:
        return [[across + i + 1, high + i, across + i, low + i] for i in range(n - 1)]
    return [[low + i, across + i, high + i, across + i + 1] for i in range(n - 1)]


def tube_part(low: Vector, high: Vector, angles: Sequence[float]) -> Mesh:
    """A tube or a cone that does not go all the way round, with points at the ``angles``."""
    n = len(angles)
    arcs = [(r * n + i, r * n + i + 1) if i < n - 1 else (0, 0) for r in range(4)
            for i in range(n)]  # fmt: skip
    cuts = [[6 * n, 4 * n, 7 * n, 5 * n], [6 * n - 1, 8 * n - 1, 5 * n - 1, 7 * n - 1]]
    return _made(
        _ends_points(low, high, angles), arcs + _ends_joined(n),
        _wedge_faces(n, 0, 4 * n, 2 * n, back=True),
        _wedge_faces(n, n, 5 * n, 3 * n, back=False),
        _wedge_faces(n, 0, 6 * n, n, back=False),
        _wedge_faces(n, 2 * n, 7 * n, 3 * n, back=True),
        cuts,
    )  # fmt: skip


@dataclass(frozen=True)
class _Stack:
    """How a solid of sections numbers its edges: ``n`` points a circle, ``around`` edges of
    each, ``count`` sections; then where the edges across the ends, those along the walls and
    those across the sections between begin."""

    n: int
    around: int
    count: int

    @property
    def whole(self) -> bool:
        return self.around == self.n

    @property
    def ring(self) -> list[Edge]:
        return _next(self.n)[: self.around]

    @property
    def ends(self) -> int:
        return 2 * self.count * self.around

    @property
    def walls(self) -> int:
        return self.ends + 2 * self.n

    @property
    def middle(self) -> int:
        return self.walls + 2 * self.n * (self.count - 1)

    def edges(self) -> list[Edge]:
        """Every edge: round the circles, across the two ends, along the walls - and, where the
        solid is cut open, across each section between."""
        n, between = self.n, 2 * self.n * (self.count - 1)
        edges = [(r * n + i, r * n + j) for r in range(2 * self.count) for i, j in self.ring]
        edges += [(s + i, s + n + i) for s in (0, between) for i in range(n)]
        edges += [(i, i + 2 * n) for i in range(between)]
        return edges if self.whole else edges + self._crossings()

    def _crossings(self) -> list[Edge]:
        n = self.n
        starts = [2 * n * s + i for s in range(1, self.count - 1) for i in (0, n - 1)]
        return [(start, start + n) for start in starts]

    def caps(self) -> list[list[int]]:
        """The faces of the two ends."""
        last, ends = (2 * self.count - 2) * self.around, self.ends
        faces = [[ends + i, self.around + i, ends + j, i] for i, j in self.ring]
        ends += self.n
        return faces + [[ends + i, last + i, ends + j, last + self.around + i]
                        for i, j in self.ring]  # fmt: skip

    def sides(self) -> list[list[list[int]]]:
        """The inner and the outer walls between each section and the next, a pair at a time."""
        ring, step, pairs = self.ring, 2 * self.around, []
        for s in range(self.count - 1):
            low, along = step * s, self.walls + 2 * s * self.n
            inner = _across(ring, low, along, low + step, back=True)
            low, along = low + self.around, along + self.n
            pairs.append(inner + _across(ring, low, along, low + step, back=False))
        return pairs

    def cuts(self) -> list[list[int]]:
        """The two flat faces of each section where the solid is cut open."""
        n, faces = self.n, []
        crossed = [*range(self.middle, self.middle + 2 * (self.count - 2), 2)]
        starts = [self.ends, *crossed, self.ends + n]
        finishes = [self.ends + n - 1, *(c + 1 for c in crossed), self.ends + 2 * n - 1]
        for s in range(self.count - 1):
            inner, outer = self.walls + 2 * s * n, self.walls + (2 * s + 1) * n
            faces += [[starts[s], inner, starts[s + 1], outer],
                      [finishes[s], outer + n - 1, finishes[s + 1], inner + n - 1]]  # fmt: skip
        return faces


def polycone(
    sections: Sequence[Vector], angles: Sequence[float], *, whole: bool, flat: bool = False
) -> Mesh:
    """A solid of ``sections`` - the inner radius, the outer one and the height of each - with
    points at the ``angles``, going all the way round or not; ``flat`` for one whose sides are
    planes, which holds its faces in another order."""
    n = len(angles)
    stack = _Stack(n, n if whole else n - 1, len(sections))
    points = [p for a, b, z in sections for r in (a, b) for p in _circle(r, z, angles)]
    faces = _flat_faces(stack) if flat else _round_faces(stack)
    return Mesh(points, stack.edges(), faces if whole else faces + stack.cuts())


def _flat_faces(stack: _Stack) -> list[list[int]]:
    """The ends and walls of a solid with flat sides: the upper end and the inner walls begun
    one edge on."""
    caps, around = stack.caps(), stack.around
    faces = caps[:around] + _begun_next(caps[around:])
    for pair in stack.sides():
        faces += _begun_next(pair[:around]) + pair[around:]
    return faces


def _round_faces(stack: _Stack) -> list[list[int]]:
    """The ends and walls of a round solid, those that close a circle last; the very last of
    the upper end is held the other way round."""
    faces = _closing_last(stack.caps(), stack.whole)
    if stack.whole:
        a, b, c, d = faces[-1]
        faces[-1] = [a, d, c, b]
    for pair in stack.sides():
        faces += _closing_last(pair, stack.whole)
    return faces


def _closing_last(faces: list[list[int]], whole: bool) -> list[list[int]]:
    """Two circles of faces, the two that close them brought to the end where they do close."""
    if not whole:
        return faces
    n = len(faces) // 2
    return [*faces[: n - 1], *faces[n:-1], faces[n - 1], faces[-1]]


def shell(radius: float, rows: int, parts: int, *, inner: Mesh | None = None) -> Mesh:
    """A ball's surface, pole to pole: ``rows`` circles of ``parts`` points, then the poles -
    and after it the surface ``inner`` to it, where the ball is hollow."""
    made = _globe(radius, rows, parts, outward=True)
    if inner is None:
        return made
    points, edges = len(made.points), len(made.edges)
    made.points += inner.points
    made.edges += [(a + points, b + points) for a, b in inner.edges]
    made.faces += [[i + edges for i in face] for face in inner.faces]
    return made


def hole(radius: float, rows: int, parts: int) -> Mesh:
    """The inside of a hollow ball, its faces turned the other way."""
    return _globe(radius, rows, parts, outward=False)


def _globe(radius: float, rows: int, parts: int, *, outward: bool) -> Mesh:
    n, ring, last = parts, _next(parts), parts * (rows - 1)
    edges = _rings(rows, n) + [(i, i + n) for i in range(last)]
    edges += [(i, n * rows) for i in range(n)] + [(last + i, n * rows + 1) for i in range(n)]
    down, up = rows * n, rows * n + last
    sides = [face for r in range(rows - 1)
             for face in _across(ring, r * n, down + r * n, (r + 1) * n, back=outward)]
    return _made(_globe_points(radius, rows, n), edges, sides,
                 _poles(ring, up, 0, last_first=outward),
                 _poles(ring, up + n, last, last_first=not outward))  # fmt: skip


def _globe_points(radius: float, rows: int, n: int) -> list[Vector]:
    """The circles of a ball from the top down, then its two poles."""
    points: list[Vector] = []
    for row in range(1, rows + 1):
        theta = math.pi * row / (rows + 1)
        points += _circle(radius * math.sin(theta), radius * math.cos(theta), _turns(n))
    return [*points, (0.0, 0.0, radius), (0.0, 0.0, -radius)]


def _poles(ring: list[Edge], spoke: int, rim: int, *, last_first: bool) -> list[list[int]]:
    """The three-sided faces round a pole, with the edge of the circle last or in the middle."""
    if last_first:
        return [[spoke + i, spoke + j, rim + i] for i, j in ring]
    return [[spoke + i, rim + i, spoke + j] for i, j in ring]
