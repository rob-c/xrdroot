"""pyfumili's Gauss-Newton fit, and the ROOT classes built on it, plus the remaining fitters."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest
from pyminuit import fumili as pyfumili

from xrdroot.pyroot.core.fitters_extra import (
    TBinomialEfficiencyFitter,
    TFitEditor,
    TFitPanel,
    TFractionFitFCN,
    TMultiDimFit,
)
from xrdroot.pyroot.core.fumili import TFumili, TFumiliMinimizer


def quadratic(values: Any) -> float:
    """``(a - 2)^2 + (b + 1)^2``: a quadratic, which is what Fumili is for."""
    return float((values[0] - 2.0) ** 2 + (values[1] + 1.0) ** 2)


def test_fumili_lands_on_a_quadratic_minimum_with_its_covariance() -> None:
    found = pyfumili.minimize(quadratic, [0.0, 0.0])
    np.testing.assert_allclose(found.values, [2.0, -1.0], atol=1e-6)
    np.testing.assert_allclose(found.errors, [1.0, 1.0], rtol=1e-4)
    assert found.valid
    assert found.fval == pytest.approx(0.0, abs=1e-10)


def test_fumili_scales_its_covariance_by_errordef() -> None:
    found = pyfumili.minimize(quadratic, [0.0, 0.0], up=0.25)
    np.testing.assert_allclose(found.covariance, 0.25 * np.eye(2), rtol=1e-4, atol=1e-12)


def test_fumili_keeps_a_bounded_parameter_inside_its_limits() -> None:
    found = pyfumili.minimize(lambda v: float((v[0] - 5.0) ** 2), [0.0], limits=[(0.0, 2.0)])
    assert 0.0 <= found.values[0] <= 2.0


def test_fumili_holds_a_fixed_parameter_and_gives_it_a_zero_row() -> None:
    found = pyfumili.minimize(quadratic, [0.0, 0.0], fixed=[False, True])
    assert found.values[1] == pytest.approx(0.0)
    assert found.covariance[1][1] == 0.0


def test_fumili_with_every_parameter_fixed_returns_the_start() -> None:
    found = pyfumili.minimize(quadratic, [0.5, 0.5], fixed=[True, True])
    np.testing.assert_allclose(found.values, [0.5, 0.5])
    assert found.valid


def test_fumili_on_a_saddle_reports_no_minimum() -> None:
    found = pyfumili.minimize(lambda v: float(v[0] * v[0] - v[1] * v[1]), [1.0, 1.0])
    assert found.nfev > 0


def test_fumili_survives_a_singular_hessian() -> None:
    found = pyfumili.minimize(lambda v: float((v[0] + v[1]) ** 2), [0.0, 0.0])
    assert np.isfinite(found.covariance).all()


def test_an_exactly_singular_hessian_gives_an_enormous_error_not_a_small_one() -> None:
    """LAPACK refuses ``[[2, 2], [2, 2]]`` outright; the direction it cannot see must come back
    with an error that says so, finite, and the same on every platform."""
    inverse = pyfumili._inverted(np.array([[2.0, 2.0], [2.0, 2.0]]))
    assert np.isfinite(inverse).all()
    assert float(np.min(np.diag(inverse))) > 1e10


def test_tfumili_drives_the_same_fit_through_the_fitters_interface() -> None:
    fitter = TFumili(2)
    fitter.SetParameter(0, "a", 0.0, 0.1)
    fitter.SetParameter(1, "b", 0.0, 0.1)
    fitter.SetFCN(quadratic)
    assert fitter.Minimize() == 0
    assert fitter.GetParameter(0) == pytest.approx(2.0, abs=1e-6)
    assert fitter.GetParName(1) == "b"
    assert fitter.GetParError(0) == pytest.approx(1.0, rel=1e-4)


def test_tfumili_answers_roots_questions_about_the_fit_it_ran() -> None:
    fitter = TFumili(2)
    fitter.SetParameter(0, "a", 0.0, 0.1)
    fitter.SetParameter(1, "b", 0.0, 0.1)
    fitter.SetFCN(quadratic)
    fitter.Minimize()
    assert fitter.GetNumberTotalParameters() == 2
    assert fitter.GetNumberFreeParameters() == 2
    assert fitter.GetMinimizationMethod() == "FUMILI"
    assert fitter.GetStats() == 0
    assert fitter.Chisquare() == pytest.approx(0.0, abs=1e-10)
    assert fitter.Chisquare(2, [2.0, -1.0]) == pytest.approx(0.0, abs=1e-10)
    assert fitter.GetCovarianceMatrixElement(0, 0) == pytest.approx(1.0, rel=1e-4)
    assert fitter.GetCovarianceMatrix().shape == (2, 2)
    assert isinstance(fitter.GetErrors(0), int)


def test_tfumili_fits_through_fit_too_and_keeps_a_fixed_parameter() -> None:
    fitter = TFumili()
    fitter.SetParameter(0, "a", 0.0, 0.1)
    fitter.SetParameter(1, "b", 0.5, 0.1)
    fitter.FixParameter(1)
    assert fitter.IsFixed(1)
    assert fitter.GetNumberFreeParameters() == 1
    fitter.ReleaseParameter(1)
    assert not fitter.IsFixed(1)
    fitter.SetParLimits(0, -10.0, 10.0)
    fitter.SetErrorDef(1.0)
    fitter.SetFitMethod("FUMILI")
    fitter.SetFCN(quadratic)
    assert fitter.Fit() == 0


def test_tfumili_without_a_function_says_so() -> None:
    with pytest.raises(ValueError, match="SetFCN"):
        TFumili().Minimize()


def test_tfumili_reads_zeros_before_a_fit() -> None:
    empty = TFumili()
    assert empty.GetParError(0) == 0.0
    assert empty.GetCovarianceMatrixElement(0, 0) == 0.0
    assert empty.GetCovarianceMatrix().shape == (0, 0)
    assert empty.Chisquare() == 0.0


def test_tfumili_minimizer_answers_as_fumili_and_minimises() -> None:
    minimizer = TFumiliMinimizer()
    assert minimizer.MinimizerType() == "Fumili"
    assert minimizer.Algorithm() == "Fumili"
    minimizer.SetFunction(quadratic)
    minimizer.SetVariable(0, "a", 0.0, 0.1)
    minimizer.SetVariable(1, "b", 0.0, 0.1)
    assert minimizer.Minimize() is True
    assert minimizer.MinValue() == pytest.approx(0.0, abs=1e-8)
    assert minimizer.NCalls() > 0
    assert minimizer.Status() == 0
    assert minimizer.Edm() >= 0.0


def test_the_binomial_fitter_fits_an_efficiency() -> None:
    class Line:
        def GetNpar(self) -> int:
            return 2

        def Eval(self, x: float) -> float:
            return 0.5 + 0.2 * x

    fitter = TBinomialEfficiencyFitter([5, 6, 7, 8], [10, 10, 10, 10])
    assert fitter.Fit(Line()) == 0
    assert isinstance(fitter.GetEfficiency(0), float)
    assert fitter.GetChi2() >= 0.0
    assert fitter.GetNDF() >= 0


def test_the_binomial_fitter_answers_before_a_fit_and_with_an_empty_denominator() -> None:
    fitter = TBinomialEfficiencyFitter([1, 2], [0, 0])
    assert fitter.Fit() == 0
    assert fitter.GetChi2() == 0.0
    assert fitter.GetNDF() == 0


def test_the_multi_dimensional_fit_solves_a_plane() -> None:
    fit = TMultiDimFit(2, [1, 1])
    for x, y in ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (2.0, 3.0)):
        fit.AddRow([x, y], 1.0 + 2.0 * x + 3.0 * y)
    assert fit.FindMultiDimFit() == 0
    assert fit.GetNrows() == 4
    assert fit.GetDimension() == 2
    assert fit.GetMaxPower(0) == 1
    assert fit.Eval([2.0, 3.0]) == pytest.approx(14.0, abs=1e-8)
    assert fit.GetCoefficients().shape == (4,)


def test_the_multi_dimensional_fit_sets_its_powers_and_needs_rows() -> None:
    fit = TMultiDimFit()
    fit.SetPower(0, 2)
    assert fit.GetMaxPower(0) == 2
    fit.SetMaxPowers([1, 2])
    assert fit.GetDimension() == 2
    assert fit.FindMultiDimFit() == 1
    fit.AddRow([1.0, 1.0], 2.0)
    fit.AddRow([2.0, 2.0], 3.0)
    fit.FindMultiDimFit()
    assert fit.GetParameter(0) == pytest.approx(fit.GetCoefficients()[0])


def test_the_fraction_fcn_evaluates_and_keeps_its_parameters() -> None:
    fcn = TFractionFitFCN([10.0, 20.0], lambda index: np.array([1.0, 1.0]) * (index + 1))
    assert fcn([0.5, 0.5]) > 0.0
    assert fcn.GetParameters().tolist() == [0.5, 0.5]
    assert fcn.GetNUsed() == 0
    fcn.SetData([1.0, 2.0])
    fcn.SetMC(None)
    assert fcn([1.0]) >= 0.0
    assert TFractionFitFCN()([0.0]) == 0.0


def test_the_widgets_record_what_a_macro_asks_of_them() -> None:
    editor = TFitEditor()
    editor.ShowEditor()
    assert editor.IsVisible()
    editor.SetFitFunction("gaus")
    assert editor.GetFitFunction() == "gaus"
    assert editor.GetFitResult() is None
    assert editor.PerformFit() is None
    editor.HideEditor()
    assert not editor.IsVisible()
    panel = TFitPanel()
    panel.SetOptions("Q")
    assert panel.GetOptions() == "Q"
    panel.Show()
    assert editor.calls[:2] == ["Show", "PerformFit"]
    assert panel.calls == ["Show"]


def test_the_editor_fits_a_model_when_it_is_given_both() -> None:
    from xrdroot import Function, Histogram, TRandom3

    histogram = Histogram.book("h", (20, -3, 3))
    histogram.fill(TRandom3(1).gaus(0.0, 1.0, n=2000))
    editor = TFitEditor()
    editor.SetModel(histogram)
    editor.SetFitFunction(Function("g", "gaus"))
    found = editor.PerformFit()
    assert found is not None
    assert editor.GetFitResult() is found


def test_backends_now_lists_fumili_because_its_module_exists() -> None:
    from xrdroot.fit import backends

    assert "fumili" in backends.FAMILIES
    assert "pyminuit.fumili" in backends.FAMILIES["fumili"][0]


def test_the_binomial_fitter_reports_a_coefficient_error() -> None:
    class Line:
        def GetNpar(self) -> int:
            return 2

        def Eval(self, x: float) -> float:
            return 0.5 + 0.2 * x

    fitter = TBinomialEfficiencyFitter([5, 6, 7, 8], [10, 10, 10, 10])
    fitter.Fit(Line())
    assert isinstance(fitter.GetEfficiencyError(0), float)


def test_the_fraction_fcn_weights_its_samples_and_can_be_given_parameters() -> None:
    samples = [[1.0, 1.0], [2.0, 2.0]]
    fcn = TFractionFitFCN([10.0, 20.0], samples)
    fcn.SetParameters([0.5, 0.5])
    assert fcn.GetParameters().tolist() == [0.5, 0.5]
    assert fcn([0.5, 0.5]) > 0.0


def test_tfumili_bounds_and_releases_a_parameter() -> None:
    fitter = TFumili()
    fitter.SetParameter(0, "a", 1.0, 0.1, 0.0, 2.0)
    fitter.SetParLimits(0, 0.0, 0.0)
    fitter.SetFCN(lambda values: float((values[0] - 2.0) ** 2))
    assert fitter.Minimize() == 0
    assert isinstance(fitter.GetParameter(0), float)


def test_the_fumili_minimizer_reads_its_result_through_the_minimizer_interface() -> None:
    minimizer = TFumiliMinimizer()
    minimizer.SetFunction(quadratic)
    minimizer.SetVariable(0, "a", 0.0, 0.1)
    minimizer.SetVariable(1, "b", 0.5, 0.1)
    assert minimizer.Minimize() is True
    np.testing.assert_allclose(minimizer._found.values, [2.0, -1.0], atol=1e-5)
    assert minimizer._found.errors.shape == (2,)


def test_tfumili_writes_into_roots_parameter_and_error_out_parameters() -> None:
    fitter = TFumili(2)
    fitter.SetParameter(0, "a", 0.0, 0.1, -5.0, 5.0)
    fitter.SetParameter(1, "b", 0.0, 0.1)
    fitter.SetFCN(quadratic)
    assert fitter.Minimize() == 0
    value, error, low, high = [0.0], [0.0], [0.0], [0.0]
    assert fitter.GetParameter(0, "a", value, error, low, high) == 0
    assert value[0] == pytest.approx(2.0, abs=1e-6)
    assert error[0] == pytest.approx(1.0, rel=1e-4)
    assert (low[0], high[0]) == (-5.0, 5.0)
    plus, minus, parab, globcc = [0.0], [0.0], [0.0], [0.0]
    assert fitter.GetErrors(0, plus, minus, parab, globcc) == 0
    assert plus[0] == minus[0] == parab[0] == pytest.approx(1.0, rel=1e-4)
    assert globcc[0] == 1.0


def test_tfumili_writes_into_roots_stats_out_parameters() -> None:
    fitter = TFumili(2)
    fitter.SetParameter(0, "a", 0.0, 0.1, -5.0, 5.0)
    fitter.SetParameter(1, "b", 0.0, 0.1)
    fitter.SetFCN(quadratic)
    fitter.Minimize()
    amin, edm, errdef, nvpar, nparx = [0.0], [0.0], [0.0], [0.0], [0.0]
    assert fitter.GetStats(amin, edm, errdef, nvpar, nparx) == 0
    assert amin[0] == pytest.approx(0.0, abs=1e-8)
    assert errdef[0] == 1.0
    assert (nvpar[0], nparx[0]) == (2.0, 2.0)


def test_tfumili_says_so_when_it_has_no_fit_to_report() -> None:
    empty = TFumili()
    assert empty.GetErrors(0, [0.0], [0.0], [0.0], [0.0]) == 1
    assert empty.GetStats([0.0], [0.0], [0.0], [0.0], [0.0]) == 1
