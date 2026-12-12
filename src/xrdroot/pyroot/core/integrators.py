"""``ROOT::Math``'s integrators: one variable's, a box's, and the options both start from.

``Integrator`` picks a rule by name - CERNLIB's Gauss, Gauss-Legendre, or GSL's adaptive,
singular and fixed ones - and ``IntegratorMultiDim`` one over a box: Genz and Malik's adaptive
cubature or GSL's three Monte Carlos. The rules are the engine's (:mod:`xrdroot.numerics.gsl`);
what is here is ROOT's way of asking for them - the defaults, the overloads, the counts of
evaluations it reports and the messages it prints.
"""

from __future__ import annotations

import itertools
import math
import sys
from collections.abc import Callable, Sequence
from typing import Any, ClassVar, NamedTuple

import numpy as np

from ...function.numeric import adaptively, integrate_by
from ...numerics import gsl
from .mathsmore import _Parameters
from .messages import message

__all__ = [
    "AdaptiveIntegratorMultiDim",
    "GSLIntegrator",
    "GSLMCIntegrator",
    "Integration",
    "IntegrationMultiDim",
    "IntegrationOneDim",
    "Integrator",
    "IntegratorMultiDim",
    "IntegratorMultiDimOptions",
    "IntegratorOneDim",
    "IntegratorOneDimOptions",
    "MCIntegration",
    "MiserParameters",
    "PlainParameters",
    "VegasParameters",
]


class IntegrationOneDim:
    """``ROOT::Math::IntegrationOneDim``: which rule ``Integrator`` integrates with."""

    kDEFAULT = -1
    kGAUSS, kLEGENDRE, kADAPTIVE, kADAPTIVESINGULAR, kNONADAPTIVE = range(5)


class Integration(IntegrationOneDim):
    """``ROOT::Math::Integration``: the same types, and the Gauss-Kronrod rules ``qag`` takes."""

    kGAUSS15, kGAUSS21, kGAUSS31, kGAUSS41, kGAUSS51, kGAUSS61 = range(1, 7)


class IntegrationMultiDim:
    """``ROOT::Math::IntegrationMultiDim``: which rule ``IntegratorMultiDim`` integrates with."""

    kDEFAULT = -1
    kADAPTIVE, kVEGAS, kMISER, kPLAIN = range(4)


class MCIntegration:
    """``ROOT::Math::MCIntegration``: GSL's three Monte Carlos, by the numbers they go by."""

    kDEFAULT = -1
    kVEGAS, kMISER, kPLAIN = 1, 2, 3


#: The names ``IntegratorOneDim::GetName`` gives each type, by its number.
ONE_DIM_NAMES = ("Gauss", "GaussLegendre", "Adaptive", "AdaptiveSingular", "NonAdaptive")
#: The names ``IntegratorMultiDim::GetName`` gives each type.
MULTI_DIM_NAMES = ("ADAPTIVE", "VEGAS", "MISER", "PLAIN")


def _type_named(name: Any, names: tuple[str, ...], where: str) -> int:
    """The type a name asks for, whatever its case; the default, with a warning, for another."""
    wanted = str(name).upper()
    for number, each in enumerate(names):
        if each.upper() == wanted:
            return number
    if wanted:
        message("Warning", f"ROOT::Math::{where}::GetType", f"Invalid type name specified {name}")
    return -1


