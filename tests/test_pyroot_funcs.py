"""``TF1``, ``TF2``, ``TF3``, ``TFormula`` and what a fit hands back."""

from __future__ import annotations

import array
import ctypes
import math

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pyroot.core import funcs


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_a_formula_function_is_put_in_groots_list_replacing_its_name():
    first = ROOT.TF1("f", "[0]*x + [1]", 0, 10)
    second = ROOT.TF1("f", "x*x", 0, 10)
    expect(
        (bool(ROOT.gROOT.GetFunction("f") is second), True),
        (ROOT.gROOT.GetListOfFunctions().GetSize(), 1),
        (first.GetName(), "f"),
        (ROOT.TF1().GetNpar(), 0),
        (ROOT.TF1("g").GetXmax(), 1),
    )
    copy = ROOT.TF1(second)
    expect(
        (bool(copy is not second), True),
        (copy.Eval(3), 9),
        (bool(ROOT.gROOT.GetFunction("f") is copy), True),
    )


def test_parameters_are_set_named_limited_and_fixed():
    f = ROOT.TF1("f", "[0] + [1]*x + [2]*x*x", 0, 1)
    f.SetParameters(1, 2, 3)
    expect(
        (list(f.GetParameters()), [1, 2, 3]),
        (f.GetParameter(1), 2),
    )
    f.SetParameters(np.array([4.0, 5.0]))
    f.SetParameter(2, 6)
    held = np.zeros(3)
    expect(
        (list(f.GetParameters(held)), [4, 5, 6]),
        (list(held), [4, 5, 6]),
    )
    f.SetParNames("a", "b", "c")
    f.SetParName(0, "offset")
    expect(
        (f.GetParName(0), "offset"),
        (f.GetParNumber("b"), 1),
        (f.GetParNumber("zz"), -1),
        (f.GetParameter("b"), 5),
    )
    f.SetParameter("c", 7.0)
    assert f.GetParameter(2) == 7
    f.SetParError(0, 0.5)
    f.SetParErrors([0.1, 0.2, 0.3])
    expect(
        (f.GetParError(1), 0.2),
        (list(f.GetParErrors()), [0.1, 0.2, 0.3]),
    )
    f.SetParLimits(1, 0, 10)
    low, high = ctypes.c_double(0), ctypes.c_double(0)
    expect(
        (f.GetParLimits(1, low, high), (0, 10)),
        ((low.value, high.value), (0, 10)),
    )
    f.FixParameter(2, 1.5)
    expect(
        (bool(f.IsFixed(2)), True),
        (f.GetParameter(2), 1.5),
        (f.GetNumberFreeParameters(), 2),
    )
    f.ReleaseParameter(2)
    assert not f.IsFixed(2)


def test_a_function_is_evaluated_integrated_and_searched_as_roots_is():
    f = ROOT.TF1("f", "x*x", 0, 2)
    expect(
        (f.Eval(3), 9),
        (f(2), 4),
        (list(f.Eval(np.array([1.0, 2.0]))), [1, 4]),
        (f.EvalPar(array.array("d", [3.0])), 9),
        (f.EvalPar([2.0], [0.0]), 4),
        (f.Integral(0, 1), pytest.approx(1 / 3)),
        (f.Derivative(1.0), pytest.approx(2)),
        (f.GetMaximum(), pytest.approx(4)),
        (f.GetMinimum(), pytest.approx(0, abs=1e-8)),
        (f.GetMaximumX(), pytest.approx(2)),
        (f.GetMinimumX(), pytest.approx(0, abs=1e-4)),
        (f.GetX(1.0), pytest.approx(1.0, rel=1e-6)),
        (f.Mean(0, 2), pytest.approx(1.5)),
        (f.Variance(0, 2), pytest.approx(0.15)),
        (f.Moment(2, 0, 2), pytest.approx(2.4)),
        (f.CentralMoment(1, 0, 2), pytest.approx(0)),
    )
    zero = ROOT.TF1("z", "0*x", 0, 1)
    expect(
        (zero.Moment(1, 0, 1), 0),
        (zero.CentralMoment(2, 0, 1), 0),
    )
    g = ROOT.TF1("g", "[0]*x", 0, 1)
    assert g.Derivative(0.5, [3.0]) == pytest.approx(3)


