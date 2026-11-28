"""``TH1::FillRandom(TH1*)``'s two branches and its refusals, against ROOT 6.40.04's own answers.

ROOT fills from another histogram one entry at a time with ``TH1::GetRandom`` - until *more than*
ten
entries a bin are asked for, when every bin takes a Poisson count of mean its share times ``n`` and
single entries are then added, or taken away, until the total is exactly ``n``. Both branches are
here draw for draw, and the numbers below are the oracle's own: five source bins of 10, 20, 30, 40
and 50 over ``(0, 1)``, ``gRandom->SetSeed`` at the seed each test names, and ROOT's printed bin
contents, mean and RMS for the same fill.

The sum of squares shows the strange half of ROOT's Poisson branch: each bin's count is added to
``fSumw2`` and so is every entry added afterwards, so ``GetEntries`` reads 993.04865938430987 rather
than the thousand drawn, and the errors are 8, 11.916375287812984, 14.491376746189438,
16.431676725154983 and 17.916472867168917. This engine reproduces all of it.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import FormulaError, Function, Histogram, TRandom3, UnsupportedFeatureError
from xrdroot.fillrandom import AXIS_RANGE, first_last

#: The source's five bins: 10, 20, 30, 40 and 50 flat over ``(0, 1)``.
SHARES = [10, 20, 30, 40, 50]
#: ``GetBinContent(1..5)`` of ROOT's thousand-entry Poisson fill at seed 42.
POISSON_AT_42 = [62.0, 141.0, 210.0, 268.0, 319.0]


def source() -> Histogram:
    """ROOT's source histogram: its five bins set to the shares."""
    made = Histogram.book("src", (5, 0, 1))
    made.fill(np.repeat([0.1, 0.3, 0.5, 0.7, 0.9], SHARES))
    return made


def test_the_poisson_branch_is_roots_own_histogram_at_seed_forty_two():
    """A thousand entries over five bins is two hundred a bin, past ROOT's ten, so every bin takes a
    Poisson count: the oracle prints 62, 141, 210, 268 and 319 for these shares at seed 42, and the
    total is exactly the thousand asked for."""
    h = Histogram.book("h", (5, 0, 1))
    h.fill_random(source(), 1000, rng=TRandom3(42))
    assert h.values().tolist() == POISSON_AT_42
    assert h.entries == 1000.0


def test_the_squares_take_the_counts_and_the_entries_added_after_them():
    """With ``Sumw2`` on, ROOT adds each bin's Poisson count and then each entry it adds on top, so
    the sums of squares are 64, 142, 210, 270 and 321 while the bins hold 62, 141, 210, 268 and
    319 - and ``GetEntries`` is the oracle's 993.04865938430987, not the thousand drawn."""
    h = Histogram.book("h", (5, 0, 1))
    h.sumw2()
    h.fill_random(source(), 1000, rng=TRandom3(42))
    assert h.values().tolist() == POISSON_AT_42
    assert np.asarray(h._sumw2()).tolist()[1:6] == [64.0, 142.0, 210.0, 270.0, 321.0]
    assert h.entries == 993.04865938430987
    errors = [8.0, 11.916375287812984, 14.491376746189438, 16.431676725154983, 17.916472867168917]
    # ROOT's printed GetBinError, which is the square root of the sums above
    assert h.errors().tolist() == pytest.approx(errors, rel=1e-15)


def test_ten_entries_a_bin_is_still_one_draw_at_a_time_and_one_more_is_a_poisson_count():
    """ROOT's threshold is *more than* ten a bin: fifty entries over five bins draws with
    ``GetRandom`` - 4, 8, 10, 12 and 16 at seed 9 - and fifty-one takes the Poisson branch - 2, 10,
    12, 11 and 16 at seed 51. Both are the oracle's numbers."""
    ten = Histogram.book("ten", (5, 0, 1))
    ten.fill_random(source(), 50, rng=TRandom3(9))
    assert ten.values().tolist() == [4.0, 8.0, 10.0, 12.0, 16.0]
    past = Histogram.book("past", (5, 0, 1))
    past.fill_random(source(), 51, rng=TRandom3(51))
    assert past.values().tolist() == [2.0, 10.0, 12.0, 11.0, 16.0]


def test_a_few_entries_are_drawn_one_at_a_time_from_the_bins_share():
    """Twenty entries at seed 7 are 1, 3, 5, 7 and 4, and forty-nine at seed 9 are the draws the
    fifty took, one short - both read off the oracle."""
    few = Histogram.book("few", (5, 0, 1))
    few.fill_random(source(), 20, rng=TRandom3(7))
    assert few.values().tolist() == [1.0, 3.0, 5.0, 7.0, 4.0]
    fewer = Histogram.book("fewer", (5, 0, 1))
    fewer.fill_random(source(), 49, rng=TRandom3(9))
    assert fewer.values().tolist() == [4.0, 8.0, 9.0, 12.0, 16.0]


