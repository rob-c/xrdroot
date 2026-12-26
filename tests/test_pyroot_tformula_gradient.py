"""``TFormula::GradientPar`` and ``HessianPar`` read derivatives into ROOT's result vector."""

from __future__ import annotations

import array

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect


def test_clad_storage_is_the_double_vector_roots_uses():
    made = ROOT.TFormula.CladStorage(2)
    expect(
        (isinstance(made, ROOT.std.vector["double"]), True),
        (made.size(), 2),
        (list(made), [0.0, 0.0]),
    )


def test_gradient_par_writes_each_parameters_derivative():
    f = ROOT.TFormula("f", "x*std::sin([0]) - y*std::cos([1])")
    f.SetParameters(30, 60)
    result = ROOT.TFormula.CladStorage(2)
    f.GradientPar(array.array("d", [1, 2]), result)
    expect(
        (result[0], pytest.approx(math_cos(30), rel=1e-12)),
        (result[1], pytest.approx(-2 * -math_sin(60), rel=1e-12)),
        (result.size(), 2),
    )


def test_gradient_par_resizes_an_empty_result_with_roots_warning(capsys):
    f = ROOT.TFormula("f", "std::sin([1]) - std::cos([0])")
    f.SetParameters(60, 30)
    result = ROOT.TFormula.CladStorage()
    f.GradientPar(array.array("d", [2, 1]), result)
    warned = capsys.readouterr().err
    expect(
        ("Warning in <TFormula::GradientPar>: The size of gradient result is 0 but 2 is "
         "required. Resizing." in warned, True),
        (result.size(), 2),
        (result[0], pytest.approx(math_sin(60), rel=1e-12)),
        (result[1], pytest.approx(math_cos(30), rel=1e-12)),
    )


def test_gradient_par_leaves_a_larger_result_at_its_own_size(capsys):
    f = ROOT.TFormula("f", "std::sin([0])")
    f.SetParameters(60)
    result = ROOT.TFormula.CladStorage(2)
    f.GradientPar(array.array("d", [1]), result)
    expect(
        (capsys.readouterr().err, ""),
        (result.size(), 2),
        (result[0], pytest.approx(math_cos(60), rel=1e-12)),
    )


def test_gradient_par_grows_a_plain_list_to_hold_every_value(capsys):
    f = ROOT.TFormula("f", "std::sin([0]) + [1]")
    f.SetParameters(60, 1)
    values = [0.0]
    f.GradientPar(array.array("d", [1]), values)
    warned = capsys.readouterr().err
    expect(
        ("The size of gradient result is 1 but 2 is required. Resizing." in warned, True),
        (values, [pytest.approx(math_cos(60), rel=1e-12), 1.0]),
    )


def test_gradient_par_writes_into_a_plain_data_list_of_full_size():
    f = ROOT.TFormula("f", "std::sin([0])")
    f.SetParameters(60)
    result = ROOT.TFormula.CladStorage(1)
    values = result.data()
    f.GradientPar(array.array("d", [1]), values)
    expect((list(values), [pytest.approx(math_cos(60), rel=1e-12)]))


def test_gradient_par_snaps_breitwigners_zero_derivative_to_exact_zero():
    f = ROOT.TF1("f", "breitwigner")
    f.SetParameters(3, 1, 2)
    result = ROOT.TFormula.CladStorage(3)
    f.GradientPar(array.array("d", [0]), result)
    expect(
        (result[2], 0.0),
        (result[0], pytest.approx(1 / (2 * np.pi), rel=1e-6)),
    )


def test_generated_gradient_and_hessian_formulas_carry_roots_names():
    f = ROOT.TFormula("f", "gaus")
    f.SetParameters(3, 1, 2)
    expect(
        (f.GenerateGradientPar(), True),
        (f.GenerateHessianPar(), True),
        ("_grad_1" in f.GetGradientFormula().Data(), True),
        ("_hessian_1" in f.GetHessianFormula().Data(), True),
    )
    expect(
        (f.GetGradientFormula().Data().startswith("void TFormula____id"), True),
        (f.GetHessianFormula().Data().startswith("void TFormula____id"), True),
    )


def test_hessian_par_writes_second_derivatives_and_keeps_a_larger_result(capsys):
    f = ROOT.TFormula("f", "x*std::sin([0]) - y*std::cos([1])")
    f.SetParameters(30, 60)
    result = ROOT.TFormula.CladStorage(4)
    f.HessianPar(array.array("d", [1, 2]), result)
    expect(
        (capsys.readouterr().err, ""),
        (result[0], pytest.approx(-math_sin(30), rel=1e-12)),
        (result[1], 0.0),
        (result[2], 0.0),
        (result[3], pytest.approx(2 * math_cos(60), rel=1e-12)),
        (result.size(), 4),
    )


def test_hessian_par_resizes_an_empty_result_with_roots_warning(capsys):
    f = ROOT.TFormula("f", "std::sin([1]) - std::cos([0])")
    f.SetParameters(60, 30)
    result = ROOT.TFormula.CladStorage()
    f.HessianPar(array.array("d", [2, 1]), result)
    warned = capsys.readouterr().err
    expect(
        ("Warning in <TFormula::HessianPar>: The size of hessian result is 0 but 4 is "
         "required. Resizing." in warned, True),
        (result.size(), 4),
        (result[0], pytest.approx(math_cos(60), rel=1e-12)),
        (result[3], pytest.approx(-math_sin(30), rel=1e-12)),
    )


def test_hessian_par_keeps_a_formula_with_fewer_parameters_in_a_bigger_result():
    f = ROOT.TFormula("f", "std::sin([0])")
    f.SetParameters(60)
    result = ROOT.TFormula.CladStorage(2)
    f.HessianPar(array.array("d", [1]), result)
    expect(
        (result.size(), 2),
        (result[0], pytest.approx(-math_sin(60), rel=1e-12)),
    )


def test_hessian_par_falls_back_to_differences_without_exact_curvature():
    f = ROOT.TF1("f", "breitwigner")
    f.SetParameters(3, 1, 2)
    result = ROOT.TFormula.CladStorage(9)
    f.HessianPar(array.array("d", [0]), result)
    found = np.array(list(result))
    expect(
        (found.shape, (9,)),
        (bool(np.isfinite(found).all()), True),
        (found[0], 0.0),
        (found[1], pytest.approx(found[3], rel=1e-6)),
        (result.size(), 9),
    )


#: Literal spellings keep the test independent of the formula under test.
def math_cos(value: float) -> float:
    return float(np.cos(value))


def math_sin(value: float) -> float:
    return float(np.sin(value))
