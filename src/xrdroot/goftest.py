"""``ROOT::Math::GoFTest``: goodness-of-fit tests on raw samples.

One sample against a distribution, two samples against each other, and both
Anderson-Darling and Kolmogorov-Smirnov, exactly as ``GoFTest.cxx`` computes
them. The two-sample Anderson-Darling is Scholz and Stephens' formula (6) on
the pooled sample - the statistic ``compare.anderson_darling_test`` applies to
histograms, here on raw observations, through the ``kSamples`` routine ROOT
took from R - and its p-value and standard deviation are that module's
``p_value_ad`` and ``sigma_n``. The one-sample tests read the sample against
``fCDF``, the distribution's cumulative function, and their p-values are
``PValueAD1Sample``'s closed forms and ``KolmogorovProb``.

The wrong test for a construction - a two-samples method on a one-sample
object - prints ROOT's error line and answers ``-1``, as ROOT does, rather
than raising: ROOT's own tutorials call both and only guard the assertion.
"""

from __future__ import annotations

import enum
import math
import sys
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from .compare import p_value_ad, sigma_n
from .function.numeric import integrate
from .function.rootmath import exponential_cdf, normal_cdf
from .stats import kolmogorov_prob

#: The distributions a one-sample test can be run against, as ``GoFTest::EDistribution``.
EDistribution = enum.IntEnum(
    "EDistribution",
    {
        "kUndefined": 0,
        "kUserDefined": 1,
        "kGaussian": 2,
        "kLogNormal": 3,
        "kExponential": 4,
    },
)

#: Whether a user-given function is a density or already its integral, as
#: ``GoFTest::EUserDistribution``.
EUserDistribution = enum.IntEnum("EUserDistribution", {"kCDF": 0, "kPDF": 1})

#: The tests ``operator()`` can name, as ``GoFTest::ETestType``.
ETestType = enum.IntEnum("ETestType", {"kAD": 0, "kAD2s": 1, "kKS": 2, "kKS2s": 3})

#: ``GoFTest::PValueAD1Sample``: the p-value of the one-sample statistic, from
#: Marsaglia and Marsaglia's evaluation of the Anderson-Darling distribution.
def p_value_ad_one_sample(a2: float) -> float:
    """``GoFTest::PValueAD1Sample``: the one-sample Anderson-Darling p-value.

    The two closed forms meet at ``A2 = 2``, and a non-positive statistic -
    one the sample's cumulative function could not be evaluated at - has no
    p-value at all.
    """
    if a2 <= 0.0:
        return 0.0
    if a2 < 2.0:
        tail = math.pow(a2, -0.5) * math.exp(-1.2337141 / a2) * (
            2.00012 + (0.247105 - (0.0649821 - (0.0347962 - (0.011672 - 0.00168691 * a2)
             * a2) * a2) * a2) * a2)
    else:
        tail = math.exp(-1.0 * math.exp(
            1.0776 - (2.30695 - (0.43424 - (0.082433 - (0.008056 - 0.0003146 * a2)
             * a2) * a2) * a2) * a2))
    return 1.0 - tail


