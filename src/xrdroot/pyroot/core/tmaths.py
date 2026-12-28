"""``TMath``: ROOT's mathematics namespace, function by function, by ROOT's names.

``ROOT.TMath.Gaus(x, 0, 1)`` and ``TMath::Prob(chi2, ndf)`` are this module's
functions, so ``TMath`` is the module itself in the namespace. The constants
are functions, as in ROOT (``TMath::Pi()``); the arrays ROOT takes as a count
and a pointer are taken as a count and anything indexable, only the first
``n`` of it used. Where ROOT's answer differs from the textbook's - the
``n - 1`` of ``RMS``, ``Poisson`` of a non-integer, ``Prob`` of no degrees of
freedom - it is ROOT's; the functions ROOT's fits are written in are those
:mod:`xrdroot.function.special` and :mod:`xrdroot.stats` compute as ROOT does.
"""

from __future__ import annotations

import math
import sys
from bisect import bisect_left
from typing import Any

import numpy as np

from ...cppstd.contraction import fmuladd
from ...efficiency import regularized_beta
from ...function import analytic, densities, special, vavilov
from ...function import distributions as dist
from ...stats import chisquare_quantile, incomplete_gamma, kolmogorov_prob, log_gamma, prob
from .messages import message
from .refs import store_many

# -- constants, as functions ------------------------------------------------------------------

#: Each constant ROOT's ``TMath`` has, as the function that answers it.
CONSTANTS = {
    "Pi": math.pi,
    "TwoPi": 2 * math.pi,
    "PiOver2": math.pi / 2,
    "PiOver4": math.pi / 4,
    "InvPi": 1 / math.pi,
    "RadToDeg": 180.0 / math.pi,
    "DegToRad": math.pi / 180.0,
    "Sqrt2": math.sqrt(2.0),
    "E": math.e,
    "Ln10": math.log(10.0),
    "LogE": math.log10(math.e),
    "C": 2.99792458e8,
    "Ccgs": 2.99792458e10,
    "CUncertainty": 0.0,
    "G": 6.67430e-11,
    "Gcgs": 6.67430e-8,
    "GUncertainty": 0.00015e-11,
    "GhbarC": 6.70883e-39,
    "GhbarCUncertainty": 0.00015e-39,
    "Gn": 9.80665,
    "GnUncertainty": 0.0,
    "H": 6.62607015e-34,
    "Hcgs": 6.62607015e-27,
    "HUncertainty": 0.0,
    "Hbar": 1.054571817e-34,
    "Hbarcgs": 1.054571817e-27,
    "HbarUncertainty": 0.0,
    "HC": 6.62607015e-34 * 2.99792458e8,
    "HCcgs": 6.62607015e-27 * 2.99792458e10,
    "K": 1.380649e-23,
    "Kcgs": 1.380649e-16,
    "KUncertainty": 0.0,
    "Sigma": 5.670374419e-8,
    "SigmaUncertainty": 0.0,
    "Na": 6.02214076e23,
    "NaUncertainty": 0.0,
    "R": 1.380649e-23 * 6.02214076e23,
    "RUncertainty": 0.0,
    "MWair": 28.9644,
    "Rgair": 1.380649e-23 * 6.02214076e23 / 28.9644 * 1000,
    "EulerGamma": 0.577215664901532860606512090082402431042,
    "Qe": 1.602176634e-19,
    "QeUncertainty": 0.0,
}


def _constant(value: float) -> Any:
    def constant() -> float:
        return value

    return constant


globals().update({name: _constant(value) for name, value in CONSTANTS.items()})


# -- one number at a time ---------------------------------------------------------------------


def _held(values: Any) -> tuple[Any, int]:
    """What an array, or an iterator into a container, reads from, and from which element."""
    for owner, position in (("_owner", "_position"), ("owner", "position")):
        if owner in getattr(values, "__dict__", {}):
            return getattr(values, owner), int(getattr(values, position))
    return values, 0


def _elements(n: Any, a: Any = None) -> np.ndarray[Any, Any]:
    """``(n, a)`` as ROOT takes an array, or one array alone: the first ``n`` of it.

    ROOT takes two iterators as well, and what is between them is read.
    """
    if a is None:
        return np.asarray(n, dtype=np.float64).reshape(-1)
    read, start = _held(n)
    if read is not n:
        stop = _held(a)[1]
    else:
        read, start = _held(a)
        stop = start + int(n)
    return np.asarray(read, dtype=np.float64).reshape(-1)[start:stop]


