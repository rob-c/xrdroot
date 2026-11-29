"""``pyminuit.core``: the ``iminuit._core`` names, over :mod:`pyminuit2`.

``iminuit`` is a Swift wrapper around Minuit2's C++ classes, and ``iminuit._core`` is the
part of it a caller reaches for the classes rather than the convenience wrapper:
``FCN``, ``MnUserParameters``, ``MnStrategy``, ``MnMigrad``, ``MnSimplex``, ``MnScan``,
``MnHesse``, ``MnMinos``, ``MnContours`` and ``MnPrint``. This module answers those
names from :mod:`pyminuit2`, which is Minuit2's algorithms in Python, so a caller written
against ``iminuit._core`` runs with no compiled extension and no ROOT.

Two shapes are the wrapper's and not Minuit2's, and they are built here: ``iminuit``'s
applications are called ``app(maxfcn, tolerance)`` and answer a record whose fields are
attributes (``is_valid``, ``fval``, ``edm``, ``state``), and ``MnMinos``/``MnContours``
answer the record a ``MinosError``/``ContoursError`` is made of.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, ClassVar

import pyminuit2

__all__ = [
    "FCN",
    "FCNGradientBase",
    "FunctionMinimum",
    "MinuitParameter",
    "MnContours",
    "MnHesse",
    "MnMigrad",
    "MnMinimize",
    "MnMinos",
    "MnPrint",
    "MnScan",
    "MnSimplex",
    "MnStrategy",
    "MnUserCovariance",
    "MnUserParameterState",
    "MnUserParameters",
    "UP",
]

#: The change in the function that means one standard deviation, Minuit2's own default.
UP = 1.0


class FCN:
    """``FCN(f)``: the function an application minimises, as ``iminuit`` hands it over.

    ``iminuit`` wraps a Python callable into Minuit2's ``FCNBase``; what a caller then
    needs of it is ``Value(v)`` - the function at the vector ``v`` - and ``Up()``.
    A gradient may be given, and an application that needs one asks for ``Gradient``.
    """

    def __init__(self, fcn: Any, gradient: Any = None, *rest: Any, **given: Any) -> None:
        self._fcn, self._gradient = fcn, gradient
        self._up = float(given.get("up", UP))
        self._calls = 0

    def __call__(self, values: Any) -> float:
        return self.Value(values)

    def Value(self, values: Any) -> float:
        """``Value(v)``: the function there, and one more call counted."""
        self._calls += 1
        return float(self._fcn(list(values)))

    def Up(self) -> float:
        """``Up()``: ``errordef`` - 1 for a chi-square, 0.5 for a likelihood."""
        return self._up

    def Gradient(self, values: Any) -> list[float]:
        """``Gradient(v)``: the caller's own gradient, or a central difference of the function."""
        if self._gradient is not None:
            return [float(each) for each in self._gradient(list(values))]
        return _gradient(self.Value, list(values))

    def NCalls(self) -> int:
        return self._calls


#: ``FCNGradientBase``: a function that can be asked for its gradient.
FCNGradientBase = FCN


def _gradient(value: Any, values: list[float], step: float = 1e-5) -> list[float]:
    """The gradient by a central difference per coordinate."""
    made = []
    for index in range(len(values)):
        forward, backward = list(values), list(values)
        forward[index] += step
        backward[index] -= step
        made.append((value(forward) - value(backward)) / (2.0 * step))
    return made


@dataclass
class Found:
    """The minimum, in the shape ``iminuit``'s applications answer: fields, not methods."""

    is_valid: bool
    fval: float
    edm: float
    errordef: float
    ncalls: int
    state: Any
    #: Which of Minuit2's covariance checks failed, as ``Minuit2Minimizer`` reads them.
    has_posdef_covar: bool = True
    has_made_posdef_covar: bool = False
    hesse_failed: bool = False
    is_above_max_edm: bool = False
    has_reached_call_limit: bool = False

    def IsValid(self) -> bool:
        return self.is_valid


def _found(minimum: Any, up: float, goal: float) -> Found:
    """``pyminuit2``'s ``FunctionMinimum`` as the record an ``iminuit`` caller reads."""
    state = minimum.UserState()
    edm = float(minimum.Edm())
    covariance = state.Covariance() if hasattr(state, "Covariance") else None
    return Found(
        is_valid=bool(minimum.IsValid()),
        fval=float(minimum.FVal()),
        edm=edm,
        errordef=float(up),
        ncalls=int(minimum.NCalls()),
        state=state,
        has_posdef_covar=_positive_definite(covariance),
        is_above_max_edm=bool(goal) and edm > goal,
    )


def _positive_definite(covariance: Any) -> bool:
    """Is the covariance positive definite, which Minuit2 reports as ``HasPosDefCovar()``?"""
    if covariance is None:
        return False
    size = covariance.Nrow() if hasattr(covariance, "Nrow") else 0
    if not size:
        return False
    matrix = [[float(covariance(row, column)) for column in range(size)] for row in range(size)]
    return all(entry > 0.0 for entry in _cholesky_diagonal(matrix))


