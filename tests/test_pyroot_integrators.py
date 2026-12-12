"""``ROOT::Math``'s integrators, against what ROOT 6.40.04's print for the same integrands."""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.core import integrators

Math = ROOT.Math


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    kept = [
        (options, {name: getattr(options, name) for name in vars(options) if name[0] == "_"
                   and not name.startswith("__") and name != "NAMES"})
        for options in (Math.IntegratorOneDimOptions, Math.IntegratorMultiDimOptions)
    ]  # fmt: skip
    yield from fresh(tmp_path)
    for options, values in kept:
        for name, value in values.items():
            setattr(options, name, value)


def square(x):
    return x * x


def gaussian(x):
    return math.exp(-x * x)


def kinked(x):
    return math.sqrt(abs(x))


def near(value):
    return pytest.approx(value, rel=1e-12)


@pytest.mark.parametrize(
    ("kind", "name", "whole", "kink", "counted"),
    [
        (0, "Gauss", 1.7724538509055159, 1.3333333334747286, (-1, -1, -1)),
        (1, "GaussLegendre", 2.0023708260627004, 0.97790192977043211, (3, 3, 3)),
        (2, "Adaptive", 1.7724538509055159, 1.3333333333347652, (-1, 31, 930)),
        (3, "AdaptiveSingular", 1.7724538509055159, 1.3333333333333324, (-1, 21, 252)),
        (4, "NonAdaptive", 1.7724538509055159, 1.3303307182653861, (-1, 21, 87)),
    ],
)
def test_each_rule_answers_and_counts_as_root_s(kind, name, whole, kink, counted):
    made = Math.Integrator(kind)
    made.SetFunction(Math.Functor1D(square))
    assert (made.Name(), made.Status(), made.NEval()) == (name, -1, counted[0])
    assert (made.Integral(0, 3), made.Status(), made.NEval()) == (near(9.0), 0, counted[1])
    assert made.Integral(gaussian) == near(whole)
    assert made.Integral(kinked, -1, 1) == near(kink)
    assert (made.NEval(), made.Result()) == (counted[2], near(kink))


def test_a_half_infinite_range_goes_up_from_a_point_or_down_from_one():
    for kind in (0, 3):
        made = Math.Integrator(kind)
        assert made.IntegralUp(gaussian, 0.5) == near(0.4249459190399677)
        assert made.IntegralLow(gaussian, 0.5) == near(1.3475079318655505)
        assert made(0.5) == made.IntegralLow(0.5)


def test_a_rule_that_cannot_meet_its_tolerance_says_so(capfd):
    fixed = Math.Integrator(Math.IntegrationOneDim.kNONADAPTIVE)
    fixed.Integral(kinked, -1, 1)
    assert (fixed.Status(), fixed.Error()) == (14, near(0.41852607394876223))
    gauss = Math.Integrator("Gauss")
    assert gauss.Integral(lambda x: 1 / x, 0, 1) == near(382504387994301.88)
    said = capfd.readouterr().err
    assert (
        "Error in <GSLError>: Error 14 in qng.c at 189 : "
        "failed to reach tolerance with highest-order rule\n"
    ) in said
    assert "Failed to reach the desired tolerance ; maxtol = 1e-09" in said


def test_no_function_is_complained_of_and_nothing_is_its_integral(capfd):
    assert (Math.Integrator().Integral(0, 1), Math.Integrator().Status()) == (0.0, -1)
    assert "Function has not been specified" in capfd.readouterr().err


def test_the_tolerances_the_size_and_the_rule_are_taken_in_root_s_order():
    made = Math.IntegratorOneDim(square, "adaptive", 1e-3, 1e-3, 100, 1)
    assert (made.Integral(0, 3), made.NEval()) == (near(9.0), 15)
    made.SetAbsTolerance(1e-12)
    made.SetRelTolerance(1e-12)
    made.SetFunction(kinked)
    assert made.Integral(-1, 1) == pytest.approx(4 / 3, rel=1e-9)
    assert (made.GetType("gauss"), made.GetName(4), made.GetName(9)) == (
        0,
        "NonAdaptive",
        "AdaptiveSingular",
    )


def test_a_singular_point_is_stopped_at_and_a_pole_is_stepped_round():
    made = Math.GSLIntegrator()
    assert made.Integral(kinked, [-1, 0, 1]) == pytest.approx(4 / 3, rel=1e-12)
    assert made.IntegralCauchy(square, 0, 2, 1) == pytest.approx(4.0, rel=1e-12)
    assert made.Integral(kinked, []) == 0.0


