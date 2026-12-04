"""The spline tile's arithmetic: where the knots stand, how the count is found, and the integral.

A spline is the one tile that is not a ``TFormula``: it is ROOT's own ``TSpline3`` through knots
whose heights a linear solve found, and every rule about it is arithmetic that can be asked about
without a histogram - so the knots' placement, the search for a knot count, the matrix the fit is
made of and the exact error on a gap's background are checked here against numbers worked out a
second way. ``tests/test_gui_bench_workbench.py`` holds the tile, the card and the session.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.gui.bench import _fits, _format, _splines
from xrdroot.spline import CUBIC, QUINTIC, Spline, design_matrix, fit_spline, knot_positions
from xrdroot.stats import prob


def _bins(count: int = 40, low: float = 0.0,
          high: float = 20.0) -> tuple[np.ndarray, np.ndarray]:  # fmt: skip
    """A falling distribution's bins, wide enough that a spline is a description of them."""
    edges = np.linspace(low, high, count + 1)
    centres = (edges[:-1] + edges[1:]) / 2
    return edges, np.round(500.0 * np.exp(-0.2 * centres))


def _centres(edges: np.ndarray) -> np.ndarray:
    """Where each bin's entries are taken to be, which is where a knot can stand."""
    return (edges[:-1] + edges[1:]) / 2


def _chance(centres: np.ndarray, values: np.ndarray, errors: np.ndarray, count: int) -> float:
    """The probability of the fit with ``count`` knots, worked out the long way round."""
    chi2, ndf = _splines._chi2(centres, values, errors, knot_positions(centres, count), CUBIC)
    return float(prob(chi2, ndf))


def test_the_tile_is_named_in_the_words_a_reader_and_the_macro_use() -> None:
    """``Spline`` is the tile and ``TSpline3`` is what ROOT calls the curve it draws."""
    assert _splines.is_spline("Spline") and _splines.is_spline("TSpline3")
    assert _splines.is_spline("TSpline5") and not _splines.is_spline("gaus")
    assert _splines.kind_of(CUBIC) == "cubic" and _splines.kind_of(QUINTIC) == "quintic"
    assert _splines.kind_of(7) == "cubic"  # a spline ROOT has no class for is named as a cubic


def test_an_order_root_does_not_have_is_a_sentence_naming_the_two_it_does() -> None:
    """A spline keeps three derivatives continuous or five, and there is no third answer."""
    assert _splines.order_of("quintic") == QUINTIC and _splines.order_of("TSpline3") == CUBIC
    with pytest.raises(ValueError, match="a spline is cubic or quintic"):
        _splines.order_of("biquadratic")


def _column_by_column(centres: np.ndarray, knots: np.ndarray, order: int) -> np.ndarray:
    """The fit's matrix the long way round: one spline per column, sampled bin by bin."""
    matrix = np.empty((len(centres), len(knots)))
    for column in range(len(knots)):
        heights = np.zeros(len(knots))
        heights[column] = 1.0
        matrix[:, column] = Spline(order, knots, heights).values(centres)
    return matrix


def test_the_fit_s_matrix_is_root_s_own_design_sampled_all_at_once() -> None:
    """The one pass is a speed and not an approximation: it is ROOT's spline to the last digit.

    A spline is linear in its knot heights, so the matrix is the coefficients of the *unit*
    splines, and ``design_matrix`` builds every unit spline in one run of ROOT's own coefficient
    arithmetic and then reads all of them at once. This holds that pass to the spline class built
    one column at a time, for both of ROOT's orders, and demands the same digits: a fit whose
    matrix were merely nearly the same would answer heights that are nearly the ones ROOT draws.
    """
    edges, _values = _bins()
    centres = _centres(edges)
    for order in (CUBIC, QUINTIC):
        knots = knot_positions(centres, 7)
        assert np.array_equal(design_matrix(centres, knots, order),
                              _column_by_column(centres, knots, order))  # digit for digit