def Abs(x: Any) -> Any:
    return abs(x)


def Sign(a: float, b: float) -> float:
    """``Sign(a, b)``: ``a``'s size with ``b``'s sign."""
    return math.copysign(abs(a), b) if not isinstance(a, int) else (abs(a) if b >= 0 else -abs(a))


def Min(*args: Any) -> Any:
    """``Min(a, b)``, or ``Min(n, array)`` - ROOT's ``MinElement`` spelt the old way."""
    if len(args) == 2 and np.ndim(args[1]) > 0:
        return MinElement(*args)
    return min(args)


def Max(*args: Any) -> Any:
    if len(args) == 2 and np.ndim(args[1]) > 0:
        return MaxElement(*args)
    return max(args)


def MinElement(n: Any, a: Any = None) -> float:
    return float(np.min(_elements(n, a)))


def MaxElement(n: Any, a: Any = None) -> float:
    return float(np.max(_elements(n, a)))


def LocMin(n: Any, a: Any = None) -> int:
    """``LocMin``: the index of the first smallest element, ``-1`` for none."""
    values = _elements(n, a)
    return int(np.argmin(values)) if len(values) else -1


def LocMax(n: Any, a: Any = None) -> int:
    values = _elements(n, a)
    return int(np.argmax(values)) if len(values) else -1


def Sqrt(x: float) -> float:
    return math.sqrt(x) if x >= 0 else math.nan


def Sq(x: float) -> float:
    return x * x


def Power(x: float, y: float) -> float:
    try:
        return float(math.pow(x, y))
    except (ValueError, OverflowError):
        return math.nan if x < 0 else math.inf


def Exp(x: float) -> float:
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf


def Log(x: float) -> float:
    return math.log(x) if x > 0 else (-math.inf if x == 0 else math.nan)


def Log10(x: float) -> float:
    return math.log10(x) if x > 0 else (-math.inf if x == 0 else math.nan)


def Log2(x: float) -> float:
    return math.log2(x) if x > 0 else (-math.inf if x == 0 else math.nan)


def _unary(fn: Any) -> Any:
    def call(x: float) -> float:
        try:
            return float(fn(x))
        except ValueError:
            return math.nan

    call.__doc__ = f"``{fn.__name__}``, as C's."
    return call


#: The C library functions ROOT's names are, one argument each.
UNARY = {
    "Sin": math.sin,
    "Cos": math.cos,
    "Tan": math.tan,
    "ASin": math.asin,
    "ACos": math.acos,
    "ATan": math.atan,
    "SinH": math.sinh,
    "CosH": math.cosh,
    "TanH": math.tanh,
    "ASinH": math.asinh,
    "ACosH": math.acosh,
    "ATanH": math.atanh,
    "Erf": math.erf,
    "Erfc": math.erfc,
}
globals().update({name: _unary(fn) for name, fn in UNARY.items()})


def ATan2(y: float, x: float) -> float:
    return math.atan2(y, x)


def Hypot(x: float, y: float) -> float:
    return math.hypot(x, y)


def Floor(x: float) -> float:
    return float(math.floor(x))


def Ceil(x: float) -> float:
    return float(math.ceil(x))


def FloorNint(x: float) -> int:
    return math.floor(x)


def CeilNint(x: float) -> int:
    return math.ceil(x)


def Nint(x: float) -> int:
    """``Nint``: the nearest whole number, a half going to the even one, as ROOT rounds."""
    below = math.floor(x)
    fraction = x - below
    if fraction > 0.5 or (fraction == 0.5 and int(below) % 2):
        return int(below) + 1
    return int(below)


def Even(x: int) -> bool:
    return int(x) % 2 == 0


def Odd(x: int) -> bool:
    return int(x) % 2 == 1


def IsNaN(x: float) -> bool:
    return math.isnan(x)


def Finite(x: float) -> bool:
    return math.isfinite(x)


def QuietNaN() -> float:
    return math.nan


def SignalingNaN() -> float:
    return math.nan


