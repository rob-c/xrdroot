"""The conditional batch warning, 2D simultaneous draw and step function of ``testRooAbsPdf``."""

from __future__ import annotations

import math
from typing import Any

import pytest

import xrdroot.pyroot as ROOT


def _two_dimensional_workspace() -> Any:
    ws = ROOT.RooWorkspace()
    for line in (
        "Uniform::uniform1({x[1.0, 2.], y[1.0, 2.]})",
        "Uniform::uniform2({x, y})",
        "Gaussian::gauss1(x, mu1[2., 0., 5.], 0.1)",
        "Gaussian::gauss2(x, mu1[2., 0., 5.], 0.1)",
        "Gaussian::gauss3(x, mu1[2., 0., 5.], 0.1)",
        "AddPdf::gauss12(gauss1, gauss2, 0.1)",
        "AddPdf::sig_x(gauss3, gauss12, 0.1)",
        "Uniform::sig_y(y)",
        "ProdPdf::sig(sig_y, sig_x)",
        "AddPdf::model({sig, sig_y, uniform2, uniform1}, {yield[100], yield, yield, yield})",
    ):
        ws.factory(line)
    return ws


def test_a_two_dimensional_simultaneous_draw_fills_the_x_and_y_columns() -> None:
    ws = _two_dimensional_workspace()
    sample = ROOT.RooCategory("sample", "sample", {"cat0": 0, "cat1": 1})
    sim = ROOT.RooSimultaneous("simPdf", "simultaneous pdf", sample)
    sim.addPdf(ws.pdf("model"), "cat0")
    sim.addPdf(ws.pdf("model"), "cat1")
    ROOT.RooRandom.randomGenerator().SetSeed(1337)
    data = sim.generate([sample, ws.var("x"), ws.var("y")])
    assert data.numEntries() == 800
    columns = data.to_numpy()
    assert set(columns) == {"sample", "x", "y"}
    assert set(columns["sample"].tolist()) == {0, 1}
    assert columns["x"].min() >= 1.0 and columns["x"].max() <= 2.0
    assert columns["y"].min() >= 1.0 and columns["y"].max() <= 2.0


def _conditional_workspace() -> tuple[Any, Any]:
    ws = ROOT.RooWorkspace()
    ws.factory("Product::mean1({factor[1.0, 0.0, 10.0], y[1.0, 5]})")
    ws.factory("Product::mean2({factor})")
    ws.factory("Poisson::model1(x[0, 30], mean1)")
    ws.factory("Poisson::model2(x, mean2)")
    data = ROOT.RooDataSet("d", "d", ROOT.RooArgSet(ws.var("x"), ws.var("y")))
    for i in range(4):
        ws.var("x").setVal(1.0 + i)
        ws.var("y").setVal(2.0)
        data.add(ROOT.RooArgSet(ws.var("x"), ws.var("y")))
    return ws, data


def _batch_warning(ws: Any, data: Any, model: str) -> str:
    with ROOT.RooHelpers.HijackMessageStream(
        ROOT.RooFit.INFO, ROOT.RooFit.FastEvaluations
    ) as seen:
        ws.pdf(model).createNLL(
            data,
            ROOT.RooFit.ConditionalObservables(ws.var("y")),
            ROOT.RooFit.EvalBackend("cpu"),
        )
    return str(seen.str())


def test_a_conditional_batch_likelihood_warns_only_where_its_integral_needs_y() -> None:
    ws, data = _conditional_workspace()
    assert "does not implement the faster batch" in _batch_warning(ws, data, "model1")
    assert "does not implement the faster batch" not in _batch_warning(ws, data, "model2")


def test_a_parametric_step_function_matches_the_reference_binned_likelihood() -> None:
    x = ROOT.RooRealVar("x", "x", 0.0, 1.0)
    arg = math.sqrt(-8.0 * math.log(0.5))
    gauss = ROOT.RooGaussian("gauss1", "", 10.0 - arg, 10.0, 2.0)
    formula = ROOT.RooFormulaVar("func1", "x[0]", [gauss])
    limits = ROOT.TArrayD(3)
    limits[0] = 0.0
    limits[1] = 1.0 - 1e-9
    limits[2] = 1.0
    pdf = ROOT.RooParametricStepFunction(
        "pdf", "pdf", x, [formula], limits, limits.size() - 1
    )
    assert pdf.ClassName() == "RooParametricStepFunction"
    assert pdf.getnBins() == 2
    x.setVal(0.25)
    assert pdf.getVal() == pytest.approx(0.5, rel=1e-12)
    ROOT.RooRandom.randomGenerator().SetSeed(1337)
    data = pdf.generateBinned(x, 10000)
    nll = pdf.createNLL(data, ROOT.RooFit.EvalBackend("cpu"))
    assert nll.getVal() == pytest.approx(10000 * -math.log(0.5), rel=1e-9)
