"""ROOT's own special functions and small numeric helpers, ported from MathCore's C++.

``TMath`` is a thin layer over these: where ROOT answers with its own polynomial approximation
rather than the C library's - the Bessel functions, the dilogarithm, the continued fraction of the
incomplete beta - the digits a macro prints are that approximation's, so it is the approximation
that is ported here, coefficient for coefficient, and not a more accurate function from SciPy.

Each function is ``TMath``'s of the same name in snake_case; ``pyroot.core.tmath`` exposes them
under ROOT's spelling.
"""

from __future__ import annotations

import math
from typing import Any

__all__ = [
    "beta_cf",
    "bessel_i",
    "bessel_i0",
    "bessel_i1",
    "bessel_j0",
    "bessel_j1",
    "bessel_k",
    "bessel_k0",
    "bessel_k1",
    "bessel_y0",
    "bessel_y1",
    "bubble_high",
    "bubble_low",
    "di_log",
    "hash_text",
    "ldexp",
    "norm_cross",
    "normal2plane",
    "roots_cubic",
]


def ldexp(x: float, exponent: int) -> float:
    """``TMath::Ldexp(x, e)``: ``x * 2**e``, which C's ``ldexp`` computes exactly."""
    return math.ldexp(float(x), int(exponent))


#: MurmurHash3's two 64-bit constants, which ``TString::Hash`` uses through its x64_128 form.
_C1 = 0x87C37B91114253D5
_C2 = 0x4CF5AD432745937F
#: The seed ``TString::Hash`` gives MurmurHash3.
_HASH_SEED = 0x6384BA69
#: MurmurHash3's mixing multipliers, which finish each half of the hash.
_FMIX_ONE = 0xFF51AFD7ED558CCD
_FMIX_TWO = 0xC4CEB9FE1A85EC53


def _rotl64(value: int, bits: int) -> int:
    """``ROTL64``: a 64-bit word turned left, the bits leaving one end entering the other."""
    return ((value << bits) | (value >> (64 - bits))) & 0xFFFFFFFFFFFFFFFF


def _fmix64(value: int) -> int:
    """``fmix``: MurmurHash3's final avalanche of a 64-bit word."""
    value ^= value >> 33
    value = (value * _FMIX_ONE) & 0xFFFFFFFFFFFFFFFF
    value ^= value >> 33
    value = (value * _FMIX_TWO) & 0xFFFFFFFFFFFFFFFF
    return value ^ (value >> 33)


def _murmur(first: int, second: int, block: bytes) -> tuple[int, int]:
    """One 16-byte block of MurmurHash3_x64_128, mixed into the two halves of the hash."""
    mask = 0xFFFFFFFFFFFFFFFF
    k1 = int.from_bytes(block[:8], "little")
    k2 = int.from_bytes(block[8:], "little")
    k1 = (_rotl64((k1 * _C1) & mask, 31) * _C2) & mask
    first = (_rotl64(first ^ k1, 27) + second) & mask
    first = (first * 5 + 0x52DCE729) & mask
    k2 = (_rotl64((k2 * _C2) & mask, 33) * _C1) & mask
    second = (_rotl64(second ^ k2, 31) + first) & mask
    second = (second * 5 + 0x38495AB5) & mask
    return first, second


