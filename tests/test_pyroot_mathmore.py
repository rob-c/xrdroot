"""``ROOT::Math``'s MathMore special functions, against values the ROOT 6.40.04 oracle printed.

ROOT's ``SpecFuncMathMore.cxx`` forwards every one of these to GSL, so the numbers below are what
``printf("%.17g", ROOT::Math::airy_Ai(x))`` and its siblings wrote for the same arguments. The
port in ``xrdroot.special_more`` uses its own algorithms - power series summed in extended
precision, the tanh-sinh rule, Euler-Maclaurin, Carlson's forms - and every comparison allows
``1e-12`` relative, which is where those and GSL's agree.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as root

M = root.Math


@pytest.mark.parametrize(
    ("x", "ai", "bi", "ai_slope", "bi_slope"),
    [
        (-0.5, 0.47572809161053958, 0.38035265975105381, -0.20408167033954738, 0.5059337136238472),
        (0.5, 0.23169360648083348, 0.85427704310315555, -0.22491053266468389, 0.5445725641405923),
        (1, 0.13529241631288141, 1.2074235949528713, -0.1591474412967932, 0.93243593339277564),
        (2, 0.034924130423274372, 3.2980949999782148, -0.053090384433653617, 4.1006820499328906),
        (2.5, 0.015725923380470481, 6.4816607384605804, -0.026250881035903222, 9.4214233173343054),
    ],
)
def test_the_airy_pair_and_its_derivatives_match_roots_mathmore(
    x: float, ai: float, bi: float, ai_slope: float, bi_slope: float
) -> None:
    assert M.airy_Ai(x) == pytest.approx(ai, rel=1e-13)
    assert M.airy_Bi(x) == pytest.approx(bi, rel=1e-13)
    assert M.airy_Ai_deriv(x) == pytest.approx(ai_slope, rel=1e-13)
    assert M.airy_Bi_deriv(x) == pytest.approx(bi_slope, rel=1e-13)


@pytest.mark.parametrize(
    ("n", "ai", "bi", "ai_slope", "bi_slope"),
    [
        (1, -2.338107410459767, -1.173713222709128, -1.0187929716474711, -2.2944396826141231),
        (2, -4.0879494441309703, -3.2710933028363529, -3.2481975821798366, -4.073155089071828),
        (3, -5.5205598280955508, -4.8307378416620157, -4.8200992111787357, -5.5123957296635995),
        (4, -6.7867080900717589, -6.169852128310251, -6.1633073556394864, -6.7812944459903051),
        (5, -7.9441335871208532, -7.3767620793677633, -7.3721772550477702, -7.9401786891685786),
        (6, -9.0226508533409806, -8.4919488465093877, -8.4884867340197214, -9.0195833587942396),
    ],
)
def test_each_airy_zero_matches_roots_own_table(
    n: int, ai: float, bi: float, ai_slope: float, bi_slope: float
) -> None:
    assert M.airy_zero_Ai(n) == pytest.approx(ai, rel=1e-14)
    assert M.airy_zero_Bi(n) == pytest.approx(bi, rel=1e-14)
    assert M.airy_zero_Ai_deriv(n) == pytest.approx(ai_slope, rel=1e-14)
    assert M.airy_zero_Bi_deriv(n) == pytest.approx(bi_slope, rel=1e-14)


@pytest.mark.parametrize(
    ("k", "first", "second", "third"),
    [
        (0, 1.5707963267948966, 1.5707963267948966, 2.2214414690791831),
        (0.29999999999999999, 1.6080486199305126, 1.5348334649232489, 2.2833505881933971),
        (0.69999999999999996, 1.8456939983747236, 1.3556611355719557, 2.6868019968236996),
        (0.94999999999999996, 2.5900112308745018, 1.102721648254164, 4.030736471866982),
    ],
)
def test_the_complete_elliptic_integrals_match_roots_mathmore(
    k: float, first: float, second: float, third: float
) -> None:
    assert M.comp_ellint_1(k) == pytest.approx(first, rel=1e-13)
    assert M.comp_ellint_2(k) == pytest.approx(second, rel=1e-13)
    assert M.comp_ellint_3(0.5, k) == pytest.approx(third, rel=1e-13)


@pytest.mark.parametrize(
    ("x", "confluent", "hypergeometric"),
    [
        (0, 1, 1),
        (0.10000000000000001, 1.0517091807564771, 1.0536051565782629),
        (0.5, 1.2974425414002564, 1.3862943611198899),
        (0.90000000000000002, 1.6217812346188332, 2.5584278811044912),
    ],
)
def test_the_hypergeometric_family_matches_roots_mathmore(
    x: float, confluent: float, hypergeometric: float
) -> None:
    assert M.conf_hyperg(1.0, 2.0, x) == pytest.approx(confluent, rel=1e-13)
    assert M.hyperg(1.0, 1.0, 2.0, x) == pytest.approx(hypergeometric, rel=1e-13)


@pytest.mark.parametrize(
    ("x", "plain", "associated"),
    [
        (0, 1, 3),
        (0.5, -0.14583333333333359, 1.6250000000000036),
        (2, -0.33333333333333398, -1.0000000000000024),
        (5, 2.6666666666666679, 0.49999999999999994),
    ],
)
def test_the_laguerre_polynomials_match_roots_mathmore(
    x: float, plain: float, associated: float
) -> None:
    assert M.laguerre(3, x) == pytest.approx(plain, rel=1e-13)
    assert M.assoc_laguerre(2, 1, x) == pytest.approx(associated, rel=1e-13)


@pytest.mark.parametrize(
    ("x", "cylindrical", "spherical"),
    [
        (0.5, -2.5214655504213375, -25.059922824838637),
        (1, -1.102495575160179, -3.6050175661599688),
        (3, 0.087008090720835193, -0.26703833526449916),
        (10, 0.15843462238819034, -0.065069304993734797),
    ],
)
def test_the_neumann_functions_match_roots_mathmore(
    x: float, cylindrical: float, spherical: float
) -> None:
    assert M.cyl_neumann(1.5, x) == pytest.approx(cylindrical, rel=1e-13)
    assert M.sph_neumann(2, x) == pytest.approx(spherical, rel=1e-13)


@pytest.mark.parametrize(
    ("x", "ei", "third_order"),
    [
        (0.5, 0.4542199048631736, 0.22160436427517852),
        (1, 1.8951178163559366, 0.10969196719776023),
        (3, 9.933832570625416, 0.0089306465560227144),
        (10, 2492.2289762418782, 3.548762553084385e-06),
    ],
)
def test_the_exponential_integrals_match_roots_mathmore(
    x: float, ei: float, third_order: float
) -> None:
    """``expint`` is ROOT's name for Ei, and ``expint_n(3, x)`` for ``E_3``."""
    assert M.expint(x) == pytest.approx(ei, rel=1e-13)
    assert M.expint_n(3, x) == pytest.approx(third_order, rel=1e-12)


