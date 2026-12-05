"""``RooPolyFunc``: a polynomial in several variables, and the Taylor expansion of a function.

The expected strings are ROOT 6.40.04's own ``asString()`` for the same terms,
and the expected values are the exact polynomials ROOT's expansion reproduces:
ROOT prints the same numbers to the accuracy of its numerical derivatives, which
is all this promises either.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.roofit.functions import RooFormulaVar
from xrdroot.roofit.polyfunc import RooPolyFunc
from xrdroot.roofit.variables import RooRealVar

#: x^4 - 5x^3 + 5x^2 + 5x - 6, the polynomial of ROOT's rf710_roopoly tutorial.
TERMS = [(1, 4), (-5, 3), (5, 2), (5, 1), (-6, 0)]
#: Its exact first and second order expansions about x = 2: -3 (x - 2), and that less (x - 2)^2.
FIRST = {0.0: 6.0, 1.0: 3.0, 2.0: 0.0, 3.0: -3.0, 10.0: -24.0}
SECOND = {0.0: 2.0, 1.0: 2.0, 2.0: 0.0, 3.0: -4.0, 10.0: -88.0}


def quartic() -> tuple[RooRealVar, RooPolyFunc]:
    x = RooRealVar("x", "x", 0.0, -3.0, 10.0)
    f = RooPolyFunc("f", "f", [x])
    for coefficient, power in TERMS:
        f.addTerm(coefficient, x, power)
    return x, f


def test_the_value_is_the_sum_of_the_terms() -> None:
    """``addTerm``'s pairs, at the roots and the value of the tutorial's polynomial."""
    x, f = quartic()
    for point, expected in ((0.0, -6.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0), (-1.0, 0.0)):
        x.setVal(point)
        assert f.getVal() == pytest.approx(expected, abs=1e-12)


def test_the_polynomial_writes_itself_as_roofit_writes_it() -> None:
    """ROOT's own ``asString()`` for these five terms, its brackets and signs included."""
    _, f = quartic()
    assert f.asString() == "1 * (pow(x,4))-5 * (pow(x,3))+5 * (pow(x,2))+5 * (pow(x,1))-6"


def test_a_term_with_no_variable_is_the_constant_term() -> None:
    """``addTerm(c)``: every exponent zero, which ROOT writes as the coefficient alone."""
    _, f = quartic()
    f.addTerm(2.5)
    # ROOT's own quirk: a positive coefficient writes no "+" after the term before it.
    assert f.asString() == "1 * (pow(x,4))-5 * (pow(x,3))+5 * (pow(x,2))+5 * (pow(x,1))-62.5"


