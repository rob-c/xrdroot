"""``ROOT::Math::GoFTest``: the Anderson-Darling and Kolmogorov-Smirnov tests of a sample.

One sample is tested against a distribution - a Gaussian, a log-normal, an exponential, or a
density or cumulative function of the caller's - and two against each other. The distribution
is taken as it is given: ROOT fits nothing to the sample, so a Gaussian with no parameters is
the standard one. The statistics and their probabilities are :mod:`pymaths.goodness`'s.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from ...function.rootmath import exponential_cdf, normal_cdf
from ...numerics import goodness
from ...stats import kolmogorov_prob
from .integrators import IntegratorOneDim
from .messages import message
from .refs import store

__all__ = ["GoFTest"]

#: A cumulative distribution, as the tests call it.
Cumulative = Callable[[float], float]

#: What each test answers: its probability and its statistic, or twice -1 where it cannot run.
Answer = tuple[float, float]
IMPOSSIBLE: Answer = (-1.0, -1.0)


def _say(kind: str, where: str, text: str) -> None:
    message(kind, f"ROOT::Math::{where}", text)


def _sample(size: Any, values: Any) -> np.ndarray:
    """The first ``size`` of ``values``, in order."""
    return np.sort(np.asarray(values, dtype=np.float64).reshape(-1)[: int(size)])


def _is_array(value: Any) -> bool:
    """Is this a C array - a second sample's values - and not a vector, or a list made one?

    C++ tells ``GoFTest(n, x, 2, {0, 1})``, a Gaussian and its parameters, from two samples by
    the last argument's type alone, and so does cppyy, which makes a list a ``std::vector``.
    """
    return not isinstance(value, (list, tuple)) and not hasattr(value, "push_back")


def _between(inner: Cumulative, xmin: float, xmax: float) -> Cumulative:
    """``inner`` inside the range, and the nothing and the everything either side of it."""

    def cumulative(x: float) -> float:
        if x <= xmin:
            return 0.0
        return 1.0 if x >= xmax else inner(x)

    return cumulative


def _given(function: Any, xmin: float, xmax: float) -> Cumulative:
    """A cumulative function of the caller's, normalised to the range where there is one."""
    if xmin >= xmax:
        return _between(lambda x: float(function(x)), -math.inf, math.inf)
    norm = float(function(xmax)) - float(function(xmin))
    return _between(lambda x: float(function(x)) / norm, xmin, xmax)


def _integrated(density: Any, xmin: float, xmax: float) -> Cumulative:
    """The cumulative function of a density: its integral up to a point, over the whole one."""
    integral = IntegratorOneDim(density)
    if xmin >= xmax:
        xmin, xmax = -math.inf, math.inf
    if math.isinf(xmin):
        norm = integral.Integral() if math.isinf(xmax) else integral.IntegralLow(xmax)
        return _between(lambda x: integral.IntegralLow(x) / norm, xmin, xmax)
    norm = integral.IntegralUp(xmin) if math.isinf(xmax) else integral.Integral(xmin, xmax)
    return _between(lambda x: integral.Integral(xmin, x) / norm, xmin, xmax)


