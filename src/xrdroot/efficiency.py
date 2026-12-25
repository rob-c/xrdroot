"""Binomial efficiencies and intervals backed by standalone ``pyhist.efficiency``."""

from __future__ import annotations

import math

from pyhist.efficiency import (
    BIN_PRIOR,
    EFFICIENCIES,
    METHODS,
    POSTERIOR_MODE,
    SHORTEST_INTERVAL,
    USE_WEIGHTS,
    Efficiency,
    beta_quantile,
    regularized_beta,
)
from pyhist.errors import use_error_types as _use_error_types
from pymaths.distributions import binomial_pdf, normal_quantile

from . import display as _display  # noqa: F401 - installs display hooks
from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "BIN_PRIOR",
    "EFFICIENCIES",
    "METHODS",
    "POSTERIOR_MODE",
    "SHORTEST_INTERVAL",
    "USE_WEIGHTS",
    "Efficiency",
    "agresti_coull",
    "beta_cdf",
    "beta_central_interval",
    "beta_quantile",
    "beta_quantile_c",
    "clopper_pearson",
    "feldman_cousins",
    "feldman_cousins_interval",
    "normal_interval",
    "regularized_beta",
    "wilson_interval",
]

#: How close the two searches in :func:`feldman_cousins_interval` must come to the boundary.
#: ROOT's ``BinomialNeymanInterval::Calculate`` stops at the same 1e-9.
FC_TOLERANCE = 1e-9


def beta_quantile_c(probability: float, a: float, b: float) -> float:
    """The quantile counted from the top, which is ROOT's ``ROOT::Math::beta_quantile_c``.

    It answers the ``x`` with ``P(X > x) = probability``, which is the same ``x`` the
    complementary probability gives from the bottom; that identity is exact, where subtracting
    two quantiles from one would lose the digits the subtraction cancels.
    """
    return beta_quantile(1.0 - probability, a, b)


def beta_cdf(x: float, a: float, b: float) -> float:
    """The Beta law's own cumulative function, ROOT's ``ROOT::Math::beta_cdf``."""
    return regularized_beta(x, a, b)


def _within(value: float, upper: bool) -> float:
    """A boundary kept inside ``[0, 1]``, which is the clamp every frequentist end does."""
    if upper:
        return 1.0 if value > 1.0 else value
    return 0.0 if value < 0.0 else value


def normal_interval(total: float, passed: float, level: float, upper: bool) -> float:
    """The normal approximation to a binomial interval, ROOT's ``TEfficiency::Normal``.

    A sample of no trials says nothing, so its whole interval is ``[0, 1]`` rather than a
    division by zero.
    """
    if total == 0:
        return 1.0 if upper else 0.0
    alpha = (1.0 - level) / 2
    average = passed / total
    sigma = math.sqrt(average * (1 - average) / total)
    delta = normal_quantile(1 - alpha, sigma)
    return _within(average + delta if upper else average - delta, upper)


def wilson_interval(total: float, passed: float, level: float, upper: bool) -> float:
    """Wilson's score interval, ROOT's ``TEfficiency::Wilson``.

    Its centre is not the observed ratio but a mode pulled towards a half by the normal
    quantile, which is what keeps the interval inside ``[0, 1]`` where the normal one has to
    be clamped.
    """
    if total == 0:
        return 1.0 if upper else 0.0
    alpha = (1.0 - level) / 2
    average = passed / total
    kappa = normal_quantile(1 - alpha, 1.0)
    mode = (passed + 0.5 * kappa * kappa) / (total + kappa * kappa)
    delta = (
        kappa
        / (total + kappa * kappa)
        * math.sqrt(total * average * (1 - average) + kappa * kappa / 4)
    )
    return _within(mode + delta if upper else mode - delta, upper)


def agresti_coull(total: float, passed: float, level: float, upper: bool) -> float:
    """Agresti and Coull's adjusted-Wald interval, ROOT's ``TEfficiency::AgrestiCoull``."""
    alpha = (1.0 - level) / 2
    kappa = normal_quantile(1 - alpha, 1.0)
    mode = (passed + 0.5 * kappa * kappa) / (total + kappa * kappa)
    delta = kappa * math.sqrt(mode * (1 - mode) / (total + kappa * kappa))
    return _within(mode + delta if upper else mode - delta, upper)


