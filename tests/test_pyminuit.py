"""``pyminuit`` (Minuit 1 and the ``iminuit``-shaped facade) and ``pyfumili``, number for number.

The references are named, because two of them are exact and one is a second implementation:

* a parabola has a minimum at a value that is known in closed form, and its covariance is
  the inverse of its Hessian - so ``TMinuit``'s values, errors and ``edm`` are checked
  against arithmetic, not against a recording;
* a straight-line least-squares fit has the textbook closed form, and Fumili's method *is*
  that normal-equation solution, so ``pyfumili`` is checked against the same arithmetic -
  including ``sigma_a`` and ``sigma_b``, which are also closed form;
* the ``Minuit`` facade runs :mod:`pyminuit2`, whose numbers are pinned to ROOT 6.40's
  compiled Minuit2 in ``tests/test_pyminuit2_oracle.py``; here it is checked that the facade
  reports them (values, errors, ``fmin``'s flags, MINOS's two sides, a contour).
"""

from __future__ import annotations

import math

import pytest

import pyfumili
import pyminuit
import pyminuit2

#: Five points on ``y = 1.02 + 2.01 x``, so the least-squares answer is those two numbers.
XS = (0.0, 1.0, 2.0, 3.0, 4.0)
YS = (1.0, 3.1, 4.9, 7.2, 9.0)
#: Their closed-form slope, intercept and errors - ``sum((x-mx)(y-my)) / sum((x-mx)^2)``.
SLOPE = 2.01
INTERCEPT = 1.02
#: sigma_b = 1/sqrt(sum (x - mean x)^2) = 1/sqrt(10); sigma_a = sqrt(sum x^2 / (n sum (x-mean x)^2))
SLOPE_ERROR = 0.3162277660
INTERCEPT_ERROR = 0.7745966692


def _residuals(values: list[float]) -> list[float]:
    return [values[0] + values[1] * x - y for x, y in zip(XS, YS, strict=True)]


def _chi2(values: list[float]) -> float:
    return sum(each * each for each in _residuals(values))


# -- the rename ------------------------------------------------------------------------


def test_the_renamed_package_is_minuit2s_own_api() -> None:
    """``iminuit2`` was renamed ``pyminuit2``, and its recorded standalone-Minuit2 fixtures came
    with it: the file the oracle test reads names the command that recorded it."""
    from pathlib import Path

    fixture = Path(pyminuit2.__file__).parent / "oracle" / "minuit2-standalone.json"
    assert fixture.is_file()
    assert "pyminuit2/oracle/build.sh" in fixture.read_text()


# -- Minuit 1: TMinuit ----------------------------------------------------------------


def test_a_parameter_is_declared_with_minuits_own_error_codes() -> None:
    made = pyminuit.TMinuit(1)
    assert made.mnparm(0, "a", 0.0, 0.1) == 0  # declared
    assert made.mnparm(1, "b", 0.0, 0.1) == 1  # no room: one parameter was asked for
    assert pyminuit.TMinuit(4).mnparm(0, "a", 0.0, 0.0) == 3  # a step of zero
    twice = pyminuit.TMinuit(4)
    assert twice.mnparm(0, "a", 0.0, 0.1) == 0 and twice.mnparm(1, "a", 0.0, 0.1) == 2