def hash_text(text: Any, count: int | None = None) -> int:
    """``TMath::Hash``: ROOT's hash of a string - ``TString::Hash``'s MurmurHash3_x64_128.

    ROOT seeds MurmurHash3 with ``0x6384BA69`` and answers the low 32 bits of its first half,
    so a caller's table index is that number. An 8-byte input is the one exception in ROOT: a
    pointer's size is hashed with a bare xor instead, whose answer depends on where the bytes
    are, so this uses MurmurHash3 for every length.
    """
    raw = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    if count is not None:
        raw = raw[: int(count)]
    mask = 0xFFFFFFFFFFFFFFFF
    first = second = _HASH_SEED
    whole = len(raw) // 16
    for index in range(whole):
        first, second = _murmur(first, second, raw[index * 16 : index * 16 + 16])
    tail = raw[whole * 16 :]
    if tail:
        k1 = int.from_bytes(tail[:8], "little")
        k1 = (_rotl64((k1 * _C1) & mask, 31) * _C2) & mask
        first ^= k1
        if len(tail) > 8:
            k2 = int.from_bytes(tail[8:], "little")
            k2 = (_rotl64((k2 * _C2) & mask, 33) * _C1) & mask
            second ^= k2
    length = len(raw)
    first ^= length
    second ^= length
    first = (first + second) & mask
    second = (second + first) & mask
    first = _fmix64(first)
    second = _fmix64(second)
    return ((first + second) & mask) & 0xFFFFFFFF


def bubble_high(values: Any, indices: Any) -> None:
    """``TMath::BubbleHigh(n, arr1, arr2)``: the places of ``arr1``, largest first."""
    count = len(values)
    if count <= 0:
        return
    order = sorted(range(count), key=lambda at: -float(values[at]))
    for at, source in enumerate(order):
        indices[at] = source


def bubble_low(values: Any, indices: Any) -> None:
    """``TMath::BubbleLow``: ``arr2`` given the places of ``arr1``, smallest first."""
    count = len(values)
    if count <= 0:
        return
    order = sorted(range(count), key=lambda at: float(values[at]))
    for at, source in enumerate(order):
        indices[at] = source


def norm_cross(first: Any, second: Any) -> tuple[float, list[float]]:
    """``TMath::NormCross(v1, v2, out)``: the cross product and its length.

    ROOT hands the product back through an array and returns the norm; both are answered here.
    """
    one, two = [float(value) for value in first], [float(value) for value in second]
    cross = [
        one[1] * two[2] - one[2] * two[1],
        one[2] * two[0] - one[0] * two[2],
        one[0] * two[1] - one[1] * two[0],
    ]
    return math.sqrt(sum(value * value for value in cross)), cross


def normal2plane(first: Any, second: Any, third: Any) -> list[float]:
    """``TMath::Normal2Plane(p1, p2, p3, normal)``: the plane's normal, normalized.

    The normal is the cross product of two sides, divided by its length, as ROOT divides it.
    """
    one, two, three = (list(map(float, point)) for point in (first, second, third))
    side1 = [two[axis] - one[axis] for axis in range(3)]
    side2 = [three[axis] - one[axis] for axis in range(3)]
    length, cross = norm_cross(side1, side2)
    if length == 0.0:
        return [0.0, 0.0, 0.0]
    return [value / length for value in cross]


def roots_cubic(coefficients: Any) -> tuple[bool, float, float, float]:
    """``TMath::RootsCubic(coef, a, b, c)``: the roots of ``coef[3] x**3 + ... + coef[0]``.

    Answers ROOT's ``Bool_t`` - true when the roots are complex, in which case ``a`` is the real
    one and ``b``/``c`` the real and imaginary parts of the pair - and the three numbers ROOT
    wrote through its references.
    """
    coef = [float(value) for value in coefficients]
    if len(coef) != 4:
        raise ValueError(f"RootsCubic takes the four coefficients of a cubic, not {len(coef)}")
    if coef[3] == 0:
        return False, 0.0, 0.0, 0.0
    r, s, t = coef[2] / coef[3], coef[1] / coef[3], coef[0] / coef[3]
    p = s - (r * r) / 3
    q = (2 * r * r * r) / 27.0 - (r * s) / 3 + t
    discriminant = (p / 3) ** 3 + (q / 2) ** 2
    if discriminant >= 0:
        real, first, second = _cubic_real_pair(p, q, discriminant)
        shift = r / 3
        return True, real - shift, first - shift, second
    first, second, third = _cubic_three_roots(p, q)
    shift = r / 3
    return False, first - shift, second - shift, third - shift


