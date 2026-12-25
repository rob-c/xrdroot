"""Minuit under ROOT's names: ``TMinuit``, ``TFitter`` and ``TMinuitMinimizer``.

The numbers are ROOT 6.40.04's own for the same calls of the same two functions, a bowl and a
flat valley; what Minuit prints is compared with ROOT line by line in pyminuit's own tests.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.fit import defaults
from xrdroot.pyroot.core import fitters, tminuit


@pytest.fixture(autouse=True)
def a_session_of_its_own(monkeypatch):
    """No fitter, no ``gMinuit`` and ROOT's own defaults, whatever ran before."""
    monkeypatch.setattr(fitters, "LATEST", {"result": None, "fitter": None, "room": 0})
    monkeypatch.setitem(tminuit.LAST, "minuit", None)
    monkeypatch.setattr(fitters.TVirtualFitter, "_default", "")
    monkeypatch.setattr(tminuit.Driver, "shared", None)
    for name, value in defaults.DEFAULTS.items():
        monkeypatch.setitem(defaults.DEFAULTS, name, value)
    monkeypatch.setitem(defaults.DEFAULTS, "Minimizer", "")


def bowl(npar, gin, f, par, flag):
    f.value = (par[0] - 3) ** 2 + 2 * (par[1] + 1) ** 2


def refs(count):
    return np.zeros((count, 1))


def quiet(fcn=bowl):
    made = ROOT.TMinuit(2)
    made.SetPrintLevel(-1)
    made.SetFCN(fcn)
    made.DefineParameter(0, "a", 0, 0.1, 0, 0)
    made.DefineParameter(1, "b", 0, 0.1, -5, 5)
    return made


# -- gMinuit --------------------------------------------------------------------------


def test_g_minuit_is_the_last_minuit_made_and_null_before_there_is_one():
    assert not ROOT.gMinuit
    assert (ROOT.gMinuit == None, repr(ROOT.gMinuit)) == (True, "None")  # noqa: E711
    with pytest.raises(AttributeError, match="gMinuit is null"):
        ROOT.gMinuit.Migrad()
    made = ROOT.TMinuit(5)
    assert ROOT.gMinuit
    assert made == ROOT.gMinuit
    assert ROOT.gMinuit.GetName() == "MINUIT"
    assert ROOT.TMinuit() == ROOT.gMinuit != made
    assert len({ROOT.gMinuit, ROOT.gMinuit}) == 1


def test_a_fit_by_the_older_minuit_leaves_itself_in_g_minuit(capsys):
    ROOT.TVirtualFitter.SetDefaultFitter("Minuit")
    heights = np.array([1.0, 3.1, 4.9, 7.2, 8.8])
    g = ROOT.TGraphErrors(5, np.arange(5.0), heights, np.zeros(5), np.full(5, 0.1))
    f = ROOT.TF1("line_by_minuit", "[0]+[1]*x+0*[0]*[1]", 0, 4)
    g.Fit(f, "Q")
    assert capsys.readouterr().out == ""
    assert (ROOT.gMinuit.GetNumPars(), ROOT.gMinuit.fCstatu) == (2, "CONVERGED ")
    g.Fit(f)
    assert "FROM MIGRAD    STATUS=CONVERGED" in capsys.readouterr().out
    assert ROOT.gMinuit.Contour(8, 0, 1).GetN() == 9


def test_a_fit_by_the_older_minuit_without_errors_is_printed_as_any_other(capsys):
    """ROOT scales such a fit's errors afterwards, so Minuit's own table would be out of date."""
    ROOT.TVirtualFitter.SetDefaultFitter("Minuit")
    g = ROOT.TGraph(5, np.arange(5.0), np.array([1.0, 3.1, 4.9, 7.2, 8.8]))
    g.Fit(ROOT.TF1("line_without_errors", "[0]+[1]*x+0*[0]*[1]", 0, 4))
    told = capsys.readouterr().out
    assert "Minimizer is Minuit / Migrad\nChi2                      =        0.091\n" in told
    assert "NCalls                    =           30\n" in told
    assert "p1                        =         1.97   +/-   0.0550757" in told


