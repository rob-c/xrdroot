"""One measurement being unfolded: its response, its data and their errors, and the result.

This is what ties the rest together. The response matrix is given once; the data, the
backgrounds and the other sources of error come one at a time, in any order; and unfolding is
done again and again while a strength of the regularisation is looked for. Everything a result
depends on is kept here, and what follows from it is worked out when it is first asked for.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import cached_property
from typing import NamedTuple

import numpy as np

from .inversion import EPSILON, Matrix, Report, invert, quiet
from .response import Conditions, Response
from .solution import Problem, Solution
from .systematics import Background, correlated_shift, folded_response, uncorrelated

__all__ = ["Data", "Errors", "Measurement"]

#: What a failure to constrain a truth bin adds to the code :meth:`Measurement.set_data` returns.
UNCONSTRAINED = 10000


class Data(NamedTuple):
    """What was measured: the bins, their covariance, and its inverse where that was given."""

    values: Matrix
    covariance: Matrix
    weight: Matrix | None = None


class Errors:
    """The errors of one solution that are not its data's, each carried to the truth."""

    def __init__(self, owner: Measurement, solution: Solution) -> None:
        self._owner, self._solution = owner, solution
        self._response = owner.response.matrix

    @cached_property
    def _folded(self) -> tuple[Matrix, Matrix, Matrix, Matrix]:
        return folded_response(self._response, self._solution.by_response)

    @cached_property
    def statistical(self) -> Matrix | None:
        """The truth's covariance from the response matrix's statistical errors."""
        errors = self._owner.response.errors
        if errors is None:
            return None
        return uncorrelated(self._response, errors, self._solution.by_response)

    @cached_property
    def shifts(self) -> dict[str, Matrix]:
        """How far each systematic source moves the truth."""
        derivative = self._solution.by_response
        return {name: correlated_shift(change, derivative)
                for name, change in self._owner.systematics.items()}  # fmt: skip

    @property
    def strength(self) -> Matrix | None:
        """How far the truth moves for the error of the regularisation's strength."""
        if not self._owner.tau_error > 0.0:
            return None
        scale = 2.0 * math.sqrt(self._solution.tau_squared) * self._owner.tau_error
        return scale * self._solution.by_tau_squared

    def truth(self) -> Matrix:
        """The truth's covariance, every source included."""
        total = self._solution.covariance.copy()
        if self.statistical is not None:
            total += self.statistical
        moved = [*self.shifts.values(), *([] if self.strength is None else [self.strength])]
        return total + sum((np.outer(shift, shift) for shift in moved), np.zeros_like(total))

    def folded(self) -> Matrix:
        """The covariance of the data less the folded-back truth, every source included."""
        errors, total = self._owner.response.errors, self._owner.problem.covariance.copy()
        if errors is not None:
            total += uncorrelated(self._response, errors, self._folded)
        moved = [correlated_shift(change, self._folded)
                 for change in self._owner.systematics.values()]  # fmt: skip
        if self.strength is not None:
            moved.append(self._response @ self.strength)
        return total + sum((np.outer(shift, shift) for shift in moved), np.zeros_like(total))

    def chi2(self) -> float:
        """The chi-squared of the folded-back truth, every source included."""
        weight = invert(self.folded(), self._owner.epsilon, self._owner.report).matrix
        left = self._owner.problem.data - self._solution.folded
        return float(left @ weight @ left)


