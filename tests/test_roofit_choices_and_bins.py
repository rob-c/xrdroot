"""Discrete profiling and bin-averaged fits, from ROOT's names. ROOT 6.40.04's numbers."""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.roofit.pdfs import binsampling


def test_a_density_is_averaged_over_bins_under_roots_own_name() -> None:
    assert ROOT.RooBinSamplingPdf is binsampling.RooBinSamplingPdf
    x = ROOT.RooRealVar("x", "", 0, 3)
    x.setBins(3)
    expo = ROOT.RooExponential("e", "", x, ROOT.RooRealVar("c", "", -0.5, -5, 5))
    n = ROOT.RooRealVar("n", "", 12, 0, 50)
    extended = ROOT.RooExtendPdf("ee", "", expo, n)
    data = ROOT.RooDataHist("D", "", ROOT.RooArgSet(x))
    for centre, count in ((0.5, 3), (1.5, 7), (2.5, 4)):
        x.setVal(centre)
        data.add(ROOT.RooArgSet(x), count)
    nll = extended.createNLL(data, ROOT.RooFit.IntegrateBins(0.0))
    assert nll.getVal() == pytest.approx(-5.76491770804772, rel=1e-13)


def test_the_index_of_a_choice_is_profiled_by_the_minimiser(capsys: Any) -> None:
    x = ROOT.RooRealVar("x", "", 0, 10)
    slope = ROOT.RooRealVar("l", "", -0.3, -2.0, 0.0)
    expo = ROOT.RooExponential("e", "", x, slope)
    flat = ROOT.RooUniform("u", "", ROOT.RooArgSet(x))
    index = ROOT.RooCategory("i", "")
    multi = ROOT.RooMultiPdf("mu", "", index, ROOT.RooArgList(flat, expo))
    ROOT.RooRandom.randomGenerator().SetSeed(4)
    data = expo.generate(ROOT.RooArgSet(x), 200)
    minimiser = ROOT.RooMinimizer(multi.createNLL(data))
    minimiser.setPrintLevel(-1)
    minimiser.minimize("Minuit2", "Migrad")
    assert index.getIndex() == 1
    assert "DP Best Indices: [1]" in capsys.readouterr().out