# -- TMinuit --------------------------------------------------------------------------


def test_minuit_gives_back_what_it_found_through_references():
    minuit, answer = quiet(), np.zeros(1)
    assert minuit.Migrad() == 0
    minuit.mnexcm("MINOS", None, 0, answer)
    assert answer[0] == 0
    value, error = np.zeros(1), np.zeros(1)
    assert minuit.GetParameter(1, value, error) == 2  # its number among the free ones
    assert (value[0], error[0]) == (pytest.approx(-1, abs=1e-3), pytest.approx(0.7071, abs=5e-3))
    above, below, parabolic, correlation = into = refs(4)
    minuit.mnerrs(0, *into)
    assert above[0] == pytest.approx(1, abs=1e-3) == -below[0]
    assert (parabolic[0], correlation[0]) == (pytest.approx(1, abs=1e-3), 0)
    matrix = np.zeros(9)
    minuit.mnemat(matrix, 3)  # room for three, of which two are there
    assert matrix[[0, 4]] == pytest.approx([1, 0.5], abs=1e-2)
    assert matrix[[2, 5, 6, 7, 8]].tolist() == [0] * 5


def test_a_parameter_is_told_with_its_limits_and_one_there_is_not_is_undefined():
    minuit, name = quiet(), ROOT.TString()
    *numbers, inside = into = refs(5)
    assert minuit.mnpout(1, name, *into) == 2
    assert (str(name), [n[0] for n in numbers], inside[0]) == ("b", [0, 0.1, -5, 5], 2)
    assert minuit.mnpout(9, name, *into) == -1
    assert (str(name), [n[0] for n in numbers], inside[0]) == ("undefined", [0] * 4, -1)


def test_a_name_goes_into_whatever_holds_one():
    from xrdroot.cppstd.buffers import CharBuffer
    from xrdroot.cppstd.cells import Cell

    minuit, held, buffer = quiet(), Cell("", "std::string"), CharBuffer(20)
    minuit.mnpout(0, held, None, None, None, None)
    minuit.mnpout(1, buffer, None, None, None, None)
    assert (held.value, str(buffer)) == ("a", "b")


def test_parameters_are_fixed_and_let_go_and_counted():
    minuit = quiet()
    assert (minuit.GetNumPars(), minuit.GetNumFreePars(), minuit.GetNumFixedPars()) == (2, 2, 0)
    assert minuit.FixParameter(1) == 0
    assert (minuit.GetNumPars(), minuit.GetNumFreePars(), minuit.GetNumFixedPars()) == (2, 1, 1)
    assert minuit.Release(1) == 0
    assert (minuit.fNpar, minuit.fNu) == (2, 2)
    minuit.mncler()
    assert minuit.GetNumPars() == 0


def test_commands_are_given_as_text_or_with_their_numbers(capsys):
    minuit, answer = quiet(), np.zeros(1)
    assert minuit.Command("SET ERR 4") == 0
    assert minuit.fUp == 4
    minuit.mncomd("SET ERR 2", answer)
    assert (answer[0], minuit.fUp) == (0, 2)
    minuit.mnexcm("NONSENSE", [1.0], 1, answer)
    assert answer[0] == 3
    assert capsys.readouterr().out == "UNKNOWN COMMAND IGNORED:NONSENSE\n"
    assert minuit.SetErrorDef(1) == 0
    assert minuit.fUp == 1


def test_a_number_by_its_address_is_a_list_of_one():
    class Address:
        value = 2.5

    assert tminuit.numbers(Address(), 1) == [2.5]


