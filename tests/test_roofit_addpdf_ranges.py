"""The coefficient ranges, copies and curve identity that ``testRooAddPdf.cxx`` pins."""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT


def histograms() -> tuple[Any, Any, Any]:
    x = ROOT.RooRealVar("x", "x", 0, 4)
    x.setBins(4)
    for name, low, high in (("B1", 0, 2), ("B2", 2, 4), ("FULL", 0, 4)):
        x.setRange(name, low, high)
    first = ROOT.RooDataHist("dh1", "dh1", ROOT.RooArgSet(x))
    second = ROOT.RooDataHist("dh2", "dh2", ROOT.RooArgSet(x))
    for index in range(4):
        first.set(index, index + 1, 0.0)
        second.set(index, 4.0 - index, 0.0)
    pdf1 = ROOT.RooHistPdf("pdf1", "pdf1", x, first)
    pdf2 = ROOT.RooHistPdf("pdf2", "pdf2", x, second)
    fraction = ROOT.RooRealVar("frac", "frac", 0.5, 0, 1)
    model = ROOT.RooAddPdf("pdf", "pdf", ROOT.RooArgList(pdf1, pdf2), fraction)
    return x, model, ROOT.RooArgSet(x)


@pytest.mark.parametrize("fixed_norm", [False, True])
def test_a_sum_keeps_fractions_referred_to_a_fixed_coefficient_range(fixed_norm: bool) -> None:
    x, model, norm = histograms()
    x.setRange(2, 4)
    model.fixCoefRange("FULL")
    if fixed_norm:
        model.fixCoefNormalization(norm)
    assert model.getCoefRange() == "FULL"
    for value in (2.5, 3.5):
        x.setVal(value)
        assert model.getVal(norm) == pytest.approx(0.5, abs=1e-6)


def test_fixing_added_coefficients_walks_every_sum_below_the_model() -> None:
    x = ROOT.RooRealVar("x", "x", 5, 0, 10)
    y = ROOT.RooRealVar("y", "y", 5, 0, 10)
    uniform_x = ROOT.RooUniform("uniform_x", "", x)
    uniform_y = ROOT.RooUniform("uniform_y", "", y)
    model = ROOT.RooAddPdf(
        "model", "", ROOT.RooArgList(uniform_x, uniform_y), ROOT.RooFit.RooConst(0.5)
    )
    norm = ROOT.RooArgSet(x, y)
    model.fixAddCoefNormalization(norm)
    assert model.getCoefNormalization().names() == ["x", "y"]
    assert model.getVal(norm) == pytest.approx(0.01, rel=1e-12)
    model.fixAddCoefRange("FULL")
    assert model.getCoefRange() == "FULL"


def test_a_copied_workspace_owns_its_own_variables_and_models() -> None:
    source = ROOT.RooWorkspace("w1")
    source.factory("x[3., 0., 10.]")
    source.var("x").setRange("range_int", 0.0, 4.0)
    source.factory(
        "AddPdf::sum(Gaussian(x, mean1[1.], sigma1[2., 0.1, 10.]), "
        "Gaussian(x, mean2[5.], sigma2[10., 0.1, 10.]), coef[0.3])"
    )
    copied = ROOT.RooWorkspace(source)
    assert copied.GetName() == "w1"
    assert copied.var("x") is not source.var("x")
    assert copied.pdf("sum") is not source.pdf("sum")
    before = source.pdf("sum").createIntegral(
        source.var("x"), ROOT.RooArgSet(source.var("x")), "range_int"
    ).getVal()
    for workspace in (source, copied):
        workspace.var("x").setRange("fixCoefRange", 0.0, 1.0)
        workspace.pdf("sum").fixCoefRange("fixCoefRange")
    after_source = source.pdf("sum").createIntegral(
        source.var("x"), ROOT.RooArgSet(source.var("x")), "range_int"
    ).getVal()
    after_copy = copied.pdf("sum").createIntegral(
        copied.var("x"), ROOT.RooArgSet(copied.var("x")), "range_int"
    ).getVal()
    assert after_source != before
    assert after_copy == after_source


def test_a_ranged_likelihood_with_a_sum_coefficient_range_has_two_component_integrals() -> None:
    x = ROOT.RooRealVar("x", "", 0, 1)
    model = ROOT.RooAddPdf(
        "a",
        "",
        ROOT.RooArgList(
            ROOT.RooGaussian("g", "", x, 0.5, 0.2),
            ROOT.RooUniform("u", "", x),
        ),
        ROOT.RooRealVar("f", "", 0.5, 0, 1),
    )
    data = ROOT.RooDataSet("d", "d", ROOT.RooArgSet(x))
    for value in (0.1, 0.5, 0.9):
        x.setVal(value)
        data.add(ROOT.RooArgSet(x))
    x.setRange("limited", 0.2, 0.8)
    nll = model.createNLL(
        data,
        ROOT.RooFit.Range("limited"),
        ROOT.RooFit.SumCoefRange("limited"),
        ROOT.RooFit.EvalBackend("cpu"),
    )
    assert model.getCoefRange() == "limited"
    nodes = ROOT.RooArgList()
    nll.treeNodeServerList(nodes)
    assert sum(node.InheritsFrom("RooRealIntegral") for node in nodes) == 2


def test_a_curve_identity_checks_its_interior_and_reports_a_tolerance(capsys: Any) -> None:
    reference = ROOT.RooCurve("ref", "", [0, 1, 2, 3, 4, 5], [0, 1, 4, 9, 16, 25])
    same_inside = ROOT.RooCurve("same", "", [0, 1, 2, 3, 4, 5], [99, 99, 4, 9, 99, 99])
    assert reference.isIdentical(same_inside) is True
    moved = ROOT.RooCurve("moved", "", [0, 1, 2, 3, 4, 5], [0, 1, 4.1, 9, 16, 25])
    assert reference.isIdentical(moved, verbose=False) is False
    assert reference.isIdentical(moved) is False
    printed = capsys.readouterr().out
    assert "RooCurve::isIdentical[  2] Y tolerance exceeded" in printed
    assert "[Nearest point from ref: j=2" in printed
    assert reference.findPoint(2.4, 0.1) == -1
    assert reference.interpolate(2.5) == pytest.approx(6.5)
