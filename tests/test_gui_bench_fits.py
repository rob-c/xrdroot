"""Fitting a function to bins: the seed, the bounds, the refusals and the side-band estimate.

Everything here is checked against data whose answer is known before the fit is made - a
Gaussian generated at 5.0 with a width of 0.25 on an exponential background - so a test that
passes says the fitter found what was put there, and a test that fails says which of the three
things a fit needs (a seed, a bound, a refusal) went wrong. The reasons are checked word for
word, because a refusal is the whole of what a reader is told.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np
import pytest

from xrdroot.gui.bench import _fits, _format, functions

#: Where the generated peak is, how wide, and how many entries it is made of.
MEAN, SIGMA, YIELD = 5.0, 0.25, 3_000.0

#: The binning every test starts from: fine enough that a 0.25-wide peak is not one bin.
BINS = 200

#: The range the bins cover: wide enough that the background under the peak is fitted as well.
LOW, HIGH = 0.0, 20.0


@pytest.fixture(autouse=True)
def _time_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every fit here is given the time it needs, because what it found is what is being tested.

    A fit taking more than a quarter of a second of this process's CPU time is refused as "does
    not fit", which is the right rule for a window and the wrong one for a test: that same fit
    runs several times slower on a machine with a hundred other builds on it. The budget itself
    is checked by ``test_a_fit_that_takes_longer_than_a_quarter_of_a_second_is_not_shown``,
    which makes the clock slow on purpose rather than waiting for a slow machine.
    """
    monkeypatch.setattr(_fits, "CLOCK", lambda: 0.0)


def _bins(peak: bool = True, background: float = 200.0) -> tuple[np.ndarray, np.ndarray]:
    """A histogram of a Gaussian on an exponential background, or of the background alone.

    Written from a fixed generator, so the numbers a test checks are the same numbers every
    time: ``peak = False`` is the same background without the resonance, which is what a fit
    that must fail is fitted to.
    """
    rng = np.random.default_rng(11)
    edges = np.linspace(LOW, HIGH, BINS + 1)
    centres = (edges[:-1] + edges[1:]) / 2
    shape = background * np.exp(-0.35 * centres)
    counts = shape + (rng.normal(0.0, np.sqrt(np.maximum(shape, 1e-9))) if not peak else 0.0)
    if peak:
        counts = counts + YIELD * np.exp(-0.5 * ((centres - MEAN) / SIGMA) ** 2) / (
            SIGMA * math.sqrt(2 * math.pi) * BINS / (HIGH - LOW)
        )
    return edges, np.round(counts)


def _slotted(text: str) -> tuple[tuple[str, str, int], ...]:
    """What :func:`_fits._slotted` says of a formula written as text, its terms and all."""
    return _fits._slotted(functions.terms_of(text) or ())


def _fitted(model: str = "gaus(0)+expo(3)", **kwargs: Any) -> _fits.Attempt:
    """One fit of the generated bins, with the parameters a test may change."""
    edges, counts = _bins(peak=kwargs.pop("peak", True))
    span = kwargs.pop("span", (LOW, HIGH))
    regions = kwargs.pop("regions", None)
    occupied = kwargs.pop("occupied", (float(LOW), float(HIGH)))
    return _fits.attempt("m", edges, counts, span, regions, model, occupied)


def test_a_peak_on_a_background_is_found_where_it_was_generated() -> None:
    """The whole fit, against numbers known before it was made."""
    found = _fitted()
    assert found.ok and found.name == "Gaussian"
    assert found.value("p1") == pytest.approx(MEAN, abs=0.02)
    assert found.value("p2") == pytest.approx(SIGMA, rel=0.15)
    assert found.entries == pytest.approx(YIELD, rel=0.1)
    assert found.ndf > 0 and found.chi2 / found.ndf < 2.0
    assert 0.0 < found.prob <= 1.0


