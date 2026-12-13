"""``MCMCInterval`` of chains made by hand, and ``MCMCCalculator``'s settings.

A chain of four points in ``x`` over four bins, weights 1, 3, 5 and 1: the
shortest interval gathers the heaviest bins until they hold the level -
strictly, or ROOT's way of stepping back - and the tail-fraction interval
walks in from each end. The chains that cannot give an interval - all
burn-in, a level out of range, an interval type unset - say so as ROOT does.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.roostats.markov import MarkovChain
from xrdroot.roostats.mcmc import MCMCCalculator, MCMCInterval, kTailFraction


def chain(points: list[tuple[float, float]]) -> tuple[Any, Any]:
    x = ROOT.RooRealVar("x", "x", 0, 4)
    x.setBins(4)
    made = MarkovChain()
    for value, weight in points:
        x.setVal(value)
        made.Add(ROOT.RooArgSet(x), 0.0, weight)
    return x, made


def interval(points: Any = None, cl: float = 0.7, **settings: Any) -> tuple[Any, Any]:
    x, made = chain(points or [(0.5, 1), (1.5, 3), (2.5, 5), (3.5, 1)])
    found = MCMCInterval("i", ROOT.RooArgSet(x), made)
    for name, value in settings.items():
        getattr(found, name)(value)
    found.SetConfidenceLevel(cl)
    return x, found


def test_the_shortest_interval_is_the_heaviest_bins_holding_the_level() -> None:
    x, found = interval()
    assert (found.LowerLimit(x), found.UpperLimit(x)) == (1.5, 2.5)
    assert (found.GetHistCutoff(), found.GetActualConfidenceLevel()) == (3.0, 0.8)
    x.setVal(2.5)
    inside = found.IsInInterval(ROOT.RooArgSet(x))
    x.setVal(0.5)
    assert (inside, found.IsInInterval(ROOT.RooArgSet(x))) == (True, False)
    found.SetConfidenceLevel(1.5)  # the bins made once; a level no bins reach
    assert found.GetActualConfidenceLevel() == 1.0
    assert (found.CheckParameters(ROOT.RooArgSet(x)), len(found.GetParameters())) == (True, 1)
    other = ROOT.RooRealVar("y", "y", -1, 1)
    assert (found.LowerLimit(other), found.UpperLimit(other)) == (-1.0, 1.0)


def test_a_loose_interval_steps_back_and_raises_its_cutoff() -> None:
    _, found = interval(SetHistStrict=False)
    assert (found.GetHistCutoff(), found.GetActualConfidenceLevel()) == (5.0, 0.5)
    even = [(0.5, 2), (1.5, 2), (2.5, 2), (3.5, 2)]
    _, loose = interval(even, 0.7, SetHistStrict=False)
    assert (loose.GetHistCutoff(), loose.GetActualConfidenceLevel()) == (3.0, 0.0)
    _, strict = interval(even, 0.5)  # ties with the cutoff all counted in
    assert (strict.GetHistCutoff(), strict.GetActualConfidenceLevel()) == (2.0, 1.0)


def test_a_chain_all_burn_in_has_no_interval(capsys: Any) -> None:
    x, found = interval(SetNumBurnInSteps=10)
    assert (found.GetHistCutoff(), found.LowerLimit(x), found.UpperLimit(x)) == (-1.0, 0.0, 4.0)
    out = capsys.readouterr().out
    assert "MCMCInterval::CreateDataHist: creation of histogram failed" in out
    assert "In MCMCInterval::LowerLimitByDataHist: couldn't determine cutoff." in out
    assert "Returning param.getMax()." in out
    x, tail = interval(SetNumBurnInSteps=10, SetIntervalType=kTailFraction,
                       SetLeftSideTailFraction=0.5)  # fmt: skip
    assert (tail.LowerLimit(x), tail.UpperLimit(x)) == (-math.inf, math.inf)
    assert "MCMCInterval::CreateVector: creation of vector failed" in capsys.readouterr().out


def test_the_tail_fraction_interval_walks_in_from_each_end() -> None:
    x, found = interval(cl=0.6, SetIntervalType=kTailFraction, SetLeftSideTailFraction=0.5)
    found.SetConfidenceLevel(0.6)  # the vector made once
    assert (found.LowerLimit(x), found.UpperLimit(x)) == (0.5, 3.5)
    assert found.GetActualConfidenceLevel() == pytest.approx(0.8)
    x.setVal(2.0)
    assert (found.IsInInterval(ROOT.RooArgSet(x)), found.GetIntervalType()) == (True, kTailFraction)
    x, everything = interval(cl=0.0, SetIntervalType=kTailFraction, SetLeftSideTailFraction=1.0)
    assert everything.LowerLimit(x) == 3.5  # the low tail takes every point


def test_what_an_interval_cannot_be_is_said(capsys: Any) -> None:
    interval(SetIntervalType=kTailFraction, SetLeftSideTailFraction=1.5)
    interval(SetIntervalType=99)
    x, made = chain([(0.5, 1)])
    y = ROOT.RooRealVar("y", "y", 0, 1)
    two = MCMCInterval("two", ROOT.RooArgSet(x, y), made)
    two.SetIntervalType(kTailFraction)
    two.SetLeftSideTailFraction(0.5)
    two.SetConfidenceLevel(0.9)
    two.SetAxes(ROOT.RooArgList(x))
    two.SetAxes(ROOT.RooArgList(y, x))
    assert [a.GetName() for a in two.GetAxes()] == ["y", "x"]
    out = capsys.readouterr().out
    for said in ("Fraction must be in the range [0, 1].  1.5is not allowed.",
                 "MCMCInterval::DetermineInterval(): Error: Interval type not set",
                 "Can only find a tail-fraction interval for 1-D intervals",
                 "number of variables in axes (1) doesn't match number of parameters (2)"):
        assert said in out
    assert MCMCInterval("empty").IsInInterval(ROOT.RooArgSet(x)) is False
    _, found = interval()
    assert found.GetPosteriorHist().GetName() == "MCMCposterior_hist"


def test_a_density_and_a_sparse_histogram_find_about_what_the_histogram_does() -> None:
    x, binned = interval()
    _, sparse = interval(SetUseSparseHist=True)
    _, keys = interval(SetUseKeys=True)
    ends = [(one.LowerLimit(x), one.UpperLimit(x)) for one in (binned, sparse, keys)]
    assert ends[0] == pytest.approx(ends[1], rel=1e-12)
    assert ends[0] == pytest.approx(ends[2], abs=2 * (x.getMax() - x.getMin()) / x.numBins())


def test_the_calculator_passes_its_settings_to_the_chain_and_the_interval(capsys: Any) -> None:
    from test_roostats_bayes_mcmc import gaussian, helped

    w, _config, data = gaussian("mu,sigma")
    mc = MCMCCalculator()
    assert mc.GetInterval() is None
    mc.SetData(data)
    mc.SetPdf(w["normal"])
    mc.SetPriorPdf(None)
    mc.SetParameters(ROOT.RooArgSet(w["mu"], w["sigma"]))
    mc.SetNuisanceParameters(ROOT.RooArgSet())
    mc.SetTestSize(-1)
    assert mc.GetInterval() is None
    assert "Test size/Confidence level not set." in capsys.readouterr().out
    mc.SetTestSize(0.1)
    mc.SetChainParameters(ROOT.RooArgSet(w["mu"], w["sigma"]))
    mc.SetProposalFunction(helped(w).GetProposalFunction())
    mc.SetNumIters(30)
    mc.SetNumBurnInSteps(0)
    mc.SetNumBins(0)
    mc.SetAxes(ROOT.RooArgList(w["sigma"], w["mu"]))
    mc.SetUseKeys(False)
    mc.SetUseSparseHist(False)
    mc.SetEpsilon(0.1)
    mc.SetDelta(0.1)
    mc.SetIntervalType(0)
    mc.SetLeftSideTailFraction(2.0)
    assert "Fraction must be in the range [0, 1].  2is not allowed." in capsys.readouterr().out
    found = mc.GetInterval()
    assert (mc.Size(), mc.ConfidenceLevel(), found.GetNumBurnInSteps()) == (0.1, 0.9, 0)
    assert [a.GetName() for a in found.GetAxes()] == ["sigma", "mu"]


KEYS = "[#0] ERROR:InputArguments -- MCMCInterval::CreateKeysPdf: creation of Keys PDF failed: "
KEYS += "Number of burn-in steps (num steps to ignore) >= number of steps in Markov chain.\n"


def test_a_chain_its_burn_in_is_the_whole_of_has_no_keys_interval_and_says_so(capsys: Any) -> None:
    """ROOT 6.40's answers and lines, as rs401d_FeldmanCousins.C's twenty steps give them."""
    x, found = interval(SetUseKeys=True, SetNumBurnInSteps=5000)
    assert capsys.readouterr().out == KEYS
    assert (found.GetActualConfidenceLevel(), found.GetUseKeys()) == (0.0, True)
    assert found.GetKeysPdfCutoff() == -math.inf and found.GetPosteriorKeysPdf() is None
    capsys.readouterr()
    checked = "check that the number of burn in steps < number of total steps in the Markov chain."
    eval_error = "[#0] ERROR:Eval -- in MCMCInterval::"
    assert found.GetKeysMax() == 0.0
    assert capsys.readouterr().out == (
        f"{KEYS}{KEYS}{eval_error}KeysMax(): couldn't find Keys max value, {checked}  Returning 0\n"
    )
    assert (found.LowerLimit(x), found.UpperLimit(x)) == (x.getMin(), x.getMax())
    assert capsys.readouterr().out == "".join(
        f"{KEYS}{KEYS}{eval_error}{side}LimitByKeys(): couldn't find {side.lower()} limit, "
        f"{checked}  Returning param.{end}()\n"
        for side, end in (("Lower", "getMin"), ("Upper", "getMax"))
    )


def test_a_plot_of_an_interval_with_no_keys_density_says_so(capsys: Any) -> None:
    """One parameter's has its ends at its limits; two have nothing drawn."""
    _, found = interval(SetUseKeys=True, SetNumBurnInSteps=5000)
    capsys.readouterr()
    ROOT.RooStats.MCMCIntervalPlot(found).Draw()
    said = capsys.readouterr().out.splitlines()
    assert said[1].endswith("::DrawPosteriorKeysPdf: Couldn't get posterior Keys PDF.")
    assert ["KeysMax" in said[4], "UpperLimit" in said[7], "LowerLimit" in said[10]] == [True] * 3
    x, y = (ROOT.RooRealVar(name, name, 0, 1) for name in "xy")
    two = ROOT.RooStats.MCMCInterval("two", ROOT.RooArgSet(x, y), found.GetChain())
    two.SetUseKeys(True)
    two.SetNumBurnInSteps(5000)
    ROOT.RooStats.MCMCIntervalPlot(two).Draw()
    level = "Error in MCMCInterval::GetPosteriorKeysPdf: confidence level not set \n"
    assert capsys.readouterr().out == f"[#0] ERROR:InputArguments -- {level}{KEYS}" + (
        "[#0] ERROR:InputArguments -- MCMCIntervalPlot::DrawKeysPdfInterval: "
        "Couldn't get posterior Keys PDF.\n"
    )


