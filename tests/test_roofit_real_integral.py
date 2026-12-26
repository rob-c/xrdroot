"""``RooRealIntegral``: ROOT 6.40.04's variables, servers and linear observables."""

from __future__ import annotations

import pytest
from pycxx.std.valuecopy import value_copy
from pyroofit.pdfs.genprodproj import RooGenProdProj

import xrdroot.pyroot as ROOT


def _flags(node: object, host: object) -> list[tuple[str, bool, bool]]:
    return [
        (one.GetName(), one.isValueServer(host), one.isShapeServer(host))
        for one in node.servers()
    ]


def _gaussian_workspace() -> tuple[object, object, object, object]:
    ws = ROOT.RooWorkspace()
    ws.factory("Product::mu_mod({mu[-0.005, -5.0, 5.0], 10.0})")
    ws.factory("Gaussian::gauss(x[0, 1], mu_mod, 2.0)")
    return ws, ws.var("x"), ws.pdf("gauss"), ws.function("mu_mod")


def test_an_integral_lists_its_servers_in_roofits_order() -> None:
    assert ROOT.RooGenProdProj is RooGenProdProj
    _, x, gauss, mu_mod = _gaussian_workspace()
    integral = gauss.createIntegral(x)
    assert integral.GetName() == "gauss_Int[x]"
    assert _flags(integral, integral) == [
        ("x", False, True),
        ("gauss", False, False),
        ("mu_mod", True, False),
        ("2", True, False),
    ]
    assert x.isShapeServer(integral)
    assert mu_mod.isValueServer(integral)


def test_an_integral_names_its_analytic_and_numeric_variables() -> None:
    _, x, gauss, _ = _gaussian_workspace()
    integral = gauss.createIntegral(x)
    assert [one.GetName() for one in integral.anaIntVars()] == ["x"]
    assert [one.GetName() for one in integral.numIntRealVars()] == []
    assert [one.GetName() for one in integral.intVars()] == ["x"]


def test_an_integral_reports_its_function_range_and_normalisation_set() -> None:
    _, x, gauss, _ = _gaussian_workspace()
    integral = gauss.createIntegral(x)
    assert integral.isValid() is True
    assert integral.integrand() is gauss
    assert integral.intRange() is None
    assert integral.funcNormSet() is None


def test_an_integrals_servers_sort_and_copy_as_a_collection() -> None:
    _, x, gauss, _ = _gaussian_workspace()
    integral = gauss.createIntegral(x)
    ordered = ROOT.RooArgList(integral.servers().begin(), integral.servers().end())
    ordered.sort()
    assert [one.GetName() for one in ordered] == ["2", "gauss", "mu_mod", "x"]
    shared = value_copy(ordered)
    assert shared is not ordered
    assert list(shared) == list(ordered)
    assert any(one is x for one in shared)


def test_a_linear_observable_is_integrated_through_its_jacobian() -> None:
    x = ROOT.RooRealVar("x", "x", 0, -10, 10)
    x.setBins(10)
    data = ROOT.RooDataHist("dh", "dh", ROOT.RooArgList(x))
    for index in range(x.numBins()):
        data.set(index, 10.0, 0.0)
    shift = ROOT.RooRealVar("shift", "shift", 2.0, -10, 10)
    slope = ROOT.RooRealVar("slope", "slope", 1.0)
    shifted = ROOT.RooLinearVar("x_shifted", "x_shifted", x, slope, shift)
    density = ROOT.RooHistPdf("pdf", "pdf", shifted, x, data)
    integral = ROOT.RooRealIntegral("integ", "integ", density, ROOT.RooArgList(x), None, None)
    assert integral.getVal() == 90.0
    assert [one.GetName() for one in integral.anaIntVars()] == ["x_shifted"]
    assert [one.GetName() for one in integral.intVars()] == ["x_shifted"]
    assert density.createIntegral(ROOT.RooArgSet(x)).GetName() == "pdf_Int[x]"
    assert density.createIntegral(ROOT.RooArgSet(shifted)).GetName() == "pdf_Int[x_shifted]"
    assert density.createIntegral(ROOT.RooArgSet(shifted)).getVal() == 90.0


def test_a_linear_gaussian_reports_the_transformed_observable() -> None:
    ws = ROOT.RooWorkspace()
    ws.factory("LinearVar::x2(x[0, 1], 1, 0)")
    ws.factory("LinearVar::y2(y[0, 1], 1, 0)")
    ws.factory("Gaussian::gauss2(x2, y2, 0.2)")
    x, y, gauss2 = ws.var("x"), ws.var("y"), ws.pdf("gauss2")
    integral = gauss2.createIntegral(ROOT.RooArgSet(y), NormSet=ROOT.RooArgSet(x, y))
    assert integral.GetName() == "gauss2_Int[y]_Norm[x,y]"
    assert integral.getVal() == pytest.approx(1.1750993663032119, rel=1e-12)
    assert [one.GetName() for one in integral.anaIntVars()] == ["y2"]
    assert _flags(integral, integral) == [
        ("y2", False, False),
        ("gauss2", False, False),
        ("y", False, True),
        ("1", True, False),
        ("0", True, False),
        ("x2", True, False),
        ("0.2", True, False),
    ]


def test_a_projected_pdf_exposes_its_projected_variable_as_a_shape_server() -> None:
    ws = ROOT.RooWorkspace()
    ws.factory("Product::mu_mod({mu[-0.005, -5.0, 5.0], 10.0})")
    ws.factory("Gaussian::gauss(x[0, 1], mu_mod, sigma[1, 0.5, 2.0])")
    x, sigma, gauss, mu_mod = (
        ws.var("x"),
        ws.var("sigma"),
        ws.pdf("gauss"),
        ws.function("mu_mod"),
    )
    projected = ROOT.RooProjectedPdf("gaussProj", "", gauss, sigma)
    assert _flags(projected, projected) == [
        ("gauss", False, False),
        ("sigma", False, True),
        ("x", True, False),
        ("mu_mod", True, False),
    ]
    integral = projected.createIntegral(x, gauss.getIntegratorConfig(), None)
    assert len(integral.servers()) == 4
    assert x.isShapeServer(integral)
    assert mu_mod.isValueServer(integral)
    assert sigma.isShapeServer(integral)
    assert not sigma.isValueServer(integral)
