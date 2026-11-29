"""``TMath::Voigt``: ROOT's Voigt profile, by Humlicek's and Wells' approximations.

ROOT keeps two Faddeeva-function approximations side by side - Humlicek's W4 rational
forms for the far tail and Wells' CPF12 twelve-pole form close in - and switches between
them on the argument pair: the boundary lines here are ROOT's own constants, so the
digits match a macro's for the same ``(x, sigma, lg, r)``.
"""

from __future__ import annotations

import math

from .special import _horner

__all__ = ["voigt"]

#: Wells' CPF12 coefficients: the twelve poles' weights and abscissae, in ROOT's order.
_CPF12_C = (
    1.0117281,
    -0.75197147,
    0.012557727,
    0.010022008,
    -0.00024206814,
    0.00000050084806,
)
_CPF12_S = (
    1.393237,
    0.23115241,
    -0.15535147,
    0.0062183662,
    0.000091908299,
    -0.00000062752596,
)
_CPF12_T = (0.31424038, 0.94778839, 1.5976826, 2.2795071, 3.0206370, 3.8897249)

#: Humlicek's W4 region-3 rational forms, each as the coefficients of a Horner sum in ``y``.
_W4_Z0 = (272.1014, 1280.829, 2802.870, 3764.966, 3447.629, 2256.981, 1074.409,
          369.1989, 88.26741, 13.39880, 1.0)  # fmt: skip
_W4_Z2 = (211.678, 902.3066, 1758.336, 2037.310, 1549.675, 793.4273, 266.2987, 53.59518, 5.0)
_W4_Z4 = (78.86585, 308.1852, 497.3014, 479.2576, 269.2916, 80.39278, 10.0)
_W4_Z6 = (22.03523, 55.02933, 92.75679, 53.59518, 10.0)
_W4_Z8 = (1.496460, 13.39880, 5.0)
_W4_P0 = (153.5168, 549.3954, 919.4955, 946.8970, 662.8097, 328.2151, 115.3772, 27.93941,
          4.264678, 0.3183291)  # fmt: skip
_W4_P2 = (-34.16955, -1.322256, 124.5975, 189.7730, 139.4665, 56.81652, 12.79458, 1.2733163)
_W4_P4 = (2.584042, 10.46332, 24.01655, 29.81482, 12.79568, 1.9099744)
_W4_P6 = (-0.07272979, 0.9377051, 4.266322, 1.273316)
_W4_P8 = (0.0005480304, 0.3183291)

#: ``1/sqrt(pi)``, ``sqrt(pi)`` and ``sqrt(2*pi)``, as ROOT's source spells them.
_RRTPI, _SQRT_PI, _NORMALISE = 0.56418958, 1.7724538, 2.506628
#: The CPF12 poles' abscissa offset, and its square, which every term is divided by.
_Y0, _Y0_SQUARED = 1.5, 2.25


def voigt(xx: float, sigma: float, lg: float, r: int = 4) -> float:
    """``TMath::Voigt(xx, sigma, lg, r)``: a Gaussian of width ``sigma`` and Lorentzian ``lg``.

    ``r`` is the accuracy Wells' form is asked for, 2 to 5; ROOT clamps anything else, and
    the two degenerate widths answer their pure forms without reaching the approximations.
    """
    if sigma < 0 or lg < 0 or (sigma == 0 and lg == 0):
        return 0.0
    if sigma == 0:
        return lg * 0.159154943 / (xx * xx + lg * lg / 4)
    if lg == 0:
        return 0.39894228 / sigma * math.exp(-xx * xx / (2 * sigma * sigma))
    x = xx / sigma / 1.41421356
    y = lg / 2 / sigma / 1.41421356
    return _humlicek(x, y, min(max(r, 2), 5)) / _NORMALISE / sigma


def _humlicek(x: float, y: float, r: int) -> float:
    """The Faddeeva function's real part, by whichever of ROOT's two forms region ``x`` is in."""
    yq = y * y
    yrrtpi = y * _RRTPI
    xlim0 = 1.51 * math.exp(1.144 * r) - y
    xlim1 = 1.60 * math.exp(0.554 * r) - y
    if y <= 1e-6:  # ROOT drops W4's regions 1 and 2 this close to the real axis
        xlim1 = xlim0
        xlim2 = xlim0
    else:
        xlim2 = 6.8 - y
    abx = abs(x)
    xq = abx * abx
    if abx > xlim0:
        return yrrtpi / (xq + yq)
    if abx > xlim1:
        return _w4_first(xq, yq, y)
    if abx > xlim2:
        return _w4_second(xq, yq, y)
    if abx < 3.097 * y - 0.45:
        return _w4_third(xq, y)
    return _cpf12(x, y, abx, xq, 18.1 * y + 1.65)


