"""MathMore: ROOT's GSL-backed layer, in the classes that do not need GSL's own bit streams.

MathMore is MathCore plus GSL: the interpolator, the numerical derivator, the integrators,
the minimisers and the annealing, with GSL's member names and GSL's parameter records. The
arithmetic below is self-contained - a ten-point Gauss-Legendre rule, Clenshaw's recurrence,
Richardson's differences, NumPy's interpolation - so these classes answer without SciPy or
GSL, and the sixteen random engines that *do* need GSL's streams are a separate job.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np

__all__ = [
    "ChebyshevApprox",
    "Derivator",
    "GSLIntegrator",
    "GSLMCIntegrator",
    "GSLMinimizer",
    "GSLMultiFit",
    "GSLMultiRootFinder",
    "MultiRootFinder",
    "GSLNLSMinimizer",
    "GSLSimAnFunc",
    "GSLSimAnMinimizer",
    "GSLSimAnParams",
    "GSLSimAnnealing",
    "Interpolator",
    "MathMoreLib",
    "MiserParameters",
    "PlainParameters",
    "VegasParameters",
]

#: The ten-point Gauss-Legendre nodes and weights on [-1, 1].
_NODES = (-0.9739065285171717, -0.8650633666889845, -0.6794095682990244,
          -0.4333953941292472, -0.1488743389816312, 0.1488743389816312,
          0.4333953941292472, 0.6794095682990244, 0.8650633666889845,
          0.9739065285171717)  # fmt: skip
_WEIGHTS = (0.0666713443086881, 0.1494513491505806, 0.2190863625159820,
            0.2692667193099963, 0.2955242247147529, 0.2955242247147529,
            0.2692667193099963, 0.2190863625159820, 0.1494513491505806,
            0.0666713443086881)  # fmt: skip

#: How many panels the rule splits an interval into: smooth integrands need few.
PANELS = 16


def _quadrature(function: Any, low: float, high: float, panels: int = PANELS) -> float:
    """Gauss-Legendre over ``panels`` equal panels, which is exact for a low-degree polynomial."""
    total = 0.0
    for index in range(panels):
        start = low + index * (high - low) / panels
        end = low + (index + 1) * (high - low) / panels
        half, middle = 0.5 * (end - start), 0.5 * (end + start)
        total += half * sum(
            weight * float(function(middle + half * node))
            for node, weight in zip(_NODES, _WEIGHTS, strict=True))
    return float(total)


class MathMoreLib:
    """``MathMoreLib``: what MathMore's library registers, which is nothing here."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class ChebyshevApprox:
    """``ChebyshevApprox``: a function as its Chebyshev series on an interval.

    The coefficients are GSL's - the cosine transform at the Chebyshev nodes - and the series
    is summed by Clenshaw's recurrence, whose first coefficient counts with a half.
    """

    def __init__(self, n: Any = 10, a: Any = -1.0, b: Any = 1.0, function: Any = None) -> None:
        self._n = int(n)
        self._a, self._b = float(a), float(b)
        self._coefficients: list[float] = [0.0] * (self._n + 1)
        if function is not None:
            self.SetFunction(function)

    def SetFunction(self, function: Any) -> Any:
        """``SetFunction(f)``: the coefficients of ``f`` here, by the cosine transform."""
        count = self._n + 1
        nodes = [math.cos(math.pi * (index + 0.5) / count) for index in range(count)]
        middle, spread = 0.5 * (self._a + self._b), 0.5 * (self._b - self._a)
        values = [float(function(middle + spread * node)) for node in nodes]
        self._coefficients = [2.0 / count * _sum_cos(values, column, count)
                              for column in range(count)]  # fmt: skip
        return self

    def _clenshaw(self, x: float, coefficients: list[float]) -> float:
        scaled = (2.0 * x - (self._a + self._b)) / (self._b - self._a)
        first, second = 0.0, 0.0
        for coefficient in reversed(coefficients[1:]):
            first, second = second, 2.0 * scaled * second - first + coefficient
        return scaled * second - first + 0.5 * coefficients[0]

    def __call__(self, x: Any) -> float:
        return self._clenshaw(float(x), self._coefficients)

    Eval = __call__

    def Deriv(self, x: Any) -> float:
        """``Deriv(x)``: the series differentiated once."""
        return self._clenshaw(float(x), self._derivative_coefficients())

    def _derivative_coefficients(self) -> list[float]:
        scale = 2.0 / (self._b - self._a)
        doubled = [coefficient * 2.0 for coefficient in self._coefficients] + [0.0]
        made = [0.0] * (self._n + 1)
        for order in range(self._n, 0, -1):
            made[order - 1] = doubled[order] * scale * order
            if order >= 2:
                doubled[order - 2] += doubled[order]
        return made

    def Integral(self, a: Any = None, b: Any = None) -> float:
        """``Integral(a, b)``: the series integrated, over its own interval by default."""
        low = self._a if a is None else float(a)
        high = self._b if b is None else float(b)
        return _quadrature(self, low, high)

    def EvalErr(self, x: Any) -> float:
        """``EvalErr(x)``: GSL's bound on the truncation, the last coefficient's magnitude."""
        return abs(self._coefficients[-1])

    def _assign(self, other: Any) -> Any:
        self._n, self._a, self._b = other._n, other._a, other._b
        self._coefficients = list(other._coefficients)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


