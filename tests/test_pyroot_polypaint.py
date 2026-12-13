"""How a ``TH2Poly`` is painted, and read back from a file, as ROOT 6.40.04 has it.

``data/th2poly_drawn.C`` wrote ``data/th2poly_drawn.root``; what is asserted of it is what ROOT
prints of the histograms it reads from there, and what is painted is what ROOT's pictures of the
same options show.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session  # noqa: F401
from xrdroot.pyroot.polypaint import Wanted, pieces, wanted

DATA = Path(__file__).parent / "data"


def _poly() -> Any:
    """Four bins: 40 fills, 3 and 1, and none; the third a graph with a look of its own."""
    h = ROOT.TH2Poly("painted", "the title;across;up", 0, 4, 0, 4)
    h.AddBin(4, [0.0, 2, 2, 0], [0.0, 0, 2, 2])
    h.AddBin(2, 2, 4, 4)
    graph = ROOT.TGraph(3, [2.0, 4, 3], [0.0, 0, 2])
    graph.SetNameTitle("tri", "a triangle")
    graph.SetLineColor(2)
    graph.SetFillColor(5)
    graph.SetMarkerStyle(20)
    h.AddBin(graph)
    h.AddBin(0, 3, 1, 4)
    for number, content in enumerate((40, 3, 1, 0), 1):
        h.SetBinContent(number, content)
    return h


def _read(name: str) -> Any:
    with ROOT.TFile.Open(str(DATA / "th2poly_drawn.root")) as file:
        return file.Get(name)


@pytest.mark.parametrize(("option", "asked"), [
    ("", Wanted()), ("same", Wanted()), ("COLZ", Wanted(palette=True)), ("col0z", Wanted(
        palette=True, skips_empty=True)),
    ("L", Wanted(colour=False, line=True)), ("COL L", Wanted(line=True)),
    ("FP", Wanted(colour=False, fill=True, mark=True)),
    ("TEXT", Wanted(colour=False, line=True, text="")),
    ("COL TEXT45", Wanted(line=True, text="", angle=45.0)),
    ("TEXT120N", Wanted(colour=False, line=True, text="N", angle=90.0)),
    ("TEXTE", Wanted(colour=False, line=True, text="E")),
])  # fmt: skip
def test_an_option_is_read_as_roots_painter_reads_it(option: str, asked: Wanted) -> None:
    assert wanted(option) == asked


def test_every_bin_is_coloured_by_its_content_unless_told_to_skip_the_empty() -> None:
    h = _poly()
    assert [made.classname for made, _ in pieces(h, "COL")] == ["TPolyLine"] * 4
    assert len(pieces(h, "COL0")) == 3
    h.SetMinimum(2)
    assert len(pieces(h, "COL")) == 2


def test_colours_on_a_logarithmic_scale_start_at_a_thousandth_of_the_highest() -> None:
    """Zero is as low as the scale goes, and 1 of 40 is most of the way up it."""
    h = _poly()
    shades = [ROOT.gStyle.GetColorPalette(int((level + 0.99) * 255 / 20)) for level in (19, 15)]
    high, second, _, empty = (made.GetFillColor() for made, _ in pieces(h, "COL", log=True))
    assert empty == ROOT.gStyle.GetColorPalette(int(0.99 * 255 / 20))
    assert high == ROOT.gStyle.GetColorPalette(254)
    assert shades[1] == second or second > empty
    for number in range(1, 5):
        h.SetBinContent(number, 0)
    assert pieces(h, "COL", log=True) == []


def test_levels_given_are_logarithms_too_and_what_is_under_the_first_is_left_white() -> None:
    h = _poly()
    h.SetContour(2, [2.0, 10.0])
    assert len(pieces(h, "COL", log=True)) == 2


def test_contents_all_the_same_are_of_the_lowest_colour() -> None:
    h = ROOT.TH2Poly("one", "", 0, 1, 0, 1)
    h.AddBin(0, 0, 1, 1)
    ((area, _),) = pieces(h, "COL")
    assert area.GetFillColor() == ROOT.gStyle.GetColorPalette(int(0.99 * 255 / 20))


def test_a_bin_is_outlined_filled_and_marked_in_the_look_of_its_graph() -> None:
    h = _poly()
    outline = pieces(h, "L")[2][0]
    assert (outline.GetLineColor(), list(outline.GetX())) == (2, [2, 4, 3, 2])  # and closed
    assert [area.GetFillColor() for area, _ in pieces(h, "F")] == [0, 0, 5, 0]
    marks = pieces(h, "P")[2][0]
    assert (marks.classname, marks.GetMarkerStyle(), marks.GetN()) == ("TPolyMarker", 20, 3)


def test_a_bins_text_is_its_content_its_name_or_its_content_and_error() -> None:
    h = _poly()
    ROOT.gStyle.SetPaintTextFormat("4.1f")
    said = {option: [made.GetTitle() for made, _ in pieces(h, option) if made.classname == "TLatex"]
            for option in ("TEXT", "TEXTN", "TEXTE")}  # fmt: skip
    assert said["TEXT"] == ["40.0", " 3.0", " 1.0"]
    assert said["TEXTN"] == ["Graph", "Graph", "tri"]
    assert said["TEXTE"][2] == "#splitline{ 1.0}{#pm  1.0}"


def test_bins_are_cut_to_the_range_of_the_axes() -> None:
    h = _poly()
    h.GetXaxis().SetRangeUser(1, 2.99)
    areas = [(min(made.GetX()), max(made.GetX())) for made, _ in pieces(h, "COL")]
    assert areas == [(1, 2), (2, 3), (2, 3), (1, 1)]
    h.GetXaxis().SetRangeUser(2.5, 4)
    assert len(pieces(h, "COL")) == 2  # those on the left are out of it
    sides = [made for made, _ in pieces(h, "L")]
    assert all(made.GetN() == 2 and min(made.GetX()) >= 2.48 for made in sides)
    assert [made.GetN() for made, _ in pieces(h, "P")] == [0, 2, 2, 0]
    assert sum(made.classname == "TLatex" for made, _ in pieces(h, "TEXT")) == 2


def test_its_title_names_the_axes_which_keep_what_they_are_told() -> None:
    h = _poly()
    assert (h.GetTitle(), h.GetXaxis().GetTitle(), h.GetYaxis().GetTitle()) == (
        "the title", "across", "up")  # fmt: skip
    h.SetTitle("a#;b;;z")
    assert (h.GetTitle(), h.GetXaxis().GetTitle(), h.GetYaxis().GetTitle()) == ("a;b", "", "z")
    h.GetXaxis().SetTitleSize(0.07)
    copied = ROOT.TH2Poly(h)
    copied.GetXaxis().SetTitle("its own")
    assert (h.GetXaxis().GetTitle(), copied.GetYaxis().GetTitle()) == ("", "z")
    assert copied.GetXaxis().GetTitleSize() == pytest.approx(0.07)


def test_the_axes_of_one_told_no_size_are_as_wide_as_its_bins() -> None:
    wide = ROOT.TH2Poly()
    assert wide.GetXaxis().GetXmax() == 0
    wide.AddBin(1, 1, 3, 2)
    assert (wide.GetXaxis().GetXmax(), wide.GetYaxis().GetXmax()) == (3, 2)


def test_its_frame_has_its_axes_and_the_moments_its_statistics_box_is_of() -> None:
    h = _read("plain")
    canvas = ROOT.TCanvas("framed", "", 300, 300)
    h.GetXaxis().SetTitleColor(2)
    h.DrawClone("colz")
    canvas.Update()
    drawn = [option for _, option in canvas.primitives]
    frame = next(obj for obj, option in canvas.primitives if option == "COLZ")
    assert drawn[-1] == "AXIS SAME"  # the axes again, over the bins
    core = frame._core
    assert (frame.name, core["fEntries"], core["fTsumw"], core["fTsumwx"]) == ("plain", 3, 3, 5)
    assert core["fXaxis"]["TAttAxis"]["fTitleColor"] == 2
    assert core["fXaxis"]["TNamed"]["fTitle"] == "across"
    h.SetStats(0)
    h.SetMinimum(-1)
    h.Draw("col")
    canvas.Update()
    frame = canvas.primitives[1][0]
    assert int(frame._core["TNamed"]["fBits"]) & ROOT.TH1.kNoStats
    assert float(frame._cells().max()) < -1  # so that the frame's own cell has no colour


def test_a_profile_of_polygons_keeps_its_axes_too() -> None:
    h = ROOT.TProfile2Poly("means", "", 0, 4, 0, 4)
    h.GetXaxis().SetTitle("across")
    assert (h.GetXaxis().GetTitle(), h.GetXaxis().GetNbins(), h.GetNbinsX()) == ("across", 100, 100)


def test_one_read_from_a_file_answers_as_root_does_and_can_be_filled() -> None:
    h = _read("plain")
    assert (h.ClassName(), h.GetTitle(), h.GetXaxis().GetTitle(), h.GetFillColor()) == (
        "TH2Poly", "t", "across", 3)  # fmt: skip
    assert (h.GetNumberOfBins(), h.GetEntries(), h.GetSumw2N(), h.GetMaximum()) == (3, 3, 0, 2)
    assert [h.GetBinContent(at) for at in range(-9, 4) if at] == [0] * 4 + [1, 0, 1, 0, 0, 2, 1, 0]
    assert (h.GetBinName(1), h.GetBinName(3), h.GetBinTitle(3)) == (
        "Graph", "triangle", "three sides")  # fmt: skip
    assert (h.GetMean(1), h.GetStdDev(2)) == pytest.approx((1.6666667, 0.84983659))
    assert (h.Fill(1.5, 1.5, 2), h.Fill(3, 1)) == (1, 3)
    assert (h.GetBinContent(1), h.GetBinError(1)) == (4, pytest.approx(2.44949))


def test_one_read_from_a_file_keeps_bins_of_several_polygons_weights_and_limits() -> None:
    h = _read("islands")
    assert (h.GetBinName(1), h.GetBinContent(1), h.GetMaximum(), h.GetSumw2N()) == (
        "pair", 6, 20, 11)  # fmt: skip
    assert h.GetBinError(1) == pytest.approx(8.5**0.5) and h.GetBinError(-4) == 3
    assert (h.FindBin(7, 7), h.FindBin(2, 2), h.FindBin(5, 8)) == (1, 1, -5)
    assert len(pieces(h, "L")) == 3


def test_the_bins_are_listed_as_the_histograms_own() -> None:
    h = _read("islands")
    first, second = h.GetBins()
    assert (first.GetBinNumber(), first.GetContent(), first.GetArea()) == (1, 6, 8)
    assert (first.GetXMin(), first.GetXMax(), first.GetYMin(), first.GetYMax()) == (1, 8, 1, 8)
    assert first.GetPolygon().ClassName() == "TMultiGraph"
    assert (first.IsInside(7, 7), first.IsInside(4.5, 4.5), second.IsInside(4.5, 4.5)) == (
        True, False, True)  # fmt: skip
    first.Fill(2)
    assert (h.GetBinContent(1), h.GetEntries()) == (8, 3)


def test_a_bin_may_be_made_of_a_polygon_alone() -> None:
    alone = ROOT.TH2PolyBin(ROOT.TGraph(4, [0.0, 1, 1, 0], [0.0, 0, 2, 2]), 7)
    alone.SetContent(4)
    alone.Fill(1)
    assert (alone.GetBinNumber(), alone.GetContent(), alone.GetArea()) == (7, 5, 2)
    alone.ClearContent()
    assert alone.GetContent() == 0
    assert ROOT.TH2PolyBin().GetBinNumber() == 0
