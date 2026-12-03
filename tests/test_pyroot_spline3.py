"""``TSpline3`` against the numbers the ROOT 6.40.04 oracle printed, and a spline fitted to bins.

ROOT's cubic spline is a table of cubics: the slopes at the knots solve a tridiagonal system
whose two end equations are what the ``b1``/``b2``/``e1``/``e2`` letters ask for, and each
interval's cubic then follows from the values and the slopes at its ends. ``tests/data/
spline3-6.40.json`` holds eighteen knot sets - even and uneven, two to forty knots, every end
condition, knots taken from a ``TGraph``, a ``TH1`` and a ``TF1`` - with every coefficient,
``FindX``, ``Eval`` and ``Derivative`` on a 200 point grid that reaches a tenth of the span past
both ends, so that extrapolation is pinned as well as interpolation. ROOT 6.40.04 printed them
with ``printf("%.17g", ...)``, so each number reads back as the double ROOT held.

The agreement is stated as a tolerance rather than as bit equality because ROOT's own build
contracts multiply-and-add into FMA on this machine. The same C++ as ROOT's ``BuildCoeff``,
compiled with ``-ffp-contract=off``, gives this module's coefficients bit for bit on the
forty-knot, graph and histogram tables, and with ``-ffp-contract=fast`` gives ROOT's bit for bit;
so what stands between the two is the compiler's fusion and not the transcription.
``tests/data/spline3uneven7e1.C`` and ``spline3even3default.C`` are the files ROOT's ``SaveAs``
wrote for two of the cases, and are compared byte for byte.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.spline import CUBIC, QUINTIC, Spline, design_matrix, fit_spline, knot_positions

DATA = Path(__file__).with_name("data")
CASES = json.loads((DATA / "spline3-6.40.json").read_text(encoding="ascii"))["cases"]
NAMES = [case["name"] for case in CASES]

#: How close a coefficient, a value or a slope is to ROOT's: 1e-12 of itself, and 1e-13
#: absolutely for what a spline cancels down to nothing, where ROOT's fused arithmetic moves a
#: rounding and plain arithmetic does not. Measured over every case: the values differ by at
#: most 2.9e-14 of themselves and 5.7e-14 altogether, the slopes by 1.4e-13 and 1.4e-14, and the
#: coefficients by at most 4.4e-14 - six of the 735 differ by more than 1e-12 of themselves, all
#: of them by 5.6e-17 or less, the largest being a second difference of 1.5e-16, which is zero
#: plus rounding.
CLOSE = {"rel": 1e-12, "abs": 1e-13}

CASE_UNEVEN7 = next(case for case in CASES if case["name"] == "uneven7-e1")


def built(case: dict[str, Any]) -> Any:
    """The ``TSpline3`` the case describes, built the way ROOT built it."""
    ends = (case["valbeg"], case["valend"])
    option = case["option"]
    if "graph" in case:
        return ROOT.TSpline3(case["name"], graph_of(case["graph"]), option, *ends)
    if "histogram" in case:
        return ROOT.TSpline3(histogram_of(case["histogram"]), option, *ends)
    values = [row[1] for row in case["knots"]]
    if case.get("tf1"):
        return ROOT.TSpline3(case["name"], case["xmin"], case["xmax"], function_of(case["tf1"]),
                             case["np"], option, *ends)  # fmt: skip
    if case["delta"] != -1:  # evenly spread knots were given by their range
        return ROOT.TSpline3(case["name"], case["xmin"], case["xmax"], values, case["np"],
                             option, *ends)  # fmt: skip
    return ROOT.TSpline3(case["name"], [row[0] for row in case["knots"]], values, case["np"],
                         option, *ends)  # fmt: skip


def graph_of(given: dict[str, Any]) -> Any:
    """The ``TGraph`` a case's points make."""
    return ROOT.TGraph(len(given["x"]), np.array(given["x"]), np.array(given["y"]))


def histogram_of(given: dict[str, Any]) -> Any:
    """The ``TH1F`` a case's bins make."""
    hist = ROOT.TH1F(given["name"], given["title"], given["bins"], given["low"], given["high"])
    for i, content in enumerate(given["contents"]):
        hist.SetBinContent(i + 1, content)
    return hist


