"""``ROOT::Math::ChebyshevApprox``, against values the ROOT 6.40.04 oracle printed.

ROOT's class is a wrapper over GSL's Chebyshev series, so the numbers below are what
``ChebyshevApprox(Functor1D, a, b, n)`` printed for ``sin`` on ``[0, pi]`` at order ten and
for ``exp(x) + x*x`` on ``[-1, 2]`` at order six.

The comparisons allow a relative ``1e-6`` on the two values that are a difference of nearly
equal terms: GSL sums the series' coefficients through an FFT, this port through the cosine
transform itself, and those two round differently in the seventh digit.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as root

PI = 3.141592653589793


def _series() -> root.Math.ChebyshevApprox:
    return root.Math.ChebyshevApprox(math.sin, 0.0, PI, 10)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (0.5, 0.47942553888109191),
        (1.5, 0.99749498661355984),
        (3.0, 0.14112000806226993),
    ],
)
def test_the_chebyshev_series_matches_roots_gsl_evaluation(x: float, printed: float) -> None:
    assert _series()(x) == pytest.approx(printed, rel=1e-14)


def test_the_chebyshev_series_answers_zero_at_the_end_of_its_range_as_root_does() -> None:
    """``sin(0)`` through an order-ten series is a difference of tenths: it prints as 4e-10."""
    assert _series()(0.0) == pytest.approx(-4.3719916575923889e-10, abs=1e-12)


def test_the_error_estimate_is_the_pair_of_neglected_terms_root_reports() -> None:
    value, error = _series().EvalErr(0.5)
    assert value == pytest.approx(0.47942553888109191, rel=1e-14)
    assert error == pytest.approx(4.6751642220359994e-08, rel=1e-6)  # the last coefficient
    assert _series().EvalErr(0.5, 4)[1] == pytest.approx(0.027992079617547929, rel=1e-6)
    # ROOT's EvalErr(x, n) reads only the first n coefficients, whose last two are bigger.
    value_at, error_at = _series().EvalErr(0.5, 3)
    assert value_at == pytest.approx(0.50725767621170226, rel=1e-14)
    assert error_at == pytest.approx(4.1970442265365456e-16, abs=1e-15)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (0.0, 1.0000000339486455),
        (0.5, 0.87758256274554547),
        (1.5, 0.070737201410297254),
        (3.0, -0.98999248986943922),
    ],
)
def test_the_derivatives_series_matches_roots_gsl_calc_deriv(x: float, printed: float) -> None:
    assert _series().Deriv()(x) == pytest.approx(printed, rel=1e-14)


@pytest.mark.parametrize(
    ("x", "printed"),
    [
        (0.0, 2.2204460492503131e-16),
        (0.5, 0.12241744451938408),
        (1.5, 0.92926280326444355),
        (3.0, 1.9899924998998233),
    ],
)
def test_the_integrals_series_vanishes_at_the_left_range_value_as_roots_does(
    x: float, printed: float
) -> None:
    assert _series().Integral()(x) == pytest.approx(printed, abs=1e-14)


def test_a_polynomials_series_reproduces_it_and_its_order_can_be_cut() -> None:
    """``exp(x) + x*x`` on ``[-1, 2]``, whose order six prints these two values under ROOT."""
    series = root.Math.ChebyshevApprox(lambda x: math.exp(x) + x * x, -1.0, 2.0, 6)
    assert series(0.0) == pytest.approx(0.99994000935655247, rel=1e-14)
    assert series(1.5) == pytest.approx(6.731592155201378, rel=1e-14)
    assert series(0.25, 3) == pytest.approx(1.3141291735050822, rel=1e-13)


def test_a_series_longer_lived_than_its_first_terms_keeps_its_whole_order() -> None:
    series = root.Math.ChebyshevApprox(math.exp, 0.0, 1.0, 20)
    assert series(0.5) == pytest.approx(math.exp(0.5), rel=1e-15)
    assert repr(series) == "ChebyshevApprox(order=20, [0.0, 1.0])"


def test_a_series_needs_a_range_that_makes_sense() -> None:
    with pytest.raises(ValueError, match="a < b"):
        root.Math.ChebyshevApprox(math.sin, 1.0, 1.0, 4)
    with pytest.raises(ValueError, match="needs the range"):
        root.Math.ChebyshevApprox(math.sin)


def test_a_one_coefficient_series_has_nothing_to_derive_or_integrate() -> None:
    """ROOT's order zero is a constant, whose two recursions both answer a zero series."""
    series = root.Math.ChebyshevApprox(lambda x: 2.0, 0.0, 1.0, 0)
    assert series(0.5) == pytest.approx(2.0, rel=1e-15)
    assert series.Deriv()(0.5) == 0.0
    assert series.Integral()(0.5) == 0.0
