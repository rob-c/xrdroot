"""What a program changes of a ``ROOT::Math::Minimizer``'s variables once it has set them.

The numbers are what ROOT 6.40.04's Minuit2 prints of the same calls.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source


def rising(x: Any) -> float:
    return float((x[0] - 3) ** 2 + 2 * (x[1] + 1) ** 2 + (x[2] - x[0]) ** 2)


@pytest.fixture()
def minimizer() -> Any:
    made = ROOT.Math.Factory.CreateMinimizer("Minuit2", "Migrad")
    made.SetFunction(ROOT.Math.Functor(rising, 3))
    made.SetTolerance(0.001)
    for at, (name, start) in enumerate((("a", 0.0), ("b", 0.0), ("c", 5.0))):
        made.SetVariable(at, name, start, 0.1)
    return made


def test_limits_and_a_fixed_variable_hold_and_are_said(minimizer: Any, capsys: Any) -> None:
    minimizer.SetPrintLevel(1)
    assert minimizer.SetVariableLimits(0, -2, 2) and minimizer.FixVariable(2)
    assert minimizer.SetVariableLowerLimit(1, -0.5) and minimizer.SetVariableValue(1, 1.0)
    assert minimizer.Minimize() and minimizer.IsFixedVariable(2)
    assert list(minimizer.X()) == pytest.approx([2, -0.5, 5], abs=1e-6)
    assert capsys.readouterr().out.splitlines()[-3:] == [
        "a\t  = 2\t +/-  0.123703\t(limited)",
        "b\t  = -0.5\t +/-  0.414213\t(limited)",
        "c\t  = 5\t (fixed)",
    ]


def test_it_goes_on_from_the_last_minimum_with_what_was_changed_since(minimizer: Any) -> None:
    minimizer.SetLimitedVariable(0, "a", 0.0, 0.1, -2, 2)
    minimizer.FixVariable(2)
    minimizer.Minimize()
    assert minimizer.ReleaseVariable(2) and minimizer.SetVariableUpperLimit(1, 4)
    assert minimizer._variables[0][1] == pytest.approx(2)
    assert minimizer.Minimize() and not minimizer.IsFixedVariable(2)
    assert minimizer.MinValue() == pytest.approx(1.0, abs=1e-6)
    assert list(minimizer.X()) == pytest.approx([2, -1, 2], abs=1e-3)


def test_every_value_and_a_step_are_set_and_a_name_is_looked_up(minimizer: Any) -> None:
    assert minimizer.SetVariableValues([1.0, 2.0, 3.0]) and minimizer.SetVariableStepSize(1, 0.5)
    assert [held[1] for held in minimizer._variables.values()] == [1, 2, 3]
    assert (minimizer.VariableIndex("b"), minimizer.VariableIndex("zz")) == (1, -1)
    assert (minimizer.VariableName(2), minimizer.VariableName(9)) == ("c", "")


def test_a_number_no_variable_has_is_false(minimizer: Any) -> None:
    assert not minimizer.SetVariableValue(7, 1.0) and not minimizer.FixVariable(7)


def test_a_graphs_range_is_stored_where_a_macro_asks_for_it(capsys: Any) -> None:
    run_source(
        r"""
void ranged() {
   double x[] = {1, 4, 2}, y[] = {-3, 5, 7}, e[] = {0.5, 0.5, 0.5};
   double xmin, ymin, xmax, ymax;
   TGraph(3, x, y).ComputeRange(xmin, ymin, xmax, ymax);
   printf("%g %g %g %g\n", xmin, ymin, xmax, ymax);
   TGraphErrors *bars = new TGraphErrors(3, x, y, e, e);
   bars->ComputeRange(xmin, ymin, xmax, ymax);
   printf("%g %g %g %g\n", xmin, ymin, xmax, ymax);
}
""",
        "ranged.C",
    )
    assert capsys.readouterr().out == "1 -3 4 7\n0.5 -3.5 4.5 7.5\n"
