"""The errors of an unfolding that are not the data's own.

The response matrix comes from a simulation, so it has errors: the statistical ones of the
events it was filled with, which are independent from bin to bin, and the systematic ones,
each a whole other matrix - a different model, a shifted energy scale. The backgrounds that were
subtracted have an uncertainty too, partly independent and partly a common scale, and so has the
strength of the regularisation. Each is carried to the truth by the derivatives a
:class:`~xrdroot.unfold.solution.Solution` keeps.

What is independent has to be followed element by element of the matrix, normalisation included:
a truth bin's row sums to its efficiency over the same events, so moving one element moves the
others. That sum is written out below in the two orders in which the matrix's elements enter.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .inversion import Matrix

__all__ = ["Background", "MatrixErrors", "correlated_shift", "folded_response", "uncorrelated"]


@dataclass(frozen=True)
class MatrixErrors:
    """The response matrix's statistical errors, as fractions of each truth bin's events.

    ``elements`` holds each element's variance and ``totals`` that of each truth bin's sum, what
    was not reconstructed included.
    """

    elements: Matrix
    totals: Matrix


@dataclass(frozen=True)
class Background:
    """A background source: what is subtracted, its independent variance, and its common error."""

    amount: Matrix
    variance: Matrix
    scale_error: Matrix

    def covariance(self) -> Matrix:
        """What subtracting this source adds to the data's covariance."""
        return np.diag(self.variance) + np.outer(self.scale_error, self.scale_error)


#: ``M0``, ``M1``, ``z0`` and ``z1``: how a quantity moves with the response matrix.
Derivative = tuple[Matrix, Matrix, Matrix, Matrix]


def folded_response(response: Matrix, derivative: Derivative) -> Derivative:
    """The derivative of the folded-back truth, where ``derivative`` is the truth's own."""
    first, second, z0, z1 = derivative
    return response @ first, response @ second - np.eye(len(response)), z0, z1


def uncorrelated(response: Matrix, errors: MatrixErrors, derivative: Derivative) -> Matrix:
    """The covariance from the independent errors of the response matrix's elements.

    With ``F`` the change when a truth bin's normalisation moves and ``G`` the same weighted with
    each element's variance, the normalisation contributes ``F t F' - F G' - G F'`` and the
    elements themselves the square of their own derivative.
    """
    first, second, z0, z1 = derivative
    elements = errors.elements
    whole = first * (response.T @ z0) - (second @ response) * z1
    weighted = first * (elements.T @ z0) - (second @ elements) * z1
    crossed = whole @ weighted.T
    mixed = second @ ((first @ (elements * z1).T) * z0).T
    return np.asarray(
        (whole * errors.totals) @ whole.T - crossed - crossed.T
        + (first * (elements.T @ (z0 * z0))) @ first.T
        + (second * (elements @ (z1 * z1))) @ second.T
        - mixed - mixed.T
    )  # fmt: skip


def correlated_shift(change: Matrix, derivative: Derivative) -> Matrix:
    """How far the truth moves when the whole response matrix changes by ``change``."""
    first, second, z0, z1 = derivative
    return np.asarray(first @ (change.T @ z0) - second @ (change @ z1))