def test_a_knot_set_narrower_than_the_bins_leaves_the_ends_to_the_end_polynomial() -> None:
    """Outside its knots a spline extrapolates, which the fit's matrix has to answer too."""
    edges, _values = _bins()
    centres = _centres(edges)
    knots = knot_positions(centres, 5)
    ours = design_matrix(centres, knots, CUBIC)
    assert np.array_equal(ours, _column_by_column(centres, knots, CUBIC))
    assert not np.allclose(ours[:, 0], 0.0)  # the first bin lies before the first knot


def test_the_knots_stand_only_inside_the_regions_when_there_are_regions() -> None:
    """A knot in the gap between two side bands would be a knot fitted to no bin at all."""
    edges, _values = _bins()
    centres = _centres(edges)
    placed = _splines._placed(centres, 8, ((2.0, 6.0), (12.0, 18.0)))
    assert len(placed) == 8 and not [one for one in placed if 6.0 < one < 12.0]
    assert int(((placed >= 2.0) & (placed <= 6.0)).sum()) == 3  # the wider band gets more
    assert int(((placed >= 12.0) & (placed <= 18.0)).sum()) == 5
    assert list(placed) == sorted(placed)
    alone = _splines._placed(centres, 8, None)
    assert len(alone) == 8 and alone[0] == centres[0] and alone[-1] == centres[-1]


def test_the_knots_are_shared_out_in_proportion_to_the_bins_each_region_holds() -> None:
    """Two bands of different widths get counts in proportion, and never more than their bins."""
    assert _splines._shared(9, [10, 20]) == [3, 6]
    assert _splines._shared(4, [3, 10]) == [1, 3]
    assert _splines._shared(30, [2, 2]) == [2, 2]  # a knot on a bin at most, so that is all
    assert _splines._shared(5, [0, 5]) == [0, 5] and _splines._shared(3, [0, 0]) == [0, 0]


def test_the_count_found_is_the_first_whose_fit_describes_the_bins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The search stops at the first count whose chi-square probability is above one per cent."""
    edges, values = _bins()
    centres = _centres(edges)
    errors = np.sqrt(values)
    assert _splines.found(centres, values, errors) > _splines.LEAST
    monkeypatch.setattr(_splines, "PROBABILITY", 0.0)
    assert _splines.found(centres, values, errors) == _splines.LEAST


def test_a_count_no_fit_reaches_is_the_one_with_the_best_probability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When no count describes the bins the closest there is is the answer, not the fewest."""
    edges, values = _bins(count=14)
    centres = _centres(edges)
    errors = np.sqrt(values)
    monkeypatch.setattr(_splines, "PROBABILITY", 1.0)
    count = _splines.found(centres, values, errors)
    best = max(range(_splines.LEAST, len(centres) + 1),
               key=lambda one: _chance(centres, values, errors, one))  # fmt: skip
    assert count == best and _chance(centres, values, errors, count) <= 1.0


def test_counting_the_bins_a_spline_would_be_fitted_to_leaves_the_empty_ones_out() -> None:
    """An empty bin has no error to weigh it by, so it is not a bin a knot can stand on."""
    edges, values = _bins()
    values = np.array(values, dtype=float)
    values[0] = 0.0
    span = (float(edges[0]), float(edges[-1]))
    assert _splines.counted(edges, values, span, None, None) == int((values > 0).sum())
    centres, counts, kept = _splines.counted_bins(edges, values, span, None, None)
    assert not kept[0] and len(centres) == len(counts) == len(values) - 1
    banded = _splines.counted(edges, values, span, ((2.0, 4.0),), None)
    assert 0 < banded < len(values) - 1


def test_a_spline_over_a_single_region_is_fitted_to_the_bins_inside_it() -> None:
    """The regions are the fit's range when there are any, exactly as for every other tile."""
    edges, values = _bins()
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]), ((2.0, 4.0),), 4)
    assert tried.ok and tried.fitted is not None
    assert int(tried.fitted.sum()) < len(values)
    assert tried.curve is not None and tried.curve.ranges == ((2.0, 4.0),)
    assert tried.curve.knots is not None and len(tried.curve.knots[0]) == 4


def test_a_count_the_bins_cannot_hold_is_cut_to_one_knot_per_bin() -> None:
    """The bins are what changed and not the reader's choice, so the count gives way to them."""
    edges, values = _bins(count=10)
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]), None, 500)
    assert tried.ok and len(tried.parameters) == len(values)


