"""Products of matrices and vectors, added up element by element as ROOT's loops add them.

NumPy hands a product to BLAS, which adds its terms in whatever order its blocks take them,
and differently on every machine. ROOT's own loops go along the summed index from its start,
each multiply-add fused where the processor fuses; a fit of a function made with a matrix
takes second differences of the result, and shows the last bit.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..cppstd.contraction import fmuladd

__all__ = ["multiplied"]

#: The most multiply-adds done in ROOT's order. A product of two matrices of more than some
#: 200 rows is BLAS's, which is fast enough for them; its last digits are then its own.
IN_ORDER = 10_000_000


def multiplied(a: Any, b: Any) -> Any:
    """``a @ b``, a matrix or a vector each; a number, for two vectors."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if a.ndim == 1 and b.ndim == 1:
        return _dot(a, b)
    if a.shape[-1] != b.shape[0] or a.size * (b.size // max(len(b), 1)) > IN_ORDER:
        return a @ b  # which says what is wrong with the shapes
    total = np.zeros(a.shape[:-1] + b.shape[1:])
    columns = a.T if b.ndim == 1 else a.T[..., None]
    for column, row in zip(columns, b, strict=True):
        total = fmuladd(column, row, total)
    return total


def _dot(a: Any, b: Any) -> float:
    total = 0.0
    for one, other in zip(a.tolist(), b.tolist(), strict=True):
        total = fmuladd(one, other, total)
    return total
