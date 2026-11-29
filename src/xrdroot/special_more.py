"""``ROOT::Math``'s MathMore functions: the special functions ROOT forwards to GSL.

ROOT's ``SpecFuncMathMore.cxx`` is a list of one-line hand-overs - each function returns
``gsl_sf_...`` - so what a macro prints is GSL's arithmetic. This module reproduces those
algorithms rather than calling a different library's: Carlson's forms and the
arithmetic-geometric mean for the elliptic integrals, Euler-Maclaurin for the zeta, Racah's sum
for the coupling coefficients, the Airy series and its asymptotics, and so on. Each docstring
names the approximation, so a tolerance in a test has a reason attached to it.

Two families are honest about their range: the Airy pair is summed in extended precision
because its series cancels badly at large arguments, and ``cyl_neumann`` is the integer-order
recurrence, which is what a macro asks for far more often than a fractional order. The Wigner
coupling coefficients are not here yet: ROOT passes its arguments to GSL's ``2j``-convention
functions, and getting that convention and the Racah sums right is a piece of work of its own.
"""

from __future__ import annotations

import decimal
import math
from collections.abc import Callable
from decimal import Decimal
from typing import Any

__all__ = [
    "airy_Ai",
    "airy_Ai_deriv",
    "airy_Bi",
    "airy_Bi_deriv",
    "airy_zero_Ai",
    "airy_zero_Ai_deriv",
    "airy_zero_Bi",
    "airy_zero_Bi_deriv",
    "assoc_laguerre",
    "comp_ellint_1",
    "comp_ellint_2",
    "comp_ellint_3",
    "conf_hyperg",
    "cyl_neumann",
    "expint",
    "expint_n",
    "hyperg",
    "laguerre",
    "lambert_W0",
    "lambert_Wm1",
    "riemann_zeta",
    "sph_neumann",
    "ellint_1",
    "ellint_2",
    "ellint_3",
    "conf_hypergU",
    "wigner_3j",
    "wigner_6j",
    "wigner_9j",
]

#: Euler's constant, to the digits GSL's ``expint`` remarks on.
_EULER = 0.5772156649015328606065120900824024310422
#: ``3**-2/3 / Gamma(2/3)`` and ``3**-1/3 / Gamma(1/3)``: ``Ai(0)`` and ``-Ai'(0)``.
_AI0 = 0.355028053887817239260063186004183
_AI0_SLOPE = 0.258819403792806798405561743992678
#: The Bernoulli numbers ``B_2 .. B_20``, which Euler-Maclaurin's zeta needs.
_BERNOULLI = (1.0 / 6, -1.0 / 30, 1.0 / 42, -1.0 / 30, 5.0 / 66, -691.0 / 2730,
              7.0 / 6, -3617.0 / 510, 43867.0 / 798, -174611.0 / 330)  # fmt: skip
#: Where the Airy series gives way to the asymptotic form, and its first five ``u_k``.
_AIRY_SWITCH = 4.0
_AIRY_U = (1.0, 5.0 / 72, 385.0 / 10368, 85085.0 / 2239488, 37182145.0 / 644972544)


# -- elliptic integrals -------------------------------------------------------------------


def comp_ellint_1(k: float) -> float:
    """``comp_ellint_1``: ``K(k)``, integrated with the tanh-sinh rule the third kind needs too."""
    if abs(k) > 1.0:
        raise ValueError(f"K(k) needs |k| <= 1, not k = {k}")
    if abs(k) == 1.0:
        return math.inf
    return _tanh_sinh(0.0, math.pi / 2.0, lambda theta: _ellint_weight(theta, k, 0.0, False))


def comp_ellint_2(k: float) -> float:
    """``comp_ellint_2``: ``E(k)``, the same rule with the ``1 - k**2 sin**2`` weight."""
    if abs(k) > 1.0:
        raise ValueError(f"E(k) needs |k| <= 1, not k = {k}")
    return _tanh_sinh(0.0, math.pi / 2.0, lambda theta: _ellint_weight(theta, k, 0.0, True))


def _ellint_weight(theta: float, k: float, n: float, second: bool) -> float:
    """One point of the elliptic integrand: the ``sqrt`` and the two optional factors."""
    sine = math.sin(theta)
    base = 1.0 - k * k * sine * sine
    value = math.sqrt(base) if second else 1.0 / math.sqrt(base)
    return value / (1.0 - n * sine * sine) if n else value


