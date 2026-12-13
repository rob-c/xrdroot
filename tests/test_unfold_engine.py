"""The unfolding engine, :mod:`xrdroot.unfold`: what it does where the problem is degenerate.

What it answers for a problem that is not is held to ROOT's in ``test_pyroot_unfold.py``.
"""

from __future__ import annotations

import math
import re
from types import SimpleNamespace

import numpy as np
import pytest

from xrdroot.unfold import (
    Axis,
    Background,
    Iteration,
    Measurement,
    Response,
    Scheme,
    SvdProblem,
    invert,
    scan_lcurve,
    scan_sure,
)
from xrdroot.unfold.inversion import _cholesky_inverse
from xrdroot.unfold.scan import _curvature, _extremum, _longest_chord, _roots, _vertex
from xrdroot.unfold.svd import _upper_factor


class Stop(Exception):
    """What a fatal message ends in: ROOT aborts."""


class Said(list):
    """A report that keeps what it is told, and ends at what is fatal."""

    def __call__(self, level, method, text):
        self.append((level, text))
        if level == "Fatal":
            raise Stop(text)


def response(truths=2, measured=4, under=0.0):
    """A response of ``truths`` bins into ``measured``, each into its own two and a little over."""
    counts = np.zeros((measured + 2, truths + 2))
    for at in range(truths):
        counts[1 + 2 * at : 3 + 2 * at, 1 + at] = 8.0
        counts[1:-1, 1 + at] += 1.0
    counts[1, 0] = under
    return counts


class Fake:
    """Something to scan whose L curve is whatever ``curve`` makes of the logarithm."""

    def __init__(self, curve, freedom=3, chi2=1.0):
        self.curve, self.left, self.square, self.log = curve, freedom, chi2, -math.inf

    def unfold(self, tau):
        self.log = math.log10(tau) if tau > 0 else -math.inf

    def lcurve(self):
        return self.curve(self.log)

    def chi2(self):
        return self.square

    def freedom(self):
        return self.left

    def parameters(self):
        return 2.0


def test_a_matrix_with_no_positive_direction_has_no_inverse_and_says_why():
    said = Said()
    found = invert(np.array([[-2.0, 0.5], [0.5, -2.0]]), report=said)
    assert found.rank == 0 and not found.matrix.any()
    assert ("Error", "Largest Eigenvalue is negative -1.500000") in said


def test_a_matrix_with_one_negative_direction_is_inverted_on_the_other():
    said = Said()
    found = invert(np.array([[1.0, 2.0], [2.0, 1.0]]), report=said)
    assert found.rank == 1
    assert found.matrix == pytest.approx(np.full((2, 2), 1 / 6))
    assert said[-1][1].startswith("Some Eigenvalues are negative (EV1/EV0=-0.333333")


def test_a_matrix_whose_pivots_vanish_is_inverted_on_what_is_left():
    """Two rows that are the same leave a pivot of rounding alone, or none."""
    for small in (0.0, 1e-18):
        matrix = np.ones((3, 3)) + np.diag([0.0, small, 1.0])
        found = invert(matrix)
        assert found.rank == 2
        assert matrix @ found.matrix @ matrix == pytest.approx(matrix)


def test_a_response_says_how_many_flow_bins_it_has():
    said = Said()
    Response(response(under=3.0), response(under=3.0), said)
    assert said[-1] == ("Info", "4 input bins and 3 output bins (includes 1 underflow bin)")
    assert said[0][1] == "underflow and overflow bin do not depend on the input data"


def test_a_response_without_errors_adds_none_to_the_truth():
    made = Response(response(), np.zeros((6, 4)))
    assert made.errors is None
    work = Measurement(made, keep_area=False)
    work.set_data(np.array([9.0, 10.0, 8.0, 11.0]), np.array([9.0, 10.0, 8.0, 11.0]), 0.0)
    with pytest.raises(ValueError, match="give the data with SetInput and call DoUnfold"):
        _ = work.result
    found = work.unfold(0.1)
    assert work.result is found
    assert work.errors.statistical is None
    assert work.errors.truth() == pytest.approx(found.covariance)
    assert work.errors.folded() == pytest.approx(np.diag([9.0, 10.0, 8.0, 11.0]))
    assert found.by_tau_squared.shape == (2,)
    work.set_constraint(False)
    assert work.solution is found  # nothing changed
    work.set_constraint(True)
    assert work.solution is None