def test_what_is_known_before_a_minimisation_is_little():
    minuit, into = quiet(), refs(6)
    minuit.mnstat(*into)
    assert into[:, 0].tolist() == [0, 1, 1, 2, 2, 0]
    matrix = np.full(4, 7.0)
    minuit.mnemat(matrix, 2)
    assert matrix.tolist() == [7] * 4
    assert minuit.GetPlot() is None
    with pytest.raises(AttributeError, match="fNothing"):
        _ = minuit.fNothing


def test_a_contour_is_a_closed_graph_or_nothing(capsys, monkeypatch):
    minuit = quiet()
    minuit.Migrad()
    assert (minuit.Contour(3), minuit.GetStatus()) == (None, 2)
    graph = minuit.Contour(8, 0, 1)
    assert (graph.GetN(), minuit.GetStatus()) == (9, 0)
    assert graph.GetPointX(0) == graph.GetPointX(8) == pytest.approx(2, abs=1e-2)
    some = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    monkeypatch.setattr(minuit._program, "contour_of", lambda *asked: some)
    assert minuit.Contour(8).GetN() == 5
    assert "Returning a TGraph with 4 points only" in capsys.readouterr().err


def test_a_scan_is_a_graph_of_its_points():
    minuit = quiet()
    assert minuit.Command("SCAN 1") == 0
    plot = minuit.GetPlot()
    assert (plot.ClassName(), plot.GetN()) == ("TGraph", 43)
    ends = [plot.GetPointX(0), plot.GetPointY(0), plot.GetPointX(1), plot.GetPointX(42)]
    assert ends == pytest.approx([-0.105, 11.641025, -0.1, 0.105])


def test_minuits_table_is_printed_for_the_value_it_is_told(capsys):
    minuit = quiet()
    minuit.Migrad()
    minuit.mnprin(3, 12.5)
    assert capsys.readouterr().out.startswith(" FCN=12.5 FROM MIGRAD")


def test_the_function_is_called_as_root_calls_it_and_may_return_its_value():
    from xrdroot.cppstd.cells import Cell

    minuit, into = ROOT.TMinuit(2), Cell(0.0, "double")
    assert (minuit.Eval(2, None, into, [0, 0], 4), into.value) == (0, 0)
    minuit.SetPrintLevel()
    minuit.SetFCN(lambda npar, gin, f, par, flag: npar + par[0] + flag)
    minuit.Eval(2, None, into, [0.5, 0], 4)
    assert into.value == 6.5
    nothing = quiet(None)
    assert nothing.Command("CALL FCN 1") == 0
    assert nothing.fAmin == 0


def test_what_minuit_is_asked_to_remember_it_gives_back():
    minuit = ROOT.TMinuit(2)
    assert minuit.GetMaxIterations() == 500
    minuit.SetMaxIterations(70)
    minuit.SetObjectFit(minuit)
    assert (minuit.GetMaxIterations(), minuit.GetObjectFit()) == (70, minuit)


# -- TVirtualFitter and TFitter ----------------------------------------------------------


def driven():
    fitter = ROOT.TVirtualFitter.Fitter(None, 10)
    fitter.SetFCN(bowl)
    assert fitter.ExecuteCommand("SET PRINT", [-1.0], 1) == 0
    assert fitter.SetParameter(0, "a", 0, 0.1, 0, 0) == 0
    fitter.SetParameter(1, "b", 0, 0.1, -5, 5)
    return fitter


def test_the_fitter_driven_by_hand_answers_as_roots_does(capsys):
    fitter = driven()
    assert (fitter.ClassName(), fitter.GetName()) == ("TFitter", "MinuitFitter")
    assert (fitter.GetFCN(), fitter.GetMinuit()) == (bowl, ROOT.gMinuit)
    assert fitter.ExecuteCommand("MIGRAD") == 0
    least, _, up, free, total = into = refs(5)
    assert fitter.GetStats(*into) == 3
    assert least[0] == pytest.approx(1.25014e-07, rel=1e-4)
    assert (up[0], free[0], total[0]) == (1, 2, 2)
    assert capsys.readouterr().out == ""


