"""``ROOT::Math::GSLMultiRootFinder``, named ``MultiRootFinder`` too: where several functions
of as many variables are all nothing.

The methods are :mod:`xrdroot.numerics.multiroots`'s, which take GSL's steps; here is ROOT's
loop around them - when it stops, what it prints, and the codes it answers with.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ...numerics.multiroots import NoProgress, Singular, solver
from .messages import message

__all__ = ["GSLMultiRootFinder", "MultiRootFinder"]

#: GSL's answers: go on, a singular Jacobian, no progress by the steps or by new Jacobians.
CONTINUE, SINGULAR, NO_PROGRESS, NO_PROGRESS_JACOBIAN = -2, 21, 27, 28
#: ROOT's defaults for the steps taken, and for how near nothing the functions and a step are.
MOST, CLOSE, CLOSER = 100, 1e-6, 1e-10
#: The methods in the order ``GetType`` looks for them, each within a longer name's text.
METHODS = ("hybridsj", "hybridj", "hybrids", "hybrid", "gnewton", "dnewton", "newton", "broyden")
#: Those that ask the functions for their own derivatives.
ASKING = ("hybridsj", "hybridj", "gnewton", "newton")
WHERE = "ROOT::Math::GSLMultiRootFinder::Solve"


def _method(name: Any) -> str:
    """``GetType``: the method a name holds, in any case; GSL's ``hybrids`` for one it has not."""
    if not name:
        return "hybrids"
    for method in METHODS:
        if method in str(name).lower():
            return method
    message("Info", "ROOT::Math::GSLMultiRootFinder::GetType", "Unknow algorithm - use default one")
    return "hybrids"


