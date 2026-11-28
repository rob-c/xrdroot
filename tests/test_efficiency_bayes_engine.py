"""The Bayesian half of ``xrdroot.efficiency`` and the ends of the one special function under it.

``TEfficiency`` works a Bayesian interval out from a Beta posterior, and every number below is the
6.40 oracle's own for the same two histograms: the posterior's mean is 0.5, 0.1 and 0.875 for the
three bins of the first fixture under Jeffreys' prior, and the posterior *mode* is ROOT's
``(a - 1) / (a + b - 2)`` held inside the unit interval - which is why a Beta(0.5, 5.5) bin reports
0, a Beta(4.5, 0.5) one reports 1, and a Beta(1, 1) one reports its mean. This engine used to fall
back to the mean wherever either shape was not above one, so every such bin differed from ROOT; the
mode is ROOT's rule now, measured against the oracle before it was written.

The rest is the guards the module needs and no test had reached: both ends of ``I_x(a, b)``, both
ends of its inverse, an empty bin's whole interval, a posterior with no shape at all, a prior given
cell by cell, a weighted fill, and each refusal in its own sentence.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot import Histogram, UnsupportedFeatureError
from xrdroot.efficiency import (
    BIN_PRIOR,
    POSTERIOR_MODE,
    SHORTEST_INTERVAL,
    USE_WEIGHTS,
    Efficiency,
    beta_quantile,
    regularized_beta,
)


def efficiency(pairs: list[tuple[int, int]], kind: str = "D", **members: object) -> Efficiency:
    """An efficiency whose bins hold ``(passed, tried)``, filled at each bin's centre."""
    passed = Histogram.book("passed", (len(pairs), 0, len(pairs)), kind=kind)
    total = Histogram.book("total", (len(pairs), 0, len(pairs)), kind=kind)
    for index, (got, tried) in enumerate(pairs):
        if tried:
            total.fill([index + 0.5] * tried)
        if got:
            passed.fill([index + 0.5] * got)
    made = Efficiency.from_histograms(passed, total, "eff")
    made.members.update(members)
    return made


def asking(made: Efficiency, bit: int) -> Efficiency:
    """The same object with one of ``TEfficiency``'s own bits set."""
    made.members["TNamed"]["fBits"] = int(made.members["TNamed"]["fBits"]) | bit
    return made


def test_the_incomplete_beta_is_an_end_of_the_unit_interval_outside_it():
    """``I_x(a, b)`` is 0 at and below zero and 1 at and above one, so a quantile asked for an
    impossible probability is answered without any arithmetic at all."""
    assert regularized_beta(0.0, 2.0, 3.0) == 0.0
    assert regularized_beta(-0.5, 2.0, 3.0) == 0.0
    assert regularized_beta(1.0, 2.0, 3.0) == 1.0
    assert regularized_beta(2.0, 2.0, 3.0) == 1.0
    assert regularized_beta(0.5, 2.0, 3.0) == pytest.approx(0.6875000000000002, rel=1e-15)


def test_a_beta_quantile_of_no_probability_is_an_end_of_the_support():
    """A probability of zero or less is the low end and one or more the high end, as
    ``ROOT::Math::beta_quantile`` answers them."""
    assert beta_quantile(0.0, 2.0, 3.0) == 0.0
    assert beta_quantile(-1.0, 2.0, 3.0) == 0.0
    assert beta_quantile(1.0, 2.0, 3.0) == 1.0
    assert beta_quantile(1.5, 2.0, 3.0) == 1.0


def test_a_beta_distribution_needs_both_of_its_shapes_above_zero():
    """A shape of zero or less is not a distribution, and the refusal names both shapes it was
    given rather than the one that is wrong."""
    with pytest.raises(ValueError, match=r"a Beta distribution needs both shapes above zero"):
        beta_quantile(0.5, 0.0, 3.0)
    with pytest.raises(ValueError, match=r"not \(2.0, -1.0\)"):
        beta_quantile(0.5, 2.0, -1.0)