def clopper_pearson(total: float, passed: float, level: float, upper: bool) -> float:
    """The exact interval of Clopper and Pearson, ROOT's ``TEfficiency::ClopperPearson``.

    Each end is a Beta quantile of the observed counts: every trial passing puts the upper end
    at one, and none passing puts the lower end at zero, which the quantile itself cannot say.
    """
    alpha = (1.0 - level) / 2
    if upper:
        return 1.0 if passed == total else beta_quantile(1 - alpha, passed + 1, total - passed)
    return 0.0 if passed == 0 else beta_quantile(alpha, passed, total - passed + 1.0)


def beta_central_interval(level: float, a: float, b: float, upper: bool) -> float:
    """One end of an equal-tailed interval of a Beta law, ROOT's ``BetaCentralInterval``.

    A posterior with a shape that is not positive has no quantile to read, which the caller is
    told about rather than being handed a number that looks like an answer.
    """
    if a <= 0 or b <= 0:
        raise ValueError("a Beta law's two shapes must both be positive")
    return beta_quantile((1 + level) / 2 if upper else (1 - level) / 2, a, b)


def _likelihood_ratio(rho: float, x: int, n: int) -> float:
    """``L(rho) / L(rho_hat)`` at one outcome, the ordering the Neyman construction sorts by.

    A term that underflows to zero takes the whole product with it, since NaN would sort
    nowhere at all.
    """
    if x == 0:
        return float((1 - rho) ** n)
    if x == n:
        return float(rho**n)
    best = x / n
    first = (rho / best) ** x
    second = ((1 - rho) / (1 - best)) ** (n - x)
    return 0.0 if (first == 0.0 or second == 0.0) else float(first * second)


def _acceptance(rho: float, n: int, alpha: float) -> tuple[int, int]:
    """The ``[x_low, x_high]`` holding ``1 - alpha`` of the binomial law at this ``rho``.

    Outcomes join the set biggest likelihood ratio first, which is the Feldman-Cousins
    ordering, until the set holds as much probability as the confidence level asks for.
    """
    rows = sorted(
        ((_likelihood_ratio(rho, x, n), x) for x in range(n + 1)),
        key=lambda row: -row[0],
    )
    target = 1.0 - alpha
    low, high, total = n, 0, 0.0
    for _ratio, x in rows:
        if total >= target:
            break
        total += binomial_pdf(x, rho, n)
        low, high = min(low, x), max(high, x)
    return low, high


def _boundary(n: int, passed: float, alpha: float, lower: bool) -> float:
    """The ``rho`` at which this outcome joins or leaves the acceptance set, by bisection.

    The set shrinks as ``rho`` moves away from the observed ratio, so each end is monotone in
    ``rho`` and a bisection finds it; ROOT searches the same two ends the same way.
    """
    small, large, rho = 0.0, 1.0, 0.0
    while abs(large - small) > FC_TOLERANCE:
        rho = (small + large) / 2
        left, right = _acceptance(rho, n, alpha)
        outside = right < passed if lower else left > passed
        if outside == lower:
            small = rho
        else:
            large = rho
    return rho


def feldman_cousins_interval(total: float, passed: float, level: float) -> tuple[float, float]:
    """The Feldman-Cousins interval for a binomial ratio, as ``(lower, upper)``.

    It is a Neyman construction: the outcomes are ordered by likelihood ratio, so an interval
    never quotes a ratio the data disfavour against one they favour more.
    """
    alpha = 1.0 - level
    return (
        _boundary(int(total), passed, alpha, True),
        _boundary(int(total), passed, alpha, False),
    )


def feldman_cousins(total: float, passed: float, level: float, upper: bool) -> float:
    """One end of :func:`feldman_cousins_interval`, ROOT's ``TEfficiency::FeldmanCousins``."""
    low, high = feldman_cousins_interval(total, passed, level)
    return high if upper else low
