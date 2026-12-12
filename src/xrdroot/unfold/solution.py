"""The regularised least-squares solution of one unfolding, and what it depends on.

A measurement ``y`` with covariance ``V`` is the truth ``x`` seen through a response matrix
``A``. The truth is found where

    (y - A x)' V^-1 (y - A x)  +  tau^2 |L (x - s x0)|^2

is least: the first term is the data's chi-squared, the second holds ``x`` near a bias ``s x0``
in the sense of the conditions ``L``, with the strength ``tau``. Where the area is to be kept, a
Lagrange multiplier makes the folded-back ``A x`` sum to what ``y`` sums to (S. Schmitt, "TUnfold,
an algorithm for correcting migration effects in high energy physics", JINST 7 (2012) T10003).

The solution is linear in ``y``, so its derivative ``dx/dy`` carries the data's covariance to
the result's. The derivative with respect to each element of ``A``, which carries the response
matrix's own errors, is kept as two matrices and two vectors: changing ``A`` by ``D`` changes
``x`` by ``M0 D' z0 - M1 D z1`` (equations 41 and 42 there).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from .inversion import EPSILON, Matrix, Report, invert, quiet

__all__ = ["Problem", "Solution"]


@dataclass
class Problem:
    """What an unfolding is asked: the response, the data, the conditions and the bias."""

    response: Matrix
    conditions: Matrix
    data: Matrix
    covariance: Matrix
    weight: Matrix
    bias: Matrix
    bias_scale: float = 0.0
    keep_area: bool = True
    epsilon: float = EPSILON
    report: Report = quiet

    @cached_property
    def weighted(self) -> Matrix:
        """``A' V^-1``: the data's weight, as the truth sees it."""
        return self.response.T @ self.weight

    @cached_property
    def curvature(self) -> Matrix:
        """``A' V^-1 A``: half the chi-squared's second derivative, before regularisation."""
        return self.weighted @ self.response

    @cached_property
    def penalty(self) -> Matrix:
        """``L' L``: half the second derivative of the conditions' squared length."""
        return self.conditions.T @ self.conditions

    @cached_property
    def pull(self) -> Matrix:
        """``A' V^-1 y``: where the data alone pulls the truth."""
        return self.weighted @ self.data

    @cached_property
    def reach(self) -> Matrix:
        """The efficiency of each truth bin: the part of it that is measured at all."""
        return self.response.sum(axis=0)

    def solve(self, tau_squared: float) -> Solution:
        """The truth, regularised with the square ``tau_squared`` of the strength."""
        return Solution(self, tau_squared)


@dataclass
class Solution:
    """The truth found, its covariance, and how it would move with what was given."""

    problem: Problem
    tau_squared: float
    truth: Matrix = field(init=False)
    #: The inverse of the curvature, before the area is kept.
    spread: Matrix = field(init=False)
    #: ``dx/dy``: one row for each truth bin.
    by_data: Matrix = field(init=False)
    _multiplier: float = field(init=False, default=0.0)
    _share: float = field(init=False, default=0.0)
    _lift: Matrix = field(init=False)

    def __post_init__(self) -> None:
        asked = self.problem
        self.spread = self._inverted(self.inverse_spread, "matrix E")
        pull = asked.pull
        if asked.bias_scale != 0.0:
            pull = pull + self.tau_squared * asked.bias_scale * (asked.penalty @ asked.bias)
        self.truth = self.spread @ pull
        self.by_data = self.spread @ asked.weighted
        if asked.keep_area:
            self._keep_area()

    def _inverted(self, matrix: Matrix, what: str) -> Matrix:
        """The inverse of ``matrix``, and a warning where it has not the rank it should."""
        asked = self.problem
        found = invert(matrix, asked.epsilon, asked.report)
        if found.rank != len(matrix):
            verb = "is " if what != "matrix E" else ""
            asked.report(
                "Warning", "DoUnfold", f"rank of {what} {verb}{found.rank} expect {len(matrix)}"
            )
        return found.matrix

    def _keep_area(self) -> None:
        """Move the solution along the constraint until what is folded back has the data's sum."""
        reach = self.problem.reach
        self._lift = self.spread @ reach
        self._share = float(1.0 / (reach @ self._lift))
        missing = self.problem.data.sum() - reach @ self.truth
        self._multiplier = float(missing * self._share)
        self.truth = self.truth + self._multiplier * self._lift
        self.by_data = self.by_data + np.outer(
            self._lift, self._share * (1.0 - reach @ self.by_data)
        )

    @cached_property
    def inverse_spread(self) -> Matrix:
        """Half the second derivative of what was minimised."""
        return self.problem.curvature + self.tau_squared * self.problem.penalty

    @cached_property
    def covariance(self) -> Matrix:
        """The truth's covariance, from the data's alone."""
        return self.by_data @ self.problem.covariance @ self.by_data.T

    @cached_property
    def inverse_covariance(self) -> Matrix:
        """The inverse of :attr:`covariance`, which the correlations are read from."""
        return self._inverted(self.covariance, "output covariance")

    @cached_property
    def folded(self) -> Matrix:
        """``A x``: the truth folded back, to be compared with the data."""
        return self.problem.response @ self.truth

    @cached_property
    def _residual(self) -> Matrix:
        return self.problem.data - self.folded

    @cached_property
    def _weighted_residual(self) -> Matrix:
        return self.problem.weight @ self._residual

    @cached_property
    def chi2(self) -> float:
        """The data's chi-squared, without the regularisation's."""
        return float(self._weighted_residual @ self._residual)

    @cached_property
    def _penalised(self) -> Matrix:
        asked = self.problem
        return asked.penalty @ (asked.bias_scale * asked.bias - self.truth)

    @cached_property
    def penalty(self) -> float:
        """``|L (x - s x0)|^2``: the conditions' squared length, not yet times ``tau^2``."""
        asked = self.problem
        return float(self._penalised @ (asked.bias_scale * asked.bias - self.truth))

    @cached_property
    def by_tau_squared(self) -> Matrix:
        """The derivative of the truth with respect to the square of the strength."""
        moved = self.spread @ self._penalised
        if self.problem.keep_area:
            moved = moved - (self.problem.reach @ moved) * self._share * self._lift
        return np.asarray(moved)

    @cached_property
    def by_response(self) -> tuple[Matrix, Matrix, Matrix, Matrix]:
        """``M0``, ``M1``, ``z0`` and ``z1``: the derivative with respect to the response."""
        first = self.spread
        if self.problem.keep_area:
            first = first - self._share * np.outer(self._lift, self._lift)
        return first, self.by_data, self._weighted_residual + self._multiplier, self.truth

    @cached_property
    def freedom(self) -> float:
        """The effective number of parameters: the trace of ``A dx/dy``."""
        return float(np.sum(self.problem.response * self.by_data.T))

    @cached_property
    def correlations(self) -> tuple[float, float]:
        """The largest and the mean global correlation of the truth bins.

        The mean is over the bins that are correlated at all, and ``-1`` where none is.
        """
        product = np.diagonal(self.inverse_covariance) * np.diagonal(self.covariance)
        squared = 1.0 - 1.0 / product[np.diagonal(self.covariance) != 0.0]
        positive = squared[squared > 0.0]
        if not len(positive):
            return 0.0, -1.0
        return float(np.sqrt(positive.max())), float(np.sqrt(positive).mean())
