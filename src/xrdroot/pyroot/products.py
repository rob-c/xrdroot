"""Products of matrices and vectors, added up element by element as ROOT's loops add them.

NumPy hands a product to BLAS, which adds its terms in whatever order its blocks take them,
and differently on every machine. ROOT's own loops go along the summed index from its start; a
fit of a function made with a matrix takes second differences of the result, and shows the
last bit. The loops are :func:`pymaths.linalg.multiply`'s, which fuses each multiply-add where
the processor fuses, and rounds it twice where ROOT's compiler took eight of them at once.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pymaths.linalg import multiply

__all__ = ["multiplied"]

#: The most multiply-adds done in ROOT's order. A product of two matrices of more than some
#: 200 rows is BLAS's, which is fast enough for them; its last digits are then its own.
IN_ORDER = 10_000_000


def multiplied(a: Any, b: Any, adjacent: bool = False) -> Any:
    """``a @ b``, a matrix or a vector each; a number, for two vectors.

    ``adjacent`` says that the columns of ``b`` lie in memory as rows do, as a transpose's: ROOT
    adds those in eights, as it does a vector's elements. Floats are NumPy's to multiply.
    """
    a, b = np.asarray(a), np.asarray(b)
    work = a.size * (b.size // max(len(b), 1))
    if a.shape[-1] != b.shape[0] or work > IN_ORDER or np.float32 in (a.dtype, b.dtype):
        return a @ b  # which says what is wrong with the shapes
    if a.ndim == 1:
        made = multiply(a[None], b, adjacent)[0]
        return float(made) if b.ndim == 1 else made
    return multiply(a, b, adjacent)