def test_the_seed_a_fit_was_given_is_part_of_its_answer() -> None:
    """A fit's answer depends on its start, so the start is recorded with the answer."""
    found = _fitted()
    assert found.started is not None and len(found.started) == 5
    assert found.started[1] == pytest.approx(MEAN, abs=0.2)
    assert found.bounds is not None and found.bounds[1] == (LOW, HIGH)


def test_the_parameters_are_named_as_root_names_them() -> None:
    """``p0`` to ``p4`` for a sum, in ROOT's order, and every one of them in the answer."""
    found = _fitted()
    names = [one.name for one in found.parameters]
    assert names == ["p0", "p1", "p2", "p3", "p4"]
    assert list(found.summary()) == [
        "p0", "p1", "p2", "p3", "p4", "chi2", "ndf", "chi2/ndf", "prob", _format.ENTRIES
    ]  # fmt: skip


def test_every_parameter_is_a_row_under_the_shape_s_word_and_root_s_number() -> None:
    """The note's result card: ``Mean (p1)`` in a sum, and ``Mean`` for a shape fitted alone.

    ROOT names a shape's parameters and numbers a sum's, so a card that said only one of the two
    would either hide the number the macro and ROOT's printout use or hide the word a reader
    looks for. The peak's ``Constant`` is one of the rows - its height is a number the fit found
    like any other - and a polynomial's or a Breit-Wigner's parameters are the ``p0``… ROOT only
    ever numbers.
    """
    found = _fitted()
    rows = dict(found.rows())
    assert [name for name, _ in found.rows()][:5] == [
        "Constant (p0)", "Mean (p1)", "Sigma (p2)", "Constant (p3)", "Slope (p4)"
    ]  # fmt: skip
    assert rows["Constant (p0)"].startswith(f"{found.value('p0'):.6g} ± ")
    assert rows["Mean (p1)"].startswith(f"{found.value('p1'):.6g} ± ")
    assert list(_fitted("gaus").labels().values()) == ["Constant", "Mean", "Sigma"]
    assert list(_fitted("pol2").labels().values()) == ["p0", "p1", "p2"]
    assert list(_fitted("breitwigner").labels().values()) == ["p0", "p1", "p2"]


def test_a_single_shape_is_named_and_a_sum_is_numbered_as_root_does_it() -> None:
    """ROOT names a shape's own parameters and numbers the parameters of a sum.

    The names a card lists come from the explorer's table, which is where ROOT's answer is
    written down; ROOT itself answers ``Constant``, ``Mean``, ``Sigma`` for ``gaus`` and
    ``p0`` to ``p4`` for ``gaus(0)+pol1(3)``, and a formula a reader typed is not the table's
    to name at all. Each name travels with the slot ROOT keeps it in, which is where its term
    was written and not the row's place: ``gaus(0)+pol2(5)`` reaches p5 to p7.
    """
    assert _slotted("gaus") == (
        ("Constant", "Constant", 0), ("Mean", "Mean", 1), ("Sigma", "Sigma", 2),
    )  # fmt: skip
    assert _slotted("breitwigner") == (("p0", "p0", 0), ("p1", "p1", 1), ("p2", "p2", 2))
    assert _slotted("gaus(0)+pol1(3)") == (
        ("Constant", "p0", 0), ("Mean", "p1", 1), ("Sigma", "p2", 2),
        ("p0", "p3", 3), ("p1", "p4", 4),
    )  # fmt: skip
    assert [root for _, root, _ in _slotted("gaus(0)+pol2(5)")] == [
        "p0", "p1", "p2", "p5", "p6", "p7"
    ]  # fmt: skip
    assert _slotted("[0]*exp(-x/[1])") == ()


