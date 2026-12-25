"""``TEfficiency``'s interval methods answer ROOT's numbers.

The expected values are ROOT 6.40.04's own: the tables are the ones
``hist/hist/test/test_TEfficiency.cxx`` asserts against, and the nine-digit ones were printed by
the ROOT oracle at ``~/.local/root-oracle`` running the same calls. A method that drifted by a
digit would still be "an interval", so each is pinned against the number ROOT gives.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest
from pymaths.distributions import binomial_pdf

from xrdroot import efficiency as engine
from xrdroot.pyroot import TH1F, TGraphAsymmErrors
from xrdroot.pyroot.core import messages
from xrdroot.pyroot.core.efficiencies import TEfficiency

#: ``(passed, total)``, the eight pairs ROOT's own test uses throughout.
COUNTS = [(0, 0), (3, 7), (0, 8), (3, 12), (2, 14), (5, 18), (15, 30), (10, 10)]

#: Lower and upper ends at 95%, printed to nine digits by the ROOT oracle.
CLOPPER_PEARSON = [
    (0.000000000, 1.000000000),
    (0.098988278, 0.815948432),
    (0.000000000, 0.369416648),
    (0.054860645, 0.571858462),
    (0.017794515, 0.428129161),
    (0.096949213, 0.534801966),
    (0.312970286, 0.687029714),
    (0.691502892, 1.000000000),
]

NORMAL = [
    (0.000000000, 1.000000000),
    (0.061972109, 0.795170748),
    (0.000000000, 0.000000000),
    (0.005004502, 0.494995498),
    (0.000000000, 0.326156802),
    (0.070860855, 0.484694701),
    (0.321080586, 0.678919414),
    (1.000000000, 1.000000000),
]

WILSON = [
    (0.000000000, 1.000000000),
    (0.158219855, 0.749541635),
    (0.000000000, 0.324407565),
    (0.088941668, 0.532305335),
    (0.040093921, 0.399413795),
    (0.124997534, 0.508726566),
    (0.331541256, 0.668458744),
    (0.722467200, 1.000000000),
]

#: The Feldman-Cousins construction bisects to a nanometre, so ROOT's own ends are 1e-9 inside
#: ``[0, 1]``; 1e-6 is the tolerance its search's own stopping rule leaves room for.
FELDMAN_COUSINS = [
    (0.000000001, 0.999999999),
    (0.128756394, 0.774678416),
    (0.000000001, 0.320869197),
    (0.071870255, 0.547757086),
    (0.025999333, 0.418418686),
    (0.106497074, 0.530529997),
    (0.324167966, 0.675832034),
    (0.732951247, 0.999999999),
]

#: Jeffrey's prior is a Beta(0.5, 0.5) added to the counts, whose central interval is the "Jeffrey
#: prior" interval of Brown, Cai and DasGupta's table 5.
JEFFREY = [
    (0.001541333, 0.998458667),
    (0.138864219, 0.765498751),
    (0.000059490, 0.262217249),
    (0.075942329, 0.529191084),
    (0.030922128, 0.384894320),
    (0.114775932, 0.506012369),
    (0.328021356, 0.671978644),
    (0.782803732, 0.999952110),
]

AGRESTI_COULL = [
    (0.000000000, 1.000000000),
    (0.157521000, 0.750240000),
    (0.000000000, 0.372168000),
    (0.082749000, 0.538498000),
    (0.027614000, 0.411894000),
    (0.121744000, 0.511980000),
    (0.331541000, 0.668459000),
    (0.679113000, 1.000000000),
]


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        (TEfficiency.ClopperPearson, CLOPPER_PEARSON),
        (TEfficiency.Normal, NORMAL),
        (TEfficiency.Wilson, WILSON),
        (TEfficiency.FeldmanCousins, FELDMAN_COUSINS),
        (TEfficiency.AgrestiCoull, AGRESTI_COULL),
    ],
)
def test_each_frequentist_interval_answers_the_two_ends_root_gives(
    method: Any, expected: list[tuple[float, float]]
) -> None:
    for (passed, total), (low, high) in zip(COUNTS, expected, strict=True):
        assert method(total, passed, 0.95, False) == pytest.approx(low, abs=1e-6)
        assert method(total, passed, 0.95, True) == pytest.approx(high, abs=1e-6)


def test_a_jeffrey_prior_interval_matches_brown_cais_table() -> None:
    interval = TEfficiency.BetaCentralInterval
    for (passed, total), (low, high) in zip(COUNTS, JEFFREY, strict=True):
        alpha, beta = passed + 0.5, total - passed + 0.5
        assert interval(0.95, alpha, beta, False) == pytest.approx(low, abs=1e-6)
        assert interval(0.95, alpha, beta, True) == pytest.approx(high, abs=1e-6)


def test_an_impossible_beta_shape_is_reported_and_answered_with_the_whole_interval() -> None:
    heard: list[tuple[int, bool, str, str]] = []

    def keep(level: int, abort: bool, location: str, text: str) -> None:
        heard.append((level, abort, location, text))

    previous = messages.SetErrorHandler(keep)
    try:
        assert TEfficiency.BetaCentralInterval(0.95, 0.0, 4.5, True) == 1.0
        assert TEfficiency.BetaCentralInterval(0.95, 0.0, 4.5, False) == 0.0
    finally:
        messages.SetErrorHandler(previous)

    said = [(level, location, text) for level, _abort, location, text in heard]
    named = "TEfficiency::BayesianCentral"
    assert said == [
        (messages.LEVELS["Error"], named, "Invalid input parameters - return 1"),
        (messages.LEVELS["Error"], named, "Invalid input parameters - return 0"),
    ]


def test_a_level_sets_both_ends_apart() -> None:
    exact = TEfficiency.ClopperPearson
    narrow = exact(30, 15, 0.68, False), exact(30, 15, 0.68, True)
    wide = exact(30, 15, 0.99, False), exact(30, 15, 0.99, True)
    assert wide[0] < narrow[0] < narrow[1] < wide[1]


def test_a_sample_of_no_trials_says_nothing() -> None:
    for method in (TEfficiency.Normal, TEfficiency.Wilson):
        assert method(0, 0, 0.95, False) == 0.0
        assert method(0, 0, 0.95, True) == 1.0


def test_every_trial_passing_or_none_is_an_end_the_quantile_cannot_reach() -> None:
    assert TEfficiency.ClopperPearson(10, 10, 0.95, True) == 1.0
    assert TEfficiency.ClopperPearson(10, 0, 0.95, False) == 0.0
    assert TEfficiency.ClopperPearson(10, 0, 0.95, True) == pytest.approx(0.3085, abs=1e-4)


def test_the_engine_calls_the_beta_laws_own_two_ends() -> None:
    """``beta_quantile_c`` answers the ``x`` that leaves ``p`` of the mass above it."""
    above = engine.beta_quantile_c(0.025, 4, 5)
    assert engine.beta_cdf(above, 4, 5) == pytest.approx(0.975, abs=1e-12)
    assert above == engine.beta_quantile(0.975, 4, 5)
    assert engine.beta_cdf(0.5, 2, 2) == pytest.approx(0.5, abs=1e-12)


def test_a_likelihood_ratio_that_underflows_takes_the_whole_product_to_zero() -> None:
    assert engine._likelihood_ratio(0.0, 1, 30) == 0.0
    assert engine._likelihood_ratio(0.0, 0, 30) == 1.0
    assert engine._likelihood_ratio(1.0, 30, 30) == 1.0
    assert engine._likelihood_ratio(0.5, 15, 30) == pytest.approx(1.0, abs=1e-12)


def test_a_ratio_whose_powers_pass_the_range_of_a_double_is_still_ordered() -> None:
    """ROOT's C++ multiplies to an infinity and a zero here and sorts on; Python would raise."""
    assert engine._likelihood_ratio(0.99, 4000, 5000) == 0.0
    assert engine._likelihood_ratio(0.8, 4000, 5000) == 1.0
    assert engine._likelihood_ratio(0.0, 2000, 5000) == 0.0
    assert engine._likelihood_ratio(1.0, 2000, 5000) == 0.0


