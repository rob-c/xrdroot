"""``ROOT.RooLinearVar``: a RooFit lvalue whose value and binning follow its slope."""

from __future__ import annotations

from typing import Any

import xrdroot.pyroot as ROOT
from xrdroot.roofit.registry import find
from xrdroot.roofit.variables import RooLinearVar, RooRealVar


def test_a_linear_var_is_exposed_and_sets_its_input_through_its_slope() -> None:
    assert find("RooLinearVar") is RooLinearVar
    assert ROOT.RooLinearVar is RooLinearVar
    variable = RooRealVar("x", "x", 5.0, 0.0, 10.0)
    slope = RooRealVar("m", "m", 2.0, -4.0, 6.0)
    offset = RooRealVar("b", "b", 1.0, -3.0, 5.0)
    line = ROOT.RooLinearVar("line", "line", variable, slope, offset)
    assert (line.getVal(), line.getMin(), line.getMax()) == (11.0, 1.0, 21.0)
    assert line.getBinning().binWidth(0) == 0.2
    line.setVal(7.0)
    assert (variable.getVal(), line.getVal()) == (3.0, 7.0)


def test_a_negative_slope_reverses_the_binning_edges_and_follows_the_inverse() -> None:
    variable = RooRealVar("x", "x", 5.0, 0.0, 10.0)
    variable.setBins(5)
    slope = RooRealVar("m", "m", -2.0, -4.0, 6.0)
    offset = RooRealVar("b", "b", 1.0, -3.0, 5.0)
    line = ROOT.RooLinearVar("line", "line", variable, slope, offset)
    assert (line.getMin(), line.getMax()) == (-19.0, 1.0)
    assert line.getBinning().binWidth(0) == -4.0
    assert line.getBinning().binNumber(-19.0) == 4
    line.setVal(-7.0)
    assert (variable.getVal(), line.getVal()) == (4.0, -7.0)


def test_a_zero_slope_says_it_cannot_be_inverted_and_keeps_its_offset(
    capsys: Any,
) -> None:
    variable = RooRealVar("x", "x", 5.0, 0.0, 10.0)
    zero = RooRealVar("m", "m", 0.0, -1.0, 1.0)
    line = ROOT.RooLinearVar("line", "line", variable, zero, 2.0)
    capsys.readouterr()
    line.setVal(3.0)
    assert "RooLinearVar::setVal(line): ERROR: slope is zero, cannot invert relation" in (
        capsys.readouterr().out
    )
    assert (variable.getVal(), line.getVal()) == (5.0, 2.0)