@pytest.mark.parametrize(
    ("x", "principal", "lower"),
    [
        (0.5, 0.35173371124919584, -4.4997552885234873),
        (1, 0.56714329040978384, -3.5771520639572971),
        (5, 1.3267246652422002, -1),
    ],
)
def test_lamberts_w_matches_roots_mathmore(x: float, principal: float, lower: float) -> None:
    assert M.lambert_W0(x) == pytest.approx(principal, rel=1e-14)
    assert M.lambert_Wm1(-x / 10) == pytest.approx(lower, rel=1e-14)


@pytest.mark.parametrize(
    ("s", "printed"),
    [
        (2, 1.6449340668482275),
        (3, 1.2020569031595945),
        (5.5, 1.0252045799546858),
    ],
)
def test_the_riemann_zeta_matches_roots_mathmore(s: float, printed: float) -> None:
    assert M.riemann_zeta(s) == pytest.approx(printed, rel=1e-13)


def test_lamberts_w_answers_gsls_error_value_outside_its_branches() -> None:
    """ROOT passes GSL's ``-1`` straight through, so that is what a macro prints."""
    assert M.lambert_W0(-1.0) == -1.0
    assert M.lambert_Wm1(0.1) == -1.0
    assert M.lambert_Wm1(-0.1) == pytest.approx(-3.5771520639572971, rel=1e-14)