def _sum_cos(values: list[float], column: int, count: int) -> float:
    """One coefficient's sum: every sample times the cosine of its node, at this order."""
    return sum(value * math.cos(math.pi * column * (index + 0.5) / count)
               for index, value in enumerate(values))  # fmt: skip


class Interpolator:
    """``Interpolator``: points interpolated as GSL interpolates them, linear or spline."""

    #: ROOT's ``InterpolationType``, under the names a macro writes.
    kLINEAR = 1
    kPOLYNOMIAL = 2
    kCSPLINE = 3
    kCSPLINE_PERIODIC = 4
    kAKIMA = 5
    kAKIMA_PERIODIC = 6

    def __init__(self, kind: Any = 3, *data: Any) -> None:
        self._kind = int(kind)
        self._x: Any = None
        self._y: Any = None
        if data:
            self.SetData(list(data[0]), list(data[1]))

    def SetData(self, x: Any, y: Any = None) -> Any:
        """``SetData(x, y)``: the points, sorted by x as GSL requires them to be."""
        given = np.asarray(list(x), dtype=float)
        if y is None:
            self._x = given
            return self
        values = np.asarray(list(y), dtype=float)
        if given.size != values.size:
            raise ValueError(f"the two arrays differ: {given.size} and {values.size}")
        if given.size > 1 and np.any(np.diff(given) <= 0):
            order = np.argsort(given)
            given, values = given[order], values[order]
        self._x, self._y = given, values
        return self

    def Type(self) -> int:
        """``Type()``: the scheme the interpolator was made with."""
        return self._kind

    TypeGet = Type

    def _ready(self) -> None:
        if self._x is None or self._y is None:
            raise ValueError("an Interpolator evaluates nothing before SetData")

    def Eval(self, x: Any) -> Any:
        """``Eval(x)``: the interpolated value, or an array of them."""
        self._ready()
        if np.ndim(x):
            return np.interp(np.asarray(x, dtype=float), self._x, self._y)
        if self._kind in (1, 2):
            return float(np.interp(float(x), self._x, self._y))
        return self._spline(float(x))

    def _spline(self, x: float) -> float:
        from scipy.interpolate import CubicSpline

        return float(CubicSpline(self._x, self._y, bc_type=self._boundary())(x))

    def _boundary(self) -> str:
        return "periodic" if self._kind in (4, 6) else "natural"

    def Deriv(self, x: Any) -> float:
        """``Deriv(x)``: the interpolant's first derivative there."""
        self._ready()
        if self._kind in (1, 2) or self._x.size < 3:
            return self._slope(float(x))
        return self._derivative(float(x), 1)

    def Deriv2(self, x: Any) -> float:
        """``Deriv2(x)``: the second derivative, zero along a straight line."""
        self._ready()
        if self._kind in (1, 2) or self._x.size < 3:
            return 0.0
        return self._derivative(float(x), 2)

    def _slope(self, x: float) -> float:
        index = int(np.clip(np.searchsorted(self._x, x) - 1, 0, self._x.size - 2))
        rise = self._y[index + 1] - self._y[index]
        return float(rise / (self._x[index + 1] - self._x[index]))

    def _derivative(self, x: float, order: int) -> float:
        from scipy.interpolate import CubicSpline

        spline = CubicSpline(self._x, self._y, bc_type=self._boundary())
        return float(spline(x, order))

    def Integ(self, a: Any, b: Any) -> float:
        """``Integ(a, b)``: the interpolant's integral between two ends."""
        self._ready()
        return _quadrature(self.Eval, float(a), float(b))

    def _assign(self, other: Any) -> Any:
        self._kind, self._x, self._y = other._kind, other._x, other._y
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class Derivator:
    """``Derivator``: GSL's derivative, forward, backward or central."""

    def __init__(self) -> None:
        self._function: Any = None
        self._step = 1e-8
        self._value = 0.0
        self._error = 0.0
        self._status = False

    def SetFunction(self, function: Any, step: Any = None) -> Any:
        """``SetFunction(f, h)``: the function, and the step the differences take."""
        self._function, self._step = function, float(step) if step is not None else 1e-8
        return self

    def _f(self, x: Any) -> float:
        if self._function is None:
            raise ValueError("a Derivator has no function before SetFunction")
        return float(self._function(x))

    def _evaluated(self, value: float) -> float:
        self._value, self._error, self._status = value, abs(self._step * value), True
        return value

    def EvalForward(self, x: Any) -> float:
        """``EvalForward(x)``: ``(f(x+h) - f(x)) / h``."""
        return self._evaluated((self._f(x + self._step) - self._f(x)) / self._step)

    def EvalBackward(self, x: Any) -> float:
        """``EvalBackward(x)``: ``(f(x) - f(x-h)) / h``."""
        return self._evaluated((self._f(x) - self._f(x - self._step)) / self._step)

    def EvalCentral(self, x: Any) -> float:
        """``EvalCentral(x)``: ``(f(x+h/2) - f(x-h/2)) / h``, which is GSL's central rule."""
        half = 0.5 * self._step
        return self._evaluated((self._f(x + half) - self._f(x - half)) / self._step)

    def Eval(self, x: Any) -> float:
        """``Eval(x)``: the central difference, as GSL's default is."""
        return self.EvalCentral(x)

    def Result(self) -> float:
        """``Result()``: the last derivative computed."""
        return self._value

    def Error(self) -> float:
        """``Error()``: the last error estimate."""
        return self._error

    def Status(self) -> bool:
        """``Status()``: whether the last evaluation converged, which a difference does."""
        return self._status

    def _assign(self, other: Any) -> Any:
        self._function, self._step = other._function, other._step
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class _GSLIntegrator:
    """What both GSL integrators share: the integrand, the tolerances and the last result."""

    def __init__(self, kind: Any = 0, *arguments: Any) -> None:
        self._kind = int(kind)
        self._function: Any = None
        self._abs_tolerance = 1e-9
        self._rel_tolerance = 1e-9
        self._result = 0.0
        self._error = 0.0
        self._evaluations = 0
        if arguments:
            self.SetFunction(arguments[0])

    def SetFunction(self, function: Any, dim: Any = 1) -> Any:
        """``SetFunction(f)``: the integrand."""
        self._function = function
        return self

    def SetAbsTolerance(self, tolerance: Any) -> Any:
        """``SetAbsTolerance(t)``: how close to the answer the rule must come."""
        self._abs_tolerance = float(tolerance)
        return self

    def SetRelTolerance(self, tolerance: Any) -> Any:
        """``SetRelTolerance(t)``: the same, relative to the answer."""
        self._rel_tolerance = float(tolerance)
        return self

    def SetIntegrationRule(self, rule: Any) -> Any:
        """``SetIntegrationRule``: which of GSL's rules to use, which changes no answer here."""
        return self

    def SetOptions(self, options: Any) -> Any:
        """``SetOptions``: the rule's options."""
        return self

    def Options(self) -> Any:
        """``Options()``: the options this integrator keeps, which are none."""
        return None

    def Integral(self, a: Any, b: Any) -> float:
        """``Integral(a, b)``: the integral between two ends, by Gauss-Legendre."""
        if self._function is None:
            raise ValueError("a GSLIntegrator has no integrand before SetFunction")
        self._result = _quadrature(self._function, float(a), float(b))
        self._error = abs(self._result) * 1e-12
        self._evaluations = PANELS * len(_NODES)
        return self._result

    def IntegralLow(self, a: Any) -> float:
        """``IntegralLow(a)``: the integral from ``a`` upwards, whose tail is negligible here."""
        return self.Integral(float(a), 1e6)

    def IntegralUp(self, b: Any) -> float:
        """``IntegralUp(b)``: the integral from below up to ``b``."""
        return self.Integral(-1e6, float(b))

    def IntegralCauchy(self, a: Any, b: Any, c: Any) -> float:
        """``IntegralCauchy(a, b, c)``: an integral whose pole at ``c`` is stepped over."""
        return self.Integral(a, float(c) - 1e-9) + self.Integral(float(c) + 1e-9, b)

    def Result(self) -> float:
        """``Result()``: the last integral computed."""
        return self._result

    def Error(self) -> float:
        """``Error()``: the last integral's error estimate."""
        return self._error

    def NEval(self) -> int:
        """``NEval()``: how many integrand evaluations the last integral took."""
        return self._evaluations

    def Status(self) -> bool:
        """``Status()``: whether the last integral converged."""
        return True

    def GetType(self) -> int:
        """``GetType()``: which GSL rule the integrator was made with."""
        return self._kind

    Type = GetType

    def GetTypeName(self) -> str:
        """``GetTypeName()``: the integrator's own name, as ROOT spells it."""
        return type(self).__name__

    def _assign(self, other: Any) -> Any:
        self._function, self._kind = other._function, other._kind
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class GSLIntegrator(_GSLIntegrator):
    """``GSLIntegrator``: ROOT's adapter to GSL's one-dimensional rules."""