def Infinity() -> float:
    return math.inf


def AreEqualAbs(af: float, bf: float, epsilon: float) -> bool:
    return bool(abs(af - bf) < epsilon or abs(af - bf) < sys.float_info.min)


def AreEqualRel(af: float, bf: float, relPrec: float) -> bool:
    """``AreEqualRel``: within ``relPrec`` of their mean size, or exactly equal."""
    gap = abs(af - bf)
    return bool(af == bf or gap <= 0.5 * relPrec * (abs(af) + abs(bf)) or gap < sys.float_info.min)


def Factorial(n: int) -> float:
    return float(math.factorial(int(n))) if n >= 0 else 0.0


def Binomial(n: int, k: int) -> float:
    """``Binomial(n, k)``: ``n`` choose ``k``, zero where it is not defined."""
    if n < 0 or k < 0 or n < k:
        return 0.0
    return float(math.comb(int(n), int(k)))


def BinomialI(p: float, n: int, k: int) -> float:
    """``BinomialI``: the chance of ``k`` or more successes in ``n`` tries of chance ``p``."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return regularized_beta(p, float(k), float(n - k + 1))


# -- special functions -----------------------------------------------------------------------


def Gamma(z: float, x: Any = None) -> float:
    """``Gamma(z)``; ``Gamma(a, x)`` is the regularised lower incomplete gamma function."""
    if x is not None:
        return incomplete_gamma(z, float(x))
    if z <= 0 and float(z).is_integer():
        return 0.0
    return math.gamma(z)


def LnGamma(z: float) -> float:
    """``LnGamma``: the C library's ``::lgamma`` - ROOT calls nothing else - so the log of the
    absolute value of gamma at a negative argument too, and ROOT's infinity at a pole (zero
    and the negative integers, where ``math.lgamma`` raises instead)."""
    if z <= 0 and float(z).is_integer():
        return math.inf
    return math.lgamma(z)


def Beta(p: float, q: float) -> float:
    return math.exp(math.lgamma(p) + math.lgamma(q) - math.lgamma(p + q))


def BetaIncomplete(x: float, a: float, b: float) -> float:
    return regularized_beta(x, a, b)


def ErfInverse(x: float) -> float:
    """``ErfInverse``: the ``y`` whose ``Erf`` is ``x``, for ``x`` in (-1, 1), else 0."""
    if not -1 < x < 1:
        return 0.0
    return dist.normal_quantile((x + 1) / 2) / math.sqrt(2.0)


def ErfcInverse(x: float) -> float:
    return ErfInverse(1.0 - x)


def Freq(x: float) -> float:
    """``Freq``: the normal distribution function, ``(1 + erf(x/sqrt 2)) / 2``."""
    return dist.normal_cdf(x)


def NormQuantile(p: float) -> float:
    """``NormQuantile``: 0 outside (0, 1), as ROOT's is."""
    return 0.0 if p <= 0 or p >= 1 else dist.normal_quantile(p)


def Gaus(x: Any, mean: float = 0.0, sigma: float = 1.0, norm: bool = False) -> Any:
    """``TMath::Gaus``, of numbers in plain Python - the C library's ``exp``, as
    :func:`xrdroot.function.special.gaus` uses, without NumPy's cost for one number - which a
    macro's function, called a point at a time, calls many times over; of an array, that
    function's, which a macro's function called with every point at once hands it."""
    if np.ndim(x):
        return special.gaus(x, mean, sigma, norm)
    if sigma == 0:
        return special.GAUS_ZERO_WIDTH
    arg = (float(x) - mean) / sigma
    if arg < -special.GAUS_CUT or arg > special.GAUS_CUT:
        return 0.0
    found = math.exp(-0.5 * arg * arg)
    return found / (special.SQRT_TWO_PI * sigma) if norm else found


def _number_or_array(found: Any, x: Any) -> Any:
    """A density's value as a number for a number, and as an array for an array of points,
    which a macro's function called with every point at once hands it."""
    return found if np.ndim(x) else float(found)


def Landau(x: Any, mpv: float = 0.0, sigma: float = 1.0, norm: bool = False) -> Any:
    return _number_or_array(special.landau(x, mpv, sigma, norm), x)


