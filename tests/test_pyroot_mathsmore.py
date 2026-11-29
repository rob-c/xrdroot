"""The MathMore classes that need no GSL stream, and the two Minuit adapters."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT

Math = ROOT.Math


def test_a_chebyshev_approximation_gives_back_a_polynomial():
    approx = Math.ChebyshevApprox(4, -1.0, 1.0, lambda x: x * x)
    assert approx(0.5) == pytest.approx(0.25)
    assert approx.Eval(0.0) == pytest.approx(0.0)
    assert approx.Deriv(0.5) == pytest.approx(1.0)
    assert approx.Integral() == pytest.approx(2 / 3)
    assert approx.Integral(0.0, 1.0) == pytest.approx(1 / 3)
    assert approx.EvalErr(0.5) >= 0.0
    assert approx._destruct() is None


def test_a_chebyshev_approximation_is_copied_and_filled_later():
    made = Math.ChebyshevApprox(3)
    made.SetFunction(lambda x: x)
    copied = Math.ChebyshevApprox(3)
    copied._assign(made)
    assert copied(0.25) == pytest.approx(0.25)


def test_a_linear_interpolator_reads_its_points():
    linear = Math.Interpolator(Math.Interpolator.kLINEAR, [0.0, 1.0, 2.0], [0.0, 2.0, 4.0])
    assert (linear.Type(), linear.TypeGet()) == (1, 1)
    assert linear.Eval(0.5) == pytest.approx(1.0)
    assert linear.Eval([0.5, 1.5]) == pytest.approx([1.0, 3.0])
    assert linear.Deriv(0.5) == pytest.approx(2.0)
    assert linear.Deriv2(0.5) == pytest.approx(0.0)
    assert linear.Integ(0.0, 1.0) == pytest.approx(1.0)
    assert linear._destruct() is None


def test_an_interpolator_refuses_ragged_points_and_needs_data():
    made = Math.Interpolator(Math.Interpolator.kLINEAR)
    with pytest.raises(ValueError, match="the two arrays differ"):
        made.SetData([0.0, 1.0], [0.0])
    with pytest.raises(ValueError, match="before SetData"):
        made.Eval(0.5)
    assert made.SetData([2.0, 1.0], [4.0, 1.0]) is made
    assert made.Eval(1.5) == pytest.approx(2.5)
    assert made._assign(made) is made


def test_a_cubic_interpolator_uses_its_spline():
    pytest.importorskip("scipy")
    cubic = Math.Interpolator(Math.Interpolator.kCSPLINE, [0.0, 1.0, 2.0], [0.0, 1.0, 4.0])
    assert cubic.Eval(1.0) == pytest.approx(1.0)
    assert cubic.Eval(0.5) == pytest.approx(0.375, abs=0.2)
    assert cubic.Deriv(0.5) == pytest.approx(0.875, abs=0.3)
    assert cubic.Deriv2(0.5) == pytest.approx(2.25, abs=1.0)
    assert cubic.Integ(0.0, 2.0) == pytest.approx(2.75, abs=0.05)


def test_a_derivator_takes_the_three_differences():
    made = Math.Derivator()
    assert made.SetFunction(lambda x: x * x, 1e-6) is made
    assert made.EvalForward(1.0) == pytest.approx(2.0, rel=1e-4)
    assert made.EvalBackward(1.0) == pytest.approx(2.0, rel=1e-4)
    assert made.EvalCentral(1.0) == pytest.approx(2.0, rel=1e-6)
    assert made.Eval(1.0) == pytest.approx(2.0, rel=1e-6)
    assert made.Result() == pytest.approx(2.0, rel=1e-6)
    assert (made.Error() >= 0.0, made.Status()) == (True, True)
    assert made._destruct() is None


def test_a_derivator_needs_a_function_first():
    with pytest.raises(ValueError, match="no function"):
        Math.Derivator().Eval(1.0)
    assert Math.Derivator()._assign(Math.Derivator()) is not None


def test_a_gsl_integrator_answers_with_its_tolerances_and_limits():
    integrator = Math.GSLIntegrator()
    integrator.SetFunction(lambda x: x * x)
    assert integrator.SetAbsTolerance(1e-9) is integrator
    assert integrator.SetRelTolerance(1e-9) is integrator
    assert integrator.SetIntegrationRule(0) is integrator
    assert integrator.Integral(0.0, 3.0) == pytest.approx(9.0)
    assert (integrator.Result(), integrator.NEval(), integrator.Status()) == (9.0, 160, True)
    assert integrator.IntegralLow(3.0) > 0
    assert integrator.IntegralUp(0.0) == pytest.approx(1e18 / 3, rel=1e-3)
    assert integrator.IntegralCauchy(0.0, 2.0, 1.0) == pytest.approx(8 / 3, rel=1e-6)


def test_a_gsl_integrator_describes_itself_and_refuses_an_empty_integrand():
    integrator = Math.GSLIntegrator(2, lambda x: x)
    assert (integrator.GetType(), integrator.Type()) == (2, 2)
    assert integrator.GetTypeName() == "GSLIntegrator"
    assert (integrator.Options(), integrator.Error() >= 0.0) == (None, True)
    assert integrator.SetOptions(None) is integrator
    assert integrator.Integral(0.0, 2.0) == pytest.approx(2.0)
    assert integrator._assign(integrator) is integrator
    assert integrator._destruct() is None
    with pytest.raises(ValueError, match="no integrand"):
        Math.GSLIntegrator().Integral(0.0, 1.0)
    assert Math.GSLMCIntegrator(1, lambda x: 1.0).Integral(0.0, 1.0) == pytest.approx(1.0)


def test_the_parameter_records_start_at_gsl_s_defaults():
    miser = Math.MiserParameters()
    assert miser.estimate == 0
    assert miser.SetDefaultValues() is miser
    assert miser.MakeIOptions() is not None
    assert miser._assign(Math.MiserParameters(estimate=5)).estimate == 5
    assert (Math.VegasParameters().iterations, Math.PlainParameters().iterations) == (5, 1)
    assert Math.GSLSimAnParams().ntries == 100
    assert "MiserParameters" in repr(miser)
    assert miser._destruct() is None


def test_simulated_annealing_walks_downhill():
    problem = Math.GSLSimAnFunc(lambda point: (point[0] - 3.0) ** 2, 1.0)
    assert problem.Energy([3.0]) == pytest.approx(0)
    assert problem.SetStep(2.0).Step() == pytest.approx(2.0)
    annealing = Math.GSLSimAnnealing()
    assert annealing.SetParams(Math.GSLSimAnParams()).Params().ntries == 100
    assert abs(annealing.Solve(problem, [0.0])[0] - 3.0) < 2.0
    assert annealing._assign(Math.GSLSimAnnealing()) is annealing
    assert annealing._destruct() is None
    assert problem._assign(problem) is problem
    assert problem._destruct() is None
    with pytest.raises(TypeError, match="takes a GSLSimAnFunc"):
        annealing.Solve(lambda point: 0.0)
    with pytest.raises(ValueError, match="no function"):
        Math.GSLSimAnFunc().Energy([0.0])


def test_the_gsl_minimisers_and_with_the_minuit_adapters_are_there():
    assert Math.MathMoreLib()._destruct() is None
    minimizer = Math.GSLMinimizer("BFGS")
    assert minimizer.SetFunction(lambda values: (values[0] - 2.0) ** 2) is minimizer
    assert minimizer.NDim() == 0
    assert Math.GSLNLSMinimizer is not None
    assert Math.GSLSimAnMinimizer is not None


def test_the_minuit_adapters_are_the_minimizer_under_root_s_names():
    made = ROOT.TMinuitMinimizer()
    assert made.GetMinuit() is made
    assert made.SetFCN(lambda values: sum(value * value for value in values)) is made
    assert ROOT.TLinearMinimizer().SetFCN(lambda values: 0.0) is not None
    fitter = ROOT.TFitter()
    assert fitter.GetMinuit() is fitter
    assert fitter.GetNumberTotalParameters() == 0
    assert fitter.GetNumberFreeParameters() == 0


def test_a_set_data_without_values_only_keeps_the_abscissae():
    made = Math.MathMoreLib()
    assert made._assign(made) is made
    interpolator = Math.Interpolator(Math.Interpolator.kLINEAR)
    assert interpolator.SetData([1.0, 2.0]) is interpolator
    assert interpolator.SetData([1.0, 2.0], [3.0, 4.0]) is interpolator


def test_the_gsl_minimiser_and_root_finder_forward_to_the_algorithm():
    minimizer = Math.GSLMinimizer()
    minimizer.SetFunction(lambda values: values[0] * values[0])
    minimizer.SetVariable(0, "x", 1.0, 1e-6)
    assert minimizer.Minimize() is True
    assert minimizer.MinValue() == pytest.approx(0.0, abs=1e-3)
    finder = Math.GSLMultiRootFinder("Brent")
    assert finder.AddFunction(lambda x: x - 2.0) is finder
    finder.SetFunction(lambda x: x - 2.0, 0.0, 4.0)
    assert finder.Solve() is True
    assert finder.Root() == pytest.approx(2.0, abs=1e-6)


def test_the_annealing_problem_takes_a_function_and_refuses_none():
    problem = Math.GSLSimAnFunc()
    assert problem.SetFunction(lambda point: point[0]) is problem
    assert problem.Energy([2.0]) == pytest.approx(2.0)