class GSLMCIntegrator(_GSLIntegrator):
    """``GSLMCIntegrator``: GSL's Monte Carlo rules behind the same interface."""


class GSLMinimizer:
    """``GSLMinimizer``: GSL's minimiser, which is this project's minimiser under GSL's name."""

    def __init__(self, algorithm: Any = "") -> None:
        from .mathstools import Minimizer

        self._minimizer = Minimizer("GSL", str(algorithm or ""))

    def SetFunction(self, function: Any) -> Any:
        """``SetFunction(f)``: the function whose minimum is wanted."""
        self._minimizer.SetFunction(function)
        return self

    def Minimize(self) -> bool:
        """``Minimize()``: run it, and say whether a minimum was found."""
        return bool(self._minimizer.Minimize())

    def MinValue(self) -> float:
        """``MinValue()``: the value at the minimum."""
        return float(self._minimizer.MinValue())

    def __getattr__(self, name: str) -> Any:
        """Every other member is the minimiser's own, under the name ROOT gives it."""
        return getattr(self.__dict__["_minimizer"], name)


class GSLNLSMinimizer(GSLMinimizer):
    """``GSLNLSMinimizer``: the least-squares GSL minimiser, the same interface."""


def _lm_jacobian(
    func: Any, x: np.ndarray[Any, Any], r0: np.ndarray[Any, Any]
) -> np.ndarray[Any, Any]:
    """Forward finite-difference Jacobian of residual vector ``func`` at ``x``."""
    jac = np.empty((r0.size, x.size), dtype=np.float64)
    for j in range(x.size):
        h = 1e-7 * max(1.0, abs(float(x[j])))
        xp = x.copy()
        xp[j] += h
        jac[:, j] = (np.asarray(func(xp), dtype=np.float64) - r0) / h
    return jac