def test_the_range_the_grid_and_the_fit_record():
    f = ROOT.TF1("f", "x", -1, 1)
    f.SetRange(0, 5)
    lo, hi = ctypes.c_double(0), ctypes.c_double(0)
    expect(
        (f.GetRange(lo, hi), (0, 5)),
        ((lo.value, hi.value), (0, 5)),
        ((f.GetXmin(), f.GetXmax()), (0, 5)),
    )
    f.SetNpx(500)
    expect(
        (f.GetNpx(), 500),
        (f.GetChisquare(), 0),
        (f.GetNDF(), 0),
        (f.GetNumberFitPoints(), 0),
    )
    f.SetChisquare(4.0)
    f.SetNDF(2)
    expect(
        (f.GetChisquare(), 4),
        (f.GetNDF(), 2),
        (f.GetProb(), pytest.approx(math.exp(-2))),
    )
    f.SetNormalized(True)
    f.Update()
    expect(
        (f.EvalPar([2.0]), pytest.approx(2 / 12.5)),
        (f.Eval(2), 2),
        (bool(f.IsValid()), True),
    )


def test_a_python_function_is_called_as_pyroot_calls_it(capsys):
    def line(x, p):
        return p[0] + p[1] * x[0]

    f = ROOT.TF1("line", line, 0, 10, 2)
    f.SetParameters(1, 2)
    expect(
        (f.Eval(3), 7),
        (f(3), 7),
        (f.GetNpar(), 2),
        (f.Integral(0, 1), pytest.approx(2)),
    )
    alone = ROOT.TF1("sq", lambda x: x[0] ** 2, 0, 3)
    expect(
        (alone.Eval(3), 9),
        (alone.GetNpar(), 0),
    )

    class Shape:
        def __call__(self, x, p):
            return 2 * x[0]

    assert ROOT.TF1("c", Shape(), 0, 1, 0).Eval(0.5) == 1
    f.Print("V")
    out = capsys.readouterr().out.splitlines()
    expect(
        (out[0], "Compiled based function: line  based on a functor object.  Ndim = 1, Npar = 2"),
        (out[1], "List of  Parameters: "),
        (bool(out[2].strip().startswith("p0 =")), True),
    )


def test_formulas_print_as_roots_do(capsys):
    ROOT.TF1("g", "gaus", -1, 1).Print("V")
    lines = capsys.readouterr().out.splitlines()
    expect(
        (
            lines[:4],
            [
                "Formula based function:     g ",
                "                    g : gaus Ndim= 1, Npar= 3, Number= 100 ",
                " Formula expression: ",
                "\t[Constant]*exp(-0.5*((x-[Mean])/[Sigma])*((x-[Mean])/[Sigma])) ",
            ],
        ),
        (bool(lines[5].startswith("Par   0             Constant =  ")), True),
    )


def test_a_tformula_stands_alone():
    formula = ROOT.TFormula("form", "x+[0]")
    formula.SetParameter(0, 2)
    expect(
        (formula.Eval(1), 3),
        (formula.GetNdim(), 1),
        (bool(formula.GetFormula() is formula), True),
    )
    formula.SetName("renamed")
    formula.SetTitle("t")
    assert (formula.GetName(), formula.GetTitle()) == ("renamed", "t")
    formula.SetBit(4)
    expect(
        (bool(formula.TestBit(4)), True),
        (ROOT.TFormula().Eval(1), 0),
        (formula.GetExpFormula(), "x+[p0]"),
    )