def LandauI(x: Any) -> Any:
    """``TMath::LandauI(x)``: standard Landau cumulative distribution function."""
    if np.ndim(x):
        vals = np.fromiter((analytic.landau_cdf(float(v)) for v in np.ravel(x)), dtype=np.float64)
        return vals.reshape(np.shape(x))
    return float(analytic.landau_cdf(float(x)))


def _check_kappa(kappa: float) -> None:
    """ROOT's complaint of a ``kappa`` that CERNLIB's approximation was not made for."""
    least, greatest = vavilov.KAPPA
    if kappa < least or kappa > greatest:
        message("Error", "Vavilov distribution", "illegal value of kappa")


def Vavilov(x: Any, kappa: float, beta2: float) -> Any:
    """``TMath::Vavilov(x, kappa, beta2)``: Vavilov energy-loss density, CERNLIB's fast one."""
    _check_kappa(kappa)
    return _number_or_array(vavilov.vavilov_pdf(x, kappa, beta2), x)


def VavilovI(x: Any, kappa: float, beta2: float) -> Any:
    """``TMath::VavilovI(x, kappa, beta2)``: Vavilov cumulative distribution."""
    _check_kappa(kappa)
    return _number_or_array(vavilov.vavilov_cdf(x, kappa, beta2), x)


def BreitWigner(x: Any, mean: float = 0.0, gamma: float = 1.0) -> Any:
    return _number_or_array(special.breit_wigner(x, mean, gamma), x)


def BreitWignerRelativistic(x: Any, median: float = 0.0, gamma: float = 1.0) -> Any:
    return _number_or_array(densities.breit_wigner_relativistic(x, median, gamma), x)


def LaplaceDist(x: Any, alpha: float = 0.0, beta: float = 1.0) -> Any:
    return _number_or_array(densities.laplace_dist(x, alpha, beta), x)


def LaplaceDistI(x: Any, alpha: float = 0.0, beta: float = 1.0) -> Any:
    return _number_or_array(densities.laplace_dist_i(x, alpha, beta), x)


def CauchyDist(x: float, t: float = 0.0, s: float = 1.0) -> float:
    return dist.cauchy_pdf(x, s, t)


def Poisson(x: float, par: float) -> float:
    """``Poisson``: ``par**x exp(-par) / Gamma(x + 1)``, for a non-integer ``x`` too.

    The logarithms are added in ROOT's order, the product fused where its compiler fuses it:
    for a whole mean two counts are equally likely, and which of the two comes out ahead by
    the last digit is what a search for the likeliest count goes by.
    """
    if par < 0:
        return math.nan
    if x < 0:
        return 0.0
    if x == 0.0:
        return math.exp(-par)
    if par == 0:
        return 0.0
    return math.exp(fmuladd(float(x), math.log(par), -log_gamma(x + 1.0)) - par)


def PoissonI(x: float, par: float) -> float:
    return Poisson(float(int(x)), par)


def Prob(chi2: float, ndf: int) -> float:
    return prob(chi2, ndf)


def KolmogorovProb(z: float) -> float:
    return kolmogorov_prob(z)


def ChisquareQuantile(p: float, ndf: float) -> float:
    return chisquare_quantile(p, ndf)


def Student(T: float, ndf: float) -> float:
    return dist.student_pdf(T, ndf)


def StudentI(T: float, ndf: float) -> float:
    return dist.student_cdf(T, ndf)


def StudentQuantile(p: float, ndf: float, lower_tail: bool = True) -> float:
    """``StudentQuantile``: Hill's algorithm 396, as ROOT computes it, to about nine digits."""
    if ndf < 1 or p >= 1 or p <= 0:
        message("Error", "TMath::StudentQuantile", "illegal parameter values")
        return 0.0
    upper = p > 0.5 if lower_tail else p < 0.5
    q = 2 * ((1 - p) if lower_tail == upper else p)
    found = _hill(q, ndf)
    return found if upper else -found