def test_gsl_s_own_class_has_its_own_tolerances_and_rules():
    """Its relative tolerance is 1e-6, not the options' 1e-9, which its answer shows."""
    made = Math.GSLIntegrator()
    assert (made.GetTypeName(), made.GetType()) == ("AdaptiveSingular", 3)
    assert made.IntegralLow(gaussian, 3) == near(1.7724342737126011)
    assert (made.IntegralUp(0), made.NEval()) == (near(0.88622692545275694), 84)
    ruled = Math.GSLIntegrator(Math.Integration.kADAPTIVE, Math.Integration.kGAUSS15)
    assert (ruled.Integral(square, 0, 3), ruled.NEval()) == (near(9.0), 15)
    ruled.SetIntegrationRule(Math.Integration.kGAUSS61)
    assert (ruled.Integral(0, 3), ruled.NEval()) == (near(9.0), 61)
    assert Math.GSLIntegrator("Gauss", 1e-3).GetType() == 0


def test_the_defaults_print_as_root_lists_them(capsys):
    Math.IntegratorOneDimOptions.PrintDefault()
    Math.IntegratorMultiDimOptions.PrintDefault()
    assert capsys.readouterr().out == (
        "Default options for numerical integrator AdaptiveSingular : \n"
        "       Absolute tolerance :           1e-09\n"
        "       Relative tolerance :           1e-09\n"
        "           Workspace size :            1000\n"
        "           Rule (Npoints) :               3\n"
        "Default options for numerical integrator ADAPTIVE : \n"
        "       Absolute tolerance :               0\n"
        "       Relative tolerance :           1e-09\n"
        "           Workspace size :          100000\n"
        "     (max) function calls :          100000\n"
    )


def test_the_defaults_are_what_the_next_integrator_starts_with(capfd):
    one, many = Math.IntegratorOneDimOptions, Math.IntegratorMultiDimOptions
    one.SetDefaultIntegrator("GaussLegendre")
    assert (one.DefaultIntegratorType(), one.DefaultNPoints()) == (1, 10)
    assert Math.Integrator().Name() == "GaussLegendre"
    one.SetDefaultNPoints(5)
    one.SetDefaultWKSize(50)
    assert (Math.Integrator().NEval(), one.DefaultWKSize()) == (5, 50)
    one.SetDefaultIntegrator("nothing known")
    one.SetDefaultIntegrator("")
    assert one.DefaultIntegrator() == "GaussLegendre"
    many.SetDefaultIntegrator("plain")
    many.SetDefaultNCalls(500)
    many.SetDefaultAbsTolerance(0.1)
    many.SetDefaultRelTolerance(0.2)
    assert (many.DefaultNCalls(), many.DefaultAbsTolerance(), many.DefaultRelTolerance()) == (
        500,
        0.1,
        0.2,
    )
    assert Math.IntegratorMultiDim().Name() == "PLAIN"
    assert capfd.readouterr().err.count("Invalid type name specified nothing known") == 1


def surface(x):
    return math.exp(-x[0] * x[0]) * x[1]


def slope(x):
    return math.exp(x[0] * x[1])


BOX = ([0.0, 0.0], [1.0, 2.0])


@pytest.mark.parametrize(
    ("kind", "name", "value", "error"),
    [
        (0, "ADAPTIVE", 1.4936482656248513, 2.711e-10),
        (1, "VEGAS", 1.4936423436439281, 7.972636538606495e-06),
        (2, "MISER", 1.4938022197873644, 0.00044469251037324692),
        (3, "PLAIN", 1.4899789651169406, 0.0030849024175514696),
    ],
)
def test_each_rule_over_a_box_answers_as_root_s(kind, name, value, error):
    """The Monte Carlos draw GSL's own stream, so their errors are the same errors."""
    made = Math.IntegratorMultiDim(kind)
    made.SetFunction(Math.Functor(surface, 2))
    assert (made.Name(), made.Status()) == (name, -1)
    assert made.Integral(*BOX) == pytest.approx(value, rel=1e-11)
    assert (made.Result(), made.Status()) == (pytest.approx(value, rel=1e-11), 0)
    assert made.Error() == pytest.approx(error, rel=1e-3)


def test_a_box_s_integrator_takes_its_function_first_or_with_the_box():
    f = Math.Functor(slope, 2)
    first = Math.IntegratorMultiDim(f, "adaptive", 1e-5, 1e-5, 10000)
    assert first.Integral(*BOX) == near(3.6838715896788443)
    assert Math.IntegratorMultiDim(f, True).Name() == "ADAPTIVE"
    assert Math.IntegratorMultiDim().Integral(f, *map(np.array, BOX)) == pytest.approx(
        3.68387, rel=1e-5
    )
    assert isinstance(first.GetIntegrator(), Math.AdaptiveIntegratorMultiDim)