def test_as_many_truth_bins_as_data_is_an_ill_posed_problem():
    said = Said()
    counts = np.zeros((4, 4))
    counts[1:3, 1:3] = [[8.0, 1.0], [1.0, 8.0]]
    work = Measurement(Response(counts, counts), False, said)
    work.set_data(np.array([9.0, 10.0]), np.array([9.0, 10.0]), 0.0)
    work.unfold(0.0)
    assert work.freedom == 0
    assert said[-1][1] == "number of parameters 2 = input rank 2. Problem is ill posed"
    work.set_correlated_data(np.array([9.0, 10.0]), np.full((2, 2), 9.0), 0.0)
    work.unfold(0.0)
    assert any(text.endswith("Problem can not be solved") for _, text in said)


def test_an_inverse_covariance_that_was_given_is_not_corrected_for_a_background():
    said = Said()
    work = Measurement(Response(response(), response()), True, said)
    errors = np.diag([9.0, 10.0, 8.0, 11.0])
    work.add_background("b", Background(np.ones(4), np.ones(4), np.zeros(4)))
    work.set_correlated_data(np.array([9.0, 10.0, 8.0, 11.0]), errors, 0.0, np.linalg.inv(errors))
    assert any("not corrected for background" in text for _, text in said)


def test_a_covariance_between_a_bin_and_one_without_an_error_is_complained_of():
    said = Said()
    work = Measurement(Response(response(), response()), True, said)
    errors = np.diag([9.0, 0.0, 8.0, 11.0])
    errors[0, 1] = errors[1, 0] = 2.0
    work.set_correlated_data(np.array([9.0, 10.0, 8.0, 11.0]), errors, 0.0, None)
    assert ("Error", "input covariance has elements C(X,Y)!=nullptr where V(X)==0") in said


def test_a_condition_takes_a_negative_bin_number_for_no_bin():
    conditions = Measurement(Response(response(), response())).conditions
    assert conditions.add([(-1, 5.0), (2, 3.0)])
    assert conditions.matrix.tolist() == [[0.0, 3.0]]


def test_the_iteration_goes_on_from_the_last_step_and_back_to_the_start():
    made = Iteration(np.array([[0.8, 0.1], [0.1, 0.8]]), np.array([10.0, 10.0]))
    made.data = np.array([9.0, 12.0])
    made.run_to(3)
    last = made.truth.copy()
    made.run_to(0)
    made.run_to(3)
    assert made.truth == pytest.approx(last)


# - scans


@pytest.mark.parametrize(
    ("limits", "low", "high", "what"),
    [
        ((math.inf, 0.0), 0.0, 0.0, "too few input bins?) X=inf"),
        ((0.0, math.nan), 0.0, 0.0, "missing regularisation?) Y=nan"),
        ((0.0, math.nan), 1e-3, 1e-1, "missing regularisation?) X=0.000000 Y=nan"),
    ],
)
def test_a_scan_ends_where_the_curve_is_not_finite(limits, low, high, what):
    said = Said()
    with pytest.raises(Stop, match=re.escape(what)):
        scan_lcurve(Fake(lambda log: limits, freedom=0), 4, low, high, said)
    warned = ("Error", "too few input bins, NDF<=nullptr 0") in said
    assert warned == (low == 0.0)


@pytest.mark.parametrize(
    ("limits", "what"), [((math.inf, 0.0), "too few input"), ((0.0, math.nan), "missing reg")]
)
def test_a_risk_scan_ends_where_the_curve_is_not_finite(limits, what):
    said = Said()
    with pytest.raises(Stop, match=what):
        scan_sure(Fake(lambda log: limits, freedom=0), 3, 0.0, 0.0, 1.0, said)
    assert ("Error", "too few input bins, NDF<=nullptr 0") in said


def test_a_risk_scan_of_nothing_regularised_has_no_best_point():
    found = scan_sure(Fake(lambda log: (0.0, 0.0)), 1, 0.0, 0.0, 1.0, Said())
    assert found.best == -1 and not found.risks


def test_a_scan_goes_on_down_while_the_chi_squared_falls_with_the_regularisation():
    """Rounding does that: the first point is then less than the limit it should approach."""
    found = scan_lcurve(Fake(lambda log: (max(log, -9.0), -max(log, -9.0) ** 2)), 12, 0.0, 0.0,
                        Said())  # fmt: skip
    assert len(found.scan) == 12
    low = scan_lcurve(Fake(lambda log: (-5.0 if log > -30 else 0.0, 0.1 * max(log, -9.0))), 8,
                      0.0, 0.0, Said())  # fmt: skip
    assert len(low.scan) == 8


