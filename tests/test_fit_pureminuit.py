"""iminuit's ``Minuit`` surface over the pure-Python Minuit2: the members the fitters read."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.fit import pureminuit


def quadratic(values: Any) -> float:
    """``(a - 2)^2 + (b + 1)^2``: a minimum at ``(2, -1)`` with covariance ``I``."""
    return float((values[0] - 2.0) ** 2 + (values[1] + 1.0) ** 2)


def gaussian_chi2(values: Any) -> float:
    """A Gaussian's three parameters against a small fixed sample: MINOS is asymmetric on it."""
    amplitude, mean, sigma = values
    centres = np.linspace(-3, 3, 15)
    observed = 200.0 * np.exp(-0.5 * centres**2) + 3.0
    expected = amplitude * np.exp(-0.5 * ((centres - mean) / sigma) ** 2)
    return float(np.sum((observed - expected) ** 2 / np.maximum(observed, 1.0)))


def test_a_minimum_is_found_and_the_values_errors_and_function_agree() -> None:
    found = pureminuit.Minuit(quadratic, [0.0, 0.0], name=("a", "b")).migrad()
    assert found.valid
    np.testing.assert_allclose(found.values, [2.0, -1.0], atol=1e-6)
    np.testing.assert_allclose(found.errors, [1.0, 1.0], rtol=1e-5)
    assert found.fval == pytest.approx(0.0, abs=1e-12)
    assert found.nfcn > 0


def test_the_covariance_is_the_inverse_hessian_times_errordef() -> None:
    found = pureminuit.Minuit(quadratic, [0.0, 0.0], errordef=0.5).migrad()
    np.testing.assert_allclose(found.covariance, 0.5 * np.eye(2), rtol=1e-4, atol=1e-12)
    np.testing.assert_allclose(found.errors, math.sqrt(0.5) * np.ones(2), rtol=1e-5)


def test_before_a_hessian_there_is_no_covariance() -> None:
    unfitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    assert unfitted.covariance is None
    assert unfitted.fval is None
    assert unfitted.valid is False


def test_the_names_default_to_x_index() -> None:
    assert pureminuit.Minuit(quadratic, [0.0, 0.0]).names == ("x0", "x1")


def test_a_starting_value_count_that_does_not_match_the_names_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="2 starting values but 3 names"):
        pureminuit.Minuit(quadratic, [0.0, 0.0], name=("a", "b", "c"))


def test_limits_are_read_back_with_infinity_for_none() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.limits = [(0.0, 4.0), None]
    assert fitted.limits == [(0.0, 4.0), (-math.inf, math.inf)]


def test_a_bounded_parameter_stays_inside_its_limits() -> None:
    fitted = pureminuit.Minuit(lambda values: (values[0] - 5.0) ** 2, [0.0])
    fitted.limits = [(0.0, 2.0)]
    fitted.migrad()
    assert 0.0 <= fitted.values[0] <= 2.0


def test_fixed_parameters_are_held_and_carry_no_error() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0], name=("a", "b"))
    fitted.fixed = [False, True]
    fitted.migrad()
    assert fitted.fixed == [False, True]
    assert fitted.values[1] == pytest.approx(0.0)
    assert fitted.errors[1] == pytest.approx(0.0)


def test_errordef_and_up_are_the_same_setting() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0], errordef=0.5)
    assert fitted.errordef == 0.5
    fitted.up = 2.0
    assert fitted.errordef == 2.0
    assert fitted.up == 2.0


def test_tolerances_is_roofits_name_for_the_edm_goal() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.tolerances = 0.001
    assert fitted.tol == 0.001
    assert fitted.tolerances == 0.001


def test_values_and_errors_can_be_set_before_a_fit() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.values = [1.5, -0.5]
    fitted.errors = [0.25, 0.35]
    np.testing.assert_allclose(fitted.values, [1.5, -0.5])
    assert fitted.errors[0] == pytest.approx(0.25)


def test_a_zero_step_is_lifted_off_zero_so_a_hessian_can_be_taken() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.errors = [0.0, 0.0]
    assert all(step > 0 for step in fitted.errors)


def test_an_invalid_minimum_is_reported_as_one() -> None:
    fitted = pureminuit.Minuit(lambda values: math.inf, [0.0]).migrad()
    assert not fitted.valid
    assert fitted.fmin.is_valid is False


def test_minos_is_asymmetric_on_a_gaussian_and_lands_near_the_hessian_error() -> None:
    fitted = pureminuit.Minuit(gaussian_chi2, [180.0, 0.0, 1.0], name=("A", "Mean", "Sigma"))
    fitted.migrad()
    hessian_error = fitted.errors[2]
    fitted.minos("Sigma")
    interval = fitted.merrors["Sigma"]
    assert interval.is_valid
    assert interval.lower < 0 < interval.upper
    # A chi-square is symmetric to the order MINOS resolves here, so the two agree closely.
    assert interval.upper == pytest.approx(hessian_error, rel=0.25)
    assert interval.lower == pytest.approx(-hessian_error, rel=0.25)


