"""Vavilov energy-loss density/CDF and non-central chi-square density (pure Python/NumPy).

Implements Vavilov's (1957) exact characteristic-function Fourier integral cached per
``(kappa, beta2)`` for fast repeated evaluations (as in ``TMath::Vavilov`` and ``TF1``),
and MathMore's Bessel-series ``ROOT::Math::noncentral_chisquared_pdf``.
"""

from __future__ import annotations

import functools
import math
from typing import Any

import numpy as np

__all__ = ["vavilov_pdf", "vavilov_cdf", "noncentral_chisquared_pdf"]

#: Euler-Mascheroni constant.
_EULER = 0.57721566490153286060651209008240243104215933593992
#: Cutoff switching sine/cosine integrals from power series to continued fraction.
_SICI_CUTOFF = 5.0


def _sici_series(x: float) -> tuple[float, float]:
    """Sine and cosine integrals ``Si(x), Ci(x)`` by power series for ``0 < x <= 5``."""
    si = x
    ci = _EULER + math.log(x)
    x2 = x * x
    term_s = x
    term_c = 1.0
    for k in range(1, 25):
        term_s *= -x2 / ((2 * k) * (2 * k + 1))
        si += term_s / (2 * k + 1)
        term_c *= -x2 / ((2 * k - 1) * (2 * k))
        ci += term_c / (2 * k)
    return si, ci


def _sici_cf(x: float) -> tuple[float, float]:
    """Sine and cosine integrals ``Si(x), Ci(x)`` via Lentz continued fraction for ``x > 5``."""
    b = complex(1.0, x)
    c = complex(1e30, 0.0)
    d = 1.0 / b
    h = d
    for k in range(2, 34):
        a = -(k - 1) * (k - 1)
        b += 2.0
        d = 1.0 / (a * d + b)
        c = b + a / c
        h *= c * d
    val = complex(math.cos(x), -math.sin(x)) * h
    return 0.5 * math.pi + val.imag, -val.real


def _sici(x: float) -> tuple[float, float]:
    """Evaluate ``(Si(x), Ci(x))`` for ``x > 0``."""
    return _sici_series(x) if x <= _SICI_CUTOFF else _sici_cf(x)


@functools.lru_cache(maxsize=64)
def _vavilov_grid(
    kappa: float, beta2: float
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Precompute ``(u, weight, phase_base)`` for Vavilov's integral at ``(kappa, beta2)``."""
    # Decay envelope ~ exp(-((2-beta2)/(4*kappa))*u^2) for small u, exp(-pi*u/2) for large u.
    u_max = max(14.0, min(60.0, 9.0 * math.sqrt(kappa / max(1.0 - 0.5 * beta2, 0.25))))
    n_pts = 256
    du = u_max / n_pts
    u = (np.arange(n_pts, dtype=np.float64) + 0.5) * du
    y = u / kappa
    si_vals = np.empty(n_pts, dtype=np.float64)
    ci_vals = np.empty(n_pts, dtype=np.float64)
    for i, yv in enumerate(y):
        si_vals[i], ci_vals[i] = _sici(float(yv))
    ein_r = _EULER + np.log(y) - ci_vals
    f1 = kappa * (1.0 - np.cos(y) - y * si_vals + beta2 * ein_r)
    f2 = kappa * (np.sin(y) - y + y * ein_r + beta2 * si_vals)
    shift = math.log(kappa) + 1.0 - _EULER
    weight = np.exp(np.clip(f1, -700.0, 0.0)) * (du / math.pi)
    phase = u * shift + f2
    return u, weight, phase


def _vavilov_scalar(x: float, kappa: float, beta2: float, cdf: bool) -> float:
    """Evaluate Vavilov PDF or CDF at a single scalar ``x``."""
    if kappa <= 0.0 or beta2 < 0.0 or beta2 > 1.0:
        return 0.0
    if kappa > 10.0:
        mean = _EULER - 1.0 - math.log(kappa) - beta2
        sigma = math.sqrt((1.0 - 0.5 * beta2) / kappa)
        z = (x - mean) / sigma
        if cdf:
            return 0.5 * math.erfc(-z * 0.7071067811865475)
        return math.exp(-0.5 * z * z) / (sigma * math.sqrt(2.0 * math.pi))
    u, weight, phase = _vavilov_grid(round(kappa, 12), round(beta2, 12))
    arg = u * x + phase
    if cdf:
        val = 0.5 + float(np.sum((weight / u) * np.sin(arg)))
        return max(0.0, min(1.0, val))
    return max(0.0, float(np.sum(weight * np.cos(arg))))


def vavilov_pdf(x: Any, kappa: float, beta2: float) -> Any:
    """``TMath::Vavilov(x, kappa, beta2)``: Vavilov energy-loss probability density."""
    if np.ndim(x) == 0:
        return _vavilov_scalar(float(x), float(kappa), float(beta2), cdf=False)
    arr = np.asarray(x, dtype=np.float64)
    return np.vectorize(
        lambda v: _vavilov_scalar(float(v), float(kappa), float(beta2), cdf=False),
        otypes=[np.float64],
    )(arr)


def vavilov_cdf(x: Any, kappa: float, beta2: float) -> Any:
    """``TMath::VavilovI(x, kappa, beta2)``: Vavilov cumulative distribution function."""
    if np.ndim(x) == 0:
        return _vavilov_scalar(float(x), float(kappa), float(beta2), cdf=True)
    arr = np.asarray(x, dtype=np.float64)
    return np.vectorize(
        lambda v: _vavilov_scalar(float(v), float(kappa), float(beta2), cdf=True),
        otypes=[np.float64],
    )(arr)


def _bessel_i_series(nu: float, z: float) -> float:
    """Modified Bessel function ``I_nu(z)`` for ``z >= 0`` via power series."""
    if z == 0.0:
        return 1.0 if nu == 0.0 else 0.0
    quarter = 0.25 * z * z
    term = math.exp(nu * math.log(0.5 * z) - math.lgamma(nu + 1.0))
    total, m = term, 0
    while term > total * 1e-16 or m < quarter:
        m += 1
        term *= quarter / (m * (m + nu))
        total += term
    return total


def noncentral_chisquared_pdf(x: float, r: float, lam: float) -> float:
    """``ROOT::Math::noncentral_chisquared_pdf(x, r, lambda)``: MathMore Bessel-series PDF."""
    xv, rv, lv = float(x), float(r), float(lam)
    if xv <= 0.0:
        return 0.0
    if lv <= 0.0:
        half_r = 0.5 * rv
        exponent = (
            (half_r - 1.0) * math.log(xv) - 0.5 * xv - half_r * math.log(2.0) - math.lgamma(half_r)
        )
        return float(math.exp(exponent))
    z = math.sqrt(lv * xv)
    scale = (xv / lv) ** (0.25 * rv - 0.5)
    return float(0.5 * math.exp(-0.5 * (xv + lv)) * scale * _bessel_i_series(0.5 * rv - 1.0, z))