def test_a_sum_numbered_past_three_names_its_rows_at_the_term_s_own_offset() -> None:
    """A parabola written at five is the parabola ROOT calls p5, p6 and p7, bracket and all.

    The numbers step where the terms step, so a card of ``gaus(0)+pol2(5)`` reads ``p0 (p5)``
    and not ``p0 (p3)`` - which would be a number the macro and ROOT's printout never say for
    that coefficient, because ROOT leaves p3 and p4 empty and the fit cannot determine them.
    """
    made = _fits.Attempt(
        name="Gaussian", formula="gaus(0)+pol2(5)", ok=True, peak=True,
        parameters=tuple(_fits.Parameter(f"p{at}", float(at), 0.1)
                         for at in (0, 1, 2, 5, 6, 7)),
    )  # fmt: skip
    assert list(made.labels().values()) == [
        "Constant (p0)", "Mean (p1)", "Sigma (p2)", "p0 (p5)", "p1 (p6)", "p2 (p7)",
    ]  # fmt: skip
    assert [name for name, _ in made.rows()][:6] == list(made.labels().values())


def test_a_breit_wigner_is_listed_under_the_names_root_gives_it() -> None:
    """``p0``, ``p1``, ``p2``: ROOT 6.40.04 numbers this shape, and the card says what ROOT says."""
    found = _fitted("breitwigner")
    assert found.ok
    assert [one.name for one in found.parameters] == ["p0", "p1", "p2"]


def test_a_gaussian_alone_answers_with_its_own_three_numbers() -> None:
    """A bare peak has no background, so nothing follows its three in the table."""
    found = _fitted("gaus")
    assert found.ok
    assert [one.name for one in found.parameters] == ["Constant", "Mean", "Sigma"]
    assert found.summary()[_format.ENTRIES] == pytest.approx(found.entries)


def test_a_smooth_function_is_left_to_root_and_solved_exactly() -> None:
    """A line is linear in its parameters, so ROOT solves it and there is nothing to seed."""
    found = _fitted("pol1")
    assert found.ok and found.started is None and found.bounds is None
    assert not found.peak and found.entries == 0.0


def test_a_bin_holding_nothing_takes_no_part_in_the_fit() -> None:
    """ROOT's own rule: an empty bin has no error to weigh it with.

    The one bin below a column's hard edge holds a handful of entries where the model says
    thousands, and fitting it is what gives a mean of 3.4 for a peak at 5.0 - so the bins the
    fit is made to stop where the entries stop.
    """
    edges = np.linspace(0.0, 20.0, 11)
    counts = np.array([0.0, 0.0, 5.0, 400.0, 40.0, 30.0, 20.0, 12.0, 8.0, 5.0])
    found = _fits.attempt("m", edges, counts, (0.0, 20.0), None, "expo", (1.0, 20.0))
    assert found.ok
    assert found.fitted is not None and not found.fitted[0] and not found.fitted[1]


def test_a_range_with_no_bin_in_it_is_a_sentence() -> None:
    """Nothing to fit is not a fit of nothing: it is the one reason a reader can act on."""
    edges, counts = _bins()
    found = _fits.attempt("m", edges, counts, (100.0, 200.0), None, "expo", None)
    assert not found.ok and found.reason == _fits.NOTHING


def test_fewer_bins_than_parameters_is_a_sentence() -> None:
    """Three bins cannot hold five parameters, and the answer says what to do about it."""
    edges = np.linspace(4.0, 6.0, 4)
    counts = np.array([10.0, 40.0, 20.0])
    found = _fits.attempt("m", edges, counts, (4.0, 6.0), None, "gaus(0)+expo(3)", None)
    assert not found.ok and found.reason == _fits.TOO_FEW


def test_a_fit_that_takes_longer_than_a_quarter_of_a_second_is_not_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A panel of nine tiles that holds the window is the fault the panels were built to remove."""
    ticks = iter([0.0, _fits.BUDGET + 0.01])
    monkeypatch.setattr(_fits, "CLOCK", lambda: next(ticks))
    assert _fitted().reason == _fits.TOO_SLOW


def test_a_fit_whose_covariance_is_not_valid_is_not_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A minimum the minimiser does not believe is not a number a reader may be shown."""

    class Doubted:
        valid, status, parameters, errors = False, 0, [1.0, 2.0, 3.0], [0.1, 0.1, 0.1]
        chi2, ndf, prob, covariance, parameter_names = 0.0, 0, 0.0, None, ("a", "b", "c")

    assert _fits._doubted(None, Doubted(), (0.0, 1.0), None) == _fits.NO_SETTLE


