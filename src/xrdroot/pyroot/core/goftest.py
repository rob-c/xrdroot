"""``ROOT::Math::GoFTest``: Anderson-Darling and Kolmogorov-Smirnov goodness-of-fit tests.

Implements ROOT's one-sample (against Gaussian, LogNormal, Exponential, or a caller-supplied
PDF/CDF) and two-sample Anderson-Darling and Kolmogorov-Smirnov tests, returning either the
test statistic (``"t"``) or its p-value (``"p"``, the default).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...numerics.qags import qags
from ...stats import kolmogorov_prob
from .messages import message

__all__ = ["GoFTest"]


def _ad_inf(z: float) -> float:
    """Marsaglia-Marsaglia (2004) asymptotic CDF of the Anderson-Darling statistic."""
    if z <= 0.0:
        return 0.0
    if z < 2.0:
        poly = 2.00012 + (
            0.247105
            - (0.0649821 - (0.0347962 - (0.0116720 - 0.00168691 * z) * z) * z) * z
        ) * z
        return math.exp(-1.2337141 / z) * poly / math.sqrt(z)
    poly = 1.0776 - (
        2.30695 - (0.43424 - (0.082433 - (0.008056 - 0.0003146 * z) * z) * z) * z
    ) * z
    return math.exp(-math.exp(poly))


def _pvalue_ad(a2: float) -> float:
    """Upper-tail p-value ``1 - AD_inf(a2)`` clamped to ``[0, 1]``."""
    return max(0.0, min(1.0, 1.0 - _ad_inf(a2)))


def _normal_cdf(x: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Standard normal CDF evaluated element-wise via ``math.erfc``."""
    inv_sqrt2 = 0.7071067811865475
    return np.fromiter((0.5 * math.erfc(-float(v) * inv_sqrt2) for v in x), dtype=np.float64)


def _standardise(vals: np.ndarray[Any, Any]) -> np.ndarray[Any, Any]:
    """Standardise a sample with unbiased standard deviation (``ddof=1``)."""
    mean = float(np.mean(vals))
    std = float(np.std(vals, ddof=1)) if vals.size > 1 else 1.0
    return (vals - mean) / (std if std > 0.0 else 1.0)


def _cdf_from_pdf(
    sorted_x: np.ndarray[Any, Any], fn: Any, xmin: float, xmax: float
) -> np.ndarray[Any, Any]:
    """Integrate a user PDF over ``[xmin, xmax]`` into CDF values at ``sorted_x``."""
    total = float(qags(fn, xmin, xmax, 1e-8, 1e-8)[0])
    scale = total if total > 0.0 else 1.0
    out = np.empty(sorted_x.size, dtype=np.float64)
    acc = 0.0
    prev = xmin
    for i, xv in enumerate(sorted_x):
        cur = min(max(float(xv), xmin), xmax)
        if cur > prev:
            acc += float(qags(fn, prev, cur, 1e-8, 1e-8)[0])
            prev = cur
        out[i] = acc / scale
    return out


def _as_sample(n: Any, data: Any) -> np.ndarray[Any, Any]:
    """Extract the first ``n`` float64 values from a C++ pointer/array or Python sequence."""
    return np.asarray(data, dtype=np.float64).reshape(-1)[: int(n)].copy()


def _ad_1sample_stat(cdf_vals: np.ndarray[Any, Any]) -> float:
    """One-sample Anderson-Darling statistic ``A^2`` from sorted CDF values."""
    n = cdf_vals.size
    z = np.clip(cdf_vals, 1e-15, 1.0 - 1e-15)
    weights = 2.0 * np.arange(1, n + 1, dtype=np.float64) - 1.0
    total = float(np.sum(weights * (np.log(z) + np.log(1.0 - z[::-1]))))
    return float(-n - total / n)


def _ks_1sample_stat(cdf_vals: np.ndarray[Any, Any]) -> float:
    """One-sample Kolmogorov-Smirnov supremum distance ``D_n``."""
    n = cdf_vals.size
    idx = np.arange(1, n + 1, dtype=np.float64) / n
    d_plus = float(np.max(idx - cdf_vals))
    d_minus = float(np.max(cdf_vals - (idx - 1.0 / n)))
    return max(d_plus, d_minus)


def _ad_2sample_stat(s1: np.ndarray[Any, Any], s2: np.ndarray[Any, Any]) -> float:
    """Scholz-Stephens two-sample Anderson-Darling statistic ``A^2``."""
    n1, n2 = s1.size, s2.size
    total = n1 + n2
    pooled = np.sort(np.concatenate([s1, s2]))
    uniq, counts = np.unique(pooled, return_counts=True)
    if uniq.size <= 1:
        return 0.0
    cum_all = np.cumsum(counts[:-1], dtype=np.float64)
    cum_s1 = np.searchsorted(s1, uniq[:-1], side="right").astype(np.float64)
    num = (total * cum_s1 - n1 * cum_all) ** 2
    den = cum_all * (total - cum_all)
    return float(np.sum(counts[:-1] * num / den) / (n1 * n2))


def _ks_2sample_stat(s1: np.ndarray[Any, Any], s2: np.ndarray[Any, Any]) -> float:
    """Two-sample Kolmogorov-Smirnov supremum distance ``D_{n1,n2}``."""
    pooled = np.concatenate([s1, s2])
    c1 = np.searchsorted(s1, pooled, side="right") / s1.size
    c2 = np.searchsorted(s2, pooled, side="right") / s2.size
    return float(np.max(np.abs(c1 - c2)))


