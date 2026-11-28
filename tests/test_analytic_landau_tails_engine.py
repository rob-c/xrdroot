"""``TMath``'s Landau distribution past its tables, and the closed forms two shapes integrate with.

``landau_cdf`` is CERNLIB's ``DISLAN`` written region by region: a ratio in ``v`` between -1 and 12,
a ratio in ``1/v`` from 12 to 300, and past 300 an asymptotic series in ``1/(v - v log v/(v + 1))``.
Only the first two regions were tested, so the third and the line after the loop were the module's
last unexplained statements. The oracle at 6.40.04, printed with ``%.17g``: ``landau_cdf(300)`` is
0.99660724277920099, at 1000 it is 0.99899348195960969 and at 1e4 0.99989991205860451.

A nan goes in and comes out, and that is the only state that reaches the line after the loop: every
finite ``v`` is below one of the table's ends, so the last line is a nan carrier, not a region.

``erfc`` is Cephes's and switches at ``|a| = 1``: inside one it is ``1 - erf``, past it a rational
times ``exp(-a^2)``. Only the rational half was tested; ``erfc(0.5)`` is 0.47950012218695348 and
``erfc(1.5)``, on the other side of the switch, is 0.033894853524689274.

The four closed forms are what ``TF1::Integral`` uses instead of summing. An exponential's is exact
at either slope, and a slope of zero is the special case with no test: ``exp(p0) * (b - a)``, with
the slope ``exp(p0 + p1 a) expm1(p1 (b - a)) / p1``. A shape with no width has no closed form and
``TF1::Integral`` then sums numerically - which is what ROOT does too, and why a zero-width Landau
integrates to 0 while a zero-width Gaussian is a nan.

Numbers: ``expo(2, 0)`` over [0, 1] is 7.3890560989306504, ``expo(2, 0.5)`` is 9.5868757235456474,
and a landau of width 1 has the closed form 0.17633837595136756.
"""

from __future__ import annotations

import math

import pytest

from xrdroot.function import Function, analytic


@pytest.mark.parametrize(
    ("at", "root"),
    [(300.0, 0.99660724277920099), (1000.0, 0.99899348195960969), (1e4, 0.99989991205860451)],
)
def test_the_landau_distribution_function_past_three_hundred_is_the_asymptotic_series(
    at: float, root: float
) -> None:
    """The far tail, where the table gives way to a series that approaches one from below."""
    assert analytic.landau_cdf(at) == pytest.approx(root, rel=1e-14)
    assert analytic.landau_cdf(at) < 1.0


def test_a_nan_into_the_landau_distribution_function_comes_out_a_nan() -> None:
    """No comparison in ``DISLAN`` is true of a nan, so the last line is what carries it."""
    assert math.isnan(analytic.landau_cdf(math.nan))


def test_the_landau_distribution_function_rises_across_its_three_regions() -> None:
    """A value from each region, in order: the regions are a partition and must join quietly."""
    values = [analytic.landau_cdf(v) for v in (-3.0, 2.0, 20.0, 299.0, 300.0, 1000.0)]
    assert values == sorted(values)
    assert values[4] > values[3], "the series at 300 must not step below the table's last point"


def test_erfc_below_one_is_one_minus_erf() -> None:
    """``erfc(0.5)`` is the oracle's 0.47950012218695348, and ``erf + erfc`` is one on that side."""
    assert analytic.erfc(0.5) == pytest.approx(0.47950012218695348, rel=1e-16)
    assert analytic.erfc(0.5) + analytic.erf(0.5) == 1.0


def test_erfc_above_one_is_the_cephes_rational() -> None:
    """The other side of the switch at 1: ``erfc(1.5)`` is the oracle's 0.033894853524689274."""
    assert analytic.erfc(1.5) == pytest.approx(0.033894853524689274, rel=1e-16)


def test_a_flat_exponential_integrates_to_its_height_times_the_width() -> None:
    """``expo`` with a slope of zero is the special case: 7.3890560989306504 over [0, 1]."""
    shape = Function("ex", "expo")
    shape.set_parameters(2.0, 0.0)
    assert shape.integral(0.0, 1.0) == pytest.approx(7.3890560989306504, rel=1e-15)
    closed = analytic.integral(analytic.EXPONENTIAL, (2.0, 0.0), 0.0, 1.0, False)
    assert closed == pytest.approx(7.3890560989306504, rel=1e-16)


def test_a_sloped_exponential_integrates_through_expm1() -> None:
    """With a slope it is ``exp(p0 + p1 a) expm1(p1 (b - a)) / p1``, 9.5868757235456474.

    The oracle prints 9.5868757235456474 for ``expo(2, 0.5)`` over [0, 1].
    """
    shape = Function("ex", "expo")
    shape.set_parameters(2.0, 0.5)
    assert shape.integral(0.0, 1.0) == pytest.approx(9.5868757235456474, rel=1e-15)
    closed = analytic.integral(analytic.EXPONENTIAL, (2.0, 0.5), 0.0, 1.0, False)
    assert closed == pytest.approx(9.5868757235456474, rel=1e-16)


def test_a_gaussian_of_no_width_has_no_closed_form_and_a_nan_integral() -> None:
    """ROOT answers nan for a Gaussian of zero sigma by both routes; the closed form says so."""
    shape = Function("ga", "gaus")
    shape.set_parameters(1.0, 0.5, 0.0)
    assert math.isnan(analytic.integral(analytic.GAUSSIAN, (1.0, 0.5, 0.0), 0.0, 1.0, False))
    assert math.isnan(shape.integral(0.0, 1.0))


def test_a_landau_of_a_real_width_integrates_in_closed_form() -> None:
    """With a width the closed form is two ``DISLAN`` values' difference, 0.17633837595136756."""
    found = analytic.integral(analytic.LANDAU, (1.0, 0.5, 1.0), 0.0, 1.0, False)
    assert found == pytest.approx(0.17633837595136756, rel=1e-15)
    difference = analytic.landau_cdf(1.0, 1.0, 0.5) - analytic.landau_cdf(0.0, 1.0, 0.5)
    assert found == pytest.approx(difference)


def test_a_landau_of_no_width_answers_zero_after_the_closed_form_refuses_it() -> None:
    """The closed form is a nan for ``sigma = 0``, and ``TF1::Integral`` then sums numerically - 0.

    ROOT answers 0 here too, by the same two steps: its ``AnalyticalIntegral`` has no width to
    divide by, and its numeric integral of a Landau with no width is 0. Both steps are pinned so a
    change to either one is visible.
    """
    assert math.isnan(analytic.integral(analytic.LANDAU, (1.0, 0.5, 0.0), 0.0, 1.0, False))
    shape = Function("la", "landau")
    shape.set_parameters(1.0, 0.5, 0.0)
    assert shape.integral(0.0, 1.0) == 0.0


@pytest.mark.parametrize(
    ("degrees", "at_zero"),
    [(0.5, math.inf), (1.0, math.inf), (2.0, 0.5), (4.0, 0.0)],
)
def test_a_chi_square_density_at_its_start_follows_its_degrees_of_freedom(
    degrees: float, at_zero: float
) -> None:
    """ROOT's own formula, not the gamma density's: infinite below two, a half at two, 0 above."""
    from xrdroot.function import rootmath

    assert rootmath.chisquared_pdf(0.0, degrees) == at_zero


def test_a_chi_square_density_below_its_start_is_zero() -> None:
    """Nothing is below ``x0``, and the guard answers 0 rather than a negative."""
    from xrdroot.function import rootmath

    assert rootmath.chisquared_pdf(-1.0, 4.0) == 0.0
