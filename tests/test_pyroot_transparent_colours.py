"""A colour let through is a colour of its own, and what is drawn in it is seen through.

``SetFillColorAlpha`` and the like give the object the number ``TColor::GetColorTransparent``
answers: the first colour there is of that colour and that opacity, or a new one.
"""

from __future__ import annotations

import io

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pyroot.graphics.output import png_bytes


def _pixels(canvas):
    image = pytest.importorskip("PIL.Image")
    return np.asarray(image.open(io.BytesIO(png_bytes(canvas))).convert("RGB")).astype(int)


def _close(pixel, *wanted):
    return np.abs(pixel - np.array(wanted)).max() <= 1


def test_the_same_colour_let_through_as_much_is_found_again_and_not_made_twice():
    made = ROOT.TColor.GetColorTransparent(ROOT.kCyan, 0.35)
    colour = ROOT.gROOT.GetColor(made)
    assert (colour.GetAlpha(), colour.GetRed()) == (pytest.approx(0.35), 0.0)
    assert ROOT.TColor.GetColorTransparent(ROOT.kCyan, 0.35) == made
    assert ROOT.TColor.GetColorTransparent(ROOT.kCyan, 0.36) != made
    assert ROOT.TColor.GetColorTransparent(ROOT.kCyan, 1.0) == 7  # the first cyan there is


@pytest.mark.parametrize("what", ["Fill", "Line", "Marker"])
def test_a_histograms_colour_set_with_an_opacity_is_a_colour_of_its_own(what):
    h = ROOT.TH1F("h", "", 4, 0, 4)
    getattr(h, f"Set{what}ColorAlpha")(ROOT.kBlue, 0.35)
    number = getattr(h, f"Get{what}Color")()
    assert number == ROOT.TColor.GetColorTransparent(ROOT.kBlue, 0.35) != ROOT.kBlue


def test_a_histogram_and_a_box_filled_with_one_are_seen_through():
    canvas = ROOT.TCanvas("c", "c", 204, 228)
    h = ROOT.TH1F("h", "", 1, 0, 1)
    h.SetBinContent(1, 10)
    h.SetStats(0)
    h.SetFillColorAlpha(ROOT.kBlue, 0.5)
    h.Draw()
    box = ROOT.TBox(0.0, 0.0, 1.0, 5.0)
    box.SetFillColorAlpha(ROOT.kRed, 0.5)
    box.Draw()
    shown = _pixels(canvas)
    # the bin reaches halfway up its frame, and the box halfway up the bin
    assert _close(shown[120, 100], 127, 127, 255)  # blue over white
    assert _close(shown[160, 100], 191, 63, 127)  # and red over that


def test_markers_take_their_own_colour_where_only_the_line_has_one_a_macro_made():
    canvas = ROOT.TCanvas("c", "c", 204, 228)
    g = ROOT.TGraph(1, np.array([0.5]), np.array([0.5]))
    g.SetLineColor(ROOT.TColor.GetColor(10, 200, 30))
    g.SetMarkerStyle(21)
    g.SetMarkerSize(3)
    g.Draw("ap")
    shown = _pixels(canvas)
    assert (shown == 0).all(axis=2).sum() > 24 * 24  # a black square, and no green anywhere
    assert not ((shown[:, :, 1] > 150) & (shown[:, :, 0] < 50)).any()