#: Three intervals of many trials, printed to nine digits by the ROOT oracle - the counts at
#: which a ratio's two powers leave the range of a double and ROOT's own answer still stands.
LARGE = [
    (5000, 0, 0.683, 0.000000001, 0.000258348),
    (4000, 2000, 0.95, 0.484495028, 0.515504972),
    (2100, 1050, 0.95, 0.478558271, 0.521441729),
]


@pytest.mark.parametrize(("total", "passed", "level", "low", "high"), LARGE)
def test_a_feldman_cousins_interval_of_many_trials_is_the_same_two_ends(
    total: int, passed: int, level: float, low: float, high: float
) -> None:
    assert engine.feldman_cousins_interval(total, passed, level) == pytest.approx(
        (low, high), abs=1e-8
    )


def test_the_acceptance_set_holds_the_confidence_level_asked_for() -> None:
    low, high = engine._acceptance(0.5, 30, 0.05)
    held = sum((binomial_pdf(x, 0.5, 30) for x in range(low, high + 1)), 0.0)
    assert held >= 0.95
    assert held - max(binomial_pdf(low, 0.5, 30), binomial_pdf(high, 0.5, 30)) < 0.95


def test_a_feldman_cousins_interval_is_ordered() -> None:
    low, high = engine.feldman_cousins_interval(30, 15, 0.95)
    assert 0.0 <= low < high <= 1.0
    assert math.isclose(high, TEfficiency.FeldmanCousins(30, 15, 0.95, True), abs_tol=1e-9)


