"""Boxes in boxes: which faces of two solids may meet, and which face a ray meets first.

A solid's faces are sorted into a tree, each part in the box around it, so that of two solids
of a thousand faces only those in boxes that overlap are looked at.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from .algebra import Vector
from .planes import FAR

__all__ = ["Box", "around", "near", "overlapping", "tree"]


@dataclass
class Box:
    """A box by its middle and how far it goes each way from there, and what is in it: one
    face, by its number, or two more boxes."""

    middle: Vector = (0.0, 0.0, 0.0)
    reach: Vector = (-FAR, -FAR, -FAR)
    face: int = -1
    inside: tuple[Box, ...] = ()

    def include(self, low: Vector, high: Vector) -> None:
        """Grow to hold a box, from its lowest corner to its highest."""
        ends = [(min(c - e, a), max(c + e, b))
                for c, e, a, b in zip(self.middle, self.reach, low, high, strict=True)]  # fmt: skip
        x, y, z = ((top - bottom) * 0.5 for bottom, top in ends)
        self.reach = x, y, z
        self.middle = ends[0][0] + x, ends[1][0] + y, ends[2][0] + z

    def corners(self) -> tuple[Vector, Vector]:
        (x, y, z), (a, b, c) = self.middle, self.reach
        return (x - a, y - b, z - c), (x + a, y + b, z + c)

    def longest(self) -> int:
        """The axis it reaches furthest along; the first of two alike."""
        x, y, z = map(abs, self.reach)
        if x < y:
            return 2 if y < z else 1
        return 2 if x < z else 0


def around(points: Iterable[Vector], face: int) -> Box:
    """The box around a face."""
    box = Box(face=face)
    for point in points:
        box.include(point, point)
    return box


def tree(leaves: Sequence[Box]) -> Box:
    """The faces' boxes in one, each box's halves those on either side of its middle along its
    longest axis."""
    whole = Box()
    for leaf in leaves:
        whole.include(*leaf.corners())
    left = list(leaves)
    here = _divided(left, whole)
    sides = (left[here:], left[:here])
    whole.inside = tuple(tree(side) if len(side) > 1 else side[0] for side in sides)
    return whole


def _divided(leaves: list[Box], whole: Box) -> int:
    """Put the leaves on the lower side of the middle first; how many there are, or half of
    all where they are all on one side."""
    axis, first, last = whole.longest(), 0, len(leaves)
    while first < last:
        if leaves[first].middle[axis] < whole.middle[axis]:
            first += 1
        else:
            last -= 1
            leaves[first], leaves[last] = leaves[last], leaves[first]
    return last if 0 < last < len(leaves) else len(leaves) // 2


def _overlap(one: Box, other: Box) -> bool:
    return all(abs(a - b) <= d + e for a, b, d, e
               in zip(one.middle, other.middle, one.reach, other.reach, strict=True))  # fmt: skip


def overlapping(one: Box, other: Box) -> Iterator[tuple[int, int]]:
    """The faces of two trees whose boxes overlap, two by two, the larger box opened first."""
    if not _overlap(one, other):
        return
    if one.inside and (not other.inside or max(one.reach) >= max(other.reach)):
        for part in one.inside:
            yield from overlapping(part, other)
    elif other.inside:
        for part in other.inside:
            yield from overlapping(one, part)
    else:
        yield one.face, other.face


def near(box: Box, start: Vector, far: list[float]) -> Iterator[int]:
    """The faces whose boxes a ray along x goes into, from ``start`` as far as ``far`` says -
    which whoever is looking brings nearer as faces are met."""
    (x, y, z), (a, b, c) = box.middle, box.reach
    if start[0] + far[0] < x - a or start[0] > x + a:
        return
    if not (y - b <= start[1] <= y + b and z - c <= start[2] <= z + c):
        return
    if not box.inside:
        yield box.face
    for part in box.inside:
        yield from near(part, start, far)
