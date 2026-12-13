"""The Minuit adapters: the ``Minimizer`` interface ROOT shows Minuit through.

ROOT exposes the older Minuit twice - as ``TMinuit``, the command-driven class, and as
``TMinuitMinimizer``, the ``ROOT::Math::Minimizer`` the fitter and
``Factory::CreateMinimizer("Minuit")`` drive. Both are one program here too, so a
``TMinuitMinimizer``'s fit is what ``gMinuit`` holds after it.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pyminuit.program import Driver

from .mathstools import Minimizer, gradient
from .messages import message
from .tminuit import LAST, give

__all__ = ["TLinearMinimizer", "TMinuitMinimizer"]

#: What is said to whoever asks for something before there is anything to minimise.
TOO_SOON = "invalid TMinuit pointer. Need to call first SetFunction and SetVariable"

#: What each kind of minimisation is called, as ``TMinuitMinimizer`` knows them; an unknown one
#: is MIGRAD.
KINDS = {"simplex": "simplex", "minimize": "minimize", "minimizer": "minimize", "scan": "scan",
         "seek": "seek"}  # fmt: skip


class TMinuitMinimizer(Minimizer):
    """``TMinuitMinimizer``: Minuit behind the ``ROOT::Math::Minimizer`` interface.

    The function and the variables are given to Minuit when a minimisation begins, unless
    nothing about them has changed: then it goes on from where the last one ended.
    """

    def __init__(self, type: Any = "Migrad", ndim: int = 0) -> None:
        super().__init__("Minuit", str(type or "Migrad"))
        self._driver = Driver(KINDS.get(self._algorithm.lower(), "migrad"))
        self._fixed: set[int] = set()
        self._changed = True

    def SetFCN(self, function: Any) -> Any:
        """``SetFCN(f)``: the function Minuit minimises, under ``TMinuit``'s own name for it."""
        self.SetFunction(function)
        return self

    def GetMinuit(self) -> Any:
        """``GetMinuit()``: the ``TMinuit`` behind this, once there is one."""
        return LAST["minuit"] if self._driver.program is not None else None

    # -- what is minimised ---------------------------------------------------------------

    def SetFunction(self, fcn: Any) -> None:
        super().SetFunction(fcn)
        self._changed = True

    def SetVariable(self, index: int, name: Any, value: float, step: float) -> bool:
        self._changed = True
        self._fixed.discard(int(index))
        return super().SetVariable(index, name, value, step)

    def SetLimitedVariable(self, index: int, name: Any, value: float, step: float,
                           low: float | None, high: float | None) -> bool:  # fmt: skip
        """``SetLimitedVariable``: a variable between two values."""
        self.SetVariable(index, name, value, step)
        self._variables[int(index)][3] = (low, high)
        return True

    def SetLowerLimitedVariable(self, index: int, name: Any, value: float, step: float,
                                low: float) -> bool:  # fmt: skip
        """``SetLowerLimitedVariable``: a variable with a least value alone."""
        return self.SetLimitedVariable(index, name, value, step, float(low), None)

    def SetUpperLimitedVariable(self, index: int, name: Any, value: float, step: float,
                                high: float) -> bool:  # fmt: skip
        """``SetUpperLimitedVariable``: a variable with a greatest value alone."""
        return self.SetLimitedVariable(index, name, value, step, None, float(high))

    def SetFixedVariable(self, index: int, name: Any, value: float) -> bool:
        """``SetFixedVariable``: a variable that stays where it is."""
        self.SetVariable(index, name, value, 0.0)
        self._fixed.add(int(index))
        return True

    def SetErrorDef(self, up: float) -> None:
        """``SetErrorDef``: how far the function has risen at one standard deviation."""
        self._driver.error_def = float(up)

    def ErrorDef(self) -> float:
        return self._driver.error_def

    def SetPrecision(self, precision: float) -> None:
        """``SetPrecision``: how exactly the function is computed; Minuit's own idea below 0."""
        self._driver.precision = float(precision)

    def Precision(self) -> float:
        return self._driver.precision

    def SetValidError(self, on: bool) -> None:
        """``SetValidError``: whether HESSE is to follow the minimisation in any case."""
        self._driver.valid_errors = bool(on)

    def IsValidError(self) -> bool:
        return self._driver.valid_errors

    # -- minimising ------------------------------------------------------------------------

    def _ready(self) -> Driver | None:
        """Minuit with the settings as they now are, the problem given to it anew if changed;
        nothing where there is no function or no variable yet."""
        driver, said = self._driver, self._settings
        driver.level, driver.strategy = int(said["print"]), int(said["strategy"])
        driver.max_calls, driver.tolerance = int(said["calls"]), float(said["tolerance"])
        if self._fcn is None or not self._variables:
            return None
        if self._changed:
            self._given()
        return driver

    def _given(self) -> None:
        size, fcn = len(self._variables), self._fcn
        slopes = gradient(fcn, size)

        def into(values: Any, held: Any) -> None:
            held[:] = slopes(np.array(values))

        self._driver.set_function(lambda values: float(fcn(np.array(values))), size,
                                  None if slopes is None else into)  # fmt: skip
        for at in sorted(self._variables):
            name, value, step, limits = self._variables[at]
            self._driver.set_variable(at, name, value, step, limits, at in self._fixed)
        self._changed = False

    def _needed(self, where: str) -> Driver | None:
        driver = self._ready()
        if driver is None:
            message("Error", f"TMinuitMinimizer::{where}", TOO_SOON)
        return driver

    def Minimize(self) -> bool:
        """``Minimize``: the chosen method from the variables set, and whether it worked."""
        driver = self._needed("Minimize")
        self._found = driver
        return driver is not None and driver.minimise()

    def Hesse(self) -> bool:
        """``Hesse``: the error matrix from the second derivatives where the variables are."""
        driver = self._needed("Hesse")
        self._found = driver
        return driver is not None and driver.hesse()

    def GetMinosError(self, index: int, errLow: Any = None, errUp: Any = None,
                      option: int = 0) -> bool:  # fmt: skip
        """``GetMinosError(i, low, high)``: MINOS's errors of a variable, put where the two
        references point; a fixed one has none, which is no failure."""
        driver = self._needed("GetMinosError")
        worked, low, high = (False, 0.0, 0.0) if driver is None else driver.minos(int(index))
        give(errLow, low)
        give(errUp, high)
        return worked

    def Contour(self, ivar: int, jvar: int, npoints: Any, xi: Any, xj: Any) -> bool:
        """``Contour``: points round the minimum in the plane of two variables, into two arrays,
        ``npoints`` becoming how many were found."""
        driver, count = self._needed("Contour"), _count(npoints)
        if driver is None:
            return False
        if count < 4:
            message("Error", "TMinuitMinimizer::Contour", "Cannot make contour with so few points")
            return False
        points = driver.contour(int(ivar), int(jvar), count)
        if len(points) < 4:
            message("Error", "TMinuitMinimizer::Contour", "Cannot find more than 4 points")
            return False
        if len(points) != count:
            message("Warning", "TMinuitMinimizer::Contour", "Returning only %d points ",
                    len(points))  # fmt: skip
            give(npoints, len(points))
        for at, (x, y) in enumerate(points):
            xi[at], xj[at] = x, y
        return True

    def Scan(self, ivar: int, nstep: Any, x: Any, y: Any, xmin: float = 0,
             xmax: float = 0) -> bool:  # fmt: skip
        """``Scan``: the function at ``nstep`` values of one variable, into two arrays."""
        driver, count = self._needed("Scan"), _count(nstep)
        if driver is None or count == 0:
            return False
        xs, ys = driver.scan(int(ivar), count, float(xmin), float(xmax))
        for at, pair in enumerate(list(zip(xs, ys, strict=True))[:count]):
            x[at], y[at] = pair
        give(nstep, len(xs))
        return True

    def PrintResults(self) -> None:
        """``PrintResults``: Minuit's own table of the minimum."""
        if self._found is not None:
            self._driver.print_results()

    # -- what was found ----------------------------------------------------------------------

    def X(self) -> np.ndarray[Any, Any]:
        return np.array(self._driver.values if self._found is not None else [])

    def Errors(self) -> np.ndarray[Any, Any]:
        return np.array(self._driver.errors if self._found is not None else [])

    def MinValue(self) -> float:
        return self._driver.minimum if self._found is not None else 0.0

    def Edm(self) -> float:
        return self._driver.edm if self._found is not None else -1.0

    def NCalls(self) -> int:
        return self._driver.calls if self._found is not None else 0

    def NFree(self) -> int:
        """``NFree``: how many variables are free to move."""
        return len(self._variables) - len(self._fixed)

    def Status(self) -> int:
        return self._driver.status

    def CovMatrixStatus(self) -> int:
        """``CovMatrixStatus``: how good the error matrix is, 0 for none to 3 for accurate."""
        return self._driver.matrix_status if self._found is not None else 0

    def CovMatrix(self, i: int, j: int) -> float:
        """``CovMatrix(i, j)``: one element of the error matrix, 0 where there is none."""
        matrix = self._driver.covariance
        return float(matrix[int(i)][int(j)]) if matrix else 0.0


def _count(points: Any) -> int:
    """A count ROOT takes by reference, whether it was handed as one or as a number."""
    return int(points if isinstance(points, int) else points[0])


class TLinearMinimizer(Minimizer):
    """``TLinearMinimizer``: the minimiser for a problem linear in its parameters."""

    def SetFCN(self, function: Any) -> Any:
        """``SetFCN(f)``: the function minimised."""
        self.SetFunction(function)
        return self