def function_of(given: dict[str, Any]) -> Any:
    """The ``TF1`` a case's formula and parameters make."""
    function = ROOT.TF1(given["name"], given["formula"], 0.0, 5.0)
    for i, value in enumerate(given["parameters"]):
        function.SetParameter(i, value)
    return function


def coefficients(spline: Any, i: int, count: int = 5) -> list[float]:
    """``GetCoeff`` of knot ``i``, into as many cells as ROOT's own signature takes."""
    cells = [np.zeros(1) for _ in range(count)]
    spline.GetCoeff(i, *cells)
    return [float(cell[0]) for cell in cells]


def knots_of(spline: Any) -> list[tuple[float, float]]:
    """``GetKnot`` of every knot, as ``(x, y)`` pairs."""
    found = []
    for i in range(spline.GetNp()):
        x, y = np.zeros(1), np.zeros(1)
        spline.GetKnot(i, x, y)
        found.append((float(x[0]), float(y[0])))
    return found


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_the_table_of_knots_is_the_one_root_built(case: dict[str, Any]) -> None:
    """``GetNp``, ``GetDelta``, the ends and every knot, then every coefficient ROOT handed out."""
    spline = built(case)
    assert (spline.GetNp(), spline.GetXmin(), spline.GetXmax()) == (
        case["np"], case["xmin"], case["xmax"])
    assert spline.GetDelta() == pytest.approx(case["delta"], **CLOSE)
    for i, row in enumerate(case["knots"]):
        x, y = knots_of(spline)[i]
        assert (x, y) == pytest.approx(row[:2], **CLOSE)
        assert coefficients(spline, i) == pytest.approx(row, **CLOSE)


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_eval_and_derivative_are_roots_own_on_two_hundred_points(case: dict[str, Any]) -> None:
    """The grid runs a tenth of the knots' span past each end, so extrapolation is here too."""
    spline = built(case)
    for x, value, slope in zip(case["grid"], case["eval"], case["derivative"], strict=True):
        assert spline.Eval(x) == pytest.approx(value, **CLOSE)
        assert spline.Derivative(x) == pytest.approx(slope, **CLOSE)


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_the_interval_a_value_falls_in_is_the_one_root_finds(case: dict[str, Any]) -> None:
    """``FindX`` at every grid point and every knot, which is where its rounding shows."""
    spline = built(case)
    assert [spline.FindX(x) for x in case["grid"]] == case["findx"]
    assert [spline.FindX(row[0]) for row in case["knots"]] == case["findx_at_knots"]


@pytest.mark.parametrize("case", CASES, ids=NAMES)
def test_the_spline_passes_through_the_knots_root_gave_it(case: dict[str, Any]) -> None:
    """``Eval`` at each knot's own abscissa, which is where two polynomials meet."""
    spline = built(case)
    for x, value in zip([row[0] for row in case["knots"]], case["at_knots"], strict=True):
        assert spline.Eval(x) == pytest.approx(value, **CLOSE)


def test_a_graph_gives_a_knot_at_every_one_of_its_points() -> None:
    """ROOT's ``TSpline3(graph)``: a knot where each of the graph's points is."""
    graph = graph_of(next(case for case in CASES if "graph" in case)["graph"])
    points = [(float(x), float(y))
              for x, y in zip(graph.GetX(), graph.GetY(), strict=True)]
    assert knots_of(ROOT.TSpline3("graph", graph)) == points


def test_a_histogram_gives_a_knot_at_every_bin_s_centre() -> None:
    """``TSpline3(histogram)``: the centre and the content of every bin, and no overflow."""
    hist = histogram_of(next(case for case in CASES if "histogram" in case)["histogram"])
    centres = [hist.GetBinCenter(i + 1) for i in range(hist.GetNbinsX())]
    contents = [hist.GetBinContent(i + 1) for i in range(hist.GetNbinsX())]
    assert knots_of(ROOT.TSpline3(hist)) == list(zip(centres, contents, strict=True))


def test_a_function_is_evaluated_at_every_knot() -> None:
    """``TSpline3(title, xmin, xmax, TF1, n)``: the values are the function's own at the knots."""
    function = ROOT.TF1("f", "[0]*exp(-[1]*x)", 0, 2)
    function.SetParameter(0, 3.0)
    function.SetParameter(1, 0.5)
    knots = knots_of(ROOT.TSpline3("evaluated", 0, 2, function, 9))
    assert [y for _, y in knots] == [function.Eval(i * 0.25) for i in range(9)]


