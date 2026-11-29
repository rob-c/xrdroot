"""``TSpline3`` against the values the ROOT 6.40.04 oracle printed for the same knots.

ROOT's ``TSpline3`` is a table of cubics: the slopes at the knots come from a tridiagonal
system whose two end equations depend on the ``b1``/``b2``/``e1``/``e2`` letters, and the
cubics then follow from the values and slopes at each interval's ends. These tables are what
``printf("%.17g", spline.Eval(x))`` wrote under ROOT, option by option.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as root

XS = [0.0, 1.0, 2.0, 3.0]
YS = [0.0, 1.0, 4.0, 9.0]
UNEVEN_X = [0.0, 0.5, 2.0, 2.5, 5.0]
UNEVEN_Y = [1.0, 2.0, 0.0, 3.0, -1.0]


@pytest.mark.parametrize(
    ("x", "value", "slope"),
    [
        (-0.5, 0.25, -1.0),
        (0.0, 0.0, 0.0),
        (0.5, 0.25, 1.0),
        (1.0, 1.0, 2.0),
        (1.5, 2.25, 3.0),
        (2.5, 6.25, 5.0),
        (3.0, 9.0, 6.0),
        (3.5, 12.25, 7.0),
    ],
)
def test_a_cubic_spline_through_a_parabola_reproduces_it_and_extrapolates_it(
    x: float, value: float, slope: float
) -> None:
    """Not-a-knot at both ends recovers the parabola exactly, outside its knots too."""
    spline = root.TSpline3("s", XS, YS, 4)
    assert spline.Eval(x) == pytest.approx(value, rel=1e-15, abs=1e-15)
    assert spline.Derivative(x) == pytest.approx(slope, rel=1e-14, abs=1e-14)


@pytest.mark.parametrize(
    ("x", "value", "slope"),
    [
        (0.25, 1.8649305555555555, 1.8509920634920634),
        (1.0, 0.97460317460317469, -2.8841269841269841),
        (2.4, 2.2276317460317454, 7.3980317460317453),
        (4.0, 12.295238095238092, -1.5507936507936497),
    ],
)
def test_unevenly_spaced_knots_are_found_by_roots_binary_search(
    x: float, value: float, slope: float
) -> None:
    spline = root.TSpline3("s", UNEVEN_X, UNEVEN_Y, 5)
    assert spline.Eval(x) == pytest.approx(value, rel=1e-14)
    assert spline.Derivative(x) == pytest.approx(slope, rel=1e-14)


@pytest.mark.parametrize(
    ("option", "value_at_half", "value_at_one_and_a_half"),
    [
        ("b1", 0.33035714285714285, 2.2232142857142856),
        ("b2", 0.390625, 2.203125),
        ("e1", 0.19642857142857145, 2.3035714285714284),
        ("e2", 0.25, 2.25),
    ],
)
def test_each_boundary_option_changes_the_spline_the_way_roots_does(
    option: str, value_at_half: float, value_at_one_and_a_half: float
) -> None:
    """``b1``/``b2`` prescribe a derivative at the first knot, ``e1``/``e2`` at the last."""
    ends = {"b1": (0.5, 0.0), "b2": (-1.0, 0.0), "e1": (0.0, 7.0), "e2": (0.0, 2.0)}[option]
    spline = root.TSpline3("s", XS, YS, 4, option, *ends)
    assert spline.Eval(0.5) == pytest.approx(value_at_half, rel=1e-14)
    assert spline.Eval(1.5) == pytest.approx(value_at_one_and_a_half, rel=1e-14)


def test_a_prescribed_slope_is_the_derivative_the_spline_answers_at_that_knot() -> None:
    assert root.TSpline3("s", XS, YS, 4, "b1", 0.5, 0.0).Derivative(0.0) == pytest.approx(
        0.5, rel=1e-15
    )
    assert root.TSpline3("s", XS, YS, 4, "e1", 0.0, 7.0).Derivative(3.0) == pytest.approx(
        7.0, rel=1e-15
    )


def test_two_knots_make_a_straight_line_with_or_without_an_end_condition() -> None:
    """ROOT's two-knot system has one slope, and its not-a-knot row is the difference itself."""
    line = root.TSpline3("s", [0.0, 1.0], [0.0, 2.0], 2)
    assert line.Eval(0.5) == pytest.approx(1.0, rel=1e-15)
    assert line.Derivative(0.5) == pytest.approx(2.0, rel=1e-15)
    sloped = root.TSpline3("s", [0.0, 1.0], [0.0, 2.0], 2, "b1", 3.0, 0.0)
    assert sloped.Derivative(0.0) == pytest.approx(3.0, rel=1e-15)
    second = root.TSpline3("s", [0.0, 1.0], [0.0, 2.0], 2, "e2", 0.0, 4.0)
    assert second.Eval(1.0) == pytest.approx(2.0, rel=1e-15)