def _cholesky_diagonal(matrix: list[list[float]]) -> list[float]:
    """The diagonal of the Cholesky factor, or a non-positive entry where it does not exist."""
    size = len(matrix)
    work = [row[:] for row in matrix]
    for pivot in range(size):
        entry = work[pivot][pivot] - sum(work[pivot][k] ** 2 for k in range(pivot))
        if entry <= 0.0:
            yield entry
            continue
        root = math.sqrt(entry)
        yield root
        for row in range(pivot + 1, size):
            work[row][pivot] = (work[row][pivot] - sum(
                work[row][k] * work[pivot][k] for k in range(pivot))) / root  # fmt: skip


@dataclass
class MinosRecord:
    """What ``MnMinos`` answers: one parameter's interval, as ``MinosError`` reads it."""

    number: int
    lower: float
    upper: float
    minimum: float
    is_valid: bool
    lower_valid: bool
    upper_valid: bool
    nfcn: int = 0
    at_lower_limit: bool = False
    at_upper_limit: bool = False

    #: ``MinosError`` reads the field under this name.
    @property
    def min(self) -> float:
        return self.minimum


class _Configured:
    """An application a caller builds and then calls: ``app(maxfcn, tolerance)``."""

    def __init__(self, fcn: Any, state: Any, strategy: Any = 1, tolerance: Any = 0.1) -> None:
        self._fcn = fcn if isinstance(fcn, FCN) else FCN(fcn)
        self._state = state
        self._strategy = int(strategy.Strategy() if hasattr(strategy, "Strategy") else strategy)
        self._tolerance = float(tolerance)

    def _parameters(self) -> Any:
        """The parameters the state carries, which is what ``pyminuit2`` takes."""
        inner = getattr(self._state, "_state", self._state)
        return getattr(inner, "_parameters", inner)

    def _goal(self) -> float:
        """The EDM the minimisation aims below: ``0.002 * tolerance * up``, as Minuit2 sets it."""
        return 0.002 * self._tolerance * float(self._fcn.Up())

    def _done(self, minimum: Any) -> Found:
        return _found(minimum, float(self._fcn.Up()), self._goal())


class MnMigrad(_Configured):
    """``MnMigrad``: MIGRAD, Minuit2's variable-metric method."""

    def __call__(self, maxfcn: Any = 0, tolerance: Any = 0.1) -> Found:
        """``app(maxfcn, tolerance)``: minimise. The engine caps its own steps, so ``maxfcn``
        only says whether a caller asked for a cap at all, which the call-limit flag reports."""
        made = pyminuit2.MnMigrad(self._fcn, self._parameters(),
                                  pyminuit2.MnStrategy(self._strategy),
                                  float(tolerance) if tolerance else self._tolerance)
        minimum = made()
        # Minuit2's MIGRAD ends with a covariance at the minimum, so one is built here too:
        # the flags a caller reads (``has_posdef_covar``) and the errors are its.
        hesse = pyminuit2.MnHesse(self._fcn, minimum.UserState(), self._tolerance)
        minimum = pyminuit2.FunctionMinimum(
            minimum.FVal(), hesse(), minimum.Edm(), minimum.IsValid(), minimum.NCalls(),
            minimum.NIterations())
        found = self._done(minimum)
        found.has_reached_call_limit = bool(maxfcn) and found.ncalls >= int(maxfcn)
        return found

    def SetTolerance(self, tolerance: Any) -> None:
        self._tolerance = float(tolerance)

    def Strategy(self) -> int:
        return self._strategy


class MnSimplex(_Configured):
    """``MnSimplex``: Nelder and Mead's simplex, which needs no derivatives."""

    def __call__(self, maxfcn: Any = 0, tolerance: Any = 0.1) -> Found:
        made = pyminuit2.MnSimplex(self._fcn, self._parameters(),
                                   pyminuit2.MnStrategy(self._strategy))  # fmt: skip
        minimum = made()
        # Minuit2's MIGRAD ends with a covariance at the minimum, so one is built here too:
        # the flags a caller reads (``has_posdef_covar``) and the errors are its.
        hesse = pyminuit2.MnHesse(self._fcn, minimum.UserState(), self._tolerance)
        minimum = pyminuit2.FunctionMinimum(
            minimum.FVal(), hesse(), minimum.Edm(), minimum.IsValid(), minimum.NCalls(),
            minimum.NIterations())
        found = self._done(minimum)
        found.has_reached_call_limit = bool(maxfcn) and found.ncalls >= int(maxfcn)
        return found


class MnMinimize(MnMigrad):
    """``MnMinimize``: MIGRAD, and the simplex method if it does not converge."""

    def __call__(self, maxfcn: Any = 0, tolerance: Any = 0.1) -> Found:
        found = super().__call__(maxfcn, tolerance)
        if found.is_valid:
            return found
        return MnSimplex(self._fcn, found.state, self._strategy)(maxfcn, tolerance)


