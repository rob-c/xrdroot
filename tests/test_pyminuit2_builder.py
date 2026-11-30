"""Minuit2's builder primitives, each checked against the formula it comes from."""

import pytest

from pyminuit2 import builder


def test_the_seed_metric_is_two_up_times_the_step_squared():
    """MnSeedGenerator starts in the coordinates the caller gave steps in."""
    metric = builder.seed_metric([0.1, 0.2], up=1.0)
    assert [[round(each, 12) for each in row] for row in metric] == [[0.02, 0.0], [0.0, 0.08]]
    assert builder.seed_metric([0.5], up=4.0)[0][0] == pytest.approx(2.0)


def test_a_step_of_zero_scales_to_one_rather_than_to_nothing():
    assert builder.seed_metric([0.0])[0][0] == 2.0


def test_the_line_search_finds_the_foot_of_a_known_parabola():
    """``f(x) = -2x + 4x**2`` has its foot at 0.25, and ``f(0.5) = 0`` is the point ahead."""
    assert builder.parabola(0.0, -2.0, 0.5, 0.0) == pytest.approx(0.25)


def test_a_line_that_does_not_turn_upward_has_no_foot():
    assert builder.parabola(0.0, -2.0, 0.5, -2.5) is None


def test_an_update_on_the_right_curvature_leaves_the_metric_alone():
    """For ``f = x**2`` the inverse Hessian is a half and the gradient changes by twice the step,
    so the Davidon formula is a fixed point there: it neither grows nor shrinks the step."""
    assert builder.davidon([[0.5]], [1.0], [2.0])[0][0] == pytest.approx(0.5)


def test_a_wrong_curvature_is_brought_to_the_surfaces_own_one():
    """Starting a half above it, the same step lands on the half: the formula corrects it."""
    assert builder.davidon([[1.0]], [1.0], [2.0])[0][0] == pytest.approx(0.5)


def test_a_step_that_is_not_positively_curved_teaches_nothing():
    metric = [[1.0, 0.0], [0.0, 1.0]]
    assert builder.davidon(metric, [1.0, 0.0], [-2.0, 0.0]) == metric


def test_a_negative_direction_is_lifted_back_to_positive_definite():
    """Minuit2's MnPosDef does the same rather than stepping uphill."""
    made = builder.nearest_positive_definite([[-1.0, 0.0], [0.0, 2.0]])
    assert made[0][0] > 0.0 and made[1][1] == pytest.approx(2.0)


def test_a_healthy_metric_is_left_exactly_as_it_was():
    """A diagonal entry already above its row's off-diagonal weight needs no repair."""
    assert builder.nearest_positive_definite([[2.0, 1.0], [1.0, 2.0]]) == [[2.0, 1.0], [1.0, 2.0]]