def test_copies_are_not_listed_and_draw_copies_draw(monkeypatch):
    f = ROOT.TF1("f", "x", 0, 1)
    copy = f.Clone("g")
    expect(
        (copy.GetName(), "g"),
        (bool(ROOT.gROOT.GetFunction("g") is None), True),
        (f.Clone().GetName(), "f"),
    )
    other = ROOT.TF1("h", "2*x", 0, 1)
    f.Copy(other)
    expect(
        (other.Eval(1), 1),
        (f.DrawCopy("same").Eval(1), 1),
    )
    shown = f.GetHistogram()
    expect(
        (shown.GetNbinsX(), 100),
        (shown.GetBinContent(1), pytest.approx(0.005)),
    )
    f.SetLineColor(ROOT.kBlue)
    assert f._xrd._f1["TAttLine"]["fLineColor"] == ROOT.kBlue


def test_functions_of_two_and_three_variables():
    f2 = ROOT.TF2("f2", "x*y", 0, 1, 0, 2)
    expect(
        (f2.Eval(0.5, 2), 1),
        (f2(np.array([0.5, 2.0])), 1),
        (f2.GetNdim(), 2),
        (f2.Integral(0, 1, 0, 2), pytest.approx(1.0)),
        ((f2.GetYmin(), f2.GetYmax()), (0, 2)),
    )
    f2.SetRange(0, 0, 1, 1)
    assert f2.GetRange() == (0, 0, 1, 1)
    f2.SetNpx(4)
    f2.SetNpy(4)
    assert f2.GetNpy() == 4
    x, y = ctypes.c_double(0), ctypes.c_double(0)
    px, py = f2.GetRandom2(x, y, ROOT.TRandom3(1))
    expect(
        (bool(0 <= px <= 1), True),
        (bool(0 <= py <= 1), True),
        (x.value, px),
    )
    f3 = ROOT.TF3("f3", "x+y+z", 0, 1, 0, 1, 0, 1)
    f3.SetNpz(5)
    expect(
        (f3.Eval(1, 1, 1), 3),
        (f3.Integral(0, 1, 0, 1, 0, 1), pytest.approx(1.5)),
        (f3.GetNpz(), 5),
    )


def test_random_numbers_from_a_function_are_groots():
    f = ROOT.TF1("f", "x", 0, 1)
    ROOT.gRandom.SetSeed(3)
    first = f.GetRandom()
    ROOT.gRandom.SetSeed(3)
    expect(
        (f.GetRandom(), first),
        (bool(0 <= first <= 1), True),
        (bool(0.5 <= f.GetRandom(0.5, 1.0) <= 1), True),
        (bool(0 <= f.GetRandom(ROOT.TRandom3(1)) <= 1), True),
    )


def test_standard_functions_are_made_when_first_asked():
    expect(
        (bool(funcs.standard_function("nothing") is None), True),
        (ROOT.gROOT.GetFunction("expo").GetNpar(), 2),
        (funcs._arguments(print), 2),
        (funcs._arguments(lambda *a: 0), 2),
    )


def test_a_formula_is_written_as_a_tformula_and_a_function_using_it_as_root_expands_it(tmp_path):
    # hist002_TH1_fillrandom_userfunc: ROOT 6.40's file holds a TFormula and this TF1's text.
    form1 = ROOT.TFormula("form1", "abs(sin(x)/x)")
    sqroot = ROOT.TF1("sqroot", "x*gaus(0) + [3]*form1", 0.0, 10.0)
    assert form1.ClassName() == "TFormula"
    path = str(tmp_path / "formula.root")
    out = ROOT.TFile.Open(path, "RECREATE")
    out.WriteObject(form1, form1.GetName())
    out.WriteObject(sqroot, sqroot.GetName())
    out.Close()
    with xrdroot.open_root(path) as back:
        assert back.key("form1").classname == "TFormula"
        assert back["form1"].formula == "abs(sin(x)/x)"
        assert back["sqroot"].formula == (
            "x*[p0]*exp(-0.5*((x-[p1])/[p2])*((x-[p1])/[p2]))+[p3]*(abs(sin(x)/x))"
        )


def test_a_tstring_formula_is_a_formula_not_a_callable() -> None:
    """``TF1("g", TString::Format(...), 0, 9)``: the string's text, as ROOT reads it."""
    formula = ROOT.TString.Format("0.2*ROOT::Math::chisquared_pdf(2*x,%d,0)", 1)
    g = ROOT.TF1("g_tstring", formula, 0, 9)
    assert g.Eval(1.0) == pytest.approx(0.2 * math.exp(-1.0) / math.sqrt(2 * math.pi * 2.0))