def test_the_quantiles_are_mathmore_s_own_at_a_symmetric_and_at_a_lopsided_shape():
    """``ROOT::Math::beta_quantile`` for a symmetric Beta(2, 2) - whose median is a half - and for
    a Beta(0.5, 7), where a probability of a hundredth is a quantile of 1.16e-5 and the bisection
    has to halve a ratio rather than a difference to get there."""
    assert beta_quantile(0.05, 2.0, 2.0) == pytest.approx(0.13535036217158378, rel=1e-12)
    assert beta_quantile(0.3, 2.0, 2.0) == pytest.approx(0.3632574910905677, rel=1e-12)
    assert beta_quantile(0.5, 2.0, 2.0) == pytest.approx(0.5, rel=1e-12)
    assert beta_quantile(0.7, 2.0, 2.0) == pytest.approx(0.6367425089094323, rel=1e-12)
    assert beta_quantile(0.95, 2.0, 2.0) == pytest.approx(0.8646496378284161, rel=1e-12)
    assert beta_quantile(0.01, 0.5, 7.0) == pytest.approx(1.1628118498380533e-05, rel=1e-9)
    assert beta_quantile(0.2, 0.5, 7.0) == pytest.approx(0.004739839403163522, rel=1e-9)
    assert beta_quantile(0.9, 0.5, 7.0) == pytest.approx(0.1813925088434566, rel=1e-12)
    # the arcsine distribution's median is a half, and Newton's step lands on the bracket's own
    # midpoint there rather than on a ratio the bracket spans decades for
    assert beta_quantile(0.5, 0.5, 0.5) == pytest.approx(0.5, rel=1e-12)


def test_a_fraction_that_does_not_converge_says_so_rather_than_answering_quietly():
    """The continued fraction takes five hundred terms and no more, and a Beta with a million
    counts on each side needs more: ROOT answers 0.5 there, so this is a gap in this reader rather
    than a shape ROOT refuses, and the message says which call ran out of room.
    """
    with pytest.raises(ArithmeticError, match=r"the incomplete Beta function of \(1000000.0, "
                       r"1000000.0\) at 0.5 did not converge"):
        regularized_beta(0.5, 1e6, 1e6)
    assert regularized_beta(0.5, 1e5, 1e5) == pytest.approx(0.5, abs=1e-6)


def test_an_efficiency_says_its_class_its_shape_its_method_and_its_level():
    """``__repr__`` is the count of bins along each axis: one number for a line of bins and two for
    a plane, as the histograms it was filled into are shaped."""
    line = efficiency([(1, 2), (0, 4), (3, 3)])
    assert repr(line) == "<TEfficiency 'eff' of 3 bins, by clopper-pearson>"
    plane = Efficiency.book("plane", (2, 0, 1), (3, 0, 1))
    assert repr(plane) == "<TEfficiency 'plane' of 2 x 3 bins, by clopper-pearson>"
    assert plane.level == pytest.approx(0.682689492137, rel=1e-15)
    assert Efficiency.book("fixed", (2, 0, 1)).name == "fixed"


def test_the_bayesian_mean_is_the_oracle_s_for_all_three_priors():
    """ROOT's ``GetEfficiency`` under ``kBJeffrey``, ``kBUniform`` and ``kBBayesian`` for bins of
    1 of 2, 0 of 4 and 3 of 3: 0.5, 0.1 and 0.875 for the prior of a half, and 0.5, 0.16666 and
    0.8 for a flat one - the same three numbers for the third, whose prior is flat by default."""
    line = efficiency([(1, 2), (0, 4), (3, 3)])
    assert line.values(method="jeffreys").tolist() == [0.5, 0.1, 0.875]
    assert line.values(method="uniform").tolist() == [0.5, 0.16666666666666666, 0.8]
    assert line.values(method="bayesian").tolist() == [0.5, 0.16666666666666666, 0.8]
    assert line.values(method="clopper-pearson").tolist() == [0.5, 0.0, 1.0]


def test_the_posterior_mode_is_root_s_quotient_held_inside_the_interval():
    """A flat prior on bins of 4 of 7, 0 of 0 and 1 of 2: the oracle answers 0.5714285714285714 -
    four sevenths - and then a half twice, once because Beta(1, 1) has no mode other than its mean
    and once because that bin's mode is its mean as well."""
    flat = asking(efficiency([(4, 7), (0, 0), (1, 2)]), POSTERIOR_MODE)
    assert flat.values(method="bayesian").tolist() == [0.5714285714285714, 0.5, 0.5]


def test_the_posterior_mode_sits_on_the_end_a_lopsided_prior_puts_it_on():
    """Under Jeffreys' prior a bin of 0 of 1 asks for -0.5/0 and a bin of 2 of 2 for 1.5/0: the
    oracle answers 0 and 1, and the median-shaped bin in between answers a half."""
    jeffreys = asking(efficiency([(0, 1), (1, 2), (2, 2)], fStatisticOption=5), POSTERIOR_MODE)
    assert jeffreys.values().tolist() == [0.0, 0.5, 1.0]
    ends = asking(efficiency([(4, 4), (10, 10), (0, 5)], fStatisticOption=5), POSTERIOR_MODE)
    assert ends.values().tolist() == [1.0, 1.0, 0.0]