def test_a_spline_of_fewer_than_three_bins_is_one_sentence_and_no_numbers() -> None:
    """Three knots need three bins, and a spline that cannot be made shows nothing at all."""
    tried = _splines.attempt("m", np.linspace(0.0, 2.0, 3), np.array([4.0, 5.0]), (0.0, 2.0),
                             None, 3)  # fmt: skip
    assert not tried.ok and tried.reason == _splines.HOPELESS and tried.spline
    assert tried.parameters == () and tried.function is None and tried.curve is None
    assert _format.THROUGH not in dict(_splines.boxed(tried))


def test_a_solve_that_answers_with_nothing_a_reader_could_use_is_a_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A height that is not a number is a fit that did not happen, and it says so."""
    edges, values = _bins()
    made = fit_spline

    def broken(*a: object, **k: object) -> object:
        """The same fit with a height no reader could use, the way no bins could cause it."""
        found = made(*a, **k)  # type: ignore[arg-type]
        return found._replace(heights=np.full(len(found.heights), np.nan))

    monkeypatch.setattr(_splines, "fit_spline", broken)
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]), None, 5)
    assert not tried.ok and tried.reason == _splines.UNSOLVED and tried.function is None

    def refusing(*_a: object, **_k: object) -> object:
        """A solve the engine itself gives up on, which is the engine's sentence and not ours."""
        raise ValueError("no bins to place a knot on")

    monkeypatch.setattr(_splines, "fit_spline", refusing)
    assert _splines.attempt("m", edges, values, (0.0, 20.0), None, 5).reason == (
        "no bins to place a knot on"
    )


def test_a_spline_s_integral_is_the_gradient_times_its_heights() -> None:
    """A spline is linear in its knot heights, which is what makes a gap's error exact."""
    edges, values = _bins()
    centres = _centres(edges)
    knots = knot_positions(centres, 6)
    heights = np.asarray(values[:: max(len(values) // 6, 1)][:6], dtype=float)
    curve = _splines.SplineCurve(CUBIC, knots, heights)
    for low, high in ((0.0, 20.0), (4.5, 15.5), (12.0, 13.0)):
        assert curve.integral(low, high) == pytest.approx(
            float(curve.gradient(low, high) @ heights), rel=1e-12
        )
    # and the integral is the curve's own, against a fine trapezoid of its values
    points = np.linspace(4.5, 15.5, 20_001)
    assert curve.integral(4.5, 15.5) == pytest.approx(
        float((getattr(np, "trapezoid", None) or np.trapz)(curve(points), points)),
                                                      rel=1e-9)  # fmt: skip
    assert curve.integral(15.5, 4.5) < 0.0  # a range backwards is an integral backwards
    assert float(curve.gradient(15.5, 4.5) @ heights) < 0.0


def test_a_spline_is_drawn_between_its_outermost_knots_and_nowhere_else() -> None:
    """Past its last knot a spline is a cubic carried on, which is not a fit and not a picture.

    The axis a picture is drawn on is wider than the knots - it is rounded out by the automatic
    binning, and over regions the knots stand inside them - so a preview sampled across the axis
    is an extrapolation at both ends. Between two regions the curve still crosses the gap, because
    there it is the prediction the side bands exist to make.
    """
    edges, values = _bins()
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]),
                             ((4.0, 6.0), (12.0, 16.0)), 6)  # fmt: skip
    assert tried.ok and tried.curve is not None and tried.curve.knots is not None
    xs, _heights = tried.curve.knots
    assert tried.curve.x[0] == xs[0] and tried.curve.x[-1] == xs[-1]
    assert xs[0] > 4.0 and xs[-1] < 16.0  # the outermost knots stand inside the regions
    assert _splines.drawn_span(tried, (float(edges[0]), float(edges[-1]))) == (xs[0], xs[-1])
    assert [one for one in tried.curve.x if 6.0 < one < 12.0]  # still across the gap