def test_the_fitter_driven_by_hand_gives_its_parameters_and_their_matrix(capsys):
    fitter = driven()
    fitter.ExecuteCommand("MIGRAD")
    assert fitter.GetParameter(1) == pytest.approx(-0.99975, abs=1e-6)
    assert fitter.GetParError(1) == pytest.approx(0.704651, abs=1e-6)
    name, numbers = ROOT.TString(), refs(4)
    assert fitter.GetParameter(1, name, *numbers) == 2
    assert (str(name), numbers[2:, 0].tolist()) == ("b", [-5, 5])
    assert fitter.GetCovarianceMatrix()[[0, 3]] == pytest.approx([1, 0.499995], abs=1e-6)
    assert fitter.GetCovarianceMatrixElement(1, 1) == pytest.approx(0.499995, abs=1e-6)
    assert fitter.GetCovarianceMatrixElement(5, 5) == 0
    assert "Illegal arguments i=5, j=5" in capsys.readouterr().err


def test_the_fitters_parameters_are_fixed_named_and_forgotten(capsys):
    fitter = driven()
    fitter.FixParameter(0)
    assert (fitter.IsFixed(0), fitter.IsFixed(1)) == (True, False)
    assert (fitter.GetNumberFreeParameters(), fitter.GetNumberTotalParameters()) == (1, 2)
    fitter.ReleaseParameter(0)
    fitter.ExecuteCommand("MIGRAD")
    fitter.ExecuteCommand("MINOS")
    errors = refs(4)
    assert fitter.GetErrors(0, *errors) == 0
    assert errors[:, 0] == pytest.approx([1, -1, 1, 0], abs=1e-4)
    capsys.readouterr()
    fitter.PrintResults(1, 0.5)
    assert capsys.readouterr().out.startswith(" FCN=0.5 FROM MINOS     STATUS=SUCCESSFUL")
    assert (fitter.GetParName(1), fitter.GetParName(7)) == ("b", "")
    fitter.Clear()
    assert (fitter.GetNumberTotalParameters(), fitter.GetParName(0)) == (0, ")UNDEFINED")


def test_a_fitter_is_kept_while_it_has_room_and_is_the_default_one():
    first = ROOT.TVirtualFitter.Fitter(None, 10)
    assert ROOT.TVirtualFitter.GetFitter() is first
    histogram = ROOT.TH1D("of_a_fitter", "", 10, 0, 1)
    assert ROOT.TVirtualFitter.Fitter(histogram, 5) is first
    assert first.GetObjectFit() is histogram
    assert ROOT.TVirtualFitter.Fitter(None, 40) is not first
    ROOT.TVirtualFitter.SetDefaultFitter("Minuit2")
    assert ROOT.TVirtualFitter.GetFitter() is None
    ROOT.TVirtualFitter.SetFitter(first)
    ROOT.TVirtualFitter.SetDefaultFitter("Minuit2")  # as it already was: nothing is dropped
    assert ROOT.TVirtualFitter.GetFitter() is first
    assert ROOT.TVirtualFitter.Fitter(None, 40) is None  # which is made by fits alone


def test_a_fits_fitter_speaks_of_the_fit():
    histogram = ROOT.TH1D("bell", "", 20, -3, 3)
    for at in range(1, 21):
        histogram.SetBinContent(at, 100 * np.exp(-0.5 * histogram.GetBinCenter(at) ** 2))
    histogram.Fit("gaus", "QN0")
    fitter = ROOT.TVirtualFitter.GetFitter()
    assert (fitter.ClassName(), fitter.GetName()) == ("TBackCompFitter", "LastFitter")
    assert fitter.GetObjectFit() is histogram
    assert fitter.GetUserFunc().GetName() == "gaus"
    least, _, up, free, total = into = refs(5)
    assert fitter.GetStats(*into) == 0
    assert least[0] == pytest.approx(0, abs=1e-3)
    assert (up[0], free[0], total[0]) == (1, 3, 3)
    assert (fitter.GetParName(2), fitter.IsFixed(0)) == ("Sigma", False)
    with pytest.raises(UnsupportedFeatureError, match="give it to gMinuit"):
        fitter.ExecuteCommand("MINOS")