def _w4_first(xq: float, yq: float, y: float) -> float:
    """Humlicek W4 region 1: a ratio of two quadratics in ``x``."""
    a0 = yq + 0.5
    d = _RRTPI / (a0 * a0 + xq * (yq + yq - 1.0 + xq))
    return d * y * (a0 + xq)


#: W4 region 2's denominator and numerator, as Horner sums in ``x**2`` whose own
#: coefficients are Horner sums in ``y``: ``h0`` and ``e0`` are written out because they are.
_W4_H2 = (-4.5, 9.0, 6.0, 4.0)
_W4_H4 = (10.5, -6.0, 6.0)
_W4_H6 = (-6.0, 4.0)
_W4_H0 = (0.5625, 4.5, 10.5, 6.0, 1.0)
_W4_E0 = (1.875, 8.25, 5.5, 1.0)
_W4_E2 = (5.25, 1.0, 3.0)


def _w4_second(xq: float, yq: float, y: float) -> float:
    """Humlicek W4 region 2: the quartic-over-quartic form about the poles at ``y``."""
    h = [_horner(tuple_, yq) for tuple_ in (_W4_H0, _W4_H2, _W4_H4, _W4_H6)]
    e = [_horner(tuple_, yq) for tuple_ in (_W4_E0, _W4_E2)]
    e.append(0.75 * h[3])
    d = _RRTPI / (h[0] + xq * (h[1] + xq * (h[2] + xq * (h[3] + xq))))
    return d * y * (e[0] + xq * (e[1] + xq * (e[2] + xq)))


def _w4_third(xq: float, y: float) -> float:
    """Humlicek W4 region 3: the near-Lorentzian core, a ratio of two quintics in ``x``."""
    z = (_horner(_W4_Z0, y), _horner(_W4_Z2, y), _horner(_W4_Z4, y), _horner(_W4_Z6, y),
         _horner(_W4_Z8, y))  # fmt: skip
    p = (_horner(_W4_P0, y), _horner(_W4_P2, y), _horner(_W4_P4, y), _horner(_W4_P6, y),
         _horner(_W4_P8, y))  # fmt: skip
    denominator = z[0] + xq * (z[1] + xq * (z[2] + xq * (z[3] + xq * (z[4] + xq))))
    return _SQRT_PI / denominator * (p[0] + xq * (p[1] + xq * (p[2] + xq * (p[3] + xq * p[4]))))


def _cpf12(x: float, y: float, abx: float, xq: float, xlim4: float) -> float:
    """Wells' CPF12 twelve-pole form, which ROOT takes past W4 region 3."""
    ypy0 = y + _Y0
    ypy0q = ypy0 * ypy0
    terms = [_cpf12_term(x, t, ypy0, ypy0q) for t in _CPF12_T]
    if abx <= xlim4:
        total = 0.0
        for (_, _, xm, ym, _, _, xp, yp), c, s in zip(terms, _CPF12_C, _CPF12_S, strict=True):
            total = total + c * (ym + yp) - s * (xm - xp)
        return total
    far = _cpf12_far(terms, y)
    return y * far + math.exp(-xq)


def _cpf12_term(x: float, t: float, ypy0: float, ypy0q: float) -> tuple[float, ...]:
    """One pole's numbers: ``mq``, ``mf``, ``xm``, ``ym``, ``pq``, ``pf``, ``xp``, ``yp``."""
    near, far = x - t, x + t
    mq, pq = near * near, far * far
    mf, pf = 1.0 / (mq + ypy0q), 1.0 / (pq + ypy0q)
    return mq, mf, mf * near, mf * ypy0, pq, pf, pf * far, pf * ypy0


def _cpf12_far(terms: list[tuple[float, ...]], y: float) -> float:
    """CPF12 region II, where each pole's two halves are scaled by its distance from the core."""
    yf = y + _Y0 + _Y0
    total = 0.0
    for (mq, mf, xm, ym, pq, pf, xp, yp), c, s in zip(terms, _CPF12_C, _CPF12_S, strict=True):
        total += (c * (mq * mf - _Y0 * ym) + s * yf * xm) / (mq + _Y0_SQUARED)
        total += (c * (pq * pf - _Y0 * yp) - s * yf * xp) / (pq + _Y0_SQUARED)
    return total
