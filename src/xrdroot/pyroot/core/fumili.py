"""``TFumili`` and ``TFumiliMinimizer``: ROOT's Fumili, over the pure-Python ``pyminuit.fumili``.

``TFumili`` is a ``TVirtualFitter``, so a macro drives it the way it drives Minuit -
``SetFCN``, ``SetParameter``, ``Fit``/``Minimize``, then ``GetParameter``,
``GetParError`` and ``GetCovarianceMatrixElement`` - and the answers come from
``pyminuit.fumili``'s Gauss-Newton fit rather than from Minuit's variable metric.
``TFumiliMinimizer`` is the same engine behind ``ROOT::Math::Minimizer``, which is
what ``Factory::CreateMinimizer("Fumili")`` hands back.

Nothing here loads a compiled extension: ``pyminuit.fumili`` is pure Python and part of
this tree, so ``backends.FAMILIES`` no longer needs to advertise a Fumili family
that cannot be installed.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .mathstools import Minimizer
from .refs import store

__all__ = ["TFumili", "TFumiliMinimizer"]


def _engine() -> Any:
    """``pyminuit.fumili``, imported when a fit asks for it: it is an optional dependency."""
    from ...fit import backends

    return backends.require("fumili")


def _out(target: Any, value: float) -> None:
    """Put ``value`` where a ROOT out-parameter points, and nothing where a number was passed."""
    if target is not None and not isinstance(target, (int, float)):
        store(target, value)


class TFumili:
    """``TFumili``: a chi-square minimised by Gauss-Newton, under the fitter's interface."""

    def __init__(self, maxpar: int = 25) -> None:
        self._maxpar = int(maxpar)
        self._fcn: Any = None
        self._names: dict[int, str] = {}
        self._values: dict[int, float] = {}
        self._steps: dict[int, float] = {}
        self._limits: dict[int, tuple[float, float]] = {}
        self._fixed: set[int] = set()
        self._found: Any = None
        self._error_def = 1.0

    # -- setting the problem up, as TVirtualFitter spells it -------------------

    def SetFCN(self, fcn: Any) -> None:
        """``SetFCN(f)``: the function to minimise, of the parameters in index order."""
        self._fcn = fcn

    def SetParameter(self, index: int, name: Any = "", value: float = 0.0,
                     step: float = 0.1, low: float = 0.0, high: float = 0.0) -> None:  # fmt: skip
        """``SetParameter(i, name, value, step, low, high)``: one parameter and its bounds."""
        self._names[int(index)] = str(name or f"p{index}")
        self._values[int(index)] = float(value)
        self._steps[int(index)] = float(step) if step else 0.1
        if low != high:
            self._limits[int(index)] = (float(low), float(high))

    def SetParLimits(self, index: int, low: float, high: float) -> None:
        """``SetParLimits(i, low, high)``: bound a parameter, ``low == high`` releasing it."""
        if low == high:
            self._limits.pop(int(index), None)
        else:
            self._limits[int(index)] = (float(low), float(high))

    def FixParameter(self, index: int) -> None:
        """``FixParameter(i)``: hold a parameter at its value."""
        self._fixed.add(int(index))

    def ReleaseParameter(self, index: int) -> None:
        """``ReleaseParameter(i)``: let it move again."""
        self._fixed.discard(int(index))

    def IsFixed(self, index: int) -> bool:
        """``IsFixed(i)``: whether it is held."""
        return int(index) in self._fixed

    def SetErrorDef(self, up: float) -> None:
        """``SetErrorDef(up)``: the rise that counts as one standard deviation."""
        self._error_def = float(up)

    def SetFitMethod(self, name: str) -> None:
        """``SetFitMethod(name)``: ``"FUMILI"`` is the only one this fitter has."""
        self._method = str(name)

    # -- the fit ---------------------------------------------------------------

    def Minimize(self) -> int:
        """``Minimize()``: Fumili's fit, 0 on success and 1 when it did not converge."""
        order = sorted(self._values)
        start = [self._values[index] for index in order]
        errors = [self._steps[index] for index in order]
        limits = [self._limits.get(index) for index in order]
        fixed = [index in self._fixed for index in order]
        self._found = _engine().minimize(
            self._objective(order),
            start,
            errors=errors,
            limits=limits,
            fixed=fixed,
            up=self._error_def,
        )
        for position, index in enumerate(order):
            self._values[index] = float(self._found.values[position])
        return 0 if self._found.valid else 1

    def Fit(self, *args: Any, **kwargs: Any) -> int:
        """``Fit(...)``: the same fit; a fitter is driven for its parameters, not its result."""
        return self.Minimize()

    def _objective(self, order: list[int]) -> Any:
        """The user's function as ``pyminuit.fumili`` wants it: a callable of a NumPy array."""
        if self._fcn is None:
            raise ValueError("TFumili: SetFCN must be given a function before a fit.")
        return lambda values: float(self._fcn(np.asarray(values, dtype=np.float64)))

    # -- reading the answer ----------------------------------------------------

    def GetParameter(self, index: int, name: Any = None, value: Any = None,
                     verr: Any = None, vlow: Any = None, vhigh: Any = None) -> Any:  # fmt: skip
        """``GetParameter(i)``: a parameter's value, or ROOT's five out-parameters filled in.

        ROOT has two overloads: one value, and ``(i, name, value, verr, vlow, vhigh)``
        which writes through its references and answers a status. A macro uses the second
        and then prints the numbers it was handed back, so they are put where they point.
        """
        if value is None:
            return self._values[int(index)]
        _out(value, self._values[int(index)])
        _out(verr, self.GetParError(index))
        low, high = self._limits.get(int(index), (0.0, 0.0))
        _out(vlow, low)
        _out(vhigh, high)
        return 0

    def GetParName(self, index: int) -> str:
        """``GetParName(i)``: its name."""
        return self._names.get(int(index), f"p{index}")

    def GetParError(self, index: int) -> float:
        """``GetParError(i)``: its error, from the covariance."""
        if int(index) not in self._values:
            return 0.0
        position = sorted(self._values).index(int(index))
        return 0.0 if self._found is None else float(self._found.errors[position])

    def GetErrors(self, index: int, eplus: Any = None, eminus: Any = None,
                  eparab: Any = None, globcc: Any = None) -> int:  # fmt: skip
        """``GetErrors(i, eplus, eminus, eparab, globcc)``: the errors, written through.

        Fumili has no asymmetry to report, so all three errors are the symmetric one, and
        the global correlation coefficient is 1 - the parameter is its own best estimate.
        ROOT answers 0 for a parameter it has an error for and 1 otherwise.
        """
        error = self.GetParError(index)
        for target in (eplus, eminus, eparab):
            _out(target, error)
        _out(globcc, 1.0)
        return 0 if self._found is not None else 1

    def GetCovarianceMatrixElement(self, row: int, column: int) -> float:
        """``GetCovarianceMatrixElement(i, j)``: one element of the covariance."""
        if self._found is None:
            return 0.0
        order = sorted(self._values)
        return float(self._found.covariance[order.index(int(row))][order.index(int(column))])

    def GetCovarianceMatrix(self) -> np.ndarray[Any, Any]:
        """``GetCovarianceMatrix()``: the whole matrix, in parameter order."""
        if self._found is None:
            return np.zeros((0, 0))
        return np.asarray(self._found.covariance, dtype=np.float64)

    def Chisquare(self, npar: int = 0, params: Any = None) -> float:
        """``Chisquare(npar, params)``: the objective, at the minimum or at ``params``."""
        if params is not None:
            return float(self._fcn(np.asarray(params, dtype=np.float64)))
        return 0.0 if self._found is None else float(self._found.fval)

    def GetNumberTotalParameters(self) -> int:
        """``GetNumberTotalParameters()``: how many parameters were declared."""
        return len(self._values)

    def GetNumberFreeParameters(self) -> int:
        """``GetNumberFreeParameters()``: how many of them may move."""
        return len(self._values) - len(self._fixed)

    def GetStats(self, amin: Any = None, edm: Any = None, errdef: Any = None,
                 nvpar: Any = None, nparx: Any = None) -> int:  # fmt: skip
        """``GetStats(amin, edm, errdef, nvpar, nparx)``: the fit's numbers, written through.

        ROOT's fitters report the minimum, its estimated distance, the error definition,
        the free parameters and the total, and answer 0 when a fit has run.
        """
        found = self._found
        _out(amin, 0.0 if found is None else float(found.fval))
        _out(edm, 0.0 if found is None else float(found.edm))
        _out(errdef, self._error_def)
        _out(nvpar, float(self.GetNumberFreeParameters()))
        _out(nparx, float(self.GetNumberTotalParameters()))
        return 0 if found is not None else 1

    def GetMinimizationMethod(self) -> str:
        """``GetMinimizationMethod()``: ``"FUMILI"``."""
        return "FUMILI"