def test_a_tf2s_contour_levels_are_kept_and_drawn(monkeypatch: pytest.MonkeyPatch) -> None:
    from xrdroot.plot import drawers
    from xrdroot.plot.request import Request

    f2 = ROOT.TF2("f2c", "x*y", -1, 1, -1, 1)
    assert f2.GetContour() == 0 and f2.GetContourLevel(0) == 0.0
    f2.SetContour(3)
    assert f2.GetContour() == 3 and f2.GetContourLevel(1) == -9999.0
    assert drawers._function_levels(f2._xrd.members) == ()
    assert drawers._counted(Request(None, {}), f2._xrd.members).levels == 3
    assert drawers._counted(Request(None, {}), {}).levels == 20
    f2.SetContour(2, [0.1, 0.5])
    f2.SetContourLevel(1, 0.7)
    f2.SetContourLevel(5, 1.0)  # no such level: nothing changes
    seen = [0.0, 0.0]
    assert f2.GetContour(seen) == 2 and seen == [0.1, 0.7]
    assert drawers._function_levels(f2._xrd.members) == (0.1, 0.7)
    assert drawers._function_levels({}) == ()
    ROOT.TF2("other", "x", -1, 1, -1, 1).SetContourLevel(0, 1.0)


def test_a_function_negative_somewhere_is_sampled_by_its_absolute_value(capsys):
    f2 = ROOT.TF2("dip", "x*y", -1, 1, 0, 1)
    f2.SetNpx(2)
    f2.SetNpy(1)
    first = f2.GetRandom2(None, None, ROOT.TRandom3(5))
    again = f2.GetRandom2(None, None, ROOT.TRandom3(5))
    assert first == again  # the table made once, for the function as it is
    warned = capsys.readouterr().err
    assert warned.count("function:dip has 1 negative values: abs assumed") == 1
    f2.SetParameters()  # nothing changes: the same table
    assert f2.GetRandom2(None, None, ROOT.TRandom3(5)) == first


def test_a_python_function_is_called_with_every_point_at_once_when_it_can_be() -> None:
    """A function of plain arithmetic sees one array of points - the same values to the bit
    as a point at a time; one that tests a point, gives one number for them all, or
    overflows, is called a point at a time, as is a single point."""
    calls: list[int] = []

    def peaks(x, p):
        calls.append(np.ndim(x[0]))
        return p[0] * ROOT.TMath.Gaus(x[0], p[1], p[2]) * ROOT.TMath.Gaus(x[1], p[3], p[4]) + 0.1

    f2 = ROOT.TF2("f2", peaks, 0, 10, 0, 10, 5)
    f2.SetParameters(2.0, 4.0, 1.5, 6.0, 2.5)
    xs, ys = np.linspace(0, 10, 7), np.linspace(0, 10, 7)
    at_once = f2._xrd(xs, ys)
    assert calls == [1]
    assert at_once.tolist() == [f2.Eval(x, y) for x, y in zip(xs, ys, strict=True)]
    assert calls[1:] == [0] * 7

    def tested(x, p):
        return p[0] if x[0] > 5 else 0.0

    def flat(x, p):
        return p[0]

    def huge(x, p):
        return 1e308 * (x[0] + 1) * 1e10

    for code, expected in ((tested, [0.0, 0.0, 2.0]), (flat, [2.0] * 3)):
        f1 = ROOT.TF1("f1", code, 0, 10, 1)
        f1.SetParameter(0, 2.0)
        assert f1._xrd(np.array([1.0, 2.0, 7.0])).tolist() == expected
    f1 = ROOT.TF1("f1", huge, 0, 10, 1)
    with pytest.warns(RuntimeWarning, match="overflow"):  # a point at a time, as NumPy warns
        assert f1._xrd(np.array([1.0, 2.0, 7.0])).tolist() == [math.inf] * 3