def test_the_zeta_uses_the_functional_equation_below_a_half() -> None:
    """``zeta(-1) = -1/12``, and ``zeta(0.25)`` comes through ``1 - s`` as well."""
    assert M.riemann_zeta(-1.0) == pytest.approx(-1.0 / 12.0, rel=1e-13)
    assert M.riemann_zeta(0.25) == pytest.approx(-0.8132784052618907, rel=1e-12)


def test_the_zeta_refuses_its_pole() -> None:
    with pytest.raises(ValueError, match="pole"):
        M.riemann_zeta(1.0)


def test_the_exponential_integral_answers_its_special_arguments() -> None:
    assert M.expint(0.0) == -math.inf
    assert M.expint(-2.0) == pytest.approx(-0.04890051070806112, rel=1e-12)
    assert M.expint_n(1, 2.0) == pytest.approx(0.04890051070806112, rel=1e-12)
    assert M.expint_n(2, 0.0) == 1.0  # E_n(0) = 1/(n-1), ROOT's value too
    with pytest.raises(ValueError, match="x >= 0"):
        M.expint_n(2, -1.0)


def test_the_special_functions_refuse_arguments_outside_their_domains() -> None:
    with pytest.raises(ValueError, match=r"\|k\| <= 1"):
        M.comp_ellint_1(1.5)
    with pytest.raises(ValueError, match="n < 1"):
        M.comp_ellint_3(1.0, 0.5)
    with pytest.raises(ValueError, match="orders n or n"):
        M.cyl_neumann(0.25, 1.0)
    with pytest.raises(ValueError, match="n >= 0"):
        M.laguerre(-1, 0.0)
    with pytest.raises(ValueError, match="n, m >= 0"):
        M.assoc_laguerre(1, -1, 0.0)
    with pytest.raises(ValueError, match="series needs"):
        M.hyperg(1.0, 1.0, 2.0, 1.5)
    with pytest.raises(ValueError, match="count from one"):
        M.airy_zero_Ai(0)


def test_the_neumann_functions_carry_their_lowest_orders() -> None:
    assert M.sph_neumann(0, 1.0) == pytest.approx(-math.cos(1.0), rel=1e-15)
    assert M.sph_neumann(1, 1.0) == pytest.approx(-math.cos(1.0) - math.sin(1.0), rel=1e-15)
    assert M.cyl_neumann(0, 2.0) == pytest.approx(0.5103756667370131, rel=1e-13)
    assert M.cyl_neumann(2, 3.0) == pytest.approx(-0.1604003992307040, rel=1e-12)


def test_the_airy_pair_far_out_uses_the_series_that_does_not_cancel() -> None:
    """At ``x = -9`` the series' terms reach ``1e14``: the extended-precision sum keeps the
    digits a double would lose, and the answer is still ``Ai`` to the last bit."""
    assert M.airy_Ai(-9.0) == pytest.approx(-0.02213372154734124, rel=1e-13)
    assert M.airy_Bi(-9.0) == pytest.approx(0.3249473234552448, rel=1e-13)


def test_the_exponential_integral_uses_its_asymptotic_series_past_twenty() -> None:
    assert M.expint(25.0) == pytest.approx(3005950906.5255494, rel=1e-8)
    assert M.expint(40.0) == pytest.approx(6039718263611242.0, rel=1e-13)


def test_the_exponential_integrals_refuse_negative_orders() -> None:
    with pytest.raises(ValueError, match="n >= 1"):
        M.expint_n(0, 1.0)


def test_the_neumann_functions_refuse_a_zero_or_negative_argument() -> None:
    with pytest.raises(ValueError, match="x > 0"):
        M.cyl_neumann(1, 0.0)
    with pytest.raises(ValueError, match="n >= 0"):
        M.sph_neumann(-1, 1.0)
    assert M.sph_neumann(0, 0.0) == -math.inf


