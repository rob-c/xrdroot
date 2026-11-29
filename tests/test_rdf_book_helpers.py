"""``RDataFrame::Book`` onto ROOT's two RooFit helpers.

``Book`` is ROOT's way of filling a RooFit data object from a frame: the frame's columns are
matched to the helper's variables by position, and the booked result is the data object the
loop filled.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


def variables() -> object:
    """The one variable both helpers are given: ``x``, from 0 to 10."""
    return ROOT.RooArgSet(ROOT.RooRealVar("x", "x", 0, 10))


def test_a_frame_books_a_dataset_helper_and_the_result_is_what_it_filled() -> None:
    """``df.Book(RooDataSetHelper, {"x"})`` adds one entry per event to the unbinned dataset."""
    frame = ROOT.RDataFrame(3).Define("x", "rdfentry_ + 0.5")
    helper = ROOT.RooDataSetHelper("data", "data", variables())
    booked = frame.Book(helper, {"x"})
    data = booked.GetValue()
    assert data.numEntries() == 3


def test_a_frame_books_a_datahist_helper_and_the_result_is_the_histogram() -> None:
    """``RooDataHistHelper`` fills the binned dataset instead: the same columns, a histogram."""
    frame = ROOT.RDataFrame(3).Define("x", "rdfentry_ + 0.5")
    helper = ROOT.RooDataHistHelper("hist", "hist", variables())
    booked = frame.Book(helper, {"x"})
    # ``numEntries`` of a RooDataHist is its bins; ``sumEntries`` is the weight it was filled with
    assert booked.GetValue().sumEntries() == pytest.approx(3.0)


def test_a_helper_is_filled_one_event_at_a_time_by_a_macro_of_its_own() -> None:
    """``helper.Fill(x)`` adds one entry, which is what a macro may write itself."""
    helper = ROOT.RooDataSetHelper("one", "one", variables())
    helper.Fill(2.0)
    assert helper.result().numEntries() == 1
