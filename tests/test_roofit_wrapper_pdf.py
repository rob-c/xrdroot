"""``RooWrapperPdf``: a function of the observables, used where RooFit asks for a density.

RooFit has interfaces that take a pdf and a function that describes the data the
same way but is not one. Wrapping it divides it by its integral; with
``selfNormalized`` it only changes the type. The fit here is the acceptance
case: the same events, the same formula, and the same answer as the
``RooGenericPdf`` of that formula, to the bit.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.roofit.functions import RooFormulaVar
from xrdroot.roofit.pdfs.basic import RooPolynomial
from xrdroot.roofit.pdfs.generic import RooGenericPdf
from xrdroot.roofit.pdfs.wrapper import RooWrapperPdf
from xrdroot.roofit.variables import RooConstVar, RooRealVar

#: A cubic that stays positive over [-5, 5], and the formula of it both densities use.
FORMULA = "a0 + a1*x + a2*x*x"


def model(kind: str = "wrapper") -> tuple[RooRealVar, list[RooRealVar], Any]:
    """The same polynomial as a wrapper round a formula, or as a generic pdf."""
    x = RooRealVar("x", "x", -4.0, -5.0, 5.0)
    a0 = RooRealVar("a0", "a0", 1.0, 0.1, 3.0)
    a1 = RooRealVar("a1", "a1", 0.1, -1.0, 1.0)
    a2 = RooRealVar("a2", "a2", 0.2, 0.05, 2.0)
    parameters = [a0, a1, a2]
    if kind == "wrapper":
        function = RooFormulaVar("formula", "formula", FORMULA, [a0, a1, a2, x])
        return x, parameters, RooWrapperPdf("model", "model", function)
    return x, parameters, RooGenericPdf("model", "model", FORMULA, [a0, a1, a2, x])


def test_a_wrapped_function_is_divided_by_its_integral_as_a_density_is() -> None:
    """ROOT's own number for this formula over [-5, 5] at ``x = -4``: 3.8 over 26.6667."""
    x, _, wrapped = model()
    assert wrapped.getVal() == pytest.approx(3.8000000000000003, rel=1e-14)
    assert wrapped.getVal([x]) == pytest.approx(0.14250000000000002, rel=1e-14)


def test_a_wrapper_of_an_already_normalised_function_leaves_its_values_alone() -> None:
    """``selfNormalized``: the effect is the type only, as ROOT's documentation says."""
    x, _, _ = model()
    function = RooFormulaVar("formula", "formula", FORMULA, [RooRealVar("a0", "a0", 1.0),
                                                             RooRealVar("a1", "a1", 0.1),
                                                             RooRealVar("a2", "a2", 0.2),
                                                             x])  # fmt: skip
    already = RooWrapperPdf("already", "already", function, True)
    assert already.selfNormalized() is True
    assert already.getVal([x]) == pytest.approx(3.8000000000000003, rel=1e-14)
    assert RooWrapperPdf("plain", "plain", function).selfNormalized() is False


def test_a_wrapper_fits_the_same_events_to_the_same_parameters_as_a_generic_pdf() -> None:
    """One formula, one dataset, two densities: the answers agree to the bit."""
    x, parameters, wrapped = model()
    for one, value in zip(parameters, (1.5, 0.3, 0.4), strict=True):
        one.setVal(value)
    data = wrapped.generate(x, 3000)
    found = {}
    for kind in ("wrapper", "generic"):
        _, parameters, density = model(kind)
        result = density.fitTo(data, PrintLevel=-1, Save=True)
        found[kind] = ([one.getVal() for one in parameters], result.minNll())
    assert found["wrapper"][0] == found["generic"][0]
    assert found["wrapper"][1] == found["generic"][1]


def test_the_wrapper_takes_the_wrapped_functions_closed_form_integral() -> None:
    """A polynomial's integral is exact, so the wrapped density's must be the same number."""
    x = RooRealVar("x", "x", 0.5, -10.0, 10.0)
    coefs = [RooConstVar("a1", "a1", 0.25), RooConstVar("a2", "a2", 0.5)]
    polynomial = RooPolynomial("pol", "pol", x, coefs)
    wrapped = RooWrapperPdf("wrapped", "wrapped", polynomial)
    assert wrapped.function() is polynomial
    assert wrapped.analytic_names(frozenset({"x"}), None) == frozenset({"x"})
    assert wrapped.integral_code(frozenset({"x"})) == polynomial.integral_code(frozenset({"x"}))
    exact = float(polynomial.createIntegral(x).getVal())
    assert float(wrapped.createIntegral(x).getVal()) == pytest.approx(exact, rel=1e-15)
    # 1 + 0.25 x + 0.5 x^2 over [-10, 10]: 20 + 0.5 * 2000 / 3, the linear term vanishing.
    assert exact == pytest.approx(353.33333333333337, rel=1e-14)


def test_a_curve_of_the_wrapper_is_the_curve_of_the_density_it_stands_for() -> None:
    """``plotOn``: the same points, the same curve as the ``RooGenericPdf`` of that formula."""
    x, _, wrapped = model()
    assert wrapped.plot_sampling_hint("x", -5.0, 5.0) is None
    wrapped_frame, generic_frame = x.frame(), x.frame()
    wrapped.plotOn(wrapped_frame)
    model("generic")[2].plotOn(generic_frame)
    drawn, other = wrapped_frame.getObject(0), generic_frame.getObject(0)
    assert (drawn.GetName(), other.GetName()) == ("model_Norm[x]", "model_Norm[x]")
    assert [drawn.Eval(point) for point in (-4.0, 0.0, 3.0)] == pytest.approx(
        [other.Eval(point) for point in (-4.0, 0.0, 3.0)], rel=1e-12
    )


def test_the_wrapper_is_a_density_of_the_functions_own_observables() -> None:
    """Its proxies are the function's, so a fit floats the same parameters."""
    x, _parameters, wrapped = model()
    assert [one.GetName() for one in wrapped.servers()] == ["formula"]
    assert wrapped.dependents() == frozenset({"x", "a0", "a1", "a2"})
    assert [one.GetName() for one in wrapped.getParameters([x])] == ["a0", "a1", "a2"]
    x.setVal(2.0)
    assert wrapped.compute({}) == pytest.approx(1.0 + 0.2 + 0.8, rel=1e-14)
    assert np.isclose(wrapped.getVal([x]), 2.0 / 26.666666666666668, rtol=1e-10)