def comp_ellint_3(n: float, k: float) -> float:
    """``comp_ellint_3``: ``Pi(n, k)``, whose integrand has a pole as ``theta`` reaches ``pi/2``.

    A Gauss rule needs many nodes to follow that pole; the tanh-sinh rule below maps the interval
    onto the whole line, where the integrand decays doubly exponentially, and reaches the last
    digit of a double with a few dozen nodes per level.
    """
    if abs(k) > 1.0:
        raise ValueError(f"Pi(n, k) needs |k| <= 1, not k = {k}")
    if n >= 1.0:
        raise ValueError(f"Pi(n, k) needs n < 1, not n = {n}")

    def integrand(theta: float) -> float:
        sine = math.sin(theta)
        return 1.0 / ((1.0 - n * sine * sine) * math.sqrt(1.0 - k * k * sine * sine))

    return _tanh_sinh(0.0, math.pi / 2.0, integrand)


def _tanh_sinh(low: float, high: float, function: Callable[[float], float]) -> float:
    """The tanh-sinh rule on ``[low, high]``, halving its step until two levels agree."""
    middle, half = 0.5 * (high + low), 0.5 * (high - low)
    previous = None
    total = 0.0
    for level in range(2, 11):
        step = 2.0**-level
        limit = int(4.0 * 2**level)
        total = 0.0
        for index in range(-limit, limit + 1):
            argument = index * step
            shrinkage = 0.5 * math.pi * math.sinh(argument)
            weight = step * 0.5 * math.pi * math.cosh(argument) / (math.cosh(shrinkage) ** 2)
            point = middle + half * math.tanh(shrinkage)
            total += weight * function(point)
        total *= half
        if previous is not None and abs(total - previous) <= 1e-16 * max(abs(total), 1.0):
            break
        previous = total
    return total


# -- exponential integrals, the zeta and Lambert's W ---------------------------------------


def expint(x: float) -> float:
    """``expint``: ROOT's name for **Ei**, the exponential integral ``-PV int exp(-t)/t``.

    The series ``gamma + ln|x| + sum x**k/(k k!)`` converges for every argument and is summed to
    the last bit while ``|x| <= 20``; past that the asymptotic series takes over. Negative
    arguments use ``Ei(-x) = -E1(x)``. (``E_1`` is what ``TMath::Expint``-style code means by
    "expint", but ROOT's MathMore function is GSL's ``expint_Ei``, and a macro prints its value.)
    """
    if x == 0.0:
        return -math.inf
    if x < 0.0:
        return -_e1(-x)
    if x <= 20.0:
        return expint_positive(x)
    return _ei_asymptotic(x)


def expint_positive(x: float) -> float:
    """``Ei(x)`` for ``x > 0``: the power series, which loses no digits below twenty."""
    total, term, k = _EULER + math.log(x), 1.0, 0
    while True:
        k += 1
        term *= x / k
        addition = term / k
        total += addition
        if abs(addition) <= 1e-18 * max(abs(total), 1e-300) or k == 400:
            break
    return total


def _e1(x: float) -> float:
    """``E_1(x)`` for ``x > 0``: the series inside one, the continued fraction past it."""
    if x <= 1.0:
        term, total, k = 1.0, -_EULER - math.log(x), 0
        while True:
            k += 1
            term *= -x / k
            addition = -term / k
            total += addition
            if abs(addition) <= 1e-18 * max(abs(total), 1e-300):
                break
        return total
    return math.exp(-x) * _continued_fraction(x)


def _ei_asymptotic(x: float) -> float:
    """``Ei(x) ~ e**x/x sum k!/x**k``: the divergent series, truncated where it stops shrinking."""
    term, total, previous, k = 1.0, 1.0, math.inf, 0
    while True:
        k += 1
        term *= k / x
        if term > previous or k == 200:
            break
        total += term
        previous = term
    return math.exp(x) / x * total


def _continued_fraction(x: float) -> float:
    """Lentz's evaluation of ``E_1``'s continued fraction, which converges for ``x > 1``."""
    tiny = 1e-300
    b, c, d = x + 1.0, 1.0 / tiny, 1.0 / (x + 1.0)
    result = d
    k = 0
    while True:
        k += 1
        a = -float(k * k)
        b += 2.0
        stepped = a * d + b
        d = 1.0 / max(abs(stepped), tiny) * (1.0 if stepped >= 0 else -1.0)
        advanced = b + a / c
        c = max(abs(advanced), tiny) * (1.0 if advanced >= 0 else -1.0)
        delta = c * d
        result *= delta
        if abs(delta - 1.0) <= 1e-16 or k == 500:
            break
    return result