class GoFTest:
    """``ROOT::Math::GoFTest``: goodness-of-fit tests on raw samples.

    Constructed with one sample and a distribution - ``GoFTest(n, sample)``,
    ``GoFTest(n, sample, kGaussian, [mean, sigma])``, or a user function
    ``GoFTest(n, sample, f, kPDF, xmin, xmax)`` - it runs the one-sample tests;
    constructed with two - ``GoFTest(n1, sample1, n2, sample2)`` - the
    two-samples ones. The options are ``"t"`` for the statistic and ``"p"``
    (the default) for the p-value.
    """

    kUndefined = EDistribution.kUndefined
    kUserDefined = EDistribution.kUserDefined
    kGaussian = EDistribution.kGaussian
    kLogNormal = EDistribution.kLogNormal
    kExponential = EDistribution.kExponential
    kCDF = EUserDistribution.kCDF
    kPDF = EUserDistribution.kPDF
    kAD = ETestType.kAD
    kAD2s = ETestType.kAD2s
    kKS = ETestType.kKS
    kKS2s = ETestType.kKS2s

    def __init__(
        self,
        size: int,
        sample: Any,
        dist: Any = None,
        params_or_sample: Any = None,
        xmin: float = 1.0,
        xmax: float = 0.0,
    ) -> None:
        """Build the tester, as either of ROOT's constructors would.

        ``dist`` picks the shape: a distribution enum with its parameters in
        ``params_or_sample``, a callable for a user distribution (with
        ``params_or_sample`` its ``kPDF`` or ``kCDF`` kind and the range in
        ``xmin`` and ``xmax``), or - when ``params_or_sample`` is a second
        sample - ``dist`` is that sample's size and the tester compares the
        two samples. Nothing given means the distribution is still to be set
        with :meth:`SetDistribution`.
        """
        self._params: list[float] = []
        self._cdf: Callable[[float], float] | None = None
        if callable(dist):
            self._instantiate(size, sample)
            self._set_user_distribution(dist, EUserDistribution(params_or_sample), xmin, xmax)
            return
        if isinstance(dist, int) and not isinstance(dist, EDistribution) and _is_sample(
                params_or_sample) and len(params_or_sample) == int(dist):
            self._from_h0 = False
            self._distribution = EDistribution.kUndefined
            self._set_samples([[sample, int(dist)], [params_or_sample, None]])
            return
        self._instantiate(size, sample)
        if dist is None:
            self._distribution = EDistribution.kUndefined
        else:
            self._distribution = EDistribution(int(dist))
            if params_or_sample is not None:
                self._params = [float(each) for each in params_or_sample]
        self._set_cdf()

    # -- construction ------------------------------------------------------------------

    def _instantiate(self, size: int, sample: Any) -> None:
        values = np.asarray(sample, dtype=np.float64).reshape(-1)[: int(size)]
        if len(values) == 0:
            raise ValueError("The sample cannot be zero-length; GoFTest has nothing to test.")
        self._from_h0 = True
        self._distribution = EDistribution.kUserDefined
        self._set_samples([[values, len(values)]])

    def _set_samples(self, given: list[list[Any]]) -> None:
        self._samples = [np.sort(np.asarray(each[0], dtype=np.float64).reshape(-1))
                         for each in given]
        self._combined = np.sort(np.concatenate(self._samples))
        if self._combined[0] == self._combined[-1]:
            names = "samples" if len(given) > 1 else "sample"
            raise ValueError(f"Degenerate {names}! Sampling values all identical.")

    def _set_user_distribution(
        self, function: Any, kind: EUserDistribution, xmin: float, xmax: float
    ) -> None:
        self._distribution = EDistribution.kUserDefined
        pdf: Callable[[float], float] = _scalar(function)
        if kind == EUserDistribution.kCDF:
            self._cdf = _user_cdf(pdf, xmin, xmax)
        else:
            self._cdf = _user_pdf_integral(pdf, xmin, xmax)

    def SetDistribution(self, dist: Any, params: Any = ()) -> None:
        """``SetDistribution``: choose the H0 distribution a 1-sample test runs against."""
        try:
            chosen = EDistribution(dist)
        except ValueError:
            _error("SetDistribution", "Cannot set distribution type!"
                                        " Distribution type option must be enabled.")
            return
        if not EDistribution.kGaussian <= chosen <= EDistribution.kExponential:
            _error("SetDistribution", "Cannot set distribution type!"
                                        " Distribution type option must be enabled.")
            return
        self._distribution = chosen
        self._params = [float(each) for each in params]
        self._set_cdf()

    def _set_cdf(self) -> None:
        if self._distribution == EDistribution.kGaussian:
            if not self._params:
                self._params = [0.0, 1.0]
            mean, sigma = self._params[0], self._params[1]
            self._cdf = lambda x: normal_cdf(x, sigma, mean)
        elif self._distribution == EDistribution.kLogNormal:
            self._samples[0] = np.log(self._samples[0])
            self._combined = np.log(self._combined)
            if not self._params:
                self._params = [0.0, 1.0]
            mean, sigma = self._params[0], self._params[1]
            self._cdf = lambda x: normal_cdf(x, sigma, mean)
        elif self._distribution == EDistribution.kExponential:
            if not self._params:
                self._params = [1.0]
            rate = self._params[0]
            self._cdf = lambda x: exponential_cdf(x, rate)
        else:
            self._cdf = None

    # -- the tests ---------------------------------------------------------------------

    def AndersonDarlingTest(self, option: str = "p") -> float:
        """The one-sample Anderson-Darling p-value, or its statistic with ``"t"``."""
        if not self._from_h0:
            _error("AndersonDarlingTest", "Only 2-sample tests can be issued with a"
                                          " 2-sample constructed GoFTest object!")
            return -1.0
        if self._cdf is None:
            _error("AndersonDarlingTest", "Distribution type is undefined! Please use"
                                          " SetDistribution(GoFTest::EDistribution).")
            return -1.0
        sample = self._samples[0]
        n = len(sample)
        a2 = 0.0
        for at, value in enumerate(sample):
            below = self._cdf(float(value))
            a2 += (2 * (at + 1) - 1) * _safe_log(below) \
                + (2 * (n - (at + 1)) + 1) * _safe_log(1.0 - below)
        a2 = a2 / -n - n
        if a2 != a2:
            _error("AndersonDarlingTest", "Cannot compute p-value: data below or above"
                                          " the distribution's thresholds."
                                          " Check sample consistency.")
            return -1.0
        return a2 if _wants_statistic(option) else p_value_ad_one_sample(a2)

    def AndersonDarling2SamplesTest(self, option: str = "p") -> float:
        """The two-samples Anderson-Darling p-value, or its statistic with ``"t"``."""
        if self._from_h0:
            _error("AndersonDarling2SamplesTest", "Only 1-sample tests can be issued"
                                                  " with a 1-sample constructed GoFTest object!")
            return -1.0
        a2 = _adk_test_stat(self._samples)
        nall = sum(len(each) for each in self._samples)
        a2 -= len(self._samples) - 1
        a2 /= sigma_n([len(each) for each in self._samples], nall)
        return a2 if _wants_statistic(option) else p_value_ad(a2)

    def KolmogorovSmirnovTest(self, option: str = "p") -> float:
        """The one-sample Kolmogorov-Smirnov p-value, or its distance with ``"t"``."""
        if not self._from_h0:
            _error("KolmogorovSmirnovTest", "Only 2-sample tests can be issued with a"
                                            " 2-sample constructed GoFTest object!")
            return -1.0
        if self._cdf is None:
            _error("KolmogorovSmirnovTest", "Distribution type is undefined! Please use"
                                            " SetDistribution(GoFTest::EDistribution).")
            return -1.0
        sample = self._samples[0]
        n = len(sample)
        before = 0.0
        distance = 0.0
        for at, value in enumerate(sample):
            here = (at + 1.0) / n
            below = self._cdf(float(value))
            distance = max(distance, abs(here - below), abs(before - below))
            before = here
        root = math.sqrt(n)
        chance = kolmogorov_prob(distance * (root + 0.12 + 0.11 / root))
        return distance if _wants_statistic(option) else chance

    def KolmogorovSmirnov2SamplesTest(self, option: str = "p") -> float:
        """The two-samples Kolmogorov-Smirnov p-value, or its distance with ``"t"``."""
        if self._from_h0:
            _error("KolmogorovSmirnov2SamplesTest", "Only 1-sample tests can be issued"
                                                    " with a 1-sample constructed GoFTest object!")
            return -1.0
        one, other = self._samples
        points = np.union1d(one, other)
        below_one = np.searchsorted(one, points, side="right") / len(one)
        below_other = np.searchsorted(other, points, side="right") / len(other)
        distance = float(np.max(np.abs(below_one - below_other)))
        scale = math.sqrt(len(one) * len(other) / (len(one) + len(other)))
        chance = kolmogorov_prob(distance * scale)
        return distance if _wants_statistic(option) else chance

    def __call__(self, test: Any = None, option: str = "p") -> float:
        """``operator()``: any of the four tests, by ``ETestType`` - ``kAD`` by default."""
        chosen = ETestType(test) if test is not None else ETestType.kAD
        if chosen == ETestType.kAD2s:
            return self.AndersonDarling2SamplesTest(option)
        if chosen == ETestType.kKS:
            return self.KolmogorovSmirnovTest(option)
        if chosen == ETestType.kKS2s:
            return self.KolmogorovSmirnov2SamplesTest(option)
        return self.AndersonDarlingTest(option)


