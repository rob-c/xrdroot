"""A ``TH2Poly`` and a ``TProfile2Poly`` read back from a file ROOT wrote, and their axes.

``data/th2poly.root`` was written by ROOT 6.40.04: ``hp``, three bins over a range of its own,
one of them a named graph, filled inside and outside them and with weights; ``flt``, whose axes
grow with its bins; and ``pp``, a profile. What is expected of each is what ROOT says of it once
it has read it back itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401

FILE = str(Path(__file__).parent / "data" / "th2poly.root")


@pytest.fixture()
def held() -> Any:
    """The file, opened with nothing to say about the classes it describes."""
    return ROOT.TFile.Open(FILE)


def test_the_bins_and_the_regions_round_them_hold_what_they_held(held: Any, capfd: Any) -> None:
    h = held.Get("hp")
    assert isinstance(h, ROOT.TH2Poly) and (h.GetName(), h.GetTitle()) == ("hp", "poly")
    assert [h.GetBinContent(i) for i in (-5, -4, -3, 1, 2, 3)] == [1, 1, 2, 1, 4.5, 1]
    assert f"{h.GetBinError(2):g}" == "4.03113" and h.GetBinError(-3) == 2
    assert (h.GetNumberOfBins(), h.GetEntries(), h.Integral(), h.GetSumw2N()) == (3, 5, 6.5, 12)
    moments = h.GetMean(1), h.GetMean(2), h.GetStdDev(1), h.GetStdDev(2)
    assert " ".join(f"{one:g}" for one in moments) == "5.07692 6.15385 1.49159 3.89963"
    assert "no dictionary" not in capfd.readouterr().err


def test_what_it_looks_like_is_kept_too(held: Any) -> None:
    h = held.Get("hp")
    assert (h.GetLineColor(), h.GetFillColor(), h.GetMarkerStyle()) == (4, 3, 21)
    assert h.TestBit(h.kNoStats) and (h.GetMinimum(), h.GetMaximum()) == (0.5, 4.5)
    axes = h.GetXaxis(), h.GetYaxis()
    assert [axis.GetTitle() for axis in axes] == ["xx", "yy"]
    assert [axis.GetXmax() for axis in axes] == [10.0, 20.0]


def test_it_is_filled_on_by_place_and_by_name(held: Any) -> None:
    h = held.Get("hp")
    assert (h.Fill("tri", 4.0), h.FindBin(6, 5), h.Fill(2.0, 2.0)) == (2, 2, 1)
    assert (h.GetBinContent(2), h.GetBinContent(1), h.GetEntries()) == (8.5, 2, 7)


def test_only_axes_that_grew_with_the_bins_still_do(held: Any) -> None:
    fixed, floating = held.Get("hp"), held.Get("flt")
    for h in (fixed, floating):
        h.AddBin(20, 20, 22, 22)
    assert (fixed.GetXaxis().GetXmax(), fixed.FindBin(21, 21)) == (10, -3)
    assert (floating.GetXaxis().GetXmin(), floating.GetXaxis().GetXmax()) == (-3, 22)
    assert floating.FindBin(21, 21) == 3 and floating.GetSumw2N() == 0


def test_a_profile_goes_on_averaging_where_it_left_off(held: Any) -> None:
    p = held.Get("pp")
    assert isinstance(p, ROOT.TProfile2Poly) and p.GetEntries() == 3
    assert (p.GetBinContent(1), p.GetBinEntries(1)) == (pytest.approx(19 / 3), 3)
    assert f"{p.GetBinError(1):g}" == "0.702728"
    p.Fill(2.0, 2.0, 9.0)
    assert (p.GetBinContent(1), f"{p.GetBinError(1):g}") == (7, "0.866025")


def test_the_levels_given_to_a_histogram_come_back_with_it(held: Any) -> None:
    from xrdroot.pyroot.polyrecords import poly_from

    members = held._reader()["flt"]
    members["TH2"]["TH1"]["fContour"] = [0.0, 0.5, 2.0]
    h = poly_from(members)
    assert [h.GetContourLevel(i) for i in range(h.GetContour())] == [0.0, 0.5, 2.0]


def test_its_axes_are_titled_as_a_histograms_are_and_keep_what_they_are_given() -> None:
    h = ROOT.TH2Poly("axes", "poly;xx;yy;zz", 0, 10, 0, 20)
    axes = h.GetXaxis(), h.GetYaxis(), h.GetZaxis()
    assert h.GetTitle() == "poly" and [axis.GetTitle() for axis in axes] == ["xx", "yy", "zz"]
    assert [axis.GetName() for axis in axes] == ["xaxis", "yaxis", "zaxis"]
    h.SetTitle("new;a")
    h.GetYaxis().SetTitle("later")
    copied = ROOT.TH2Poly(h)
    h.GetYaxis().SetTitle("latest")
    assert (h.GetXaxis().GetTitle(), copied.GetYaxis().GetTitle()) == ("a", "later")


def test_its_axes_reach_as_far_as_its_bins_and_are_drawn_as_they_are_set() -> None:
    h = ROOT.TH2Poly()
    h.AddBin(-5, -5, 1, 1)
    h.GetXaxis().SetTitle("q")
    h.GetXaxis().SetTitleSize(0.06)
    h.AddBin(1, 1, 7, 7)
    assert (h.GetXaxis().GetXmin(), h.GetXaxis().GetXmax()) == (-5, 7)
    drawn = h._frame("COL")[0]._core["fXaxis"]
    assert drawn["TNamed"]["fTitle"] == "q"
    assert drawn["TAttAxis"]["fTitleSize"] == pytest.approx(0.06)