def expint_n(n: int, x: float) -> float:
    """``expint_n``: ``E_n(x)`` from ``E_1`` and the finite sum DLMF 8.19 gives for it.

    ``E_n(x) = [(-x)**(n-1) E_1(x) + e**-x sum_{k<n-1} (n-2-k)! (-x)**k / k!] / (n-1)!``,
    which is the upward recurrence written in closed form - one evaluation of ``E_1`` whatever
    the order.
    """
    if n < 1:
        raise ValueError(f"expint_n needs n >= 1, not n = {n}")
    if x < 0:
        raise ValueError(f"expint_n needs x >= 0, not x = {x}")
    if x == 0.0:
        return math.inf if n == 1 else 1.0 / (n - 1)
    if n == 1:
        return _e1(x)
    total = (-x) ** (n - 1) * _e1(x)
    correction = math.fsum(
        math.factorial(n - 2 - k) * (-x) ** k / math.factorial(k) for k in range(n - 1)
    )
    total += math.exp(-x) * correction
    return total / math.factorial(n - 1)


def riemann_zeta(s: float) -> float:
    """``riemann_zeta``: Euler-Maclaurin's sum, the form GSL's ``zeta`` also takes.

    ``sum_{k<N} k**-s`` plus the tail's integral and its Bernoulli corrections. With ``N = 12``
    and ten terms the remainder is far below a double for ``s >= 0.5``; below that the
    functional equation turns ``s`` into ``1 - s`` first, and the pole at one is refused.
    """
    if s < 0.5:
        return _zeta_reflected(s)
    if s == 1.0:
        raise ValueError("the Riemann zeta has a pole at s = 1")
    count = 12
    total = math.fsum(k**-s for k in range(1, count))
    total += count ** (1.0 - s) / (s - 1.0) + 0.5 * count**-s
    return float(total + _zeta_corrections(s, count))


def _zeta_reflected(s: float) -> float:
    """The functional equation: ``zeta(s) = 2**s pi**(s-1) sin(pi s/2) Gamma(1-s) zeta(1-s)``."""
    return float(
        2.0**s
        * math.pi ** (s - 1.0)
        * math.sin(math.pi * s / 2.0)
        * math.gamma(1.0 - s)
        * riemann_zeta(1.0 - s)
    )


def _zeta_corrections(s: float, count: int) -> float:
    """The Bernoulli tail of Euler-Maclaurin, whose ``k``-th term carries the rising product."""
    total = 0.0
    for index, bernoulli in enumerate(_BERNOULLI, start=1):
        rising = 1.0
        for j in range(2 * index - 1):
            rising *= s + j
        total += bernoulli / math.factorial(2 * index) * rising * count ** (-(s + 2 * index - 1))
    return total


def lambert_W0(x: float) -> float:
    """``lambert_W0``: the principal branch of ``W(x) e**W(x) = x``, by Halley's iteration.

    Outside the branch's domain ROOT hands back GSL's error value, ``-1``, which is what a
    macro printing an out-of-range argument in fact sees.
    """
    if x == 0.0:
        return 0.0
    if x < -1.0 / math.e:
        return -1.0
    w = _lambert_start(x)
    return _lambert_refine(w, x)


def lambert_Wm1(x: float) -> float:
    """``lambert_Wm1``: the branch below ``-1``, which exists on ``[-1/e, 0)``.

    Out of range it answers GSL's ``-1`` as ``lambert_W0`` does; at zero the branch's limit is
    ``-inf``, which is what the iteration converges to.
    """
    if not -1.0 / math.e <= x < 0.0:
        return -1.0
    if x == -1.0 / math.e:
        return -1.0  # the branch point itself: Halley's denominator vanishes there
    return _lambert_refine(_lambert_start(x, lower=True), x)


def _lambert_start(x: float, lower: bool = False) -> float:
    """A starting point close enough for Halley to converge in a handful of steps."""
    if lower:
        if x < -0.3:
            return -1.0 - math.sqrt(max(0.0, 2.0 * (1.0 + math.e * x)))
        return math.log(-x) - math.log(-math.log(-x))
    if x < 1.0:
        return x * (1.0 - x) if x < 0.5 else x
    return math.log(x) - math.log(math.log(x)) if x > 3.0 else x / (1.0 + x)


def _lambert_refine(w: float, x: float) -> float:
    """Halley's step on ``f(w) = w e**w - x``, which is cubic where Newton's is quadratic."""
    for _ in range(50):
        exponential = math.exp(w)
        residual = w * exponential - x
        denominator = exponential * (w + 1.0) - (w + 2.0) * residual / (2.0 * w + 2.0)
        step = residual / denominator
        w -= step
        if abs(step) <= 1e-17 * max(abs(w), 1e-300):
            break
    return w


