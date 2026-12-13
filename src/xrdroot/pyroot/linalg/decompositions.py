"""ROOT's matrix decompositions - LU, Cholesky, Bunch-Kaufman, SVD, Householder QR - on NumPy.

``TDecompLU lu(A)`` decomposes ``A``; ``lu.Solve(b)`` solves ``A x = b`` in
place, ``lu.Solve(b, ok)`` hands the solution back and says in ``ok``
whether there was one, ``lu.Invert()`` is the inverse and ``lu.Det(d1,
d2)`` the determinant as ``d1 * 2**d2``. The factors of ``LU``, of Cholesky's and of the
singular values are by ROOT's own algorithms, to the signs and the last digits; the others
are LAPACK's, through NumPy. An SVD of a matrix with more rows than columns solves in
the least-squares sense, and its inverse is the pseudo-inverse.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pymaths.linalg import (
    decompose_cholesky,
    decompose_svd,
    diagonal_product,
    solve_cholesky,
    solve_lu,
)

from ..core.objects import TObject
from ..products import multiplied
from ..vectors import TVectorD
from .matrices import TOLERANCE, TMatrixD, TMatrixDSym, TMatrixT, crout, hand_back, values_of

__all__ = ["TDecompLU", "TDecompChol", "TDecompBK", "TDecompSVD", "TDecompQRH", "NormalEqn"]


class _Decomp(TObject):
    """What every decomposition does: decompose, solve, invert, and give the determinant."""

    def __init__(self, matrix: Any = None, tol: Any = None) -> None:
        super().__init__()
        self._a = np.zeros((0, 0)) if matrix is None else values_of(matrix).copy()
        self._tol = float(tol or TOLERANCE)
        self._done = False

    def SetMatrix(self, matrix: Any) -> None:
        self._a, self._done = values_of(matrix).copy(), False

    def GetNrows(self) -> int:
        return int(self._a.shape[0])

    def GetNcols(self) -> int:
        return int(self._a.shape[1])

    def Decompose(self) -> bool:
        """``Decompose()``: the factors made - ``false`` for a matrix that has none."""
        try:
            self._factor()
        except np.linalg.LinAlgError:
            return False
        self._done = True
        return True

    def _ready(self) -> None:
        if not self._done and not self.Decompose():
            raise np.linalg.LinAlgError(f"{type(self).__name__}: the matrix cannot be decomposed")

    def _factor(self) -> None:
        np.linalg.inv(self._a)  # a square matrix with an inverse decomposes

    def _solved(self, b: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        return np.linalg.solve(self._a, b)

    def _inverse(self) -> np.ndarray[Any, Any]:
        return np.linalg.inv(self._a)

    def _det(self) -> float:
        return float(np.linalg.det(self._a))

    def _parts(self) -> tuple[float, float]:
        """The determinant as a mantissa and a power of two."""
        return diagonal_product([self._det()], 0.0)

    def Solve(self, b: Any, ok: Any = None) -> Any:
        """``Solve(b)``: ``b`` made the solution, true if there was one; ``Solve(b, ok)``: the
        solution, ``b`` left as it was, and ``ok`` whether there was one - without one, what
        is handed back is ``b`` again."""
        try:
            self._ready()
            found = self._solved(values_of(b))
        except np.linalg.LinAlgError:
            hand_back(ok, False)
            return TVectorD(values_of(b)) if ok is not None else False
        hand_back(ok, True)
        if ok is not None:
            return TVectorD(found)
        b._assign(found)
        return True

    def Invert(self, inverse: Any = None) -> Any:
        """``Invert()``: the inverse; ``Invert(m)``: ``m`` made the inverse, true if it was."""
        self._ready()
        found = self._inverse()
        if inverse is None:
            return self._made(found)
        inverse._assign(found)
        return True

    def _made(self, values: np.ndarray[Any, Any]) -> TMatrixT:
        return TMatrixD(values)

    def Det(self, d1: Any = None, d2: Any = None) -> float:
        """``Det(d1, d2)``: the determinant as ``d1 * 2**d2``, ``d1`` less than one."""
        self._ready()
        mantissa, exponent = self._parts()
        hand_back(d1, mantissa)
        hand_back(d2, exponent)
        return float(mantissa * 2.0**exponent)

    def Condition(self) -> float:
        """The condition number in the 1-norm, which ROOT's ``GetCondition`` estimates."""
        return float(np.linalg.cond(self._a, 1))

    GetCondition = Condition


