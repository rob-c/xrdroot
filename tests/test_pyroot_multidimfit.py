"""``TMultiDimFit`` against ROOT 6.40.04: what it prints, writes, books and answers.

The arithmetic is pyfit's and is tested there; here one fit is made, bettered by Minuit and
printed whole, and what ROOT printed of the same points is the expectation.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cppstd.streams import cout

DATA = Path(__file__).parent / "data" / "multidimfit"
#: What ROOT prints of the fit :func:`made` makes, verbose, from the search to ``Print``.
PRINTED = (DATA / "printed.txt").read_text()
#: ROOT's histograms of it: name, title, cells, the axis, entries and mean.
BOOKED = (DATA / "histograms.txt").read_text()
#: Its method, but for the line with the date.
WRITTEN = (DATA / "LabMDF.cxx").read_text()


def point(i: int) -> tuple[Any, float, float]:
    """Where the point is, the quantity there, and its error squared."""
    x = np.array([i * 7 % 23 / 4.0, i * 5 % 19 / 3.0, i * 11 % 17 / 2.0])
    return x, float(x[0] * x[1] + x[2] * x[2] / (1 + x[0]) - 3), 1.0 + i % 4


@pytest.fixture(autouse=True)
def six_digits() -> Iterator[None]:
    """``Print`` leaves ``cout`` at four digits, as ROOT's does; the next test is spared it."""
    before = cout.precision()
    cout.precision(6)
    yield
    cout.precision(before)


def made(kind: int = ROOT.TMultiDimFit.kLegendre, option: str = "") -> Any:
    """A fit with its points and its limits, and nothing found yet."""
    fit = ROOT.TMultiDimFit(3, kind, option)
    fit.SetMaxPowers([2, 1, 3])
    fit.SetMaxFunctions(40)
    fit.SetMaxStudy(200)
    fit.SetMaxTerms(20)
    fit.SetMinAngle(5)
    fit.SetMaxAngle(0)
    fit.SetMinRelativeError(0.001)
    fit.SetPowerLimit(1.5)
    for i in range(120):
        fit.AddRow(*point(i))
    return fit


@pytest.fixture
def fitted() -> Any:
    """The fit ROOT's output is of: its histograms booked, its terms found, Minuit's say had."""
    fit = made(option="kv")
    fit.MakeHistograms()
    fit.FindParameterization()
    for i in range(200, 230):
        fit.AddTestRow(*point(i))
    fit.AddTestRow([9.0, -1.0, 1.0], 1.0)
    fit.Fit("M")
    return fit


def test_a_whole_fit_prints_as_root_prints_it(
    capsys: pytest.CaptureFixture[str], fitted: Any
) -> None:
    fitted.Print("psrfckm")
    sys.stdout.flush()
    out, err = capsys.readouterr()
    found, expected = out.splitlines(), PRINTED.splitlines()
    # The first function takes what rounding leaves of nothing, and Minuit's distance to the
    # minimum is as small: how small is the machine's fused arithmetic, and darwin's ROOT's.
    noise = {1, next(at for at, line in enumerate(expected) if "EDM=" in line)}
    assert len(found) == len(expected)
    assert [(a, b) for at, (a, b) in enumerate(zip(found, expected, strict=True))
            if a != b and at not in noise] == []  # fmt: skip
    assert "variable 0 (row: 31) too large: 9.000000 > 5.500000" in err
    assert "variable 1 (row: 31) too small: -1.000000 < 0.000000" in err
    assert "<TMultiDimFit::Fit>: test sample is very small" in err


def test_what_minuit_left_is_answered(fitted: Any) -> None:
    assert (fitted.GetTestError(), fitted.GetTestPrecision()) == pytest.approx(
        (540.15395016242394, 0.049306054382508221), rel=1e-9
    )
    assert fitted.MakeChi2() == pytest.approx(162.95934972307006, rel=1e-9)
    assert fitted.GetChi2() == fitted.MakeChi2(fitted.GetCoefficients())
    assert fitted.GetTestSampleSize() == 31
    assert ROOT.TMultiDimFit.Instance() is fitted