def test_the_fitters_limits_are_those_of_every_fit():
    ROOT.TVirtualFitter.SetMaxIterations(77)
    ROOT.TVirtualFitter.SetPrecision(0.5)
    assert (ROOT.TVirtualFitter.GetMaxIterations(), ROOT.TVirtualFitter.GetPrecision()) == (77, 0.5)
    assert (defaults.default("MaxFunctionCalls"), defaults.default("Tolerance")) == (77, 0.5)


# -- TMinuitMinimizer ----------------------------------------------------------------------


def cost(values):
    return (values[0] - 3) ** 2 + 2 * (values[1] + 1) ** 2


def minimiser(algorithm="", fcn=cost):
    made = ROOT.Math.Factory.CreateMinimizer("Minuit", algorithm)
    made.SetFunction(fcn)
    made.SetVariable(0, "a", 0, 0.1)
    made.SetLimitedVariable(1, "b", 0, 0.1, -5, 5)
    return made


def test_the_factorys_minuit_is_the_older_one_and_finds_the_minimum():
    made = minimiser()
    assert isinstance(made, ROOT.TMinuitMinimizer)
    assert made.Minimize()
    assert made.GetMinuit() == ROOT.gMinuit
    assert made.X() == pytest.approx([3, -1], abs=1e-3)
    assert made.Errors() == pytest.approx([1, 0.5**0.5], abs=1e-2)
    assert made.MinValue() == pytest.approx(0, abs=1e-5)
    assert (made.Edm() < 1e-4, made.NCalls() > 10, made.Status()) == (True, True, 0)
    assert (made.CovMatrixStatus(), made.NFree()) == (3, 2)
    assert made.CovMatrix(1, 1) == pytest.approx(0.5, abs=1e-2)


def test_a_minimiser_that_has_not_minimised_has_found_nothing(capsys):
    made = minimiser()
    assert (made.X().size, made.Errors().size, made.MinValue(), made.Edm()) == (0, 0, 0, -1)
    assert (made.NCalls(), made.CovMatrixStatus(), made.CovMatrix(0, 0)) == (0, 0, 0)
    made.PrintResults()
    assert capsys.readouterr().out == ""


def test_a_minimisation_goes_on_from_the_last_unless_something_changed(capsys):
    made = minimiser()
    made.Minimize()
    begun = made.NCalls()
    made.Minimize()
    assert made.NCalls() > begun  # the same Minuit, its calls counted on
    made.SetVariable(0, "a", 0, 0.1)
    made.Minimize()
    assert made.NCalls() == begun
    made.PrintResults()
    assert capsys.readouterr().out.startswith(" FCN=")


def test_a_variable_is_limited_on_one_side_or_fixed():
    made = minimiser("Simplex")
    made.SetUpperLimitedVariable(0, "a", 0, 0.1, 2)
    made.SetFixedVariable(1, "b", 0.5)
    assert made.Minimize()
    assert made.X() == pytest.approx([2, 0.5], abs=1e-2)
    assert (made.NFree(), made.GetMinosError(1)) == (1, True)
    made.SetLowerLimitedVariable(0, "a", 5, 0.1, 4)
    made.SetVariable(1, "b", 0.5, 0.1)
    assert made.Minimize()
    assert made.X()[0] == pytest.approx(4, abs=1e-2)
    assert made.NFree() == 2