def _cubic_real_pair(p: float, q: float, discriminant: float) -> tuple[float, float, float]:
    """One real root and the real and imaginary parts of a complex pair, as ROOT finds them."""
    root_d = math.sqrt(discriminant)
    one, other = -q / 2 + root_d, -q / 2 - root_d
    u = math.copysign(1.0, one) * math.exp(math.log(abs(one)) / 3) if one else 0.0
    v = math.copysign(1.0, other) * math.exp(math.log(abs(other)) / 3) if other else 0.0
    real = u + v
    return real, -real / 2, ((u - v) * math.sqrt(3.0)) / 2


def _cubic_three_roots(p: float, q: float) -> tuple[float, float, float]:
    """The three real roots of a cubic with a negative discriminant, by the trigonometric form."""
    ps3 = -p / 3
    cphi = max(-1.0, min(1.0, (-q / 2) / math.sqrt(ps3 * ps3 * ps3)))
    phis3 = math.acos(cphi) / 3
    pis3 = math.pi / 3
    root_ps3 = math.sqrt(ps3)
    return (
        2 * root_ps3 * math.cos(phis3),
        -2 * root_ps3 * math.cos(pis3 + phis3),
        -2 * root_ps3 * math.cos(pis3 - phis3),
    )


def _clamped(value: float, floor: float) -> float:
    """``value``, but no smaller in size than ``floor`` - Lentz's guard against a zero."""
    return floor if abs(value) < floor else value


def beta_cf(x: float, a: float, b: float) -> float:
    """``TMath::BetaCf``: the continued fraction of the incomplete beta function.

    Numerical Recipes' ``betacf`` as ROOT ports it - Lentz's algorithm with ROOT's 500-term
    limit, ``3e-14`` tolerance and ``1e-30`` floor.
    """
    itmax, eps, fpmin = 500, 3.0e-14, 1.0e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, _clamped(1.0 - qab * x / qap, fpmin)
    d = 1.0 / d
    h = d
    m = 0
    while True:  # Lentz's loop, which ROOT stops at its term count when it has not converged
        m += 1
        m2 = m * 2
        h, c, d = _lentz_step(h, c, d, m * (b - m) * x / ((qam + m2) * (a + m2)), fpmin)
        h, c, d, delta = _lentz_step_with_delta(
            h, c, d, -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2)), fpmin
        )
        if abs(delta - 1.0) <= eps or m == itmax:
            break
    return h


def _lentz_step(h: float, c: float, d: float, aa: float, fpmin: float) -> tuple[float, ...]:
    """One half of ``betacf``'s Lentz step: ``d`` and ``c`` from ``aa``, the product folded in."""
    d = 1.0 / _clamped(1.0 + aa * d, fpmin)
    c = _clamped(1.0 + aa / c, fpmin)
    return h * d * c, c, d


def _lentz_step_with_delta(
    h: float, c: float, d: float, aa: float, fpmin: float
) -> tuple[float, ...]:
    """The other half, which also answers the correction ``betacf`` tests for convergence."""
    d = 1.0 / _clamped(1.0 + aa * d, fpmin)
    c = _clamped(1.0 + aa / c, fpmin)
    delta = d * c
    return h * delta, c, d, delta


#: ``TMath::DiLog``'s twenty Chebyshev coefficients, which ROOT's port of CERNLIB's ``ddilog``
#: carries for ``|y| <= 1``.
_DILOG = (
    0.42996693560813697, 0.40975987533077106, -0.01858843665014592, 0.00145751084062268,
    -0.00014304184442340, 0.00001588415541880, -0.00000190784959387, 0.00000024195180854,
    -0.00000003193341274, 0.00000000434545063, -0.00000000060578480, 0.00000000008612098,
    -0.00000000001244332, 0.00000000000182256, -0.00000000000027007, 0.00000000000004042,
    -0.00000000000000610, 0.00000000000000093, -0.00000000000000014, 0.00000000000000002,
)  # fmt: skip