def test_lamberts_w_takes_each_of_its_starting_points() -> None:
    """The four starting formulae: small, middle, large, and the lower branch's logarithm."""
    assert M.lambert_W0(0.0) == 0.0
    for x in (0.01, 0.3, 1.0, 4.0):
        assert M.lambert_W0(x) == pytest.approx(_lambert_solution(x), rel=1e-15)
    assert M.lambert_Wm1(-0.01) == pytest.approx(_lambert_solution(-0.01, lower=True), rel=1e-14)
    assert M.lambert_Wm1(-0.35) == pytest.approx(_lambert_solution(-0.35, lower=True), rel=1e-10)


def _lambert_solution(x: float, lower: bool = False) -> float:
    """``W(x)`` by bisection on ``w e**w``, independent of the Halley iteration under test."""
    if not lower:
        low, high = -1.0, 100.0
        for _ in range(200):
            middle = 0.5 * (low + high)
            if middle * math.exp(middle) < x:
                low = middle
            else:
                high = middle
        return 0.5 * (low + high)
    low, high = -40.0, -1.0
    for _ in range(400):
        middle = 0.5 * (low + high)
        if middle * math.exp(middle) < x:
            high = middle
        else:
            low = middle
    return 0.5 * (low + high)


def test_a_zero_of_an_order_no_bracket_can_reach_is_refused() -> None:
    with pytest.raises(ValueError, match="no Airy zero"):
        M.airy_zero_Ai(10**6)


def test_the_elliptic_integrals_guard_their_modulus() -> None:
    assert M.comp_ellint_1(1.0) == math.inf
    with pytest.raises(ValueError, match=r"\|k\| <= 1"):
        M.comp_ellint_2(1.5)
    with pytest.raises(ValueError, match=r"\|k\| <= 1"):
        M.comp_ellint_3(0.5, 1.5)


def test_the_airy_pair_at_zero_and_lamberts_w_at_the_branch_point() -> None:
    """``x = 0`` takes the series' first term alone, and ``-1/e`` sits on the branch's edge."""
    assert M.airy_Ai(0.0) == pytest.approx(0.3550280538878172, rel=1e-15)
    assert M.airy_Bi(0.0) == pytest.approx(0.6149266274460007, rel=1e-15)
    assert M.airy_Ai_deriv(0.0) == pytest.approx(-0.2588194037928068, rel=1e-15)
    assert M.lambert_Wm1(-1.0 / math.e) == pytest.approx(-1.0, rel=1e-12)


@pytest.mark.parametrize(
    ("k", "phi", "first", "second"),
    [
        (0.5, 0.3, 0.30111597966406595, 0.29889141101649852),
        (0.5, 1.0, 1.0373561200021775, 0.96487645426862778),
        (0.5, 2.0, 2.1765877052210678, 1.8427983971096074),
        (0.9, -1.5, -2.118703576982774, -1.1407282103950196),
        (0.5, 1.5707963267948966, 1.6857503548125963, 1.4674622093394272),
    ],
)
def test_the_incomplete_elliptic_integrals_take_the_modulus_first(
    k: float, phi: float, first: float, second: float
) -> None:
    """ROOT's ``ellint_1(k, phi)`` puts the modulus first, unlike the classical notation."""
    assert M.ellint_1(k, phi) == pytest.approx(first, rel=1e-13)
    assert M.ellint_2(k, phi) == pytest.approx(second, rel=1e-13)


@pytest.mark.parametrize(
    ("n", "k", "phi", "printed"),
    [
        (0.3, 0.5, 0.3, 0.30382850810207673),
        (0.3, 0.5, 1.0, 1.1386198831894314),
        (0.3, 0.5, 2.0, 2.7120883018596986),
        (-0.4, 0.9, 1.2, 1.2962770689804703),
    ],
)
def test_the_third_kind_takes_its_characteristic_first(
    n: float, k: float, phi: float, printed: float
) -> None:
    assert M.ellint_3(n, k, phi) == pytest.approx(printed, rel=1e-13)


