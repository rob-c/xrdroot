"""Solids added together, taken out of each other, or cut down to what they share.

Each solid is its faces. Every face of one that a face of the other goes through is cut along
it; then each piece is wholly inside the other solid or wholly outside, which a ray from its
middle tells, and the pieces wanted are put together. The faces and the corners come in the
order ROOT's own do, as the numbers a page or a file is given are theirs.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .algebra import Vector, added, along, minus, times
from .boxtree import Box, around, near, overlapping, tree
from .planes import FAR, Plane, hit_along_x, line_of, plane_of, span, spans_meet

__all__ = ["Face", "Solid", "combined", "solid"]

#: How near a plane a corner is taken to be on it.
ON = 1e-4
#: Which side of a plane a corner is, or of a solid a face; both, of a face that is cut.
INSIDE, OUTSIDE, BOTH = 1, 2, 3


@dataclass
class Face:
    """A face: its corners, by number and in turn, and the plane they were cut from."""

    corners: list[int]
    plane: Plane


@dataclass
class Solid:
    """A solid as its corners and its faces."""

    points: list[Vector]
    faces: list[Face]

    def ring(self, face: Face) -> list[Vector]:
        return [self.points[at] for at in face.corners]

    def copied(self) -> Solid:
        """The same again, to be cut."""
        return Solid(list(self.points), list(self.faces))


def solid(points: Iterable[Vector], rings: Iterable[Sequence[int]]) -> Solid:
    """A solid of those corners and faces, each face's plane found from its corners."""
    made = Solid(list(points), [])
    made.faces = [Face(list(ring), plane_of([made.points[at] for at in ring])) for ring in rings]
    return made


def combined(left: Solid, right: Solid, how: str) -> Solid:
    """The ``union`` of two solids, their ``intersection``, or the first with the second taken
    out, their ``subtraction``."""
    of_left, of_right = {"union": (OUTSIDE, OUTSIDE), "intersection": (INSIDE, INSIDE),
                         "subtraction": (OUTSIDE, INSIDE)}[how]  # fmt: skip
    boxes = _boxes(left), _boxes(right)
    through: tuple[dict[int, list[int]], dict[int, list[int]]] = ({}, {})
    for a, b in overlapping(*boxes):
        if _meet(left.ring(left.faces[a]), left.faces[a].plane,
                 right.ring(right.faces[b]), right.faces[b].plane):  # fmt: skip
            through[0].setdefault(a, []).append(b)
            through[1].setdefault(b, []).append(a)
    first, second = left.copied(), right.copied()
    _cut_up(first, right, through[0])
    _cut_up(second, left, through[1])
    made = Solid([], [])
    _take(made, first, _sides(first, right, boxes[1]), of_left)
    _take(made, second, _sides(second, left, boxes[0]), of_right, turned=how == "subtraction")
    return made


def _boxes(one: Solid) -> Box:
    return tree([around(one.ring(face), number) for number, face in enumerate(one.faces)])


def _meet(one: Sequence[Vector], one_plane: Plane, other: Sequence[Vector], other_plane: Plane
          ) -> bool:  # fmt: skip
    """Do two faces go through each other, or touch?"""
    line = line_of(one_plane, other_plane)
    if line is None:
        return False
    here = span(line, one, one_plane)
    there = span(line, other, other_plane) if here else None
    return here is not None and there is not None and spans_meet(here, there)


# -- cutting


def _cut_up(one: Solid, other: Solid, through: dict[int, list[int]]) -> None:
    """Cut each face of a solid along every face of the other that goes through it, and each
    piece left of it along the next only where that goes through the piece."""
    for number in sorted(through):
        pieces = [number]
        for by in through[number]:
            knife = other.faces[by]
            ring = other.ring(knife)
            pieces = [left for piece in pieces for left in _cut(one, piece, knife.plane, ring)]


def _cut(one: Solid, number: int, knife: Plane, ring: Sequence[Vector]) -> list[int]:
    """The pieces of a face the knife goes through: what is inside, then what is outside."""
    face = one.faces[number]
    if not _meet(one.ring(face), face.plane, ring, knife):
        return [number]
    inside, outside = _halves(one, face.corners, knife)
    if not inside or not outside:
        return [number]
    one.faces[number] = Face(inside, face.plane)
    one.faces.append(Face(outside, face.plane))
    return [number, len(one.faces) - 1]


def _side(one: Solid, corner: int, knife: Plane) -> int:
    far = knife.distance(one.points[corner])
    if abs(far) < ON:
        return 0
    return OUTSIDE if far >= 0 else INSIDE


def _halves(one: Solid, corners: list[int], knife: Plane) -> tuple[list[int], list[int]]:
    """The corners of a face on either side of a knife, with those where it cuts an edge on
    both; nothing on one side where the face is all on the other."""
    halves: dict[int, list[int]] = {INSIDE: [], OUTSIDE: []}
    last, was = corners[-1], _side(one, corners[-1], knife)
    sides = was
    for corner in corners:
        side = _side(one, corner, knife)
        if side and was and side != was:
            new = _between(one, last, corner, knife)
            halves[INSIDE].append(new)
            halves[OUTSIDE].append(new)
        for which, half in halves.items():
            if side in (0, which):
                half.append(corner)
        last, was, sides = corner, side, sides | side
    return (halves[INSIDE], halves[OUTSIDE]) if sides == BOTH else ([], [])


def _between(one: Solid, start: int, end: int, knife: Plane) -> int:
    """A new corner where the knife cuts an edge. The face across the edge is cut there too, if
    it is, at a corner of its own."""
    here = one.points[start]
    side = minus(one.points[end], here)
    share = -(along(knife.normal, here) + knife.offset) / along(knife.normal, side)
    one.points.append(added(here, times(side, share)))
    return len(one.points) - 1


# -- choosing


def _sides(one: Solid, other: Solid, boxes: Box) -> list[int]:
    """Is each face of a solid inside the other? The first face of the other met from its
    middle, going along x, is seen from inside or from outside."""
    sides = []
    for face in one.faces:
        ring = one.ring(face)
        x, y, z = (sum(axis) / len(ring) for axis in zip(*ring, strict=True))
        sides.append(_side_of((x, y, z), other, boxes))
    return sides


def _side_of(point: Vector, other: Solid, boxes: Box) -> int:
    far, first = [FAR], None
    for number in near(boxes, point, far):
        face = other.faces[number]
        at = hit_along_x(point, other.ring(face), face.plane)
        if at is not None and at < far[0]:
            far[0], first = at, face
    inside = first is not None and first.plane.distance(point) < 0
    return INSIDE if inside else OUTSIDE


def _take(made: Solid, one: Solid, sides: list[int], wanted: int, *, turned: bool = False
          ) -> None:  # fmt: skip
    """Put the faces wanted of a solid into ``made``, with such of its corners as they have, and
    each ``turned`` to face the other way where what is left is the other side of them."""
    numbers: dict[int, int] = {}
    for face, side in zip(one.faces, sides, strict=True):
        if side != wanted:
            continue
        corners, plane = face.corners, face.plane
        if turned:
            corners, plane = corners[::-1], plane.turned()
        for corner in corners:
            if corner not in numbers:
                numbers[corner] = len(made.points)
                made.points.append(one.points[corner])
        made.faces.append(Face([numbers[corner] for corner in corners], plane))