def test_a_spline_s_pulls_stop_at_its_outermost_knots() -> None:
    """A pull outside the knots is not a residual but an extrapolation, so none is drawn there.

    A bin before the first knot or past the last is left out of the strip rather than drawn as a
    failure: on the mass plot those few points reach into the thousands and set the strip's scale,
    so that every pull that is a pull reads as nought.
    """
    edges, values = _bins()
    values = np.array(values, dtype=float)
    values[0] = values[-1] = 0.0  # the ends are empty, so no knot stands on them
    centres = _centres(edges)
    tried = _splines.attempt("m", edges, values, (float(edges[0]), float(edges[-1])), None, 5)
    assert tried.ok and tried.curve is not None and tried.curve.knots is not None
    low, high = tried.curve.knots[0][[0, -1]]
    drawn = _splines.pulled(tried, centres)
    assert not drawn[0] and not drawn[-1] and low > centres[0] and high < centres[-1]
    assert int(drawn.sum()) == int(((centres >= low) & (centres <= high)).sum())
    formula = _fits.attempt("m", edges, values, (0.0, 20.0), None, "pol1", (0.0, 20.0))
    assert _splines.pulled(formula, centres).all()  # a formula is drawn where it was fitted


def test_the_curve_answers_at_points_and_hands_back_the_knots_it_was_built_through() -> None:
    """A face circles the knots, so the curve says where they stand and how high it is there."""
    edges, _values = _bins()
    knots = knot_positions(_centres(edges), 4)
    heights = np.array([1.0, 4.0, 9.0, 16.0])
    curve = _splines.SplineCurve(CUBIC, knots, heights)
    xs, ys = curve.knots
    assert list(xs) == list(knots) and list(ys) == list(heights)
    assert [float(curve(np.array([one]))[0]) for one in knots] == pytest.approx(
        list(heights), rel=1e-12
    )
    assert float(Spline(QUINTIC, knots, heights).Eval(knots[1])) == pytest.approx(4.0)


def test_the_statistics_box_holds_the_figures_and_a_count_and_the_card_every_knot() -> None:
    """Forty knot heights in a box meant for three numbers is a wall, so the box holds none."""
    edges, values = _bins()
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]), None, 5)
    assert tried.ok
    boxed = dict(_splines.boxed(tried))
    assert boxed["Knots"] == "5" and not [name for name in boxed if name.startswith("knot at ")]
    card = dict(_splines.rows(tried))
    knots = [value for name, value in card.items() if name.startswith("knot at ")]
    assert len(knots) == 5 and all("±" in one for one in knots)


def test_a_spline_through_every_bin_says_so_where_the_others_say_chi2_per_ndf() -> None:
    """A knot per bin leaves no degree of freedom, so there is no ratio to print."""
    edges, values = _bins(count=12)
    span = (float(edges[0]), float(edges[-1]))
    tried = _splines.attempt("m", edges, values, span, None, 12)
    assert tried.ok and tried.through and tried.ndf == 0
    assert _format.THROUGH in dict(_splines.rows(tried))
    assert _format.THROUGH in dict(_splines.boxed(tried))
    fewer = _splines.attempt("m", edges, values, span, None, 5)
    assert not fewer.through and _format.THROUGH not in dict(_splines.rows(fewer))


def test_the_error_on_a_gap_is_the_gradient_contracted_with_the_covariance() -> None:
    """The estimate's error is the fit's own covariance, and it is exact rather than numerical."""
    edges, values = _bins()
    regions = ((2.0, 6.0), (12.0, 18.0))
    tried = _splines.attempt("m", edges, values, (edges[0], edges[-1]), regions, 8)
    assert tried.ok and tried.covariance is not None and tried.gradient is not None
    estimates = _fits.estimates(tried, regions, lambda low, high: 500, 1.0)
    assert len(estimates) == 1 and estimates[0].background > 0
    exact = np.asarray(tried.gradient(6.0, 12.0), dtype=float)
    assert estimates[0].background_error == pytest.approx(
        float(np.sqrt(exact @ tried.covariance @ exact)), rel=1e-12
    )


def test_a_formula_s_fit_has_no_gradient_to_hand_over() -> None:
    """Only a model that is linear in its parameters knows its own gradient exactly."""
    edges, values = _bins()
    tried = _fits.attempt("m", edges, values, (0.0, 20.0), None, "pol1", (0.0, 20.0))
    assert tried.ok and tried.gradient is None and not tried.through and not tried.spline
