"""``ROOT::Math::GoFTest`` and ``TH1::AndersonDarlingTest``, against what ROOT 6.40.04 answers."""

from __future__ import annotations

import array
import math

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.cppstd.cells import Cell

GoFTest = ROOT.Math.GoFTest
FIRST = array.array("d", [0.1, 0.5, 0.9, 1.3, 2.2, 0.7, 0.7])
SECOND = array.array("d", [0.3, 0.4, 1.9, 0.7, 2.5])


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def both(test, kind):
    """The probability and the statistic one test answers."""
    return test(kind, "p"), test(kind, "t")


def close(*expected):
    return pytest.approx(expected, rel=1e-9)


def test_the_distributions_and_the_tests_have_root_s_numbers():
    assert (GoFTest.kUndefined, GoFTest.kGaussian, GoFTest.kExponential) == (0, 2, 4)
    assert (GoFTest.kCDF, GoFTest.kPDF, GoFTest.kAD, GoFTest.kKS2s) == (0, 1, 0, 3)


def test_two_samples_are_tested_against_each_other():
    two = GoFTest(7, FIRST, 5, SECOND)
    assert both(two, GoFTest.kAD2s) == close(0.9291320476108471, -0.9042673876112604)
    assert both(two, GoFTest.kKS2s) == close(0.9904872712222602, 0.2571428571428572)
    assert two.AndersonDarling2SamplesTest() == two(GoFTest.kAD2s)
    assert two.KolmogorovSmirnov2SamplesTest("t") == two(GoFTest.kKS2s, "t")


@pytest.mark.parametrize(
    ("kind", "anderson", "kolmogorov"),
    [
        (2, (0.014988205598312598, 3.521745934098645), (0.017409132962042627, 0.5486053184168702)),
        (3, (0.49228920204568016, 0.7845924413547634), (0.6788254037708301, 0.2562408415000554)),
        (4, (0.8614286604015119, 0.38710673048748667), (0.7053167728939129, 0.2506121974302237)),
    ],
)
def test_one_sample_is_tested_against_the_standard_distribution(kind, anderson, kolmogorov):
    """Nothing is fitted to the sample: the Gaussian is the standard one, the rate one."""
    test = GoFTest(7, FIRST, kind)
    assert both(test, GoFTest.kAD) == close(*anderson)
    assert both(test, GoFTest.kKS) == close(*kolmogorov)
    assert (test.AndersonDarlingTest(), test.KolmogorovSmirnovTest("t")) == (
        test(),
        test(GoFTest.kKS, "t"),
    )


def test_a_distribution_takes_its_parameters_behind_it():
    gaussian = GoFTest(7, FIRST, GoFTest.kGaussian, [0.8, 0.9])
    assert both(gaussian, GoFTest.kAD) == close(0.7545626596351144, 0.4924213389892458)
    exponential = GoFTest(7, FIRST)
    exponential.SetDistribution(GoFTest.kExponential, ROOT.std.vector("double")([0.8, 0.9]))
    assert both(exponential, GoFTest.kKS) == close(0.875695289957448, 0.21059753910163725)


def test_a_density_or_a_cumulative_function_of_the_caller_s_is_tested_over_its_range():
    expected = close(0.8614346229131862, 0.38710062003895285)
    density = GoFTest(7, FIRST, lambda x: math.exp(-x), GoFTest.kPDF, 0, 10)
    cumulative = GoFTest(7, FIRST, lambda x: 1 - math.exp(-x), GoFTest.kCDF, 0, 10)
    assert both(density, GoFTest.kAD) == expected
    assert both(cumulative, GoFTest.kAD) == expected
    density.SetUserPDF(lambda x: math.exp(-x), 0, 2.2)
    assert density(GoFTest.kKS) == pytest.approx(0.47879255936167303, rel=1e-9)
    cumulative.SetUserCDF(lambda x: 1 - math.exp(-x))
    assert both(cumulative, GoFTest.kAD) == close(0.8614286604015119, 0.38710673048748667)


@pytest.mark.parametrize(
    ("edges", "expected"),
    [
        ((1, 0), (0.014988205598312487, 3.5217459340986501)),
        ((-math.inf, 5), (0.01498809203636009, 3.5217525725427219)),
        ((-5, math.inf), (0.014988233329457312, 3.5217443130384716)),
    ],
)
def test_a_density_is_integrated_from_wherever_its_range_begins(edges, expected):
    """A standard Gaussian's density, over a line infinite at both ends or at either."""
    density = GoFTest(7, FIRST, ROOT.Math.normal_pdf, GoFTest.kPDF, *edges)
    assert both(density, GoFTest.kAD) == close(*expected)