class _Options:
    """What both kinds of options share: ROOT's static defaults, read and set by name."""

    #: The names the types go by.
    NAMES: ClassVar[tuple[str, ...]]
    #: The class ROOT names in the warning of an unknown type.
    OWNER: ClassVar[str]
    #: What the count beside the workspace is called when the options are printed.
    COUNT: ClassVar[str]
    _type: ClassVar[int]
    _abs_tolerance: ClassVar[float]
    _rel_tolerance: ClassVar[float]
    _workspace: ClassVar[int]
    _count: ClassVar[int]

    @classmethod
    def SetDefaultIntegrator(cls, name: Any) -> None:
        """``SetDefaultIntegrator(name)``: the rule an integrator made from now on uses."""
        kind = _type_named(name, cls.NAMES, cls.OWNER)
        if kind >= 0:
            cls._type = kind

    @classmethod
    def DefaultIntegratorType(cls) -> int:
        """``DefaultIntegratorType()``: the default rule's number."""
        return cls._type

    @classmethod
    def DefaultIntegrator(cls) -> str:
        """``DefaultIntegrator()``: the default rule's name."""
        return cls.NAMES[cls._type]

    @classmethod
    def SetDefaultRelTolerance(cls, value: float) -> None:
        """``SetDefaultRelTolerance(t)``: the relative tolerance integrators start with."""
        cls._rel_tolerance = float(value)

    @classmethod
    def DefaultRelTolerance(cls) -> float:
        """``DefaultRelTolerance()``: that tolerance."""
        return cls._rel_tolerance

    @classmethod
    def SetDefaultAbsTolerance(cls, value: float) -> None:
        """``SetDefaultAbsTolerance(t)``: the absolute tolerance integrators start with."""
        cls._abs_tolerance = float(value)

    @classmethod
    def DefaultAbsTolerance(cls) -> float:
        """``DefaultAbsTolerance()``: that tolerance."""
        return cls._abs_tolerance

    @classmethod
    def SetDefaultWKSize(cls, size: int) -> None:
        """``SetDefaultWKSize(n)``: how many intervals, or numbers, the workspace holds."""
        cls._workspace = int(size)

    @classmethod
    def DefaultWKSize(cls) -> int:
        """``DefaultWKSize()``: that size."""
        return cls._workspace

    @classmethod
    def PrintDefault(cls, name: Any = None) -> None:
        """``PrintDefault()``: the defaults as ROOT lists them."""
        print(f"Default options for numerical integrator {name or cls.DefaultIntegrator()} : ")
        for label, value in (
            ("Absolute tolerance", cls._abs_tolerance),
            ("Relative tolerance", cls._rel_tolerance),
            ("Workspace size", cls._workspace),
            (cls.COUNT, cls._count),
        ):
            print(f"{label:>25} : {value:>15g}")

    GetDefaultIntegrator = DefaultIntegrator
    GetDefaultRelTolerance = DefaultRelTolerance
    GetDefaultAbsTolerance = DefaultAbsTolerance


class IntegratorOneDimOptions(_Options):
    """``ROOT::Math::IntegratorOneDimOptions``: what an ``Integrator`` starts with."""

    NAMES = ONE_DIM_NAMES
    OWNER = "IntegratorOneDim"
    COUNT = "Rule (Npoints)"
    _type = IntegrationOneDim.kADAPTIVESINGULAR
    _abs_tolerance = 1e-9
    _rel_tolerance = 1e-9
    _workspace = 1000
    _count = 3

    @classmethod
    def SetDefaultIntegrator(cls, name: Any) -> None:
        """``SetDefaultIntegrator(name)``: the rule, and the number of points that goes with it."""
        super().SetDefaultIntegrator(name)
        points = {IntegrationOneDim.kLEGENDRE: 10, IntegrationOneDim.kADAPTIVE: 3}
        cls._count = points.get(cls._type, cls._count)

    @classmethod
    def SetDefaultNPoints(cls, points: int) -> None:
        """``SetDefaultNPoints(n)``: Gauss-Legendre's order, or GSL's number for a rule."""
        cls._count = int(points)

    @classmethod
    def DefaultNPoints(cls) -> int:
        """``DefaultNPoints()``: that number."""
        return cls._count


class IntegratorMultiDimOptions(_Options):
    """``ROOT::Math::IntegratorMultiDimOptions``: what an ``IntegratorMultiDim`` starts with."""

    NAMES = MULTI_DIM_NAMES
    OWNER = "IntegratorMultiDim"
    COUNT = "(max) function calls"
    _type = IntegrationMultiDim.kADAPTIVE
    _abs_tolerance = 0.0
    _rel_tolerance = 1e-9
    _workspace = 100000
    _count = 100000

    @classmethod
    def SetDefaultNCalls(cls, calls: int) -> None:
        """``SetDefaultNCalls(n)``: how often the function may be called."""
        cls._count = int(calls)

    @classmethod
    def DefaultNCalls(cls) -> int:
        """``DefaultNCalls()``: that number."""
        return cls._count


class _Found(NamedTuple):
    """An integral as ROOT's getters read it: ``evaluations`` is -1 where a rule says none."""

    value: float = 0.0
    error: float = 0.0
    status: int = -1
    evaluations: int = -1