def test_a_peak_with_no_height_or_no_width_is_not_shown() -> None:
    """A Gaussian of nought is not a peak, and a negative width is not a width."""
    assert _fits._peak_doubt([0.0, 5.0, 0.3], 0.0) == _fits.NO_PEAK
    assert _fits._peak_doubt([10.0, 5.0, -0.3], 0.0) == _fits.NO_PEAK
    assert _fits._peak_doubt([10.0, 5.0, 0.3], 0.4) == _fits.NARROW
    assert _fits._peak_doubt([10.0, 5.0, 0.3], 0.1) == ""


def test_a_parameter_that_ends_on_a_bound_is_not_shown() -> None:
    """A mean on the edge of the range is the fit saying the peak is not in it."""
    limits = [(0.0, 100.0), (0.0, 20.0), (0.1, 19.9)]
    assert _fits._bound_doubt([10.0, 0.0, 0.3], (0.0, 20.0), limits, 2) == _fits.ON_A_LIMIT
    assert _fits._bound_doubt([10.0, 5.0, 0.1], (0.0, 20.0), limits, 2) == _fits.NARROW
    assert _fits._bound_doubt([10.0, 5.0, 0.3], (0.0, 20.0), limits, 2) == ""
    assert _fits._bound_doubt([10.0, 5.0, 0.3], (0.0, 20.0), None, 2) == ""


def test_an_error_wider_than_the_range_is_not_shown() -> None:
    """A width known to within more than the axis is a width the bins do not determine."""

    class Wide:
        errors, parameters = [1e-9, 30.0, 0.1], [1.0, 5.0, 0.3]
        valid, status, parameter_names = True, 0, ("Constant", "Mean", "Sigma")
        chi2, ndf, prob, covariance = 1.0, 1, 0.5, np.zeros((3, 3))

    gaussian = functions.shape_of("Gaussian")
    assert _fits._doubted(gaussian, Wide(), (0.0, 20.0), None) == _fits.BAD_ERROR
    Wide.errors = [1e-9, float("nan"), 0.1]
    assert _fits._doubted(gaussian, Wide(), (0.0, 20.0), None) == _fits.BAD_ERROR
    Wide.errors = [1e-9, 0.01, 0.1]
    assert _fits._doubted(gaussian, Wide(), (0.0, 20.0), None) == ""


def test_a_fit_of_a_formula_the_table_does_not_hold_is_left_to_root() -> None:
    """A reader who types a formula knows what it takes, so nothing is seeded or bounded.

    Nor is it spelled for them: the table has no name for a typed formula's parameters, so its
    rows keep whatever names ``TF1`` gave them and carry no second number beside them.
    """
    found = _fitted("[0]+[1]*x")
    assert found.ok and found.started is None
    assert found.name == "[0]+[1]*x"
    assert found.labels() == {}
    assert [name for name, _ in found.rows()] == [
        "p0", "p1", "chi2", "ndf", "chi2/ndf", "prob"
    ]  # fmt: skip


def test_a_model_the_engine_refuses_is_a_sentence_and_not_a_crash() -> None:
    """A formula that does not read arrives as one reason, like every other mistake."""
    found = _fitted("[0]*nonsense(x)")
    assert not found.ok and found.reason


def test_the_window_a_click_opens_is_two_and_a_half_widths_at_half_maximum_each_way() -> None:
    """A clicked peak is fitted over the peak and its tails, and never past the next peak."""
    edges, counts = _bins()
    centres = (edges[:-1] + edges[1:]) / 2
    low, high = _fits.peak_window(centres, counts, MEAN)
    width = (high - low) / (2 * _fits.WINDOW)
    assert width == pytest.approx(SIGMA * 2 * math.sqrt(2 * math.log(2)), rel=0.25)
    assert low < MEAN < high


