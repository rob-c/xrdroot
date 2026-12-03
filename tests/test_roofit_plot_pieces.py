"""The pieces a fit result draws on a frame: ``RooPlot``'s shapes, ``RooEllipse``, ``plotOn``.

``RooPlot``'s five constructor shapes, the ellipse a two-parameter plot's ``E``
option draws, and ``RooFitResult::plotOn``'s option letters follow RooPlot.cxx,
RooEllipse.cxx and RooFitResult.cxx of ROOT 6.40.04: the shapes are those
functions' own, checked against the tutorials ``rf607_fitresult`` (whose
``plotOn`` calls this draws) and ``rf106_plotdecoration``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.cppstd.objects import CppRuntimeError
from xrdroot.roofit.data.dataset import RooDataSet
from xrdroot.roofit.messages import service
from xrdroot.roofit.pdfs.basic import RooGaussian
from xrdroot.roofit.plot.ellipse import RooEllipse
from xrdroot.roofit.plot.frame import RooPlot
from xrdroot.roofit.rng import generator
from xrdroot.roofit.variables import RooRealVar


@pytest.fixture(autouse=True)
def quiet() -> None:
    """The frame and the ellipse log through the RooFit message service; start fresh."""
    service().reset()


@pytest.fixture(name="fitted")
def fitted_fixture() -> tuple[Any, Any, Any, Any]:
    """A Gaussian fit of 50 events with two floating parameters, as rf607's is."""
    generator().SetSeed(4357)
    x = RooRealVar("x", "x", -10, 10)
    m = RooRealVar("m", "m", 0, -5, 5)
    s = RooRealVar("s", "s", 2, 0.1, 10)
    g = RooGaussian("g", "g", x, m, s)
    data = g.generate([x], 50)
    return g.fitTo(data, Save=True, PrintLevel=-1), m, s, x


def test_the_empty_frame_is_a_plain_one_over_the_unit_interval() -> None:
    frame = RooPlot()
    assert frame.hist is not None
    assert frame.GetTitle() == "A RooPlot"
    assert frame.norm_bin_width == pytest.approx(0.01)


def test_the_plain_constructors_take_a_range_and_a_bin_count() -> None:
    assert RooPlot(-2.0, 3.0).norm_bin_width == pytest.approx(0.05)
    assert RooPlot(-2.0, 3.0, 250).norm_bin_width == pytest.approx(0.02)


def test_the_one_variable_constructor_titles_the_frame_after_it() -> None:
    x = RooRealVar("x", "x", -1.0, 1.0)
    frame = RooPlot(x, -1.0, 1.0, 10)
    assert frame.var is x
    assert frame.GetTitle() == 'A RooPlot of "x"'
    assert frame.norm_bin_width == pytest.approx(0.2)


def test_the_two_variable_constructors_span_both_ranges_or_a_rectangle() -> None:
    x = RooRealVar("x", "x", -1.0, 1.0)
    y = RooRealVar("y", "y", 0.0, 4.0)
    by_ranges = RooPlot(x, y)
    assert by_ranges.GetXaxis() is not None
    assert by_ranges.GetMinimum() == pytest.approx(0.0)
    assert by_ranges.GetMaximum() == pytest.approx(4.0)
    by_rectangle = RooPlot(x, y, -0.5, 0.5, 1.0, 3.0)
    assert by_rectangle.GetMinimum() == pytest.approx(1.0)
    assert by_rectangle.GetMaximum() == pytest.approx(3.0)


def test_a_two_variable_frame_refuses_a_variable_without_finite_limits() -> None:
    x = RooRealVar("x", "x", -1.0, 1.0)
    boundless = RooRealVar("y", "y")
    with pytest.raises(CppRuntimeError, match="without finite limits"):
        RooPlot(x, boundless)


def test_the_ellipse_is_a_closed_curve_of_root_own_points() -> None:
    ellipse = RooEllipse("contour", 0.0, 1.0, 2.0, 1.0, 0.0, 12, 1)
    assert len(ellipse.x) == 13  # one extra point closes the curve
    np.testing.assert_allclose(ellipse.x[0], ellipse.x[-1])
    np.testing.assert_allclose(ellipse.y[0], ellipse.y[-1])
    # the aspect-ratio-adjusted spacing keeps the long side no coarser than the round one
    np.testing.assert_allclose((ellipse.x - 0.0) ** 2 / 4.0 + (ellipse.y - 1.0) ** 2, 1.0)