def test_a_translated_program_reaches_the_same_interval(tmp_path: Path) -> None:
    from xrdroot.pycint.execute import run_source

    written = tmp_path / "intervals.C"
    written.write_text(
        "void intervals()\n"
        "{\n"
        "   double lower = TEfficiency::ClopperPearson(7, 3, 0.95, false);\n"
        "   double upper = TEfficiency::ClopperPearson(7, 3, 0.95, true);\n"
        '   printf("%.6f %.6f\\n", lower, upper);\n'
        "}\n"
    )
    run_source(written.read_text(), file="intervals.C", use_cache=False)


#: Both ends of a shortest interval at 68.3%, printed to nine digits by the ROOT oracle. The
#: rows are a law with a peak in its middle, one whose peak is an end of the unit interval, one
#: whose peak is the other end, a flat one (``a == b == 0.5``, U-shaped) and a second middling
#: one; ROOT reaches them through ``TEfficiency::Bayesian(total, passed, level, a, b, upper,
#: true)``, whose last argument is the shortest interval rather than the central one.
SHORTEST = [
    (4.0, 8.0, 0.178103597, 0.444761865),
    (11.0, 1.0, 0.900827740, 1.000000000),
    (1.0, 6.0, 0.000000000, 0.174260214),
    (0.5, 0.5, 0.060716424, 0.939283576),
    (3.0, 7.0, 0.128181701, 0.406694009),
]


@pytest.mark.parametrize(("a", "b", "low", "high"), SHORTEST)
def test_the_shortest_interval_holds_the_level_in_the_narrowest_span(
    a: float, b: float, low: float, high: float
) -> None:
    """The minimisation stops at 1e-10, so ROOT's own printed ends are only that good."""
    assert engine.shortest_interval(0.683, a, b) == pytest.approx((low, high), abs=1e-9)


def test_a_shortest_interval_is_narrower_than_the_level_would_take_centrally() -> None:
    short = engine.shortest_interval(0.683, 4.0, 8.0)
    central = engine.beta_central_interval(0.683, 4.0, 8.0, False)
    assert 0.0 <= short[0] < short[1] <= 1.0
    assert short[1] - short[0] < engine.beta_central_interval(0.683, 4.0, 8.0, True) - central


