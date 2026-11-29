"""``ROOT.Math``'s interfaces, its integration kinds and ``Util``, as a macro derives from them."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_the_integration_kinds_have_root_s_values():
    expect(
        (ROOT.Math.IntegrationOneDim.kGAUSS, 0),
        (ROOT.Math.IntegrationOneDim.kLEGENDRE, 1),
        (ROOT.Math.IntegrationOneDim.kADAPTIVE, 2),
        (ROOT.Math.IntegrationOneDim.kADAPTIVESINGULAR, 3),
        (ROOT.Math.IntegrationOneDim.kNONADAPTIVE, 4),
        (ROOT.Math.IntegrationMultiDim.kADAPTIVE, 0),
        (ROOT.Math.IntegrationMultiDim.kVEGAS, 1),
        (ROOT.Math.IntegrationMultiDim.kMISER, 2),
        (ROOT.Math.IntegrationMultiDim.kPLAIN, 3),
    )


def test_an_integrator_takes_a_known_rule_and_integrates_the_function_it_was_given():
    integrator = ROOT.Math.Integrator(ROOT.Math.IntegrationOneDim.kADAPTIVESINGULAR)
    integrator.SetFunction(ROOT.Math.Functor1D(lambda x: x))
    expect((integrator.Integral(0.0, 1.0), 0.5))


def test_an_integrator_integrates_a_function_handed_to_the_call():
    """ROOT's ``Integral(f, a, b)`` overload, which a macro wrapping a TF1 per integral uses."""
    integrator = ROOT.Math.Integrator()
    assert integrator.Integral(ROOT.Math.Functor1D(lambda x: x * x), 0.0, 3.0) == pytest.approx(9.0)


def test_a_wrapped_tf1_is_what_the_one_dimensional_tools_call():
    function = ROOT.TF1("f", "[0] * x + [1]", 0.0, 1.0)
    function.SetParameters(2.0, 1.0)
    wrapped = ROOT.Math.WrappedTF1(function)
    expect(
        (wrapped(3.0), 7.0),
        (wrapped.DoEval(4.0), 9.0),
        (wrapped.NDim(), 1),
    )
    assert wrapped.Derivative(4.0) == pytest.approx(2.0)
    integrator = ROOT.Math.Integrator()
    assert integrator.Integral(wrapped, 0.0, 1.0) == pytest.approx(2.0)


def test_a_multidimensional_integral_is_the_volume_times_the_lattice_s_mean():
    ig = ROOT.Math.IntegratorMultiDim(ROOT.Math.IntegrationMultiDim.kVEGAS)
    ig.SetFunction(ROOT.Math.Functor(lambda xx: xx[0] + xx[1], 2))
    found = ig.Integral([0.0, 0.0], [1.0, 1.0])
    expect(
        (found, 1.0),
        (ig.Result(), 1.0),
        (ig.Status(), 0),
    )
    assert ig.NEval() == 65536
    assert ig.Error() >= 0.0


def test_a_multidimensional_integrator_takes_its_function_with_the_rule():
    adaptive = ROOT.Math.AdaptiveIntegratorMultiDim(
        ROOT.Math.Functor(lambda xx: xx[0], 1), 1e-5, 1e-5, 10000
    )
    expect((adaptive.Integral(np.zeros(1), np.ones(1)), 0.5))


def test_a_box_with_a_different_number_of_corners_is_refused():
    ig = ROOT.Math.IntegratorMultiDim()
    ig.SetFunction(ROOT.Math.Functor(lambda xx: xx[0], 1))
    with pytest.raises(ValueError, match="as many lower corners as upper ones"):
        ig.Integral([0.0], [1.0, 2.0])
    with pytest.raises(ValueError, match="as many lower corners as upper ones"):
        ig.Integral([], [])


def test_the_tolerances_are_accepted_and_change_nothing():
    ig = ROOT.Math.IntegratorMultiDim()
    ig.SetFunction(ROOT.Math.Functor(lambda xx: xx[0], 1))
    before = ig.Integral([0.0], [2.0])
    ig.SetRelTolerance(1e-3)
    ig.SetAbsTolerance(1e-3)
    ig.SetMaxPts(10)
    assert ig.Integral([0.0], [2.0]) == before == 2.0


def test_util_to_string_writes_what_a_cpp_stream_would():
    expect(
        (ROOT.Math.Util.ToString("x0"), "x0"),
        (ROOT.Math.Util.ToString(3), "3"),
        (ROOT.Math.Util.ToString(0.5), "0.5"),
        (ROOT.Math.Util.ToString(1e-7), "1e-07"),
    )


def test_a_multidim_function_interface_calls_its_subclass_s_do_eval():
    class Squared(ROOT.Math.IMultiGenFunction):
        def DoEval(self, x):
            return x[0] * x[0] + x[1]

        def NDim(self):
            return 2

    expect((Squared()([3.0, 1.0]), 10.0))