def test_a_polynomial_of_two_variables_takes_an_exponent_for_each() -> None:
    """``1 + 2x + 3y^2 - x y``, as ROOT writes it, and its value at (1.5, -2)."""
    x, y = RooRealVar("x", "x", 0.0, -5.0, 5.0), RooRealVar("y", "y", 0.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    g.addTerm(1.0, x, 0, y, 0)
    g.addTerm(2.0, x, 1, y, 0)
    g.addTerm(3.0, x, 0, y, 2)
    g.addTerm(-1.0, x, 1, y, 1)
    assert g.asString() == "12 * (pow(x,1))+3 * (pow(y,2))-1 * (pow(x,1)*pow(y,1))"
    x.setVal(1.5)
    y.setVal(-2.0)
    assert g.getVal() == pytest.approx(19.0, rel=1e-14)
    assert [one.GetName() for one in g.variables()] == ["x", "y"]


def test_a_term_may_be_given_its_exponents_as_a_list() -> None:
    """``addTerm(c, exponents)``: one per variable, and a shorter list is said and passed over."""
    x, y = RooRealVar("x", "x", 2.0, -5.0, 5.0), RooRealVar("y", "y", 3.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    g.addTerm(1.0, [RooRealVar("e0", "e0", 1.0), 2])
    assert g.getVal() == pytest.approx(2.0 * 9.0, rel=1e-14)
    g.addTerm(1.0, [RooRealVar("e1", "e1", 2.0)])
    assert g.getVal() == pytest.approx(2.0 * 9.0 + 4.0, rel=1e-14)


def test_a_variable_a_term_does_not_name_has_no_power() -> None:
    """``addTerm(c, y, 2)`` on a polynomial of ``x`` and ``y``: the term is ``c y^2``."""
    x, y = RooRealVar("x", "x", 2.0, -5.0, 5.0), RooRealVar("y", "y", 3.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    g.addTerm(4.0, x, 0, y, 1)
    assert g.getVal() == pytest.approx(12.0, rel=1e-14)
    assert [one.GetName() for one in g.getParameters([x, y])] == [
        "g_c0", "g_x^0", "g_y^1"]


def test_the_taylor_expansion_of_first_order_is_the_tangent() -> None:
    """``-3 (x - 2)``: ROOT's own expansion about 2, whose numbers these are."""
    x, f = quartic()
    tangent = RooPolyFunc.taylorExpand("taylor_o1", "taylor expansion order 1", f, [x], 1, [2.0])
    for point, expected in FIRST.items():
        x.setVal(point)
        assert tangent.getVal() == pytest.approx(expected, abs=1e-7)


def test_the_taylor_expansion_of_second_order_is_the_parabola() -> None:
    """``-3 (x - 2) - (x - 2)^2``, as ROOT's ``taylor_o2`` plots it."""
    x, f = quartic()
    parabola = RooPolyFunc.taylorExpand("taylor_o2", "taylor expansion order 2", f, [x], 2, [2.0])
    for point, expected in SECOND.items():
        x.setVal(point)
        assert parabola.getVal() == pytest.approx(expected, abs=1e-6)


def test_a_quadratic_of_two_variables_is_its_own_second_order_expansion() -> None:
    """Nothing is lost expanding a quadratic, wherever it is expanded about."""
    x, y = RooRealVar("x", "x", 0.0, -5.0, 5.0), RooRealVar("y", "y", 0.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    g.addTerm(1.0, x, 0, y, 0)
    g.addTerm(2.0, x, 1, y, 0)
    g.addTerm(3.0, x, 0, y, 2)
    g.addTerm(-1.0, x, 1, y, 1)
    exact = {(1.5, -2.0): 19.0, (0.5, 0.5): 1.0 + 1.0 + 0.75 - 0.25}
    for start, values in (([0.5, -0.5], sorted(exact)), ([], sorted(exact))):
        expanded = RooPolyFunc.taylorExpand("t", "t", g, [x, y], 2, start)
        for point in values:
            x.setVal(point[0])
            y.setVal(point[1])
            # ROOT's own test allows this much for a numerical second derivative.
            assert expanded.getVal() == pytest.approx(exact[point], rel=1e-4)


def test_an_expansion_refuses_what_root_refuses() -> None:
    """A variable twice, the wrong number of points, and an order RooFit does not have."""
    x, y = RooRealVar("x", "x", 1.5, -5.0, 5.0), RooRealVar("y", "y", -2.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    with pytest.raises(ValueError, match="duplicate input observables"):
        RooPolyFunc.taylorExpand("t", "t", g, [x, y, x], 1)
    with pytest.raises(ValueError, match="observableValues must be empty"):
        RooPolyFunc.taylorExpand("t", "t", g, [x, y], 1, [0.0, 1.0, 2.0])
    with pytest.raises(ValueError, match="order must be 0, 1, or 2"):
        RooPolyFunc.taylorExpand("t", "t", g, [x, y], 3)


def test_the_expansion_takes_its_point_from_the_variables_when_it_is_not_given_one() -> None:
    """At (1.5, -2) by default, at (0.5, 0.5) from one value for both, or about the origin."""
    x, y = RooRealVar("x", "x", 1.5, -5.0, 5.0), RooRealVar("y", "y", -2.0, -5.0, 5.0)
    g = RooPolyFunc("g", "g", [x, y])
    g.addTerm(3.0, x, 1)
    g.addTerm(2.0, y, 1)
    g.addTerm(1.0)
    for order, start in ((1, []), (1, [0.5]), (1, [0.0]), (2, [0.0])):
        expanded = RooPolyFunc.taylorExpand("t", "t", g, [x, y], order, start)
        for point in ((1.5, -2.0), (0.5, 0.5), (-1.0, 4.0)):
            x.setVal(point[0])
            y.setVal(point[1])
            assert expanded.getVal() == pytest.approx(g.getVal(), rel=1e-6)


def test_a_curve_of_the_polynomial_is_drawn_on_a_frame() -> None:
    """``plotOn`` of a function: the tutorial's curves, sampled and drawn from its values."""
    x, f = quartic()
    frame = x.frame()
    f.plotOn(frame, Name="f")
    curve = frame.getObject(0)
    assert curve.GetName() == "f"
    grid = [frame.GetXmin() + i * (frame.GetXmax() - frame.GetXmin()) / 100.0 for i in (0, 50, 100)]
    for point in grid:
        x.setVal(point)
        assert curve.Eval(point) == pytest.approx(f.getVal(), rel=1e-9)


def test_a_formula_and_a_polynomial_agree_over_their_common_terms() -> None:
    """The engine's ``RooFormulaVar`` of the same series: a polynomial either way."""
    x, f = quartic()
    formula = RooFormulaVar("formula", "formula", "pow(@0,4) -5*pow(@0,3) +5*pow(@0,2) +5*@0 -6",
                            [x])  # fmt: skip
    for point in (-1.0, 0.0, 2.0, 3.5):
        x.setVal(point)
        assert f.getVal() == pytest.approx(formula.getVal(), rel=1e-12)


def test_a_polynomial_reads_a_column_of_a_dataset_like_a_point() -> None:
    """``compute`` over a context of arrays: one value per event, as every node computes."""
    _, f = quartic()
    found = f.compute({"x": np.array([0.0, 1.0, 2.0])})
    assert found == pytest.approx([-6.0, 0.0, 0.0], abs=1e-12)