def test_an_initial_range_is_no_limit_while_the_limits_that_are_set_are_kept():
    """ROOT's ``Minimizer::SetVariableInitialRange`` answers ``false`` for every variable and
    changes nothing, and Minuit2 is no override of it - so a range asked for leaves the fit
    where it was, while ``SetVariableLimits``, another method of the same object, is kept."""
    asked = ROOT.Math.Factory.CreateMinimizer("Minuit2")
    asked.SetFunction(cost)
    asked.SetVariable(0, "a", 0, 0.1)
    asked.SetLimitedVariable(1, "b", 0, 0.1, -5, 5)
    before = [list(variable) for variable in asked._variables.values()]
    assert asked.SetVariableInitialRange(0, 5.0, 10.0) is False
    assert [list(variable) for variable in asked._variables.values()] == before
    assert asked.Minimize()
    assert asked.X()[0] == pytest.approx(3, abs=1e-3)
    assert asked.SetVariableLimits(0, 5.0, 10.0) is True
    assert asked._variables[0][3] == (5.0, 10.0)
    assert asked.Minimize()
    assert asked.X()[0] == pytest.approx(5, abs=1e-2)


def test_the_settings_of_the_older_minuit_are_kept_and_followed():
    made = minimiser()
    made.SetErrorDef(4)
    made.SetPrecision(1e-14)
    made.SetValidError(True)
    assert (made.ErrorDef(), made.Precision(), made.IsValidError()) == (4, 1e-14, True)
    assert made.Minimize()
    assert made.Errors()[0] == pytest.approx(2, abs=1e-2)
    low, high = np.zeros(1), np.zeros(1)
    assert made.GetMinosError(0, low, high)
    assert (low[0], high[0]) == (pytest.approx(-2, abs=1e-2), pytest.approx(2, abs=1e-2))
    assert made.Hesse()
    assert made.Errors()[0] == pytest.approx(2, abs=1e-2)


def test_a_functions_own_gradient_is_the_one_minuit_follows():
    class Sloped:
        asked = 0

        def __call__(self, values):
            return cost(values)

        def HasGradient(self):
            return True

        def Derivative(self, values, at):
            Sloped.asked += 1
            return 2 * (values[0] - 3) if at == 0 else 4 * (values[1] + 1)

    made = minimiser("Migrad", Sloped())
    assert made.Minimize()
    assert Sloped.asked > 2
    assert made.X() == pytest.approx([3, -1], abs=1e-3)


def test_a_minimisers_contour_fills_the_arrays_it_is_given(capsys, monkeypatch):
    made = minimiser()
    made.Minimize()
    xs, ys, count = np.zeros(8), np.zeros(8), np.array([8])
    assert made.Contour(0, 1, count, xs, ys)
    assert [cost(p) - made.MinValue() for p in zip(xs, ys, strict=True)] == pytest.approx(
        [1] * 8, abs=0.02
    )
    assert not made.Contour(0, 1, 3, xs, ys)
    assert not made.Contour(0, 0, 8, xs, ys)
    monkeypatch.setattr(made._driver, "contour", lambda *asked: [[0.0, 1.0]] * 5)
    assert made.Contour(0, 1, count, xs, ys)
    assert count[0] == 5
    told = capsys.readouterr().err
    for line in ("with so few points", "Cannot find more than 4", "Returning only 5 points"):
        assert line in told


def test_a_minimisers_scan_fills_the_arrays_it_is_given():
    made, xs, ys, steps = minimiser(), np.zeros(8), np.zeros(8), np.array([4])
    made.Minimize()
    assert made.Scan(0, steps, xs, ys, 0, 3)
    assert xs[:4] == pytest.approx([0, 1, 2, 3])
    assert steps[0] >= 4
    assert not made.Scan(0, 0, xs, ys)


