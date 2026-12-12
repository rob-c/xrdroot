"""``TBinomialEfficiencyFitter`` as ROOT 6.40.04 has it: its numbers, options and messages.

The class ROOT declares has ``Set``, ``SetPrecision``, ``Fit``, ``GetFitter`` and ``EvaluateFCN``;
each number here is one a macro printed of the same histograms.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.cppstd.contraction import CONTRACTS

PASSED = (0, 1, 4, 9, 14, 21, 25, 24, 30, 22, 18, 9)
TOTAL = (5, 9, 14, 21, 24, 30, 31, 28, 33, 24, 18, 0)
#: ROOT's numbers are to the last bit where the compiler fused as it did for them.
REL = 0.0 if CONTRACTS else 1e-12


@pytest.fixture
def counts():
    passed, total = ROOT.TH1D("hn", "", 12, 10, 70), ROOT.TH1D("hd", "", 12, 10, 70)
    for i in range(12):
        passed.SetBinContent(i + 1, PASSED[i])
        total.SetBinContent(i + 1, TOTAL[i])
    return passed, total


@pytest.fixture
def gauss():
    options = ROOT.Math.IntegratorOneDimOptions
    options.SetDefaultIntegrator("Gauss")
    yield
    options.SetDefaultIntegrator("AdaptiveSingular")
    options.SetDefaultNPoints(3)  # which the rule before left behind, as ROOT has it


def turn_on(prepare=None):
    f = ROOT.TF1("f", "[0]/(1+exp(([1]-x)/[2]))", 10, 50)
    f.SetParameters(0.5, 15, 2)
    f.SetParError(0, 0.1)
    f.SetParError(1, 1)
    if prepare is not None:
        prepare(f)
    return f


@pytest.mark.parametrize(
    ("option", "calls", "chi2", "ndf", "points", "parameters"),
    [
        ("", 112, 3.2993181992728995, 8, 11, (0.9742731875925128, 30.268140363515016)),
        ("R", 96, 1.0821582472799007, 6, 9, (0.9242579440302342, 29.173741209129581)),
        ("I", 107, 3.2997922938556088, 8, 11, (0.9739452044876401, 30.263061597599098)),
    ],
)
def test_a_fit_is_root_s_with_each_option(
    counts, option, calls, chi2, ndf, points, parameters
) -> None:
    f = turn_on()
    result = ROOT.TBinomialEfficiencyFitter(*counts).Fit(f, option + "SQ")
    assert int(result) == 0
    assert (result.NCalls(), result.Ndf(), f.GetNumberFitPoints()) == (calls, ndf, points)
    assert f.GetChisquare() == pytest.approx(chi2, rel=1e-9)
    assert [f.GetParameter(0), f.GetParameter(1)] == pytest.approx(parameters, rel=1e-7)
    assert f.GetNDF() == ndf
    assert result.GetName() == result.GetTitle() == "TBinomialEfficiencyFitter_result_of_f"


def test_the_average_over_a_bin_follows_the_default_integrator(counts, gauss) -> None:
    fitter = ROOT.TBinomialEfficiencyFitter(*counts)
    f = turn_on()
    fitter.Fit(f, "RIQ")
    assert f.GetParameter(0) == pytest.approx(0.92372410293489837, rel=1e-9)
    assert fitter.EvaluateFCN([0.5, 15, 2]) == pytest.approx(33.453708257431366, rel=REL, abs=0)
    assert fitter.EvaluateFCN([0.9, 25, 6]) == pytest.approx(3.3800810941207509, rel=REL, abs=0)


def test_limits_and_held_parameters_are_said_and_the_result_printed(counts, capsys) -> None:
    f = turn_on(lambda f: (f.SetParLimits(0, 0, 1), f.FixParameter(2, 6)))
    fitter = ROOT.TBinomialEfficiencyFitter()
    fitter.Set(*counts)
    fitter.SetPrecision(1e-9)
    assert int(fitter.Fit(f)) == 0
    said = capsys.readouterr()
    where = "Info in <TBinomialEfficiencyFitter::Fit>: "
    assert said.err.splitlines() == [
        where + "Setting limits for parameter p0 to [0.000000,1.000000]",
        where + "Fixing parameter p2 to value 6.000000",
        where + "Successful Result from Binomial Efficiency fitter of function f",
    ]
    assert "MinFCN                    =      2.16466" in said.out
    assert "p2                        =            6                      \t (fixed)" in said.out
    assert fitter.GetFitter().Result().Ndf() == 9


def test_a_fit_that_does_not_converge_is_warned_of(counts, capsys, monkeypatch) -> None:
    from xrdroot.pyroot.core import binomialfit

    kept = binomialfit.fit_efficiency

    def lost(*args, **options):
        found = kept(*args, **options)
        found.valid, found.status = False, 3
        return found

    monkeypatch.setattr(binomialfit, "fit_efficiency", lost)
    assert int(ROOT.TBinomialEfficiencyFitter(*counts).Fit(turn_on())) == 3
    assert "Abnormal termination of minimization." in capsys.readouterr().err


def test_what_cannot_be_fitted_is_refused_with_root_s_numbers(counts, capsys) -> None:
    passed, total = counts
    fitter = ROOT.TBinomialEfficiencyFitter(passed, total)
    assert int(fitter.Fit(None)) == -1
    assert int(fitter.Fit(ROOT.TF1("none", "x", 0, 1))) == -3
    assert int(fitter.Fit(ROOT.TF2("two", "[0]*x*y", 0, 1, 0, 1))) == -4
    assert int(ROOT.TBinomialEfficiencyFitter().Fit(turn_on())) == -5
    other = ROOT.TH1D("other", "", 5, 10, 70)
    assert int(ROOT.TBinomialEfficiencyFitter(passed, other).Fit(turn_on())) == -6
    said = [line.split(": ", 1)[1] for line in capsys.readouterr().err.splitlines()]
    assert said == [
        "function none has illegal number of parameters = 0",
        "function two dimension, 2, does not match histogram dimension, 1",
        "No numerator or denominator histograms set",
        "numerator and denominator histograms do not have identical numbers of bins",
    ]


@pytest.mark.parametrize("option", ["QS", "QSI", "QSR"])
def test_an_efficiency_over_two_axes_is_fitted_bin_by_bin(option) -> None:
    passed, total = (ROOT.TH2D(name, "", 3, 0, 3, 2, 0, 2) for name in ("n2", "d2"))
    for i in range(1, 4):
        for j in range(1, 3):
            total.SetBinContent(i, j, 1000)
            passed.SetBinContent(i, j, 100 * (i - 0.5) + 200 * (j - 0.5))
    f = ROOT.TF2("plane", "[0]*x+[1]*y", 0, 2.5, 0, 1.5)
    f.SetParameters(0.05, 0.1)
    result = ROOT.TBinomialEfficiencyFitter(passed, total).Fit(f, option)
    assert int(result) == 0
    assert f.GetParameter(0) == pytest.approx(0.1, rel=1e-4)
    assert f.GetParameter(1) == pytest.approx(0.2, rel=1e-4)
    assert f.GetNumberFitPoints() == 6


def test_a_parameter_that_starts_at_nothing_is_held_unless_it_has_limits(counts) -> None:
    f = ROOT.TF1("line", "[0]+[1]*x", 10, 70)
    f.SetParameters(0.5, 0.0)
    assert int(ROOT.TBinomialEfficiencyFitter(*counts).Fit(f, "Q")) == 0
    assert [f.GetParameter(0), f.GetParameter(1)] == pytest.approx([0.70886075524399961, 0.0])
    f.SetParameters(0.5, 0.0)
    f.SetParErrors([0.0, 0.0])
    f.SetParLimits(1, -0.01, 0.01)
    assert int(ROOT.TBinomialEfficiencyFitter(*counts).Fit(f, "Q")) == 0
    assert f.GetParameter(0) == pytest.approx(0.32323413601941609, rel=1e-6)
    assert f.GetParameter(1) == pytest.approx(0.01, rel=1e-6)
    assert f.GetParError(1) == pytest.approx(0.00026674970017423819, rel=1e-5)


def test_a_function_is_integrated_by_the_session_s_rule(gauss) -> None:
    f = ROOT.TF1("g", "[0]/(1+exp(([1]-x)/[2]))", 10, 50)
    f.SetParameters(0.8, 25, 0.05)
    found = f.Integral(24, 25.5, 1e-6)
    assert found == pytest.approx(float.fromhex("0x1.999a13761ce9dp-2"), rel=REL, abs=0)
    bell = ROOT.TF1("b", "exp(-x*x)*1", -5, 5)
    infinity = float("inf")
    half = 0.886226925452758
    assert bell.Integral(0, infinity, 1e-9) == pytest.approx(half, rel=1e-8)
    assert bell.Integral(-infinity, 0, 1e-9) == pytest.approx(half, rel=1e-8)
    assert bell.Integral(-infinity, infinity, 1e-9) == pytest.approx(2 * half, rel=1e-8)
    assert ROOT.TF1("p", "1/x", 0, 1).Integral(0, 1, 0) > 0
    ROOT.Math.IntegratorOneDimOptions.SetDefaultIntegrator("GaussLegendre")
    cube = ROOT.TF1("c", "x*x*x+0", 0, 2)
    assert cube.Integral(0, 2) == pytest.approx(4.0)
    assert cube._xrd.integrals([0.0, 1.0], [1.0, 2.0]).tolist() == pytest.approx([0.25, 3.75])
