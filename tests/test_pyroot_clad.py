"""``ROOT.clad`` differentiates a function a macro declared with the interpreter."""

from __future__ import annotations

import math
import types

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError


@pytest.fixture(scope="module", autouse=True)
def _declared_functions():
    ROOT.gInterpreter.Declare(r"""
    static double clad_pow2(double x) { return x * x; }
    static double clad_cube(double x) { return TMath::Power(x, 3); }
    static double clad_power_dual(double x) { return TMath::Power(x, x); }
    static double clad_power_negative(double x) { return TMath::Power(x, -2); }
    static double clad_sincos(double x) { return TMath::Sin(x) + TMath::Cos(x); }
    static double clad_hyper(double x) { return TMath::SinH(x) + TMath::CosH(x); }
    static double clad_tan(double x) { return TMath::Tan(x); }
    static double clad_tanh(double x) { return TMath::TanH(x); }
    static double clad_exp(double x) { return TMath::Exp(x); }
    static double clad_log(double x) { return TMath::Log(2 * x); }
    static double clad_log2(double x) { return TMath::Log2(x); }
    static double clad_log10(double x) { return TMath::Log10(x); }
    static double clad_erf(double x) { return TMath::Erf(x); }
    static double clad_erfc(double x) { return TMath::Erfc(x); }
    static double clad_min(double x, double y) { return TMath::Min(x, y); }
    static double clad_max(double x, double y) { return TMath::Max(x, y); }
    static double clad_pi(double x) { return TMath::Pi() * x; }
    static double clad_math(double x) { return ROOT::Math::Pi() + x; }
    static double clad_ops(double x) {
        return 1 + x - x / 2 + 2 / x + (1 - x) - (-x) + 2 * x + x * x;
    }
    """)
    yield


def _evaluate(expression: str) -> float:
    value = ROOT.gInterpreter.CreateTemporary()
    assert ROOT.gInterpreter.Evaluate(expression, value)
    return value.GetAsDouble()


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("clad::differentiate(clad_pow2, 0).execute(1)", 2.0),
        ("clad::differentiate(clad_cube, 0).execute(4)", 48.0),
        ("clad::differentiate<2>(clad_cube, 0).execute(4)", 24.0),
        ("clad::differentiate<2>(clad_power_negative, 0).execute(2)", 0.375),
        ("clad::differentiate(clad_sincos, 0).execute(0)", 1.0),
        ("clad::differentiate<2>(clad_sincos, 0).execute(0)", -1.0),
        ("clad::differentiate(clad_hyper, 0).execute(0)", 1.0),
        ("clad::differentiate<2>(clad_hyper, 0).execute(0)", 1.0),
        ("clad::differentiate(clad_tan, 0).execute(0)", 1.0),
        ("clad::differentiate<2>(clad_tan, 0).execute(0)", 0.0),
        ("clad::differentiate(clad_tanh, 0).execute(0.5)",
         1.0 - math.tanh(0.5) ** 2),
        ("clad::differentiate<2>(clad_tanh, 0).execute(0.5)",
         -2.0 * math.tanh(0.5) * (1.0 - math.tanh(0.5) ** 2)),
        ("clad::differentiate(clad_exp, 0).execute(0.5)", math.exp(0.5)),
        ("clad::differentiate<2>(clad_exp, 0).execute(0.5)", math.exp(0.5)),
        ("clad::differentiate(clad_log, 0).execute(1)", 1.0),
        ("clad::differentiate<2>(clad_log, 0).execute(1)", -1.0),
        ("clad::differentiate(clad_log2, 0).execute(4)", 1.0 / math.log(16.0)),
        ("clad::differentiate<2>(clad_log2, 0).execute(4)",
         -1.0 / (16.0 * math.log(2.0))),
        ("clad::differentiate(clad_log10, 0).execute(10)",
         1.0 / (10.0 * math.log(10.0))),
        ("clad::differentiate<2>(clad_log10, 0).execute(10)",
         -1.0 / (100.0 * math.log(10.0))),
        ("clad::differentiate(clad_erf, 0).execute(1)", 2.0 / math.sqrt(math.pi) * math.exp(-1.0)),
        ("clad::differentiate<2>(clad_erf, 0).execute(1)",
         -4.0 / math.sqrt(math.pi) * math.exp(-1.0)),
        ("clad::differentiate(clad_erfc, 0).execute(1)",
         -2.0 / math.sqrt(math.pi) * math.exp(-1.0)),
        ("clad::differentiate<2>(clad_erfc, 0).execute(1)",
         4.0 / math.sqrt(math.pi) * math.exp(-1.0)),
        ("clad::differentiate(clad_power_dual, 0).execute(2)",
         4.0 * (math.log(2.0) + 1.0)),
        ("clad::differentiate<2>(clad_power_dual, 0).execute(2)",
         4.0 * ((math.log(2.0) + 1.0) ** 2 + 0.5)),
        ("clad::differentiate(clad_pi, 0).execute(3)", math.pi),
        ("clad::differentiate(clad_math, 0).execute(3)", 1.0),
        ("clad::differentiate(clad_ops, 0).execute(2)", 6.0),
    ],
)
def test_clad_differentiates_a_declared_function(expression: str, expected: float) -> None:
    assert _evaluate(expression) == pytest.approx(expected, rel=1e-12)


def test_clad_min_and_max_keep_the_derivative_of_the_chosen_argument() -> None:
    assert _evaluate("clad::differentiate(clad_min, 0).execute(5, 7)") == pytest.approx(1.0)
    assert _evaluate("clad::differentiate(clad_min, 0).execute(7, 5)") == pytest.approx(0.0)
    assert _evaluate("clad::differentiate(clad_max, 0).execute(5, 2)") == pytest.approx(1.0)
    assert _evaluate("clad::differentiate(clad_max, 0).execute(2, 5)") == pytest.approx(0.0)


def test_clad_differentiates_a_python_callable_and_a_constant_result() -> None:
    assert ROOT.clad.differentiate(lambda x: x * x, 0).execute(3) == pytest.approx(6.0)
    assert ROOT.clad.differentiate(lambda x: 5.0, 0).execute(3) == 0.0
    assert ROOT.clad.differentiate(lambda x: x * x).execute(3) == pytest.approx(6.0)
    assert ROOT.clad.differentiate(abs, 0).execute(3) == 1.0
    assert ROOT.clad.differentiate(abs, 0).execute(-3) == -1.0


def test_clad_evaluates_a_function_whose_globals_do_not_name_root() -> None:
    square = types.FunctionType((lambda x: x * x).__code__, {})
    assert ROOT.clad.differentiate(square, 0).execute(3) == pytest.approx(6.0)


def test_clad_refuses_derivative_orders_it_does_not_compute() -> None:
    with pytest.raises(UnsupportedFeatureError, match="clad::differentiate<3>"):
        ROOT.clad.differentiate[3](lambda x: x, 0)


def test_clad_restores_roots_global_after_a_differentiated_call() -> None:
    holder = {"ROOT": ROOT}
    square = types.FunctionType((lambda x: x * x).__code__, holder)
    assert ROOT.clad.differentiate(square, 0).execute(3) == pytest.approx(6.0)
    assert holder["ROOT"] is ROOT