def test_a_test_puts_both_answers_into_two_references():
    chance, statistic = Cell(0.0), Cell(0.0)
    GoFTest(7, FIRST, GoFTest.kGaussian).AndersonDarlingTest(chance, statistic)
    assert (chance.value, statistic.value) == close(0.014988205598312598, 3.521745934098645)


def test_a_sample_s_test_is_refused_as_root_refuses_it(capfd):
    one, two = GoFTest(4, FIRST, GoFTest.kUndefined), GoFTest(7, FIRST, 5, SECOND)
    assert (one(), one(GoFTest.kKS), one(GoFTest.kAD2s), one(GoFTest.kKS2s)) == (-1, -1, -1, -1)
    assert (two(), two(GoFTest.kKS), two(99)) == (-1, -1, -1)
    said = capfd.readouterr().err
    assert said.count("Distribution type is undefined! Please use SetDistribution") == 2
    assert said.count("Only 1-sample tests can be issued with a 1-sample constructed") == 2
    assert said.count(
        "Error in <ROOT::Math::AndersonDarlingTest>: Only 2-sample tests can be issued with a "
        "2-sample constructed GoFTest object!"
    ) == 2  # fmt: skip


def test_a_distribution_is_warned_of_where_root_warns(capfd):
    test = GoFTest(7, FIRST, GoFTest.kGaussian)
    test.SetDistribution(GoFTest.kUserDefined)
    test.SetUserCDF(lambda x: 1 - math.exp(-x), 0, 10)
    assert test() == pytest.approx(0.8614346229131862, rel=1e-9)
    outside = GoFTest(7, FIRST, lambda x: x, GoFTest.kCDF, 0.5, 0.8)
    assert both(outside, GoFTest.kAD) == (-1.0, -1.0)
    said = capfd.readouterr().err
    assert "Cannot set distribution type! Distribution type option must be enabled." in said
    assert "Distribution type is changed to user defined" in said


def test_a_statistic_that_is_no_number_is_no_answer(capfd):
    test = GoFTest(7, FIRST, lambda x: math.nan, GoFTest.kCDF)
    assert both(test, GoFTest.kAD) == (-1.0, -1.0)
    assert "Cannot compute p-value: data below or above" in capfd.readouterr().err


def test_a_sample_of_one_value_alone_is_called_degenerate(capfd):
    same = array.array("d", [1.0, 1.0])
    GoFTest(2, same)
    GoFTest(2, same, 2, same)
    said = capfd.readouterr().err
    assert "Degenerate sample! Sampling values all identical." in said
    assert "Degenerate samples! Sampling values all identical." in said


def histograms():
    first, second = ROOT.TH1D("h", "", 10, 0, 10), ROOT.TH1D("g", "", 10, 0, 10)
    for i in range(10):
        first.SetBinContent(i + 1, (i * 7) % 5 + 1)
        second.SetBinContent(i + 1, (i * 3) % 4)
    return first, second


def test_two_histograms_are_tested_by_their_bins(capsys):
    first, second = histograms()
    statistic = Cell(0.0)
    assert first.AndersonDarlingTest(second) == pytest.approx(0.9985878374378229, rel=1e-9)
    assert first.AndersonDarlingTest(second, "t") == pytest.approx(-1.1151060288547723, rel=1e-9)
    assert first.AndersonDarlingTest(second, statistic) == first.AndersonDarlingTest(second)
    assert statistic.value == first.AndersonDarlingTest(second, "T")
    first.AndersonDarlingTest(second, "D")
    assert capsys.readouterr().out == (
        " AndersonDarlingTest Prob     = 0.998588, AD TestStatistic  = -1.11511\n"
    )


def test_only_histograms_of_one_dimension_are_tested_by_their_bins(capfd):
    first, _second = histograms()
    assert first.AndersonDarlingTest(ROOT.TH2D("h2", "", 10, 0, 10, 2, 0, 1)) == -1.0
    assert "Error in <TH1D::AndersonDarlingTest>: Histograms must be 1-D" in capfd.readouterr().err
