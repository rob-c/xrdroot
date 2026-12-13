"""UNU.RAN's strings: ``"normal(3.,0.75); domain=(0,inf)"`` and ``"method=tdr; c=0"``.

A string is a list of ``key=value`` between semicolons, the first being the distribution or the
method, with or without its ``distr=`` or ``method=``. Case and spaces do not matter.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

from ...errors import UnsupportedFeatureError
from ...function import rootmath
from ...unuran import SetupError

__all__ = ["Described", "Method", "described", "method"]

Parameters = tuple[float, ...]


class Method(NamedTuple):
    """A method's name, and the settings given with it, as they were written."""

    name: str
    settings: dict[str, str]


class Described(NamedTuple):
    """One of UNU.RAN's standard distributions, with its parameters."""

    name: str
    density: Callable[[float], float]
    mode: float
    domain: tuple[float, float]
    discrete: bool


class _Standard(NamedTuple):
    """A standard distribution: what its parameters are if they are not given, its density,
    and its mode and domain as functions of them."""

    defaults: Parameters
    density: Callable[..., float]
    mode: Callable[..., float]
    domain: Callable[..., tuple[float, float]]


def _everywhere(*_: float) -> tuple[float, float]:
    return -math.inf, math.inf


def _from_second(_: float, start: float = 0.0, *__: float) -> tuple[float, float]:
    return start, math.inf


def _gamma_mode(shape: float, scale: float, start: float) -> float:
    return start + scale * max(0.0, shape - 1.0)


def _beta_mode(p: float, q: float) -> float:
    return (p - 1.0) / (p + q - 2.0) if p > 1.0 and q > 1.0 else 0.5


def _binomial(k: float, n: float, p: float) -> float:
    return float(rootmath.binomial_pdf(int(k), p, int(n)))


def _geometric(k: float, p: float) -> float:
    return float(p * (1.0 - p) ** k) if k >= 0 else 0.0


#: The continuous ones, by UNU.RAN's names and in its parameters' order.
CONTINUOUS = {
    "normal": _Standard((0.0, 1.0), lambda x, m, s: rootmath.normal_pdf(x, s, m),
                        lambda m, s: m, _everywhere),
    "cauchy": _Standard((0.0, 1.0), lambda x, m, s: rootmath.cauchy_pdf(x, s, m),
                        lambda m, s: m, _everywhere),
    "exponential": _Standard((1.0, 0.0),
                             lambda x, s, start: rootmath.exponential_pdf(x, 1.0 / s, start),
                             lambda s, start: start, _from_second),
    "gamma": _Standard((math.nan, 1.0, 0.0),
                       lambda x, shape, scale, start: rootmath.gamma_pdf(x, shape, scale, start),
                       _gamma_mode, lambda shape, scale, start: (start, math.inf)),
    "chisquare": _Standard((math.nan,), lambda x, n: rootmath.chisquared_pdf(x, n),
                           lambda n: max(0.0, n - 2.0), lambda n: (0.0, math.inf)),
    "student": _Standard((math.nan,), lambda x, n: rootmath.tdistribution_pdf(x, n),
                         lambda n: 0.0, _everywhere),
    "beta": _Standard((math.nan, math.nan), lambda x, p, q: rootmath.beta_pdf(x, p, q),
                      _beta_mode, lambda p, q: (0.0, 1.0)),
    "uniform": _Standard((0.0, 1.0), lambda x, a, b: float(a <= x <= b) / (b - a),
                         lambda a, b: 0.5 * (a + b), lambda a, b: (a, b)),
}  # fmt: skip

#: The discrete ones.
DISCRETE = {
    "poisson": _Standard((math.nan,), lambda k, mu: rootmath.poisson_pdf(int(k), mu),
                         lambda mu: int(mu), lambda mu: (0, math.inf)),
    "binomial": _Standard((math.nan, math.nan), _binomial,
                          lambda n, p: int((n + 1) * p), lambda n, p: (0, int(n))),
    "geometric": _Standard((math.nan,), _geometric, lambda p: 0, lambda p: (0, math.inf)),
}  # fmt: skip

#: What UNU.RAN's strings may also begin with, and which is not here.
ELSEWHERE = frozenset((
    "cont discr cemp burr chi extremei extremeii f gig ghyp hyperbolic ig "
    "laplace logistic lomax lognormal multistudent pareto powerexponential rayleigh slash "
    "triangular vg weibull hypergeometric logarithmic negativebinomial zipf").split())  # fmt: skip


def described(text: str) -> Described:
    """The distribution a string is of; :class:`SetupError` if it is not one."""
    (_, first), *rest = _parts(text, "distr")
    name, parameters = _with_parameters(first)
    standard = (CONTINUOUS | DISCRETE).get(name)
    if standard is None and name in ELSEWHERE:
        raise UnsupportedFeatureError(
            f"UNU.RAN's distribution {name!r} is not one that xrdroot makes from a string; give "
            "its density to a TUnuranContDist or a TUnuranDiscrDist instead."
        )
    if standard is None:
        raise SetupError(f"unknown distribution: '{name}'")
    given = (*parameters, *standard.defaults[len(parameters) :])
    if len(given) != len(standard.defaults) or any(math.isnan(each) for each in given):
        raise SetupError(f"invalid number of parameters for distribution '{name}'")
    made = Described(name, _of(standard.density, given), standard.mode(*given),
                     standard.domain(*given), name in DISCRETE)  # fmt: skip
    for key, value in rest:
        made = _adjusted(made, key, value)
    return made


def _of(density: Callable[..., float], given: Parameters) -> Callable[[float], float]:
    return lambda x: float(density(x, *given))


def _adjusted(made: Described, key: str, value: str) -> Described:
    """A distribution with its domain cut, or its mode moved, by a ``key=value`` after it."""
    numbers = _numbers(value)
    if key == "domain" and len(numbers) == 2 and numbers[0] < numbers[1]:
        low, high = max(made.domain[0], numbers[0]), min(made.domain[1], numbers[1])
        return made._replace(domain=(low, high), mode=min(max(made.mode, low), high))
    if key == "mode" and len(numbers) == 1:
        return made._replace(mode=numbers[0])
    raise UnsupportedFeatureError(
        f"{key}={value} is not a setting of a UNU.RAN distribution that xrdroot reads from a "
        "string; domain=(low,high) and mode=x are."
    )


def method(text: str) -> Method:
    """The method a string is of, and its settings."""
    (_, name), *rest = _parts(text, "method")
    return Method(name, dict(rest))


def _parts(text: str, first: str) -> list[tuple[str, str]]:
    """``key=value;key=value`` in pairs, the first one's key being given where it is left out."""
    parts = ["".join(part.split()).lower() for part in text.split(";")]
    pairs = [(key, value) for key, _, value in (part.partition("=") for part in parts if part)]
    if not pairs:
        raise SetupError("the string is empty")
    key, value = pairs[0]
    return [(first, value or key), *pairs[1:]]


def _with_parameters(text: str) -> tuple[str, Parameters]:
    name, _, inside = text.partition("(")
    return name, _numbers(inside)


def _numbers(text: str) -> Parameters:
    try:
        return tuple(float(each) for each in text.strip("()").split(",") if each)
    except ValueError:
        raise SetupError(f"not a list of numbers: '{text}'") from None