def test_an_end_condition_is_the_derivative_the_option_prescribes_there() -> None:
    """``b1``/``e1`` prescribe the first derivative, ``b2``/``e2`` the second, at an end."""
    values = [0.0, 1.0, 4.0, 9.0]
    first = ROOT.TSpline3("b1", [0.0, 1.0, 2.0, 3.0], values, 4, "b1", 0.5, 0.0)
    assert first.Derivative(0.0) == pytest.approx(0.5, rel=1e-15)
    last = ROOT.TSpline3("e1", [0.0, 1.0, 2.0, 3.0], values, 4, "e1", 0.0, 7.0)
    assert last.Derivative(3.0) == pytest.approx(7.0, rel=1e-15)
    curved = ROOT.TSpline3("b2", [0.0, 1.0, 2.0, 3.0], values, 4, "b2", -1.5, 0.0)
    assert 2.0 * coefficients(curved, 0)[3] == pytest.approx(-1.5, rel=1e-14)
    turned = ROOT.TSpline3("e2", [0.0, 1.0, 2.0, 3.0], values, 4, "e2", 0.0, 2.5)
    x, _, _, c, d = coefficients(turned, 2)  # the last interval, whose end is the last knot
    assert 2.0 * c + 6.0 * d * (3.0 - x) == pytest.approx(2.5, rel=1e-14)


def test_both_derivatives_at_one_end_leave_roots_first_derivative_condition() -> None:
    """ROOT prints an error for ``b1b2`` and keeps ``b1``: the spline is the ``b1`` one."""
    xs, ys = [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 4.0, 9.0]
    both = ROOT.TSpline3("both", xs, ys, 4, "b1b2", 0.5, -1.5)
    first = ROOT.TSpline3("first", xs, ys, 4, "b1", 0.5, -1.5)
    assert both.Derivative(0.0) == pytest.approx(0.5, rel=1e-15)
    assert [coefficients(both, i) for i in range(4)] == [coefficients(first, i) for i in range(4)]


def test_no_option_at_all_is_roots_not_a_knot_condition() -> None:
    """The default recovers a parabola exactly, which is what not-a-knot at both ends means."""
    for knots in ([0.0, 1.0, 2.0, 3.0], [0.0, 0.5, 2.0, 2.5, 5.0]):
        spline = ROOT.TSpline3("parabola", knots, [x * x for x in knots], len(knots))
        for x in np.linspace(knots[0], knots[-1], 17):
            assert spline.Eval(float(x)) == pytest.approx(float(x) ** 2, rel=1e-12, abs=1e-13)
            assert spline.Derivative(float(x)) == pytest.approx(2.0 * float(x), rel=1e-11,
                                                                abs=1e-12)  # fmt: skip


def test_evenly_spread_knots_are_found_by_rounding_the_quotient_not_by_truncating_it() -> None:
    """ROOT rounds ``(x-fXmin)/fDelta`` with ``TMath::FloorNint``, then nudges the answer back.

    A ``fDelta`` of 0.7 puts knot three at 2.0999999999999996, whose quotient is a rounding
    below three: truncating would answer knot two, and only the round-then-nudge gives ROOT's
    knot three. Outside the knots the end polynomial is extrapolated, which is ROOT's answer.
    """
    spline = ROOT.TSpline3("nudged", 0, 7, [i * 0.5 for i in range(11)], 11)
    assert spline.GetDelta() == pytest.approx(0.7, rel=1e-15)
    assert spline.FindX(spline.GetXmin() + 3 * 0.7) == 3
    assert spline.FindX(spline.GetXmin() + 2 * 0.7) == 2
    assert (spline.FindX(0.0), spline.FindX(7.0), spline.FindX(-1.0), spline.FindX(9.0)) == (
        0, 10, 0, 10)