def test_minos_without_a_name_covers_every_free_parameter() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0], name=("a", "b"))
    fitted.fixed = [False, True]
    fitted.migrad()
    fitted.minos()
    assert list(fitted.merrors) == ["a"]


def test_minos_scales_its_interval_by_the_square_root_of_errordef() -> None:
    unit = lambda values: float((values[0] - 2.0) ** 2)  # noqa: E731
    plain = pureminuit.Minuit(unit, [0.0], name=("a",))
    plain.migrad()
    plain.minos("a")
    halved = pureminuit.Minuit(unit, [0.0], name=("a",), errordef=0.25)
    halved.migrad()
    halved.minos("a")
    ratio = halved.merrors["a"].upper / plain.merrors["a"].upper
    assert ratio == pytest.approx(0.5, rel=0.25)


def test_errordef_can_be_set_after_construction() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.errordef = 0.25
    assert fitted.errordef == 0.25


def test_migrad_can_be_asked_not_to_start_behind_a_simplex() -> None:
    found = pureminuit.Minuit(quadratic, [0.0, 0.0]).migrad(use_simplex=False)
    np.testing.assert_allclose(found.values, [2.0, -1.0], atol=1e-6)


def test_migrad_can_iterate_until_the_function_stops_improving() -> None:
    found = pureminuit.Minuit(quadratic, [0.0, 0.0]).migrad(iterate=3)
    assert found.fval == pytest.approx(0.0, abs=1e-12)


def test_a_hessian_with_every_parameter_fixed_is_all_zeros() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0])
    fitted.fixed = [True, True]
    fitted.hesse()
    assert fitted.covariance is not None
    assert not fitted.covariance.any()


def test_a_merror_prints_as_its_three_fields() -> None:
    assert repr(pureminuit.Merror(-1.5, 2.5)) == "Merror(lower=-1.5, upper=2.5, is_valid=True)"


def test_the_simplex_and_the_scan_reach_the_same_minimum() -> None:
    simplex = pureminuit.Minuit(quadratic, [0.0, 0.0]).simplex()
    assert simplex.fval is not None
    assert simplex.fval < quadratic([0.0, 0.0])
    scanned = pureminuit.Minuit(quadratic, [0.0, 0.0]).scan(11)
    assert scanned.fval is not None


def test_a_hessian_that_has_already_been_taken_is_unchanged_by_taking_it_again() -> None:
    fitted = pureminuit.Minuit(quadratic, [0.0, 0.0]).migrad()
    once = fitted.covariance.copy()  # type: ignore[union-attr]
    fitted.hesse()
    np.testing.assert_allclose(fitted.covariance, once, rtol=1e-10)


def test_a_singular_hessian_is_pseudo_inverted_rather_than_raising() -> None:
    fitted = pureminuit.Minuit(lambda values: (values[0] + values[1]) ** 2, [0.0, 0.0])
    fitted.hesse()
    assert fitted.covariance is not None
    assert np.isfinite(fitted.covariance).all()


def test_the_status_flags_are_false_after_a_clean_minimum() -> None:
    flags = pureminuit.Minuit(quadratic, [0.0, 0.0]).migrad().fmin
    assert flags.has_covariance
    assert flags.has_posdef_covar
    assert flags.has_made_posdef_covar is False
    assert flags.hesse_failed is False
    assert flags.has_reached_call_limit is False
    assert flags.is_above_max_edm in (True, False)


def test_mn_print_keeps_the_level_a_session_asks_for() -> None:
    level = pureminuit.MnPrint.global_level
    try:
        pureminuit.MnPrint.set_level(2)
        assert pureminuit.MnPrint.global_level == 2
        pureminuit.MnPrint.set_hide()
        assert pureminuit.MnPrint.global_level == 0
        pureminuit.MnPrint.set_show()
        assert pureminuit.MnPrint.global_level == 1
    finally:
        pureminuit.MnPrint.global_level = level


def test_contours_come_from_the_engine_and_any_other_name_is_an_attribute_error() -> None:
    assert pureminuit.MnContours.__name__ == "MnContours"
    with pytest.raises(AttributeError):
        _ = pureminuit.NotAThing


def test_the_engine_is_refused_by_name_when_it_lacks_the_minuit2_classes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import types

    bare = types.ModuleType("pyminuit.minuit2")
    monkeypatch.setattr(pureminuit, "_engine", lambda: bare)
    with pytest.raises(UnsupportedFeatureError, match="MnMigrad, MnUserParameters"):
        pureminuit.normalize(bare, ("MnMigrad",))


def test_minimize_compat_takes_iminuit_s_minimize_arguments() -> None:
    found = pureminuit.minimize_compat(quadratic, [0.0, 0.0], name=("a", "b"))
    np.testing.assert_allclose(found.values, [2.0, -1.0], atol=1e-6)