def _hill(q: float, ndf: float) -> float:
    """The two-sided quantile of Student's t for a tail of ``q``: ``TMath::StudentQuantile``'s."""
    if ndf - 1 < 1e-8:
        angle = math.pi / 2 * q
        return math.cos(angle) / math.sin(angle)
    if ndf - 2 < 1e-8:
        return math.sqrt(2.0 / (q * (2 - q)) - 2)
    a, b, c, d = _hill_terms(ndf)
    y = math.pow(q * d, 2.0 / ndf)
    y = _hill_normal(q, ndf, (a, b, c, d)) if y > 0.05 + a else _hill_near(ndf, y, d)
    return math.sqrt(ndf * y)


def _hill_terms(ndf: float) -> tuple[float, float, float, float]:
    """Hill's ``a``, ``b``, ``c`` and ``d`` for ``ndf`` degrees of freedom."""
    a = 1.0 / (ndf - 0.5)
    b = 48.0 / (a * a)
    c = ((20700 * a / b - 98) * a - 16) * a + 96.36
    d = ((94.5 / (b + c) - 3.0) / b + 1) * math.sqrt(a * math.pi / 2) * ndf
    return a, b, c, d


def _hill_near(ndf: float, y: float, d: float) -> float:
    inner = 1.0 / (((ndf + 6.0) / (ndf * y) - 0.089 * d - 0.822) * (ndf + 2.0) * 3)
    return ((inner + 0.5 / (ndf + 4.0)) * y - 1.0) * (ndf + 1.0) / (ndf + 2.0) + 1 / y


def _hill_normal(q: float, ndf: float, terms: tuple[float, float, float, float]) -> float:
    """Hill's asymptotic inverse expansion about the normal distribution."""
    a, b, c, d = terms
    x = dist.normal_quantile(q * 0.5)
    if ndf < 5:
        c += 0.3 * (ndf - 4.5) * (x + 0.6)
    c += (((0.05 * d * x - 5.0) * x - 7.0) * x - 2.0) * x + b
    y = _hill_series(x, b, c)
    y = a * y * y
    return math.exp(y) - 1 if y > 0.002 else y + 0.5 * y * y


def _hill_series(x: float, b: float, c: float) -> float:
    y = x * x
    return (((((0.4 * y + 6.3) * y + 36.0) * y + 94.5) / c - y - 3.0) / b + 1) * x


def FDist(F: float, N: float, M: float) -> float:
    return dist.f_pdf(F, N, M)


def FDistI(F: float, N: float, M: float) -> float:
    return dist.f_cdf(F, N, M)


def GammaDist(x: float, gamma: float, mu: float = 0.0, beta: float = 1.0) -> float:
    return dist.gamma_pdf(x, gamma, beta, mu)


def LogNormal(x: float, sigma: float, theta: float = 0.0, m: float = 1.0) -> float:
    return dist.lognormal_pdf(x, math.log(m), sigma, theta)


def BetaDist(x: float, p: float, q: float) -> float:
    return dist.beta_pdf(x, p, q)


def BetaDistI(x: float, p: float, q: float) -> float:
    return dist.beta_cdf(x, p, q)


# -- arrays -------------------------------------------------------------------------------------


def Mean(n: Any, a: Any = None, w: Any = None) -> float:
    """``Mean(n, a)`` or ``Mean(n, a, w)``: the mean, weighted if weights are given."""
    values = _elements(n, a)
    if w is None:
        # One after another, as ROOT adds them: NumPy's own sum is of sums of parts.
        return float(np.cumsum(values)[-1] / len(values)) if len(values) else 0.0
    weights = _elements(len(values), w)
    return float(np.sum(values * weights) / np.sum(weights))


def GeomMean(n: Any, a: Any = None) -> float:
    values = _elements(n, a)
    return float(np.exp(np.mean(np.log(np.abs(values)))))


def RMS(n: Any, a: Any = None, w: Any = None) -> float:
    """``RMS``, which is ROOT's name for the standard deviation, with ``n - 1``."""
    values = _elements(n, a)
    if w is not None:
        weights = _elements(len(values), w)
        mean = np.sum(values * weights) / np.sum(weights)
        total, sumw = np.sum(weights * (values - mean) ** 2), np.sum(weights)
        return float(np.sqrt(total * sumw / (sumw * sumw - np.sum(weights * weights))))
    return float(np.std(values, ddof=1)) if len(values) > 1 else 0.0


def StdDev(n: Any, a: Any = None, w: Any = None) -> float:
    return RMS(n, a, w)