def test_the_statistics_are_made_again_from_the_bins_the_draw_left():
    """The Poisson branch sets the bins rather than filling them one at a time, so ROOT remakes its
    running sums afterwards: the mean is the bins' own 0.6282 and the RMS 0.24674837385482384, the
    oracle's two numbers."""
    h = Histogram.book("h", (5, 0, 1))
    h.fill_random(source(), 1000, rng=TRandom3(42))
    assert h.mean() == pytest.approx(0.6282, rel=1e-15)
    # ROOT accumulates x*y in fill order and this engine sums the bins; the last two digits part
    assert h.std() == pytest.approx(0.24674837385482384, rel=1e-13)


def test_the_draw_is_the_seed_s_alone():
    """Two histograms filled at the same seed are the same histogram, entry for entry, which is what
    lets the numbers above be ROOT's."""
    first, second = Histogram.book("a", (5, 0, 1)), Histogram.book("b", (5, 0, 1))
    first.fill_random(source(), 1000, rng=TRandom3(42))
    second.fill_random(source(), 1000, rng=TRandom3(42))
    np.testing.assert_array_equal(first.values(flow=True), second.values(flow=True))


def test_a_source_with_a_negative_bin_is_not_a_distribution_to_draw_from():
    """ROOT refuses a bin it would have to draw from with a negative weight, and the refusal names
    the bin's owner rather than the number."""
    bad = Histogram.book("sneg", (5, 0, 1))
    bad.fill([0.1, 0.3], weight=[1.0, -2.0])
    with pytest.raises(
        ValueError, match=r"'sneg' has a negative or NaN bin, so it is not a distribution"
    ):
        Histogram.book("h", (5, 0, 1)).fill_random(bad, 5)


def test_an_empty_source_has_nothing_to_draw_from():
    """A source of no entries is refused before the draws begin, not by an integral of zero
    later."""
    with pytest.raises(ValueError, match=r"'s0' is empty, so there is nothing to draw from"):
        Histogram.book("h", (5, 0, 1)).fill_random(Histogram.book("s0", (5, 0, 1)), 5)


def test_a_poisson_fill_needs_the_source_binned_as_the_histogram_is():
    """The binomial correction ROOT makes after the counts works bin by bin, so both histograms must
    share the axis: here five bins over ``(0, 2)`` against the source's five over ``(0, 1)``."""
    with pytest.raises(ValueError, match="binned the same over the whole axis"):
        Histogram.book("h", (5, 0, 2)).fill_random(source(), 1000)


def test_a_histogram_of_two_axes_is_refused_because_th2_integrates_every_cell():
    """``TH2::FillRandom`` integrates a ``TF2`` over every cell, which is not here, and the refusal
    says which class it belongs to instead."""
    with pytest.raises(UnsupportedFeatureError, match=r"TH2's and TH3's integrate"):
        Histogram.book("h2", (2, 0, 1), (2, 0, 1)).fill_random(
            Function("g", "gaus", range=(0, 1), parameters=[1, 0.5, 0.1]), 3
        )


def test_a_function_that_integrates_to_zero_has_nothing_to_draw_from():
    """``x`` over bins symmetric about zero integrates to exactly nothing, and a cumulative table
    that ends at zero cannot be divided into."""
    with pytest.raises(ValueError, match="integrates to zero over the histogram's bins"):
        Histogram.book("hz", (4, -1, 1)).fill_random(Function("f", "x", range=(-1, 1)), 10)


def test_a_function_of_two_variables_cannot_fill_one_axis():
    """``TF1::FillRandom`` draws from a function of one variable; a histogram of one axis has no
    cell for a second."""
    with pytest.raises(UnsupportedFeatureError, match=r"'f' is a function of 2 variables"):
        Histogram.book("hd", (5, 0, 1)).fill_random(Function("f", "x*y", range=(0, 1)), 3)


def test_a_negative_count_is_not_a_number_of_entries():
    """ROOT fills a count of entries, so a negative one is refused before anything is drawn."""
    with pytest.raises(ValueError, match="-1 is not a number of entries to fill"):
        Histogram.book("hn", (5, 0, 1)).fill_random(source(), -1)


def test_a_source_that_is_no_function_a_name_or_a_histogram_is_refused():
    """The three things ``FillRandom`` draws from, named in the refusal with what it was given."""
    with pytest.raises(TypeError, match="not int"):
        Histogram.book("hn2", (5, 0, 1)).fill_random(3, 5)