def test_three_knots_with_the_default_condition_take_roots_short_row() -> None:
    spline = root.TSpline3("s", [0.0, 1.0, 2.0], [0.0, 1.0, 8.0], 3)
    assert spline.Eval(0.5) == pytest.approx(-0.25, rel=1e-15)
    assert spline.Eval(1.5) == pytest.approx(3.75, rel=1e-15)
    assert spline.Derivative(0.5) == pytest.approx(1.0, rel=1e-15)
    with_slope = root.TSpline3("s", [0.0, 1.0, 2.0], [0.0, 1.0, 8.0], 3, "b1", 0.25, 0.0)
    assert with_slope.Eval(0.5) == pytest.approx(0.171875, rel=1e-15)
    assert with_slope.Eval(1.5) == pytest.approx(3.328125, rel=1e-15)
    with_end = root.TSpline3("s", [0.0, 1.0, 2.0], [0.0, 1.0, 8.0], 3, "e1", 0.0, 5.0)
    assert with_end.Derivative(2.0) == pytest.approx(5.0, rel=1e-15)
    assert with_end.Eval(0.5) == pytest.approx(-1.1875, rel=1e-15)
    assert with_end.Eval(1.5) == pytest.approx(4.6875, rel=1e-15)


def test_evenly_spread_knots_are_given_by_their_range_and_found_by_division() -> None:
    spline = root.TSpline3("s", 0.0, 3.0, YS, 4)
    assert spline.GetDelta() == pytest.approx(1.0, rel=1e-15)
    assert spline.Eval(0.75) == pytest.approx(0.5625, rel=1e-15)
    assert (spline.GetXmin(), spline.GetXmax(), spline.GetNp()) == (0.0, 3.0, 4)
    assert spline.GetNpx() == 100
    spline.SetNpx(37)
    assert spline.GetNpx() == 37


def test_the_coefficients_of_a_knot_are_the_cubics_root_hands_out() -> None:
    spline = root.TSpline3("s", UNEVEN_X, UNEVEN_Y, 5)
    x, y, b, c, d = np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1)
    spline.GetCoeff(1, x, y, b, c, d)
    assert (float(x[0]), float(y[0])) == (0.5, 2.0)
    assert float(b[0]) == pytest.approx(-0.62142857142857133, rel=1e-15)
    assert float(c[0]) == pytest.approx(-4.0507936507936506, rel=1e-15)
    assert float(d[0]) == pytest.approx(2.3841269841269841, rel=1e-14)
    knot_x, knot_y = np.zeros(1), np.zeros(1)
    spline.GetKnot(3, knot_x, knot_y)
    assert (float(knot_x[0]), float(knot_y[0])) == (2.5, 3.0)


def test_the_spline_writes_itself_as_a_c_function_that_needs_no_root(tmp_path) -> None:
    spline = root.TSpline3("s", XS, YS, 4)
    written = tmp_path / "splines3.cxx"
    spline.SaveAs(str(written))
    text = written.read_text()
    assert text.startswith("double ")
    assert "const int fNp = 4" in text
    assert "return (fY[klow]+dx*(fB[klow]+dx*(fC[klow]+dx*fD[klow])));" in text


def test_the_spline_refuses_two_derivatives_at_one_end() -> None:
    with pytest.raises(ValueError, match="b1 or b2"):
        root.TSpline3("s", XS, YS, 4, "b1b2")
    with pytest.raises(ValueError, match="e1 or e2"):
        root.TSpline3("s", XS, YS, 4, "e1e2")


def test_the_spline_integrates_its_cubics_over_the_intervals_they_span() -> None:
    """ROOT 6.40 has no ``TSpline3::Integral``; this project's sums the cubics exactly."""
    spline = root.TSpline3("s", XS, YS, 4)
    assert spline.Integral(0.0, 3.0) == pytest.approx(9.0, rel=1e-15)
    assert spline.Integral(3.0, 0.0) == pytest.approx(9.0, rel=1e-15)
    assert spline.Integral(0.5, 2.5) == pytest.approx(5.166666666666666, rel=1e-14)
    assert spline.Integral(10.0, 20.0) == 0.0
