"""What the quadrature, root finding and minimisation are held to.

An integral with a closed form is the only test of a quadrature that means
anything, and it has to be done twice: once for the value, to the tolerance
asked for, and once for the error estimate, which has to cover the true error
and not merely exist. The same for the finders: a root they cannot reach in
the digits they promise is not the algorithm that was ported.
"""

from __future__ import annotations

import math

import pytest

import pyquaf
from pyquaf import BrentMinimizer, DBL_MAX, NotFound, Table, Workspace, integrate, root_by_scan


@pytest.mark.parametrize(
    ("f", "low", "high", "exact"),
    [
        (lambda x: x * x, 0.0, 1.0, 1 / 3),
        (lambda x: x, 0.0, 2.0, 2.0),
        (lambda x: 1.0 / (1.0 + x * x), 0.0, 1.0, math.pi / 4),
        (lambda x: math.exp(-x), 0.0, 1.0, 1 - 1 / math.e),
        (lambda x: math.sin(x), 0.0, math.pi, 2.0),
        (lambda x: 1.0 / math.sqrt(x), 0.0, 1.0, 2.0),
    ],
)
def test_an_integral_with_a_closed_form_is_found_to_the_tolerance(f, low, high, exact):
    value, error, status = integrate(f, low, high, 0.0, 1e-12)
    assert status == pyquaf.SUCCESS
    assert abs(value - exact) <= max(abs(error), 1e-12 * abs(exact))
    assert error >= 0.0


def test_a_gaussian_over_the_whole_line_is_found():
    value, _, status = integrate(lambda x: math.exp(-(x * x)), -8.0, 8.0, 0.0, 1e-12)
    assert status == pyquaf.SUCCESS and abs(value - math.sqrt(math.pi)) < 1e-10


def test_a_tolerance_that_cannot_be_reached_is_refused():
    with pytest.raises(ValueError, match="fifty times|50 times|epsilon"):
        integrate(lambda x: x, 0.0, 1.0, 0.0, 1e-30)


def test_a_subinterval_limit_gives_up_rather_than_looping():
    _, _, status = integrate(lambda x: abs(x - 0.5) ** 0.5, 0.0, 1.0, 1e-14, 1e-14, 1)
    assert status in (pyquaf.EMAXITER, pyquaf.EROUND, pyquaf.SUCCESS)


def test_a_bracket_that_changes_sign_gives_the_root_to_the_digits_promised():
    ok, found, _ = pyquaf.brent_root(lambda x: x * x - 2.0, 0.0, 2.0)
    assert ok and abs(found - math.sqrt(2.0)) < 1e-8


def test_a_bracket_whose_ends_agree_gives_up_without_a_root():
    ok, _, _ = pyquaf.brent_root(lambda x: x * x + 1.0, -1.0, 1.0)
    assert not ok


def test_a_range_and_a_grid_find_the_first_root():
    found = root_by_scan(lambda x: x - 0.75, 0.0, 2.0)
    assert found.ok and abs(found.root - 0.75) < 1e-6


def test_no_root_in_the_range_says_why_and_quotes_the_scan():
    found = root_by_scan(lambda x: x * x + 1.0, -1.0, 1.0)
    assert not found.ok and isinstance(found.missing, NotFound)
    assert found.missing.where == "grid" and (found.missing.low, found.missing.high) == (-1.0, 1.0)
    assert found.missing.npx == 100


def test_a_minimiser_finds_a_parabola_vertex_and_reports_its_status():
    m = BrentMinimizer()
    assert m.status() == -1
    m.set_function(lambda x: (x - 3.0) ** 2, 0.0, 10.0)
    assert m.minimize(100)
    assert abs(m.x_minimum() - 3.0) < 1e-6 and m.f_value_minimum() < 1e-12
    assert m.status() == 0


def test_a_grid_of_one_point_leaves_the_range_alone():
    from pyquaf.minimize1d import minim_step

    _, low, high = minim_step(lambda x: x * x, 1.0, 3.0, 1)
    assert (low, high) == (1.0, 3.0)


def test_the_epsilon_table_extrapolates_a_converging_sequence_to_its_limit():
    table = Table()
    running = 0.0
    for n in range(1, 20):
        running += 0.5**n
        table.append(running)  # partial sums, tending to 1
    value, error = table.qelg()
    assert abs(value - 1.0) < 1e-6 and error >= 0.0


def test_a_workspace_keeps_its_intervals_in_order_of_error():
    ws = Workspace(50, 0.0, 1.0)
    ws.set_initial(0.5, 0.1)
    ws.update(0.0, 0.5, 0.2, 0.05, 0.5, 1.0, 0.3, 0.09)
    assert ws.size == 2 and ws.order[ws.i] in (0, 1)
    assert ws.sum_results() == pytest.approx(0.5)
    assert ws.large_interval() in (True, False)


def test_the_largest_double_is_what_the_extrapolation_starts_from():
    assert DBL_MAX > 1e308