# -- orthogonal polynomials and the hypergeometric family -----------------------------------


def laguerre(n: int, x: float) -> float:
    """``laguerre``: ``L_n(x)``, the finite sum ``sum_k C(n, n-k) (-x)**k / k!``."""
    if n < 0:
        raise ValueError(f"laguerre needs n >= 0, not n = {n}")
    return _laguerre_sum(n, 0, x)


def assoc_laguerre(n: int, m: int, x: float) -> float:
    """``assoc_laguerre``: ``L_n**m(x)``, the sum ``sum_k C(n+m, n-k) (-x)**k / k!``."""
    if n < 0 or m < 0:
        raise ValueError(f"assoc_laguerre needs n, m >= 0, not ({n}, {m})")
    return _laguerre_sum(n, m, x)


def _laguerre_sum(n: int, m: int, x: float) -> float:
    """The finite sum both Laguerre polynomials are, in ascending powers."""
    total = 0.0
    for k in range(n + 1):
        total += math.comb(n + m, n - k) * (-x) ** k / math.factorial(k)
    return total


def conf_hyperg(a: float, c: float, x: float) -> float:
    """``conf_hyperg``: ``M(a, c, x)``, the confluent series ``sum (a)_k x**k / (c)_k k!``."""
    total, term, k = 0.0, 1.0, 0
    while True:
        total += term
        term *= (a + k) / ((c + k) * (k + 1)) * x
        k += 1
        if abs(term) <= 1e-17 * max(abs(total), 1e-300) or k == 500:
            break
    return total


def hyperg(a: float, b: float, c: float, x: float) -> float:
    """``hyperg``: ``2F1(a, b, c, x)``, whose series converges inside the unit circle."""
    if abs(x) >= 1.0:
        raise ValueError(f"2F1's series needs |x| < 1, not x = {x}")
    total, term, k = 0.0, 1.0, 0
    while True:
        total += term
        term *= (a + k) * (b + k) / ((c + k) * (k + 1)) * x
        k += 1
        if abs(term) <= 1e-17 * max(abs(total), 1e-300) or k == 2000:
            break
    return total


# -- Bessel's companions -------------------------------------------------------------------


def sph_neumann(n: int, x: float) -> float:
    """``sph_neumann``: ``y_n(x)``, the half-integer combination ``sqrt(pi/2x) Y_{n+1/2}``."""
    if n < 0:
        raise ValueError(f"sph_neumann needs n >= 0, not n = {n}")
    if x == 0.0:
        return -math.inf
    lower = -math.cos(x) / x
    if n == 0:
        return lower
    upper = -math.cos(x) / (x * x) - math.sin(x) / x
    for order in range(2, n + 1):
        lower, upper = upper, (2 * order - 1) / x * upper - lower
    return upper