def test_a_scan_goes_down_for_no_more_than_half_its_points():
    """A chi-squared that never stops falling must not use up the scan on one end of it."""
    found = scan_lcurve(Fake(lambda log: (log - 9.0 if log > -30 else 0.0, 0.1 * max(log, -9.0))),
                        12, 0.0, 0.0, Said())  # fmt: skip
    tried = [log for log in found.scan.points if log > -math.inf]
    assert tried[:5] == sorted(tried[:5], reverse=True) and tried[5] > tried[4]


def test_a_scan_of_one_point_in_a_range_is_its_lower_end():
    found = scan_lcurve(Fake(lambda log: (log, -log)), 1, 1e-3, 1e-1, Said())
    assert found.best == 0 and found.scan.logs == [-3.0] and found.curvature is None


def test_a_cubic_without_a_turning_point_has_none():
    assert _roots(1.0, 0.0, 0.0) == []  # a parabola's table, whose cubic term is nothing
    assert _roots(1.0, 0.0, 1.0) == []  # one that rises all along
    assert _roots(0.0, 0.0, 1.0) == [0.0, 0.0]
    assert sorted(_roots(-3.0, 0.0, 1.0)) == pytest.approx([-1.0, 1.0])


def test_the_top_of_a_spline_may_lie_between_its_points():
    xs = np.linspace(-1.0, 1.0, 8)
    where, _ = _extremum(list(xs), [-(x * x) - 0.1 * x**3 for x in xs], 1.0)
    assert where == pytest.approx(0.0, abs=1e-12)


def test_the_longest_chord_may_be_the_first():
    points = {-3.0: (0.0, 0.0), -2.0: (4.0, 3.0), -1.0: (5.0, 3.0)}
    assert _longest_chord(SimpleNamespace(logs=sorted(points), points=points)) == -2.5


def test_a_flat_risk_is_least_half_way_to_a_neighbour():
    """No parabola goes through three equal risks, and ROOT takes the weaker neighbour's half."""
    assert _vertex([0.0, 1.0, 2.0], [5.0, 5.0, 5.0], Said()) == 0.5


def test_a_circle_has_the_curvature_of_its_radius():
    logs = np.linspace(0.0, 1.0, 30)
    _, bends = _curvature(list(logs), list(2 * np.cos(logs)), list(2 * np.sin(logs)))
    assert bends[10:20] == pytest.approx([0.5] * 10, rel=1e-3)


# - schemes


def test_a_bin_that_no_node_has_is_named_by_its_number_alone():
    tree = Scheme("tree")
    tree.add_child(Scheme("leaf", ["a"], 2))
    assert tree.locate(99) is None
    assert (tree.name_of(99), tree.factor_of(99), tree.outer_status(99)) == ("#99", 0.0, (0, 0))


def test_a_place_in_a_node_of_named_bins_is_its_bin():
    leaf = Scheme("leaf", ["a", "b"], 2)
    assert leaf.ravel([1]) == leaf.first + 1


# - the inversion


def test_a_matrix_that_is_not_positive_is_not_inverted_by_its_factor():
    assert _cholesky_inverse(np.array([[1.0, 2.0], [2.0, 1.0]]), 1e-13, np.zeros(2)) is None
    assert _cholesky_inverse(np.diag([1.0, 1e-40]), 1e-13, np.zeros(2)) is None


# - the decomposition


def test_a_truth_that_sums_to_nothing_is_left_as_it_is():
    problem = SvdProblem(np.eye(3), np.ones(3), 2, normalise=True)
    found = problem.solve(np.zeros(3), np.eye(3))
    assert not found.truth.any()
    assert np.isfinite(found.covariance).all()


def test_a_variance_that_is_used_up_leaves_its_row_of_the_factor_empty():
    factor = _upper_factor(np.ones((2, 2)))
    assert factor.tolist() == [[1.0, 1.0], [0.0, 0.0]]


def test_an_axis_of_even_bins_has_the_edges_root_adds_up():
    axis = Axis.even("x", 3, 0.0, 0.3, False, True)
    assert axis.edges == tuple(0.0 + at * (0.3 / 3) for at in range(4))


@pytest.mark.parametrize("nudge", [-1, 0, 1])
def test_a_singular_matrix_is_singular_whichever_side_of_zero_its_last_pivot_falls(nudge):
    """Its last pivot is nothing but rounding: above zero on one processor, below on another."""
    rows = np.array([[2.0, 1.0, 3.0], [1.0, 2.0, 3.0], [3.0, 3.0, 6.0]])
    matrix, said = rows.copy(), []
    matrix[2, 2] += nudge * np.spacing(6.0)
    found = invert(matrix, report=lambda _, __, text: said.append(text))
    assert found.rank == 2 and len(said) == 1
    assert (rows @ found.matrix) @ rows == pytest.approx(rows, abs=1e-12)