class TFumiliMinimizer(Minimizer):
    """``TFumiliMinimizer``: Fumili behind ``ROOT::Math::Minimizer``, as ``Factory`` makes it."""

    def __init__(self, name: str = "Fumili", algorithm: str = "") -> None:
        super().__init__("Fumili", algorithm or "Fumili")

    def MinimizerType(self) -> str:
        """``MinimizerType()``: ``"Fumili"``."""
        return "Fumili"

    def Algorithm(self) -> str:
        """``Algorithm()``: ``"Fumili"``."""
        return self._algorithm

    def Minimize(self) -> bool:
        """``Minimize()``: the variables set on this minimiser, through ``pyminuit.fumili``."""
        order = sorted(self._variables)
        found = _engine().minimize(
            lambda values: float(self._fcn(np.asarray(values, dtype=np.float64))),
            [self._variables[at][1] for at in order],
            errors=[0.1] * len(order),
        )
        for position, at in enumerate(order):
            self._variables[at][1] = float(found.values[position])
        self._found = _FumiliFound(found)
        return bool(found.valid)


class _FumiliFound:
    """``pyminuit.fumili``'s result wearing the names ``Minimizer`` reads off a ``Minuit``."""

    def __init__(self, found: Any) -> None:
        self._found = found
        self.valid = bool(found.valid)

    @property
    def values(self) -> np.ndarray[Any, Any]:
        return np.asarray(self._found.values, dtype=np.float64)

    @property
    def errors(self) -> np.ndarray[Any, Any]:
        return np.asarray(self._found.errors, dtype=np.float64)

    @property
    def fval(self) -> float:
        return float(self._found.fval)

    @property
    def nfcn(self) -> int:
        return int(self._found.nfev)

    @property
    def fmin(self) -> Any:
        return _FumiliFMin(float(self._found.fval), float(self._found.edm))


class _FumiliFMin:
    """The two members ``Minimizer.Edm`` and ``Minimizer.Status`` read off ``fmin``."""

    def __init__(self, fval: float, edm: float) -> None:
        self.fval, self.edm = fval, edm