def di_log(x: float) -> float:
    """``TMath::DiLog(x)``: the dilogarithm, by CERNLIB's rational approximation.

    ROOT's ``ddilog`` splits the real line into five regions and continues the series from a
    closed form in each; the constants and the twenty-term Chebyshev sum are ROOT's own.
    """
    if x == 1:
        return math.pi * math.pi / 6
    if x == -1:
        return -math.pi * math.pi / 12
    y, sign, added = _dilog_region(x)
    zero, back, h = _dilog_series(y)
    return -(sign * (zero - h * back) + added)


def _dilog_region(x: float) -> tuple[float, float, float]:
    """Which of ROOT's five regions ``x`` falls in: ``y``, the sign, and the closed form added."""
    pi2 = math.pi * math.pi
    t = -x
    if t <= -2:
        return _dilog_beyond(one=t, pi2=pi2)
    if t < -1:
        return _dilog_below(one=t, pi2=pi2)
    if t <= -0.5:
        return _dilog_between(one=t, pi2=pi2)
    if t < 0:
        logged = math.log(1 + t)
        return -t / (1 + t), -1.0, 0.5 * logged * logged
    if t <= 1:
        return t, 1.0, 0.0
    logged = math.log(t)
    return 1 / t, -1.0, pi2 / 6 + 0.5 * logged * logged


def _dilog_beyond(one: float, pi2: float) -> tuple[float, float, float]:
    """``-x <= -2``: ROOT's first region, ``y = -1/(1+t)`` and a difference of logs."""
    first, second = math.log(-one), math.log(1 + 1 / one)
    return -1 / (1 + one), 1.0, -pi2 / 3 + 0.5 * (first * first - second * second)


def _dilog_below(one: float, pi2: float) -> tuple[float, float, float]:
    """``-2 < -x < -1``: ROOT's second region, ``y = -1-t``."""
    logged = math.log(-one)
    return -1 - one, -1.0, -pi2 / 6 + logged * (logged + math.log(1 + 1 / one))


def _dilog_between(one: float, pi2: float) -> tuple[float, float, float]:
    """``-1 <= -x <= -0.5``: ROOT's third region, ``y = -(1+t)/t``."""
    logged = math.log(-one)
    return -(1 + one) / one, 1.0, -pi2 / 6 + logged * (-0.5 * logged + math.log(1 + one))


def _bessel_chebyshev(coefficients: tuple[float, ...], h: float) -> tuple[float, float]:
    """ROOT's Clenshaw sum ``b0 = c[i] + 2h*b1 - b2``: its ``b0``, and the ``b2`` beside it.

    ROOT writes the recurrence by hand in every CERNLIB routine it ports; the answer is the
    last ``b0`` and the ``b2`` that came with it, which those routines combine once more.
    """
    alfa = h + h
    first = second = 0.0
    for coefficient in reversed(coefficients):
        zero = coefficient + alfa * first - second
        second, first = first, zero
    return first, second


def _dilog_series(y: float) -> tuple[float, float, float]:
    """ROOT's Chebyshev sum at ``y``: its ``b0``, its ``b2``, and the ``h`` both are read at."""
    h = y + y - 1
    first, second = _bessel_chebyshev(_DILOG, h)
    return first, second, h


# -- Bessel functions, by ROOT's Abramowitz-Stegun polynomial approximations -------------
#
# ROOT evaluates each polynomial as ``p1 + y*(p2 + y*(...))``; `_horner` reads the coefficients
# highest power last and nests them the same way, so the rounding is ROOT's.