def test_a_minimiser_with_nothing_to_minimise_says_what_comes_first(capsys):
    made, room = ROOT.TMinuitMinimizer("Migrad"), np.zeros(8)
    assert not made.Minimize()
    assert not made.Hesse()
    assert not made.GetMinosError(0)
    assert not made.Contour(0, 1, 8, room, room)
    assert not made.Scan(0, 8, room, room)
    assert capsys.readouterr().err.count("Need to call first SetFunction and SetVariable") == 5


# -- option U, the caller's own function ----------------------------------------------


@pytest.fixture
def rising():
    """Ten points of a line that is not quite one, for a function of the caller's to find."""
    h = ROOT.TH1D("rising", "", 10, 0, 10)
    for i in range(1, 11):
        h.SetBinContent(i, 10 + 3 * i + i % 3)
    return h


def sum_of_squares(npar, gin, f, par, flag):
    """It finds its points and its model through the fitter, as ROOT's macros do."""
    fitter = ROOT.TVirtualFitter.GetFitter()
    h, line = fitter.GetObjectFit(), fitter.GetUserFunc()
    assert (npar.value, line.GetName(), flag) == (2, "line", 4)
    total = 0.0
    for i in range(1, 11):
        x = np.array([h.GetBinCenter(i)])
        line.InitArgs(x, par)  # which ROOT's macros call first
        total += ((line.EvalPar(x, par) - h.GetBinContent(i)) / (1 + 0.1 * i)) ** 2
    f.value = total


def by_the_callers(h, option):
    line = ROOT.TF1("line", "[0]+[1]*x", 0, 10)
    line.SetParameters(8, 2)
    return line, h.Fit(line, option)


def test_option_u_minimises_the_function_the_fitter_was_given(rising, capsys):
    """ROOT 6.40.04's calls, errors and degrees of freedom, with either Minuit."""
    ROOT.TVirtualFitter.Fitter(rising, 10).SetFCN(sum_of_squares)
    for kind, errors in (
        ("Minuit2", (0.8007892035, 0.1666788749)),
        ("Minuit", (0.8007890209, 0.1666788335)),
    ):
        ROOT.Math.MinimizerOptions.SetDefaultMinimizer(kind)
        line, found = by_the_callers(rising, "UESQ")
        assert (found.Chi2(), found.Ndf(), line.GetNDF()) == (-1, 0, 8)
        assert found.MinFcnValue() == pytest.approx(2.64768, rel=1e-5)
        assert list(found.Errors()) == pytest.approx(errors, rel=1e-6)
        # the next fit's fitter is this one's, which still has the function
        assert ROOT.TVirtualFitter.GetFitter().ClassName() == "TBackCompFitter"
        assert ROOT.TVirtualFitter.GetFitter().GetFCN() is sum_of_squares


def test_option_u_is_an_ordinary_fit_where_no_function_was_given(rising):
    _, before = by_the_callers(rising, "USQ0")  # and no fitter either
    _, after = by_the_callers(rising, "USQ0")  # only the last fit's
    _, plain = by_the_callers(rising, "SQ0")
    assert before.Chi2() == after.Chi2() == plain.Chi2() > 0
    assert ROOT.TVirtualFitter.GetFitter().GetFCN() is None


def test_a_function_that_returns_its_value_may_be_fitted_with_too(rising):
    ROOT.TVirtualFitter.Fitter(rising).SetFCN(lambda n, g, f, p, i: (p[0] - 3) ** 2 + p[1] ** 2)
    _, found = by_the_callers(rising, "USQ0")
    assert list(found.Parameters()) == pytest.approx([3, 0], abs=1e-6)


def test_the_point_of_evalpar_may_be_the_address_of_one_number():
    from xrdroot.cppstd.cells import Cell

    line = ROOT.TF1("line", "[0]+[1]*x", 0, 10)
    assert line.EvalPar(Cell(2.0, "double"), np.array([1.0, 3.0])) == 7.0
    assert line.GetNDF() == 0  # no points fitted, so no degrees of freedom