def test_a_prior_of_two_and_three_is_the_oracle_s_mode_and_mean():
    """``SetBetaAlpha(2)/SetBetaBeta(3)``: the mode of bins of 4 of 4, 10 of 10 and 0 of 5 is
    5/7, 11/13 and 1/8, and the mean of the same three is 2/3, 4/5 and 1/5 - ROOT's own."""
    prior = {"fStatisticOption": 7, "fBeta_alpha": 2.0, "fBeta_beta": 3.0}
    means = efficiency([(4, 4), (10, 10), (0, 5)], **prior)
    assert means.values().tolist() == [0.6666666666666666, 0.8, 0.2]
    modes = asking(efficiency([(4, 4), (10, 10), (0, 5)], **prior), POSTERIOR_MODE)
    assert modes.values().tolist() == [0.7142857142857143, 0.8461538461538461, 0.125]


def test_a_bin_nothing_was_tried_in_has_no_efficiency_and_the_whole_interval():
    """ROOT's ``GetEfficiency`` answers 0 for an empty bin, and the normal and Wilson intervals
    both answer the whole unit interval there rather than dividing by a count of zero."""
    empty = efficiency([(1, 2), (0, 0)])
    assert empty.values().tolist() == [0.5, 0.0]
    for method in ("normal", "wilson"):
        low, high = empty.intervals(method=method)
        assert (low[1], high[1]) == (0.0, 1.0)
    assert empty.intervals(method="normal")[0].tolist()[0] == pytest.approx(
        0.146446609406789, rel=1e-12
    )
    assert empty.intervals(method="wilson")[0].tolist()[0] == pytest.approx(
        0.21132486540522127, rel=1e-12
    )


def test_a_posterior_with_no_shape_is_no_interval_at_all():
    """A prior of Beta(0, 0) leaves a bin of one the shapes (1, 1) - an interval of the whole unit
    interval from the oracle's 0.15865525393149996 to 0.8413447460685 - and a bin of nothing the
    shape zero, where there is no interval to give and the whole unit interval is answered."""
    none = efficiency([(1, 2), (0, 4), (3, 3)], fBeta_alpha=0.0, fBeta_beta=0.0)
    low, high = none.intervals(method="bayesian")
    assert low.tolist() == pytest.approx([0.15865525393149996, 0.0, 0.0], rel=1e-9)
    assert high.tolist() == pytest.approx([0.8413447460685001, 1.0, 1.0], rel=1e-9)


def test_a_prior_given_one_cell_at_a_time_is_indexed_from_the_underflow():
    """``fBeta_bin_params`` holds a pair per cell in ROOT's flat numbering, which starts at the
    underflow bin: with (3, 1) for the underflow and (1, 5) for the first real bin, a bin of 1 of 2
    gets Beta(2, 6) and reports 0.25, the bin beside it the object's own prior and 0.16666, and the
    last 0.8."""
    pairs = [[3.0, 1.0], [1.0, 5.0]]
    made = asking(efficiency([(1, 2), (0, 4), (3, 3)], fBeta_bin_params=pairs), BIN_PRIOR)
    assert made.values(method="bayesian").tolist() == [0.25, 0.16666666666666666, 0.8]


def test_the_two_methods_this_reader_does_not_work_out_are_refused_by_name():
    """Feldman-Cousins needs the search this kit has no ordered belt for, and the mid-p interval
    the same; both refusals name the seven that are here."""
    line = efficiency([(1, 2), (0, 4), (3, 3)])
    for method in ("feldman-cousins", "mid-p"):
        with pytest.raises(UnsupportedFeatureError, match=rf"{method} intervals are not"):
            line.intervals(method=method)
    with pytest.raises(UnsupportedFeatureError, match="feldman-cousins intervals"):
        line.values(method="Feldman-Cousins")


def test_a_method_that_is_not_root_s_is_refused_with_the_ones_that_are():
    """A name outside ``EStatOption`` is a mistake rather than a gap, so it is a ``ValueError``
    listing every method ``EStatOption`` has."""
    line = efficiency([(1, 2)])
    with pytest.raises(ValueError, match=r"method='bootstrap' is not one of"):
        line.intervals(method="bootstrap")
    with pytest.raises(ValueError, match="mid-p"):
        line.values(method="bootstrap")


