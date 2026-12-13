"""The inverse of a covariance: a symmetric matrix that is positive, or nearly.

An unfolding inverts four of them - the data's covariance, the curvature of the chi-squared,
the result's covariance and the sum of every error - and has to say of each whether it could
be inverted at all. A row that is zero off its diagonal is inverted by itself; rows linked only
to the rest, and not to each other, are folded into the rest (a Schur complement); what is left
is factorised by Cholesky. Where that fails, because rows depend on one another, the inverse is
the pseudo-inverse of the eigenvalues that are not zero, and the rank says how many there were.

The order matters as well as the answer: which rows are folded decides which pivots are compared
with the machine's accuracy, and so whether a covariance is called singular. The order is the
one ROOT's ``TUnfold`` takes, read off which elements are exactly zero.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple, TypeAlias

import numpy as np

__all__ = ["EPSILON", "Inverse", "Matrix", "Report", "invert", "quiet"]

Matrix: TypeAlias = "np.ndarray[Any, Any]"

#: ``(level, method, message)``: where a message goes. The engine has no error handler of its own.
Report = Callable[[str, str, str], None]

#: The smallest ratio of a pivot, or an eigenvalue, to the largest that is not taken for zero.
EPSILON = 1.0e-13

#: What rounding leaves of a pivot that is zero, as a part of the diagonal element it was and for
#: each row that was taken from it: a double's last place.
_ROUNDING = float(np.finfo(np.float64).eps)

_METHOD = "InvertMSparseSymmPos"


def quiet(level: str, method: str, message: str) -> None:
    """A :data:`Report` that says nothing."""


class Inverse(NamedTuple):
    """An inverse, and the rank of the matrix it is of: below its size, a pseudo-inverse."""

    matrix: Matrix
    rank: int


class _Order(NamedTuple):
    """The rows in the order they are eliminated: alone, then linked to the rest, then the rest."""

    alone: Matrix
    linked: Matrix
    rest: Matrix


def _emptiest_first(order: list[int], zeros: list[int], start: int, stop: int) -> None:
    """Bring the row with the most zeros among ``order[start:stop]`` to ``start``."""
    most = 0
    for at in range(start, stop):
        if zeros[order[at]] > most:
            order[start], order[at] = order[at], order[start]
            most = zeros[order[start]]


def _split(order: list[int], linked: Matrix, start: int, stop: int) -> int:
    """Move the rows after ``start`` that its row is linked to past ``stop``, and say where."""
    at = start + 1
    while at < stop:
        if linked[order[at]]:
            stop -= 1
            order[stop], order[at] = order[at], order[stop]
        else:
            at += 1
    return stop


def _elimination_order(matrix: Matrix) -> _Order:
    """Which rows are alone, which are linked only to the rest, and which are the rest."""
    present = matrix != 0.0
    zeros = [int(n) for n in (~present).sum(axis=1)]
    order, stop = list(range(len(matrix))), len(matrix)
    start = alone = 0
    diagonal = True
    while start < stop:
        _emptiest_first(order, zeros, start, stop)
        row = present[order[start]].copy()
        row[order[start]] = False
        diagonal = diagonal and not row.any()
        if diagonal:
            alone = start + 1
        else:
            stop = _split(order, row, start, stop)
        start += 1
    indices = np.array(order, dtype=int)
    return _Order(indices[:alone], indices[alone:stop], indices[stop:])


def _rounding(matrix: Matrix) -> Matrix:
    """How large a pivot of each row may be, and be nothing but what rounding left of zero."""
    return _ROUNDING * len(matrix) * np.diagonal(matrix)


def _cholesky_inverse(matrix: Matrix, epsilon: float, nothing: Matrix) -> Matrix | None:
    """The inverse from a Cholesky factor, or nothing where a pivot is as good as zero.

    The last pivot of a singular matrix is what rounding left of nothing, above zero or below it
    as the processor has it, and the factor holds its square root, which is far from as small. So
    the square is compared with ``nothing``, the rounding of the diagonal element it was before
    any row was taken from it: a matrix is singular on every machine, or on none.
    """
    try:
        factor = np.linalg.cholesky(matrix)
    except np.linalg.LinAlgError:
        return None
    pivots = np.diagonal(factor)
    if (pivots * pivots <= nothing).any() or pivots.min() / pivots.max() < epsilon * len(matrix):
        return None
    inverse = np.linalg.inv(factor)
    return np.asarray(inverse.T @ inverse)


def _bordered_inverse(matrix: Matrix, order: _Order, epsilon: float) -> Matrix | None:
    """The inverse over the linked rows and the rest, in that order, by Schur complement."""
    linked, rest = order.linked, order.rest
    pivots = matrix[linked, linked]
    if (pivots <= 0.0).any():
        return None
    border = matrix[np.ix_(rest, linked)]
    folded = -border / pivots
    folded_in = matrix[np.ix_(rest, rest)] + folded @ border.T
    lower = _cholesky_inverse(folded_in, epsilon, _rounding(matrix)[rest])
    if lower is None:
        return None
    side = lower @ folded
    upper = np.diag(1.0 / pivots) + folded.T @ side
    return np.block([[upper, side.T], [side, lower]])


def _pseudo_inverse(matrix: Matrix, epsilon: float, report: Report) -> Inverse:
    """The inverse on the eigenvectors whose eigenvalue is not zero, which are its rank."""
    report("Info", _METHOD, "cholesky-decomposition failed, try eigenvalue analysis")
    values, vectors = np.linalg.eigh(matrix)
    largest, smallest = float(values[-1]), float(values[0])
    if largest < 0.0:
        report("Error", _METHOD, f"Largest Eigenvalue is negative {largest:f}")
    elif largest > 0.0 and smallest / largest < -epsilon:
        report(
            "Error", _METHOD,
            f"Some Eigenvalues are negative (EV{len(values) - 1}/EV0={smallest / largest:g}"
            f" epsilon={epsilon:g})",
        )  # fmt: skip
    kept = values > epsilon * largest
    inverse = np.zeros_like(values)
    inverse[kept] = 1.0 / values[kept]
    return Inverse((vectors * inverse) @ vectors.T, int(kept.sum()))


def _linked_inverse(matrix: Matrix, order: _Order, epsilon: float, report: Report) -> Inverse:
    """The inverse over the rows that are linked to others at all, in the order given."""
    found = _bordered_inverse(matrix, order, epsilon)
    if found is not None:
        return Inverse(found, len(found))
    rows = np.concatenate([order.linked, order.rest])
    return _pseudo_inverse(matrix[np.ix_(rows, rows)], epsilon, report)


def invert(matrix: Matrix, epsilon: float = EPSILON, report: Report = quiet) -> Inverse:
    """The inverse of a symmetric, positive ``matrix`` - the pseudo-inverse of a singular one."""
    diagonal = np.diagonal(matrix)
    order = _elimination_order(matrix)
    alone = order.alone[diagonal[order.alone] > 0.0]
    inverse = np.zeros_like(matrix)
    inverse[alone, alone] = 1.0 / diagonal[alone]
    rank = len(alone)
    if len(order.alone) < len(matrix):
        rows = np.concatenate([order.linked, order.rest])
        linked = _linked_inverse(matrix, order, epsilon, report)
        inverse[np.ix_(rows, rows)] = linked.matrix
        rank += linked.rank
    return Inverse(inverse, rank)
