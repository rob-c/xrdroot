"""Unfolding by iteration: expectation maximisation, which D'Agostini's method is a case of.

Starting from the simulated truth, each step folds the present truth, compares it with the data,
and shares each measured bin's ratio out among the truth bins it came from. Stopped early, the
result is still near where it started, which is the regularisation; left to run, it goes to the
likelihood's maximum and oscillates. The derivative with respect to the data is carried along
step by step, because the iteration is not linear in them, and from it come the covariance and
the effective number of parameters that the unbiased risk estimate - the number of steps is
chosen by it - needs.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np

from .inversion import Matrix, Report

__all__ = ["Iteration", "Steps"]


class Steps(NamedTuple):
    """A scan over the number of steps: for each, its risk and the risk's two parts."""

    steps: list[int]
    risks: list[float]
    freedoms: list[float]
    deviances: list[float]


class Iteration:
    """The truth after some number of steps, from ``-1`` for the simulated truth itself."""

    def __init__(self, response: Matrix, simulated: Matrix) -> None:
        self.response, self.simulated = response, simulated
        self.reach = response.sum(axis=0)
        self.data = np.zeros(len(response))
        self.background = np.zeros(len(response))
        self.scale = 1.0
        self.restart()

    def restart(self) -> None:
        """Back to the simulated truth, scaled as asked."""
        self.step = -1
        self.truth = self.scale * self.simulated
        self.by_data = np.zeros((len(self.truth), len(self.data)))

    def run_to(self, step: int) -> None:
        """Iterate up to ``step``, from the start if it is already past."""
        if step < self.step:
            self.restart()
        while self.step < step:
            self._iterate()

    def folded(self) -> Matrix:
        """What the present truth would be measured as, the background included."""
        return self.response @ self.truth + self.background

    def _iterate(self) -> None:
        expected = self.folded()
        ratio = self.data / expected
        moved = np.diag(1.0 / expected) - (ratio / expected)[:, None] * (
            self.response @ self.by_data
        )
        seen = self.reach > 0.0
        reach = np.where(seen, self.reach, 1.0)
        factor = np.where(seen, (self.response.T @ ratio) / reach, 1.0)
        change = (self.truth / reach)[:, None] * (self.response.T @ moved)
        self.by_data = factor[:, None] * self.by_data + np.where(seen[:, None], change, 0.0)
        self.truth = self.truth * factor
        self.step += 1

    def deviance(self) -> float:
        """Twice the logarithm of how much likelier the data are at themselves than as folded."""
        expected = self.folded()
        counted = self.data > 0.0
        n, mean = self.data[counted], expected[counted]
        empty = expected[~counted]
        return float(
            np.sum(2.0 * (mean - n - n * np.log(mean / n))) + 2.0 * np.sum(empty[empty > 0.0])
        )

    def freedom(self) -> float:
        """The effective number of parameters: the trace of the folded derivative."""
        return float(np.sum(self.response * self.by_data.T))

    def risk(self) -> float:
        """Stein's unbiased risk estimate."""
        return self.deviance() + 2.0 * self.freedom()

    def scan(self, most: int, report: Report) -> Steps:
        """Try every number of steps up to ``most``, and stay at the one of least risk."""
        self.restart()
        found = Steps([], [], [], [])
        best = (self.risk(), self.step, self.truth, self.by_data)
        while True:
            risk, freedom, deviance = self.risk(), self.freedom(), self.deviance()
            found.steps.append(self.step)
            found.risks.append(risk)
            found.freedoms.append(freedom)
            found.deviances.append(deviance)
            text = f"step={self.step} SURE={risk:f} DF={freedom:f} deviance={deviance:f}"
            report("Info", "TUnfoldIterativeEM::ScanSURE", text)
            if risk < best[0]:
                best = (risk, self.step, self.truth, self.by_data)
            if self.step >= most:
                break
            self.run_to(self.step + 1)
        _, self.step, self.truth, self.by_data = best
        return found