def test_the_histograms_are_booked_and_filled_as_roots_are(fitted: Any) -> None:
    booked = list(fitted.GetHistograms())
    assert len(booked) == len(BOOKED.splitlines())
    for histogram, line in zip(booked, BOOKED.splitlines(), strict=True):
        name, title, cells, *numbers = line.split("|")
        axis = histogram.GetXaxis()
        assert (histogram.GetName(), histogram.GetTitle()) == (name, title)
        assert histogram.GetNcells() == int(cells)
        found = [axis.GetXmin(), axis.GetXmax(), histogram.GetEntries(), histogram.GetMean()]
        assert found == pytest.approx([float(one) for one in numbers], rel=1e-5, abs=1e-12)


def test_histograms_are_booked_by_letter_and_once() -> None:
    fit = made()
    fit.MakeHistograms("")
    assert fit.GetHistograms() is None
    fit.SetBinVarX(10)
    fit.SetBinVarY(5)
    for option in ("X", "r1", "xr3"):
        fit.MakeHistograms(option)
    names = [each.GetName() for each in fit.GetHistograms()]
    assert names == ["x_0_orig", "x_1_orig", "x_2_orig", "res_x_0", "res_x_1", "res_x_2",
                     "res_train"]  # fmt: skip
    assert fit.GetHistograms().FindObject("res_x_0").GetNcells() == 12 * 7
    fit.FindParameterization()
    fit.Clear()
    assert len(list(fit.GetHistograms())) == 0


def test_the_code_written_is_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    fitted: Any,
) -> None:  # fmt: skip
    monkeypatch.chdir(tmp_path)
    capsys.readouterr()
    fitted.MakeMethod("Lab")
    fitted.MakeCode()
    sys.stdout.flush()
    assert capsys.readouterr().out == (
        'Writing on file "LabMDF.cxx" ... done\nWriting on file "MDF.C" ... done\n'
    )
    lines = Path("LabMDF.cxx").read_text().splitlines(keepends=True)
    assert lines.pop(3).startswith("// on ")
    version = f"// ROOT version {ROOT.gROOT.GetVersion()}\n"
    assert "".join(lines) == WRITTEN.replace("// ROOT version 6.40.04\n", version)
    alone = Path("MDF.C").read_text()
    assert "static int    gNCoefficients = 8;" in alone and "#include" not in alone
    assert "// The function   double MDF(double *x)\n" in alone


@pytest.mark.parametrize("kind", range(3))
def test_the_function_written_is_the_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: int
) -> None:
    """The file is C++ a macro can load; it has six digits of each number."""
    monkeypatch.chdir(tmp_path)
    fit = made(kind)
    fit.FindParameterization()
    fit.MakeCode("basis.cxx")
    ROOT.gROOT.ProcessLine(".L basis.cxx")
    ROOT.gROOT.ProcessLine("double at[] = {1, 2, 3};")
    assert ROOT.gROOT.ProcessLine("MDF(at);") == pytest.approx(fit.Eval([1, 2, 3]), rel=1e-4)


def test_code_that_cannot_be_written_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    made(option="v").MakeCode(str(tmp_path / "nowhere" / "mdf.C"))
    out, err = capsys.readouterr()
    assert out == "" and "couldn't open output file" in err


def test_a_fit_that_found_nothing_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    fit = ROOT.TMultiDimFit(2)
    fit.Print("psrfckm")
    sys.stdout.flush()
    out = capsys.readouterr().out
    assert " Function codes of candidate functions.\n" in out
    assert " Loop over candidates stopped because some unknown reason\n" in out
    assert " Reduced Chi square over sample:        nan\n" in out
    assert "0x0 matrix is as follows" in out and out.endswith("\n  f(y_0, y_1) = \n")
    assert [fit.GetChi2(), fit.GetRMS(), fit.GetMeanQuantity(), fit.GetError()] == [0] * 4
    assert len(fit.GetPowerIndex()) == len(fit.GetFunctionCodes()) == 0
    assert fit.GetFunctions().GetNrows() == fit.GetCorrelationMatrix().GetNrows() == 0