def test_a_python_function_dividing_by_zero_at_a_point_says_so_as_it_did() -> None:
    """NumPy's warning and an infinity, from the point at a time the division sends it to."""
    f1 = ROOT.TF1("f1", lambda x, p: p[0] / x[0], 0, 10, 1)
    f1.SetParameter(0, 2.0)
    assert f1._xrd(np.array([1.0, 4.0])).tolist() == [2.0, 0.5]
    with pytest.warns(RuntimeWarning, match="divide by zero"):
        assert f1._xrd(np.array([1.0, 0.0])).tolist() == [2.0, math.inf]


def test_get_random_tabulates_the_function_once_until_its_parameters_change():
    """ROOT keeps ``fIntegral`` until ``TF1::Update``: thousands of ``GetRandom`` calls
    (fitFraction) integrate the function once, and a new parameter makes a new table."""
    f = ROOT.TF1("tab", "[0]*x+1", 0, 1)
    f.SetParameter(0, 1.0)
    ROOT.gRandom.SetSeed(5)
    f.GetRandom()
    table = f._xrd._cdf[1]
    f.GetRandom()
    same = f._xrd._cdf[1] is table
    f.SetParameter(0, 3.0)
    f.GetRandom()
    expect((same, True), (bool(f._xrd._cdf[1] is table), False))


def test_a_tf2s_histogram_is_its_values_at_the_bin_centres_kept_with_its_axes():
    """GammaFun, surfaces: ``TF2::GetHistogram`` is a ``TH2F`` "Func" of Npx by Npy bins."""
    f2 = ROOT.TF2("plane", "x + 10*y", 0, 2, 0, 1)
    f2.SetNpx(4)
    f2.SetNpy(2)
    f2.SetMaximum(30)
    shown = f2.GetHistogram()
    shown.GetXaxis().SetTitle("x")
    assert shown.ClassName() == "TH2F" and shown.GetName() == "Func"
    assert (shown.GetNbinsX(), shown.GetNbinsY(), shown.GetEntries()) == (4, 2, 1)
    assert shown.GetBinContent(1, 1) == pytest.approx(0.25 + 2.5)
    assert shown.GetBinContent(4, 2) == pytest.approx(1.75 + 7.5)
    assert shown.GetMaximum() == 30
    f2.SetParameters()  # nothing to set: the same histogram, filled again
    assert f2.GetXaxis().GetTitle() == "x" and f2.GetHistogram() is shown
    f2.SetNpx(5)
    assert f2.GetHistogram().GetNbinsX() == 5 and f2.GetXaxis().GetTitle() == ""


def test_a_function_said_to_be_vectorised_says_so_and_an_axis_keeps_labels_changed_by_value():
    f = ROOT.TF1("vec", "[0]*x", 0, 1)
    assert not f.IsVectorized()
    f.SetVectorized(True)
    assert f.IsVectorized()
    axis = ROOT.TAxis(4, 0.0, 1.0)
    axis.ChangeLabelByValue(0.5, -1, -1, -1, ROOT.kRed, -1, "half")
    # Among the changes by number, as number 0 with the value after, which the drawing reads.
    assert axis._row["_changed_labels"] == [(0, -1, -1, -1, ROOT.kRed, -1, "half", 0.5)]


def test_a_tf1_of_an_object_and_a_member_calls_the_member_on_the_object():
    """exampleFunctor: ``TF1("f3", intg, &MyIntegFunc::Integral, xmin, xmax, 0)``."""

    class Scaled:
        def __init__(self, factor):
            self.factor = factor

        def Value(self, x, p):
            return self.factor * x[0]

    f = ROOT.TF1("member", Scaled(3.0), Scaled.Value, 0, 2, 0)
    assert f.Eval(1.5) == 4.5 and (f.GetXmin(), f.GetXmax(), f.GetNpar()) == (0, 2, 0)


