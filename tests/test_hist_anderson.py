"""The two-sample Anderson-Darling test: ``TH1::AndersonDarlingTest``.

Checked against the oracle itself, on a case small enough to hold in the
head: two 40-bin histograms over [-2, 2), the first holding 22 and 15 events
in its two filled bins and the second 25 and 16, which ROOT 6.40 answers
with the p-value 0.999999999974905 and the standardised statistic
-1.33000476244094 (``root -l -b -q -n ad3.C`` on the darwin arm64 oracle;
``exp`` inside the p-value's logit interpolation is the one place another
platform's libm could round differently, hence the tolerance).

The pieces are checked separately too: ``GoFTest::GetSigmaN``'s moments on a
count a literal transcription of ROOT's nested loop reproduces to the last
bit, and the p-value's reading of Scholz and Stephens' simulated quantiles
at the table's ends.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import Histogram
from xrdroot.compare import p_value_ad, sigma_n

#: ROOT's ad3.C data: each histogram's two filled bins, and its two answers.
ORACLE = {
    "counts1": [22, 15],
    "counts2": [25, 16],
    "pvalue": 0.999999999974905,
    "statistic": -1.33000476244094,
}


def pair(counts1: list[int], counts2: list[int]) -> tuple[Histogram, Histogram]:
    """Two 40-bin histograms over [-2, 2), the filled bins centred at ±0.05."""
    edges = np.linspace(-2, 2, 41)
    one = np.zeros(40)
    two = np.zeros(40)
    one[19:21] = counts1
    two[19:21] = counts2
    return (
        Histogram.new("h1", edges, one, entries=sum(counts1)),
        Histogram.new("h2", edges, two, entries=sum(counts2)),
    )


def test_the_two_sample_test_matches_the_oracle_answer_for_answer():
    one, two = pair(ORACLE["counts1"], ORACLE["counts2"])
    found = one.anderson_darling_test(two)
    # FIT_REL is for fits; the only non-exactness here is libm's exp, 1e-12 covers it.
    assert found.pvalue == pytest.approx(ORACLE["pvalue"], rel=1e-12)
    assert found.statistic == pytest.approx(ORACLE["statistic"], abs=1e-12)


def test_sigma_n_matches_a_literal_transcription_of_roots_nested_loop():
    # GetSigmaN for 37 and 41 observations: ROOT's own double loop, worked in
    # Python to full precision, gives the value below to every bit but the last.
    assert sigma_n((37.0, 41.0), 78.0) == pytest.approx(0.7434192499775623, rel=1e-15)


def test_sigma_n_truncates_its_counts_as_roots_unsigned_vector_does():
    # A weighted count of 37.9 is 37 to ROOT, whose ns are size_t.
    assert sigma_n((37.9, 41.0), 78.0) == sigma_n((37.0, 41.0), 78.0)


def test_sigma_n_goes_over_to_euler_mascheroni_past_two_thousand():
    # From N = 2000 on ROOT stops summing the harmonics and puts Euler-Mascheroni and
    # pi^2/6 in their place - a genuine 3% jump at the boundary, which ROOT's own
    # comment calls "~5 10^-3". The two branches are checked separately, exactly as
    # ROOT computes them, rather than smoothed together: 0.7831825991266207 is the
    # closed form - ln(1999) + gamma for h, pi^2/6 for g, two equal halves - worked
    # through Scholz and Stephens' four-moment polynomial in full double precision.
    exact = sigma_n((999, 999), 1999)
    asymptotic = sigma_n((1000, 1000), 2000)
    assert asymptotic == pytest.approx(0.7831825991266207, rel=1e-15)
    assert exact < asymptotic  # ROOT's boundary is a step, not a crossover


def test_the_p_value_extrapolates_beyond_the_simulated_quantile_table_as_root_does():
    # ROOT extrapolates linearly in the logit past both ends of the table, with no
    # clamp: far below, the exponent overflows and ROOT's own answer is nan too; far
    # above, the p-value sinks towards zero without reaching it.
    assert math.isnan(p_value_ad(-10.0))
    assert p_value_ad(100.0) < 1e-30
    # At the table's own ends, the answers are the table's own tails.
    from xrdroot.compare import _TS, _UPPER
    assert p_value_ad(_TS[0]) == pytest.approx(_UPPER[0], abs=1e-15)
    assert p_value_ad(_TS[-1]) == pytest.approx(_UPPER[-1], abs=1e-15)


def test_a_histogram_with_a_second_axis_is_refused_by_dimension():
    one, _two = pair(ORACLE["counts1"], ORACLE["counts2"])
    grid = Histogram.book("grid", (4, 0.0, 1.0), (4, 0.0, 1.0))
    with pytest.raises(ValueError, match="2 dimensions"):
        one.anderson_darling_test(grid)


def test_an_empty_histogram_is_refused():
    one, _two = pair(ORACLE["counts1"], ORACLE["counts2"])
    nothing = Histogram.new("nothing", np.linspace(0, 1, 3), np.zeros(2), entries=0)
    with pytest.raises(ValueError, match="nothing in its bins"):
        one.anderson_darling_test(nothing)


def test_fewer_than_four_observations_are_refused():
    one, two = pair([1, 1], [1, 0])
    with pytest.raises(ValueError, match="too few"):
        one.anderson_darling_test(two)


def filled(name: str, counts: list[int]) -> object:
    """A pyroot TH1D of 40 bins over [-2, 2) whose two filled bins hold ``counts``."""
    wrapped = ROOT.TH1D(name, name, 40, -2, 2)
    values = np.zeros(42)  # the two flow bins make SetContent want 42
    values[20:22] = counts
    wrapped.SetContent(values)
    return wrapped


def test_the_pyroot_binding_returns_the_statistic_under_the_t_option():
    wrapped = filled("w1", ORACLE["counts1"])
    other = filled("w2", ORACLE["counts2"])
    assert wrapped.AndersonDarlingTest(other) == pytest.approx(ORACLE["pvalue"], rel=1e-12)
    assert wrapped.AndersonDarlingTest(other, "T") == pytest.approx(
        ORACLE["statistic"], abs=1e-12)


def test_the_pyroot_binding_prints_roots_line_under_the_d_option(capsys):
    wrapped = filled("w1", ORACLE["counts1"])
    other = filled("w2", ORACLE["counts2"])
    wrapped.AndersonDarlingTest(other, "D")
    printed = capsys.readouterr().out
    assert "AD TestStatistic" in printed
    assert f"{ORACLE['statistic']:g}" in printed
    assert not math.isnan(float(printed.split("=")[-1]))


def test_the_test_stays_exact_on_a_sample_larger_than_the_two_thousand_boundary():
    # ad4.C on the oracle: two FillRandom Gaussians of 3000 and 4500 events, which
    # takes the Euler-Mascheroni branch of GetSigmaN. gRandom starts from its default
    # seed, so the fills repeat exactly, and the answers are bit-identical bar libm.
    one, two = ROOT.TH1D("h1", "h1", 200, -5, 5), ROOT.TH1D("h2", "h2", 200, -5, 5)
    one.FillRandom("gaus", 3000)
    two.FillRandom("gaus", 4500)
    assert one.AndersonDarlingTest(two) == pytest.approx(0.778090629025546, rel=1e-12)
    assert one.AndersonDarlingTest(two, "T") == pytest.approx(-0.694225996422182, abs=1e-12)


def test_two_identical_histograms_agree_with_one_another():
    one, two = pair(ORACLE["counts1"], ORACLE["counts1"])
    # Identical samples sit at the statistic's floor: the grouped terms all
    # cancel and only the -1 shift and the sigma remain.
    assert one.anderson_darling_test(two).pvalue >= 0.9