#: The coefficients of each approximation, in ROOT's own order: the constant term first, as
#: ``p1 + y*(p2 + y*(...))`` writes them - a trailing ``1.0`` where the innermost term is ``+ y``.
_BESSEL = {
    "i0_small": (1.0, 3.5156229, 3.0899424, 1.2067492, 0.2659732, 3.60768e-2, 4.5813e-3),
    "i0_large": (
        0.39894228,
        1.328592e-2,
        2.25319e-3,
        -1.57565e-3,
        9.16281e-3,
        -2.057706e-2,
        2.635537e-2,
        -1.647633e-2,
        3.92377e-3,
    ),
    "i1_small": (0.5, 0.87890594, 0.51498869, 0.15084934, 2.658733e-2, 3.01532e-3, 3.2411e-4),
    "i1_large": (
        0.39894228,
        -3.988024e-2,
        -3.62018e-3,
        1.63801e-3,
        -1.031555e-2,
        2.282967e-2,
        -2.895312e-2,
        1.787654e-2,
        -4.20059e-3,
    ),
    "k0_small": (-0.57721566, 0.42278420, 0.23069756, 3.488590e-2, 2.62698e-3, 1.0750e-4, 7.4e-6),
    "k0_large": (
        1.25331414,
        -7.832358e-2,
        2.189568e-2,
        -1.062446e-2,
        5.87872e-3,
        -2.51540e-3,
        5.3208e-4,
    ),
    "k1_small": (1.0, 0.15443144, -0.67278579, -0.18156897, -1.919402e-2, -1.10404e-3, -4.686e-5),
    "k1_large": (
        1.25331414,
        0.23498619,
        -3.655620e-2,
        1.504268e-2,
        -7.80353e-3,
        3.25614e-3,
        -6.8245e-4,
    ),
    "j0_small_top": (
        57568490574.0,
        -13362590354.0,
        651619640.7,
        -11214424.18,
        77392.33017,
        -184.9052456,
    ),
    "j0_small_bottom": (57568490411.0, 1029532985.0, 9494680.718, 59272.64853, 267.8532712, 1.0),
    "j1_small_top": (
        72362614232.0,
        -7895059235.0,
        242396853.1,
        -2972611.439,
        15704.48260,
        -30.16036606,
    ),
    "j1_small_bottom": (144725228442.0, 2300535178.0, 18583304.74, 99447.43394, 376.9991397, 1.0),
    #: ``J_0``'s far form is the one with a minus in its second series: ``q9 - y*q10``.
    "j0_far_first": (1.0, -0.1098628627e-2, 0.2734510407e-4, -0.2073370639e-5, 0.2093887211e-6),
    "j0_far_second": (
        -0.1562499995e-1,
        0.1430488765e-3,
        -0.6911147651e-5,
        0.7621095161e-6,
        -0.934935152e-7,
    ),
    #: ``J_1`` and ``Y_1`` share their far form: a different ``q2`` and a positive ``q10``.
    "j1_far_first": (1.0, 0.183105e-2, -0.3516396496e-4, 0.2457520174e-5, -0.240337019e-6),
    "j1_far_second": (
        0.04687499995,
        -0.2002690873e-3,
        0.8449199096e-5,
        -0.88228987e-6,
        0.105787412e-6,
    ),
    "y0_small_top": (
        -2957821389.0,
        7062834065.0,
        -512359803.6,
        10879881.29,
        -86327.92757,
        228.4622733,
    ),
    "y0_small_bottom": (40076544269.0, 745249964.8, 7189466.438, 47447.26470, 226.1030244, 1.0),
    "y1_small_top": (
        -0.4900604943e13,
        0.1275274390e13,
        -0.5153438139e11,
        0.7349264551e9,
        -0.4237922726e7,
        0.8511937935e4,
    ),
    "y1_small_bottom": (
        0.2499580570e14,
        0.4244419664e12,
        0.3733650367e10,
        0.2245904002e8,
        0.1020426050e6,
        0.3549632885e3,
        1.0,
    ),
    #: ``Y_0``'s far form is ``J_0``'s with ``q10``'s digits one place different.
    "y0_far_first": (1.0, -0.1098628627e-2, 0.2734510407e-4, -0.2073370639e-5, 0.2093887211e-6),
    "y0_far_second": (
        -0.1562499995e-1,
        0.1430488765e-3,
        -0.6911147651e-5,
        0.7621095161e-6,
        -0.934945152e-7,
    ),
}