def test_a_formula_names_its_polynomials(capsys: pytest.CaptureFixture[str]) -> None:
    for kind, spelled in ((ROOT.TMultiDimFit.kMonomials, " * y_2^2"),
                          (ROOT.TMultiDimFit.kChebyshev, " * C_2(y_2)")):  # fmt: skip
        fit = made(kind)
        fit.FindParameterization()
        fit.Print("m")
        sys.stdout.flush()
        assert spelled in capsys.readouterr().out


def test_a_fit_by_no_known_option_only_tests_what_it_has(
    capsys: pytest.CaptureFixture[str],
) -> None:
    fit = made()
    fit.FindParameterization()
    for i in range(500):
        fit.AddTestRow(*point(i % 120))
    before = fit.GetCoefficients().GetMatrixArray().tolist()
    fit.Fit()
    assert fit.GetCoefficients().GetMatrixArray().tolist() == before
    assert fit.GetChi2() == pytest.approx(fit.MakeChi2()) and fit.GetTestError() > 0
    err = capsys.readouterr().err
    assert "invalid option" in err and "very small" not in err


def test_limits_are_kept_and_angles_must_be_angles(capsys: pytest.CaptureFixture[str]) -> None:
    fit = made()
    for angle in (90, -1):
        fit.SetMaxAngle(angle)
    for angle in (91, 0):
        fit.SetMinAngle(angle)
    err = capsys.readouterr().err
    assert err.count("SetMaxAngle>: angle must be") == err.count("SetMinAngle>: angle must be") == 2
    assert (fit.GetMaxAngle(), fit.GetMinAngle(), fit.GetMinRelativeError()) == (0, 5, 0.001)
    assert (fit.GetMaxFunctions(), fit.GetMaxStudy(), fit.GetMaxTerms()) == (40, 200, 20)
    assert fit.GetPowerLimit() == 1.5 and fit.GetMaxPowers().tolist() == [3, 2, 4]
    assert fit.GetPolyType() == fit.kLegendre and fit.IsFolder() and fit.Draw() is None


def test_the_points_are_answered_shifted_once_something_is_found() -> None:
    fit = made()
    quantity = np.array([point(i)[1] for i in range(120)])
    kept = fit.GetQuantity().GetMatrixArray()
    assert len(kept) == 141 and kept[:120].tolist() == quantity.tolist()  # 3, grown by halves
    assert kept[120:].tolist() == [0.0] * 21
    assert fit.GetMaxQuantity() == quantity.max() and fit.GetMinQuantity() == quantity.min()
    assert len(fit.GetVariables().GetMatrixArray()) == 450
    fit.FindParameterization()
    mean = fit.GetMeanQuantity()
    assert mean == pytest.approx(quantity.mean())
    assert fit.GetMaxQuantity() == quantity.max() - mean
    assert fit.GetQuantity().GetMatrixArray()[:120] == pytest.approx(quantity - mean)
    assert abs(fit.GetVariables().GetMatrixArray()).max() == 1


def test_the_variables_are_answered_with_their_extremes_and_means() -> None:
    fit = made()
    fit.FindParameterization()
    assert fit.GetSqError().GetMatrixArray()[:4].tolist() == [1, 2, 3, 4]
    assert list(fit.GetMaxVariables()) == [5.5, 6, 8] and list(fit.GetMinVariables()) == [0] * 3
    means = list(fit.GetMeanVariables())
    assert means == pytest.approx([-0.006061, -0.01574, -0.008333], rel=1e-3)
    assert fit.GetSampleSize() == 120 and fit.GetNVariables() == 3