def test_points_the_functions_code_rejects_are_left_out_of_the_fit_and_its_ndf():
    """fitExclude: ``TF1::RejectPoint()`` in the code, point by point, drops the point."""
    h = ROOT.TH1F("excl", "", 10, 0, 10)
    for i in range(1, 11):
        h.SetBinContent(i, 5.0 if 4 <= i <= 6 else 2.0)
        h.SetBinError(i, 1.0)

    def flat(x, p):
        if 3.0 < x[0] < 6.0:
            ROOT.TF1.RejectPoint()
            return 0.0
        return p[0]

    f = ROOT.TF1("flat", flat, 0, 10, 1)
    f.SetParameter(0, 1.0)
    result = h.Fit(f, "QS0")
    assert result.Parameter(0) == pytest.approx(2.0) and result.Ndf() == 6
    assert ROOT.TF1.RejectedPoint() is False and f.Eval(4.5) == 0.0 and ROOT.TF1.RejectedPoint()
    ROOT.TF1.RejectPoint(False)


def test_a_tf2_and_a_tf3_save_a_grid_and_interpolate_it_linearly_as_root_does():
    plane = ROOT.TF2("plane", "x+2*y", -10, 10, -10, 10)
    plane.SetNpx(20)
    plane.SetNpy(20)
    assert plane.GetSave([1.0, 1.0]) == 0.0  # nothing saved yet
    plane.Save(-10, 10, -10, 10, 0, 0)
    assert plane.GetSave([0.33, -4.4]) == pytest.approx(0.33 - 8.8, abs=1e-10)
    assert plane.GetSave([-11.0, 0.0]) == 0.0
    plane.Save(0, 0, 0, 0, 0, 0)  # no range given: the middles of the function's bins
    assert plane.GetSave([-9.5, 9.5]) == pytest.approx(9.5, abs=1e-10)
    assert plane.GetSave([-9.9, 0.0]) == 0.0
    cube = ROOT.TF3("cube", "x+y+z", 0, 1, 0, 1, 0, 1)
    cube.SetNpx(4)
    cube.SetNpy(4)
    cube.SetNpz(4)
    cube.Save(0, 1, 0, 1, 0, 1)
    assert cube.GetSave([0.3, 0.6, 0.95]) == pytest.approx(1.85, abs=1e-12)


def test_a_copy_of_a_function_keeps_its_axes_titles():
    square = ROOT.TF1("sq", "x*x", -3, 3)
    square.GetXaxis().SetTitle("xtitle")
    copied = square.DrawCopy()
    assert copied.GetXaxis().GetTitle() == "xtitle" and copied.GetHistogram() is not \
        square.GetHistogram()


def test_one_point_s_value_is_taken_from_a_one_element_array_and_only_from_one():
    """Code written for arrays answers one row with a one-element array.

    ``float()`` accepted that until NumPy 2 made it an error, which is what turned CI red on
    3.11-3.13 while 3.10's NumPy 1.x stayed green; several values for one point is not one
    point's value and is refused rather than truncated to its first.
    """
    assert funcs.scalar(np.array([2.5])) == 2.5
    assert funcs.scalar(2.5) == 2.5
    assert funcs.scalar(np.float64(2.5)) == 2.5
    with pytest.raises(ValueError, match="gave 2 values for one point, not one"):
        funcs.scalar(np.array([1.0, 2.0]))


def test_a_moment_takes_the_parameters_it_is_handed_and_keeps_them():
    f = ROOT.TF1("gaus_moments", "gaus", -10, 10)
    par = [1.0, 1.5, 1.2]
    assert f.Mean(-10, 10, par, 1e-6) == pytest.approx(1.5, abs=1e-4)
    assert f.GetParameter(1) == 1.5
    assert f.Variance(-10, 10, par, 1e-6) == pytest.approx(1.44, abs=1e-4)
    assert f.CentralMoment(2, -10, 10, par, 1e-6) == pytest.approx(1.44, abs=1e-4)
    assert f.Moment(2, -10, 10, par, 1e-6) == pytest.approx(3.69, abs=1e-4)



