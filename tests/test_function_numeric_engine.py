"""The quadrature and derivative helpers of ``function.numeric``, on the shapes no test took.

Three shapes here were untested, each a shape rather than a bug: an integral whose ends run to
infinity - the range is folded onto ``(0, 1]`` by ``x = (1 - t)/t``, so the two-sided case evaluates
the function twice a point and a one-sided one offsets from the finite end - the two ends that need
no quadrature at all (equal, and reversed), and the second and third derivatives that
``RichardsonDerivator`` builds out of the function stepped by ``h`` and ``h/2``.

The numbers are the mathematics' and are measured here: the Gaussian's integral over the line is
``sqrt(pi)`` (1.7724538509055159, and the two halves add to it to the last digit), a quadratic's
second derivative is 2, and a cube's third is 6. ``ROOT::Math::RichardsonDerivator`` is the same
combination of differences, but ``TF1::Integral`` takes no infinite limit in ROOT, so these live in
this kit's engine and what is asserted is the arithmetic rather than an oracle printout.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot.function.numeric import integrate, richardson2, richardson3


def bell(point: np.ndarray) -> np.ndarray:
    """``exp(-x^2)``, whose integral over the whole line is ``sqrt(pi)``."""
    return np.exp(-np.asarray(point, dtype=np.float64) ** 2)


def test_an_integral_over_the_whole_line_is_folded_onto_the_unit_interval():
    """``integrate(-inf, inf)`` of a Gaussian is ``sqrt(pi)``, 1.7724538509055159 measured, and each
    half of the line is 0.886226925452758 - so the two one-sided folds add up to the whole one."""
    root_pi = math.sqrt(math.pi)
    assert integrate(bell, -np.inf, np.inf) == pytest.approx(root_pi, rel=1e-12)
    assert integrate(bell, -np.inf, np.inf) == pytest.approx(1.7724538509055159, rel=1e-12)
    assert integrate(bell, -np.inf, 0.0) == pytest.approx(0.886226925452758, rel=1e-9)
    assert integrate(bell, 0.0, np.inf) == pytest.approx(0.886226925452758, rel=1e-9)
    assert integrate(bell, -np.inf, 1.0) + integrate(bell, 1.0, np.inf) == pytest.approx(
        root_pi, rel=1e-12
    )


def test_equal_ends_integrate_to_nothing_and_reversed_ends_to_the_negative():
    """A range of no width is no integral, and swapping the ends turns the sign - the two answers
    ``TF1::Integral`` gives without evaluating the function at all."""
    assert integrate(bell, 1.0, 1.0) == 0.0
    assert integrate(bell, 1.0, 0.0) == pytest.approx(-0.7468241328124271, rel=1e-12)
    assert integrate(bell, 1.0, 0.0) == -integrate(bell, 0.0, 1.0)


def test_the_second_derivative_is_richardson_s_two_differences():
    """``RichardsonDerivator::Derivative2`` combines the second differences of steps ``h`` and
    ``h/2``: for ``(1 + s)^2`` at ``h = 1e-3`` it answers 2.0000000005016005, which is 2 to nine
    digits - the term the combination could not cancel - and for ``(2 + s)^5`` it answers
    160.00000010999807 where the derivative is 20 * 2^3."""
    assert richardson2(lambda step: (1.0 + step) ** 2, 1e-3) == pytest.approx(2.0, rel=1e-9)
    assert richardson2(lambda step: (1.0 + step) ** 2, 1e-3) == pytest.approx(
        2.0000000005016005, rel=1e-9
    )
    fifth = richardson2(lambda step: np.asarray((2.0 + step) ** 5), 1e-3)
    assert fifth == pytest.approx(160.0, rel=1e-8)
    assert fifth == pytest.approx(160.00000010999807, rel=1e-8)


def test_the_third_derivative_is_richardson_s_three_differences():
    """``Derivative3`` steps the function four times and combines as the first derivative does: a
    cube's third derivative is 6 at one (6.000000004668936 measured) and the fourth power's is 48
    at two (48.000000035131045 measured)."""
    assert richardson3(lambda step: (1.0 + step) ** 3, 1e-2) == pytest.approx(6.0, rel=1e-8)
    assert richardson3(lambda step: (1.0 + step) ** 3, 1e-2) == pytest.approx(
        6.000000004668936, rel=1e-8
    )
    quartic = richardson3(lambda step: (2.0 + step) ** 4, 1e-2)
    assert quartic == pytest.approx(48.0, rel=1e-7)
    assert quartic == pytest.approx(48.000000035131045, rel=1e-7)


def test_a_column_of_steps_answers_a_column_of_derivatives():
    """The differences are element-wise, so a function asked for several steps at once - as
    ``GradientPar`` asks for several parameters' - answers every one of them: 2.0000000005016005
    at a step of 1e-3 and 1.9999999994838962 at 2e-3, the second crossing the true value from the
    other side because its leftover term has the other sign."""
    steps = np.array([1e-3, 2e-3])
    found = np.asarray(richardson2(lambda step: (1.0 + step) ** 2, steps))
    assert found.tolist() == pytest.approx([2.0000000005016005, 1.9999999994838962], rel=1e-15)
    assert found.tolist() == pytest.approx([2.0, 2.0], rel=1e-9)
