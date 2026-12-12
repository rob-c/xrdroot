"""Unfolding by singular values: the method of A. Hoecker and V. Kartvelishvili (hep-ph/9509307).

The data are first rotated and scaled until every bin has unit, independent error, and the truth
is expressed as a weight on the simulated truth, which is smoother than the truth is. The
response, times the inverse of the matrix that takes second differences, is then split into
singular values: each is how well one pattern of the truth is seen. Dividing by them would
amplify the patterns hardly seen at all, so each is damped by the size of the ``k``-th, which is
the regularisation: below ``k`` the patterns are measured, above it they are all but left out.

Its errors are taken by throwing the dice: the data within their covariance, or each element of
the response within its Poisson error, unfolded again each time.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import NamedTuple

import numpy as np

from ..random import TRandom3
from .inversion import Matrix

__all__ = ["SvdProblem", "SvdResult", "curvature_matrix", "data_toys", "response_toys", "spread"]

#: What is added to the diagonal of the matrix of differences, which has no inverse without it.
SMALL = 0.00001

#: A singular value is never taken to be less than this fraction of the largest.
LEAST = 1.0e-12


def curvature_matrix(size: int) -> Matrix:
    """The matrix that takes a vector's second differences, made invertible.

    At each end there is no neighbour to take one with, so the difference there is the first.
    """
    matrix = np.diag(np.full(size, -2.0)) + np.eye(size, k=1) + np.eye(size, k=-1)
    matrix[0, 0] = matrix[-1, -1] = -1.0
    return matrix + SMALL * np.eye(size)


class SvdResult(NamedTuple):
    """What one unfolding finds.

    ``levels`` are the data in the rotated basis, to be compared with their unit error;
    ``values`` the singular values; ``weight`` what multiplies the simulated truth to give
    ``truth``; and ``covariance`` and ``inverse`` the truth's covariance and its inverse, which
    are found separately because the covariance is regularised and the inverse is not.
    """

    truth: Matrix
    weight: Matrix
    levels: Matrix
    values: Matrix
    covariance: Matrix
    inverse: Matrix


class SvdProblem:
    """One covariance, one simulated truth and one regularisation, for any data and response."""

    def __init__(
        self, covariance: Matrix, simulated: Matrix, rank: int, normalise: bool = False
    ) -> None:
        self.simulated, self.rank, self.normalise = simulated, rank, normalise
        self.differences = curvature_matrix(len(simulated))
        self._smooth = np.linalg.inv(self.differences)
        rotation, variances, _ = np.linalg.svd(covariance)
        seen = variances > 0.0
        self._whiten = np.zeros_like(rotation)
        self._whiten[seen] = rotation.T[seen] / np.sqrt(variances[seen])[:, None]

    def solve(self, data: Matrix, response: Matrix) -> SvdResult:
        """Unfold ``data`` through ``response``, whose rows are the measured bins."""
        seen = self._whiten @ response
        rotation, values, patterns = np.linalg.svd(seen @ self._smooth)
        levels = rotation.T @ (self._whiten @ data)
        floored = np.maximum(values, values[0] * LEAST)
        damped = floored / (floored * floored + values[self.rank - 1] ** 2)
        weight = self._smooth @ patterns.T @ (levels * damped)
        # The matrix of differences is symmetric, and so its inverse stands on both sides.
        spread = (self._smooth @ patterns.T * damped**2) @ patterns @ self._smooth
        scale = np.outer(self.simulated, self.simulated)
        precision = np.divide(
            seen.T @ seen, scale, out=np.zeros_like(scale), where=scale != 0.0
        )
        result = SvdResult(
            weight * self.simulated, weight, levels, values, scale * spread, precision
        )
        return self._normalised(result) if self.normalise else result

    def _normalised(self, result: SvdResult) -> SvdResult:
        """The same with the truth's sum made one, where it has a sum to divide by."""
        total = float(result.truth.sum())
        if total <= 0.0:
            return result
        return result._replace(
            truth=result.truth / total,
            covariance=result.covariance / total / total,
            inverse=result.inverse * total * total,
        )

    def bend(self, weight: Matrix) -> float:
        """The curvature left in a weight: the squared length of its differences."""
        return float(np.sum((self.differences @ weight) ** 2))


def _upper_factor(covariance: Matrix) -> Matrix:
    """The upper Cholesky factor, with a zero row where a variance is used up."""
    size = len(covariance)
    factor = np.zeros((size, size))
    for at in range(size):
        left = covariance[at, at] - float(np.sum(factor[:at, at] ** 2))
        if left > 0.0:
            rest = covariance[at, at + 1 :] - factor[:at, at] @ factor[:at, at + 1 :]
            factor[at, at] = np.sqrt(left)
            factor[at, at + 1 :] = rest / factor[at, at]
    return factor


def data_toys(data: Matrix, covariance: Matrix, count: int, seed: int) -> Iterator[Matrix]:
    """``count`` copies of the data, each moved by a Gaussian of this covariance."""
    random, factor = TRandom3(seed), _upper_factor(covariance)
    for _ in range(count):
        throw = np.array([random.gaus(0.0, 1.0) for _ in data])
        yield data + factor.T @ throw


def response_toys(response: Matrix, count: int, seed: int) -> Iterator[Matrix]:
    """``count`` copies of the response, each of its elements a Poisson number about its own."""
    random = TRandom3(seed)
    filled = list(zip(*np.nonzero(response), strict=True))
    for _ in range(count):
        toy = response.copy()
        for at in filled:
            toy[at] = random.poisson(float(response[at]))
        yield toy


def spread(unfolded: Callable[[], Iterator[Matrix]], count: int) -> Matrix:
    """The covariance of what ``count`` toys unfold to: two passes over the same toys."""
    mean = sum(truth / count for truth in unfolded())
    total = sum(np.outer(truth - mean, truth - mean) / (count - 1) for truth in unfolded())
    return np.asarray(total)
