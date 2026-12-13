"""A placement in a display: sixteen numbers, column by column, and the turns and moves of it.

The four columns are the three axes an element's own axes become and the place its origin
goes to, which is how OpenGL keeps a matrix and how an event display hands one to it. The
indices a caller turns or moves by count from one, 1 for x, 2 for y and 3 for z.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any, TypeAlias

import numpy as np

from .algebra import Vector, crossed, dot, length, times

__all__ = ["angles", "euler", "from_angles", "from_to", "identity", "inverse", "rotation",
           "scales", "square", "with_scales"]  # fmt: skip

Matrix: TypeAlias = np.ndarray[Any, Any]
#: The cosine of the second angle under which an axis is taken to point along z.
POLE = 8.7e-6


def identity() -> Matrix:
    """The placement that moves nothing, as a 4 by 4 matrix."""
    made: Matrix = np.eye(4)
    return made


def rotation(i: int, j: int, angle: float) -> Matrix:
    """A turn by ``angle`` radians from axis ``i`` towards axis ``j``."""
    made = identity()
    if i != j:
        made[i - 1, i - 1] = made[j - 1, j - 1] = math.cos(angle)
        made[i - 1, j - 1] = -math.sin(angle)
        made[j - 1, i - 1] = math.sin(angle)
    return made


def _perpendicular(a: Vector) -> Vector:
    """The axis ``a`` leans on least, the last of them where it leans on two as little."""
    sizes = [abs(x) for x in a]
    least = 2 - sizes[::-1].index(min(sizes))
    return 1.0 * (least == 0), 1.0 * (least == 1), 1.0 * (least == 2)


def _reflected(start: Vector, end: Vector) -> Matrix:
    """The turn between two directions that are all but the same or opposite, as two
    reflections, which does not divide by the sine of the angle between them."""
    axis = np.array(_perpendicular(start))
    u, v = axis - np.array(start), axis - np.array(end)
    c1, c2 = 2.0 / float(u @ u), 2.0 / float(v @ v)
    c3 = c1 * c2 * float(u @ v)
    turn: Matrix = np.eye(3) - c1 * np.outer(u, u) - c2 * np.outer(v, v) + c3 * np.outer(v, u)
    return turn


def square(matrix: Matrix) -> Matrix:
    """The same placement with the axes at right angles and of length one: the first as it
    points, the second as near to where it did as that allows."""
    made = matrix.copy()
    first = made[:3, 0] / length(tuple(made[:3, 0]))
    second = made[:3, 1] - float(first @ made[:3, 1]) * first
    second = second / length(tuple(second))
    made[:3, :3] = np.column_stack((first, second, np.cross(first, second)))
    return made


def from_to(start: Vector, end: Vector) -> Matrix:
    """The turn that takes the direction ``start`` to the direction ``end``, both of length
    one: Moller and Hughes' way, which needs no angle."""
    made = identity()
    along = dot(start, end)
    if abs(along) > 1.0 - 1e-5:
        made[:3, :3] = _reflected(start, end)
        return made
    v = np.array(crossed(start, end))
    h = 1.0 / (1.0 + along)
    skew = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
    made[:3, :3] = along * np.eye(3) + skew + h * np.outer(v, v)
    return made


def inverse(matrix: Matrix) -> tuple[Matrix, float]:
    """The placement undone, and the determinant of the one given - zero when there is none."""
    size = float(np.linalg.det(matrix))
    return (np.linalg.inv(matrix), size) if size != 0 else (matrix, 0.0)


def scales(matrix: Matrix) -> tuple[float, float, float]:
    """How much longer each axis is made."""
    x, y, z = (length(tuple(matrix[:3, i])) for i in range(3))
    return x, y, z


def with_scales(matrix: Matrix, sizes: Sequence[float]) -> Matrix:
    """The same placement with its axes of the lengths given."""
    made = matrix.copy()
    for i, (now, wanted) in enumerate(zip(scales(matrix), sizes, strict=True)):
        made[:3, i] = times(tuple(matrix[:3, i]), wanted / now)
    return made


def from_angles(a1: float, a2: float, a3: float) -> Matrix:
    """The turn by ``a1`` about z, ``a2`` about y - downwards - and ``a3`` about x."""
    a, b, c = math.cos(a1), math.sin(a1), math.cos(a2)
    d, e, f = math.sin(a2), math.cos(a3), math.sin(a3)
    return np.array([
        [a * c, -b * e - a * d * f, b * f - a * d * e],
        [b * c, a * e - b * d * f, -a * f - b * d * e],
        [d, c * f, c * e],
    ])  # fmt: skip


def angles(matrix: Matrix) -> tuple[float, float, float]:
    """The three angles :func:`from_angles` makes the turn in ``matrix`` from."""
    sizes = scales(matrix)
    turn = matrix[:3, :3] / np.array(sizes)
    second = math.asin(min(1.0, max(-1.0, float(turn[2, 0]))))
    if abs(math.cos(second)) < POLE:  # pointing along z, where ROOT's answer is not the turn's
        return math.atan2(float(turn[1, 0]), float(turn[1, 1])), second, 0.0
    return (math.atan2(float(turn[1, 0]), float(turn[0, 0])), second,
            math.atan2(float(turn[2, 1]), float(turn[2, 2])))  # fmt: skip


def euler(pattern: str, turns: Sequence[float]) -> Matrix:
    """The turns about the axes a ``pattern`` such as ``"zYx"`` names, as far as it names them,
    the last of ``turns`` going with the first of its letters; a capital turns the other way."""
    planes = {"x": (2, 3), "y": (3, 1), "z": (1, 2)}
    made = identity()
    named = re.match("[XxYyZz]{0,3}", pattern)
    for letter, turn in zip(named.group() if named else "", reversed(turns), strict=False):
        sign = -1.0 if letter.isupper() else 1.0
        made = made @ rotation(*planes[letter.lower()], sign * turn)
    return made
