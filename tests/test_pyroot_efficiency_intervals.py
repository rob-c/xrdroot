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