def test_a_click_that_is_not_on_a_peak_opens_no_window() -> None:
    """A plateau, a shoulder and an empty axis are all refused in one sentence."""
    counts = np.array([5.0, 5.0, 5.0, 5.0, 5.0])
    with pytest.raises(ValueError, match="no peak stands there"):
        _fits.peak_window(np.arange(5.0), counts, 2.0)
    with pytest.raises(ValueError, match="no peak stands there"):
        _fits.peak_window(np.arange(5.0), np.zeros(5), 2.0)


def test_a_climb_that_never_turns_finds_no_peak_at_all() -> None:
    """A rising slope is a shoulder: a window round it would be a window fitted to nothing."""
    assert _fits._climbed(np.array([1.0, 2.0, 3.0, 4.0, 5.0]), 0, 5) is None


def test_a_peak_is_its_two_feet_and_its_top() -> None:
    """The feet are where the content stops falling either side, however steep the climb was."""
    counts = np.array([9.0, 5.0, 4.0, 8.0, 20.0, 8.0, 4.0, 5.0, 9.0])
    assert _fits._climbed(counts, 3, 8) == (2, 6, 4)
    assert _fits._climbed(counts, 4, 8) == (2, 6, 4)


def test_a_column_read_as_values_is_counted_into_its_bins() -> None:
    """A gap's observed count comes from the entries already in hand, not from a new pass."""
    edges = np.array([0.0, 1.0, 2.0, 3.0])
    assert list(_fits.measured(np.array([0.5, 0.5, 1.5, 9.0]), edges)) == [2, 1, 0]


def test_where_the_entries_are_is_the_span_they_occupy() -> None:
    """An axis rounded out past the data is not where the data is."""
    assert _fits.occupied_span(np.array([1.0, 5.0, float("nan")])) == (1.0, 5.0)
    assert _fits.occupied_span(np.array([float("nan")])) is None


def test_a_fit_is_made_over_the_entries_own_span_and_says_so() -> None:
    """The range is narrowed where the entries are, which is the range the macro hands ROOT.

    An axis rounded out to 0 and 20 for a column that starts at 1.0 is padded, and the padding
    holds a handful of entries the model is then asked to describe: the answer reports the span
    it was really fitted in so that a replayed macro fits the same bins and finds the same mean.
    """
    assert _fits.fitted_span((0.0, 20.0), (1.0, 19.0)) == (1.0, 19.0)
    assert _fits.fitted_span((2.0, 8.0), (1.0, 19.0)) == (2.0, 8.0)
    assert _fits.fitted_span((0.0, 20.0), None) == (0.0, 20.0)
    assert _fits.fitted_span((0.0, 20.0), (5.0, 5.0)) == (0.0, 20.0)
    assert _fits.fitted_span((0.0, 20.0), (30.0, 40.0)) == (0.0, 20.0)
    found = _fitted(occupied=(1.0, 19.0))
    assert found.ok and found.span == (1.0, 19.0)


def test_every_fit_carries_the_preview_curve_a_tile_is_drawn_from() -> None:
    """A tile is a thumbnail with its function over it, so the function comes back as a curve.

    The curve is a preview - nothing has been kept - and it carries the regions it was fitted in,
    so that a face draws it dashed across the gap between two side bands where it is a
    prediction. A refused fit has no curve at all, because it has no numbers to draw.
    """
    found = _fitted(regions=((0.0, 4.0), (6.0, 20.0)))
    assert found.ok and found.curve is not None
    assert found.curve.preview and found.curve.ranges == ((0.0, 4.0), (6.0, 20.0))
    assert found.curve.label == "Gaussian" and len(found.curve.x) == len(found.curve.y) > 0
    refused = _fits.attempt("m", np.linspace(4.0, 6.0, 4), np.array([10.0, 40.0, 20.0]),
                            (4.0, 6.0), None, "gaus(0)+expo(3)", None)  # fmt: skip
    assert not refused.ok and refused.curve is None