#: A number as ``%.17g`` writes it, or as ``int`` does, in the text ``SaveAs`` writes.
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def test_the_rounded_interval_is_nudged_back_onto_the_knots_it_brackets() -> None:
    """``FloorNint`` can land one knot either side of the value, and ROOT nudges it back.

    The quotient 2.05/0.7 is 2.93, which rounds up to knot three and is nudged back to two. The
    other direction needs a table whose ``fDelta`` no longer matches its knots, which is what a
    macro leaves behind when it moves one with ``SetPoint``: 2.5 divides by two to 1.25, which
    rounds to knot one, and the value really lies past knot two.
    """
    even = ROOT.TSpline3("nudged", 0, 7, [i * 0.5 for i in range(11)], 11)
    assert even.FindX(2.05) == 2
    skew = Spline(CUBIC, [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 2.0, 3.0], kstep=True, delta=2.0)
    assert skew.FindX(2.5) == 2


def test_a_table_of_one_knot_is_refused_by_the_arithmetic_itself() -> None:
    """A spline is a polynomial between pairs of knots, so one knot is no spline at all."""
    with pytest.raises(ValueError, match="at least two"):
        Spline(CUBIC, [0.0], [1.0])


def test_setpoint_moves_a_knot_and_setpointcoeff_sets_the_cubic_s_coefficients() -> None:
    """Both leave the coefficients where ROOT leaves them, and both ignore a knot that is not
    there - which is how a macro rebuilds a spline it saved."""
    spline = ROOT.TSpline3("edited", [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 4.0, 9.0], 4)
    spline.SetPoint(2, 2.5, 7.0)
    assert knots_of(spline)[2] == (2.5, 7.0)
    spline.SetPoint(9, 0.0, 0.0)
    assert knots_of(spline)[3] == (3.0, 9.0)
    spline.SetPointCoeff(1, 1.0, 2.0, 3.0)
    assert coefficients(spline, 1)[2:] == [1.0, 2.0, 3.0]
    spline.SetPointCoeff(9, 4.0, 5.0, 6.0)
    assert coefficients(spline, 1)[2:] == [1.0, 2.0, 3.0]