class GSLMultiRootFinder:
    """``GSLMultiRootFinder`` / ``MultiRootFinder``: as many functions as variables, solved."""

    #: ``EType`` and ``EDerivType``, each by the name GSL has for it.
    kHybridS, kHybrid, kDNewton, kBroyden = "hybrids", "hybrid", "dnewton", "broyden"
    kHybridSJ, kHybridJ, kNewton, kGNewton = "hybridsj", "hybridj", "newton", "gnewton"

    def __init__(self, algorithm: Any = "") -> None:
        from .mathstools import RootFinder

        self._one = RootFinder()
        self._algorithm = _method(algorithm)
        self._functions: list[Any] = []
        self._print_level = 0
        self._solver: Any = None
        self._status, self._iterations = -1, 0

    def SetType(self, algorithm: Any) -> None:
        """``SetType(name)``: the method the next ``Solve`` uses."""
        self._algorithm = _method(algorithm)

    def AddFunction(self, function: Any) -> int:
        """``AddFunction(f)``: append one equation to the system; how many it has now."""
        self._functions.append(function)
        self._one.SetFunction(function)
        return len(self._functions)

    def Dim(self) -> int:
        """``Dim()``: how many functions there are, and so how many variables."""
        return len(self._functions)

    def Clear(self) -> None:
        """``Clear()``: no functions, and no solution."""
        self._functions, self._solver = [], None

    def SetPrintLevel(self, level: int) -> None:
        """``SetPrintLevel(level)``: 1 for the solution, 2 for every step towards it."""
        self._print_level = int(level)

    def X(self) -> Any:
        """``X()``: the latest solution vector."""
        return self._found("x")

    def Dx(self) -> Any:
        """``Dx()``: the last step taken to it."""
        return self._found("dx")

    def FVal(self) -> Any:
        """``FVal()``: the functions there."""
        return self._found("f")

    def _found(self, name: str) -> Any:
        """One of the solver's vectors: nothings where it could not start, as GSL makes them."""
        return getattr(self._solver, name, np.zeros(self.Dim()))

    def Status(self) -> int:
        """``Status()``: 0 on convergence, GSL's code for what stopped it otherwise."""
        return self._status

    def Iterations(self) -> int:
        """``Iterations()``: number of iterations executed by the last ``Solve``."""
        return self._iterations

    def Name(self) -> str:
        """``Name()``: the method GSL was given."""
        return self._algorithm

    def Solve(self, x0: Any = None, max_iter: int = 0, abs_tol: float = 0.0,
              rel_tol: float = 0.0) -> bool:  # fmt: skip
        """``Solve(x[, maxIter, absTol, relTol])``: from ``x`` to a point where the functions'
        sizes add up to less than ``absTol``. With no ``x`` it is the one-variable finder's."""
        if x0 is None:
            return bool(self._one.Solve())
        self._iterations = 0
        if not self._functions:
            message("Error", WHERE, "Function list is empty")
            self._status = -1
            return False
        self._solver = self._started(x0)
        if self._solver is None:
            message("Error", WHERE, "Error initializing the solver")
            self._status = -2
            return False
        most, close = int(max_iter) or MOST, float(abs_tol) if abs_tol > 0 else CLOSE
        if self._print_level >= 1:
            print(f"GSLMultiRootFinder::Solve:{self.Name()} max iterations {most} and  "
                  f"tolerance {close:g}")  # fmt: skip
        self._status = self._iterated(most, close, float(rel_tol) if rel_tol > 0 else CLOSER)
        self._concluded(close)
        return self._status == 0

    def _started(self, x0: Any) -> Any:
        """The method at its first point, or ``None`` where it cannot begin."""
        size = self.Dim()
        dimension = getattr(self._functions[0], "NDim", lambda: size)()
        if dimension != size:
            where = "ROOT::Math::GSLMultiRootSolver::InitSolver"
            message("Error", where, f"Wrong function dimension; ndim = {dimension}")
            message("Error", where, f"Number of functions; n = {size}")
            return None
        slopes = self._slopes if self._algorithm in ASKING else None
        if slopes is not None and not all(map(_says_its_slopes, self._functions)):
            message("Error", "ROOT::Math::GSLMultiRootSolver::SetSolver",
                    "Function does not provide gradient interface")  # fmt: skip
            return None
        try:
            return solver(self._algorithm, self._values, [float(x0[at]) for at in range(size)],
                          slopes)  # fmt: skip
        except Singular:
            return None

    def _values(self, x: Any) -> Any:
        return np.array([float(function(x)) for function in self._functions], dtype=np.float64)

    def _slopes(self, x: Any) -> Any:
        return np.array([[float(function.Derivative(x, at)) for at in range(self.Dim())]
                         for function in self._functions])  # fmt: skip

    def _iterated(self, most: int, close: float, closer: float) -> int:
        """The steps, until the functions are near enough nothing or no more may be taken."""
        for count in range(1, most + 1):
            self._iterations = count
            status = self._stepped()
            if self._print_level >= 2:
                print(f"GSLMultiRootFinder::Solve - iteration # {count} status = {status}")
                self.PrintState()
            if status:
                return status
            dx, x = np.abs(self._solver.dx), np.abs(self._solver.x)
            if np.all((dx < close + closer * x) | (dx == 0)):
                message("Info", WHERE, "The iteration converged")
            if np.sum(np.abs(self._solver.f)) < close:
                return 0
        return CONTINUE

    def _stepped(self) -> int:
        """One step, and GSL's code for how it went."""
        try:
            self._solver.iterate()
        except Singular:
            message("Error", WHERE, "Unknown iteration error - exit")
            return SINGULAR
        except NoProgress:
            if self._solver.slow_slopes == 5:
                message("Error", WHERE, "Unknown iteration error - exit")
                return NO_PROGRESS_JACOBIAN
            message("Error", WHERE, "The iteration is not making any progress")
            return NO_PROGRESS
        return 0

    def _concluded(self, close: float) -> None:
        if self._status == CONTINUE:
            message("Info", WHERE, "exceeded max iterations, reached tolerance is not sufficient; "
                    f"absTol = {close:g}")  # fmt: skip
        elif self._status == 0 and self._print_level >= 1:
            message("Info", WHERE, "The iteration converged")
            print(f"GSL Algorithm used is :  {self.Name()}")
            print(f"Number of iterations  =  {self._iterations}")
            self.PrintState()

    def PrintState(self) -> None:
        """``PrintState()``: the point and the functions there, as ROOT lines them up."""
        wide = len(str(self.Dim()))
        for title, name, values in (("Root values    ", "x", self.X()),
                                    ("Function values", "f", self.FVal())):  # fmt: skip
            row = "".join(f"{name}[{at:{wide}d}] = {value:12g}   "
                          for at, value in enumerate(values))  # fmt: skip
            print(f"{title} = {row}")

    def __getattr__(self, name: str) -> Any:
        """Every other member is the one-variable root finder's, under ROOT's name for it."""
        return getattr(self.__dict__["_one"], name)


def _says_its_slopes(function: Any) -> bool:
    return bool(getattr(function, "HasGradient", lambda: False)())


MultiRootFinder = GSLMultiRootFinder
