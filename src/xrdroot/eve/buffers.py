"""The buffers an element is drawn from: single-precision numbers and the indices into them."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

__all__ = ["GL_LINES", "GL_LINE_LOOP", "GL_LINE_STRIP", "GL_POINTS", "GL_TRIANGLES",
           "Buffers", "texture_size"]  # fmt: skip

#: What the indices of a buffer join: OpenGL's numbers for its primitives.
GL_POINTS, GL_LINES, GL_LINE_LOOP, GL_LINE_STRIP, GL_TRIANGLES = range(5)


def texture_size(elements: int, align: int = 1) -> tuple[int, int]:
    """The most nearly square texture of at least ``elements`` texels, its width a multiple of
    ``align`` so that no element's texels are split between two rows."""
    width = math.ceil(math.sqrt(elements))
    width = math.ceil(width / align) * align
    return width, (elements - 1) // width + 1 if width else 0


class Buffers:
    """Vertices, normals, indices and a placement, with the name of what draws them."""

    def __init__(self, function: str = "") -> None:
        self.function = function
        self.vertices: list[float] = []
        self.normals: list[float] = []
        self.indices: list[int] = []
        self.matrix: list[float] = []

    def add_vertices(self, values: Iterable[float]) -> None:
        self.vertices.extend(float(x) for x in values)

    def add_normals(self, values: Iterable[float]) -> None:
        self.normals.extend(float(x) for x in values)

    def add_indices(self, values: Iterable[int]) -> None:
        self.indices.extend(int(x) for x in values)

    def place(self, matrix: Sequence[float]) -> None:
        """Give the element's placement, column by column."""
        self.matrix = [float(x) for x in matrix]

    def fit(self, length: int) -> None:
        """Make the vertices fill a texture of ``length`` numbers: with zeros, and no further."""
        self.vertices = self.vertices[:length] + [0.0] * (length - len(self.vertices))

    @property
    def nbytes(self) -> int:
        """How much the buffers take as they are sent: every number in them is four bytes."""
        return 4 * (len(self.matrix) + len(self.vertices) + len(self.normals) + len(self.indices))

    def described(self, offset: int) -> dict[str, Any]:
        """What a page is told of the buffers, which start ``offset`` bytes into those sent."""
        return {
            "index_size": len(self.indices), "norm_size": len(self.normals),
            "rnr_func": self.function, "rnr_offset": offset,
            "trans_size": len(self.matrix), "vert_size": len(self.vertices),
        }  # fmt: skip