def test_a_cubic_spline_writes_the_c_function_root_writes(tmp_path: Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """``SaveAs``'s text, byte for byte against the file ROOT wrote for the same knots."""
    monkeypatch.chdir(tmp_path)
    case = next(one for one in CASES if one["name"] == "even3-default")
    built(case).SaveAs("spline3even3default.C")
    assert (tmp_path / "spline3even3default.C").read_text(encoding="ascii") == (
        DATA / "spline3even3default.C").read_text(encoding="ascii")  # fmt: skip


def test_the_function_written_for_an_end_condition_is_roots_own_line_for_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ``e1`` table: ROOT's lines and ROOT's numbers, which its fused arithmetic moves a
    rounding apart in the third coefficient - so they are compared as numbers and not as text."""
    monkeypatch.chdir(tmp_path)
    built(CASE_UNEVEN7).SaveAs("spline3uneven7e1.C")
    written = (tmp_path / "spline3uneven7e1.C").read_text(encoding="ascii")
    root = (DATA / "spline3uneven7e1.C").read_text(encoding="ascii")
    assert _NUMBER.sub("#", written) == _NUMBER.sub("#", root)
    assert [float(one) for one in _NUMBER.findall(written)] == pytest.approx(
        [float(one) for one in _NUMBER.findall(root)], **CLOSE)  # fmt: skip


def test_the_macro_saveas_writes_is_the_spline_when_the_interpreter_runs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What ``hist/test/test_spline.cxx`` does: read the file back, append the name and run it."""
    monkeypatch.chdir(tmp_path)
    text = (DATA / "spline3uneven7e1.C").read_text(encoding="ascii")
    (tmp_path / "spline3uneven7e1.C").write_text(text, encoding="ascii")
    spline = ROOT.gInterpreter.ProcessLine(text + "spline3uneven7e1;")
    for x in np.linspace(0.0, 6.0, 23):
        assert spline(float(x)) == pytest.approx(built(CASE_UNEVEN7).Eval(float(x)), rel=1e-12,
                                                 abs=1e-12)  # fmt: skip


def test_drawing_a_spline_puts_the_curve_and_with_p_a_marker_at_every_knot() -> None:
    """ROOT paints a histogram of its samples and a ``TGraph`` of the knots; both are graphs
    here, which a pad already knows how to paint."""
    ROOT.TCanvas("spline-drawn", "", 400, 300).cd()
    spline = ROOT.TSpline3("drawn", [0.0, 1.0, 2.0, 3.0], [0.0, 1.0, 4.0, 9.0], 4)
    spline.Draw("PC")
    assert [(type(obj).__name__, option) for obj, option in ROOT.gPad.primitives] == [
        ("TGraph", "AC"), ("TGraph", "PSAME")]
    curve = ROOT.gPad.primitives[-2][0]
    assert curve.GetN() == spline.GetNpx()
    assert curve.GetY()[0] == pytest.approx(spline.Eval(curve.GetX()[0]), rel=1e-12)
    knots = ROOT.gPad.primitives[-1][0]
    assert (knots.GetN(), list(knots.GetY())) == (4, [0.0, 1.0, 4.0, 9.0])
    spline.Draw("L")
    assert [option for _, option in ROOT.gPad.primitives] == ["AL"]
    spline.Draw("CSAME")
    assert [option for _, option in ROOT.gPad.primitives][-1] == "CSAME"


def test_a_spline_draws_in_its_own_line_and_marks_its_knots_in_its_own_marker() -> None:
    """ROOT's ``TSpline::Paint`` hands ``TAttLine`` to the curve and ``TAttMarker`` to the
    knots, which is how a spline drawn over a histogram tells its own two apart."""
    ROOT.TCanvas("spline-coloured", "", 400, 300).cd()
    spline = ROOT.TSpline3("coloured", [0.0, 1.0, 2.0], [0.0, 1.0, 4.0], 3)
    spline.SetLineColor(2)
    spline.SetLineWidth(3)
    spline.SetMarkerStyle(24)
    spline.SetMarkerColor(4)
    spline.Draw("P")
    curve, marks = ROOT.gPad.primitives[-2][0], ROOT.gPad.primitives[-1][0]
    assert (curve.GetLineColor(), curve.GetLineWidth()) == (2, 3)
    assert (marks.GetMarkerColor(), marks.GetMarkerStyle()) == (4, 24)


def test_the_two_orders_are_one_table_of_knots_with_two_polynomials() -> None:
    """A ``TSpline5`` keeps every guarantee it has because nothing of the table is copied."""
    assert ROOT.TSpline3.__mro__[1] is ROOT.TSpline5.__mro__[1]
    for name in ("SaveAs", "Draw", "Eval", "Derivative", "FindX", "_sampled", "_knots"):
        assert getattr(ROOT.TSpline3, name) is getattr(ROOT.TSpline5, name)
    assert ROOT.TSpline3.ORDER == CUBIC and ROOT.TSpline5.ORDER == QUINTIC


def test_a_spline_needs_two_knots_and_values_to_have_them() -> None:
    """ROOT's empty constructor and its null ``TF1`` are for a macro that fills the table
    afterwards, which is refused in a full sentence; one knot is refused by the arithmetic."""
    with pytest.raises(UnsupportedFeatureError, match="empty constructor"):
        ROOT.TSpline3("empty")
    with pytest.raises(UnsupportedFeatureError, match="null TF1"):
        ROOT.TSpline3("null", 0, 1, None, 3)
    with pytest.raises(ValueError, match="at least two"):
        ROOT.TSpline3("one", 0, 1, [1.0], 1)


def test_a_spline_through_every_bin_is_the_spreadsheet_s_line_and_has_no_ndf() -> None:
    """As many knots as bins is an exact fit of an empty ndf, which is said and not raised."""
    centres = np.linspace(0.5, 9.5, 10)
    contents = 3.0 + np.sin(centres)
    errors = np.full(10, 0.25)
    fit = fit_spline(centres, contents, errors, knot_positions(centres, 10))
    assert (fit.ndf, fit.chi2) == (0, pytest.approx(0.0, abs=1e-24))
    assert fit.heights == pytest.approx(contents, rel=1e-12)
    assert np.diag(fit.covariance) == pytest.approx(errors**2, rel=1e-10)


def test_more_knots_than_bins_is_refused_in_a_full_sentence() -> None:
    """A knot per bin is the most a spline can be given, and one more has nowhere to stand."""
    centres = np.linspace(0.5, 4.5, 5)
    with pytest.raises(ValueError, match="no bin left to place a knot on"):
        fit_spline(centres, np.ones(5), np.ones(5), np.linspace(0.0, 5.0, 6))


def test_the_fit_recovers_the_spline_the_bins_were_made_from() -> None:
    """Twelve bins off six knots: the solve gives the heights back, which is the point of it."""
    centres = np.linspace(0.5, 11.5, 12)
    knots = knot_positions(centres, 6)
    truth = np.array([5.0, 9.0, 7.0, 12.0, 8.0, 3.0])
    contents = Spline(CUBIC, knots, truth).values(centres)
    fit = fit_spline(centres, contents, np.full(12, 0.5), knots)
    assert fit.ndf == 6
    assert fit.heights == pytest.approx(truth, rel=1e-10)
    assert fit.chi2 == pytest.approx(0.0, abs=1e-18)
    assert np.all(np.linalg.eigvalsh(fit.covariance) > 0.0)


def test_a_noisy_fit_lands_within_an_error_and_has_one_chi_square_per_degree_of_freedom() -> None:
    """The heights a noisy table gives are the truth's, within their own errors."""
    rng = np.random.default_rng(7)
    centres = np.linspace(0.5, 11.5, 12)
    knots = knot_positions(centres, 6)
    truth = np.array([5.0, 9.0, 7.0, 12.0, 8.0, 3.0])
    errors = np.full(12, 0.5)
    contents = Spline(CUBIC, knots, truth).values(centres) + rng.normal(0.0, errors)
    fit = fit_spline(centres, contents, errors, knots)
    assert 0.05 < fit.chi2 / fit.ndf < 5.0
    assert np.all(np.abs(fit.heights - truth) < 4.0 * np.sqrt(np.diag(fit.covariance)))


def test_the_covariance_is_the_inverse_of_the_normal_matrix() -> None:
    """One weighted least-squares solve answers the heights and their covariance together."""
    rng = np.random.default_rng(11)
    centres = np.linspace(0.5, 7.5, 8)
    contents = 2.0 + rng.normal(0.0, 0.2, 8)
    errors = np.full(8, 0.2)
    knots = knot_positions(centres, 5)
    fit = fit_spline(centres, contents, errors, knots)
    weighted = design_matrix(centres, knots) / errors[:, None]
    normal = weighted.T @ weighted
    assert fit.covariance == pytest.approx(np.linalg.inv(normal), rel=1e-10)
    assert fit.heights == pytest.approx(np.linalg.solve(normal, weighted.T
                                                       @ (contents / errors)), rel=1e-10)
    residual = (contents - design_matrix(centres, knots) @ fit.heights) / errors
    assert fit.chi2 == pytest.approx(float(residual @ residual), rel=1e-12)


def test_a_full_rank_design_is_never_solved_by_a_pseudo_inverse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pseudo-inverse answers this fit exactly and costs a second, so no ordinary one uses it.

    A pseudo-inverse is a singular value decomposition and it answers both the heights and their
    covariance - but on eighty-six knots it takes about a second where a factorisation of the
    same design takes about a millisecond, and the search for a tile's knot count makes that fit
    forty times over. It is kept for the designs that have no factor of their own, where it is
    the minimum-norm answer; an ordinary design must not reach for it.
    """
    def refused(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a full-rank design was solved by the pseudo-inverse")

    centres = np.linspace(0.5, 85.5, 86)
    contents = np.round(1000.0 * np.exp(-centres / 30.0))
    errors = np.sqrt(contents)
    knots = knot_positions(centres, 45)
    monkeypatch.setattr(np.linalg, "pinv", refused)
    fit = fit_spline(centres, contents, errors, knots)
    design = design_matrix(centres, knots) / errors[:, None]
    least = np.linalg.lstsq(design, contents / errors, rcond=None)[0]
    assert fit.heights == pytest.approx(least, rel=1e-10)
    assert fit.ndf == 86 - 45


def test_the_design_matrix_is_the_spline_s_own_value_at_every_bin() -> None:
    """A spline is linear in its knots' heights, so the matrix is that spline's columns."""
    centres = np.linspace(0.5, 9.5, 10)
    knots = [0.0, 2.5, 5.0, 7.5, 10.0]
    heights = np.array([1.0, 4.0, 2.0, 5.0, 3.0])
    for kind in (CUBIC, QUINTIC):
        design = design_matrix(centres, knots, kind)
        assert design @ heights == pytest.approx(Spline(kind, knots, heights).values(centres),
                                                rel=1e-12, abs=1e-12)


def test_the_fit_s_matrix_needs_two_knots_because_a_spline_does() -> None:
    """One knot is no interval, so the matrix built from it would be one column of nothing."""
    with pytest.raises(ValueError, match="at least two"):
        design_matrix(np.linspace(0.5, 4.5, 5), [2.5])


def test_a_design_with_a_column_of_noughts_is_answered_by_the_minimum_norm_fit() -> None:
    """A knot no bin reads is no knot at all, and the answer is the smallest one there is.

    Two knots make a quintic a step - ROOT's ``BuildCoeff`` leaves every coefficient nought when
    there are no intervals - so every bin between them reads the first knot's height and the
    second knot's column of the fit's matrix is nought from top to bottom. That design has no
    Cholesky factor, and the fit must still answer what it always answered with: the
    pseudo-inverse's minimum-norm heights, which put nought on the knot that measures nothing
    rather than a number the bins cannot support.
    """
    centres = np.linspace(1.0, 9.0, 8)
    knots = [0.0, 10.0]
    contents = 2.0 + centres
    errors = np.full(8, 0.1)
    design = design_matrix(centres, knots, QUINTIC)
    assert np.array_equal(design[:, 1], np.zeros(8))  # the knot no bin lies at or past
    solver = np.linalg.pinv(design / errors[:, None])
    fit = fit_spline(centres, contents, errors, knots, QUINTIC)
    assert fit.heights == pytest.approx(solver @ (contents / errors), rel=1e-12)
    assert fit.covariance == pytest.approx(solver @ solver.T, rel=1e-12)
    assert fit.heights[1] == pytest.approx(0.0, abs=1e-12)


def test_a_quintic_spline_is_fitted_by_the_same_solve() -> None:
    """The kind chooses the spline the matrix is built from, and nothing else about the fit."""
    centres = np.linspace(0.5, 5.5, 6)
    knots = knot_positions(centres, 4)
    fit = fit_spline(centres, 1.0 + centres, np.full(6, 0.1), knots, QUINTIC)
    assert fit.ndf == 2
    assert fit.heights == pytest.approx(1.0 + knots, abs=1e-8)


def test_knot_positions_stand_evenly_among_the_bins_inside_the_regions() -> None:
    """A region's ends belong to it, so a centre on an edge is kept; gaps are left to the spline."""
    centres = np.linspace(0.5, 9.5, 10)
    assert list(knot_positions(centres, 10)) == list(centres)
    assert list(knot_positions(centres, 3)) == [0.5, 5.0, 9.5]
    kept = knot_positions(centres, 5, [(0.5, 2.5), (7.5, 9.5)])  # three centres then three
    assert list(kept) == pytest.approx([0.5, 1.75, 5.0, 8.25, 9.5])


def test_knot_positions_refuses_no_bins_no_knots_and_more_knots_than_bins() -> None:
    """Each is the workbench's own mistake, said in full instead of fitted to nothing."""
    with pytest.raises(ValueError, match="no bin centre lies inside"):
        knot_positions(np.linspace(0.5, 9.5, 10), 4, [(20.0, 30.0)])
    with pytest.raises(ValueError, match="at least one knot"):
        knot_positions(np.linspace(0.5, 9.5, 10), 0)
    with pytest.raises(ValueError, match="cannot be placed among the 2 bins"):
        knot_positions(np.linspace(0.5, 9.5, 10), 6, [(0.5, 1.5)])


def test_a_fit_is_refused_when_its_bins_or_its_knots_cannot_be_one() -> None:
    """Arrays of different lengths, knots out of order, and a bin with no error."""
    centres = np.linspace(0.5, 4.5, 5)
    with pytest.raises(ValueError, match="one error and one content for every bin centre"):
        fit_spline(centres, np.ones(4), np.ones(5), [0.0, 2.5, 5.0])
    with pytest.raises(ValueError, match="at least two"):
        fit_spline(centres, np.ones(5), np.ones(5), [2.5])
    with pytest.raises(ValueError, match="are not in order"):
        fit_spline(centres, np.ones(5), np.ones(5), [0.0, 5.0, 2.5])
    with pytest.raises(ValueError, match="has an error of 0"):
        fit_spline(centres, np.ones(5), np.array([1.0, 1.0, 0.0, 1.0, 1.0]),
                   [0.0, 2.5, 5.0])  # fmt: skip
