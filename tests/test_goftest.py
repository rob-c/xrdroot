"""``ROOT::Math::GoFTest`` and the Landau distribution function.

Every number below is the oracle's: a macro of literal samples run with
``root -l -b -q -n`` on the ROOT 6.40.04 oracle (darwin arm64), printed to
fifteen figures. Two samples of six and seven observations answer the
two-samples tests; ten observations against a Gaussian of mean 0.5 and width
1.5 answer the one-sample ones; the Landau distribution function is checked
across all eight of ``DISLAN``'s regions, both ends included.

The user-distribution path - a Landau density integrated over its range, in
``goftest.C``'s Case 3 - is checked to the accuracy an integral of the same
density can be re-derived at, since ROOT's own answer comes from its
``IntegratorOneDim`` and ours from ``TF1::Integral``'s engine.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.function.rootmath import landau_pdf
from xrdroot.function.special import landau_cdf
from xrdroot.goftest import GoFTest, p_value_ad_one_sample

#: Two literal samples, as the probe macro spelled them.
SAMPLE1 = [1.1, 2.7, 3.2, 5.5, 8.0, 9.9]
SAMPLE2 = [1.5, 2.2, 4.0, 6.3, 7.7, 10.2, 11.5]

#: Ten literal observations, against a Gaussian of mean 0.5 and width 1.5.
GAUSSIAN_SAMPLE = [-2.5, -1.1, -0.3, 0.0, 0.4, 1.2, 1.8, 2.6, 3.1, 4.4]


def test_the_two_samples_anderson_darling_matches_the_oracle():
    found = GoFTest(6, SAMPLE1, 7, SAMPLE2)
    assert found.AndersonDarling2SamplesTest("t") == pytest.approx(
        -0.767600501364095, abs=1e-14)
    assert found.AndersonDarling2SamplesTest() == pytest.approx(
        0.837434112652141, rel=1e-15)


def test_the_two_samples_kolmogorov_smirnov_matches_the_oracle():
    found = GoFTest(6, SAMPLE1, 7, SAMPLE2)
    assert found.KolmogorovSmirnov2SamplesTest("t") == pytest.approx(
        0.285714285714286, rel=1e-15)
    assert found.KolmogorovSmirnov2SamplesTest() == pytest.approx(
        0.954608929720425, rel=1e-15)


def test_the_one_sample_anderson_darling_matches_the_oracle():
    found = GoFTest(10, GAUSSIAN_SAMPLE, GoFTest.kGaussian, [0.5, 1.5])
    assert found.AndersonDarlingTest("t") == pytest.approx(0.914649269432532, rel=1e-15)
    assert found.AndersonDarlingTest() == pytest.approx(0.405320466836932, rel=1e-15)


def test_the_one_sample_kolmogorov_smirnov_matches_the_oracle():
    found = GoFTest(10, GAUSSIAN_SAMPLE, GoFTest.kGaussian, [0.5, 1.5])
    assert found.KolmogorovSmirnovTest("t") == pytest.approx(0.219243340766229, rel=1e-15)
    assert found.KolmogorovSmirnovTest() == pytest.approx(0.665533333295727, rel=1e-15)


def test_the_operator_answers_whichever_test_it_is_named_for():
    found = GoFTest(10, GAUSSIAN_SAMPLE, GoFTest.kGaussian, [0.5, 1.5])
    assert found() == pytest.approx(found.AndersonDarlingTest(), rel=1e-15)
    assert found(GoFTest.kAD, "t") == pytest.approx(
        found.AndersonDarlingTest("t"), rel=1e-15)
    assert found(GoFTest.kKS, "t") == pytest.approx(
        found.KolmogorovSmirnovTest("t"), rel=1e-15)


def test_set_distribution_after_a_default_construction_answers_the_same():
    found = GoFTest(10, GAUSSIAN_SAMPLE)
    found.SetDistribution(GoFTest.kGaussian, [0.5, 1.5])
    assert found.AndersonDarlingTest() == pytest.approx(0.405320466836932, rel=1e-15)


def test_a_lognormal_distribution_tests_the_logs_of_the_sample():
    logged = [math.exp(value) for value in GAUSSIAN_SAMPLE]
    found = GoFTest(10, logged, GoFTest.kLogNormal, [0.5, 1.5])
    assert found.AndersonDarlingTest() == pytest.approx(0.405320466836932, rel=1e-15)


def test_a_user_density_is_integrated_into_a_distribution_function():
    sample = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 12.0]
    landau = GoFTest(10, sample, lambda x: landau_pdf(x), GoFTest.kPDF, -10.0, 60.0)
    by_cdf = GoFTest(10, sample, lambda x: float(landau_cdf(x)), GoFTest.kCDF, -10.0, 60.0)
    # Two different integrations of the same density: agreement to a part in 1e6,
    # not to the last bit - ROOT's answer goes through its own IntegratorOneDim.
    assert landau.AndersonDarlingTest() == pytest.approx(
        by_cdf.AndersonDarlingTest(), rel=1e-6)


def test_a_user_density_without_a_range_is_refused():
    with pytest.raises(ValueError, match="needs the interval"):
        GoFTest(10, GAUSSIAN_SAMPLE, lambda x: x, GoFTest.kPDF)


def test_a_range_that_misses_the_distribution_answers_minus_one_as_root_does(capsys):
    # A range the distribution's mass spills out of makes the wrapped cumulative
    # function exceed one, and the one-sample statistic NaN - which ROOT answers
    # with its own error line and -1, not an exception.
    sample = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 12.0]
    clipped = GoFTest(10, sample, lambda x: float(landau_cdf(x)), GoFTest.kCDF, 0.0, 50.0)
    assert clipped.AndersonDarlingTest() == -1.0
    assert "Cannot compute p-value" in capsys.readouterr().err


def test_the_wrong_test_for_a_construction_answers_minus_one_as_root_does(capsys):
    one = GoFTest(10, GAUSSIAN_SAMPLE, GoFTest.kGaussian)
    two = GoFTest(6, SAMPLE1, 7, SAMPLE2)
    assert one.AndersonDarling2SamplesTest() == -1.0
    assert two.KolmogorovSmirnovTest() == -1.0
    printed = capsys.readouterr().err
    assert "Only 1-sample tests can be issued with a 1-sample constructed" in printed
    assert "Only 2-sample tests can be issued with a 2-sample constructed" in printed


def test_a_one_sample_test_without_a_distribution_answers_minus_one():
    found = GoFTest(10, GAUSSIAN_SAMPLE)
    assert found.AndersonDarlingTest() == -1.0
    assert found.KolmogorovSmirnovTest() == -1.0


def test_a_degenerate_sample_is_refused():
    with pytest.raises(ValueError, match="Sampling values all identical"):
        GoFTest(4, [3.3, 3.3, 3.3, 3.3])


def test_the_one_sample_p_value_meets_its_two_forms_at_two():
    # The two closed forms are approximations, continuous only to a part in 1e-7;
    # ROOT's own formulas meet with exactly this seam.
    below, above = p_value_ad_one_sample(2.0 - 1e-9), p_value_ad_one_sample(2.0 + 1e-9)
    assert below == pytest.approx(above, rel=1e-6)
    assert p_value_ad_one_sample(0.0) == 0.0
    assert p_value_ad_one_sample(-1.0) == 0.0


def test_the_landau_distribution_function_matches_tmath_across_all_its_regions():
    # TMath::LandauI on the oracle, over the eight DISLAN regions and their edges.
    places = [-30, -7, -5.5, -3, -1, -0.5, 0, 0.5, 1, 2, 4, 8, 12, 30, 60, 400, 1000]
    answers = [
        0, 1.232071346e-177, 3.369939941e-41, 8.592126349e-05, 0.1136146188,
        0.1969422059, 0.2868328584, 0.3732805819, 0.4510180917, 0.5755279358,
        0.7272718487, 0.8534599565, 0.9030406926, 0.9632501726, 0.9822805778,
        0.9974648367, 0.998993482,
    ]
    for place, answer in zip(places, answers, strict=False):
        # The oracle's prints carry ten figures; ours are full doubles.
        assert float(landau_cdf(place)) == pytest.approx(answer, rel=1e-9, abs=1e-300)


def test_tmath_landau_i_answers_the_landau_distribution_function():
    assert ROOT.TMath.LandauI(2.0) == pytest.approx(float(landau_cdf(2.0)), rel=1e-15)
    whole = ROOT.TMath.LandauI(np.linspace(-5, 50, 111))
    assert np.allclose(whole, landau_cdf(np.linspace(-5, 50, 111)), rtol=1e-14)


#: Ten literal observations of an exponential of rate 0.5.
EXPONENTIAL_SAMPLE = [0.2, 0.5, 0.7, 1.1, 1.6, 2.4, 3.0, 4.5, 6.1, 9.8]


def test_the_exponential_distribution_matches_the_oracle():
    found = GoFTest(10, EXPONENTIAL_SAMPLE, GoFTest.kExponential, [0.5])
    assert found.AndersonDarlingTest("t") == pytest.approx(0.81802183049021, rel=1e-15)
    assert found.AndersonDarlingTest() == pytest.approx(0.468221458423039, rel=1e-15)
    assert found.KolmogorovSmirnovTest("t") == pytest.approx(0.198805788087798, rel=1e-15)
    assert found.KolmogorovSmirnovTest() == pytest.approx(0.777230201822746, rel=1e-15)
    later = GoFTest(10, EXPONENTIAL_SAMPLE)
    later.SetDistribution(GoFTest.kExponential, [0.5])
    assert later.AndersonDarlingTest() == pytest.approx(0.468221458423039, rel=1e-15)


def test_a_sample_of_nothing_is_refused():
    with pytest.raises(ValueError, match="cannot be zero-length"):
        GoFTest(0, [])


def test_a_distribution_the_class_has_not_got_is_refused_by_message(capsys):
    found = GoFTest(10, EXPONENTIAL_SAMPLE)
    found.SetDistribution(42)
    found.SetDistribution(GoFTest.kUserDefined)
    printed = capsys.readouterr().err
    assert printed.count("Cannot set distribution type") == 2
    assert found.AndersonDarlingTest() == -1.0  # nothing was set


def test_every_test_answers_minus_one_when_issued_on_the_wrong_construction():
    one = GoFTest(10, GAUSSIAN_SAMPLE, GoFTest.kGaussian)
    two = GoFTest(6, SAMPLE1, 7, SAMPLE2)
    assert one.KolmogorovSmirnov2SamplesTest() == -1.0
    assert one(GoFTest.kAD2s) == -1.0
    assert one(GoFTest.kKS2s) == -1.0
    assert two.AndersonDarlingTest() == -1.0
    assert two(GoFTest.kAD) == -1.0
    assert two(GoFTest.kKS) == -1.0


def test_a_user_distribution_without_a_range_runs_raw():
    # A cumulative function given whole is used as it stands, clamps and all - the
    # normal CDF of the standard Gaussian, which the sample was drawn to match.
    from xrdroot.function.rootmath import normal_cdf
    found = GoFTest(10, [-1.5, -1.0, -0.5, -0.2, 0.0, 0.1, 0.4, 0.8, 1.3, 1.9],
                    lambda x: normal_cdf(x), GoFTest.kCDF)
    assert 0.0 < found.AndersonDarlingTest() < 1.0


def test_a_user_densitys_integral_runs_from_nothing_to_one_over_its_range():
    sample = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 12.0]
    found = GoFTest(10, sample, lambda x: landau_pdf(x), GoFTest.kPDF, -10.0, 60.0)
    assert found._cdf(-100.0) == 0.0
    assert found._cdf(1000.0) == 1.0
    assert 0.0 < found._cdf(3.0) < 1.0


def test_the_distributions_default_parameters_are_root_own():
    # kLogNormal and kExponential with nothing given: the logs against a standard
    # Gaussian, and unit rate - the answers the oracle prints for the same samples.
    found = GoFTest(10, EXPONENTIAL_SAMPLE, GoFTest.kLogNormal)
    assert found.AndersonDarlingTest("t") == pytest.approx(1.82243848293899, rel=1e-15)
    assert found.AndersonDarlingTest() == pytest.approx(0.115256988713885, rel=1e-15)
    found = GoFTest(10, EXPONENTIAL_SAMPLE, GoFTest.kExponential)
    assert found.AndersonDarlingTest() == pytest.approx(0.000728640872207809, rel=1e-15)
    wide = GoFTest(10, [0.3, 0.6, 1.2, 2.5, 3.1, 4.8, 7.0, 9.5, 15.0, 30.0],
                   GoFTest.kLogNormal)
    assert wide.AndersonDarlingTest("t") == pytest.approx(7.67376607098748, rel=1e-15)
    assert wide.AndersonDarlingTest() == pytest.approx(0.000159940863630026, rel=1e-15)


def test_a_user_cumulative_function_is_clamped_to_its_range():
    sample = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 12.0]
    found = GoFTest(10, sample, lambda x: float(landau_cdf(x)), GoFTest.kCDF, -10.0, 60.0)
    assert found._cdf(-100.0) == 0.0
    assert found._cdf(1000.0) == 1.0


def test_the_scalar_roots_math_surface_answers_the_landau_distribution_too():
    # ROOT.Math.landau_cdf is the scalar spelling of what TMath::LandauI answers.
    assert ROOT.Math.landau_cdf(2.0) == pytest.approx(float(landau_cdf(2.0)), rel=1e-15)
    assert ROOT.Math.landau_cdf(3.0, 2.0, 1.0) == pytest.approx(
        float(landau_cdf(3.0, 2.0, 1.0)), rel=1e-15)
