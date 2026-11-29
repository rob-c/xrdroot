"""``pyfumili``: Fumili - Minuit's quadratic-method minimiser - in pure Python.

Fumili minimises a sum of squares by **linearising the model once per iteration** and
taking the exact minimum of the resulting quadratic. For residuals ``r_i(a) = (f_i(a) -
y_i) / sigma_i`` the chi-square is ``sum r_i^2``, the gradient is ``2 J'r`` and the
Hessian is ``2 J'J`` (the *Gauss-Newton* form, which drops the second derivative of the
model), so one step solves

    (J'J) da = -J'r

and the covariance at the minimum is ``(J'J)^-1`` in ``up`` units. That is Fumili: no line
search and no metric to update, which is why it is the fastest of Minuit's methods on a
chi-square and the one ROOT's ``TFumili`` and Minuit2's ``FumiliMinimizer`` are.

What is here is that method, plus the ``TFumili``-shaped class whose ``SetFCN``/``SetPar``/
``Eval``/``GetMinimum``/``GetErrors`` names a ROOT macro calls. The numbers are checked
against the closed-form least-squares answer and against :mod:`pyminuit2`'s MIGRAD, which
is itself pinned against ROOT's compiled Minuit2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

__all__ = ["Fumili", "TFumili", "Fit", "JACOBIAN_STEP"]

#: The relative step a residual's derivative is taken at, per parameter.
JACOBIAN_STEP = 1e-6


@dataclass
class Fit:
    """What Fumili found: the parameters, the errors, the covariance and the chi-square."""

    values: list[float] = field(default_factory=list)
    errors: list[float] = field(default_factory=list)
    covariance: list[list[float]] = field(default_factory=list)
    fval: float = 0.0
    nfev: int = 0
    is_valid: bool = False


def _inverse(matrix: list[list[float]]) -> list[list[float]] | None:
    """The inverse by Gauss-Jordan elimination with partial pivoting, or nothing if singular."""
    size = len(matrix)
    work = [list(row) + [1.0 if at == column else 0.0 for column in range(size)]
            for at, row in enumerate(matrix)]  # fmt: skip
    for pivot in range(size):
        if not _pivotal(work, pivot):
            return None
        _reduced(work, pivot)
    return [row[size:] for row in work]


def _pivotal(work: list[list[float]], pivot: int) -> bool:
    """Put the largest entry of ``pivot``'s column on the diagonal, and say whether it is usable."""
    size = len(work)
    chosen = max(range(pivot, size), key=lambda row: abs(work[row][pivot]))
    if abs(work[chosen][pivot]) < 1e-300:
        return False
    work[pivot], work[chosen] = work[chosen], work[pivot]
    return True


def _reduced(work: list[list[float]], pivot: int) -> None:
    """Scale ``pivot``'s row to one there, then clear that column out of every other row."""
    leading = work[pivot][pivot]
    work[pivot] = [entry / leading for entry in work[pivot]]
    for row in range(len(work)):
        if row == pivot:
            continue
        factor = work[row][pivot]
        if factor:
            work[row] = [entry - factor * other
                         for entry, other in zip(work[row], work[pivot], strict=True)]


