"""A density's curve averaged over the values data has of its other observables (``ProjWData``).

The numbers are ROOT 6.40.04's, of the same objects.
"""

from __future__ import annotations

from typing import Any

import pytest

from xrdroot.roofit.collections import RooArgList, RooArgSet
from xrdroot.roofit.data.dataset import RooDataSet
from xrdroot.roofit.fitting import fit
from xrdroot.roofit.pdfs.addpdf import RooAddPdf
from xrdroot.roofit.pdfs.basic import RooExponential, RooGaussian, RooPolynomial, RooUniform
from xrdroot.roofit.pdfs.prodpdf import RooProdPdf
from xrdroot.roofit.variables import RooRealVar, real_constant

ONLY = "plotOn(w) only the following components of the projection data will be used: (y)"


def test_an_averaged_curve_keeps_its_fractions_those_of_every_observable(
    capsys: Any, monkeypatch: Any
) -> None:
    monkeypatch.setattr(fit, "_SAID_LIBRARY", [False])
    x, y = RooRealVar("x", "x", 0, 10), RooRealVar("y", "y", 0, 4)
    c = real_constant
    peak = RooProdPdf("p", "", RooGaussian("g2", "", x, c(5), c(1)),
                      RooExponential("ey", "", y, c(-1)))  # fmt: skip
    flat = RooProdPdf("q", "", RooPolynomial("b", "", x, RooArgList(c(0.2))),
                      RooUniform("uy", "", y))  # fmt: skip
    model = RooAddPdf("w", "", RooArgList(peak, flat), RooRealVar("f", "", 0.4, 0, 1))
    data, rest = RooDataSet("e", "e", RooArgSet(x, y)), RooDataSet("r", "r", RooArgSet(y))
    x.setVal(5.0)
    for value in (0.5, 1.0, 3.0):
        y.setVal(value)
        data.add(RooArgSet(x, y))
        rest.add(RooArgSet(y))
    frame = x.frame(Bins=4)
    data.plotOn(frame)
    for source, said in ((data, True), (rest, False)):
        capsys.readouterr()
        model.plotOn(frame, ProjWData=source)
        curve = frame.getCurve()
        assert curve.GetName() == "w_Norm[x]_DataAvg[y]"
        assert [curve.Eval(at) for at in (2.0, 5.0, 8.0)] == pytest.approx(
            [0.322893418092709, 1.67766190256694, 0.586704728105033], rel=1e-9
        )
        printed = capsys.readouterr().out
        assert (ONLY in printed) is said
        assert ("using generic CPU library" in printed) is said  # once, by the first
    assert frame.getHist() is None and frame.getHist("h_e") is frame.getObject(0)
    assert frame.getCurve("nothing") is None
