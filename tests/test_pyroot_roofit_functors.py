"""``RooClassFactory`` and the RooFunctor bindings ROOT's translated C++ uses."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError


def test_class_factory_builds_a_pdf_and_a_function_from_formulas():
    x = ROOT.RooRealVar("x", "x", 4.0, 0, 10)
    mu = ROOT.RooRealVar("mu", "mu", 5.0, 0, 10)
    sigma = ROOT.RooRealVar("sigma", "sigma", 2.0, 0.1, 10)
    pdf = ROOT.RooClassFactory.makePdfInstance(
        "model", "std::exp(-0.5 * (x - mu)*(x - mu) / (sigma * sigma))", [x, mu, sigma]
    )
    fn = ROOT.RooClassFactory.makeFunctionInstance("fn", "x + mu", [x, mu])
    expect(
        (type(pdf).__name__, "RooGenericPdf"),
        (pdf.getVal(), pytest.approx(0.8824969025845955)),
        (pdf.getVal(ROOT.RooArgSet(x)), pytest.approx(0.17824636391379145)),
        (type(fn).__name__, "RooFormulaVar"),
        (fn.getVal(), 9.0),
    )


def test_class_factory_accepts_roots_class_name_and_rejects_a_bad_arity():
    x = ROOT.RooRealVar("x", "x", 2.0, 0, 10)
    named = ROOT.RooClassFactory.makePdfInstance("MyClass", "model", "x * x", [x])
    fn = ROOT.RooClassFactory.makeFunctionInstance("MyFunc", "fn", "x + 1", [x])
    expect((named.GetName(), "model"), (named.getVal(), 4.0))
    expect((fn.GetName(), "fn"), (fn.getVal(), 3.0))
    with pytest.raises(TypeError, match="three to five arguments"):
        ROOT.RooClassFactory.makePdfInstance("only", "two")


def test_class_factory_accepts_the_four_argument_overload_with_an_integral():
    x = ROOT.RooRealVar("x", "x", 2.0, 0, 10)
    pdf = ROOT.RooClassFactory.makePdfInstance("model", "x", [x], "")
    fn = ROOT.RooClassFactory.makeFunctionInstance("fn", "x", [x], "")
    expect((pdf.getVal(), 2.0), (fn.getVal(), 2.0))
    with pytest.raises(UnsupportedFeatureError, match="custom integral expression"):
        ROOT.RooClassFactory.makePdfInstance("model", "x", [x], "x")
    with pytest.raises(UnsupportedFeatureError, match="custom integral expression"):
        ROOT.RooClassFactory.makeFunctionInstance("fn", "x", [x], "x")


def test_class_factory_accepts_the_named_overload_with_an_integral():
    x = ROOT.RooRealVar("x", "x", 2.0, 0, 10)
    pdf = ROOT.RooClassFactory.makePdfInstance("MyClass", "model", "x", [x], "")
    expect((pdf.GetName(), "model"), (pdf.getVal(), 2.0))
    with pytest.raises(UnsupportedFeatureError, match="custom integral expression"):
        ROOT.RooClassFactory.makePdfInstance("MyClass", "model", "x", [x], "x")


def test_functor_binding_evaluates_a_multi_variable_functor_for_scalars_and_events():
    mu = ROOT.RooRealVar("mu", "mu", 3.0, 0, 10)
    shift = ROOT.RooRealVar("shift", "shift", 1.0, 0, 10)
    functor = ROOT.Math.GradFunctor(
        lambda xx: xx[0] - xx[1], 2, lambda xx, out: out.__setitem__(slice(None), [1.0, -1.0])
    )
    bound = ROOT.RooFunctorBinding("mu_shifted", "", functor, [mu, shift])
    expect(
        (bound.getVal(), 2.0),
        (bound.compute({"mu": np.array([3.0, 5.0])})[0], 2.0),
        (bound.compute({"mu": np.array([3.0, 5.0])})[1], 4.0),
        (bound.printArgs(), "[ functor={functor} arguments=(mu,shift) ]"),
    )


def test_functor_binding_uses_a_one_dimensional_functor_for_a_scalar_and_events():
    mu = ROOT.RooRealVar("mu", "mu", 3.0, 0, 10)
    functor = ROOT.Math.GradFunctor1D(lambda x: x - 1.0, lambda x: 1.0)
    bound = ROOT.RooFunctor1DBinding("mu_shifted_1D", "", functor, [mu])
    expect(
        (bound.getVal(), 2.0),
        (bound.compute({"mu": np.array([3.0, 5.0])})[0], 2.0),
        (bound.compute({"mu": np.array([3.0, 5.0])})[1], 4.0),
        (bound.printArgs(), "[ functor={functor} arguments=(mu) ]"),
    )


def test_functor_pdf_binding_is_normalised_over_its_observable():
    x = ROOT.RooRealVar("x", "x", 0.0, -4, 4)
    sigma = ROOT.RooRealVar("sigma", "sigma", 2.0, 0.1, 10)
    functor = ROOT.Math.GradFunctor(
        lambda xx: np.exp(-0.5 * (xx[0] / xx[1]) ** 2),
        2,
        lambda xx, out: out.__setitem__(slice(None), [0.0, 0.0]),
    )
    pdf = ROOT.RooFunctorPdfBinding("pdf", "", functor, [x, sigma])
    observed = pdf.compute({"x": np.array([0.0, 2.0])})
    expect(
        (type(pdf).__name__, "RooFunctorPdfBinding"),
        (observed[0] > observed[1], True),
        (0.19 < pdf.getVal(ROOT.RooArgSet(x)) < 0.21, True),
    )


def test_grad_functor_accepts_roots_writer_gradient_and_clones_it():
    def fn(xx):
        return xx[0] ** 2 + xx[1] ** 2

    def grad(xx, out):
        out[0] = 2 * xx[0]
        out[1] = 2 * xx[1]

    writer = ROOT.Math.GradFunctor(fn, 2, grad)
    expect(
        (writer.DoDerivative([3.0, 4.0], 0), 6.0),
        (writer.Derivative([3.0, 4.0], 1), 8.0),
        (writer.Clone().Derivative([3.0, 4.0], 1), 8.0),
    )
    with pytest.raises(TypeError, match="function, its dimension and its gradient"):
        ROOT.Math.GradFunctor(fn, 2)
