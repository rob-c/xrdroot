"""``TMath``'s own densities in ``xrdroot.function.densities``, as a formula calls them.

Each function there is one of ``TMath``'s densities taken element by element, because a ``TF1`` is
evaluated over every point at once. The five that were untested are the ones whose argument order is
``TMath``'s rather than the engine's: ``GammaDist(x, gamma, mu, beta)`` is the gamma of shape
``gamma`` and scale ``beta`` from ``mu``, and ``LogNormal(x, sigma, theta, m)`` is the log-normal
of ``log(x - theta)`` centred on ``log m``.

The oracle's numbers below are for the same arguments, printed with ``%.17g``: 0.2706705664732254,
0.15261382604754581, 0.18393972058572117, 0.81606027941427883 and 0.25471964643671763. The Laplace
pair is also an invariant - its distribution function at ``x`` and at ``2 alpha - x`` add to one -
which no single table row would show.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot import Function
from xrdroot.function.densities import (
    breit_wigner_relativistic,
    gamma_dist,
    laplace_dist,
    laplace_dist_i,
    log_normal,
)

#: The oracle prints with ``%.17g``; a value that goes through ``lgamma``/``erf`` rounds differently
#: in the last bits between its libm and this machine's, so those are compared by this tolerance.
REL = 1e-12


def value(text: str, x: float) -> float:
    """The formula ``text`` evaluated at one point, as ``TF1::Eval`` gives it."""
    return float(Function("f", text, range=(0.0, 10.0))(x))


def test_a_gamma_density_is_root_s_numbers_in_root_s_argument_order():
    """``TMath::GammaDist(2, 2, 0, 1)`` is ``2 e^-2`` = 0.2706705664732254, which the engine's
    ``gamma_pdf(x, alpha, theta, x0)`` reaches only if the formula's second and third arguments are
    read as the shape and the start rather than as the shape and the scale."""
    assert gamma_dist(2.0, 2.0, 0.0, 1.0) == pytest.approx(0.2706705664732254, rel=REL)
    assert value("TMath::GammaDist(x,2,0,1)", 2.0) == pytest.approx(0.2706705664732254, rel=REL)
    # the start moves the whole density: from 1.0 the point 2.0 is one unit out, as 1.0 was
    assert gamma_dist(2.0, 2.0, 1.0, 1.0) == pytest.approx(0.36787944117144233, rel=REL)


def test_a_log_normal_density_is_centred_on_the_log_of_the_median():
    """``TMath::LogNormal(x, sigma, theta, m)`` is the density of ``log(x - theta)`` about
    ``log m``: at x = 2 with sigma 0.5 and m 1 the oracle answers 0.15261382604754581, and at the
    median itself the density is ``1/(m sigma sqrt(2 pi))``."""
    assert log_normal(2.0, 0.5, 0.0, 1.0) == pytest.approx(0.15261382604754581, rel=REL)
    assert value("TMath::LogNormal(x,0.5,0,1)", 2.0) == pytest.approx(0.15261382604754581, rel=REL)
    at_median = 1.0 / (0.5 * math.sqrt(2.0 * math.pi))
    assert log_normal(1.0, 0.5, 0.0, 1.0) == pytest.approx(at_median, rel=REL)


def test_the_laplace_density_and_its_integral_are_the_oracle_s():
    """``TMath::LaplaceDist(1, 0, 1)`` is ``exp(-1)/2`` = 0.18393972058572117 and its integral at 1
    is 0.81606027941427883 - the two halves of one exponential, so the function at 1 and at -1 add
    to one."""
    assert laplace_dist(1.0, 0.0, 1.0) == pytest.approx(0.18393972058572117, rel=REL)
    assert value("TMath::LaplaceDist(x,0,1)", 1.0) == pytest.approx(0.18393972058572117, rel=REL)
    assert laplace_dist_i(1.0, 0.0, 1.0) == pytest.approx(0.81606027941427883, rel=REL)
    assert value("TMath::LaplaceDistI(x,0,1)", 1.0) == pytest.approx(0.81606027941427883, rel=REL)
    assert laplace_dist_i(-1.0, 0.0, 1.0) == pytest.approx(0.18393972058572117, rel=REL)
    low, high = laplace_dist_i(-1.0, 0.0, 1.0), laplace_dist_i(1.0, 0.0, 1.0)
    assert low + high == pytest.approx(1.0, rel=REL)


def test_a_relativistic_breit_wigner_peaks_at_its_median_and_is_not_symmetric():
    """``TMath::BreitWignerRelativistic(91.2, 91.2, 2.5)`` is 0.25471964643671763 at the resonance.
    A step **below** it is 0.052078167716701658 and one **above** 0.049843381873585918 - not the
    same value, because the form is a function of ``x^2 - m^2`` and stepping down leaves a smaller
    numerator for TMath to divide by."""
    peak = breit_wigner_relativistic(91.2, 91.2, 2.5)
    assert peak == pytest.approx(0.25471964643671763, rel=REL)
    assert value("TMath::BreitWignerRelativistic(x,91.2,2.5)", 91.2) == pytest.approx(peak, rel=REL)
    below = breit_wigner_relativistic(91.2 - 2.5, 91.2, 2.5)
    above = breit_wigner_relativistic(91.2 + 2.5, 91.2, 2.5)
    assert below == pytest.approx(0.052078167716701658, rel=REL)
    assert above == pytest.approx(0.049843381873585918, rel=REL)
    assert below > above


def test_a_density_is_taken_element_by_element_over_a_column():
    """A formula is evaluated over arrays as one expression, so each of these answers the same value
    at each point as the engine's own function does."""
    points = np.array([0.0, 1.0, 2.0])
    taken = np.asarray(Function("f", "TMath::LaplaceDist(x,0,1)", range=(-10.0, 10.0))(points))
    assert taken.tolist() == pytest.approx(
        [0.5, 0.18393972058572117, 0.067667641618306351], rel=REL
    )
    assert [laplace_dist(point, 0.0, 1.0) for point in points] == pytest.approx(
        taken.tolist(), rel=REL
    )
