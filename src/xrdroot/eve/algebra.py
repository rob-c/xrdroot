"""Three numbers and what is done with them: the vectors a track or a cone is worked out in.

A track is stepped a few hundred times and each step is a handful of sums over three
numbers, which a tuple does in a tenth of the time an array of three does.
"""

from __future__ import annotations

import math

from ..cppstd.contraction import fmuladd

__all__ = [
    "Vector", "across", "added", "along", "crossed", "dot", "length", "minus", "single", "times",
    "unit",
]  # fmt: skip

#: Three numbers: a place, a momentum or a direction.
Vector = tuple[float, float, float]


def single(value: float) -> float:
    """``value`` as a C ``float`` holds it, which is what an element of a display keeps."""
    import numpy as np

    return float(np.float32(value))


def added(a: Vector, b: Vector) -> Vector:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def minus(a: Vector, b: Vector) -> Vector:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def times(a: Vector, factor: float) -> Vector:
    return a[0] * factor, a[1] * factor, a[2] * factor


def dot(a: Vector, b: Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def crossed(a: Vector, b: Vector) -> Vector:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def length(a: Vector) -> float:
    return math.sqrt(dot(a, a))


def unit(a: Vector) -> Vector:
    """``a`` made of length one - a vector of no length left as it is."""
    size = length(a)
    return times(a, 1.0 / size) if size != 0 else a


def across(a: Vector, b: Vector) -> Vector:
    """The vector product with its last bit the display's own, fused where its code is: of two
    vectors along one line it is all there is, and what is done with a face hangs on it."""
    (ax, ay, az), (bx, by, bz) = a, b
    return fmuladd(ay, bz, -(az * by)), fmuladd(az, bx, -(ax * bz)), fmuladd(ax, by, -(ay * bx))


def along(a: Vector, b: Vector) -> float:
    """The scalar product, fused as :func:`across` is."""
    return fmuladd(a[2], b[2], fmuladd(a[0], b[0], a[1] * b[1]))