#: What GSL's error handler says of each status, by the source that raised it.
_GSL_SAID: dict[tuple[str, int], tuple[int, str]] = {
    ("qags.c", 11): (543, "number of iterations was insufficient"),
    ("qags.c", 18): (547, "cannot reach tolerance because of roundoff error"),
    ("qags.c", 21): (552, "bad integrand behavior found in the integration interval"),
    ("qags.c", 22): (562, "integral is divergent, or slowly convergent"),
    ("qags.c", 5): (567, "could not integrate function"),
    ("qag.c", 18): (247, "roundoff error prevents tolerance from being achieved"),
    ("qag.c", 21): (252, "bad integrand behavior found in the integration interval"),
    ("qag.c", 11): (257, "maximum number of subdivisions reached"),
    ("qng.c", 14): (189, "failed to reach tolerance with highest-order rule"),
}


def _gsl_status(source: str, status: int) -> int:
    """``status``, once GSL's handler has said what it means; success says nothing."""
    if status:
        line, text = _GSL_SAID[source, status]
        message("Error", "GSLError", f"Error {status} in {source} at {line} : {text}")
    return status


#: The integrand, and the two tolerances it is to be integrated within.
Task = tuple[Callable[[float], float], float, float]


class _GaussRule:
    """``GaussIntegrator``: CERNLIB's adaptive 16-point rule, with infinite ranges folded."""

    def finite(self, task: Task, a: float, b: float) -> _Found:
        """Over ``[a, b]``, with ROOT's warning where the rule gave up."""
        f, epsabs, epsrel = task
        value, error, met = gsl.gauss(f, a, b, epsabs or epsrel, epsrel or epsabs)
        if not met:
            message("Warning", "ROOT::Math::ROOT::Math::GausIntegrator",
                    f"Failed to reach the desired tolerance ; maxtol = {max(epsabs, epsrel):g}")
        return _Found(value, error, 0)

    def whole(self, task: Task) -> _Found:
        """Over the whole line."""
        return self.finite((gsl.folded_both(task[0]), *task[1:]), 0.0, 1.0)

    def up(self, task: Task, a: float) -> _Found:
        """From ``a`` upwards."""
        return self.finite((gsl.folded_up(task[0], a), *task[1:]), 0.0, 1.0)

    def low(self, task: Task, b: float) -> _Found:
        """From below up to ``b``."""
        return self.finite((gsl.folded_down(task[0], b), *task[1:]), 0.0, 1.0)


class _LegendreRule(_GaussRule):
    """``GaussLegendreIntegrator``: one rule of a chosen order, which estimates no error."""

    def __init__(self, points: int) -> None:
        self._points = points
        self._rules: dict[float, Any] = {}

    def finite(self, task: Task, a: float, b: float) -> _Found:
        """Over ``[a, b]``; the tolerance is how precisely the rule's nodes are known."""
        f, _epsabs, epsrel = task
        if epsrel not in self._rules:
            self._rules[epsrel] = gsl.legendre_nodes(self._points, epsrel)
        return _Found(gsl.gauss_legendre(f, a, b, self._rules[epsrel]), 0.0, 0, self._points)


class _GSLRule:
    """``GSLIntegrator``'s three ways over a finite range, and ``qagi``'s over an infinite one."""

    def __init__(self, kind: int, rule: int, limit: int) -> None:
        self._kind, self._key, self._limit = kind, rule, limit

    def finite(self, task: Task, a: float, b: float) -> _Found:
        """Over ``[a, b]``, the evaluations counted as ROOT counts them: intervals by points."""
        f, epsabs, epsrel = task
        if self._kind == IntegrationOneDim.kNONADAPTIVE:
            value, error, status, points = gsl.qng(f, a, b, epsabs, epsrel)
            return _Found(value, error, _gsl_status("qng.c", status), points)
        if self._kind == IntegrationOneDim.kADAPTIVE:
            found = gsl.qag(f, a, b, epsabs, epsrel, self._limit, self._key)
            points = (15, 21, 31, 41, 51, 61)[self._key - 1]
            return _Found(found.value, found.error, _gsl_status("qag.c", found.status),
                          found.intervals * points)  # fmt: skip
        return _counted(gsl.qags, f, (a, b, epsabs, epsrel, self._limit), (21, 21))

    def whole(self, task: Task) -> _Found:
        """Over the whole line; each of the rule's points is two of the function's."""
        f, epsabs, epsrel = task
        return _counted(gsl.qagi, f, (epsabs, epsrel, self._limit), (30, 15))

    def up(self, task: Task, a: float) -> _Found:
        """From ``a`` upwards."""
        f, epsabs, epsrel = task
        return _counted(gsl.qagiu, f, (a, epsabs, epsrel, self._limit), (15, 21))

    def low(self, task: Task, b: float) -> _Found:
        """From below up to ``b``."""
        f, epsabs, epsrel = task
        return _counted(gsl.qagil, f, (b, epsabs, epsrel, self._limit), (15, 21))