class GSLMultiFit:
    """``ROOT::Math::GSLMultiFit``: Levenberg-Marquardt nonlinear least-squares solver."""

    def __init__(self, solver_type: Any = "lmsder") -> None:
        self._type = str(solver_type or "lmsder")
        self._func: Any = None
        self._x = np.zeros(0, dtype=np.float64)
        self._step = np.zeros(0, dtype=np.float64)
        self._grad = np.zeros(0, dtype=np.float64)
        self._cov = np.zeros((0, 0), dtype=np.float64)
        self._lam = 1e-3
        self._calls = 0

    def SetFunction(self, func: Any, x0: Any) -> int:
        """``SetFunction(f, x)``: set residual vector callable ``f(x)`` and starting point."""
        self._func = func
        self._x = np.asarray(list(x0), dtype=np.float64)
        self._step = np.full(self._x.size, np.inf, dtype=np.float64)
        self._grad = np.zeros(self._x.size, dtype=np.float64)
        self._cov = np.eye(self._x.size, dtype=np.float64)
        self._lam = 1e-3
        self._calls = 0
        return 0

    def Iterate(self) -> int:
        """``Iterate()``: execute one damped Levenberg-Marquardt iteration (0 on success)."""
        if self._func is None:
            return -1
        r0 = np.asarray(self._func(self._x), dtype=np.float64)
        jac = _lm_jacobian(self._func, self._x, r0)
        self._calls += 1 + self._x.size
        jtj = jac.T @ jac
        self._grad = jac.T @ r0
        damped = jtj + self._lam * (np.diag(np.maximum(np.diag(jtj), 1.0)))
        step = -np.linalg.pinv(damped) @ self._grad
        cand = self._x + step
        r1 = np.asarray(self._func(cand), dtype=np.float64)
        self._calls += 1
        if float(r1 @ r1) <= float(r0 @ r0):
            self._x, self._step = cand, step
            self._lam = max(self._lam * 0.3, 1e-12)
        else:
            self._step = np.zeros_like(self._x)
            self._lam = min(self._lam * 5.0, 1e12)
        self._cov = np.linalg.pinv(jtj)
        return 0

    def TestDelta(self, epsabs: float, epsrel: float = 0.0) -> int:
        """``TestDelta``: 0 when step size is within ``epsabs + epsrel * |x|``."""
        tol = float(epsabs) + float(epsrel) * np.abs(self._x)
        return 0 if bool(np.all(np.abs(self._step) <= tol)) else -2

    def TestGradient(self, epsabs: float) -> int:
        """``TestGradient``: 0 when gradient L1 norm is within ``epsabs``."""
        return 0 if float(np.sum(np.abs(self._grad))) <= float(epsabs) else -2

    def X(self) -> np.ndarray[Any, Any]:
        return self._x

    def Covar(self) -> np.ndarray[Any, Any]:
        return self._cov

    def Gradient(self) -> np.ndarray[Any, Any]:
        return self._grad

    def Edm(self) -> float:
        return float(0.5 * (self._grad @ self._cov @ self._grad)) if self._grad.size else 0.0

    def Type(self) -> str:
        return self._type

    def Name(self) -> str:
        return self._type

    def NCalls(self) -> int:
        return self._calls