def test_the_multidim_interface_says_what_to_override():
    plain = ROOT.Math.IMultiGenFunction()
    with pytest.raises(NotImplementedError, match="derive from IMultiGenFunction and override it"):
        plain([1.0])
    with pytest.raises(NotImplementedError, match="derive from IMultiGenFunction and override it"):
        plain.DoEval([1.0])
    with pytest.raises(NotImplementedError, match="override it to return how many there are"):
        plain.NDim()


def test_a_gradient_interface_fills_a_gradient_array_from_derivative():
    class Weighted(ROOT.Math.IMultiGradFunction):
        def DoEval(self, x):
            return 2 * x[0] + 3 * x[1]

        def Derivative(self, x, icoord=0):
            return (2.0, 3.0)[icoord]

        def NDim(self):
            return 2

    grad = [0.0, 0.0]
    Weighted().Gradient([1.0, 1.0], grad)
    # ROOT's gradient asks ``Derivative`` per coordinate, which asks ``DoDerivative``: a class
    # that writes either one is asked, and one that writes neither is answered zeros, as
    # ROOT's own ``DoDerivative`` answers ``{}``.
    expect((grad, [2.0, 3.0]), (ROOT.Math.IMultiGradFunction().Derivative([1.0]), 0.0))


def test_a_param_function_interface_evaluates_at_the_parameters_it_holds():
    class Scaled(ROOT.Math.IParamFunction):
        def __init__(self):
            self._p = [1.0, 0.0]

        def DoEvalPar(self, x, p):
            return p[0] * x + p[1]

        def Parameters(self):
            return self._p

        def SetParameters(self, p):
            self._p = list(p)

        def NPar(self):
            return 2

    function = Scaled()
    function.SetParameters([2.0, 1.0])
    expect(
        (function(3.0), 7.0),
        (function.DoEval(3.0), 7.0),
        (function.NPar(), 2),
    )


def test_a_param_multifunction_evaluates_at_the_parameters_it_holds():
    class Scaled(ROOT.Math.IParamMultiFunction):
        def __init__(self):
            self._p = [1.0, 0.0]

        def DoEvalPar(self, x, p):
            return p[0] * x[0] + p[1]

        def Parameters(self):
            return self._p

        def SetParameters(self, p):
            self._p = list(p)

        def NPar(self):
            return 2

        def NDim(self):
            return 1

    function = Scaled()
    function.SetParameters([2.0, 1.0])
    expect((function([3.0]), 7.0), (function.NPar(), 2))


def test_the_param_multifunction_interfaces_say_what_to_override():
    plain = ROOT.Math.IParamMultiFunction()
    with pytest.raises(NotImplementedError, match="derive from IParametricFunctionMultiDim"):
        plain.DoEvalPar([1.0], [0.0])
    with pytest.raises(NotImplementedError, match="returns its parameters from"):
        plain.Parameters()
    with pytest.raises(NotImplementedError, match="takes its parameters through"):
        plain.SetParameters([0.0])
    with pytest.raises(NotImplementedError, match="says how many parameters it has from"):
        plain.NPar()

    class Counted(ROOT.Math.IParamMultiGradFunction):
        """A subclass that counts its parameters but writes no parameter derivative."""

        def NPar(self):
            return 1

        def NDim(self):
            return 1

    # ROOT's parameter gradient asks ``DoParameterDerivative`` for each of ``NPar``.
    with pytest.raises(NotImplementedError, match="override it"):
        Counted().ParameterGradient([1.0], [0.0], [0.0])


def test_the_param_function_interface_says_what_to_override():
    plain = ROOT.Math.IParamFunction()
    with pytest.raises(NotImplementedError, match="derive from IParamFunction and override it"):
        plain.DoEvalPar(1.0, [0.0])
    with pytest.raises(NotImplementedError, match="returns its parameters from"):
        plain.Parameters()
    with pytest.raises(NotImplementedError, match="takes its parameters through"):
        plain.SetParameters([0.0])
    with pytest.raises(NotImplementedError, match="says how many parameters it has from"):
        plain.NPar()


def test_a_gauss_legendre_rule_integrates_the_order_its_caller_sets() -> None:
    """``GaussLegendreIntegrator``: the fixed rule, its order, its options and its answer."""
    rule = ROOT.Math.GaussLegendreIntegrator()
    rule.SetFunction(lambda x: x * x)
    assert rule.Integral(0.0, 1.0) == pytest.approx(1 / 3, rel=1e-13)
    assert rule.GetNumberPoints() == 10 and rule.NEval() == 10
    points, weights = rule.GetWeightVectors()
    assert len(points) == len(weights) == 10
    assert rule.Options()["Integrator"] == "GaussLegendre"
    rule.SetNumberPoints(20)
    rule.SetRelTolerance(1e-12)
    rule.SetAbsTolerance(1e-14)
    rule.SetOptions({"Points": 12})
    assert rule.GetNumberPoints() == 12


