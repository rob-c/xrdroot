"""Matrix algorithms with ROOT's own signs and last digits, from the standalone ``pymaths``."""

from __future__ import annotations

from typing import Any

import numpy as np
from pymaths.linalg import (
    LARGEST,
    Factors,
    PrincipalComponents,
    Singular,
    decompose_lu,
    decompose_svd,
    diagonal_product,
    eigen_symmetric,
    invert_cramer,
    invert_lu,
    multiply,
    solve_lu,
)

__all__ = [
    "LARGEST",
    "Factors",
    "PrincipalComponents",
    "Singular",
    "decompose_lu",
    "decompose_svd",
    "diagonal_product",
    "eigen_symmetric",
    "invert_cramer",
    "invert_lu",
    "multiply",
    "product",
    "solve_lu",
]


def product(left: Any, right: Any, adjacent: bool = False) -> Any:
    """``left @ right`` summed in ROOT's order where both are of doubles; of floats, or where
    the shapes do not fit, as NumPy multiplies them and refuses to."""
    if left.dtype != np.float64 or right.dtype != np.float64 or left.shape[-1] != len(right):
        return left @ right
    return multiply(left, right, adjacent)