class GoFTest:
    """``ROOT::Math::GoFTest``: the tests of one sample, or of two against each other.

    ``GoFTest(n, x)``, with a distribution's number and parameters or a function and its kind
    and range behind it, tests one; ``GoFTest(n1, x1, n2, x2)`` tests two.
    """

    kUndefined, kUserDefined, kGaussian, kLogNormal, kExponential = range(5)
    kCDF, kPDF = range(2)
    kAD, kAD2s, kKS, kKS2s = range(4)

    def __init__(self, size: Any, sample: Any, *rest: Any) -> None:
        self._samples = [_sample(size, sample)]
        self._dist = self.kUndefined
        self._cumulative: Cumulative | None = None
        if len(rest) == 2 and not callable(rest[0]) and _is_array(rest[1]):
            self._samples.append(_sample(*rest))
        self._look_at_the_samples()
        if rest and len(self._samples) == 1:
            self._start(*rest)

    def _start(self, distribution: Any, *rest: Any) -> None:
        if callable(distribution):
            self.SetUserDistribution(distribution, *rest)
        elif int(distribution) != self.kUndefined:
            self.SetDistribution(distribution, *rest)

    def _look_at_the_samples(self) -> None:
        """ROOT's complaint of values that are all the same, of which no test says anything."""
        every = np.concatenate(self._samples)
        if every.min() == every.max():
            which = "samples!" if len(self._samples) > 1 else "sample!"
            _say("Error", "SetSamples", f"Degenerate {which} Sampling values all identical.")

    def SetDistribution(self, dist: int, distParams: Any = ()) -> None:
        """``SetDistribution(type, parameters)``: what one sample is tested against.

        The parameters are the mean and the width, zero and one unless they are given, or the
        exponential's rate, one; a log-normal's are those of the logarithm, which ROOT takes of
        the sample there and then.
        """
        if not self.kGaussian <= int(dist) <= self.kExponential:
            _say("Error", "SetDistribution",
                 "Cannot set distribution type! Distribution type option must be enabled.")
            return
        self._dist = int(dist)
        given = [float(each) for each in distParams]
        if self._dist == self.kExponential:
            rate = given[0] if given else 1.0
            self._cumulative = lambda x: float(exponential_cdf(x, rate))
            return
        if self._dist == self.kLogNormal:
            self._samples[0] = np.log(self._samples[0])
        mean, sigma = given or (0.0, 1.0)
        self._cumulative = lambda x: float(normal_cdf(x, sigma, mean))

    def SetUserDistribution(
        self, dist: Any, userDist: int = kPDF, xmin: float = 1, xmax: float = 0
    ) -> None:
        """``SetUserDistribution(f, kind, xmin, xmax)``: a density, or a cumulative function.

        A range that ends before it starts, as the default does, is the whole line.
        """
        if self._dist > self.kUserDefined:
            _say("Warning", "SetDistributionFunction",
                 "Distribution type is changed to user defined")
        self._dist = self.kUserDefined
        made = _integrated if int(userDist) else _given
        self._cumulative = made(dist, float(xmin), float(xmax))

    def SetUserPDF(self, pdf: Any, xmin: float = 1, xmax: float = 0) -> None:
        """``SetUserPDF(f, xmin, xmax)``: a density of the caller's."""
        self.SetUserDistribution(pdf, self.kPDF, xmin, xmax)

    def SetUserCDF(self, cdf: Any, xmin: float = 1, xmax: float = 0) -> None:
        """``SetUserCDF(f, xmin, xmax)``: a cumulative function of the caller's."""
        self.SetUserDistribution(cdf, self.kCDF, xmin, xmax)

    def _probabilities(self, test: str) -> list[float] | None:
        """The distribution's cumulative probability at each value - if there is one to test."""
        if len(self._samples) > 1:
            _say("Error", test, "Only 2-sample tests can be issued with a 2-sample constructed "
                 "GoFTest object!")
            return None
        if self._cumulative is None:
            _say("Error", test, "Distribution type is undefined! Please use "
                 "SetDistribution(GoFTest::EDistribution).")
            return None
        return [self._cumulative(float(x)) for x in self._samples[0]]

    def _both(self, test: str) -> bool:
        """Whether there are two samples to test; ROOT says so where there is one."""
        if len(self._samples) == 1:
            _say("Error", test, "Only 1-sample tests can be issued with a 1-sample constructed "
                 "GoFTest object!")
        return len(self._samples) == 2

    def _anderson(self) -> Answer:
        found = self._probabilities("AndersonDarlingTest")
        if found is None:
            return IMPOSSIBLE
        statistic = goodness.anderson_darling(found)
        if math.isnan(statistic):
            _say("Error", "AndersonDarlingTest", "Cannot compute p-value: data below or above "
                 "the distribution's thresholds. Check sample consistency.")
            return IMPOSSIBLE
        return goodness.anderson_darling_p(statistic), statistic

    def _kolmogorov(self) -> Answer:
        found = self._probabilities("KolmogorovSmirnovTest")
        if found is None:
            return IMPOSSIBLE
        furthest, root = goodness.kolmogorov_distance(found), math.sqrt(len(found))
        return float(kolmogorov_prob(furthest * (root + 0.12 + 0.11 / root))), furthest

    def _anderson_two(self) -> Answer:
        if not self._both("AndersonDarling2SamplesTest"):
            return IMPOSSIBLE
        statistic = goodness.anderson_darling_two(*self._samples)
        return goodness.anderson_darling_two_p(statistic), statistic

    def _kolmogorov_two(self) -> Answer:
        if not self._both("KolmogorovSmirnov2SamplesTest"):
            return IMPOSSIBLE
        from .tmaths import KolmogorovTest

        a, b = self._samples
        sizes = (len(a), a, len(b), b)
        return KolmogorovTest(*sizes), KolmogorovTest(*sizes, "M")

    @staticmethod
    def _chosen(answer: Answer, arguments: tuple[Any, ...]) -> Any:
        """The probability, the statistic for an option ``"t"``, or both into two references."""
        if len(arguments) == 2:
            for into, value in zip(arguments, answer, strict=True):
                store(into, value)
            return None
        return answer[1] if arguments and str(arguments[0]).startswith("t") else answer[0]

    def AndersonDarlingTest(self, *arguments: Any) -> Any:
        """``AndersonDarlingTest(option)``: the sample against its distribution."""
        return self._chosen(self._anderson(), arguments)

    def AndersonDarling2SamplesTest(self, *arguments: Any) -> Any:
        """``AndersonDarling2SamplesTest(option)``: the two samples against each other."""
        return self._chosen(self._anderson_two(), arguments)

    def KolmogorovSmirnovTest(self, *arguments: Any) -> Any:
        """``KolmogorovSmirnovTest(option)``: the sample against its distribution."""
        return self._chosen(self._kolmogorov(), arguments)

    def KolmogorovSmirnov2SamplesTest(self, *arguments: Any) -> Any:
        """``KolmogorovSmirnov2SamplesTest(option)``: the two samples against each other."""
        return self._chosen(self._kolmogorov_two(), arguments)

    def __call__(self, test: int = kAD, *arguments: Any) -> Any:
        """``operator()(test, option)``: the test of that number, Anderson-Darling's for none."""
        tests = {
            self.kAD2s: self._anderson_two,
            self.kKS: self._kolmogorov,
            self.kKS2s: self._kolmogorov_two,
        }
        return self._chosen(tests.get(int(test), self._anderson)(), arguments)
