"""The plot's axis maths checked as arithmetic: ticks, labels and the data-to-pixel map.

Nothing here imports Qt. Every number the plot draws its axes from is a function of the range
alone, so the ranges that break a hand-rolled axis - a degenerate one, a backwards one, one
spanning six decades - are checked as intervals and as round trips rather than as pixels.
"""

from __future__ import annotations

import math
from itertools import pairwise

import numpy as np
import pytest

from xrdroot.gui.bench import axes
from xrdroot.gui.bench.plotdata import Bars, Curve, PlotData


def histogram(values: object, errors: object = None, *, log_y: bool = False) -> PlotData:
    """A one-dimensional plot of ``values``, with the errors a filled histogram would carry."""
    counts = np.asarray(values, dtype=float)
    return PlotData(
        bars=(Bars(edges=np.arange(len(counts) + 1, dtype=float), values=counts,
                   errors=np.zeros(counts.shape) if errors is None
                   else np.asarray(errors, dtype=float), label="all"),),
        log_y=log_y,
    )  # fmt: skip


# -- ticks ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("low", "high"),
    [(0.0, 10.0), (0.0, 1.0), (-5.0, 5.0), (0.0023, 0.0035), (1e5, 1e6), (0.0, 0.7), (-3.0, -1.0)],
)
def test_every_tick_of_a_range_is_a_round_multiple_inside_it(low: float, high: float) -> None:
    ticks = axes.nice_ticks(low, high)
    assert low <= ticks[0] and ticks[-1] <= high
    assert ticks == sorted(ticks)
    step = ticks[1] - ticks[0]
    for left, right in pairwise(ticks):
        assert right - left == pytest.approx(step)
    decade = 10.0 ** math.floor(math.log10(step))
    assert round(step / decade, 6) in (1.0, 2.0, 5.0)


def test_about_the_number_of_ticks_asked_for_is_what_a_range_gets() -> None:
    assert 4 <= len(axes.nice_ticks(0.0, 10.0)) <= 8
    assert len(axes.nice_ticks(0.0, 10.0, target=3)) <= len(axes.nice_ticks(0.0, 10.0))


def test_a_degenerate_range_is_widened_around_its_one_value() -> None:
    around_five = axes.nice_ticks(5.0, 5.0)
    assert len(around_five) > 1
    assert around_five[0] < 5.0 < around_five[-1]
    around_zero = axes.nice_ticks(0.0, 0.0)
    assert around_zero[0] < 0.0 < around_zero[-1]


def test_a_range_given_backwards_is_turned_the_right_way_round() -> None:
    assert axes.nice_ticks(10.0, 1.0) == axes.nice_ticks(1.0, 10.0)


def test_the_step_is_the_one_the_labels_have_to_be_written_for() -> None:
    assert axes.tick_step(0.0, 1.0) == pytest.approx(0.2)
    assert axes.tick_step(0.0, 1e6) == pytest.approx(2e5)


def test_a_tall_log_axis_is_labelled_by_its_decades() -> None:
    assert axes.log_ticks(1.0, 1e4) == [1.0, 10.0, 100.0, 1000.0, 10000.0]


def test_a_short_log_axis_also_gets_the_two_and_the_five_between_decades() -> None:
    assert axes.log_ticks(1.0, 20.0) == [1.0, 2.0, 5.0, 10.0, 20.0]
    assert axes.log_ticks(0.5, 5.0) == [0.5, 1.0, 2.0, 5.0]


def test_a_log_axis_with_nothing_positive_has_no_ticks_to_place() -> None:
    assert axes.log_ticks(0.0, 10.0) == []
    assert axes.log_ticks(-10.0, 10.0) == []


# -- labels --------------------------------------------------------------------------------


def test_a_label_shows_the_decimals_its_step_needs_and_no_more() -> None:
    assert axes.label(1.0, 0.5) == "1.0"
    assert axes.label(4.0, 2.0) == "4"
    assert axes.label(0.25, 0.05) == "0.25"
    assert axes.label(0.1 + 0.2, 0.1) == "0.3"


def test_a_label_is_never_written_as_minus_zero() -> None:
    assert axes.label(-0.001, 0.01) == "0.00"
    assert axes.label(-0.0, 1.0) == "0"
    assert axes.label(0.0, 0.2) == "0"


def test_a_label_at_the_extremes_of_the_range_is_written_with_an_exponent() -> None:
    assert axes.label(1e6, 1e5) == "1e+06"
    assert axes.label(1.2e6, 2e5) == "1.2e+06"
    assert axes.label(200000.0, 1.0) == "2e+05"
    assert axes.label(2e-5, 1e-5) == "2e-05"
    assert axes.label(-1.5e-4, 5e-5) == "-1.5e-04"


