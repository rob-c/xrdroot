"""The two Bessel families ``TMath`` names, and the special functions a formula reaches.

``ROOT::Math::cyl_bessel_k`` and ``ROOT::Math::sph_bessel`` are the pair no test had called: the
modified Bessel function of the second kind, an integral of ``exp(-x cosh t)``, and the spherical
Bessel function, ``sqrt(pi / 2x) * J(n + 1/2, x)``. Both take an order and a point, both are the
engine's own quadrature, and both answer at zero in a way the oracle does not.

The oracle's numbers, printed with ``%.17g`` at 6.40.04: K(0, 1) 0.42102443824070829, K(2, 0.5)
7.5501835512408695, K(1, 5) 0.0040446134454521655, j(0, 1) 0.8414709848078965 and j(2, 2)
0.19844794905714661. The engine's quadrature agrees to about 1e-14 and no closer, so every value
here is compared with a relative tolerance of ``QUADRATURE_REL``.

``ROOT::Math::cyl_bessel_k(0, 0)`` is where the two disagree: GSL reports a domain error and ROOT
prints **nan**, while this engine answers the limit, **inf** - the function diverges as ``-log x``
at zero, so a nan is the arithmetic rather than the mathematics. The test asserts the engine's
answer with ROOT's beside it, and ``TODO.md`` carries the row.

The second half is the ten one-line functions in ``rootmath`` that no test had evaluated. A formula
reaches them by name - ``ROOT::Math::beta(2.5, 3.5)`` - which is how ROOT's own ``TFormula`` finds
them, so each is checked through ``Function`` rather than by calling the Python function.
"""

from __future__ import annotations

import math

import pytest

from xrdroot.function import Function, bessel

#: The engine's quadrature reaches about fourteen digits where ROOT's GSL does; the comparison is
#: relative because these values span four orders of magnitude, from 4e-3 to 7.5.
QUADRATURE_REL = 5e-14


@pytest.mark.parametrize(
    ("order", "at", "root"),
    [
        (0.0, 1.0, 0.42102443824070829),
        (2.0, 0.5, 7.5501835512408695),
        (1.0, 5.0, 0.0040446134454521655),
    ],
)
def test_the_modified_bessel_function_of_the_second_kind_is_the_oracle_s(
    order: float, at: float, root: float
) -> None:
    """``K_nu(x)``, three points: one below the order, one with the order above the point."""
    assert bessel.cyl_bessel_k(order, at) == pytest.approx(root, rel=QUADRATURE_REL)


def test_the_modified_bessel_function_of_the_second_kind_diverges_at_zero() -> None:
    """ROOT prints nan for K(0, 0), GSL's domain error, where the function's limit is inf."""
    assert bessel.cyl_bessel_k(0.0, 0.0) == math.inf


def test_the_spherical_bessel_function_at_zero_keeps_only_its_zeroth_order() -> None:
    """``j_0(0)`` is 1 and every higher order is 0, the limits of ``sin x / x`` and its powers."""
    assert bessel.sph_bessel(0.0, 0.0) == 1.0
    assert bessel.sph_bessel(1.0, 0.0) == 0.0


@pytest.mark.parametrize(
    ("order", "at", "root"),
    [(0.0, 1.0, 0.8414709848078965), (2.0, 2.0, 0.19844794905714661)],
)
def test_the_spherical_bessel_function_is_the_oracle_s(
    order: float, at: float, root: float
) -> None:
    """``j_0(1)`` is ``sin 1`` to the last digit the quadrature reaches, and ``j_2(2)`` follows."""
    assert bessel.sph_bessel(order, at) == pytest.approx(root, rel=QUADRATURE_REL)


@pytest.mark.parametrize(
    ("text", "at", "root"),
    [
        ("ROOT::Math::erf(x)", 0.5, 0.52049987781304652),
        ("ROOT::Math::erfc(x)", 0.5, 0.47950012218695348),
        ("ROOT::Math::tgamma(x)", 5.5, 52.342777784553519),
        ("ROOT::Math::lgamma(x)", 5.5, 3.9578139676187165),
        ("ROOT::Math::beta(2.5, 3.5)", 0.5, 0.036815538909255402),
        ("ROOT::Math::inc_gamma(2.5, 3)", 0.5, 0.69378108158672158),
        ("ROOT::Math::inc_gamma_c(2.5, 3)", 0.5, 0.30621891841327842),
        ("ROOT::Math::inc_beta(0.25, 2, 3)", 0.5, 0.26171875000000022),
    ],
)
def test_a_special_function_a_formula_names_by_its_root_math_spelling_is_the_oracle_s(
    text: str, at: float, root: float
) -> None:
    """Each is one line - ``math.erf``, ``math.gamma``, a gamma or a beta incomplete.

    The two incomplete gammas are a regularised pair, and ``inc_beta(0.25, 2, 3)`` is the
    regularised beta whose closed form for whole-number shapes is ``1 - (1 - x)^3 (1 + 3x)``;
    both are asserted to the digits the oracle prints, because neither is an integral.
    """
    assert Function("f", text)(at) == pytest.approx(root, rel=1e-15)


def test_the_two_incomplete_gammas_at_one_point_add_to_one() -> None:
    """They are the regularised pair: P(2.5, 3) + Q(2.5, 3) is 1, not ``tgamma(2.5)``.

    ROOT divides each by the complete gamma before returning it, which the oracle shows in one
    line: 0.69378108158672158 + 0.30621891841327842.
    """
    lower = Function("f", "ROOT::Math::inc_gamma(2.5, 3)")
    upper = Function("f", "ROOT::Math::inc_gamma_c(2.5, 3)")
    assert lower(0.0) + upper(0.0) == pytest.approx(1.0, rel=1e-15)


@pytest.mark.parametrize(
    ("text", "at", "root"),
    [
        ("ROOT::Math::cyl_bessel_k(2, x)", 0.5, 7.550183551240829),
        ("ROOT::Math::sph_bessel(0, x)", 0.5, 0.9588510772083915),
    ],
)
def test_a_bessel_function_a_formula_names_is_the_same_function_through_the_table(
    text: str, at: float, root: float
) -> None:
    """The formula path is a thunk over the engine's own array function, so both must agree.

    ``cyl_bessel_k(2, 0.5)`` is 7.550183551240829 through ``Function`` and ``sph_bessel(0, 0.5)``
    is 0.9588510772083915 - ``sin(0.5) / 0.5`` - to the digits the quadrature reaches.
    """
    assert Function("f", text)(at) == pytest.approx(root, rel=QUADRATURE_REL)


def test_the_two_bessel_thunks_in_rootmath_pass_the_pair_straight_through() -> None:
    """``rootmath``'s ``cyl_bessel_k``/``sph_bessel`` are the table's entry to the engine's pair.

    A formula written ``ROOT::Math::cyl_bessel_k(2, x)`` reaches ``function.bessel`` through the
    formula library rather than through these two, so the thunks need calling by name: they are in
    ``rootmath.__all__`` and a script may import them.
    """
    from xrdroot.function import rootmath

    assert rootmath.cyl_bessel_k(2.0, 0.5) == pytest.approx(7.550183551240829, rel=QUADRATURE_REL)
    assert rootmath.sph_bessel(0.0, 0.5) == pytest.approx(0.9588510772083915, rel=QUADRATURE_REL)