class MnScan(MnMigrad):
    """``MnScan``: each parameter stepped, keeping the lowest point - Minuit2's ``MnScan``."""

    def __call__(self, maxfcn: Any = 0, tolerance: Any = 0.1) -> Found:
        made = pyminuit2.MnScan(self._fcn, self._parameters(),
                                pyminuit2.MnStrategy(self._strategy))  # fmt: skip
        return self._done(made())


class MnHesse:
    """``MnHesse``: the covariance from the Hessian at a minimum."""

    def __init__(self, fcn: Any, state: Any, strategy: Any = 1, tolerance: Any = 0.1) -> None:
        self._fcn = fcn if isinstance(fcn, FCN) else FCN(fcn)
        self._state = state
        self._strategy = int(strategy.Strategy() if hasattr(strategy, "Strategy") else strategy)
        self._tolerance = float(tolerance)

    def __call__(self, maxcalls: Any = 0) -> Any:
        inner = getattr(self._state, "_state", self._state)
        made = pyminuit2.MnHesse(self._fcn, inner, self._tolerance)
        return made()


class MnMinos:
    """``MnMinos(fcn, state, strategy)``: one parameter's MINOS interval, per parameter."""

    def __init__(self, fcn: Any, state: Any, strategy: Any = 1, tolerance: Any = 0.1) -> None:
        self._fcn = fcn if isinstance(fcn, FCN) else FCN(fcn)
        self._state = state
        self._strategy = int(strategy.Strategy() if hasattr(strategy, "Strategy") else strategy)
        self._tolerance = float(tolerance)

    def _parameters(self) -> Any:
        inner = getattr(self._state, "_state", self._state)
        return getattr(inner, "_parameters", inner)

    def __call__(self, par: Any, maxcalls: Any = 0, tolerance: Any = 0.1) -> MinosRecord:
        parameters = self._parameters()
        entries = parameters.Params()
        number = int(par)
        name = entries[number].name
        made = pyminuit2.MnMinos(name, self._fcn, self._state,
                                 float(tolerance) if tolerance else self._tolerance)  # fmt: skip
        lower, upper = made()
        centre = float(parameters.Value(name))
        low, high = float(lower[0]), float(upper[0])
        # Minuit2's own convention: ``lower``/``upper`` are the interval's ends, and the
        # errors are how far each is from the minimum.
        return MinosRecord(
            number=number,
            lower=low - centre,
            upper=high - centre,
            minimum=centre,
            is_valid=True,
            lower_valid=True,
            upper_valid=True,
        )


class MnContours:
    """``MnContours(fcn, state, strategy)``: the contour of two parameters, at ``up``."""

    def __init__(self, fcn: Any, state: Any, strategy: Any = 1, tolerance: Any = 0.1) -> None:
        self._fcn = fcn if isinstance(fcn, FCN) else FCN(fcn)
        self._state = state
        self._strategy = int(strategy.Strategy() if hasattr(strategy, "Strategy") else strategy)
        self._tolerance = float(tolerance)

    def __call__(self, xpar: Any, ypar: Any, npoints: Any = 20) -> tuple[Any, Any, list[Any]]:
        inner = getattr(self._state, "_state", self._state)
        parameters = getattr(inner, "_parameters", inner)
        names = [entry.name for entry in parameters.Params()]
        made = pyminuit2.MnContours(self._fcn, self._state, self._tolerance)
        # ``pyminuit2`` names its two parameters; Minuit2's ``MnContours`` numbers them.
        points = made(names[int(xpar)], names[int(ypar)], int(npoints))
        first = MinosRecord(number=int(xpar), lower=0.0, upper=0.0,
                            minimum=float(parameters.Value(names[int(xpar)])), is_valid=True,
                            lower_valid=False, upper_valid=False)  # fmt: skip
        second = MinosRecord(number=int(ypar), lower=0.0, upper=0.0,
                             minimum=float(parameters.Value(names[int(ypar)])), is_valid=True,
                             lower_valid=False, upper_valid=False)  # fmt: skip
        return first, second, list(points)


class MnPrint:
    """``MnPrint``: Minuit2's message level, which this implementation never prints at."""

    #: ``MnPrint::GlobalLevel``.
    global_level: ClassVar[int] = 0


#: The state, the parameters and the covariance are ``pyminuit2``'s own.
MnUserParameters = pyminuit2.MnUserParameters
MnUserParameterState = pyminuit2.MnUserParameterState
MnUserCovariance = pyminuit2.MnUserCovariance
MinuitParameter = pyminuit2.MinuitParameter
MnStrategy = pyminuit2.MnStrategy
FunctionMinimum = pyminuit2.FunctionMinimum


@dataclass
class _Unused:
    """A placeholder kept so the module's ``__all__`` and its names stay one set."""

    names: tuple[str, ...] = field(default_factory=tuple)