def test_the_gauss_integrator_scales_by_the_absolute_value_and_answers_both_sides() -> None:
    """``GaussIntegrator``: ``Integral``, ``Result``, the two one-sided forms, ``AbsValue``."""
    gauss = ROOT.Math.GaussIntegrator()
    gauss.SetFunction(lambda x: x * x)
    assert gauss.Integral(0.0, 1.0) == pytest.approx(1 / 3, rel=1e-12)
    assert gauss.Result() == pytest.approx(1 / 3, rel=1e-12)
    assert gauss.IntegralUp(1.0) == pytest.approx(1 / 3, rel=1e-12)
    assert gauss.IntegralLow(-1.0) == pytest.approx(1 / 3, rel=1e-12)
    assert gauss.Error() >= 0.0 and gauss.Status() == 0
    gauss.AbsValue(True)
    assert gauss.Integral(-1.0, 1.0) == pytest.approx(2 / 3, rel=1e-12)
    gauss.SetNumberPoints(5)
    gauss.SetRelTolerance(1e-12)
    gauss.SetAbsTolerance(1e-14)
    gauss.SetOptions({"Points": 4})
    assert gauss.Options()["Integrator"] == "Gauss"
    with pytest.raises(Exception, match="IntegralCauchy"):
        gauss.IntegralCauchy(0.0, 1.0, 0.5)


def test_the_brent_minimiser_finds_a_minimum_and_reports_its_bracket() -> None:
    """``BrentMinimizer1D``: the minimum, its function value, the bracket and GSL's status."""
    minimiser = ROOT.Math.BrentMinimizer1D()
    minimiser.SetFunction(lambda x: (x - 2.0) ** 2, 0.0, 5.0)
    assert minimiser.Minimize(100) and minimiser.XMinimum() == pytest.approx(2.0, rel=1e-6)
    assert minimiser.Name() == "BrentMinimizer1D"
    assert minimiser.FValMinimum() == pytest.approx(0.0, abs=1e-12)
    assert minimiser.XLower() <= minimiser.XMinimum() <= minimiser.XUpper()
    assert minimiser.FValLower() >= 0.0 and minimiser.FValUpper() >= 0.0
    assert minimiser.Iterations() >= 1 and minimiser.Status() == 0
    minimiser.SetDefaultNpx(50)
    minimiser.SetDefaultNSearch(5)
    minimiser.SetNpx(20)
    minimiser.SetLogScan(False)


def test_a_root_finder_iterated_by_hand_reports_gsls_codes() -> None:
    """``SetFunction`` then ``Iterate`` until ``Status`` is ``GSL_SUCCESS``, as GSL's own loop."""
    finder = ROOT.Math.RootFinder(ROOT.Math.RootFinder.kGSL_BISECTION)
    finder.SetMethod(ROOT.Math.RootFinder.kGSL_BISECTION)
    finder.SetFunction(lambda x: x * x - 2.0, 0.0, 2.0)
    codes = [finder.Iterate() for _ in range(200)]
    assert codes[-1] == 0 and finder.Status() == 0
    assert finder.Root() == pytest.approx(2.0**0.5, rel=1e-9)
    assert finder.Iterations() >= 1
    unfed = ROOT.Math.RootFinder()
    assert unfed.Iterate() == -1 and unfed.Status() == -1


def test_a_delaunay_helper_triangulates_a_graph_and_reads_its_bounds() -> None:
    """``TGraphDelaunay2D``: the triangles under a ``TGraph2D``, the surface's height, and the
    points' own bounds."""
    graph = ROOT.TGraph2D(4)
    for at, (x, y, z) in enumerate([(0, 0, 1), (1, 0, 2), (0, 1, 3), (1, 1, 4)]):
        graph.SetPoint(at, x, y, z)
    helper = ROOT.TGraphDelaunay2D(graph)
    assert helper.FindAllTriangles() and helper.GetNdt() == 2
    assert helper.ComputeZ(0.25, 0.25) == pytest.approx(1.75, rel=1e-12)
    assert (helper.GetXNmin(), helper.GetXNmax()) == (0.0, 1.0)
    assert (helper.GetYNmin(), helper.GetYNmax()) == (0.0, 1.0)
    assert helper.GetGraph2D() is graph
    helper.SetMarginBinsContent(7.0)
    assert helper.GetMarginBinsContent() == 7.0
    thin = ROOT.TGraph2D(2)
    thin.SetPoint(0, 0, 0, 1)
    thin.SetPoint(1, 1, 1, 2)
    assert ROOT.TGraphDelaunay2D(thin).FindAllTriangles() is False