def Median(n: Any, a: Any = None, w: Any = None, work: Any = None) -> float:
    """``Median``: the middle value - or with weights, where half the weight is either side."""
    values = _elements(n, a)
    if not len(values):
        return 0.0
    if w is None:
        return float(np.median(values))
    weights = _elements(len(values), w)
    order = np.argsort(values, kind="stable")
    half = np.sum(weights) / 2.0
    low = int(np.argmax(np.cumsum(weights[order]) >= half))
    high = len(values) - 1 - int(np.argmax(np.cumsum(weights[order][::-1]) >= half))
    return float(0.5 * (values[order][low] + values[order][high]))


def _fold_mode(values: np.ndarray[Any, Any], weights: np.ndarray[Any, Any] | None) -> tuple[
    list[float], list[float]
]:
    """Sort values, merging duplicates only when real weights are given."""
    if weights is None:
        ordered = sorted(float(value) for value in values)
        return ordered, [1.0] * len(ordered)
    combined: dict[float, float] = {}
    for value, weight in zip(values, weights, strict=True):
        combined[float(value)] = combined.get(float(value), 0.0) + float(weight)
    ordered_values = sorted(combined)
    return ordered_values, [combined[value] for value in ordered_values]


def _half_sample(values: list[float]) -> float:
    """The sliding half-window search for equal weights, as ROOT's loop does it."""
    count = len(values)
    window = 0
    while count > 3:
        best = values[window + count - 1] - values[window]
        half = (count + 1) // 2
        stop = window + count - half + 1
        for start in range(window, stop):
            span = values[start + half - 1] - values[start]
            if span < best:
                best = span
                window = start
        count = half
    if count == 3:
        first, second, third = values[window : window + 3]
        if third - second < second - first:
            return (second + third) * 0.5
        if third - second > second - first:
            return (first + second) * 0.5
        return second
    return (values[window] + values[window + 1]) * 0.5


def _mode_small(ordered: list[float], weights: list[float]) -> float:
    """The folded sample's answer when it has one, two or three distinct positions."""
    if len(ordered) == 1:
        return ordered[0]
    if len(ordered) == 2:
        return Mean(2, np.asarray(ordered), np.asarray(weights))
    first, second, third = ordered
    if third - second < second - first:
        return Mean(2, np.asarray(ordered[1:]), np.asarray(weights[1:]))
    if third - second > second - first:
        return Mean(2, np.asarray(ordered), np.asarray(weights))
    return second


def _mode_folded(ordered: list[float], weights: list[float]) -> float:
    """Choose the mode once duplicate values have been folded together."""
    if len(ordered) <= 3:
        return _mode_small(ordered, weights)
    if len(set(weights)) > 1:
        return ordered[int(np.argmax(weights))]
    return _half_sample(ordered)


def ModeHalfSample(n: Any, a: Any, w: Any = None) -> float:
    """``ModeHalfSample(n, a, w)``: the half-sample mode of a weighted sample."""
    count = int(n)
    if count <= 0:
        return math.nan
    values = _elements(count, a)
    if count == 1:
        return float(values[0])
    weights = None if w is None else _elements(count, w)
    if weights is not None and np.all(weights == weights[0]):
        weights = None
    if count == 2:
        return Mean(count, values, weights)
    ordered, used_weights = _fold_mode(values, weights)
    return _mode_folded(ordered, used_weights)


def KOrdStat(n: Any, a: Any, k: int, work: Any = None) -> float:
    """``KOrdStat``: the ``k``th smallest element, counting from zero."""
    return float(np.sort(_elements(n, a))[int(k)])


def Sort(n: Any, a: Any, index: Any, down: bool = True) -> None:
    """``Sort(n, a, index, down)``: the indices that put ``a`` in order, into ``index``."""
    values = _elements(n, a)
    order = np.argsort(-values if down else values, kind="stable")
    store_many(index, order.tolist())


def SortItr(begin: Any, end: Any, index: Any, down: bool = True) -> None:
    """``SortItr(begin, end, index, down)``: ``Sort`` over two iterators of an array."""
    values = _elements(begin, end)
    owner, start = _held(index)
    order = np.argsort(-values if down else values, kind="stable")
    for at, position in enumerate(order.tolist()):
        owner[start + at] = position