class TDecompLU(_Decomp):
    """``TDecompLU``: ``P A = L U`` with partial pivoting, the factors kept as ROOT keeps them -
    ``L`` below the diagonal, its ones understood, and ``U`` on and above it."""

    def _factor(self) -> None:
        self._factors = crout(self._a, self._tol)

    def _solved(self, b: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        if float(np.abs(np.diag(self._factors.lu)).min()) < self._tol:
            raise np.linalg.LinAlgError("TDecompLU: the matrix is singular to the tolerance")
        return np.asarray(solve_lu(self._factors, b))

    def _inverse(self) -> np.ndarray[Any, Any]:
        return self._solved(np.eye(len(self._a)))

    def _parts(self) -> tuple[float, float]:
        d1, d2 = diagonal_product(np.diag(self._factors.lu), self._tol)
        return d1 * self._factors.sign, d2

    def GetLU(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._factors.lu)


class TDecompChol(_Decomp):
    """``TDecompChol``: ``A = U^T U`` of a symmetric positive-definite matrix."""

    def _factor(self) -> None:
        self._u = decompose_cholesky(self._a)

    def _solved(self, b: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        if float(np.diag(self._u).min()) < self._tol:
            raise np.linalg.LinAlgError("TDecompChol: the matrix is singular to the tolerance")
        return np.asarray(solve_cholesky(self._u, b))

    def _inverse(self) -> np.ndarray[Any, Any]:
        return self._solved(np.eye(len(self._a)))

    def _parts(self) -> tuple[float, float]:
        """The product of ``U``'s diagonal, squared."""
        d1, d2 = diagonal_product(np.diag(self._u), self._tol)
        return d1 * d1, d2 + d2

    def GetU(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._u)

    def _made(self, values: np.ndarray[Any, Any]) -> TMatrixT:
        return TMatrixDSym(values)


class TDecompBK(_Decomp):
    """``TDecompBK``: Bunch-Kaufman's decomposition of a symmetric, perhaps indefinite, matrix."""

    def _made(self, values: np.ndarray[Any, Any]) -> TMatrixT:
        return TMatrixDSym(values)


class TDecompSVD(_Decomp):
    """``TDecompSVD``: ``A = U S V^T`` of a matrix with at least as many rows as columns."""

    def _factor(self) -> None:
        self._u, self._sig, self._v = decompose_svd(self._a)

    def _solved(self, b: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        """``V S^-1 U^T b``, a singular value that is nought beside the largest left out."""
        sizes = self._sig.reshape(-1, *[1] * (b.ndim - 1))
        along = multiplied(self._u[:, : len(sizes)].T, b, adjacent=True)
        kept = np.divide(along, sizes, out=np.zeros(along.shape),
                         where=sizes > self._sig[0] * self._tol)  # fmt: skip
        return np.asarray(multiplied(self._v, kept, adjacent=True))

    def _inverse(self) -> np.ndarray[Any, Any]:
        """The pseudo-inverse, the inverse of a square matrix."""
        return self._solved(np.eye(len(self._u)))

    def _parts(self) -> tuple[float, float]:
        """The product of the singular values, as ROOT's ``TDecompSVD::Det`` takes it."""
        return diagonal_product(self._sig, self._tol)

    def GetU(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._u)

    def GetV(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._v)

    def GetSig(self) -> TVectorD:
        self._ready()
        return TVectorD(self._sig)


class TDecompQRH(_Decomp):
    """``TDecompQRH``: ``A = Q R`` by Householder reflections, ``R`` upper triangular."""

    def _factor(self) -> None:
        self._q, self._r = np.linalg.qr(self._a)

    def _solved(self, b: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
        return np.linalg.solve(self._r, self._q.T @ b)

    def _inverse(self) -> np.ndarray[Any, Any]:
        return np.linalg.solve(self._r, self._q.T)

    def _det(self) -> float:
        return float(np.prod(np.diag(self._r)) * np.linalg.det(self._q))

    def GetOrthogonalMatrix(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._q)

    GetQ = GetOrthogonalMatrix

    def GetR(self) -> TMatrixT:
        self._ready()
        return TMatrixD(self._r)


def NormalEqn(a: Any, b: Any, std: Any = None) -> TVectorD:
    """``NormalEqn(A, b[, sigma])``: the ``x`` that minimises ``|W (A x - b)|``, ``W`` the
    inverse errors."""
    design, target = values_of(a), values_of(b)
    weights = np.ones(len(target)) if std is None else 1.0 / values_of(std) ** 2
    normal = design.T @ (weights[:, None] * design)
    return TVectorD(np.linalg.solve(normal, design.T @ (weights * target)))
