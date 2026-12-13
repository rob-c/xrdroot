"""What a frame's title names, and how a function's curve is normalised and moved, as in ROOT.

The numbers are ROOT 6.40.04's, printed by the same steps."""

from __future__ import annotations

import pytest

from xrdroot.roofit.cmdargs import RooCmdArg
from xrdroot.roofit.functions import RooFormulaVar
from xrdroot.roofit.pdfs.basic import RooGaussian, RooUniform
from xrdroot.roofit.variables import RooRealVar


def titles(frame):
    axes = frame.GetXaxis(), frame.GetYaxis()
    return (frame.GetTitle(), frame.hist.title, *(axis.GetTitle() for axis in axes))


@pytest.mark.parametrize(
    ("title", "main", "across", "up"),
    [("T", "T", "x", ""), ("T;a", "T", "a", ""), ("T;a;b", "T", "a", "b"), ("T;;b", "T", "", "b")],
)
def test_a_frames_title_names_its_axes_after_semicolons(title, main, across, up):
    x = RooRealVar("x", "x", 1, -5, 15)
    frame = x.frame(Title=title)
    assert titles(frame) == (title, main, across, up)
    RooFormulaVar("s", "x*2", [x]).plotOn(frame)
    assert frame.GetYaxis().GetTitle() == (up or "Projection of x*2")  # the first curve's, if none


def test_a_function_of_densities_is_plotted_of_their_normalised_values():
    """``x[0] / x[1]`` of a Gaussian and a constant is 5.03178 at 2, not their bare ratio."""
    x, mu = RooRealVar("x", "x", 1, -5, 15), RooRealVar("mu", "mu", 2.5, 0, 4)
    ratio = RooFormulaVar(
        "r", "x[0] / x[1]", [RooGaussian("g", "g", x, mu, 1.5), RooUniform("u", "u", x)]
    )
    frame = x.frame()
    ratio.plotOn(frame)
    assert frame.getObject(0).interpolate(2.0) == pytest.approx(5.03178, rel=1e-6)
    assert ratio.getVal() == pytest.approx(0.6065306597126334, rel=1e-14)


def test_a_curve_is_shifted_to_zero_but_for_its_ends():
    x = RooRealVar("x", "x", 1, 0, 4)
    f = RooFormulaVar("f", "(x-1)*(x-1)+7", [x])
    frame = x.frame()
    f.plotOn(frame, RooCmdArg("ShiftToZero"))
    curve = frame.getObject(0)
    assert [
        (round(float(a), 4), round(float(b), 6)) for a, b in zip(curve.x, curve.y, strict=True)
    ][:3] == [(-0.04, 0.0), (-0.04, 1.0), (0.0, 1.0)]
    assert (len(curve.y), min(curve.y)) == (106, 0.0)
    assert frame.GetMaximum() == pytest.approx(9.45, rel=1e-9)
    whole = x.frame()
    f.plotOn(whole, ShiftToZero=False)
    assert min(whole.getObject(0).y[1:-1]) == pytest.approx(7.0)