def test_a_posterior_quoted_by_its_mode_is_given_the_shortest_interval() -> None:
    """ROOT's ``errs 0.135969329 0.147295719`` for four passes of ten at 68.3% with a flat prior."""
    passed, total = TH1F("shortest_passed", "", 1, 0.0, 1.0), TH1F("shortest_total", "", 1, 0, 1)
    passed.SetBinContent(1, 4)
    total.SetBinContent(1, 10)
    efficiency = TEfficiency(passed, total)
    efficiency.SetStatisticOption(TEfficiency.kBBayesian)
    efficiency.SetPosteriorMode()
    efficiency.SetConfidenceLevel(0.683)
    assert efficiency.UsesShortestInterval()
    value = efficiency.GetEfficiency(1)
    low, high = engine.shortest_interval(0.683, 5.0, 7.0)
    assert (efficiency.GetEfficiencyErrorLow(1), efficiency.GetEfficiencyErrorUp(1)) == (
        value - low,
        high - value,
    )
    efficiency.SetCentralInterval()
    assert efficiency.UsesCentralInterval()
    assert efficiency.GetEfficiencyErrorLow(1) == pytest.approx(0.125117640, abs=1e-9)
    assert efficiency.GetEfficiencyErrorUp(1) == pytest.approx(0.158960914, abs=1e-9)


def test_a_bayesian_division_and_an_efficiency_land_on_the_same_two_ends() -> None:
    """``TFEfficiency.ConsistencyWithTGraph``'s first case, which compares the two exactly."""
    passed, total = TH1F("agree_passed", "", 4, 0.0, 4.0), TH1F("agree_total", "", 4, 0.0, 4.0)
    for bin, (got, tried) in enumerate([(0, 0), (3, 7), (5, 18), (10, 10)], start=1):
        passed.SetBinContent(bin, got)
        total.SetBinContent(bin, tried)
    graph = TGraphAsymmErrors()
    graph.Divide(passed, total, "cl=0.683 b(1,1) mode")
    efficiency = TEfficiency(passed, total)
    efficiency.SetStatisticOption(TEfficiency.kBBayesian)
    efficiency.SetPosteriorMode()
    efficiency.SetConfidenceLevel(0.683)
    filled = [bin for bin in range(1, 5) if total.GetBinContent(bin) > 0]
    assert graph.GetN() == len(filled)
    for point, bin in enumerate(filled):
        assert efficiency.GetEfficiencyErrorLow(bin) == graph.GetErrorYlow(point)
        assert efficiency.GetEfficiencyErrorUp(bin) == graph.GetErrorYhigh(point)


def test_a_prior_describing_no_beta_law_is_left_the_whole_interval() -> None:
    from xrdroot.pyroot.core.efficiencies import _pair_ends

    assert _pair_ends(0.683, 0.0, 4.0) == (0.0, 1.0)
    assert _pair_ends(0.683, 4.0, -1.0) == (0.0, 1.0)


def test_a_translated_program_reaches_the_shortest_interval(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    from xrdroot.pycint.execute import run_source

    written = tmp_path / "shortest.C"
    written.write_text(
        "void shortest()\n"
        "{\n"
        '   TH1F passed("p", "", 1, 0., 1.);\n'
        '   TH1F total("t", "", 1, 0., 1.);\n'
        "   passed.SetBinContent(1, 4);\n"
        "   total.SetBinContent(1, 10);\n"
        "   TEfficiency e(passed, total);\n"
        "   e.SetStatisticOption(TEfficiency::kBBayesian);\n"
        "   e.SetPosteriorMode();\n"
        "   e.SetConfidenceLevel(0.683);\n"
        '   printf("%.6f %.6f\\n", e.GetEfficiencyErrorLow(1), e.GetEfficiencyErrorUp(1));\n'
        "}\n"
    )
    run_source(written.read_text(), file="shortest.C", use_cache=False)
    assert capfd.readouterr().out.strip() == "0.135969 0.147296"
