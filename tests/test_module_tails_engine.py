"""Six one-line ends: a name's depth, a formula's root, a matrix's refusal, and three others.

Each of these is the last unexercised statement of its module, and each is a *branch* rather than a
whole feature:

* ``formula.names.Names.dimensions`` answers 0 when the formula was compiled from names alone -
  there is no object held whole, so nothing can be deeper than one value per entry.
* ``formula.formula.Formula.root`` is the parsed expression itself, for a caller that wants what
  the text is made of rather than its answer.
* ``fit.linear.design`` answers ``None`` for a function that is **not** linear in its parameters,
  which is how ``TH1::Fit`` decides to hand the job to Minuit rather than to the normal equations:
  a ``gaus`` is refused, and a ``pol1`` gives an offset and a column per parameter.
* ``fit.hfit._multigraph_range`` takes its ends from a ``fHistogram`` the ``TMultiGraph`` carries
  when it has one, and from the graphs themselves when it does not - the first of the two branches.
* ``fit.cost.chi2`` zeroes a rejected point's weight, which is ``TF1::RejectPoint``'s arm: a
  function whose code rejects every point costs 0, not a sum of squares of what it could not know.
* ``function.sampling.draw`` with no generator draws from ``gRandom``, ROOT's global one.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot import Histogram
from xrdroot.fit.cost import chi2
from xrdroot.fit.data import DataOptions, FitData
from xrdroot.fit.hfit import _multigraph_range
from xrdroot.fit.linear import design
from xrdroot.formula.formula import compile_formula
from xrdroot.formula.names import Names
from xrdroot.function import Function
from xrdroot.function.sampling import draw, table
from xrdroot.stacks import MultiGraph


def test_a_name_compiled_from_names_alone_is_one_value_per_entry() -> None:
    """No object is held whole, so nothing is a dimension deeper: the depth is 0, not unknown."""
    assert Names(["x", "y"]).dimensions("x") == 0


def test_a_formula_hands_back_the_expression_it_was_parsed_into() -> None:
    """``root`` is the tree, not the text: a binary node for ``x+1`` whose branch is ``x``."""
    formula = compile_formula("x+1", ["x"])
    assert formula.branches == ("x",)
    assert type(formula.root).__name__ == "Binary"
    assert formula.evaluate({"x": np.array([1.0])}) == pytest.approx([2.0])


def test_a_function_not_linear_in_its_parameters_has_no_design_matrix() -> None:
    """``gaus`` is refused - a shift of its mean is no multiple of a column - so Minuit takes it."""
    points = np.array([0.5, 1.0, 1.5])
    assert design(Function("g", "gaus"), points, [1.0, 1.0, 1.0]) is None


def test_a_straight_line_has_an_offset_and_one_column_per_parameter() -> None:
    """``pol1`` gives ``f(x; 0)`` and the two columns, which is the shape the solver expects."""
    points = np.array([0.5, 1.0, 1.5])
    offset, columns = design(Function("p", "pol1"), points, [1.0, 1.0])
    assert offset.shape == (3,)
    assert columns.shape == (3, 2)


def test_a_multigraph_with_a_frame_takes_its_ends_from_that_frame() -> None:
    """A ``TMultiGraph`` drawn into a ``fHistogram`` is framed by it, so its axis' ends answer."""
    histogram = Histogram.book("hh", (2, 0.0, 2.0))
    held = MultiGraph(
        "TMultiGraph",
        {"TNamed": {"fName": "mg", "fTitle": ""}, "fGraphs": [], "fHistogram": histogram},
    )
    assert _multigraph_range(held) == (0.0, 2.0)


class _Rejecting:
    """A function whose code rejected every point, as ``TF1::RejectPoint`` leaves one."""

    def rejected_points(self) -> np.ndarray:
        return np.array([True, True, True])


class _Predict:
    """What ``chi2`` calls: a value per point, and the function whose rejections it asks about."""

    function = _Rejecting()

    def __call__(self, params: np.ndarray) -> np.ndarray:
        return np.full(3, 2.0)


def _data() -> FitData:
    return FitData(
        x=np.array([[0.0], [1.0], [2.0]]),
        y=np.array([1.0, 2.0, 3.0]),
        error=np.array([1.0, 1.0, 1.0]),
        kind=0,
        options=DataOptions(),
    )


def test_a_rejected_point_costs_nothing_rather_than_its_own_residual() -> None:
    """Every point rejected is a cost of 0, where the same values unrejected would cost 3."""
    assert chi2(_data(), _Predict())(np.zeros(1)) == 0.0


def test_a_table_drawn_from_with_no_generator_uses_the_global_one() -> None:
    """``draw(..., rng=None)`` takes ``gRandom``, ROOT's global generator, which TRandom3 seeds."""
    uniforms = table(lambda low, high, n: 1.0, 0.0, 1.0, 10)
    drawn = draw(uniforms, 3, None, None)
    assert drawn.shape == (3,)
    assert np.all((drawn >= 0.0) & (drawn <= 1.0))