def test_the_adaptive_rule_over_a_box_reports_and_limits_as_root_s():
    made = Math.AdaptiveIntegratorMultiDim(Math.Functor(slope, 2), 1e-5, 1e-5, 10000)
    assert (made.Integral(*BOX), made.NEval()) == (near(3.6838715896788443), 221)
    assert made.Error() == pytest.approx(2.6280785254906291e-05, rel=1e-6)
    assert made.RelError() == pytest.approx(7.134012306112282e-06, rel=1e-6)
    made.SetAbsTolerance(0)
    made.SetRelTolerance(1e-12)
    made.SetMinPts(50)
    made.SetMaxPts(200)
    made.SetSize(10000)
    assert (made.Integral(*BOX) > 0, made.Status(), made.NEval() <= 200) == (True, 1, True)


def test_a_rule_for_boxes_warns_of_a_line_as_root_s_does(capfd):
    made = Math.IntegratorMultiDim()
    assert made.Integral(*BOX) == 0.0
    made.SetFunction(Math.Functor(lambda x: x[0], 1))
    assert (made.Integral([0.0], [1.0]), made.Status()) == (0.0, 3)
    assert (
        "Warning in <ROOT::Math::AdaptiveIntegratorMultiDim::Integral>: "
        "Wrong function dimension; n = 1\n"
    ) in capfd.readouterr().err


def test_a_box_with_a_different_number_of_corners_is_refused():
    made = Math.IntegratorMultiDim()
    made.SetFunction(slope, 2)
    for corners in (([0.0], [1.0, 2.0]), ([], [])):
        with pytest.raises(ValueError, match="as many lower corners as upper ones"):
            made.Integral(*corners)


def test_a_rule_of_no_kind_at_all_has_nothing_to_integrate_with():
    nothing = integrators._Box()
    nothing.SetFunction(slope, 2)
    with pytest.raises(NotImplementedError):
        nothing.Integral(*BOX)


def test_a_monte_carlo_goes_on_along_its_stream(capfd):
    made = Math.GSLMCIntegrator("VEGAS", 1e-3, 1e-3, 5000)
    made.SetFunction(Math.Functor(slope, 2))
    assert (made.GetTypeName(), made.GetType()) == ("VEGAS", 1)
    assert made.Integral(*BOX) == near(3.6839908348568189)
    assert made.Sigma() == pytest.approx(0.00056373797205125451, rel=1e-10)
    assert made.ChiSqr() == pytest.approx(2.0355168037414848, rel=1e-9)
    assert (made.Integral(*BOX), made.NEval()) == (near(3.6837515022056313), 5000)
    miser = Math.GSLMCIntegrator("Miser", 1e-3, 1e-3, 5000)
    miser.SetFunction(Math.Functor(slope, 2))
    assert miser.Integral(*BOX) == near(3.6973133603732582)
    assert Math.GSLMCIntegrator("of no kind").GetTypeName() == "VEGAS"
    assert "Invalid integration type : use Vegas as default" in capfd.readouterr().err


def test_a_monte_carlo_takes_the_parameters_of_its_own_kind_alone(capfd):
    vegas = Math.GSLMCIntegrator(Math.MCIntegration.kVEGAS, -1, -1, 5000)
    vegas.SetFunction(Math.Functor(slope, 2))
    vegas.SetParameters(Math.VegasParameters(iterations=1))
    vegas.SetMode(0)
    assert (vegas.Integral(*BOX), vegas.ChiSqr()) == (pytest.approx(3.684, rel=0.02), 0.0)
    miser = Math.GSLMCIntegrator(Math.MCIntegration.kMISER, -1, -1, 5000)
    miser.SetFunction(Math.Functor(slope, 2))
    miser.SetParameters(Math.VegasParameters())
    untouched = Math.GSLMCIntegrator(Math.MCIntegration.kMISER, -1, -1, 5000)
    untouched.SetFunction(Math.Functor(slope, 2))
    assert miser.Integral(*BOX) == untouched.Integral(*BOX)
    miser.SetParameters(Math.MiserParameters(2, dither=0.1))
    assert miser.Integral(*BOX) == pytest.approx(3.684, rel=0.05)
    assert "Parameters type is different from integration type" in capfd.readouterr().err