def BinarySearch(n: Any, array: Any, value: float) -> int:
    """``BinarySearch``: the index of the last element at most ``value``, ``-1`` if none."""
    values = _elements(n, array)
    return int(np.searchsorted(values, value, side="right")) - 1


def Normalize(v: Any) -> float:
    """``Normalize(v)``: make a three-vector a unit one, in place, and hand back its length."""
    length = math.sqrt(sum(float(x) * float(x) for x in list(v)[:3]))
    if length > 0:
        store_many(v, [float(x) / length for x in list(v)[:3]])
    return length


def Cross(v1: Any, v2: Any, out: Any) -> Any:
    """``Cross(v1, v2, out)``: the cross product, into ``out``."""
    store_many(out, np.cross(np.asarray(v1)[:3], np.asarray(v2)[:3]).tolist())
    return out


def NormCross(v1: Any, v2: Any, out: Any) -> float:
    """``NormCross(v1, v2, out)``: the normalised cross product, into ``out``."""
    Cross(v1, v2, out)
    return Normalize(out)


def Normal2Plane(p1: Any, p2: Any, p3: Any, normal: Any) -> Any:
    """``Normal2Plane(p1, p2, p3, normal)``: the unit normal of the plane through three points."""
    one = np.asarray(p1, dtype=float)[:3]
    two = np.asarray(p2, dtype=float)[:3]
    third = np.asarray(p3, dtype=float)[:3]
    NormCross(two - one, third - one, normal)
    return normal


def IsInside(xp: Any, yp: Any, np_points: int, x: Any, y: Any) -> bool:
    """``IsInside(x, y, n, xs, ys)``: whether the point is inside the polygon's edges."""
    count = int(np_points)
    xs, ys = _elements(count, x), _elements(count, y)
    px, py = float(xp), float(yp)
    odd = False
    j = count - 1
    for i in range(count):
        if (ys[i] < py <= ys[j]) or (ys[j] < py <= ys[i]):
            if xs[i] + (py - ys[i]) / (ys[j] - ys[i]) * (xs[j] - xs[i]) < px:
                odd = not odd
        j = i
    return bool(odd)


def Quantiles(
    n: int, nprob: int, x: Any, quantiles: Any, prob: Any, isSorted: bool = True,
    index: Any = None, type: int = 7,
) -> None:  # fmt: skip
    """``Quantiles``: Hyndman and Fan's quantiles - type 7 by default - into ``quantiles``."""
    values = np.sort(_elements(n, x))
    probabilities = _elements(nprob, prob)
    methods = {4: "interpolated_inverted_cdf", 5: "hazen", 6: "weibull", 7: "linear",
               8: "median_unbiased", 9: "normal_unbiased", 1: "inverted_cdf",
               2: "averaged_inverted_cdf", 3: "closest_observation"}  # fmt: skip
    found = np.quantile(values, probabilities, method=methods[int(type)])
    store_many(quantiles, found.tolist())


def KolmogorovTest(na: int, a: Any, nb: int, b: Any, option: str = "") -> float:
    """``KolmogorovTest`` of two sorted samples: the probability, or with ``M`` the distance."""
    if na <= 2 or nb <= 2:
        message("Error", "KolmogorovTest", "Sets must have more than 2 points")
        return -1.0
    one, other = _elements(na, a), _elements(nb, b)
    points = np.union1d(one, other)
    below_one = np.searchsorted(one, points, side="right") / na
    below_other = np.searchsorted(other, points, side="right") / nb
    distance = float(np.max(np.abs(below_one - below_other)))
    chance = kolmogorov_prob(distance * math.sqrt(na * nb / (na + nb)))
    upper = str(option).upper()
    if "D" in upper:
        print(f" Kolmogorov Probability = {chance:g}, Max Dist = {distance:g}")
    return distance if "M" in upper else chance


def Permute(n: int, a: Any) -> bool:
    """``Permute``: ``a`` made its next permutation in lexicographic order, false after the last."""
    values = [int(v) for v in list(a)[:n]]
    pivot = next((i for i in range(n - 2, -1, -1) if values[i] < values[i + 1]), -1)
    if pivot < 0:
        return False
    swap = next(j for j in range(n - 1, pivot, -1) if values[j] > values[pivot])
    values[pivot], values[swap] = values[swap], values[pivot]
    values[pivot + 1 :] = values[pivot + 1 :][::-1]
    store_many(a, values)
    return True