def test_test_points_are_answered_as_they_came() -> None:
    fit = made()
    fit.AddTestRow([1.0, 2.0, 3.0], 4.0)
    assert fit.GetTestQuantity().GetMatrixArray().tolist() == [4, 0, 0]
    assert fit.GetTestSqError().GetMatrixArray().tolist() == [4, 0, 0]
    assert fit.GetTestVariables().GetMatrixArray()[:4].tolist() == [1, 2, 3, 0]


def test_what_was_found_is_answered() -> None:
    fit = made()
    fit.FindParameterization()
    assert fit.GetNCoefficients() == len(fit.GetPowerIndex()) == 8
    powers = fit.GetPowers().reshape(-1, 3)[fit.GetPowerIndex()]
    assert powers[:3].tolist() == [[1, 1, 1], [1, 1, 2], [1, 1, 3]]
    functions = fit.GetFunctions()
    assert (functions.GetNrows(), functions.GetNcols()) == (8, 120)
    assert functions[0][5] == 1


def test_what_was_missed_is_answered() -> None:
    fit = made()
    fit.FindParameterization()
    assert fit.GetSumSqAvgQuantity() == pytest.approx(fit.GetResidualSumSq() + fit.GetError())
    assert fit.GetRMS() == pytest.approx((fit.GetError() / 120) ** 0.5)
    assert fit.GetPrecision() == pytest.approx((fit.GetError() / fit.GetSumSqQuantity()) ** 0.5)
    for extreme, row in ((fit.GetResidualMax(), fit.GetResidualMaxRow()),
                         (fit.GetResidualMin(), fit.GetResidualMinRow())):  # fmt: skip
        x, quantity, _ = point(row)
        assert quantity - fit.Eval(x) == pytest.approx(extreme)
    assert fit.EvalError([1, 2, 3], [2.0] + [0.0] * 7) == 2
    assert fit.GetCoefficientsRMS().GetNrows() == 8


def test_a_derived_class_or_the_caller_chooses_the_functions() -> None:
    class Flat(ROOT.TMultiDimFit):  # type: ignore[misc, name-defined]
        def Select(self, iv: Any) -> bool:
            return bool(iv[1] == 1)

    for fit, terms in ((Flat(3), 9), (ROOT.TMultiDimFit(3), 2)):
        fit.SetMaxPowers([2, 1, 3])
        fit.SetMaxFunctions(40)
        fit.SetMaxStudy(200)
        fit.SetMaxTerms(9)
        if terms == 2:
            fit.SetPowers([1, 0, 0, 0, 0, 2], terms)
        for i in range(120):
            fit.AddRow(*point(i))
        fit.FindParameterization()
        assert set(fit.GetPowers().reshape(-1, 3)[:, 1]) == {1}
        assert fit.GetMaxFunctions() == len(fit.GetFunctionCodes())
    assert fit.GetMaxTerms() == fit.GetMaxStudy() == fit.GetNCoefficients() == 2


def test_clear_forgets_everything_and_a_fit_of_no_variables_has_no_name() -> None:
    fit = made()
    fit.FindParameterization()
    fit.Clear()
    assert (fit.GetSampleSize(), fit.GetNVariables(), fit.GetNCoefficients()) == (0, 0, 0)
    assert fit.GetMinAngle() == fit.GetMinRelativeError() == fit.GetPowerLimit() == 0
    assert fit.GetName() == "multidimfit" and ROOT.TMultiDimFit().GetName() == ""


def test_the_address_a_line_comes_to_is_a_number_in_a_macro(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``multidimfit.C`` reads a ``double`` of the interpreter's by the address
    ``ProcessLine`` answers, as a ``std::intptr_t``."""
    from xrdroot.pycint.execute import run

    macro = tmp_path / "address.C"
    macro.write_text("""
int address() {
   std::intptr_t at = gROOT->ProcessLine("double twice = 2 * 21.5; &twice;");
   Long_t n = gROOT->ProcessLine("3+4;");
   printf("%g %d %ld\\n", *((double*)at), at != 0, n);
   return 0;
}
""")
    run(str(macro))
    assert "43 1 7\n" in capsys.readouterr().out
