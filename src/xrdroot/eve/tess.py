"""Faces cut into triangles, which are all a page can draw.

A face that goes round its first corner one way only is a fan of triangles from that corner.
Any other is cut an ear at a time - a corner with nothing of the face inside it - and a face
that touches or crosses itself, where a new corner would have to be made, is refused, as the
library the display's own page is served from refuses it.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

import numpy as np

from .algebra import Vector, across, added, along, minus
from .polygons import Point, crosses, turn

__all__ = ["TangledFace", "cut", "fan", "triangulate"]

Triangle = tuple[int, int, int]


class TangledFace(ValueError):
    """A face that touches or crosses itself."""


def _normals(points: Sequence[Vector]) -> list[Vector]:
    """Twice the area of each triangle of the fan from the first corner, as a vector."""
    first = points[0]
    spokes = [minus(p, first) for p in points[1:]]
    return [across(a, b) for a, b in pairwise(spokes)]


def fan(points: Sequence[Vector]) -> list[Triangle] | None:
    """The face as triangles from its first corner; ``None`` where they do not all go the same
    way round, and no triangles where the face covers nothing."""
    normals = _normals(points)
    total: Vector = (0.0, 0.0, 0.0)
    for n in normals:
        total = added(total, n if along(n, total) >= 0 else (-n[0], -n[1], -n[2]))
    ways = {d > 0 for n in normals if (d := along(n, total)) != 0}
    if len(ways) > 1:
        return None
    return [(0, i + 1, i + 2) for i in range(len(normals))] if ways else []


def _flat(points: Sequence[Vector]) -> list[Point]:
    """The corners on the plane the face is in, or the nearest to it along an axis, going round
    to the left."""
    around = np.zeros(3)
    for n in _normals(points):
        around += n
    axis = int(np.argmax(np.abs(around)))
    a, b = ((axis + 1) % 3, (axis + 2) % 3)
    flat = [(p[a], p[b]) for p in points]
    return flat if around[axis] >= 0 else [(y, x) for x, y in flat]


def _tangled(flat: list[Point]) -> bool:
    """Do two corners fall together, or two sides cross?"""
    n = len(flat)
    if len(set(flat)) < n:
        return True
    sides = [(flat[i], flat[(i + 1) % n]) for i in range(n)]
    return any(crosses(*sides[i], *sides[j]) for i in range(n) for j in range(i + 2, n)
               if (j + 1) % n != i)  # fmt: skip


def _ear(flat: list[Point], left: list[int], at: int) -> bool:
    """Is the corner one that can be cut off, with no other corner inside the cut?"""
    n = len(left)
    a, b, c = (flat[left[(at + k) % n]] for k in (-1, 0, 1))
    if turn(a, b, c) <= 0:
        return False
    others = (flat[i] for i in left if flat[i] not in (a, b, c))
    return not any(min(turn(a, b, p), turn(b, c, p), turn(c, a, p)) >= 0 for p in others)


def cut(points: Sequence[Vector]) -> list[Triangle]:
    """The face as triangles, cut off it an ear at a time."""
    flat = _flat(points)
    if _tangled(flat):
        raise TangledFace("the face touches or crosses itself")
    left, made = list(range(len(points))), []
    while len(left) > 3:
        at = next((i for i in range(len(left)) if _ear(flat, left, i)), 0)
        made.append((left[at - 1], left[at], left[(at + 1) % len(left)]))
        del left[at]
    return [*made, (left[0], left[1], left[2])]


def triangulate(
    points: Sequence[Vector], rings: Sequence[Sequence[int]]
) -> tuple[list[Triangle], int]:
    """Every face of a solid as triangles, and how many faces were refused."""
    made: list[Triangle] = []
    refused = 0
    for ring in rings:
        corners = [points[i] for i in ring]
        triangles = fan(corners)
        if triangles is None:
            try:
                triangles = cut(corners)
            except TangledFace:
                refused += 1
                continue
        made += [(ring[a], ring[b], ring[c]) for a, b, c in triangles]
    return made, refused