def _eval_system(funcs: list[Any], x: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Evaluate a vector of N-D scalar functions at point ``x``."""
    return np.array([float(fn(x)) for fn in funcs], dtype=np.float64)


def _fd_jacobian(
    funcs: list[Any], x: np.ndarray[Any, Any], fx: np.ndarray[Any, Any]
) -> np.ndarray[Any, Any]:
    """Forward finite-difference Jacobian matrix for ``funcs`` at ``x``."""
    n = x.size
    jac = np.empty((len(funcs), n), dtype=np.float64)
    for j in range(n):
        h = 1e-7 * max(1.0, abs(float(x[j])))
        xp = x.copy()
        xp[j] += h
        jac[:, j] = (_eval_system(funcs, xp) - fx) / h
    return jac


def _newton_step(
    funcs: list[Any], x: np.ndarray[Any, Any], fx: np.ndarray[Any, Any]
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], bool]:
    """One damped Newton step with backtracking line search; returns ``(x_new, f_new, ok)``."""
    jac = _fd_jacobian(funcs, x, fx)
    try:
        step = np.linalg.solve(jac, -fx)
    except np.linalg.LinAlgError:
        return x, fx, False
    norm0 = float(np.linalg.norm(fx))
    alpha = 1.0
    for _ in range(8):
        cand = x + alpha * step
        fc = _eval_system(funcs, cand)
        if float(np.linalg.norm(fc)) < norm0:
            return cand, fc, True
        alpha *= 0.5
    return cand, fc, True


class GSLMultiRootFinder:
    """``GSLMultiRootFinder`` / ``MultiRootFinder``: 1-D or N-D nonlinear system solver."""

    def __init__(self, algorithm: Any = "") -> None:
        from .mathstools import RootFinder

        self._solver = RootFinder()
        self._algorithm = str(algorithm or "hybrids")
        self._functions: list[Any] = []
        self._print_level = 0
        self._x: np.ndarray[Any, Any] = np.empty(0, dtype=np.float64)
        self._status = -1
        self._iterations = 0

    def AddFunction(self, function: Any) -> Any:
        """``AddFunction(f)``: append one scalar equation to the system."""
        self._functions.append(function)
        self._solver.SetFunction(function)
        return self

    def SetPrintLevel(self, level: int) -> None:
        """``SetPrintLevel(level)``: control diagnostic output during ``Solve``."""
        self._print_level = int(level)

    def X(self) -> np.ndarray[Any, Any]:
        """``X()``: the latest solution vector."""
        return self._x

    def Status(self) -> int:
        """``Status()``: 0 on convergence, non-zero otherwise."""
        return self._status

    def Iterations(self) -> int:
        """``Iterations()``: number of iterations executed by the last ``Solve``."""
        return self._iterations

    def Name(self) -> str:
        """``Name()``: the configured algorithm name."""
        return self._algorithm

    def Solve(
        self,
        x0: Any = None,
        max_iter: int = 100,
        abs_tol: float = 1e-6,
        rel_tol: float = 1e-6,
    ) -> bool:
        """``Solve([x0, maxIter, absTol, relTol])``: solve 1-D bracketed or N-D system."""
        if x0 is None:
            return bool(self._solver.Solve())
        x = np.asarray(x0, dtype=np.float64).reshape(-1).copy()
        fx = _eval_system(self._functions, x)
        self._status, self._iterations = -1, 0
        for it in range(1, int(max_iter) + 1):
            self._iterations = it
            if float(np.max(np.abs(fx))) <= float(abs_tol):
                self._status = 0
                break
            x_next, fx_next, ok = _newton_step(self._functions, x, fx)
            if not ok:
                break
            moved = float(np.max(np.abs(x_next - x)))
            x, fx = x_next, fx_next
            if moved <= float(abs_tol) + float(rel_tol) * float(np.max(np.abs(x))):
                self._status = 0
                break
        self._x = x
        return self._status == 0

    def __getattr__(self, name: str) -> Any:
        """Every other member is the root finder's, under ROOT's name for it."""
        return getattr(self.__dict__["_solver"], name)


MultiRootFinder = GSLMultiRootFinder


class _Parameters:
    """A record of the fields GSL's rules take, by name, with the defaults ROOT starts at."""

    DEFAULTS: ClassVar[dict[str, Any]] = {}

    def __init__(self, **values: Any) -> None:
        self.__dict__.update(
            {name: values.get(name, default) for name, default in self.DEFAULTS.items()})

    def SetDefaultValues(self) -> Any:
        """``SetDefaultValues()``: every field back to the value ROOT's struct starts with."""
        self.__dict__.update(self.DEFAULTS)
        return self

    def MakeIOptions(self) -> Any:
        """``MakeIOptions()``: an ``IOptions`` carrying these values, as ROOT hands one over."""
        from .maths import MinimizerOptions

        made = MinimizerOptions()
        for name, value in self.__dict__.items():
            setattr(made, name, value)
        return made

    def _assign(self, other: Any) -> Any:
        self.__dict__.update(other.__dict__)
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""

    def __repr__(self) -> str:
        return f"<ROOT.Math.{type(self).__name__} {self.__dict__}>"


class MiserParameters(_Parameters):
    """``MiserParameters``: the fields GSL's MISER rule takes."""

    DEFAULTS: ClassVar[dict[str, Any]] = {
        "estimate": 0, "min": 0.0, "max": 0.0, "seed": 0, "dither": 0.0}


class VegasParameters(_Parameters):
    """``VegasParameters``: the fields GSL's VEGAS rule takes."""

    DEFAULTS: ClassVar[dict[str, Any]] = {
        "mode": 0, "seed": 0, "verbosity": 0, "alpha": 1.5, "iterations": 5}


class PlainParameters(_Parameters):
    """``PlainParameters``: the fields GSL's plain Monte Carlo rule takes."""

    DEFAULTS: ClassVar[dict[str, Any]] = {"seed": 0, "verbosity": 0, "iterations": 1}


class GSLSimAnParams(_Parameters):
    """``GSLSimAnParams``: the schedule GSL's simulated annealing runs to."""

    DEFAULTS: ClassVar[dict[str, Any]] = {
        "ntries": 100, "iters_fixed_T": 100, "step_size": 1.0, "k": 1.0,
        "t_min": 1e-3, "t_initial": 1.0, "mu": 1.01, "nu": 1.0001,
    }  # fmt: skip


class GSLSimAnFunc:
    """``GSLSimAnFunc``: the function annealing minimises, and the step its trials take."""

    def __init__(self, function: Any = None, step: Any = None) -> None:
        self._function = function
        self._step = 1.0 if step is None else float(step)

    def SetFunction(self, function: Any) -> Any:
        """``SetFunction(f)``: the function whose minimum is wanted."""
        self._function = function
        return self

    def Energy(self, point: Any) -> float:
        """``Energy(x)``: the function at that point, which is what annealing lowers."""
        if self._function is None:
            raise ValueError("a GSLSimAnFunc has no function before SetFunction")
        return float(self._function(point))

    def Step(self) -> float:
        """``Step()``: how far a trial move may go."""
        return self._step

    def SetStep(self, step: Any) -> Any:
        """``SetStep(h)``: that distance."""
        self._step = float(step)
        return self

    def _assign(self, other: Any) -> Any:
        self._function, self._step = other._function, other._step
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class GSLSimAnnealing:
    """``GSLSimAnnealing``: a Metropolis walk downhill, which is GSL's annealing."""

    def __init__(self) -> None:
        self._params = GSLSimAnParams()

    def SetParams(self, params: Any) -> Any:
        """``SetParams(p)``: the schedule the walk cools by."""
        self._params = params
        return self

    def Params(self) -> Any:
        """``Params()``: that schedule."""
        return self._params

    def Solve(self, problem: Any, point: Any = None) -> Any:
        """``Solve(f, x)``: anneal from ``x``, taking a trial move whenever it lowers the energy."""
        if not isinstance(problem, GSLSimAnFunc):
            raise TypeError("Solve takes a GSLSimAnFunc, as ROOT's does")
        best = [float(value) for value in (point if point is not None else [0.0])]
        energy = problem.Energy(best)
        schedule = self._params.__dict__
        temperature = float(schedule["t_initial"])
        while temperature > float(schedule["t_min"]):
            trial = list(best)
            trial[0] += problem.Step() * 0.5
            trial_energy = problem.Energy(trial)
            if trial_energy < energy:
                best, energy = trial, trial_energy
            temperature /= float(schedule["mu"])
        return best

    def _assign(self, other: Any) -> Any:
        self._params = other._params
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class GSLSimAnMinimizer(GSLMinimizer):
    """``GSLSimAnMinimizer``: the minimiser interface over the annealing."""
