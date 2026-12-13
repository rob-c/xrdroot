"""Solids flattened: the polygons a projected mesh is drawn as, and the outline of points.

Each point of the mesh is projected, points that fall together are made one, and what is left of
the mesh is read as polygons in one of two ways - from its faces, or from its edges joined end
to end - whichever covers more of the plane.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .algebra import Vector
from .meshes import Mesh
from .project import EPS, Projection

__all__ = ["Flat", "Point", "convex_hull", "crosses", "flatten", "turn"]

#: Two numbers: a point of a plane.
Point = tuple[float, float]


@dataclass
class Flat:
    """A projected solid: its points, and its polygons as indices into them."""

    points: list[Vector] = field(default_factory=list)
    polygons: list[list[int]] = field(default_factory=list)


def _reduced(mesh: Mesh, projection: Projection) -> tuple[list[Vector], list[int]]:
    """The points of the plane the mesh's points fall on, and which each of them is."""
    cells: dict[tuple[int, int], list[int]] = {}
    kept: list[Vector] = []
    where: list[int] = []
    for point in mesh.points:
        flat = projection.flat(point)
        a, b = round(flat[0] / EPS), round(flat[1] / EPS)
        near = (i for x in (a - 1, a, a + 1) for y in (b - 1, b, b + 1)
                for i in cells.get((x, y), ()))  # fmt: skip
        found = min((i for i in near if _apart(kept[i], flat) < EPS * EPS), default=len(kept))
        if found == len(kept):
            kept.append(flat)
            cells.setdefault((a, b), []).append(found)
        where.append(found)
    return kept, where


def _apart(a: Vector, b: Vector) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


class _Plane:
    """The points of a plane, with the rule of which may be joined."""

    def __init__(self, points: list[Vector], projection: Projection) -> None:
        self.points = points
        self.projection = projection
        self.middle = projection._middle()[1]

    def joins(self, a: int, b: int) -> bool:
        """May the two points be joined? A point a hair's breadth over the beam is brought
        back to it first."""
        if self.projection.accepts(self.points[a], self.points[b]):
            return True
        nearer = min(a, b, key=lambda i: abs(self.points[i][1] - self.middle))
        x, y, z = self.points[nearer]
        if abs(y - self.middle) >= EPS:
            return False
        self.points[nearer] = (x, self.middle, z)
        return True

    def add(self, ring: list[int], polygons: list[list[int]]) -> float:
        """Keep a polygon that covers something and is not there yet; the box it fills."""
        if len(ring) <= 2:
            return 0.0
        xs = [self.points[i][0] for i in ring]
        ys = [self.points[i][1] for i in ring]
        wide, high = max(xs) - min(xs), max(ys) - min(ys)
        if min(wide, high) < 2 * EPS or any(_same_ring(ring, other) for other in polygons):
            return 0.0
        polygons.append(ring)
        return wide * high


def _same_ring(a: list[int], b: list[int]) -> bool:
    """Are the two the same polygon, begun elsewhere or gone round the other way?"""
    if len(a) != len(b) or a[0] not in b:
        return False
    start = b.index(a[0])
    turned = b[start:] + b[:start]
    return turned == a or turned[:1] + turned[:0:-1] == a


def _ring(edges: list[tuple[int, int]], where: list[int], plane: _Plane) -> list[int]:
    """A face's points gone round, from its edges; none where two may not be joined."""
    head, tail = edges[0]
    if head in edges[1]:
        head, tail = tail, head
    ring, tail = [where[head]], where[tail]
    for a, b in edges[1:]:
        a, b = where[a], where[b]
        if not plane.joins(a, b):
            return []
        if tail != ring[-1]:
            ring.append(tail)
        tail = b if a == tail else a
    return ring[1:] if ring[0] == ring[-1] else ring


def _from_faces(mesh: Mesh, where: list[int], plane: _Plane) -> tuple[float, list[list[int]]]:
    polygons: list[list[int]] = []
    covered = 0.0
    for face in mesh.faces:
        ring = _ring([mesh.edges[i] for i in face], where, plane)
        covered += plane.add(ring, polygons)
    return covered, polygons


def _joined(mesh: Mesh, where: list[int], plane: _Plane) -> list[tuple[int, int]]:
    """The mesh's edges on the plane, each once."""
    seen: dict[frozenset[int], tuple[int, int]] = {}
    for edge in mesh.edges:
        a, b = where[edge[0]], where[edge[1]]
        if a != b and frozenset((a, b)) not in seen and plane.joins(a, b):
            seen[frozenset((a, b))] = (a, b)
    return list(seen.values())


def _next(edges: list[tuple[int, int]], tail: int) -> int | None:
    """The edge that goes on from ``tail``, taken away: where it leads to."""
    for i, (a, b) in enumerate(edges):
        if tail in (a, b):
            del edges[i]
            return b if a == tail else a
    return None


def _from_edges(mesh: Mesh, where: list[int], plane: _Plane) -> tuple[float, list[list[int]]]:
    edges = _joined(mesh, where, plane)
    polygons: list[list[int]] = []
    covered = 0.0
    while edges:
        first, tail = edges.pop(0)
        ring = [first]
        while tail != first and (ahead := _next(edges, tail)) is not None:
            ring.append(tail)
            tail = ahead
        covered += plane.add(ring, polygons)
    return covered, polygons


def flatten(mesh: Mesh, projection: Projection, depth: float, mode: str = "") -> Flat:
    """The polygons ``mesh`` is drawn as on the plane: from its ``"faces"``, from its
    ``"edges"``, or from whichever cover more."""
    points, where = _reduced(mesh, projection)
    drawn = [projection.distort(p, depth) for p in points]
    plane = _Plane(drawn, projection)
    faces = _from_faces(mesh, where, plane) if mode != "edges" else (-1.0, [])
    edges = _from_edges(mesh, where, plane) if mode != "faces" else (-1.0, [])
    return Flat(plane.points, (faces if faces[0] > edges[0] else edges)[1])


def turn(a: Point, b: Point, c: Point) -> float:
    """Twice the area from ``a`` to ``b`` to ``c``: positive where they go round to the left."""
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Does the line from ``a`` to ``b`` meet the one from ``c`` to ``d``? Two that go the same
    way meet where the one begins before the other ends."""
    turns = turn(a, b, c), turn(a, b, d), turn(c, d, a), turn(c, d, b)
    if any(turns):
        return turns[0] * turns[1] <= 0 and turns[2] * turns[3] <= 0
    return max(min(a, b), min(c, d)) <= min(max(a, b), max(c, d))


def convex_hull(points: Sequence[Point]) -> list[Point]:
    """The points others are inside of, going round to the left from the lowest."""
    ordered = sorted(set(points), key=lambda p: (p[1], p[0]))
    if len(ordered) < 3:
        return ordered
    sides: list[list[Point]] = []
    for way in (ordered, ordered[::-1]):
        side: list[Point] = []
        for p in way:
            while len(side) > 1 and turn(side[-2], side[-1], p) <= 0:
                side.pop()
            side.append(p)
        sides.append(side[:-1])
    return sides[0] + sides[1]
