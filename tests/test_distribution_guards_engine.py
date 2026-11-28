"""The guards of ``function/distributions``: what each family answers at the edge of its support.

Every density in that module opens with a test for a point outside its support - a gamma below its
start, an F or a beta below zero, a Poisson mass at a negative integer - and every quantile opens
with the probability at an end. Those arms were the module's last fourteen statements, and the 6.40
oracle settles what each answers: a density outside its support is **0**, a quantile at probability
0 or 1 is the end of the support (``chisquared_quantile(0, 4)`` is 0, ``tdistribution_quantile(0,
3)`` is -inf, and at exactly a half it is 0), and a beta's density *at* an end is 0, ``a``/``b`` or
infinity depending on which shape is above, equal to or below one.

**Three of the corners disagree, and the disagreement is ROOT's own numerical artefact.** An F
density at zero with two numerator degrees of freedom, and a binomial mass at p = 0 and p = 1, are
the limit of a ``0 * log 0``; ROOT answers ``nan`` there where the limit is 1. The test asserts this
engine's value and quotes ROOT's, and ``TODO.md`` carries the row - matching ROOT would mean
shipping a nan for a probability that is one.
"""

from __future__ import annotations

import math

import pytest

from xrdroot.function.distributions import (
    beta_pdf,
    binomial_cdf,
    binomial_pdf,
    chi2_quantile,
    f_pdf,
    f_quantile,
    gamma_pdf,
    poisson_pdf,
    student_quantile,
)

#: The oracle prints with ``%.17g``; off ROOT's own machine glibc and Apple's libm round
#: ``lgamma``/``erf`` in the last bits, so a value that is not a quotient of exacts is compared by
#: this tolerance.
REL = 1e-12


def test_a_gamma_below_its_start_has_no_density_at_all():
    """``TMath::GammaDist`` prints ``illegal parameter values`` and answers 0 below the start; at
    the start itself the density is ``1/theta`` for a shape of one and 0 for any other."""
    assert gamma_pdf(0.5, 2.0, 1.0, 1.0) == 0.0
    assert gamma_pdf(0.0, 1.0, 1.0) == 1.0
    assert gamma_pdf(0.0, 2.0, 1.0) == 0.0
    assert gamma_pdf(2.0, 2.0, 1.0) == pytest.approx(0.2706705664732254, rel=REL)


def test_a_quantile_at_no_probability_is_the_end_of_its_support():
    """``ROOT::Math::chisquared_quantile(0, 4)`` is 0, ``tdistribution_quantile(0, 3)`` is -inf and
    at a half it is exactly 0 - and the F quantile at 0 is 0 too, since all three live on
    ``[0, inf)``."""
    assert chi2_quantile(0.0, 4.0) == 0.0
    assert chi2_quantile(-1.0, 4.0) == 0.0
    assert student_quantile(0.0, 3.0) == -math.inf
    assert student_quantile(1.0, 3.0) == math.inf
    assert student_quantile(0.5, 3.0) == 0.0
    assert f_quantile(0.0, 4.0, 6.0) == 0.0


def test_an_f_density_at_zero_is_zero_one_or_infinite_by_its_numerator_degrees():
    """The oracle answers 0 for four degrees, **inf** for one and - this is the divergence - ``nan``
    for two, where the limit is 1: ``F(2, m)`` reaches a finite height at the origin. This engine
    answers the limit, and the divergence is queued rather than copied."""
    assert f_pdf(-1.0, 4.0, 6.0) == 0.0
    assert f_pdf(0.0, 4.0, 6.0) == 0.0
    assert f_pdf(0.0, 1.0, 6.0) == math.inf
    assert f_pdf(0.0, 2.0, 6.0) == 1.0  # ROOT prints nan here, a 0 * log 0
    assert f_pdf(1.0, 4.0, 6.0) == pytest.approx(0.41471999999999964, rel=REL)


def test_a_beta_s_density_at_an_end_follows_the_shape_that_is_there():
    """``ROOT::Math::beta_pdf`` prints 3 at both ends for ``Beta(1, 3)`` and ``Beta(3, 1)`` - a
    shape of one leaves the other - 0 where the shape above one is at that end, and ``inf`` where
    it is below one. Outside ``[0, 1]`` there is no density at all."""
    assert beta_pdf(-0.5, 2.0, 3.0) == 0.0
    assert beta_pdf(1.5, 2.0, 3.0) == 0.0
    assert beta_pdf(0.0, 2.0, 3.0) == 0.0
    assert beta_pdf(1.0, 2.0, 3.0) == 0.0
    assert beta_pdf(0.0, 1.0, 3.0) == 3.0
    assert beta_pdf(1.0, 3.0, 1.0) == 3.0
    assert beta_pdf(0.0, 0.5, 3.0) == math.inf
    assert beta_pdf(0.25, 2.0, 3.0) == pytest.approx(1.6875000000000002, rel=REL)


def test_a_poisson_mass_at_a_negative_integer_is_nothing():
    """``TMath::Poisson(-1, 2.5)`` is 0, and the mass at zero is ``exp(-mu)`` - 0.0820849986238988.
    ``ROOT::Math::poisson_pdf``, the *continuous* extension, answers 1.87e-10 at -1: an artefact of
    extrapolating a discrete mass, which this engine does not reproduce."""
    assert poisson_pdf(-1.0, 2.5) == 0.0
    assert poisson_pdf(-2.0, 2.5) == 0.0
    assert poisson_pdf(0.0, 2.5) == pytest.approx(0.0820849986238988, rel=REL)


def test_a_binomial_mass_outside_its_range_is_nothing():
    """A mass at a count below zero or above the trials is no mass: the oracle prints 0 for both."""
    assert binomial_pdf(-1.0, 0.5, 10.0) == 0.0
    assert binomial_pdf(11.0, 0.5, 10.0) == 0.0
    assert binomial_pdf(3.0, 0.5, 10.0) == pytest.approx(0.11718750000000014, rel=REL)


def test_a_certain_binomial_mass_is_one_and_root_answers_nan():
    """With the chance at 0 or 1 a binomial is certain about its count, so its mass there is 1 - the
    same ``0 * log 0`` limit as the F density. ROOT prints ``nan`` for both; this engine answers 1
    and the divergence is queued rather than copied."""
    assert binomial_pdf(0.0, 0.0, 10.0) == 1.0  # ROOT prints nan
    assert binomial_pdf(10.0, 1.0, 10.0) == 1.0  # ROOT prints nan
    assert binomial_pdf(3.0, 1.0, 10.0) == 0.0


def test_a_binomial_distribution_function_is_certain_past_its_last_trial():
    """Every count up to the trials is covered by the last trial, so the distribution function is 1
    there and beyond - and 0 below zero, where no count of the trials can fall."""
    assert binomial_cdf(10.0, 0.5, 10.0) == 1.0
    assert binomial_cdf(12.0, 0.5, 10.0) == 1.0
    assert binomial_cdf(-1.0, 0.5, 10.0) == 0.0
