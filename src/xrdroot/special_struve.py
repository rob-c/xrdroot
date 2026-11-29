"""``TMath::StruveH0``, ``H1``, ``L0`` and ``L1``: CERNLIB's Struve functions, as ROOT ports them.

ROOT carries Rene Brun's conversion of CERNLIB's M342 for the ``H`` functions - a Chebyshev
sum below ``x = 8`` and Bessel ``Y`` plus a sum in ``1/x`` above it - and M344's series for
the ``L`` functions. The coefficients are ROOT's, term for term, because a macro prints them.
"""

from __future__ import annotations

import math

from .special import _bessel_chebyshev, bessel_y0, bessel_y1

__all__ = ["struve_h0", "struve_h1", "struve_l0", "struve_l1"]

#: ``H_0``'s Chebyshev coefficients: below ``x = 8`` in ``y/8``, above it in ``1/x``.
_H0_SMALL = (1.00215845609911981, -1.63969292681309147, 1.50236939618292819,
             -0.72485115302121872, 0.18955327371093136, -0.03067052022988,
             0.00337561447375194, -2.6965014312602e-4, 1.637461692612e-5,
             -7.8244408508e-7, 3.021593188e-8, -9.6326645e-10, 2.579337e-11,
             -5.8854e-13, 1.158e-14, -2e-16)  # fmt: skip
_H0_LARGE = (0.99283727576423943, -0.00696891281138625, 1.8205103787037e-4,
             -1.063258252844e-5, 9.8198294287e-7, -1.2250645445e-7, 1.894083312e-8,
             -3.44358226e-9, 7.1119102e-10, -1.6288744e-10, 4.065681e-11, -1.091505e-11,
             3.12005e-12, -9.4202e-13, 2.9848e-13, -9.872e-14, 3.394e-14, -1.208e-14,
             4.44e-15, -1.68e-15, 6.5e-16, -2.6e-16, 1.1e-16, -4e-17, 2e-17, -1e-17)  # fmt: skip
#: ``H_1``'s, the same two forms with its own series.
_H1_SMALL = (0.5578891446481605, -0.11188325726569816, -0.16337958125200939,
             0.32256932072405902, -0.14581632367244242, 0.03292677399374035,
             -0.00460372142093573, 4.434706163314e-4, -3.142099529341e-5, 1.7123719938e-6,
             -7.416987005e-8, 2.61837671e-9, -7.685839e-11, 1.9067e-12, -4.052e-14,
             7.5e-16, -1e-17)  # fmt: skip
_H1_LARGE = (1.00757647293865641, 0.00750316051248257, -7.043933264519e-5,
             2.66205393382e-6, -1.8841157753e-7, 1.949014958e-8, -2.6126199e-9,
             4.236269e-10, -7.955156e-11, 1.679973e-11, -3.9072e-12, 9.8543e-13,
             -2.6636e-13, 7.645e-14, -2.313e-14, 7.33e-15, -2.42e-15, 8.3e-16, -3e-16,
             1.1e-16, -4e-17, 2e-17, -1e-17)  # fmt: skip

#: ``2/pi`` and ``2/(3*pi)``, which ROOT scales the ``H`` tails by.
_TWO_OVER_PI = 2 / math.pi
_TWO_OVER_THREE_PI = 2 / (3 * math.pi)


def struve_h0(x: float) -> float:
    """``TMath::StruveH0(x)``: the Struve function of order zero, odd in ``x``."""
    v = abs(x)
    if v < 8:
        y = v / 8
        h, back = _bessel_chebyshev(_H0_SMALL, 2 * y * y - 1)
        found = y * (h - (2 * y * y - 1) * back)
    else:
        r = 1 / v
        h, back = _bessel_chebyshev(_H0_LARGE, 128 * r * r - 1)
        found = bessel_y0(v) + r * _TWO_OVER_PI * (h - (128 * r * r - 1) * back)
    return -found if x < 0 else found


def struve_h1(x: float) -> float:
    """``TMath::StruveH1(x)``: order one, by a series close in and Bessel ``Y_1`` far out."""
    v = abs(x)
    if v == 0:
        return 0.0
    if v <= 0.3:
        found = _struve_h1_series(v)
    elif v < 8:
        h, back = _bessel_chebyshev(_H1_SMALL, v * v / 32 - 1)
        found = h - (v * v / 32 - 1) * back
    else:
        h, back = _bessel_chebyshev(_H1_LARGE, 128 / (v * v) - 1)
        found = bessel_y1(v) + _TWO_OVER_PI * (h - (128 / (v * v) - 1) * back)
    return found