class Measurement:
    """A response matrix and everything given since, unfolded as often as asked."""

    def __init__(self, response: Response, keep_area: bool = True, report: Report = quiet) -> None:
        self.response, self.report = response, report
        #: A truth bin, by its number in the histogram, as messages name it.
        self.name_of: Callable[[int], str] = "#{}".format
        self.keep_area = keep_area
        self.conditions = Conditions(response, report)
        self.bias = response.totals.copy()
        self.bias_scale = 0.0
        self.epsilon = EPSILON
        self.tau_error = 0.0
        #: How the response matrix changes for each systematic source, by its name.
        self.systematics: dict[str, Matrix] = {}
        self.backgrounds: dict[str, Background] = {}
        self.given: Data | None = None
        #: The degrees of freedom: measured bins that are independent, less truth bins.
        self.freedom = 0
        self._ignored = 0
        self._weight: Matrix | None = None
        self._errors: Errors | None = None
        self.solution: Solution | None = None

    # - what is given

    def set_bias(self, bias: Matrix) -> None:
        """The truth the regularisation holds the result to, by histogram bin."""
        self.bias = bias[self.response.bins]

    def set_constraint(self, keep_area: bool) -> None:
        """Whether what is folded back has to sum to what the data do."""
        if keep_area != self.keep_area:
            self.solution = None
        self.keep_area = keep_area

    def set_data(self, values: Matrix, variances: Matrix, bias_scale: float = 0.0,
                 zero_weight: float = 0.0) -> int:  # fmt: skip
        """Data whose bins are independent; a bin without an error has ``zero_weight``'s.

        The code returned counts the bins without an error, and ten thousand for each truth
        bin that no measured bin with an error is sensitive to.
        """
        empty = variances <= 0.0
        count = int(empty.sum())
        if zero_weight > 0.0:
            variances = np.where(empty, 1.0 / (zero_weight * zero_weight), variances)
            self._say_empty(count, f" 1/error set to {zero_weight:f}.")
        else:
            variances = np.where(empty, 0.0, variances)
            self._say_empty(count, " and {} ignored.")
        self._start(Data(values, np.diag(variances)), bias_scale)
        self._ignored = count if zero_weight <= 0.0 and count else self._ignored
        return count + self._unconstrained(zero_weight <= 0.0)

    def set_correlated_data(self, values: Matrix, covariance: Matrix, bias_scale: float = 0.0,
                            weight: Matrix | None = None) -> int:  # fmt: skip
        """Data with a covariance, and its inverse if that is better known than by inverting."""
        empty = np.diagonal(covariance) <= 0.0
        count = int(empty.sum())
        if weight is not None:
            self.report("Warning", "SetInput",
                        "inverse of input covariance is taken from user input")  # fmt: skip
        elif (covariance[empty] != 0.0).any():
            self.report("Error", "SetInput",
                        "input covariance has elements C(X,Y)!=nullptr where V(X)==0")  # fmt: skip
        used = covariance.copy()
        used[empty] = used[:, empty] = 0.0
        self._say_empty(count, " and {} ignored.")
        self._start(Data(values, used, weight), bias_scale)
        self._ignored = count or self._ignored
        return count + self._unconstrained(True)

    def _start(self, data: Data, bias_scale: float) -> None:
        """Take new data, and forget what followed from the last."""
        self.given, self.bias_scale = data, bias_scale
        self._weight, self.freedom, self.solution = data.weight, 0, None
        self._subtract()

    def _say_empty(self, count: int, then: str) -> None:
        """Warn of bins without an error, and say what becomes of them."""
        if not count:
            return
        one = count == 1
        which = "One input bin has" if one else f"{count}/{self.response.measured} input bins have"
        self.report("Warning", "SetInput",
                    f"{which} zero error,{then.format('is' if one else 'are')}")  # fmt: skip

    def _unconstrained(self, by_name: bool) -> int:
        """Name the truth bins that no bin with an error is sensitive to."""
        assert self.given is not None
        usable = np.diagonal(self.given.covariance) > 0.0
        blind = np.flatnonzero(~(self.response.matrix[usable] != 0.0).any(axis=0))
        if not len(blind):
            return 0
        for at in blind if by_name else ():
            self.report("Warning", "SetInput", "no data to constrain output bin "
                        f"{self.name_of(int(self.response.bins[at]))}")  # fmt: skip
        which = (f"One output bin [{blind[0]}] is" if len(blind) == 1
                 else f"{len(blind)}/{self.response.truths} output bins are")  # fmt: skip
        self.report("Error", "SetInput", f"{which} not constrained by any data.")
        return UNCONSTRAINED * len(blind)

    def add_background(self, name: str, source: Background) -> None:
        """Subtract a source from the data, those given or those still to come."""
        self.backgrounds[name] = source
        if self.given is None:
            self.report("Info", "SubtractBackground",
                        "Background subtraction prior to setting input data")  # fmt: skip
        else:
            self._subtract()

    def _subtract(self) -> None:
        """The data less every background, with their errors added to the bins that are used."""
        assert self.given is not None
        values, covariance = self.given.values.copy(), self.given.covariance.copy()
        if self.backgrounds and self._weight is not None:
            self.report("Warning", "DoBackgroundSubtraction", "inverse error matrix from user "
                        "input, not corrected for background")  # fmt: skip
        used = (covariance > 0.0).any(axis=0)
        for source in self.backgrounds.values():
            values -= source.amount
            covariance += source.covariance() * np.outer(used, used)
        self.values, self.covariance = values, covariance

    # - unfolding

    @property
    def problem(self) -> Problem:
        """What the last unfolding was asked."""
        return self.result.problem

    @property
    def result(self) -> Solution:
        """The last unfolding."""
        if self.solution is None:
            raise ValueError(
                "there is no unfolded result yet: give the data with SetInput and call DoUnfold "
                "or one of the scans first"
            )
        return self.solution

    @property
    def errors(self) -> Errors:
        """The errors of the last unfolding beyond its data's."""
        if self._errors is None:
            self._errors = Errors(self, self.result)
        return self._errors

    def set_tau_error(self, error: float) -> None:
        """The error of the regularisation's strength."""
        self.tau_error = error

    def add_systematic(self, name: str, change: Matrix) -> None:
        """One more source of error of the response matrix: how it changes the matrix."""
        self.systematics[name] = change
        self._errors = None

    def weight(self) -> Matrix:
        """The inverse of the data's covariance, inverted the first time it is needed."""
        if self._weight is None:
            found = invert(self.covariance, self.epsilon, self.report)
            self._weight = found.matrix
            self._count_freedom(found.rank)
        return self._weight

    def _count_freedom(self, rank: int) -> None:
        """The degrees of freedom ``rank`` independent bins leave, and whether they are enough."""
        method, truths = "GetInputInverseEmatrix", self.response.truths
        self.freedom = rank - truths
        if rank < self.response.measured - self._ignored:
            self.report("Warning", method, f"input covariance matrix has rank {rank} expect "
                                           f"{self.response.measured}")  # fmt: skip
        if self.freedom < 0:
            self.report("Error", method, f"number of parameters {truths} > {rank} (rank of input "
                                         "covariance). Problem can not be solved")  # fmt: skip
        elif self.freedom == 0:
            self.report("Warning", method, f"number of parameters {truths} = input rank {rank}. "
                                           "Problem is ill posed")  # fmt: skip

    def unfold(self, tau: float) -> Solution:
        """Unfold with the strength ``tau``."""
        fresh = self._weight is None
        weight = self.weight()
        if fresh and self.keep_area:
            self.freedom -= 1
        asked = Problem(
            self.response.matrix, self.conditions.matrix, self.values, self.covariance, weight,
            self.bias, self.bias_scale, self.keep_area, self.epsilon, self.report,
        )  # fmt: skip
        self._errors = None
        self.solution = asked.solve(tau * tau)
        return self.solution