# -- the scale -----------------------------------------------------------------------------


def test_a_scale_maps_its_ends_and_the_middle_of_a_linear_axis() -> None:
    scale = axes.Scale(0.0, 10.0, 100.0, 200.0)
    assert scale.to_pixel(0.0) == pytest.approx(100.0)
    assert scale.to_pixel(10.0) == pytest.approx(200.0)
    assert scale.to_pixel(5.0) == pytest.approx(150.0)
    assert scale.to_data(150.0) == pytest.approx(5.0)


def test_a_vertical_axis_reads_downwards_and_still_round_trips() -> None:
    scale = axes.Scale(-2.0, 8.0, 400.0, 20.0)
    assert scale.to_pixel(-2.0) == pytest.approx(400.0)
    assert scale.to_pixel(8.0) == pytest.approx(20.0)
    for value in (-2.0, 0.5, 3.0, 8.0):
        assert scale.to_data(scale.to_pixel(value)) == pytest.approx(value)


def test_a_log_scale_puts_each_decade_the_same_distance_along_the_axis() -> None:
    scale = axes.Scale(1.0, 1000.0, 100.0, 0.0, log=True)
    assert scale.to_pixel(1.0) == pytest.approx(100.0)
    assert scale.to_pixel(10.0) == pytest.approx(66.6667, abs=1e-3)
    assert scale.to_pixel(1000.0) == pytest.approx(0.0)
    for value in (1.0, 2.5, 10.0, 999.0):
        assert scale.to_data(scale.to_pixel(value)) == pytest.approx(value)


def test_a_log_scale_puts_a_value_it_cannot_place_on_the_axis_floor() -> None:
    scale = axes.Scale(1.0, 1000.0, 100.0, 0.0, log=True)
    assert scale.to_pixel(0.0) == pytest.approx(100.0)
    assert scale.to_pixel(-5.0) == pytest.approx(100.0)


def test_a_scale_of_one_value_still_maps_its_pixels_somewhere() -> None:
    scale = axes.Scale(5.0, 5.0, 0.0, 100.0)
    assert scale.to_data(0.0) == pytest.approx(5.0)
    assert scale.to_data(100.0) == pytest.approx(6.0)


def test_a_log_scale_given_nothing_positive_below_still_answers() -> None:
    scale = axes.Scale(0.0, 100.0, 0.0, 100.0, log=True)
    assert scale.to_pixel(1.0) > scale.pixel_low
    assert scale.to_pixel(0.0) == pytest.approx(0.0)


# -- the vertical span ---------------------------------------------------------------------


def test_an_empty_plot_is_drawn_in_the_unit_interval() -> None:
    assert axes.y_range(PlotData()) == (0.0, 1.0)


def test_a_linear_axis_starts_at_zero_and_reaches_a_tenth_past_the_tallest_bin() -> None:
    tall = 20.0 + 3.0
    assert axes.y_range(histogram([10.0, 20.0], [1.0, 3.0])) == pytest.approx((0.0, tall * 1.1))


def test_a_log_axis_starts_under_the_smallest_positive_bin_and_doubles_the_tallest() -> None:
    low, high = axes.y_range(histogram([4.0, 100.0], [0.0, 0.0], log_y=True))
    assert low == pytest.approx(2.0)
    assert high == pytest.approx(200.0)


def test_a_log_axis_with_no_positive_bin_starts_a_hundredth_of_the_tallest() -> None:
    low, high = axes.y_range(histogram([0.0, 0.0], [5.0, 1.0], log_y=True))
    assert low == pytest.approx(0.05)
    assert high == pytest.approx(10.0)


def test_a_plot_of_nothing_but_zeros_has_no_height_to_show() -> None:
    assert axes.y_range(histogram([0.0, 0.0])) == (0.0, 1.0)
    assert axes.y_range(histogram([0.0], log_y=True)) == (0.0, 1.0)


def test_a_curve_is_a_height_the_axis_has_to_hold() -> None:
    curve = Curve(x=np.linspace(0.0, 1.0, 5), y=np.array([0.0, 5.0, 30.0, 5.0, 0.0]), label="gaus")
    assert axes.y_range(PlotData(curves=(curve,))) == pytest.approx((0.0, 33.0))


def test_a_bin_that_is_not_a_number_does_not_poison_the_axis() -> None:
    low, high = axes.y_range(histogram([np.nan, 8.0], [np.nan, 2.0]))
    assert (low, high) == pytest.approx((0.0, 11.0))