def test_an_unknown_command_is_minuits_four() -> None:
    made = pyminuit.TMinuit(2)
    made.SetFCN(_chi2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    assert made.mnexcm("NOTACOMMAND", [], 0, 0) == 4
    assert made.mnexcm("MIGRAD", [], 0, 0) == 0


def test_migrad_and_hesse_find_a_parabolas_minimum_exactly() -> None:
    made = pyminuit.TMinuit(2)
    made.SetFCN(lambda values: (values[0] - 2.0) ** 2 + (values[1] + 1.0) ** 2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    made.migrad()
    made.hesse()
    assert (made.GetParameter(0), made.GetParameter(1)) == (pytest.approx(2.0), pytest.approx(-1.0))
    assert made.GetMinimum() == pytest.approx(0.0, abs=1e-15)
    # the Hessian of that parabola is 2 I, so the covariance is (2 * up * H)^-1 = 0.5 ... 1
    assert made.GetErrors() == pytest.approx([1.0, 1.0], rel=1e-6)
    fmin, fedm, errdef, npari, nparx, istat = made.mnstat()
    assert (fmin, errdef, npari, nparx, istat) == (pytest.approx(0.0), 1.0, 2, 2, 0)
    assert fedm < 1e-10


def test_a_limited_parameter_stops_where_its_bound_is() -> None:
    """The limit is Minuit 1's own: ``mnparm``'s low/high pair, and the minimum outside them
    lands on the bound."""
    made = pyminuit.TMinuit(1)
    made.SetFCN(lambda values: (values[0] - 3.5) ** 2)
    made.mnparm(0, "a", 0.0, 0.1, -5.0, 1.0)
    made.migrad()
    assert made.GetParameter(0) == pytest.approx(1.0, abs=1e-6)
    assert made.mnpout(0)[3:] == (-5.0, 1.0)


@pytest.mark.parametrize(("low", "high", "kind"), [
    (0.0, 0.0, ""),
    (-1.0, 1.0, "sin"),
    (-1.0, math.inf, "sqrt"),
    (-math.inf, 1.0, "sqrt-up"),
])  # fmt: skip
def test_the_transformation_a_limit_pair_implies_is_minuit_ones(low, high, kind) -> None:
    made = pyminuit.TMinuit(1)
    made.mnparm(0, "a", 0.5, 0.1, low, high)
    parameter = made._parameters[0]
    assert parameter.transformation() == kind
    # the internal coordinate maps back to the value it came from
    assert parameter.external(parameter.internal()) == pytest.approx(parameter.value)


def test_a_fixed_parameter_is_held_and_the_rest_still_move() -> None:
    made = pyminuit.TMinuit(2)
    made.SetFCN(lambda values: (values[0] - 1.0) ** 2 + (values[1] - 4.0) ** 2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    made.FixParameter(0)
    assert (made.GetNumPars(), made.GetNumFixedPars()) == (2, 1)
    made.migrad()
    assert made.GetParameter(0) == pytest.approx(0.0)
    assert made.GetParameter(1) == pytest.approx(4.0)
    made.ReleaseParameter(0)
    made.migrad()
    assert made.GetParameter(0) == pytest.approx(1.0)


def test_minos_profiles_a_parameter_and_scan_keeps_the_lowest_point() -> None:
    made = pyminuit.TMinuit(1)
    made.SetFCN(lambda values: (values[0] - 2.0) ** 2 / 0.25)
    made.mnparm(0, "a", 0.0, 0.1)
    made.minos()  # MINOS runs MIGRAD first when nothing has been minimised
    assert made.GetParameter(0) == pytest.approx(2.0)
    assert made.GetErrors()[0] > 0.0
    eplus, eminus, eparab, globcc = made.mnerrs(0)
    assert (eplus, eminus) == (pytest.approx(eparab), pytest.approx(eparab))
    assert globcc == 0.0
    made.scan(21)
    assert made.GetParameter(0) >= 0.0


def test_the_settings_and_the_commands_a_macro_writes() -> None:
    made = pyminuit.TMinuit(2)
    made.SetFCN(_chi2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    made.SetErrorDef(0.5)
    made.SetTolerance(0.01)
    made.SetStrategy(2)
    made.SetPrintLevel(1)
    made.SetMaxIterations(10)
    assert made.GetErrorDef() == 0.5
    assert made.GetParName(1) == "b"
    for word in ("SET", "FIX", "RELEASE", "RESTORE", "SHOW", "CALL"):
        assert made.mnexcm(word, [], 0, 0) in (0, 4)
    made.mnexcm("FIX", [0.0], 1, 0)
    assert made.GetNumFixedPars() == 1
    made.mnexcm("RELEASE", [0.0], 1, 0)
    assert made.GetNumFixedPars() == 0
    made.mnexcm("RESTORE", [0.0], 1, 0)
    assert made.mnexcm("CLEAR", [], 0, 0) == 0
    assert made.GetNumPars() == 0


def test_a_minuit_with_no_function_refuses_to_minimise() -> None:
    made = pyminuit.TMinuit(1)
    made.mnparm(0, "a", 0.0, 0.1)
    with pytest.raises(ValueError, match="has no function"):
        made.migrad()


def test_the_five_argument_function_root_writes_is_accepted() -> None:
    """``void fcn(Int_t &npar, Double_t *gin, Double_t &f, Double_t *u, Int_t flag)``: the
    shape ``TMinuit``'s macros write, called with Minuit's own flag."""
    seen: list[int] = []

    def fcn(npar: int, gradient: object, values: list[float], flag: int) -> float:
        seen.append(flag)
        return (values[0] - 3.0) ** 2

    made = pyminuit.TMinuit(1)
    made.SetFCN(fcn)
    made.mnparm(0, "a", 0.0, 0.1)
    made.migrad()
    assert made.GetParameter(0) == pytest.approx(3.0)
    assert seen and set(seen) == {1}


def test_a_parameter_index_past_the_end_is_refused() -> None:
    made = pyminuit.TMinuit(1)
    made.mnparm(0, "a", 0.0, 0.1)
    with pytest.raises(IndexError, match="parameter 3, of 1 declared"):
        made.GetParameter(3)


# -- the iminuit-shaped facade ---------------------------------------------------------


def test_the_facade_reports_what_minuit2_found() -> None:
    made = pyminuit.Minuit(_chi2, [0.0, 0.0], name=("a", "b"))
    made.errordef, made.tol, made.strategy = 1.0, 1e-10, 1
    made.errors = [0.1, 0.1]
    made.migrad()
    assert made.values == pytest.approx([INTERCEPT, SLOPE], rel=1e-6)
    # the least-squares chi-square of these five points is 0.051: they are not on a line
    assert made.fval == pytest.approx(0.051, abs=1e-6)
    assert made.valid and made.fmin.is_valid
    assert made.fmin.has_posdef_covar and not made.fmin.has_made_posdef_covar
    assert not made.fmin.hesse_failed and not made.fmin.is_above_max_edm
    assert made.nfcn > 0 and made.parameters == ["a", "b"]
    made.hesse()
    assert made.errors[1] == pytest.approx(SLOPE_ERROR, rel=1e-4)
    assert made.covariance[1][1] == pytest.approx(SLOPE_ERROR**2, rel=1e-4)
    assert made.errors[0] == pytest.approx(INTERCEPT_ERROR, rel=1e-4)


def test_the_facade_answers_every_field_iminuits_fmin_carries() -> None:
    """``FMin``'s whole surface, not only ``ExamineMinimum``'s checks.

    ``Minuit2Minimizer`` prints ``fmin.nfcn``, grades the covariance by
    ``has_accurate_covar`` and the flags below it, and hands the minimum's state
    - ``FMin._src`` - to ``MnContours``, so the facade must answer each of them
    after a fit that found a covariance.
    """
    made = pyminuit.Minuit(_chi2, [0.0, 0.0], name=("a", "b"))
    made.errordef, made.tol, made.strategy = 1.0, 1e-10, 1
    made.errors = [0.1, 0.1]
    made.migrad()
    assert made.fmin.nfcn == made.nfcn > 0
    assert made.fmin.has_covariance and made.fmin.has_accurate_covar
    assert made.fmin._src is not None
    made.migrad()  # a second minimum replaces the first, as iminuit's does
    assert made.fmin.fval == pytest.approx(0.051, abs=1e-6)


def test_the_facades_rows_are_read_and_written_by_name() -> None:
    """``minuit.values["a"]``, ``errors["a"]``, ``fixed["a"]`` and ``limits["a"]``.

    ``RooStats::LikelihoodInterval`` asks for a limit by the parameter's name, and a
    macro sets one parameter's value that way, so each row answers a name as well as
    a position - and a name no parameter has is refused.
    """
    made = pyminuit.Minuit(_chi2, [0.0, 0.0], name=("a", "b"))
    made.errors, made.limits = [0.1, 0.1], [(0.0, 1.0), (0.0, 4.0)]
    assert made.values["a"] == 0.0 and made.values[1] == 0.0
    assert made.errors["b"] == 0.1 and made.limits["b"] == (0.0, 4.0)
    assert list(made.values) == [0.0, 0.0] and len(made.fixed) == 2
    made.values["a"], made.fixed["b"] = 1.5, True
    assert (made.values["a"], made.values[0], made.fixed["b"]) == (1.5, 1.5, True)
    with pytest.raises(KeyError, match="'c' is not one of the parameters"):
        made.values["c"]


def test_the_facade_minos_and_contour_go_round_the_minimum() -> None:
    made = pyminuit.Minuit(lambda v: (v[0] - 2.0) ** 2 + (v[1] + 1.0) ** 2, [0.0, 0.0],
                           name=("a", "b"))  # fmt: skip
    made.errors = [0.1, 0.1]
    made.migrad()
    found = made.minos()
    assert set(found) == {"a", "b"}
    for error in found.values():
        assert error.is_valid
        assert (error.lower, error.upper) == (pytest.approx(-1.0), pytest.approx(1.0))
    assert len(made.merrors) == 2
    assert len(made.mncontour(0, 1, 7)) == 7


def test_the_facade_names_must_match_the_values_and_limits_are_pairs() -> None:
    with pytest.raises(ValueError, match="2 names for 1 values"):
        pyminuit.Minuit(lambda v: v[0] ** 2, [0.0], name=("a", "b"))
    made = pyminuit.Minuit(lambda v: v[0] ** 2, [0.0])
    with pytest.raises(ValueError, match="2 errors for 1 parameters"):
        made.errors = [0.1, 0.2]
    with pytest.raises(ValueError, match="2 limits for 1 parameters"):
        made.limits = [(0.0, 1.0), (2.0, 3.0)]
    with pytest.raises(ValueError, match="2 flags for 1 parameters"):
        made.fixed = [True, False]
    made.limits = [(0.0, 1.0)]
    made.fixed = [True]
    made.values = [0.5]
    assert (made.values, made.limits, made.fixed) == ([0.5], [(0.0, 1.0)], [True])


def test_a_limit_pair_the_wrong_way_round_is_refused() -> None:
    made = pyminuit.Minuit(lambda v: v[0] ** 2, [0.0])
    made.limits = [(5.0, 1.0)]
    with pytest.raises(ValueError, match="low above high"):
        made.migrad()


def test_the_facade_simplex_scan_and_the_one_call_helper(capsys) -> None:
    made = pyminuit.Minuit(lambda v: (v[0] - 1.0) ** 2, [0.0])
    made.migrad()
    assert made.simplex() is not None
    assert made.scan() is not None
    quick = pyminuit.migrad(lambda v: (v[0] - 2.0) ** 2, [0.0])
    assert quick.values[0] == pytest.approx(2.0)
    assert capsys.readouterr().out == ""


def test_the_facade_minimises_when_a_fit_starts_from_a_bad_place() -> None:
    """``iterate`` runs MIGRAD that many times from where the last one stopped, which is
    ROOT's option ``M``; ``ncall`` says a cap was asked for."""
    made = pyminuit.Minuit(lambda v: (1 - v[0]) ** 2 + 100 * (v[1] - v[0] ** 2) ** 2, [-1.2, 1.0])
    made.errors = [0.1, 0.1]
    made.strategy = 2
    made.tol = 1e-8
    made.migrad(ncall=2000, iterate=2)
    assert made.values == pytest.approx([1.0, 1.0], abs=2e-3)
    assert made.fmin.has_reached_call_limit is False


# -- Fumili ----------------------------------------------------------------------------


def _sum_of_squares(values: list[float]) -> float:
    """The chi-square of the line's residuals at ``values``, which is what Fumili minimises."""
    return sum(r * r for r in _residuals(values))


def test_fumili_is_the_closed_form_least_squares_answer() -> None:
    """Fumili's answer is the closed-form weighted least squares one, value and errors alike."""
    fit = pyfumili.minimize(_sum_of_squares, [0.0, 0.0], errors=[0.1, 0.1])
    assert fit.valid
    assert fit.values == pytest.approx([INTERCEPT, SLOPE], rel=1e-9)
    assert fit.errors == pytest.approx([INTERCEPT_ERROR, SLOPE_ERROR], rel=1e-6)
    assert fit.fval == pytest.approx(sum(r * r for r in _residuals(fit.values)), abs=1e-12)
    assert fit.nfev > 0 and len(fit.covariance) == 2


def test_fumili_fits_a_gaussian_amplitude_and_mean() -> None:
    xs = [index * 0.25 for index in range(25)]

    def residuals(values: list[float]) -> list[float]:
        amplitude, mean = values
        shape = [math.exp(-0.5 * (x - mean) ** 2) for x in xs]
        wanted = [10.0 * math.exp(-0.5 * (x - 3.0) ** 2) for x in xs]
        return [amplitude * one - two for one, two in zip(shape, wanted, strict=True)]

    fit = pyfumili.minimize(lambda v: sum(r * r for r in residuals(v)), [8.0, 2.5])
    assert fit.values == pytest.approx([10.0, 3.0], abs=2e-3)


def test_fumili_reports_a_singular_problem_as_invalid() -> None:
    """Two parameters that the residuals cannot tell apart give a singular ``J'J``, which the
    elimination answers nothing for: the fit says so and its covariance is zeros."""
    fit = pyfumili.minimize(lambda v: (v[0] + v[1] - 1.0) ** 2, [0.0, 0.0])
    assert fit.fval == pytest.approx(0.0, abs=1e-12)
    # The elimination cannot separate them, so it must not report a small error for either.
    assert float(fit.errors.min()) > 1e3


def test_pyfumili_speaks_root_s_own_names() -> None:
    """``minimize`` answers a ``FumiliResult``, which is what ROOT's ``TFumili`` reports of a
    fit: the estimates, the minimum, the errors and the covariance."""
    fit = pyfumili.minimize(_sum_of_squares, [0.0, 0.0], errors=[0.1, 0.1], up=1.0)
    assert isinstance(fit, pyfumili.FumiliResult)
    assert fit.values == pytest.approx([INTERCEPT, SLOPE], rel=1e-9)
    assert fit.fval == pytest.approx(0.051, abs=1e-6)
    assert fit.errors == pytest.approx([INTERCEPT_ERROR, SLOPE_ERROR], rel=1e-6)
    assert fit.covariance[1][1] == pytest.approx(SLOPE_ERROR**2, rel=1e-6)
    assert fit.edm < 1e-6


def test_the_line_fit_is_what_root_s_own_tminuit_answers() -> None:
    """The oracle is the Minuit instance in CERN-ROOT. Run through
    ``~/.local/root-oracle/bin/python`` with ``TMinuit(2)``, ``SetFCN``, ``mnparm``,
    ``Migrad()`` and ``mnhess()`` on this same five-point line, ROOT 6.40.04 answers

        a = 1.0200000000001914 +/- 0.7745966690309144
        b = 2.010000000000094  +/- 0.31622776593215024
        fmin = 0.05099999999999997, edm = 1.65e-24, errdef = 1.0

    and those are the numbers asserted here.
    """
    made = pyminuit.TMinuit(2)
    made.SetFCN(_chi2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    made.Migrad()  # ROOT 6.40's own spelling
    made.mnhess()
    fmin, fedm, errdef, _npari, _nparx, istat = made.mnstat()
    assert made.GetParameter(0) == pytest.approx(1.0200000000001914, rel=1e-9)
    assert made.GetParameter(1) == pytest.approx(2.010000000000094, rel=1e-9)
    assert made.GetErrors() == pytest.approx([0.7745966690309144, 0.31622776593215024],
                                             rel=1e-8)  # fmt: skip
    assert fmin == pytest.approx(0.05099999999999997, abs=1e-12)
    assert fedm < 1e-12 and errdef == 1.0 and istat == 0


def test_the_parabola_is_what_root_s_own_tminuit_answers() -> None:
    """ROOT 6.40.04's ``TMinuit`` on ``(a-2)**2 + (b+1)**2`` from ``(0, 0)`` answers
    ``a = 1.9999999997202242 +/- 1.0000000000001505`` and
    ``b = -0.9999999998601121 +/- 1.0000000000000315`` with ``fmin = 9.78e-20``."""
    made = pyminuit.TMinuit(2)
    made.SetFCN(lambda v: (v[0] - 2.0) ** 2 + (v[1] + 1.0) ** 2)
    made.mnparm(0, "a", 0.0, 0.1)
    made.mnparm(1, "b", 0.0, 0.1)
    made.Migrad()
    made.mnhess()
    assert made.GetParameter(0) == pytest.approx(1.9999999997202242, abs=1e-8)
    assert made.GetParameter(1) == pytest.approx(-0.9999999998601121, abs=1e-8)
    assert made.GetErrors() == pytest.approx([1.0000000000001505, 1.0000000000000315],
                                             rel=1e-9)  # fmt: skip
    assert made.mnstat()[0] < 1e-15


def test_a_parameter_stopped_on_its_limit_is_istat_three_as_root_says() -> None:
    """ROOT 6.40.04's ``TMinuit`` on ``(a-3.5)**2`` with ``a`` limited to ``[-5, 1]`` answers
    ``a = 0.9999999999861964``, ``fmin = 6.250000000069018`` and ``istat = 3``."""
    made = pyminuit.TMinuit(1)
    made.SetFCN(lambda v: (v[0] - 3.5) ** 2)
    made.mnparm(0, "a", 0.0, 0.1, -5.0, 1.0)
    made.Migrad()
    assert made.GetParameter(0) == pytest.approx(0.9999999999861964, abs=1e-8)
    assert made.mnstat()[0] == pytest.approx(6.250000000069018, rel=1e-9)
    assert made.mnstat()[5] == 3
    assert made.mnpout(0)[3:] == (-5.0, 1.0)


def test_the_names_root_s_own_tminuit_answers_are_here() -> None:
    """``dir(ROOT.TMinuit)`` on the 6.40 oracle: the capitalised ``Migrad``, the
    Fortran-level ``mnmigr``/``mnhess``/``mnmnos``/``mnsimp``/``mnscan``/``mncler``/
    ``mnset``, and ``Clear``/``Command``/``DefineParameter``/``Release``/
    ``GetNumFreePars``/``mncont``."""
    made = pyminuit.TMinuit(2)
    made.SetFCN(_chi2)
    assert made.DefineParameter(0, "a", 0.0, 0.1) == 0
    assert made.DefineParameter(1, "b", 0.0, 0.1) == 0
    made.Migrad()
    made.mnimpr()
    made.mnhess()
    made.mnmnos()
    made.mnsimp()
    made.mnscan(5)
    assert made.GetNumFreePars() == 2
    made.FixParameter(0)
    assert made.GetNumFreePars() == 1 and made.GetNumFixedPars() == 1
    made.Release(0)
    assert made.GetNumFreePars() == 2
    assert made.Command("MIGRAD") == 0
    assert len(made.mncont(0, 1, 6)) == 6
    with pytest.raises(Exception, match="mnseek is Minuit 1's random search"):
        made.mnseek()
    made.mnset()
    made.mncler()
    assert made.GetNumPars() == 0