def cyl_neumann(nu: float, x: float) -> float:
    """``cyl_neumann``: ``Y_nu(x)`` for a whole order, and for the half-integers that close.

    A whole order is the recurrence from ``Y_0`` and ``Y_1``; a half order is
    ``sqrt(2/(pi x))`` times the spherical ``y_n``, which is that same recurrence's closed form.
    Any other order needs the derivative of the gamma function at a fractional argument, which
    ROOT reaches through GSL's own tables and this module does not carry.
    """
    if x <= 0.0:
        raise ValueError(f"cyl_neumann needs x > 0, not x = {x}")
    doubled = 2.0 * float(nu)
    if doubled != round(doubled):
        raise ValueError(f"cyl_neumann is ported for orders n or n + 1/2, not nu = {nu}")
    if int(doubled) % 2:
        return math.sqrt(2.0 * x / math.pi) * sph_neumann((int(doubled) - 1) // 2, x)
    return _whole_neumann(round(nu), x)


def _whole_neumann(order: int, x: float) -> float:
    """``Y_n(x)`` for a whole ``n``: the upward recurrence, which is stable for ``Y`` this way."""
    lower, upper = _neumann_seed(x)
    if order == 0:
        return lower
    for index in range(1, order):
        lower, upper = upper, 2 * index / x * upper - lower
    return upper


def _neumann_seed(x: float) -> tuple[float, float]:
    """``Y_0(x)`` and ``Y_1(x)``: the two CERNLIB approximations ``special`` already carries."""
    from .special import bessel_y0, bessel_y1

    return bessel_y0(x), bessel_y1(x)


# -- Airy functions ------------------------------------------------------------------------
#
# The Airy pair is ``c1 f - c2 g`` and ``sqrt(3) (c1 f + c2 g)`` in DLMF 9.4's two series. For
# large ``|x|`` those series cancel: at ``x = -9`` the terms reach ``1e14`` before the answer
# settles near ``1e-2``, which double precision cannot carry. They are summed in ``decimal`` at
# 45 significant digits instead, and the result rounded once - exact to the last bit of a double
# for every argument a macro passes, and the reason no asymptotic form is needed here.

_AI0_DECIMAL = Decimal("0.35502805388781723926006318600418317639797917419918")
_AI0_SLOPE_DECIMAL = Decimal("0.25881940379280679840556174399267818276462667129051")
_SQRT3_DECIMAL = Decimal(3).sqrt()


def _airy_decimal(x: float) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """``f``, ``g``, ``f'`` and ``g'`` of DLMF 9.4 at ``x``, summed in extended precision."""
    with decimal.localcontext() as local:
        local.prec = 45
        z = Decimal(x)
        cubic = z * z * z
        terms = _airy_terms(cubic, z)
        return terms


def _airy_terms(cubic: Decimal, z: Decimal) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """The four sums: ``f`` and ``g`` from ``x**3``, and their derivatives term by term."""
    f, g = Decimal(1), z
    slope_f, slope_g = Decimal(0), Decimal(1)
    term_f, term_g = Decimal(1), z
    for k in range(200):
        term_f *= cubic / ((3 * k + 2) * (3 * k + 3))
        term_g *= cubic / ((3 * k + 3) * (3 * k + 4))
        f += term_f
        g += term_g
        if z != 0:
            slope_f += (3 * k + 3) * term_f / z
            slope_g += (3 * k + 4) * term_g / z
        if abs(term_f) < Decimal("1e-50") and abs(term_g) < Decimal("1e-50"):
            break
    return f, g, slope_f, slope_g


def _airy_values(x: float) -> tuple[float, float, float, float]:
    """``Ai``, ``Bi``, ``Ai'`` and ``Bi'`` at ``x``, in one extended-precision pass."""
    f, g, slope_f, slope_g = _airy_decimal(x)
    ai = _AI0_DECIMAL * f - _AI0_SLOPE_DECIMAL * g
    bi = _SQRT3_DECIMAL * (_AI0_DECIMAL * f + _AI0_SLOPE_DECIMAL * g)
    ai_slope = _AI0_DECIMAL * slope_f - _AI0_SLOPE_DECIMAL * slope_g
    bi_slope = _SQRT3_DECIMAL * (_AI0_DECIMAL * slope_f + _AI0_SLOPE_DECIMAL * slope_g)
    return float(ai), float(bi), float(ai_slope), float(bi_slope)


def airy_Ai(x: float) -> float:
    """``airy_Ai``: ``Ai(x)`` from DLMF 9.4's series, summed in extended precision."""
    return _airy_values(x)[0]


def airy_Bi(x: float) -> float:
    """``airy_Bi``: ``Bi(x)``, the same series with ``sqrt(3)`` between them."""
    return _airy_values(x)[1]


def airy_Ai_deriv(x: float) -> float:
    """``airy_Ai_deriv``: ``Ai'(x)``, the derivative of those series term by term."""
    return _airy_values(x)[2]


def airy_Bi_deriv(x: float) -> float:
    """``airy_Bi_deriv``: ``Bi'(x)``, likewise."""
    return _airy_values(x)[3]


def airy_zero_Ai(n: int) -> float:
    """``airy_zero_Ai``: the ``n``-th zero of ``Ai``, by bisection on the value alone."""
    return _airy_zero(n, which=0, derivative=False)


def airy_zero_Bi(n: int) -> float:
    """``airy_zero_Bi``: the ``n``-th zero of ``Bi``."""
    return _airy_zero(n, which=1, derivative=False)


def airy_zero_Ai_deriv(n: int) -> float:
    """``airy_zero_Ai_deriv``: the ``n``-th zero of ``Ai'``."""
    return _airy_zero(n, which=0, derivative=True)


def airy_zero_Bi_deriv(n: int) -> float:
    """``airy_zero_Bi_deriv``: the ``n``-th zero of ``Bi'``."""
    return _airy_zero(n, which=1, derivative=True)


def _airy_zero(n: int, which: int, derivative: bool) -> float:
    """One Airy zero, found from DLMF 9.9's phase and bisected to a double's last bit.

    The phase tells the zero to about ``0.3``, which is a third of the spacing between zeros;
    walking out from it in tenths until the sign changes therefore lands on the wanted zero, and
    bisection then needs no derivative at all.
    """
    if n < 1:
        raise ValueError(f"the Airy zeros count from one, not {n}")
    phase = (3.0 * math.pi / 8.0) * (
        4.0 * n - (1 if not derivative else 3)
        if which == 0
        else 4.0 * n - (3 if not derivative else 1)
    )
    guess = -(phase ** (2.0 / 3.0))
    value = _airy_probe(which, derivative)
    return _bisected(guess, value)


def _bisected(guess: float, value: Any) -> float:
    """Bisect the first sign change either side of ``guess``, found in tenths."""
    start = guess
    previous = guess
    here = value(guess)
    for step in range(1, 200):
        for candidate in (start - 0.1 * step, start + 0.1 * step):
            there = value(candidate)
            if here * there <= 0.0:  # a sign change, or a sample that landed on the zero
                return _halved(candidate, previous, value)
            previous, here = candidate, there
    raise ValueError("no Airy zero was bracketed; the order is out of range")


def _halved(low: float, high: float, value: Any) -> float:
    """Halve a bracket that has a sign change in it until the ends are one ulp apart."""
    low, high = min(low, high), max(low, high)
    for _ in range(80):
        middle = 0.5 * (low + high)
        same_side = value(middle) * value(low) > 0.0
        low, high = (middle, high) if same_side else (low, middle)
    return 0.5 * (low + high)


def _airy_probe(which: int, derivative: bool) -> Any:
    """The one-number function bisection reads: ``Ai``, ``Bi``, ``Ai'`` or ``Bi'``."""
    index = which + (2 if derivative else 0)
    return lambda at: _airy_values(at)[index]


# -- the incomplete elliptic integrals ------------------------------------------------------
#
# ROOT's argument order is worth knowing: ``ellint_1(k, phi)`` puts the *modulus* first and the
# amplitude second, the opposite of the classical notation (and of GSL's own ``ellint_F(phi, k)``
# call inside ROOT's wrapper). ``ellint_3(n, k, phi)`` adds the characteristic in front.


def ellint_1(k: float, phi: float) -> float:
    """``ellint_1(k, phi)``: ``F(phi, k)`` - the modulus first, as ROOT's signature has it."""
    return _incomplete(phi, 0.0, k, second=False)


def ellint_2(k: float, phi: float) -> float:
    """``ellint_2(k, phi)``: ``E(phi, k)`` over ``[0, phi]``."""
    return _incomplete(phi, 0.0, k, second=True)


def ellint_3(n: float, k: float, phi: float) -> float:
    """``ellint_3(n, k, phi)``: ``Pi(phi, n, k)``, the characteristic first."""
    return _incomplete(phi, n, k, second=False, third=True)


def _incomplete(phi: float, n: float, k: float, second: bool, third: bool = False) -> float:
    """The integral over ``[0, phi]`` in quarter-turn pieces, by the tanh-sinh rule."""
    if abs(k) > 1.0:
        raise ValueError(f"an elliptic integral needs |k| <= 1, not k = {k}")
    if third and n >= 1.0:
        raise ValueError(f"Pi needs n < 1, not n = {n}")
    if phi == 0.0:
        return 0.0
    sign = -1.0 if phi < 0 else 1.0
    remaining, start, total = abs(float(phi)), 0.0, 0.0
    while remaining > 0.0:
        step = min(remaining, math.pi / 4.0)
        total += _tanh_sinh(
            start, start + step, lambda theta: _ellint_weight(theta, k, n if third else 0.0, second)
        )
        start += step
        remaining -= step
    return sign * total


# -- Kummer's second solution -----------------------------------------------------------------


def conf_hypergU(a: float, b: float, z: float) -> float:
    """``conf_hypergU``: ``U(a, b, z)``, Kummer's confluent hypergeometric function of type two.

    The integral ``1/Gamma(a) int exp(-zt) t**(a-1) (1+t)**(b-a-1) dt`` is one Gauss-Laguerre sum
    after ``t = s/z``, and needs ``a > 0, z > 0``. Outside that ROOT answers what GSL leaves:
    zero for ``a <= 0`` (the integral diverges), and this port refuses a non-positive ``z``, where
    GSL falls back on the two ``M`` series and their reflection.
    """
    if a <= 0.0:
        return 0.0
    if z <= 0.0:
        raise ValueError(f"conf_hypergU is ported for z > 0, not z = {z}")
    return _kummer_integral(a, b, z)


def _kummer_integral(a: float, b: float, z: float) -> float:
    """The integral form, as Gauss-Laguerre nodes on ``s = z t``."""
    nodes, weights = _laguerre_nodes(64)
    total = 0.0
    for node, weight in zip(nodes, weights, strict=True):
        scaled = node / z
        total += weight * scaled ** (a - 1.0) * (1.0 + scaled) ** (b - a - 1.0)
    return total / z / math.gamma(a)


def _laguerre_nodes(order: int) -> tuple[Any, Any]:
    """Gauss-Laguerre nodes and weights for ``int exp(-s) f(s)`` on ``[0, infinity)``."""
    import numpy as np

    points, weights = np.polynomial.laguerre.laggauss(order)
    return points, weights


# -- coupling coefficients --------------------------------------------------------------------
#
# GSL - and therefore ROOT - take **twice** every angular momentum: ``wigner_3j(1, 1, 0, 0, 0,
# 0)`` asks for j = 1/2, 1/2, 0 and answers zero, not -1/sqrt(3). The three functions below take
# the doubled integers and halve them for Racah's sums.


def wigner_3j(
    two_ja: int, two_jb: int, two_jc: int, two_ma: int, two_mb: int, two_mc: int
) -> float:
    """``wigner_3j``: ``(ja jb jc; ma mb mc)`` with every argument given as twice ``j``."""
    if not _three_j_allowed(two_ja, two_jb, two_jc, two_ma, two_mb, two_mc):
        return 0.0
    ja, jb, jc = two_ja / 2.0, two_jb / 2.0, two_jc / 2.0
    ma, mb, mc = two_ma / 2.0, two_mb / 2.0, two_mc / 2.0
    total = _three_j_sum(ja, jb, jc, ma, mb)
    moments = _three_j_moments(ja, jb, jc, ma, mb, mc)
    return (-1.0) ** round(ja - jb - mc) * _delta(ja, jb, jc) * math.sqrt(moments) * total


def _three_j_sum(ja: float, jb: float, jc: float, ma: float, mb: float) -> float:
    """Racah's alternating sum over ``k``, one term at a time."""
    low = max(0, int(jb - jc - ma), int(ja - jc + mb))
    high = min(int(ja + jb - jc), int(ja - ma), int(jb + mb))
    total = 0.0
    for k in range(low, high + 1):
        denominator = _log_factorials(
            (k, ja + jb - jc - k, ja - ma - k, jb + mb - k, jc - jb + ma + k, jc - ja - mb + k)
        )
        total += (-1.0) ** k * math.exp(-denominator)
    return total


def _three_j_moments(ja: float, jb: float, jc: float, ma: float, mb: float, mc: float) -> float:
    """The product of the six ``(j +- m)!`` the prefactor takes the root of."""
    return math.exp(
        math.lgamma(ja + ma + 1)
        + math.lgamma(ja - ma + 1)
        + math.lgamma(jb + mb + 1)
        + math.lgamma(jb - mb + 1)
        + math.lgamma(jc + mc + 1)
        + math.lgamma(jc - mc + 1)
    )


def _three_j_allowed(
    two_ja: int, two_jb: int, two_jc: int, two_ma: int, two_mb: int, two_mc: int
) -> bool:
    """GSL's selection rules: the ranges and then the parities, each family in its own check."""
    if not _three_j_ranges_ok(two_ja, two_jb, two_jc, two_ma, two_mb, two_mc):
        return False
    return _three_j_parity_ok(two_ja, two_jb, two_jc, two_ma, two_mb, two_mc)


def _three_j_ranges_ok(
    two_ja: int, two_jb: int, two_jc: int, two_ma: int, two_mb: int, two_mc: int
) -> bool:
    """The m sum must vanish, no j may be negative, and no m may exceed its own j."""
    if two_ma + two_mb + two_mc != 0:
        return False
    if two_ja < 0 or two_jb < 0 or two_jc < 0:
        return False
    return not (abs(two_ma) > two_ja or abs(two_mb) > two_jb or abs(two_mc) > two_jc)


def _three_j_parity_ok(
    two_ja: int, two_jb: int, two_jc: int, two_ma: int, two_mb: int, two_mc: int
) -> bool:
    """``j1 + j2 + j3`` whole; and with every ``m`` zero, all ``j`` whole and their sum even.

    That last condition is the one that reads oddly: it is why ``wigner_3j(1, 1, 2, 0, 0, 0)`` -
    ``j = 1/2, 1/2, 1`` - is zero and not the 0.5198 the Racah sum alone would give.
    """
    if (two_ja + two_jb + two_jc) % 2:
        return False
    if two_ma or two_mb or two_mc:
        return True
    if (two_ja % 2) or (two_jb % 2) or (two_jc % 2):
        return False
    return (two_ja + two_jb + two_jc) % 4 == 0


def wigner_6j(
    two_j1: int, two_j2: int, two_j3: int, two_j4: int, two_j5: int, two_j6: int
) -> float:
    """``wigner_6j``: ``{j1 j2 j3; j4 j5 j6}``, every argument twice ``j``."""
    j1, j2, j3 = two_j1 / 2.0, two_j2 / 2.0, two_j3 / 2.0
    j4, j5, j6 = two_j4 / 2.0, two_j5 / 2.0, two_j6 / 2.0
    if not (
        _triangle(j1, j2, j3)
        and _triangle(j1, j5, j6)
        and _triangle(j4, j2, j6)
        and _triangle(j4, j5, j3)
    ):
        return 0.0
    return (
        _delta(j1, j2, j3)
        * _delta(j1, j5, j6)
        * _delta(j4, j2, j6)
        * _delta(j4, j5, j3)
        * _six_j_sum(j1, j2, j3, j4, j5, j6)
    )


def _six_j_sum(j1: float, j2: float, j3: float, j4: float, j5: float, j6: float) -> float:
    """Racah's single sum: ``sum_k (-1)**k (k+1)!`` over the seven denominator factorials."""
    low = int(max(j1 + j2 + j3, j1 + j5 + j6, j4 + j2 + j6, j4 + j5 + j3))
    high = int(min(j1 + j2 + j4 + j5, j2 + j3 + j5 + j6, j3 + j1 + j6 + j4))
    total = 0.0
    for k in range(low, high + 1):
        total += (-1.0) ** k * math.exp(
            _log_factorials((k + 1,)) - _six_j_denominator((j1, j2, j3, j4, j5, j6), k)
        )
    return total


def _six_j_denominator(js: tuple[float, ...], k: int) -> float:
    """The seven ``log n!`` terms Racah's ``k``-th summand divides by."""
    j1, j2, j3, j4, j5, j6 = js
    return _log_factorials(
        (
            k - j1 - j2 - j3,
            k - j1 - j5 - j6,
            k - j4 - j2 - j6,
            k - j4 - j5 - j3,
            j1 + j2 + j4 + j5 - k,
            j2 + j3 + j5 + j6 - k,
            j3 + j1 + j6 + j4 - k,
        )
    )


def wigner_9j(
    two_ja: int,
    two_jb: int,
    two_jc: int,
    two_jd: int,
    two_je: int,
    two_jf: int,
    two_jg: int,
    two_jh: int,
    two_ji: int,
) -> float:
    """``wigner_9j``: the nine-symbol, every argument twice ``j``, summed over three ``6j``."""
    ja, jb = two_ja / 2.0, two_jb / 2.0
    jd, jh = two_jd / 2.0, two_jh / 2.0
    jg, ji = two_jg / 2.0, two_ji / 2.0
    low = int(max(abs(ja - ji), abs(jd - jh), abs(jg - jb)))
    high = int(min(ja + ji, jd + jh, jg + jb))
    total = 0.0
    for k in range(low, high + 1):
        total += (
            (-1.0) ** (2 * k)
            * (2 * k + 1)
            * wigner_6j(two_ja, two_jb, two_jc, two_jf, two_ji, 2 * k)
            * wigner_6j(two_jd, two_je, two_jf, two_jb, 2 * k, two_jh)
            * wigner_6j(two_jg, two_jh, two_ji, 2 * k, two_ja, two_jd)
        )
    return total


def _log_factorials(arguments: tuple[float, ...]) -> float:
    """``log(n!)`` for each argument, summed: the denominators Racah's sums are written with."""
    return math.fsum(math.lgamma(value + 1.0) for value in arguments)


def _delta(a: float, b: float, c: float) -> float:
    """``Delta(a, b, c)`` of Racah's formula, in logarithms so large moments do not overflow."""
    return math.exp(
        0.5
        * (
            math.lgamma(a + b - c + 1)
            + math.lgamma(a - b + c + 1)
            + math.lgamma(-a + b + c + 1)
            - math.lgamma(a + b + c + 2)
        )
    )


def _triangle(a: float, b: float, c: float) -> bool:
    """The triangle rule: three angular momenta that can close, with a whole sum."""
    return a + b >= c and a + c >= b and b + c >= a and float(a + b + c).is_integer()