def _error(where: str, message: str) -> None:
    """``MATH_ERROR_MSG``'s line, on stderr, as ROOT prints it."""
    print(f"Error in <GoFTest::{where}>: {message}", file=sys.stderr)


def _safe_log(value: float) -> float:
    """The logarithm C++ computes outside its domain: not an exception, a NaN.

    A cumulative function outside ``[0, 1]`` - a range that misses the
    distribution's mass, say - makes the statistic NaN, and ``GoFTest``
    answers for that with its own error line rather than a raise.
    """
    return math.log(value) if value > 0.0 else float("nan")


def _wants_statistic(option: Any) -> bool:
    """ROOT's reading of the option: ``"t"`` the statistic, anything else the p-value."""
    return str(option or "p")[:1] == "t"


def _scalar(function: Any) -> Callable[[float], float]:
    """A one-argument Python callable from whatever the caller passed as a function."""
    call = function if callable(function) else function.__call__
    return lambda x: float(call(float(x)))


def _is_sample(given: Any) -> bool:
    """Whether the constructor's fourth argument is a second sample."""
    return hasattr(given, "__len__") and not isinstance(given, (str, bytes))


def _user_cdf(
    function: Callable[[float], float], xmin: float, xmax: float
) -> Callable[[float], float]:
    """``CDFWrapper``: a user integral rescaled to run from nothing to one on its range."""
    if xmin >= xmax:
        return function
    norm = function(xmax) - function(xmin)

    def cdf(x: float) -> float:
        if x <= xmin:
            return 0.0
        if x >= xmax:
            return 1.0
        return function(x) / norm

    return cdf


