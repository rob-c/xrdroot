"""Boxes as their eight corners, and which way round those go."""

from __future__ import annotations

from collections.abc import Sequence

from .algebra import Vector, crossed, dot, minus

__all__ = ["consistent", "turned_right"]


def consistent(corners: Sequence[Vector]) -> bool:
    """Do the sides of the box's first face, and what joins it to the second, make a frame that
    goes round the other way from x, y and z? So do the corners of the box ROOT draws."""
    along, across = minus(corners[1], corners[0]), minus(corners[3], corners[0])
    return dot(crossed(along, across), minus(corners[4], corners[0])) < 0


def turned_right(corners: Sequence[Vector]) -> list[Vector]:
    """The corners with the second and the fourth of each face exchanged, where they go round
    the wrong way."""
    a, b, c, d, e, f, g, h = corners
    return [a, b, c, d, e, f, g, h] if consistent(corners) else [a, d, c, b, e, h, g, f]