def test_the_side_band_estimate_is_what_the_fit_says_less_what_is_there() -> None:
    """The background's error comes from the fit's covariance and the signal's from both.

    The variance of an integral is the integral's gradient times the covariance, so the error
    on the background is a number the fit itself determines - which is what the result card's
    ``+- 59`` is and what the note's ``signal 28,353 +- 200`` is made of.
    """
    found = _fitted(regions=((0.0, 4.0), (6.0, 20.0)))
    assert found.ok
    estimates = _fits.estimates(found, ((0.0, 4.0), (6.0, 20.0)), lambda low, high: 900, 0.1)
    assert len(estimates) == 1
    gap = estimates[0]
    assert (gap.low, gap.high) == (4.0, 6.0)
    assert gap.background > 0 and gap.background_error > 0
    assert gap.signal == pytest.approx(900 - gap.background)
    assert gap.signal_error == pytest.approx(
        math.sqrt(gap.background_error**2 + 900), rel=1e-12
    )


def test_a_gap_between_bands_that_touch_is_no_gap() -> None:
    """Two bands that meet have nothing between them, so no estimate is made of it."""
    found = _fitted()
    assert _fits.estimates(found, ((0.0, 4.0), (4.0, 8.0)), lambda low, high: 0, 0.1) == ()


def test_a_fit_that_was_refused_has_no_estimate_to_give() -> None:
    """A refused fit's numbers appear nowhere, and an estimate is a number."""
    refused = _fits.Attempt(name="x", formula="x", ok=False)
    assert _fits.estimates(refused, ((0.0, 1.0), (2.0, 3.0)), lambda low, high: 0, 0.1) == ()
    assert _fits.estimates(_fitted(), ((0.0, 1.0), (2.0, 3.0)), lambda low, high: 0, 0.0) == ()


def test_a_good_fit_of_a_poor_model_says_so_rather_than_refusing() -> None:
    """A line under a falling background is a bad description, and that is a number too."""
    found = _fitted("pol1")
    assert found.ok and found.poor
    assert found.ndf > 0 and found.chi2 / found.ndf > 3.0


# -- the branches a fit of real bins cannot reach --------------------------------------------

#: What a peak at 5.0 on a falling background looks like before any fit touches it: the bins a
#: refusal is tested on, written out so a test says which branch of a doubt it is asking about.
SIMPLE = np.linspace(0.0, 20.0, 41)


class _Made:
    """A fit result standing in for the engine's, so that one doubt can be asked on its own."""

    valid, status = True, 0
    parameters: ClassVar[list[float]] = [10.0, 5.0, 0.3, 1.0, -0.1]
    errors: ClassVar[list[float]] = [1.0, 0.01, 0.01, 0.01, 0.001]
    parameter_names = ("p0", "p1", "p2", "p3", "p4")
    chi2, ndf, prob, covariance = 10.0, 20, 0.5, np.zeros((5, 5))
    function = None


class _Spread:
    """An engine's answer whose parameter in slot *n* holds *n*, so a card's reading is visible.

    Eight slots is what ``gaus(0)+pol2(5)`` asks a ``TF1`` for: the peak's three, two no term
    touches, and the parabola's three from five onwards.
    """

    parameter_names = tuple(f"p{at}" for at in range(8))
    parameters: ClassVar[list[float]] = [float(at) for at in range(8)]
    errors: ClassVar[list[float]] = [0.1] * 8


#: The eight slots of ``gaus(0)+pol2(5)``, as the engine answers them.
_SPREAD = _Spread()


def test_a_number_the_table_does_not_name_is_not_a_number_the_fit_found() -> None:
    """Asking a fit for a parameter it has not got is ``nan`` and not a crash: a card may ask."""
    found = _fitted()
    assert math.isnan(found.value("nonsense")) and math.isnan(found.error("nonsense"))
    assert found.error("p1") > 0