def test_a_two_dimensional_function_has_roots_moments():
    f2 = ROOT.TF2("moments2", "x*y", 0, 1, 0, 1)
    f2.SetNpx(10)
    f2.SetNpy(10)
    args2 = (0, 1, 0, 1)
    assert f2.Mean2X(*args2, 1e-6) == pytest.approx(2 / 3, abs=1e-4)
    assert f2.Mean2Y(*args2, 1e-6) == pytest.approx(2 / 3, abs=1e-4)
    assert f2.Moment2(2, 0, 1, 0, 0, 1, 1e-6) == pytest.approx(1 / 2, abs=1e-4)
    assert f2.Moment2(0, 0, 1, 2, 0, 1, 1e-6) == pytest.approx(1 / 2, abs=1e-4)
    assert f2.Variance2X(*args2, 1e-6) == pytest.approx(1 / 18, abs=1e-4)
    assert f2.Variance2Y(*args2, 1e-6) == pytest.approx(1 / 18, abs=1e-4)
    assert f2.Covariance2XY(*args2, 1e-6) == pytest.approx(0, abs=1e-4)


def test_a_three_dimensional_function_has_roots_moments():
    f3 = ROOT.TF3("moments3", "x*y*z", 0, 1, 0, 1, 0, 1)
    f3.SetNpx(10)
    f3.SetNpy(10)
    f3.SetNpz(10)
    args3 = (0, 1, 0, 1, 0, 1)
    assert f3.Mean3X(*args3, 1e-6) == pytest.approx(2 / 3, abs=1e-4)
    assert f3.Mean3Y(*args3, 1e-6) == pytest.approx(2 / 3, abs=1e-4)
    assert f3.Mean3Z(*args3, 1e-6) == pytest.approx(2 / 3, abs=1e-4)
    assert f3.Moment3(2, 0, 1, 0, 0, 1, 0, 0, 1, 1e-6) == pytest.approx(1 / 2, abs=1e-4)
    assert f3.Moment3(0, 0, 1, 2, 0, 1, 0, 0, 1, 1e-6) == pytest.approx(1 / 2, abs=1e-4)
    assert f3.Moment3(0, 0, 1, 0, 0, 1, 2, 0, 1, 1e-6) == pytest.approx(1 / 2, abs=1e-4)


def test_a_three_dimensional_function_has_roots_central_moments():
    f3 = ROOT.TF3("central3", "x*y*z", 0, 1, 0, 1, 0, 1)
    f3.SetNpx(10)
    f3.SetNpy(10)
    f3.SetNpz(10)
    args3 = (0, 1, 0, 1, 0, 1)
    assert f3.Variance3X(*args3, 1e-6) == pytest.approx(1 / 18, abs=1e-4)
    assert f3.Variance3Y(*args3, 1e-6) == pytest.approx(1 / 18, abs=1e-4)
    assert f3.Variance3Z(*args3, 1e-6) == pytest.approx(1 / 18, abs=1e-4)
    assert f3.Covariance3XY(*args3, 1e-6) == pytest.approx(0, abs=1e-4)
    assert f3.Covariance3XZ(*args3, 1e-6) == pytest.approx(0, abs=1e-4)
    assert f3.Covariance3YZ(*args3, 1e-6) == pytest.approx(0, abs=1e-4)

def test_a_zero_function_has_no_moments_to_give():
    f2 = ROOT.TF2("zero2", "0*x", 0, 1, 0, 1)
    f3 = ROOT.TF3("zero3", "0*x", 0, 1, 0, 1, 0, 1)
    assert f2.Moment2(1, 0, 1, 0, 0, 1) == 0.0
    assert f2.CentralMoment2(1, 0, 1, 0, 0, 1) == 0.0
    assert f3.Moment3(1, 0, 1, 0, 0, 1, 0, 0, 1) == 0.0
    assert f3.CentralMoment3(1, 0, 1, 0, 0, 1, 0, 0, 1) == 0.0


def test_a_weighted_box_function_reports_its_wrapped_functions_names():
    f2 = ROOT.TF2("weighted2", "x*y", 0, 1, 0, 1)
    weighted = funcs._BoxWeighted(f2, ((0, 1.0, 0.0),))
    assert (weighted.ClassName(), weighted.GetName()) == (f2.ClassName(), f2.GetName())