def keys_chain(names: str) -> tuple[Any, Any]:
    """A short chain in the parameters ``names`` and its 80% keys interval."""
    from xrdroot.roostats.markov import MarkovChain

    params = [ROOT.RooRealVar(name, name, 0, 4) for name in names]
    chain = MarkovChain()
    for value, weight in ((0.5, 2), (1.25, 3), (1.75, 2), (2.0, 4), (3.25, 1)):
        for at, one in enumerate(params):
            one.setVal(value if at == 0 else (3.0 * value) % 4.0)
            one.setBins(10)
        chain.Add(ROOT.RooArgSet(*params), 0.0, weight)
    found = ROOT.RooStats.MCMCInterval("k", ROOT.RooArgSet(*params), chain)
    found.SetUseKeys(True)
    found.SetEpsilon(0.1)
    found.SetConfidenceLevel(0.8)
    return params, found


def drawn(found: Any, title: str = "") -> list[Any]:
    """What ``MCMCIntervalPlot`` puts on a canvas of its own."""
    canvas = ROOT.TCanvas("keys", "keys")
    plot = ROOT.RooStats.MCMCIntervalPlot(found)
    if title:
        plot.SetTitle(title)
    plot.SetLineColor(ROOT.kBlue)
    plot.Draw()
    return [plot, *canvas.GetListOfPrimitives()]