def test_the_numbers_a_sum_lists_come_from_the_slots_its_terms_reach() -> None:
    """A hole in ROOT's numbering is a parameter no term touches, and no row of the card.

    ``gaus(0)+pol2(5)`` hands the engine eight slots and determines six: p3 and p4 appear in
    no term, so the value in them is whatever the minimiser left there and its error is the
    one a parameter nothing depends on gets. Listing the first six slots instead would print
    an empty slot under the name of a real coefficient - so the rows are read off the slots
    the terms reach, and a term reaching past what the engine answered with keeps what it has.
    """
    assert [one.name for one in _fits._named(_SPREAD, "gaus(0)+pol2(5)")] == [
        "p0", "p1", "p2", "p5", "p6", "p7"
    ]  # fmt: skip
    assert [one.value for one in _fits._named(_SPREAD, "gaus(0)+pol2(5)")] == [
        0.0, 1.0, 2.0, 5.0, 6.0, 7.0
    ]  # fmt: skip
    assert [one.name for one in _fits._named(_Made(), "gaus(0)+pol1(3)")] == [
        "p0", "p1", "p2", "p3", "p4"
    ]  # fmt: skip
    assert [one.name for one in _fits._named(_Made(), "gaus(0)+pol2(5)")] == [
        "p0", "p1", "p2"
    ]  # fmt: skip


def test_a_smooth_fit_answers_with_its_parameters_and_no_peak() -> None:
    """A line has no mean to report, so nothing is invented for it: its own names, and the rest."""
    answer = _fitted("pol2").summary()
    assert list(answer) == ["p0", "p1", "p2", "chi2", "ndf", "chi2/ndf", "prob"]


def test_a_fit_with_no_degrees_of_freedom_left_reports_no_ratio() -> None:
    """A chi-square over no degrees of freedom is not a chi-square per degree of freedom."""
    made = _fits.Attempt(
        name="Gaussian", formula="gaus", ok=True, peak=True, chi2=1.0, ndf=0,
        parameters=(_fits.Parameter("p0", 1.0, 0.1), _fits.Parameter("p1", 5.0, 0.1),
                    _fits.Parameter("p2", 0.3, 0.1)),
    )  # fmt: skip
    assert "chi2/ndf" not in made.summary() and not made.poor


def test_a_formula_that_asks_for_no_parameters_at_all_is_a_sentence() -> None:
    """``x`` is a formula and not a model: a fit is of parameters and there are none."""
    edges, counts = _bins()
    found = _fits.attempt("m", edges, counts, (0.0, 20.0), None, "x", (0.0, 20.0))
    assert not found.ok and "no parameters" in found.reason


