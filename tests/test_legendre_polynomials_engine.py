"""``ROOT::Math``'s Legendre polynomials, ``xrdroot.function.legendres``, against ROOT 6.40.04.

ROOT's ``legendre``, ``assoc_legendre`` and ``sph_legendre`` are GSL's ``gsl_sf_legendre_Pl``,
``Plm`` and ``sphPlm``, and GSL evaluates a polynomial by its own three-term recurrence in ``l`` and
``m``; this engine runs the recurrence C++17's ``<cmath>`` specifies. The two agree to the last bit
wherever the answer is a quotient of exacts - every value at ``x = 1/2`` with an even order is one -
and part in the last place where a ``sqrt(1 - x*x)`` enters, so those comparisons carry a relative
tolerance and the oracle's own number beside them. Every number below was printed by the oracle with
``%.17g``.
"""

from __future__ import annotations

import math

import pytest

from xrdroot.function.legendres import assoc_legendre, legendre, sph_legendre

#: How close a number the oracle printed is where a square root is in the arithmetic: GSL's
#: recurrence and this one differ by a place or two in the last digit, and no more.
REL = 1e-14


@pytest.mark.parametrize(
    ("degree", "value"),
    [
        (0, 1.0),
        (1, 0.5),
        (2, -0.125),
        (3, -0.4375),
        (4, -0.2890625),
        (5, 0.08984375),
        (6, 0.3232421875),
    ],
)
def test_every_degree_at_a_half_is_the_oracle_s_exact_value(degree: int, value: float) -> None:
    """The seven degrees ROOT prints for ``x = 1/2``: each is a quotient of exacts, so the two
    recurrences give the same double, bit for bit."""
    assert legendre(degree, 0.5) == value


def test_an_odd_degree_changes_sign_with_the_argument_and_an_even_one_does_not():
    """``P_l(-x)`` is ``(-1)^l P_l(x)``: the recurrence multiplies by ``x`` an odd number of times,
    so the two runs are the same arithmetic with one sign turned round."""
    for degree in (2, 3, 5, 6):
        mirrored = ((-1) ** degree) * legendre(degree, 0.9)
        assert legendre(degree, -0.9) == pytest.approx(mirrored, rel=REL)
    assert legendre(2, 0.9) == pytest.approx(0.7150000000000001, rel=REL)
    assert legendre(3, 0.9) == pytest.approx(0.47250000000000014, rel=REL)  # the oracle's own


def test_the_associated_polynomial_of_order_zero_is_the_plain_one():
    """``A_l^0`` is ``P_l``: the plain recurrence and the associated one with ``m = 0`` are the same
    arithmetic, and both ROOT's and this engine's agree exactly at a half."""
    for degree in range(6):
        assert assoc_legendre(degree, 0, 0.5) == legendre(degree, 0.5)


def test_the_associated_polynomial_carries_no_condon_shortley_phase():
    """``A_1^1(1/2)`` is ``+sqrt(3)/2`` - 0.8660254037844386, the oracle's number - where a phase
    of ``(-1)^m`` would have made it negative."""
    assert assoc_legendre(1, 1, 0.5) == 0.8660254037844386
    assert assoc_legendre(1, 1, 0.5) > 0.0


@pytest.mark.parametrize(
    ("degree", "order", "value"),
    [
        (2, 2, 2.25),
        (3, 2, 5.625),
        (4, 2, 4.21875),
        (5, 2, -4.921875),
        (1, 1, 0.8660254037844386),
        (2, 1, 1.299038105676658),
        (3, 1, 0.3247595264191645),
        (4, 1, -1.3531646934131853),
        (3, 3, 9.7427857925749333),
        (4, 4, 59.062499999999993),
        (5, 5, 460.34662869916559),
    ],
)
def test_every_associated_polynomial_is_the_oracle_s(degree: int, order: int, value: float) -> None:
    """The oracle's ``assoc_legendre(l, m, 0.5)`` for the orders it prints, most of them exact and
    the odd orders within a place of the last digit."""
    assert assoc_legendre(degree, order, 0.5) == pytest.approx(value, rel=REL)


def test_an_order_past_the_degree_is_undefined():
    """``A_l^m`` with ``m > l`` does not exist: ROOT's GSL prints a domain error and answers
    ``nan``, and so does this engine."""
    assert math.isnan(assoc_legendre(1, 2, 0.5))
    assert math.isnan(assoc_legendre(0, 1, 0.9))


def test_the_spherical_polynomial_of_degree_zero_is_flat():
    """``Y_0^0`` is ``1/sqrt(4 pi)``, the same number at every angle: 0.28209479177387814, which the
    oracle prints bit for bit."""
    assert sph_legendre(0, 0, 0.5) == 0.28209479177387814
    assert sph_legendre(0, 0, -1.2) == 0.28209479177387814


@pytest.mark.parametrize(
    ("degree", "order", "value"),
    [
        (1, 0, 0.42878904414183583),
        (1, 1, -0.16563871869489608),
        (2, 0, 0.41330596756220778),
        (2, 1, -0.32503853318233783),
        (2, 2, 0.088784679986342346),
        (3, 0, 0.27861659336351663),
        (3, 1, -0.44169847523833405),
        (3, 2, 0.20614605996878727),
        (3, 3, -0.045976149181370295),
        (4, 0, 0.069301524526497349),
        (4, 1, -0.47592728870864448),
        (4, 2, 0.33762752561059256),
        (4, 3, -0.12104360035332272),
        (4, 4, 0.023379220088129649),
    ],
)
def test_every_spherical_polynomial_is_the_oracle_s(degree: int, order: int, value: float) -> None:
    """The oracle's ``sph_legendre(l, m, 0.5)`` - ``Y_l^m`` at a polar angle of a half radian and
    no azimuth - to within a place of the last digit where GSL and this recurrence differ."""
    assert sph_legendre(degree, order, 0.5) == pytest.approx(value, rel=REL)


def test_the_spherical_polynomial_takes_the_phase_of_its_order():
    """``Y_l^m`` carries ``(-1)^m``: every odd order is negative at this angle and every even one
    positive, which is what separates it from the associated polynomial's missing phase."""
    for degree in range(1, 5):
        assert sph_legendre(degree, 1, 0.5) < 0.0
    for degree in range(2, 5):
        assert sph_legendre(degree, 2, 0.5) > 0.0


def test_a_negative_order_is_read_as_its_size():
    """ROOT's ``sph_legendre`` takes an unsigned order, so a negative one cannot reach it; this
    engine takes the size of what it is given, which is the same answer an unsigned caller gets."""
    assert sph_legendre(2, -1, 0.5) == sph_legendre(2, 1, 0.5)
    assert sph_legendre(3, -2, 0.7) == sph_legendre(3, 2, 0.7)


def test_an_order_past_the_degree_is_no_spherical_harmonic():
    """ROOT's GSL prints a domain error and answers ``nan`` for ``Y_1^2``, ``Y_0^3`` and ``Y_2^3``,
    and so does this engine - where the normalisation used to ask for a factorial of a negative.
    """
    assert math.isnan(sph_legendre(1, 2, 0.5))
    assert math.isnan(sph_legendre(0, 3, 0.5))
    assert math.isnan(sph_legendre(2, 3, 1.0))