def _counted(rule: Callable[..., tuple[float, float, int]], f: Callable[[float], float],
             arguments: tuple[Any, ...], points: tuple[int, int]) -> _Found:  # fmt: skip
    """A QAGS integral with ``NEval`` as ROOT has it: its intervals times a number of points.

    ``points`` is how often the rule calls the function on an interval, and what ROOT multiplies
    by - 21 for the half-infinite ranges, whose rule has 15. Bisecting once takes two more
    applications of the rule and leaves one more interval.
    """
    calls = 0

    def counting(x: float) -> float:
        nonlocal calls
        calls += 1
        return f(x)

    value, error, status = rule(counting, *arguments)
    intervals = (calls // points[0] + 1) // 2
    return _Found(value, error, _gsl_status("qags.c", status), intervals * points[1])


def _led_by_a_function(arguments: tuple[Any, ...]) -> tuple[Any, tuple[Any, ...]]:
    """The function that leads a call's arguments, or none, and the arguments behind it."""
    if arguments and callable(arguments[0]):
        return arguments[0], arguments[1:]
    return None, arguments


def _kind_of(arguments: tuple[Any, ...], options: type[_Options]) -> int:
    """The type the first argument names or numbers, or the options' default for neither."""
    kind = arguments[0] if arguments else -1
    if isinstance(kind, str):
        kind = _type_named(kind, options.NAMES, options.OWNER)
    return int(kind) if int(kind) >= 0 else options.DefaultIntegratorType()


def _number_at(values: tuple[Any, ...], at: int, default: float) -> float:
    """The argument at ``at`` where there is one that is not negative, and the default else."""
    return float(values[at]) if len(values) > at and values[at] >= 0 else default


class IntegratorOneDim:
    """``ROOT::Math::IntegratorOneDim``: the integral of a function of one number over a range.

    ``Integrator(type, absTol, relTol, size, rule)``, or the same behind the function; what is
    left out, or negative, is the option's default. ``Integral`` has ROOT's overloads - a range,
    a list of the points to stop at, the whole line - each with the function in front or not.
    """

    def __init__(self, *arguments: Any) -> None:
        self._function, arguments = _led_by_a_function(arguments)
        options = IntegratorOneDimOptions
        self._kind = _kind_of(arguments, options)
        self._abs_tolerance = _number_at(arguments, 1, options.DefaultAbsTolerance())
        self._rel_tolerance = _number_at(arguments, 2, options.DefaultRelTolerance())
        size = int(_number_at(arguments, 3, 0)) or options.DefaultWKSize()
        points = int(_number_at(arguments, 4, 0)) or options.DefaultNPoints()
        self._rule = self._made(size, points)
        self._found = _Found()
        if self._kind == IntegrationOneDim.kLEGENDRE:
            self._found = _Found(evaluations=points)

    def _made(self, size: int, points: int) -> Any:
        """The rule this integrator's type names."""
        if self._kind == IntegrationOneDim.kGAUSS:
            return _GaussRule()
        if self._kind == IntegrationOneDim.kLEGENDRE:
            return _LegendreRule(points)
        return _GSLRule(self._kind, min(max(points, 1), 6), size)

    def SetFunction(self, function: Any, *rest: Any) -> None:
        """``SetFunction(f)``: the integrand, a function of one number."""
        self._function = function

    def _task(self) -> Task | None:
        """What is to be integrated - or nothing, once ROOT has said no function was given."""
        if self._function is None:
            print("GSLIntegrator - Error : Function has not been specified ", file=sys.stderr)
            return None
        function = self._function
        return (lambda x: float(function(x))), self._abs_tolerance, self._rel_tolerance

    def _take(self, arguments: tuple[Any, ...]) -> tuple[Any, ...]:
        """The arguments past the function, which becomes the integrand where one leads."""
        if arguments and callable(arguments[0]):
            self.SetFunction(arguments[0])
            return arguments[1:]
        return arguments

    def _answer(self, over: Callable[[Task], _Found]) -> float:
        task = self._task()
        if task is None:
            return 0.0
        self._found = over(task)
        return self._found.value

    def Integral(self, *arguments: Any) -> float:
        """``Integral([f,] a, b)``, ``Integral([f,] points)`` or ``Integral([f])``."""
        bounds = self._take(arguments)
        if not bounds:
            return self._answer(self._rule.whole)
        if len(bounds) == 1:
            return self._answer(lambda task: self._between(task, [float(x) for x in bounds[0]]))
        a, b = float(bounds[0]), float(bounds[1])
        return self._answer(lambda task: self._rule.finite(task, a, b))

    def _between(self, task: Task, points: list[float]) -> _Found:
        """From the first point to the last, each stretch between two of them on its own.

        GSL's ``qagp`` extrapolates over all the stretches together; taken one by one they
        meet the same tolerance, and a singular point is an end of its stretches either way.
        """
        parts = [self._rule.finite(task, a, b) for a, b in itertools.pairwise(points)]
        return _Found(
            math.fsum(part.value for part in parts),
            math.fsum(part.error for part in parts),
            max((part.status for part in parts), default=-1),
            sum(part.evaluations for part in parts),
        )

    def IntegralUp(self, *arguments: Any) -> float:
        """``IntegralUp([f,] a)``: the integral from ``a`` to infinity."""
        (a,) = self._take(arguments)
        return self._answer(lambda task: self._rule.up(task, float(a)))

    def IntegralLow(self, *arguments: Any) -> float:
        """``IntegralLow([f,] b)``: the integral from minus infinity to ``b``."""
        (b,) = self._take(arguments)
        return self._answer(lambda task: self._rule.low(task, float(b)))

    def IntegralCauchy(self, *arguments: Any) -> float:
        """``IntegralCauchy([f,] a, b, c)``: the principal value of ``f(x) / (x - c)``.

        The pole is taken out - ``f(c)`` times a logarithm - and what is left has none.
        """
        a, b, c = (float(each) for each in self._take(arguments))
        return self._answer(lambda task: self._principal(task, (a, b), c))

    def _principal(self, task: Task, ends: tuple[float, float], c: float) -> _Found:
        f, *tolerances = task
        (a, b), at_pole = ends, f(c)
        smooth = (
            lambda x: (f(x) - at_pole) / (x - c) if x != c else 0.0,
            tolerances[0],
            tolerances[1],
        )
        found = self._between(smooth, [a, c, b])
        return found._replace(value=found.value + at_pole * math.log((b - c) / (c - a)))

    def __call__(self, x: Any) -> float:
        """``operator()(x)``: the integral from minus infinity up to ``x``."""
        return self.IntegralLow(x)

    def Result(self) -> float:
        """``Result()``: the last integral."""
        return self._found.value

    def Error(self) -> float:
        """``Error()``: the last integral's error estimate."""
        return self._found.error

    def Status(self) -> int:
        """``Status()``: the rule's own status, 0 when it converged and -1 before any integral."""
        return self._found.status

    def NEval(self) -> int:
        """``NEval()``: how often the function was called, or -1 from a rule that does not say."""
        return self._found.evaluations

    def SetAbsTolerance(self, tolerance: Any) -> None:
        """``SetAbsTolerance(t)``: how near the answer must be."""
        self._abs_tolerance = float(tolerance)

    def SetRelTolerance(self, tolerance: Any) -> None:
        """``SetRelTolerance(t)``: the same, relative to the answer."""
        self._rel_tolerance = float(tolerance)

    def Name(self) -> str:
        """``Name()``: the rule's name."""
        return ONE_DIM_NAMES[self._kind]

    @staticmethod
    def GetName(kind: int) -> str:
        """``GetName(type)``: a rule's name, the default one's for a number that is none."""
        known = 0 <= int(kind) < len(ONE_DIM_NAMES)
        return ONE_DIM_NAMES[int(kind)] if known else IntegratorOneDimOptions.DefaultIntegrator()

    @staticmethod
    def GetType(name: Any) -> int:
        """``GetType(name)``: a rule's number."""
        return _type_named(name, ONE_DIM_NAMES, "IntegratorOneDim")


Integrator = IntegratorOneDim


def _by_default_rule(f: Callable[[Any], Any], pairs: Sequence[tuple[float, float]],
                     precision: float) -> Any:  # fmt: skip
    """Each range's integral by the session's default rule, as ``TF1::IntegralOneDim`` has it.

    The precision is both tolerances, or where it is nought the options' own. CERNLIB's rule
    over finite ranges is done for all of them at once; whatever does not converge is done
    again by itself, for the message ROOT has of it.
    """
    options, kind = IntegratorOneDimOptions, IntegratorOneDimOptions.DefaultIntegratorType()
    absolute = precision if precision > 0 else options.DefaultAbsTolerance()
    relative = precision if precision > 0 else options.DefaultRelTolerance()
    if kind == IntegrationOneDim.kADAPTIVESINGULAR:
        return adaptively(f, pairs, absolute, relative)
    if kind == IntegrationOneDim.kGAUSS and np.isfinite(pairs).all():
        lows, highs = np.transpose(pairs)
        totals, met = gsl.gauss_many(f, lows, highs, absolute, relative)
        if met.all():
            return totals
    one = IntegratorOneDim(lambda x: f(np.array([x]))[0], kind, absolute, relative)
    return [_over_ends(one, low, high) for low, high in pairs]


def _over_ends(one: IntegratorOneDim, low: float, high: float) -> float:
    """An integral whose ends may be infinite, by the overload that has it."""
    if low == -math.inf:
        return one.Integral() if high == math.inf else one.IntegralLow(high)
    return one.IntegralUp(low) if high == math.inf else one.Integral(low, high)


integrate_by(_by_default_rule)


class GSLIntegrator(IntegratorOneDim):
    """``ROOT::Math::GSLIntegrator``: GSL's rules, made with the tolerances or with a type.

    ``GSLIntegrator(absTol, relTol, size)`` is the singular one; with a type in front,
    ``GSLIntegrator(type, [rule,] absTol, relTol, size)``, as ROOT's three constructors - whose
    defaults are their own, a relative tolerance of 1e-6 among them, and not the options'.
    """

    def __init__(self, *arguments: Any) -> None:
        kind: Any = IntegrationOneDim.kADAPTIVESINGULAR
        rule = 0
        if arguments and isinstance(arguments[0], (int, str)):
            kind, arguments = arguments[0], arguments[1:]
            if arguments and isinstance(arguments[0], int):
                rule, arguments = int(arguments[0]), arguments[1:]
        given = (*arguments, *(1e-9, 1e-6, 1000)[len(arguments):])
        super().__init__(kind, *given, rule)

    def SetIntegrationRule(self, rule: Any) -> None:
        """``SetIntegrationRule(rule)``: which Gauss-Kronrod rule the adaptive type applies."""
        self._rule = _GSLRule(self._kind, int(rule), self._rule._limit)

    def GetType(self) -> int:  # type: ignore[override]
        """``GetType()``: the type's number."""
        return self._kind

    def GetTypeName(self) -> str:
        """``GetTypeName()``: the type's name."""
        return self.Name()


class VegasParameters(_Parameters):
    """``ROOT::Math::VegasParameters``: the damping, the iterations, the stage and the mode."""

    DEFAULTS: ClassVar[dict[str, Any]] = {
        "alpha": 1.5, "iterations": 5, "stage": 0, "mode": 1, "verbose": -1}  # fmt: skip


class MiserParameters(_Parameters):
    """``ROOT::Math::MiserParameters``: how MISER shares its calls out.

    The least calls for a region and for cutting one grow with the dimension the record is made
    for, ten unless it says.
    """

    DEFAULTS: ClassVar[dict[str, Any]] = {"estimate_frac": 0.1, "dither": 0.0, "alpha": 2.0}

    def __init__(self, dim: int = 10, **values: Any) -> None:
        super().__init__()
        self.SetDefaultValues(dim)
        self.__dict__.update(values)

    def SetDefaultValues(self, dim: int = 10) -> Any:
        """``SetDefaultValues(dim)``: the values for a function of ``dim`` numbers."""
        super().SetDefaultValues()
        self.min_calls = 16 * int(dim) if int(dim) > 0 else 160
        self.min_calls_per_bisection = 32 * self.min_calls
        return self


class PlainParameters(_Parameters):
    """``ROOT::Math::PlainParameters``: the plain Monte Carlo has nothing to set."""


class _Box:
    """What both integrators over a box share: the function, the last answer and its getters."""

    def __init__(self) -> None:
        self._function: Any = None
        self._dim = 0
        self._found = _Found(evaluations=0)

    def SetFunction(self, function: Any, dim: Any = 0, *rest: Any) -> None:
        """``SetFunction(f)``: the integrand, a function of an array of numbers.

        A function object says how many it takes; a plain one is given with the number.
        """
        self._function = function
        ndim = getattr(function, "NDim", None)
        self._dim = int(ndim()) if callable(ndim) else int(dim)

    def Integral(self, *arguments: Any) -> float:
        """``Integral([f,] a, b)``: the integral over the box from corner ``a`` to corner ``b``."""
        if len(arguments) == 3:
            self.SetFunction(arguments[0])
            arguments = arguments[1:]
        if self._function is None:
            return 0.0
        low, high = ([float(x) for x in corner] for corner in arguments)
        if len(low) != len(high) or not low:
            raise ValueError(
                "the box to integrate over takes as many lower corners as upper ones, at "
                f"least one of each; got {len(low)} and {len(high)}."
            )
        dim = self._dim or len(low)
        self._found = self._over(low[:dim], high[:dim])
        return self._found.value

    def _over(self, low: list[float], high: list[float]) -> _Found:
        raise NotImplementedError

    def _value(self, point: Any) -> float:
        """The integrand at one point, as a number."""
        return float(self._function(point))

    def Result(self) -> float:
        """``Result()``: the last integral."""
        return self._found.value

    def Error(self) -> float:
        """``Error()``: the last integral's error estimate."""
        return self._found.error

    def Status(self) -> int:
        """``Status()``: 0 for an integral that met its tolerance, -1 before any."""
        return self._found.status

    def NEval(self) -> int:
        """``NEval()``: how often the function was called."""
        return self._found.evaluations


class AdaptiveIntegratorMultiDim(_Box):
    """``ROOT::Math::AdaptiveIntegratorMultiDim``: Genz and Malik's adaptive cubature.

    ``AdaptiveIntegratorMultiDim([f,] absTol, relTol, maxCalls, size)``. It is for two to
    fifteen dimensions: for any other number ROOT warns and answers zero, and so does this.
    """

    def __init__(self, *arguments: Any) -> None:
        super().__init__()
        function, arguments = _led_by_a_function(arguments)
        if function is not None:
            self.SetFunction(function)
        options = IntegratorMultiDimOptions
        self._abs_tolerance = _number_at(arguments, 0, options.DefaultAbsTolerance())
        self._rel_tolerance = _number_at(arguments, 1, options.DefaultRelTolerance())
        self._calls = int(_number_at(arguments, 2, 0)) or options.DefaultNCalls()
        self._size = int(_number_at(arguments, 3, 0)) or options.DefaultWKSize()
        self._least = 0
        self._relative = 0.0

    def _over(self, low: list[float], high: list[float]) -> _Found:
        if not 2 <= len(low) <= 15:
            message("Warning", "ROOT::Math::AdaptiveIntegratorMultiDim::Integral",
                    f"Wrong function dimension; n = {len(low)}")
            return _Found(0.0, 0.0, 3, 0)
        from ...roofit.cubature import adaptive_integral

        found = adaptive_integral(self._value, low, high, self._abs_tolerance,
                                  self._rel_tolerance, self._calls, self._least,
                                  self._size)  # fmt: skip
        self._relative = found.relerr
        return _Found(found.value, abs(found.value) * found.relerr, found.status, found.neval)

    def RelError(self) -> float:
        """``RelError()``: the last error over the last integral."""
        return self._relative

    def SetAbsTolerance(self, tolerance: Any) -> None:
        """``SetAbsTolerance(t)``: how near the answer must be."""
        self._abs_tolerance = float(tolerance)

    def SetRelTolerance(self, tolerance: Any) -> None:
        """``SetRelTolerance(t)``: the same, relative to the answer."""
        self._rel_tolerance = float(tolerance)

    def SetMinPts(self, points: int) -> None:
        """``SetMinPts(n)``: the least calls before an answer is taken."""
        self._least = int(points)

    def SetMaxPts(self, points: int) -> None:
        """``SetMaxPts(n)``: the most calls to make."""
        self._calls = int(points)

    def SetSize(self, size: int) -> None:
        """``SetSize(n)``: how many numbers the table of regions holds."""
        self._size = int(size)


class GSLMCIntegrator(_Box):
    """``ROOT::Math::GSLMCIntegrator``: GSL's VEGAS, MISER or plain Monte Carlo.

    ``GSLMCIntegrator(type, absTol, relTol, calls)``, the type a number or a name. A Monte
    Carlo makes the calls it is given and stops, whatever the tolerances say. The generator
    outlives an integral, so the next one goes on along the same stream, as ROOT's does.
    """

    def __init__(self, kind: Any = MCIntegration.kVEGAS, absTol: float = -1, relTol: float = -1,
                 calls: int = 0) -> None:  # fmt: skip
        super().__init__()
        if isinstance(kind, str):
            kind = self._named(kind)
        self._kind = int(kind) if int(kind) > 0 else MCIntegration.kVEGAS
        self._calls = int(calls) or IntegratorMultiDimOptions.DefaultNCalls()
        self._rng = gsl.Uniforms()
        self._parameters: Any = None
        self._vegas = gsl.Vegas()

    @staticmethod
    def _named(name: str) -> int:
        if name.upper() in MULTI_DIM_NAMES[1:]:
            return MULTI_DIM_NAMES.index(name.upper())
        message("Warning", "ROOT::Math::GSLMCIntegration::SetTypeName",
                "Invalid integration type : use Vegas as default")
        return MCIntegration.kVEGAS

    def SetParameters(self, parameters: Any) -> None:
        """``SetParameters(p)``: the record of the rule this integrator is, or GSL's complaint."""
        wanted = {MCIntegration.kVEGAS: VegasParameters, MCIntegration.kMISER: MiserParameters}
        if not isinstance(parameters, wanted.get(self._kind, ())):
            print(" Parameters type is different from integration type", file=sys.stderr)
            return
        self._parameters = parameters
        if self._kind == MCIntegration.kVEGAS:
            for name in ("alpha", "iterations", "stage", "mode"):
                setattr(self._vegas, name, getattr(parameters, name))

    def SetMode(self, mode: int) -> None:
        """``SetMode(mode)``: importance (1), importance only (0) or stratified (-1) sampling."""
        self._vegas.mode = int(mode)

    def _miser(self) -> Any:
        """MISER with the record it was given, or the defaults for the function's dimension."""
        if self._parameters is None:
            return gsl.Miser()
        fields = ("estimate_frac", "min_calls", "min_calls_per_bisection", "alpha", "dither")
        return gsl.Miser(**{name: getattr(self._parameters, name) for name in fields})

    def _over(self, low: list[float], high: list[float]) -> _Found:
        rule = (self._vegas.integrate, None, gsl.monte_carlo)[self._kind - 1]
        value, error = (rule or self._miser().integrate)(
            self._value, low, high, self._calls, self._rng)
        return _Found(value, error, 0, self._calls)

    def Sigma(self) -> float:
        """``Sigma()``: the error of VEGAS's last iteration alone, which the others have not."""
        return float(self._vegas.sigma)

    def ChiSqr(self) -> float:
        """``ChiSqr()``: VEGAS's chi-squared per degree of freedom over its iterations."""
        return float(self._vegas.chisq)

    def GetType(self) -> int:
        """``GetType()``: the rule's number."""
        return self._kind

    def GetTypeName(self) -> str:
        """``GetTypeName()``: the rule's name."""
        return MULTI_DIM_NAMES[self._kind]


class IntegratorMultiDim:
    """``ROOT::Math::IntegratorMultiDim``: the integral of a function of several numbers.

    ``IntegratorMultiDim([f,] type, absTol, relTol, calls)`` is one of the two classes above,
    chosen by type, and every call goes to it.
    """

    def __init__(self, *arguments: Any) -> None:
        function, arguments = _led_by_a_function(arguments)
        if arguments and isinstance(arguments[0], bool):
            arguments = arguments[1:]
        kind = _kind_of(arguments, IntegratorMultiDimOptions)
        settings = arguments[1:]
        self._rule: Any = (
            AdaptiveIntegratorMultiDim(*settings)
            if kind == IntegrationMultiDim.kADAPTIVE
            else GSLMCIntegrator(kind, *settings)
        )
        if function is not None:
            self._rule.SetFunction(function)

    def Name(self) -> str:
        """``Name()``: the rule's name."""
        kinds = {GSLMCIntegrator: "GetTypeName"}
        named = kinds.get(type(self._rule))
        return str(getattr(self._rule, named)()) if named else MULTI_DIM_NAMES[0]

    def GetIntegrator(self) -> Any:
        """``GetIntegrator()``: the rule itself."""
        return self._rule

    def __getattr__(self, name: str) -> Any:
        """Every other member is the rule's own."""
        return getattr(self.__dict__["_rule"], name)