def _user_pdf_integral(
    function: Callable[[float], float], xmin: float, xmax: float
) -> Callable[[float], float]:
    """``PDFIntegral``: a user density made a cumulative function by integration."""
    if xmin >= xmax:
        raise ValueError(
            "A user density needs the interval it is integrated over, and the "
            f"range [{xmin:g}, {xmax:g}] is empty; pass kCDF or a finite range."
        )
    norm = integrate(lambda points: np.asarray([function(p) for p in np.atleast_1d(points)]),
                     xmin, xmax)

    def cdf(x: float) -> float:
        if x <= xmin:
            return 0.0
        if x >= xmax:
            return 1.0
        part = integrate(lambda points: np.asarray([function(p) for p in np.atleast_1d(points)]),
                         xmin, x)
        return part / norm

    return cdf


def _adk_test_stat(samples: Sequence[np.ndarray[Any, Any]]) -> float:
    """``adkTestStat`` from the ``kSamples`` package: the k-sample statistic's
    original form, Scholz and Stephens' formula (6) on the pooled sample."""
    z = np.unique(np.concatenate(samples))
    k = len(samples)
    nsum = sum(len(each) for each in samples)
    sizes = np.asarray([len(each) for each in samples], dtype=np.float64)
    inner = np.zeros(k)
    reached = np.zeros(k)  # mij: how far sample i has reached, up to and including z_j
    for at, value in enumerate(z):
        counts = np.asarray([int(np.count_nonzero(each == value)) for each in samples])
        reached = reached + counts
        pooled = float(reached.sum())  # bj: the pooled count so far
        if at < len(z) - 1:  # the last point's denominator would be zero
            tmp = nsum * reached - sizes * pooled
            inner += counts.sum() * tmp * tmp / (pooled * (nsum - pooled))
    return float(np.sum(inner / sizes) / nsum)