def Gradient(n: Any, f: Any, h: Any = 1.0) -> Any:
    """``Gradient(n, f, h)``: the derivative of samples ``h`` apart - central differences,
    and forward and backward ones at the two ends; ``None`` for fewer than two or no spacing."""
    count, step = int(n), float(h)
    if count < 2 or step == 0:
        return None
    values = np.asarray(list(f)[:count], dtype=np.float64)
    made = np.empty(count)
    made[0], made[-1] = (values[1] - values[0]) / step, (values[-1] - values[-2]) / step
    made[1:-1] = (values[2:] - values[:-2]) * (1.0 / (2 * step))
    return made


def Laplacian(n: Any, f: Any, h: Any = 1.0) -> Any:
    """``Laplacian(n, f, h)``: the second derivative of samples ``h`` apart - central
    differences, with second-order one-sided differences at the ends; ``None`` for fewer
    than four samples or no spacing."""
    count, step = int(n), float(h)
    if count < 4 or step == 0:
        return None
    values = np.asarray(list(f)[:count], dtype=np.float64)
    square = step * step
    made = np.empty(count)
    made[0] = (4 * values[2] + 2 * values[0] - 5 * values[1] - values[3]) / square
    made[1:-1] = (values[2:] - 2 * values[1:-1] + values[:-2]) / square
    made[-1] = (2 * values[-1] - 5 * values[-2] + 4 * values[-3] - values[-4]) / square
    return made


#: The distance ``KNNDensity`` calls "no neighbour this way": C++'s ``numeric_limits<double>::max``.
_FAR = sys.float_info.max


def KNNDensity(observations: Any, queries: Any, result: Any, k: int, dmin: float = 0.0) -> None:
    """``KNNDensity``: the k-nearest-neighbour density of ``observations`` at ``queries``.

    ROOT walks outwards from each query through the sorted sample, and stops
    when it has ``k`` neighbours *and* the one it has reached is further than
    ``dmin`` - so ``dmin`` is a floor on the distance the density divides by,
    which is how a program asks ``k = 0`` for the density at the sample's own
    scale. The factor ``n / (2 (n + 1))`` is ROOT's, and a query that is itself
    a sample point is at distance zero from it and so answers by ``dmin``.
    """
    count = len(observations)
    if k < 0:
        message("Error", "TMath::KNNDensity", "k must be positive")
        return
    if k >= count:
        k = count - 1
    if len(result) != len(queries):
        message("Error", "TMath::KNNDensity", "Result span size must match query span size")
        return
    ordered = sorted(observations)
    factor = count * 0.5 / (count + 1.0)
    for index in range(len(queries)):
        closest, reached = _walk_outwards(ordered, queries[index], k, dmin)
        result[index] = 0.0 if factor == 0.0 else factor * reached / closest


def _walk_outwards(ordered: list[float], query: float, k: int, dmin: float) -> tuple[float, int]:
    """The distance to the neighbour ROOT's walk stops at, and how many it passed.

    Two pointers step away from where the query would be sorted in, taking the nearer side
    each time, until ``k`` neighbours have been passed *and* one of them is further than
    ``dmin`` - or until the sample runs out both ways, which is where an empty sample or a
    query outside it stops. A distance of zero - the query is a sample point - is ``dmin``.
    """
    right = bisect_left(ordered, query)
    left = right - 1
    closest = 0.0
    reached = 0
    while reached + 1 <= k or closest <= dmin:
        near_left = abs(ordered[left] - query) if left >= 0 else _FAR
        near_right = abs(ordered[right] - query) if right < len(ordered) else _FAR
        if left < 0 and right >= len(ordered):
            break
        closest = min(near_left, near_right)
        if near_left < near_right:
            left -= 1
        else:
            right += 1
        reached += 1
    return (dmin if closest == 0.0 else closest), reached


__all__ = sorted(
    name
    for name, value in list(globals().items())
    if callable(value) and name[:1].isupper() and getattr(value, "__module__", "") == __name__
)