def _solved(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    """``matrix x = vector`` by the same elimination, or nothing if there is no answer."""
    inverse = _inverse(matrix)
    if inverse is None:
        return None
    return [sum(row[column] * vector[column] for column in range(len(vector)))
            for row in inverse]


class Fumili:
    """``Fumili(residuals, values)``: the quadratic method on a sum of squares.

    ``residuals(values)`` answers one number per measurement - already divided by its
    sigma, so the chi-square is their sum of squares - and ``migrad()`` takes Newton steps
    on the linearised model until the chi-square stops falling. ``errors``/``covariance``
    are the inverse of ``J'J`` at the minimum, in ``up`` units (1 for a chi-square).
    """

    def __init__(self, residuals: Any, values: Any = (), errors: Any = None,
                 up: float = 1.0) -> None:  # fmt: skip
        self._residuals = residuals
        self._values = [float(each) for each in values]
        self._errors = [float(each) for each in errors] if errors is not None else [
            0.1 for _ in self._values]
        self._up = float(up)
        self._fit = Fit(values=list(self._values), errors=list(self._errors))
        self._calls = 0

    # -- the method -----------------------------------------------------------------

    def _chi2(self, values: list[float]) -> float:
        self._calls += 1
        return sum(each * each for each in self._residuals(values))

    def _jacobian(self, values: list[float]) -> list[list[float]]:
        """``dr_i/da_j``: one column per parameter, by a relative central difference."""
        made = []
        for index in range(len(values)):
            shift = JACOBIAN_STEP * max(1.0, abs(values[index]))
            forward, backward = list(values), list(values)
            forward[index] += shift
            backward[index] -= shift
            left, right = list(self._residuals(forward)), list(self._residuals(backward))
            self._calls += 2
            made.append([(one - two) / (2.0 * shift)
                         for one, two in zip(left, right, strict=True)])
        return made

    def migrad(self, iterations: int = 50, tolerance: float = 1e-10) -> Fit:
        """``migrad()``: Newton steps on the quadratic until the chi-square settles."""
        values = list(self._values)
        current = self._chi2(values)
        valid = False
        for _ in range(int(iterations)):
            step = self._step(values)
            if step is None:
                break
            values, previous, current = self._damped(values, step, current)
            if abs(previous - current) <= tolerance * max(1.0, abs(current)):
                valid = True
                break
        self._finish(values, current, valid)
        return self._fit

    def _step(self, values: list[float]) -> list[float] | None:
        """The Newton step ``(J'J)^-1 J'r``, or nothing where the normal matrix is singular."""
        columns = self._jacobian(values)
        residuals = list(self._residuals(values))
        self._calls += 1
        normal = self._normal(columns, len(residuals))
        right = [sum(columns[a][i] * residuals[i] for i in range(len(residuals)))
                 for a in range(len(values))]  # fmt: skip
        return _solved(normal, [-each for each in right])

    @staticmethod
    def _normal(columns: list[list[float]], count: int) -> list[list[float]]:
        """``J'J``: one entry per pair of parameters."""
        size = len(columns)
        return [[sum(columns[a][i] * columns[b][i] for i in range(count))
                 for b in range(size)] for a in range(size)]  # fmt: skip

    def _damped(self, values: list[float], step: list[float],
                current: float) -> tuple[list[float], float, float]:  # fmt: skip
        """The step halved until the chi-square falls; the point, the value before and after."""
        damping = 1.0
        moved = [values[index] + step[index] for index in range(len(values))]
        value = self._chi2(moved)
        while value > current and damping > 1e-6:
            damping *= 0.5
            moved = [values[index] + damping * step[index] for index in range(len(values))]
            value = self._chi2(moved)
        return moved, current, value

    def _finish(self, values: list[float], value: float, valid: bool) -> None:
        """The covariance and the errors at the point the steps ended on."""
        columns = self._jacobian(values)
        normal = self._normal(columns, len(self._residuals(values)))
        covariance = _inverse(normal) or [[0.0] * len(values) for _ in values]
        # For ``chi2 = sum r^2`` the Hessian is ``2 J'J``, so the covariance ``2 up H^-1``
        # is ``up (J'J)^-1`` - the factor of two cancels.
        scaled = [[self._up * entry for entry in row] for row in covariance]
        self._values = list(values)
        self._fit = Fit(
            values=list(values),
            errors=[math.sqrt(max(0.0, scaled[at][at])) for at in range(len(values))],
            covariance=scaled,
            fval=value,
            nfev=self._calls,
            is_valid=valid,
        )

    # -- what a caller reads --------------------------------------------------------

    @property
    def fit(self) -> Fit:
        return self._fit

    @property
    def values(self) -> list[float]:
        return list(self._fit.values)

    @property
    def errors(self) -> list[float]:
        return list(self._fit.errors)

    @property
    def covariance(self) -> list[list[float]]:
        return [row[:] for row in self._fit.covariance]

    @property
    def fval(self) -> float:
        return self._fit.fval

    @property
    def valid(self) -> bool:
        return self._fit.is_valid

    @property
    def nfev(self) -> int:
        return self._fit.nfev

    def __call__(self, *rest: Any) -> Fit:
        return self.migrad()


class TFumili(Fumili):
    """``TFumili``: ROOT's own spelling - ``SetPar``, ``Eval``, ``GetMinimum``, ``GetErrors``.

    ``TFumili(npar)`` then ``SetFCN(f)`` where ``f(values)`` answers the **residuals**, and
    ``SetPar(index, value, step)` declares a parameter with the step Fumili starts from.
    ``Eval()`` runs the minimisation, and ``GetMinimum()``/``GetErrors()`` read it back.
    """

    def __init__(self, npar: Any = 0) -> None:
        super().__init__(lambda values: [], [])
        self._npar = int(npar)
        self._start: list[tuple[float, float]] = []

    def SetFCN(self, fcn: Any) -> None:
        """``SetFCN(f)``: the residuals' function, which is what Fumili linearises."""
        self._residuals = fcn

    def SetPar(self, index: Any, value: Any, step: Any = 0.1, low: Any = 0.0,
               high: Any = 0.0) -> None:  # fmt: skip
        """``SetPar(index, value, step)``: one parameter and the step Fumili starts from."""
        at = int(index)
        while len(self._start) <= at:
            self._start.append((0.0, 0.1))
        self._start[at] = (float(value), float(step))
        self._values = [each for each, _ in self._start]
        self._errors = [step for _, step in self._start]

    def Eval(self, *rest: Any) -> None:
        """``Eval()``: run the minimisation, as ``TFumili::Eval`` does."""
        self._values = [each for each, _ in self._start]
        self._errors = [step for _, step in self._start]
        self.migrad()

    def GetMinimum(self) -> float:
        return self._fit.fval

    def GetErrors(self) -> list[float]:
        return list(self._fit.errors)

    def GetParEstimate(self) -> list[float]:
        return list(self._fit.values)

    def GetCovarianceMatrix(self) -> list[list[float]]:
        return [row[:] for row in self._fit.covariance]