#: ``0.636619772``: ``2/pi``, which ROOT scales the forms by where it needs it.
_TWO_OVER_PI = 0.636619772
#: Where ROOT switches between the near and far forms, and the phase each subtracts.
_SWITCH_I, _PHASE_J0, _PHASE_J1 = 3.75, 0.785398164, 2.356194491


def _horner(coefficients: tuple[float, ...], value: float) -> float:
    """``p1 + value*(p2 + value*(...))``, the coefficients in ROOT's order: constant first."""
    total = 0.0
    for coefficient in reversed(coefficients):
        total = coefficient + value * total
    return total


def bessel_i0(x: float) -> float:
    """``TMath::BesselI0``: the modified Bessel function ``I_0``, ROOT's approximation."""
    ax = abs(x)
    if ax < _SWITCH_I:
        return _horner(_BESSEL["i0_small"], (x / _SWITCH_I) ** 2)
    return (math.exp(ax) / math.sqrt(ax)) * _horner(_BESSEL["i0_large"], _SWITCH_I / ax)


def bessel_i1(x: float) -> float:
    """``TMath::BesselI1``: the modified Bessel function ``I_1``, ROOT's approximation."""
    ax = abs(x)
    if ax < _SWITCH_I:
        return x * _horner(_BESSEL["i1_small"], (x / _SWITCH_I) ** 2)
    found = (math.exp(ax) / math.sqrt(ax)) * _horner(_BESSEL["i1_large"], _SWITCH_I / ax)
    return -found if x < 0 else found


def bessel_k0(x: float) -> float:
    """``TMath::BesselK0``: the modified Bessel function ``K_0`` for positive ``x``."""
    if x <= 0:
        return 0.0
    if x <= 2:
        return -math.log(x / 2.0) * bessel_i0(x) + _horner(_BESSEL["k0_small"], x * x / 4)
    return (math.exp(-x) / math.sqrt(x)) * _horner(_BESSEL["k0_large"], 2 / x)


def bessel_k1(x: float) -> float:
    """``TMath::BesselK1``: the modified Bessel function ``K_1`` for positive ``x``."""
    if x <= 0:
        return 0.0
    if x <= 2:
        near = math.log(x / 2.0) * bessel_i1(x)
        return near + (1.0 / x) * _horner(_BESSEL["k1_small"], x * x / 4)
    return (math.exp(-x) / math.sqrt(x)) * _horner(_BESSEL["k1_large"], 2 / x)


def bessel_k(n: int, x: float) -> float:
    """``TMath::BesselK(n, x)``: ``K_n`` by upward recurrence from ``K_0`` and ``K_1``."""
    if x <= 0 or n < 0:
        return 0.0
    if n == 0:
        return bessel_k0(x)
    if n == 1:
        return bessel_k1(x)
    tox = 2 / x
    bkm, bk = bessel_k0(x), bessel_k1(x)
    for j in range(1, n):
        bkm, bk = bk, bkm + j * tox * bk
    return bk


#: The iterations ``TMath::BesselI`` allows each order, ROOT's ``iacc``.
_BESSEL_I_ACCURACY = 40
#: The size and scale ROOT renormalises a Bessel series by, to keep it from overflowing.
_BIG_POSITIVE, _BIG_NEGATIVE = 1.0e10, 1.0e-10