def _struve_h1_series(v: float) -> float:
    """``H_1``'s power series near zero, summed until the terms stop adding digits."""
    y = v * v
    term, total = 1.0, 1.0
    terms = int(-8.0 / math.log10(v))
    for i in range(1, terms + 1):
        term = -term * y / ((2 * i + 1) * (2 * i + 3))
        total += term
    return _TWO_OVER_THREE_PI * y * total


def struve_l0(x: float) -> float:
    """``TMath::StruveL0(x)``: the modified Struve function of order zero."""
    if x <= 20.0:
        return 2.0 * x / math.pi * _struve_l0_series(x)
    return -2.0 / (math.pi * x) * _struve_l0_asymptotic(x) + _bessel_i0_scaled(x)


def _struve_l0_series(x: float) -> float:
    """``L_0``'s series in ``x``, which converges quickly below ``x = 20``."""
    term, total, i = 1.0, 1.0, 0
    while True:  # ROOT's sixty-term loop, which stops as soon as a term is small enough
        i += 1
        term *= (x / (2 * i + 1)) * (x / (2 * i + 1))
        total += term
        if abs(term / total) < 1.0e-12 or i == 60:
            break
    return total


def _struve_l0_asymptotic(x: float) -> float:
    """The divergent series in ``1/x`` that ROOT truncates for ``L_0``'s tail."""
    term, total, i = 1.0, 1.0, 0
    terms = 25 if x >= 50.0 else int(5 * (x + 1.0))
    while True:  # ROOT's own bound on a series that grows, so it usually runs out of terms
        i += 1
        term *= (2 * i - 1) * (2 * i - 1) / x / x
        total += term
        if abs(term / total) < 1.0e-12 or i == terms:
            break
    return total


def struve_l1(x: float) -> float:
    """``TMath::StruveL1(x)``: order one, whose two expansions ROOT switches at ``x = 20``."""
    if x <= 20.0:
        return 2.0 / math.pi * _struve_l1_series(x)
    terms = 25 if x > 50.0 else int(0.5 * x)
    total = _struve_l1_tail(x, terms)
    found = 2.0 / math.pi * (-1.0 + 1.0 / (x * x) + 3.0 * total / (x * x * x * x))
    return found + _bessel_i1_scaled(x)


def _struve_l1_series(x: float) -> float:
    """``L_1``'s series in ``x``."""
    term, total, i = 1.0, 0.0, 0
    while True:
        i += 1
        term *= x * x / (4.0 * i * i - 1.0)
        total += term
        if abs(term) < abs(total) * 1.0e-12 or i == 60:
            break
    return total


def _struve_l1_tail(x: float, terms: int) -> float:
    """The increasing series in ``1/x`` that ``L_1``'s tail is written with."""
    term, total, i = 1.0, 1.0, 0
    while True:  # an increasing series: ROOT's guard cannot fire before its term count does
        i += 1
        term *= (2 * i + 3) * (2 * i + 1) / x / x
        total += term
        if abs(term / total) < 1.0e-12 or i == terms:
            break
    return total


def _bessel_i0_scaled(x: float) -> float:
    """``exp(x)/sqrt(2*pi*x)`` times ROOT's sixteen-term series for ``I_0``'s tail."""
    scale = math.exp(x) / math.sqrt(2 * math.pi * x)
    term, total, i = 1.0, 1.0, 0
    while True:
        i += 1
        term = 0.125 * term * (2.0 * i - 1.0) * (2.0 * i - 1.0) / (i * x)
        total += term
        if abs(term / total) < 1.0e-12 or i == 16:
            break
    return scale * total


def _bessel_i1_scaled(x: float) -> float:
    """The same scale times ROOT's series for ``I_1``'s tail, whose terms alternate."""
    scale = math.exp(x) / math.sqrt(2 * math.pi * x)
    term, total, i = 1.0, 1.0, 0
    while True:
        i += 1
        term = -0.125 * term * (4.0 - (2.0 * i - 1.0) * (2.0 * i - 1.0)) / (i * x)
        total += term
        if abs(term / total) < 1.0e-12 or i == 16:
            break
    return scale * total