def test_a_peak_that_ends_on_a_bound_is_refused_by_the_fit_that_made_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The refusal is the fit's own, not the caller's: ``_judged`` says so and nothing is kept."""
    refused = _fits._judged(
        "gaus(0)+pol1(3)", functions.shape_of("Gaussian"), _Made(), (0.0, 20.0),
        np.ones(len(SIMPLE), dtype=bool), None, 0.1, "pol1", None,
    )  # fmt: skip
    assert refused.ok, "a peak inside its bounds is shown"
    _Made.parameters = [10.0, 0.0, 0.3, 1.0, -0.1]
    _Made.errors = [1.0, 0.01, 0.01, 0.01, 0.001]
    try:
        pinned = _fits._judged(
            "gaus(0)+pol1(3)", functions.shape_of("Gaussian"), _Made(), (0.0, 20.0),
            np.ones(len(SIMPLE), dtype=bool), [(0.0, 100.0), (0.0, 20.0), (0.05, 20.0)],
            0.1, "pol1", None,
        )  # fmt: skip
    finally:
        _Made.parameters = [10.0, 5.0, 0.3, 1.0, -0.1]
    assert not pinned.ok and pinned.reason == _fits.ON_A_LIMIT


def test_a_second_background_fit_with_no_bins_left_of_it_keeps_the_first_seed() -> None:
    """A range whose bins all lie within three sigma of the peak has no tail to fit."""
    edges, counts = _bins()
    centres = (edges[:-1] + edges[1:]) / 2
    inside = np.ones(len(counts), dtype=bool)
    first = (400.0, 5.0, 0.05)
    seeds, whole = _fits._again(
        functions.shape_of("Exponential"), centres, counts,
        np.zeros(len(counts), dtype=bool), inside, (4.0, 6.0), 0.1, first, None,
    )  # fmt: skip
    assert seeds == first and whole is None


def test_a_background_with_too_few_bins_to_be_fitted_is_no_background() -> None:
    """Two bins cannot hold an exponential, and a seed is better absent than invented."""
    counts = np.array([5.0, 4.0, 0.0, 3.0])
    assert _fits._background_fit(
        functions.shape_of("Exponential"), np.arange(4.0), counts, np.zeros(4, dtype=bool)
    ) is None
    assert _fits._background_fit(
        None, np.arange(4.0), counts, np.ones(4, dtype=bool)
    ) is None


def test_a_peak_whose_excess_never_falls_to_half_is_a_tenth_of_the_range_wide() -> None:
    """A plateau has no width, and a tenth of the range is the order of any peak it could hold."""
    centres, excess = np.arange(5.0), np.array([1.0, 1.0, 3.0, 1.0, 1.0])
    height, mean, sigma = _fits._peak_seed(
        centres, excess, np.ones(5, dtype=bool), (0.0, 5.0), 1.0
    )
    assert mean == pytest.approx(0.0) and height > 1.0
    assert sigma == pytest.approx(0.5)


def test_a_crossing_that_is_not_in_the_values_is_no_crossing() -> None:
    """Values that never reach the half way mark have no width to read off them."""
    assert _fits._crossing(np.arange(4.0), np.array([1.0, 2.0, 3.0, 4.0]), 0.5) is None


def test_a_clicked_window_that_has_no_crossing_is_refused() -> None:
    """A peak whose feet are level with its top has no full width at half maximum to report."""
    counts = np.array([0.0, 0.0, 10.0, 10.0, 0.0, 0.0])
    centres = np.arange(6.0)
    with pytest.raises(ValueError, match="no peak stands there"):
        _fits.peak_window(centres, counts, 2.0)


def test_the_tallest_of_a_short_list_is_the_first_of_the_tallest() -> None:
    """``_tallest`` is ``argmax`` in a list's terms, and ties go to the first like ``argmax``."""
    assert _fits._tallest(np.array([1.0, 7.0, 7.0, 2.0])) == 1


def test_a_climb_stops_at_the_axis_end_it_runs_into() -> None:
    """An axis end is not a neighbour: a climb that reaches one has nowhere left to go."""
    counts = np.array([1.0, 2.0, 3.0])
    assert _fits._summit(counts, 2, 5) == 2
    assert _fits._summit(counts, 0, 5) == 2
    assert _fits._beside(counts, 0, 0, 0, 1) == (-np.inf, 2.0)


def test_an_integral_with_no_covariance_has_no_error() -> None:
    """A fit whose covariance is missing cannot say how sure it is, and says nothing."""
    assert _fits._integral_error(_fits.Attempt(name="x", formula="x", ok=True), 0.0, 1.0) == 0.0


def test_a_peak_with_no_height_is_refused_before_any_bound_is_asked_about() -> None:
    """A Gaussian of nought is told in its own words, which is better advice than a bound's."""
    assert _fits._pinned(None, _Made(), (0.0, 20.0), None) == ""
    _Made.parameters = [0.0, 5.0, 0.3, 1.0, -0.1]
    try:
        assert _fits._pinned(
            functions.shape_of("Gaussian"), _Made(), (0.0, 20.0), None
        ) == _fits.NO_PEAK
    finally:
        _Made.parameters = [10.0, 5.0, 0.3, 1.0, -0.1]


def test_a_clicked_peak_whose_feet_never_fall_to_half_has_no_window() -> None:
    """A top standing on a slope that never reaches half its height has no width to measure."""
    counts = np.array([0.0, 100.0, 60.0, 70.0, 80.0])
    with pytest.raises(ValueError, match="no peak stands there"):
        _fits.peak_window(np.arange(5.0), counts, 1.0)


def test_a_climb_that_spends_its_whole_reach_still_finds_its_best_bin() -> None:
    """A reach is a number of steps, and a climb that uses all of them is still a climb."""
    assert _fits._summit(np.array([1.0, 2.0, 3.0]), 0, 1) == 1