class GoFTest:
    """``ROOT::Math::GoFTest``: 1-sample and 2-sample Anderson-Darling and KS tests."""

    kUndefined = -1
    kUserDefined = 0
    kGaussian = 1
    kLogNormal = 2
    kExponential = 3

    kCDF = 0
    kPDF = 1

    kAD = 0
    kAD2s = 1
    kKS = 2
    kKS2s = 3

    def __init__(self, *args: Any) -> None:
        self._samples: list[np.ndarray[Any, Any]] = []
        self._dist: int = self.kUndefined
        self._user_fn: Any = None
        self._user_kind: int = self.kCDF
        self._xmin = 0.0
        self._xmax = 1.0
        self._init_args(args)

    def _init_args(self, args: tuple[Any, ...]) -> None:
        if len(args) == 2:
            self._samples = [np.sort(_as_sample(args[0], args[1]))]
        elif len(args) == 3:
            self._samples = [np.sort(_as_sample(args[0], args[1]))]
            if callable(args[2]):
                self.SetUserDistribution(args[2])
            else:
                self.SetDistribution(int(args[2]))
        elif len(args) == 4 and not callable(args[2]):
            self._samples = [
                np.sort(_as_sample(args[0], args[1])),
                np.sort(_as_sample(args[2], args[3])),
            ]
        elif len(args) >= 4:
            self._samples = [np.sort(_as_sample(args[0], args[1]))]
            self.SetUserDistribution(*args[2:])
        else:
            raise TypeError(f"GoFTest expects 2 to 6 arguments, got {len(args)}")

    def SetDistribution(self, dist: int) -> None:
        """Select a built-in distribution for 1-sample tests."""
        self._dist = int(dist)

    def SetUserDistribution(
        self, fn: Any, kind: int = kCDF, xmin: float = 0.0, xmax: float = 1.0
    ) -> None:
        """Register a caller-supplied PDF or CDF on ``[xmin, xmax]``."""
        self._dist = self.kUserDefined
        self._user_fn = fn
        self._user_kind = int(kind)
        self._xmin = float(xmin)
        self._xmax = float(xmax)

    def _evaluate_cdf(self) -> np.ndarray[Any, Any]:
        """Compute theoretical CDF values at every sorted point of sample 1."""
        s = self._samples[0]
        if self._dist == self.kGaussian:
            return _normal_cdf(_standardise(s))
        if self._dist == self.kLogNormal:
            return _normal_cdf(_standardise(np.log(s)))
        if self._dist == self.kExponential:
            mean = float(np.mean(s))
            rate = 1.0 / mean if mean > 0.0 else 1.0
            return 1.0 - np.exp(-rate * s)
        if self._dist == self.kUserDefined and self._user_fn is not None:
            if self._user_kind == self.kPDF:
                return _cdf_from_pdf(s, self._user_fn, self._xmin, self._xmax)
            return np.fromiter((float(self._user_fn(float(x))) for x in s), dtype=np.float64)
        raise ValueError("GoFTest requires a distribution before running a 1-sample test")

    def _require_samples(self, count: int, name: str) -> bool:
        if len(self._samples) != count:
            message("Error", f"GoFTest::{name}", f"requires {count} sample(s)")
            return False
        return True

    def AndersonDarlingTest(self, option: Any = "p") -> float:
        """1-sample Anderson-Darling test: returns p-value (``"p"``) or statistic (``"t"``)."""
        if not self._require_samples(1, "AndersonDarlingTest"):
            return -1.0
        a2 = _ad_1sample_stat(self._evaluate_cdf())
        return a2 if str(option).lower().startswith("t") else _pvalue_ad(a2)

    def KolmogorovSmirnovTest(self, option: Any = "p") -> float:
        """1-sample Kolmogorov-Smirnov test: returns p-value (``"p"``) or ``D_n`` (``"t"``)."""
        if not self._require_samples(1, "KolmogorovSmirnovTest"):
            return -1.0
        dn = _ks_1sample_stat(self._evaluate_cdf())
        if str(option).lower().startswith("t"):
            return dn
        return float(kolmogorov_prob(math.sqrt(self._samples[0].size) * dn))

    def AndersonDarling2SamplesTest(self, option: Any = "p") -> float:
        """2-sample Anderson-Darling test: returns p-value (``"p"``) or ``A^2`` (``"t"``)."""
        if not self._require_samples(2, "AndersonDarling2SamplesTest"):
            return -1.0
        a2 = _ad_2sample_stat(self._samples[0], self._samples[1])
        return a2 if str(option).lower().startswith("t") else _pvalue_ad(a2)

    def KolmogorovSmirnov2SamplesTest(self, option: Any = "p") -> float:
        """2-sample Kolmogorov-Smirnov test: returns p-value (``"p"``) or ``D`` (``"t"``)."""
        if not self._require_samples(2, "KolmogorovSmirnov2SamplesTest"):
            return -1.0
        s1, s2 = self._samples
        dn = _ks_2sample_stat(s1, s2)
        if str(option).lower().startswith("t"):
            return dn
        eff = math.sqrt((s1.size * s2.size) / (s1.size + s2.size))
        return float(kolmogorov_prob(eff * dn))

    def __call__(self, test_type: int = kAD, option: Any = "p") -> float:
        """``operator()(test, option)``: dispatch to AD/KS 1-sample or 2-sample test."""
        dispatch = {
            self.kAD: self.AndersonDarlingTest,
            self.kAD2s: self.AndersonDarling2SamplesTest,
            self.kKS: self.KolmogorovSmirnovTest,
            self.kKS2s: self.KolmogorovSmirnov2SamplesTest,
        }
        fn = dispatch.get(int(test_type))
        if fn is None:
            message("Error", "GoFTest::operator()", f"unknown test type {test_type}")
            return -1.0
        return fn(option)
