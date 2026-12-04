"""GSL's functions, computed from their definitions, against the numbers ROOT prints for them.

Each is checked twice: against the closed form or the identity that pins it
(``K(0) = pi/2``, ``zeta(2) = pi^2/6``, ``W(x) e^W(x) = x``) and against ROOT
6.40.04's MathMore, which is where the digits were quoted from. ``expint`` is
``Ei``, not ``E1`` - ROOT's name is the exponential integral itself.

Lambert's W once bounced for ever between the two floats its answer lives
between, because Halley's steps at that point are the re-rounding of one to
its neighbour and never fell below the old stop; ``W(10)`` hung. It now stops
when its steps stop shrinking and returns the nearer neighbour, which is the
one ROOT prints.
"""

from __future__ import annotations

import math

import pytest

from pymaths import (
    comp_ellint_1,
    comp_ellint_2,
    ellint_1,
    ellint_2,
    expint,
    lambert_W0,
    riemann_zeta,
)


def test_the_complete_elliptic_integrals_match_the_quarter_turn():
    assert comp_ellint_1(0.0) == pytest.approx(math.pi / 2, rel=1e-15)
    assert comp_ellint_2(0.0) == pytest.approx(math.pi / 2, rel=1e-15)
    assert comp_ellint_1(-0.5) == pytest.approx(comp_ellint_1(0.5))


def test_the_complete_elliptic_integrals_match_root():
    # ROOT: comp_ellint_1(0.5) = 1.6857503548125963, comp_ellint_2(0.5) = 1.4674622093394274.
    assert comp_ellint_1(0.5) == pytest.approx(1.6857503548125963, abs=1e-15)
    assert comp_ellint_2(0.5) == pytest.approx(1.4674622093394274, abs=1e-15)


def test_an_incomplete_integral_at_a_quarter_turn_is_the_complete_one():
    # ROOT: ellint_1(0.5, 0.7) = 0.71362050286777778, ellint_2(0.5, 0.7) = 0.68682918035227036.
    assert ellint_1(0.5, 0.7) == pytest.approx(0.71362050286777778, abs=1e-15)
    assert ellint_2(0.5, 0.7) == pytest.approx(0.68682918035227036, abs=1e-15)
    assert ellint_1(0.5, 0.5 * math.pi) == pytest.approx(comp_ellint_1(0.5), rel=1e-15)
    assert ellint_2(0.5, 0.5 * math.pi) == pytest.approx(comp_ellint_2(0.5), rel=1e-15)


def test_the_elliptic_integrals_refuse_a_modulus_above_one():
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        comp_ellint_1(1.5)
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        comp_ellint_2(-2.0)
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        ellint_1(1.5, 0.5)
    with pytest.raises(ValueError, match=r"needs \|k\| <= 1"):
        ellint_2(2.0, 0.5)


def test_zeta_is_the_series_it_is_defined_by():
    # ROOT: riemann_zeta(3) = 1.2020569031595945.
    assert riemann_zeta(3.0) == pytest.approx(1.2020569031595945, abs=1e-15)
    assert riemann_zeta(2.0) == pytest.approx(math.pi**2 / 6, abs=1e-12)
    assert riemann_zeta(4.0) == pytest.approx(math.pi**4 / 90, abs=1e-12)
    with pytest.raises(ValueError, match="for s > 1"):
        riemann_zeta(1.0)


def test_the_exponential_integral_is_ei_and_matches_root():
    # ROOT: expint(1) = Ei(1) = 1.8951178163559366, and Ei is not E1.
    assert expint(1.0) == pytest.approx(1.8951178163559366, abs=1e-14)
    assert expint(0.0) == -math.inf
    # Ei of a negative argument is the negative of Ei of its magnitude.
    assert expint(-1.0) == pytest.approx(-0.21938393439552029, abs=1e-14)
    # Above 40 the asymptotic series takes over, which is where GSL switches.
    # ROOT: expint(50) = 1.058563689713169e+20.
    assert expint(50.0) == pytest.approx(1.058563689713169e20, rel=1e-15)


def test_lamberts_w_is_roots_answer_on_its_whole_domain():
    # ROOT: lambert_W0(1) = 0.56714329040978384, lambert_W0(-0.2) = -0.25917110181907377.
    assert lambert_W0(1.0) == pytest.approx(0.56714329040978384, abs=1e-15)
    assert lambert_W0(0.0) == 0.0
    assert lambert_W0(-0.2) == pytest.approx(-0.25917110181907377, abs=1e-15)
    with pytest.raises(ValueError, match="not real below"):
        lambert_W0(-1.0)


def test_lamberts_w_stops_when_its_steps_reach_the_last_bit():
    """Halley bouncing between two floats once hung past 10; the nearer float is ROOT's.

    ROOT: lambert_W0(10) = 1.7455280027406994. The iteration reaches it in four
    steps, then re-rounds to its neighbour and back; it stops there now.
    """
    answer = lambert_W0(10.0)
    assert answer == pytest.approx(1.7455280027406994, abs=1e-16)
    assert answer * math.exp(answer) == pytest.approx(10.0, rel=1e-15)
    # A large argument reaches the same noise floor of a much bigger float.
    big = lambert_W0(1e6)
    assert big * math.exp(big) == pytest.approx(1e6, rel=1e-15)