def _bessel_i_downward(n: int, magnitude: float) -> tuple[float, float]:
    """ROOT's downward sum for ``I_n``: the order-``n`` term and the ``I_0`` it is divided by."""
    tox = 2 / magnitude
    bip = 0.0
    bi = 1.0
    found = 0.0
    start = 2 * (n + int(math.sqrt(_BESSEL_I_ACCURACY * n)))
    for j in range(start, 0, -1):
        bim = bip + j * tox * bi
        bip, bi = bi, bim
        if abs(bi) > _BIG_POSITIVE:  # renormalise, as ROOT does, before it overflows
            found *= _BIG_NEGATIVE
            bi *= _BIG_NEGATIVE
            bip *= _BIG_NEGATIVE
        if j == n:
            found = bip
    return found, bi


def bessel_i(n: int, x: float) -> float:
    """``TMath::BesselI(n, x)``: ``I_n`` by ROOT's downward recurrence, normalised with ``I_0``.

    The upward recurrence is unstable for a modified Bessel function, so ROOT sums it downwards
    from order ``m`` and scales the lot by ``I_0(x) / bi``; a macro's digits are that sum's.
    """
    if n < 0:
        return 0.0
    if n == 0:
        return bessel_i0(x)
    if n == 1:
        return bessel_i1(x)
    if x == 0 or abs(x) > _BIG_POSITIVE:
        return 0.0
    found, denominator = _bessel_i_downward(n, abs(x))
    found *= bessel_i0(x) / denominator
    return -found if x < 0 and n % 2 == 1 else found


def bessel_j0(x: float) -> float:
    """``TMath::BesselJ0``: the Bessel function ``J_0``, ROOT's approximation."""
    ax = abs(x)
    if ax < 8:
        y = x * x
        return _horner(_BESSEL["j0_small_top"], y) / _horner(_BESSEL["j0_small_bottom"], y)
    z, phase = 8 / ax, ax - _PHASE_J0
    return math.sqrt(_TWO_OVER_PI / ax) * (
        math.cos(phase) * _horner(_BESSEL["j0_far_first"], z * z)
        - z * math.sin(phase) * _horner(_BESSEL["j0_far_second"], z * z)
    )


def bessel_j1(x: float) -> float:
    """``TMath::BesselJ1``: the Bessel function ``J_1``, ROOT's approximation."""
    ax = abs(x)
    if ax < 8:
        y = x * x
        top = x * _horner(_BESSEL["j1_small_top"], y)
        return top / _horner(_BESSEL["j1_small_bottom"], y)
    z, phase = 8 / ax, ax - _PHASE_J1
    found = math.sqrt(_TWO_OVER_PI / ax) * (
        math.cos(phase) * _horner(_BESSEL["j1_far_first"], z * z)
        - z * math.sin(phase) * _horner(_BESSEL["j1_far_second"], z * z)
    )
    return -found if x < 0 else found


def bessel_y0(x: float) -> float:
    """``TMath::BesselY0``: the Bessel function ``Y_0`` for positive ``x``."""
    if x < 8:
        y = x * x
        near = _horner(_BESSEL["y0_small_top"], y) / _horner(_BESSEL["y0_small_bottom"], y)
        return near + _TWO_OVER_PI * bessel_j0(x) * math.log(x)
    z, phase = 8 / x, x - _PHASE_J0
    return math.sqrt(_TWO_OVER_PI / x) * (
        math.sin(phase) * _horner(_BESSEL["y0_far_first"], z * z)
        + z * math.cos(phase) * _horner(_BESSEL["y0_far_second"], z * z)
    )


def bessel_y1(x: float) -> float:
    """``TMath::BesselY1``: the Bessel function ``Y_1`` for positive ``x``."""
    if x < 8:
        y = x * x
        near = x * _horner(_BESSEL["y1_small_top"], y) / _horner(_BESSEL["y1_small_bottom"], y)
        return near + _TWO_OVER_PI * (bessel_j1(x) * math.log(x) - 1 / x)
    z, phase = 8 / x, x - _PHASE_J1
    return math.sqrt(_TWO_OVER_PI / x) * (
        math.sin(phase) * _horner(_BESSEL["j1_far_first"], z * z)
        + z * math.cos(phase) * _horner(_BESSEL["j1_far_second"], z * z)
    )