def test_a_confidence_level_is_a_fraction_of_one():
    """ROOT's level is ``fConfLevel``, a probability: zero and one are both outside it."""
    line = efficiency([(1, 2)])
    for level in (0.0, 1.5):
        with pytest.raises(ValueError, match=rf"between 0 and 1, not {level}"):
            line.intervals(level=level)
    low, high = line.intervals(level=0.95)
    assert low.tolist()[0] == pytest.approx(0.01257911709342505, rel=1e-9)
    assert high.tolist()[0] == pytest.approx(0.9874208829065749, rel=1e-9)


def test_the_shortest_interval_is_not_worked_out_here_and_the_central_one_is():
    """``kShortestInterval`` walks the posterior looking for the narrowest one, which this reader
    does not do; the refusal names the object and the interval that is here."""
    shortest = asking(efficiency([(1, 2), (0, 4), (3, 3)]), SHORTEST_INTERVAL)
    with pytest.raises(UnsupportedFeatureError, match="asks for the shortest Bayesian interval"):
        shortest.intervals(method="jeffreys")
    assert shortest.intervals(method="normal")[0].tolist()[0] == pytest.approx(
        0.146446609406789, rel=1e-12
    )


def test_a_weighted_efficiency_says_so_and_will_not_quote_its_own_columns():
    """A fill with a weight is ROOT's ``FillWeighted``: the object marks itself, both histograms
    keep the squares of their weights, and the interval is refused because ROOT's own is a normal
    approximation over sums this reader does not reproduce."""
    weighted = Efficiency.book("weighted", (2, 0, 2))
    weighted.fill([1, 1, 0, 0, 0, 0], [0.5, 0.5, 1.5, 1.5, 1.5, 1.5], weight=[0.5] * 6)
    assert weighted.members["TNamed"]["fBits"] & USE_WEIGHTS
    assert weighted.passed._sumw2() is not None and weighted.total._sumw2() is not None
    assert weighted.passed.values().tolist() == [1.0, 0.0]
    assert weighted.total.values().tolist() == [1.0, 2.0]
    with pytest.raises(UnsupportedFeatureError, match="was filled with weights"):
        weighted.values()


def test_a_histogram_of_floats_has_its_own_tolerance_for_counting_weights():
    """``TEfficiency::CheckWeights`` compares the sums of weights with the counts at 1e-5 for a
    ``TH1F`` and 1e-12 for a ``TH1D``, because a float's sums are only that exact: a float pair
    filled with unit weights is still an efficiency of counts."""
    passed = Histogram.book("sparse", (2, 0, 2), kind="F")
    total = Histogram.book("full", (2, 0, 2), kind="F")
    passed.fill([0.5, 0.5], weight=[1.0, 1.0])
    total.fill([0.5, 0.5, 0.5], weight=[1.0, 1.0, 1.0])
    passed.sumw2()
    total.sumw2()
    counts = Efficiency.from_histograms(passed, total, "floaty")
    assert not counts.members["TNamed"]["fBits"] & USE_WEIGHTS
    assert counts.values().tolist() == [2 / 3, 0.0]
    assert math.isclose(sum(counts.values().tolist()), 2 / 3, rel_tol=1e-15)
    # a weight that is no count is what the check is for, and it marks the object weighted
    half = Histogram.book("half", (2, 0, 2), kind="F")
    whole = Histogram.book("whole", (2, 0, 2), kind="F")
    half.fill([0.5], weight=[0.5])
    whole.fill([0.5], weight=[2.0])
    half.sumw2()
    whole.sumw2()
    weighted = Efficiency.from_histograms(half, whole, "weighted")
    assert weighted.members["TNamed"]["fBits"] & USE_WEIGHTS


def test_a_two_dimensional_efficiency_answers_every_cell():
    """The interval is worked out cell by cell in the flat order the histograms are laid out in,
    and comes back in the shape they are binned in."""
    plane = Efficiency.book("plane", (2, 0, 2), (2, 0, 2))
    plane.fill([1, 0, 1, 1], [0.5, 1.5, 0.5, 1.5], [0.5, 0.5, 1.5, 1.5])
    assert plane.values().tolist() == [[1.0, 1.0], [0.0, 1.0]]
    low, high = plane.intervals()
    assert low.shape == high.shape == np.asarray(plane.values()).shape
    assert (low <= np.asarray(plane.values())).all()
    assert (np.asarray(plane.values()) <= high).all()