def test_a_perfectly_correlated_pair_is_a_straight_line_not_an_ellipse() -> None:
    degenerate = RooEllipse("contour", 0.0, 0.0, 1.0, 1.0, 1.0)
    np.testing.assert_allclose(degenerate.x, [-1.0, 1.0])
    np.testing.assert_allclose(degenerate.y, [-1.0, 1.0])


def test_the_ellipse_leaves_itself_empty_when_its_parameters_are_impossible() -> None:
    beyond = RooEllipse("contour", 0.0, 0.0, 1.0, 1.0, 1.5)
    assert len(beyond.x) == 0
    flat = RooEllipse("contour", 0.0, 0.0, -1.0, 1.0, 0.0)
    assert len(flat.x) == 0


def test_ploton_puts_each_option_letter_on_the_frame(fitted: Any) -> None:
    result, m, s, _ = fitted
    frame = RooPlot(m, s)
    before = len(frame.items)
    assert result.plotOn(frame, "m", "s", "ME12BHVA") is frame
    added = [item for item, _, _ in frame.items[before:]]
    # the ellipse, two bars, a box, two lines with an axis each, and a marker
    assert len(added) == 9


def test_ploton_says_which_parameter_was_not_floated(fitted: Any) -> None:
    result, m, s, _ = fitted
    frame = RooPlot(m, s)
    assert result.plotOn(frame, "m", "x") is None
    assert len(frame.items) == 0


def test_the_fit_result_the_frame_and_the_dataset_each_hand_themselves_to_the_current_directory(
    fitted: Any, monkeypatch: Any,
) -> None:  # fmt: skip
    from xrdroot.pyroot.core import directories

    result, m, s, x = fitted
    frame = RooPlot(m, s)
    data = RooDataSet("d", "d", [x])
    written: list[Any] = []

    class _Directory:
        @staticmethod
        def WriteTObject(obj: Any, name: str) -> int:
            written.append((obj, name))
            return 12

    monkeypatch.setattr(directories, "current_directory", lambda: _Directory())
    assert result.Write() == 12
    assert frame.Write("the_frame") == 12
    assert data.Write() == 12
    assert [name for _, name in written] == [result.GetName(), "the_frame", "d"]
    # A result and a frame hand themselves over; a dataset hands its COLUMNS, because RooFit's
    # own streamer is not this kit's and the data are what can survive a round trip.
    assert [one for one, _ in written][:2] == [result, frame]
    assert written[2][0] == data.columns()


def test_a_directory_that_cannot_write_leaves_write_answering_zero(monkeypatch: Any) -> None:
    from xrdroot.pyroot.core import directories

    x = RooRealVar("x", "x", -1.0, 1.0)
    monkeypatch.setattr(directories, "current_directory", lambda: object())
    assert RooPlot(x, -1.0, 1.0, 10).Write() == 0


def test_the_ellipse_and_its_line_attributes_answer_roots_setters() -> None:
    ellipse = RooEllipse("contour", 0.0, 0.0, 1.0, 1.0, 0.0, 8)
    assert ellipse.GetName() == "contour"
    assert ellipse.ClassName() == "RooEllipse"
    ellipse.SetName("renamed")
    ellipse.SetTitle("the title")
    ellipse.SetLineWidth(3)
    ellipse.SetLineColor(632)
    ellipse.SetLineStyle(2)
    assert ellipse.GetName() == "renamed"
    assert ellipse.GetTitle() == "the title"


def test_ploton_draws_only_the_pieces_the_options_ask_for(fitted: Any) -> None:
    result, m, s, _ = fitted
    frame = RooPlot(m, s)
    assert result.plotOn(frame, "m", "s", "M") is frame
    assert len(frame.items) == 1  # the marker alone
    assert result.plotOn(frame, "m", "s", "E") is frame
    assert len(frame.items) == 2  # and now one more: the ellipse alone


def test_ploton_draws_the_reading_lines_without_their_axes_when_a_is_absent(fitted: Any) -> None:
    result, m, s, _ = fitted
    frame = RooPlot(m, s)
    assert result.plotOn(frame, "m", "s", "HV") is frame
    assert len(frame.items) == 2  # the two dashed lines, no axis without the A
