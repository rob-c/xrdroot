"""ROOT::Fit::FitResult reads as ROOT's, and Minuit2Minimizer answers as Minuit2's."""

from __future__ import annotations

import numpy as np

from xrdroot.fit.result import FitResult as EngineResult
from xrdroot.pyroot.core.fitresult import FitResult, Minuit2Minimizer


def engine_result() -> EngineResult:
    """A result shaped as the engine hands one over, with a known covariance and errors."""
    return EngineResult(
        parameters=[1.0, 2.0],
        errors=[0.5, 0.25],
        covariance=[[0.25, 0.05], [0.05, 0.0625]],
        names=("alpha", "beta"),
        fcn=3.0,
        chi2=3.0,
        ndf=4,
        edm=1e-9,
        nfev=42,
        status=0,
        valid=True,
        minimizer="Minuit2",
    )


def test_an_empty_result_reads_as_roots_invalid_one() -> None:
    empty = FitResult()
    assert empty.Parameters() == []
    assert empty.Errors() == []
    assert empty.Chi2() == 0.0
    assert empty.Ndf() == 0
    assert empty.MinFcnValue() == 0.0
    assert empty.CovarianceMatrix().shape == (0, 0)


def test_an_empty_result_answers_the_flags_and_names_roots_way_too() -> None:
    empty = FitResult()
    assert empty.Correlation(0, 0) == 0.0
    assert empty.ParName(0) == ""
    assert empty.Status() == 0
    assert empty.IsValid() is False
    assert empty.Edm() == 0.0
    assert empty.NCalls() == 0


def test_parameters_and_errors_are_roots_lists() -> None:
    wrapped = FitResult(engine_result())
    assert wrapped.Parameters() == [1.0, 2.0]
    assert wrapped.Errors() == [0.5, 0.25]
    assert wrapped.Errors(1) == 0.25


def test_chi2_ndf_and_the_minimum_are_read_off_the_engine_result() -> None:
    wrapped = FitResult(engine_result())
    assert wrapped.Chi2() == 3.0
    assert wrapped.Ndf() == 4
    assert wrapped.MinFcnValue() == 3.0
    assert wrapped.Edm() == 1e-9
    assert wrapped.NCalls() == 42
    assert wrapped.Status() == 0
    assert wrapped.IsValid() is True


def test_a_likelihood_result_reports_twice_the_nll_as_its_chi2() -> None:
    found = engine_result()
    found.chi2 = None  # type: ignore[assignment]
    assert FitResult(found).Chi2() == 3.0


def test_the_covariance_is_read_whole_by_row_or_by_element() -> None:
    wrapped = FitResult(engine_result())
    np.testing.assert_allclose(wrapped.CovarianceMatrix(), [[0.25, 0.05], [0.05, 0.0625]])
    assert wrapped.CovarianceMatrix(1) == [0.05, 0.0625]
    assert wrapped.CovarianceMatrix(1, 0) == 0.05


def test_the_correlation_is_the_covariance_over_the_two_errors() -> None:
    wrapped = FitResult(engine_result())
    assert wrapped.Correlation(0, 1) == 0.05 / (0.5 * 0.25)


def test_parameter_names_answer_under_both_of_roots_spellings() -> None:
    wrapped = FitResult(engine_result())
    assert wrapped.ParName(0) == "alpha"
    assert wrapped.GetParameterName(1) == "beta"


def test_print_is_roots_summary_and_str_is_the_same_text() -> None:
    wrapped = FitResult(engine_result())
    shown = wrapped.Print()
    assert "Minimizer is Minuit2 / Minuit2" in shown
    assert "alpha" in shown and "beta" in shown
    assert "Chi2 = 3  Ndf = 4" in shown
    assert str(wrapped) == shown


def test_an_empty_result_prints_without_parameters() -> None:
    assert "Chi2 = 0  Ndf = 0" in FitResult().Print()


def test_minuit2_minimizer_names_itself_and_its_algorithm() -> None:
    minimizer = Minuit2Minimizer("Minuit2", "Migrad")
    assert minimizer.MinimizerType() == "Minuit2"
    assert minimizer.Algorithm() == "Migrad"


def test_minuit2_minimizer_takes_the_algorithm_by_name_or_by_constant() -> None:
    from xrdroot.pyroot.core.fitresult import kFumili, kFumili2

    assert Minuit2Minimizer("Fumili").Algorithm() == "Fumili"
    assert Minuit2Minimizer(kFumili2).Algorithm() == "Fumili2"
    chosen = Minuit2Minimizer()
    assert chosen.Algorithm() == "Migrad"
    chosen.SetMinimizationType(kFumili)
    assert chosen.Algorithm() == "Fumili"


def test_the_minimizer_constants_are_roots_numbers() -> None:
    from xrdroot.pyroot.core import fitresult as module

    assert (module.kMigrad, module.kSimplex, module.kCombined, module.kScan) == (0, 1, 2, 3)
    assert (module.kFumili, module.kMigradBFGS, module.kFumili2) == (4, 5, 6)