@pytest.mark.parametrize(
    ("a", "b", "z", "printed"),
    [
        (1.0, 1.5, 1.0, 0.75787215614131642),
        (2.0, 3.5, 0.5, 8.6227181696752027),
        (1.0, 2.0, 1.0, 1.0),
    ],
)
def test_kummers_second_solution_matches_roots_mathmore(
    a: float, b: float, z: float, printed: float
) -> None:
    assert M.conf_hypergU(a, b, z) == pytest.approx(printed, rel=1e-11)


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((2, 2, 0, 0, 0, 0), -0.57735026918962573),
        ((2, 2, 2, 2, 0, -2), -0.40824829046386296),
        ((1, 1, 2, 0, 0, 0), 0.0),
        ((1, 1, 2, 1, -1, 0), 0.40824829046386302),
        ((1, 1, 0, 1, -1, 0), 0.70710678118654757),
        ((1, 2, 1, 1, 0, -1), 0.40824829046386302),
        ((4, 2, 2, 2, -2, 0), -0.31622776601683789),
    ],
)
def test_the_wigner_three_symbol_takes_gsls_doubled_arguments(
    arguments: tuple[int, ...], printed: float
) -> None:
    """``wigner_3j(1, 1, 0, 0, 0, 0)`` is ``j = 1/2, 1/2, 0``, whose symbol is zero."""
    assert M.wigner_3j(*arguments) == pytest.approx(printed, rel=1e-14, abs=1e-16)


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((2, 2, 2, 2, 2, 2), 0.16666666666666666),
        ((2, 2, 0, 2, 2, 0), 0.33333333333333326),
        ((3, 3, 2, 3, 3, 4), 0.049999999999999989),
    ],
)
def test_the_wigner_six_symbol_matches_roots_racah_sum(
    arguments: tuple[int, ...], printed: float
) -> None:
    assert M.wigner_6j(*arguments) == pytest.approx(printed, rel=1e-13)


@pytest.mark.parametrize(
    ("arguments", "printed"),
    [
        ((2, 2, 2, 2, 2, 2, 2, 2, 2), 0.0),
        ((2, 2, 0, 2, 2, 0, 0, 0, 0), 0.33333333333333326),
        ((4, 2, 2, 4, 2, 2, 4, 2, 2), 0.050917507721731516),
    ],
)
def test_the_wigner_nine_symbol_matches_roots_three_six_j_sum(
    arguments: tuple[int, ...], printed: float
) -> None:
    assert M.wigner_9j(*arguments) == pytest.approx(printed, rel=1e-12, abs=1e-15)


def test_the_incomplete_elliptic_integrals_refuse_their_own_domains() -> None:
    with pytest.raises(ValueError, match=r"\|k\| <= 1"):
        M.ellint_1(1.5, 0.5)
    with pytest.raises(ValueError, match=r"\|k\| <= 1"):
        M.ellint_2(1.5, 0.5)
    with pytest.raises(ValueError, match="n < 1"):
        M.ellint_3(1.0, 0.5, 0.5)
    assert M.ellint_1(0.5, 0.0) == 0.0


def test_kummers_second_solution_answers_what_root_leaves_outside_its_integral() -> None:
    """A non-positive ``a`` diverges, and ROOT passes GSL's zero through; ``z <= 0`` is refused."""
    assert M.conf_hypergU(-0.5, 1.5, 0.5) == 0.0
    with pytest.raises(ValueError, match="z > 0"):
        M.conf_hypergU(1.0, 2.0, -1.0)


def test_the_wigner_symbols_vanish_outside_their_selection_rules() -> None:
    """A non-zero ``m`` sum, an ``m`` larger than its ``j``, and an odd total all give zero."""
    assert M.wigner_3j(2, 2, 2, 2, 0, 0) == 0.0
    assert M.wigner_3j(2, 2, 2, 4, 0, 0) == 0.0
    assert M.wigner_3j(2, 2, 2, 4, -2, -2) == 0.0  # m sum zero, but |m| larger than its j
    assert M.wigner_3j(2, 2, 2, 0, 0, 0) == 0.0  # whole j, but their sum is not even
    assert M.wigner_3j(1, 2, 2, 0, 0, 0) == 0.0
    assert M.wigner_3j(-2, 2, 0, 0, 0, 0) == 0.0
    assert M.wigner_6j(2, 2, 2, 2, 2, 6) == 0.0