def test_a_keys_density_is_drawn_over_the_shade_of_its_interval(capsys: Any) -> None:
    (x,), found = keys_chain("x")
    plot, _, shade, curve, _, lower, upper = drawn(found)
    frame = plot._posterior[1]
    assert (frame.GetTitle(), frame.GetYaxis().GetTitle()) == ("", "Posterior for parameter x")
    assert (shade.GetFillColor(), shade.GetN() < curve.GetN()) == (ROOT.kGray, True)
    assert curve.interpolate(2.0) == pytest.approx(found.GetKeysMax(), rel=0.2)
    assert (lower.GetX1(), upper.GetX1()) == (found.LowerLimit(x), found.UpperLimit(x))
    assert lower.GetY2() == found.GetKeysMax()


def test_two_parameters_keys_interval_is_a_contour_of_the_density(capsys: Any) -> None:
    _, found = keys_chain("xy")
    contour = drawn(found, "Two")[1]
    assert (contour.GetTitle(), contour.GetNbinsX(), contour.GetLineColor()) == (
        "Two", 10, ROOT.kBlue)  # fmt: skip
    assert contour.GetContourLevel(0) == found.GetKeysPdfCutoff()
    assert contour.GetMaximum() > found.GetKeysPdfCutoff()


def test_three_parameters_keys_interval_has_no_picture(capsys: Any) -> None:
    _, found = keys_chain("x")
    three = [ROOT.RooRealVar(name, name, 0, 1) for name in "abc"]
    more = ROOT.RooStats.MCMCInterval("m", ROOT.RooArgSet(*three), found.GetChain())
    more.SetUseKeys(True)
    capsys.readouterr()
    ROOT.RooStats.MCMCIntervalPlot(more).Draw()
    assert capsys.readouterr().out == (
        "[#0] ERROR:InputArguments -- MCMCIntervalPlot::DrawKeysPdfInterval:  Sorry: 3-D plots "
        "not currently supported\n"
    )