def test_a_standard_name_is_roots_own_function_over_the_histogram_s_axis():
    """``pol0`` is one of the functions ``InitStandardFunctions`` puts in ``gROOT`` - flat - so four
    hundred entries over ``(0, 2)`` are 102, 92, 94 and 112 at seed 5, the oracle's numbers."""
    h = Histogram.book("h", (4, 0, 2))
    h.fill_random("pol0", 400, rng=TRandom3(5))
    assert h.values().tolist() == [102.0, 92.0, 94.0, 112.0]


def test_a_name_root_does_not_know_is_read_as_a_formula_here_where_root_gives_up():
    """ROOT asks ``gROOT->GetFunction("x*x")``, does not find it, prints ``Unknown function: x*x``
    and leaves the histogram empty - measured on the 6.40.04 oracle. This engine reads any name
    that is no standard shape as a formula over the axis, so the same call fills 5, 48, 111 and 236
    at seed 5. The divergence is queued in ``TODO.md``; the numbers here are this engine's."""
    h = Histogram.book("h", (4, 0, 2))
    h.fill_random("x*x", 400, rng=TRandom3(5))
    assert h.values().tolist() == [5.0, 48.0, 111.0, 236.0]
    with pytest.raises(FormulaError, match="is not part of any formula"):
        Histogram.book("bad", (4, 0, 1)).fill_random("x & y", 5)


def test_the_entries_added_after_the_counts_are_squared_too():
    """At seed 1 the thousand draws fewer than a thousand, so entries are added back: the bins are
    63, 134, 200, 271 and 332 while the sums of squares are 66, 141, 205, 281 and 352 - each bin's
    Poisson count and then the extras it took - and ROOT prints these, errors and all."""
    h = Histogram.book("h", (5, 0, 1))
    h.sumw2()
    h.fill_random(source(), 1000, rng=TRandom3(1))
    assert h.values().tolist() == [63.0, 134.0, 200.0, 271.0, 332.0]
    assert np.asarray(h._sumw2()).tolist()[1:6] == [66.0, 141.0, 205.0, 281.0, 352.0]
    assert h.entries == 956.93779904306223
    errors = [
        8.1240384046359608,
        11.874342087037917,
        14.317821063276353,
        16.763054614240211,
        18.761663039293719,
    ]
    assert h.errors().tolist() == pytest.approx(errors, rel=1e-15)


def test_an_uneven_axis_is_integrated_over_its_own_edges():
    """A Gaussian centred at five over the edges (0, 1, 5, 10) puts nothing in the first bin and 205
    and 195 in the other two at seed 3 - the oracle's own numbers - because each bin's share is its
    own integral, not a width worked out from the axis's ends."""
    h = Histogram.book("u", [0.0, 1.0, 5.0, 10.0])
    gaus = Function("g", "gaus", range=(0, 10), parameters=[1, 5, 1])
    h.fill_random(gaus, 400, rng=TRandom3(3))
    assert h.values().tolist() == [0.0, 205.0, 195.0]


def test_an_axis_range_on_the_row_bounds_the_bins_a_fill_draws_into():
    """``TAxis::kAxisRange`` - bit 11 of the axis's ``fBits`` - with ``fFirst`` and ``fLast`` set is
    how a histogram read back from a file says its axis is narrowed; a range that runs backwards or
    past the last bin is no range at all and the whole axis is filled, as ROOT reads it."""
    narrowed = {"fNbins": 10, "TNamed": {"fBits": AXIS_RANGE}, "fFirst": 3, "fLast": 7}
    assert first_last(narrowed) == (3, 7)
    assert first_last({**narrowed, "fFirst": 7, "fLast": 3}) == (1, 10)
    assert first_last({**narrowed, "fLast": 70}) == (1, 10)
    assert first_last({"fNbins": 10}) == (1, 10)
    assert first_last({"fNbins": 10, "TNamed": {"fBits": AXIS_RANGE}}) == (1, 10)


def test_the_entries_added_when_the_counts_fall_short_are_squared_with_the_rest():
    """At seed 2 the Poisson counts come to 956, so forty-four entries are drawn and added: each
    bin's sum of squares rises with its content, the thousand is reached exactly - ROOT's entries
    read 1000 here, where a removal leaves them behind - and the errors are ROOT's own numbers."""
    h = Histogram.book("h", (5, 0, 1))
    h.sumw2()
    h.fill_random(source(), 1000, rng=TRandom3(2))
    assert h.values().tolist() == [65.0, 150.0, 216.0, 269.0, 300.0]
    assert np.asarray(h._sumw2()).tolist()[1:6] == [65.0, 150.0, 216.0, 269.0, 300.0]
    assert h.entries == 1000.0
    assert h.errors().tolist() == [
        8.0622577482985491,
        12.24744871391589,
        14.696938456699069,
        16.401219466856727,
        17.320508075688775,
    ]
    assert h.mean() == pytest.approx(0.61780000000000002, rel=1e-15)
