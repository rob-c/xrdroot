"""What painting a live pad adds, as ROOT's does: titles, stats boxes, fit boxes, legends."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import Wrapped, fresh_session, gaussian, graph  # noqa: F401
from xrdroot import Function, Histogram
from xrdroot.canvas import fonts
from xrdroot.pyroot.graphics import decorations, snapshot


def _classes(pad):
    return [getattr(obj, "classname", type(obj).__name__) for obj, _ in snapshot.prepare(pad)]


def _stats_lines(pad):
    box = pad.GetPrimitive("stats")
    return [line.GetTitle() for line in box.GetListOfLines()]


def test_a_histogram_is_painted_with_a_frame_title_and_stats_box_from_gstyle():
    c = ROOT.TCanvas("c", "c")
    gaussian().Draw()
    assert _classes(c) == ["TFrame", "TH1D", "TPaveText", "TPaveStats"]
    c.Update()
    assert _stats_lines(c)[:2] == ["h", "Entries = 1000   "]
    names = [line.split("=")[0].strip() for line in _stats_lines(c)]
    assert names == ["h", "Entries", "Mean", "Std Dev"]
    title = c.GetPrimitive("title")
    assert title.GetListOfLines()[0].GetTitle() == "A Gaussian"
    x1, x2 = title.GetX1NDC(), title.GetX2NDC()
    assert (x1 + x2) / 2 == pytest.approx(0.5) and title.GetY2NDC() == pytest.approx(0.995)
    stats = c.GetPrimitive("stats")
    assert (stats.GetX2NDC(), stats.GetY2NDC()) == (0.98, 0.935)
    assert stats.GetY1NDC() == pytest.approx(0.935 - 0.16)


def test_opt_stat_and_opt_title_say_what_is_painted():
    c = ROOT.TCanvas("c", "c")
    ROOT.gStyle.SetOptStat("nemrou")
    ROOT.gStyle.SetOptTitle(0)
    gaussian().Draw()
    c.Update()
    assert len(_stats_lines(c)) == 6 and c.GetPrimitive("title") is None
    ROOT.gStyle.SetOptStat(0)
    c.Update()
    assert c.GetPrimitive("stats") is None
    ROOT.gStyle.SetOptStat(1)  # 1 is ROOT's shorthand for 1111
    c.Update()
    assert len(_stats_lines(c)) == 4


def test_a_stats_box_keeps_its_place_and_its_own_options_across_updates():
    c = ROOT.TCanvas("c", "c")
    gaussian().Draw()
    c.Update()
    stats = c.GetPrimitive("stats")
    stats.SetX1NDC(0.1)
    stats.SetOptStat(11)
    c.Update()
    assert c.GetPrimitive("stats") is stats and stats.GetX1NDC() == 0.1
    assert _stats_lines(c) == ["h", "Entries = 1000   "]


def test_histograms_drawn_same_have_no_stats_box_and_sames_have_theirs():
    c = ROOT.TCanvas("c", "c")
    gaussian("a").Draw()
    gaussian("b").Draw("same")
    assert _classes(c).count("TPaveStats") == 1
    gaussian("c").Draw("sames")
    assert _classes(c).count("TPaveStats") == 2


def test_a_fitted_histogram_describes_its_fit_as_opt_fit_asks_in_a_wider_box():
    c = ROOT.TCanvas("c", "c")
    wrapped = gaussian()
    h = wrapped._xrd
    fitted = Function("f", "pol0", range=(-4.0, 4.0), parameters=[25.0])
    fitted.fit_result = {"chi2": 30.0, "ndf": 39, "npfits": 40}
    h.attach(fitted)
    ROOT.gStyle.SetOptFit(1)
    wrapped.Draw()
    c.Update()
    lines = _stats_lines(c)
    assert "#chi^{2} / ndf =    30 / 39" in lines and any(line.startswith("p0") for line in lines)
    stats = c.GetPrimitive("stats")
    assert stats.GetX2NDC() - stats.GetX1NDC() == pytest.approx(0.36)


def test_a_fitted_graph_has_a_fit_box_and_an_unfitted_one_none():
    c = ROOT.TCanvas("c", "c")
    g = graph()
    g.Draw("AP")
    assert "TPaveStats" not in _classes(c)
    fitted = Function("f", "pol1", range=(0.0, 5.0), parameters=[1.0, 1.0])
    fitted.fit_result = {"chi2": 1.0, "ndf": 2, "npfits": 4}
    g._xrd.functions.append(fitted)
    ROOT.gStyle.SetOptFit(111)
    assert "TPaveStats" in _classes(c)


def test_a_graph_alone_draws_its_axes_and_its_title():
    c = ROOT.TCanvas("c", "c")
    graph().Draw("P")
    made = snapshot.prepare(c)
    assert made[1][1] == "AP" and made[2][0].classname == "TPaveText"


def test_the_stats_box_is_sized_by_its_font_size_when_it_has_one():
    ROOT.gStyle.SetStatFontSize(0.03)
    c = ROOT.TCanvas("c", "c")
    gaussian().Draw()
    c.Update()
    assert c.GetPrimitive("stats").GetY1NDC() == pytest.approx(0.935 - 4 * 0.03)


def test_a_title_is_aligned_as_gstyle_says():
    ROOT.gStyle.SetTitleAlign(13)
    ROOT.gStyle.SetTitleX(0.1)
    ROOT.gStyle.SetTitleFontSize(0.0)
    c = ROOT.TCanvas("c", "c")
    c.Divide(2)
    c.cd(1)
    gaussian().Draw()
    c.cd(1).Update()
    title = c.cd(1).GetPrimitive("title")
    assert title.GetX1NDC() == 0.1 and title.GetY2NDC() == pytest.approx(0.995)
    assert title.GetY2NDC() - title.GetY1NDC() == pytest.approx(0.05)
    assert decorations._aligned(0.5, 0.5, 0.2, 0.2) == (0.5, 0.3)


def test_a_legend_holds_entries_for_objects_names_and_headers():
    c = ROOT.TCanvas("c", "c")
    h = gaussian()
    h.Draw()
    legend = ROOT.TLegend(0.6, 0.7, 0.9, 0.9, "Header")
    first = legend.AddEntry(h, "data", "lep")
    by_name = legend.AddEntry("h")
    missing = legend.AddEntry("nothing", "just a label", "")
    assert legend.GetHeader() == "Header" and legend.GetNRows() == 4
    assert (first.GetLabel(), first.GetOption(), first.GetObject()) == ("data", "lep", h)
    assert (by_name.GetLabel(), by_name.GetObject()) == ("A Gaussian", h)
    assert missing.GetObject() is None
    legend.SetHeader("New", "C")
    assert legend.GetHeader() == "New" and len(legend.GetListOfPrimitives()) == 4
    legend.SetNColumns(2)
    assert legend.GetNRows() == 2 and legend.GetBorderSize() == 1
    legend.Draw()
    model = snapshot.primitive(legend)
    assert model.get("fPrimitives")[1].get("fObject") is h._xrd
    snapshot.model(c).plot()
    legend.DeleteEntry()
    legend.Clear()
    legend.DeleteEntry()
    assert legend.GetListOfPrimitives() == [] and legend.GetHeader() == ""


def test_a_legend_entry_is_restyled_and_relabelled():
    entry = ROOT.TLegendEntry(None, "x", "l")
    entry.SetLabel("y")
    entry.SetOption()
    entry.SetObject("o")
    entry.SetLineColor(2)
    assert (entry.GetLabel(), entry.GetOption(), entry.GetObject()) == ("y", "lpf", "o")


def test_a_legend_made_by_size_or_not_at_all_goes_at_the_top_right():
    assert ROOT.TLegend().GetX2NDC() == pytest.approx(0.88)
    small = ROOT.TLegend(0.2, 0.1, "head")
    assert (small.GetX1NDC(), small.GetY1NDC()) == pytest.approx((0.68, 0.78))
    assert small.GetHeader() == "head"


def test_build_legend_lists_what_the_pad_draws():
    c = ROOT.TCanvas("c", "c")
    gaussian("a").Draw("hist")
    gaussian("b").Draw("same p")
    graph().Draw("l same")
    legend = c.BuildLegend()
    assert [e.GetOption() for e in legend.GetListOfPrimitives()] == ["lf", "lp", "l"]
    assert legend.GetX1NDC() == 0.5
    placed = c.BuildLegend(0.1, 0.1, 0.3, 0.3, "t", "f")
    assert placed.GetHeader() == "t" and placed.GetListOfPrimitives()[1].GetOption() == "f"


def test_draw_frame_frames_a_pad_with_an_empty_histogram():
    c = ROOT.TCanvas("c", "c")
    frame = c.DrawFrame(0, -1, 10, 1, "Frame;x [cm];y")
    assert (c.GetUxmin(), c.GetUymin(), c.GetUxmax(), c.GetUymax()) == (0, -1, 10, 1)
    assert frame.GetName() == "hframe" and frame.GetTitle() == "Frame"
    assert frame.GetXaxis().GetTitle() == "x [cm]"
    frame.GetYaxis().SetTitle("counts")
    assert "TPaveStats" not in _classes(c)


def test_draw_frame_uses_the_core_th1f_when_there_is_one(monkeypatch):
    from xrdroot.pyroot import core

    made = []

    class TH1F(Wrapped):
        def __init__(self, name, title, bins, low, high):
            super().__init__(Histogram.book(name, (bins, low, high), title=title))
            made.append(self)

        def SetMinimum(self, v):
            self._xrd._core["fMinimum"] = v

        def SetMaximum(self, v):
            self._xrd._core["fMaximum"] = v

        def SetStats(self, on):
            self.stats = on

        def SetDirectory(self, where):
            self.directory = where

    monkeypatch.setattr(core, "TH1F", TH1F, raising=False)
    c = ROOT.TCanvas("c", "c")
    assert c.DrawFrame(0, 0, 5, 5) is made[0] and made[0].stats == 0
    assert c.GetUymax() == 5


def test_colours_and_a_palette_made_in_the_session_go_with_the_canvas():
    c = ROOT.TCanvas("c", "c")
    h2 = Histogram.book("h2", (4, 0.0, 4.0), (4, 0.0, 4.0))
    h2.fill(np.array([0.5, 1.5]), np.array([0.5, 2.5]))
    Wrapped(h2).Draw("colz")
    assert len(snapshot.model(c).colors) == 0
    ROOT.gStyle.SetPalette(1)
    tables = snapshot.model(c).colors
    assert len(tables) == 2 and tables[1][0].get("fNumber") == 51
    colour = ROOT.TColor.GetColor(12, 34, 56)
    ROOT.gStyle.SetPalette(ROOT.kBird)
    (table,) = snapshot.model(c).colors
    assert table[-1].get("fNumber") == colour
    assert snapshot.model(c).palette().rgb(colour) == pytest.approx((12 / 255, 34 / 255, 56 / 255))


def test_raw_data_is_drawn_found_and_labelled_by_its_own_name_and_title():
    c = ROOT.TCanvas("c", "c")
    h = gaussian("raw")._xrd
    c.add(h, "")
    legend = ROOT.TLegend()
    assert c.FindObject("raw") is h and legend.AddEntry(h).GetLabel() == "A Gaussian"
    copy = legend.DrawClone()
    assert copy is not legend and c.primitives[-1][0] is copy


def test_a_title_box_is_gstyles_size_when_it_sets_one_and_a_pixel_font_is_sized_in_pixels():
    ROOT.gStyle.SetTitleH(0.08)
    ROOT.gStyle.SetTitleW(0.3)
    c = ROOT.TCanvas("c", "c")
    gaussian().Draw()
    c.Update()
    title = c.GetPrimitive("title")
    assert title.GetY2NDC() - title.GetY1NDC() == pytest.approx(0.08)
    assert title.GetX2NDC() - title.GetX1NDC() == pytest.approx(0.3)
    ROOT.gStyle.SetTitleH(0.0)
    ROOT.gStyle.SetTitleFont(43, "")  # 20 pixels, whatever the pad
    ROOT.gStyle.SetTitleFontSize(20)
    height, _width = decorations._title_size(c, "A Gaussian")
    assert height == pytest.approx(1.1 * 20 / max(decorations._pad_pixels(c)))


def _painted_names(pad):
    return [getattr(obj, "members", {}).get("fName") for obj, _ in snapshot.prepare(pad)]


def test_the_stats_box_is_in_the_histograms_functions_and_a_renamed_one_stays_drawn():
    """hist016 finds the box by ``GetListOfFunctions()->FindObject("stats")``; hist060 renames
    it, edits its lines and turns the stats off - and ROOT still draws the box it edited."""
    c = ROOT.TCanvas("cs", "cs")
    h = ROOT.TH1F("hs", "hs", 10, 0, 10)
    for x in (1.5, 2.5, 2.5, 7.5):
        h.Fill(x)
    h.Draw()
    c.Update()
    c.Update()  # the one box, made once
    box = h.GetListOfFunctions().FindObject("stats")
    assert box is c.GetPrimitive("stats")
    lines = box.GetListOfLines()
    lines.Remove(box.GetLineWith("Mean"))
    lines.Add(ROOT.TLatex(0, 0, "Test = 10"))
    assert box.GetSize() == 4 and box.GetLine(3).GetTitle() == "Test = 10"
    box.SetName("mystats")
    h.SetStats(0)
    names = _painted_names(c)
    assert "mystats" in names
    c.Update()
    assert len(h.GetListOfFunctions()) == 1
    box.SetName("stats")  # ROOT 6.40.04 goes on drawing it, until it is told again by that name
    names = _painted_names(c)
    assert "stats" in names
    h.SetStats(0)
    names = _painted_names(c)
    assert "stats" not in names and "mystats" not in names


def test_a_histogram_drawn_sames_in_a_pad_with_no_frame_still_has_its_stats_box():
    """hist016: ``h2->Draw("][sames")`` in a pad of its own - no axes, and the box."""
    c = ROOT.TCanvas("cu", "cu")
    pad = ROOT.TPad("pu", "", 0, 0, 1, 1)
    pad.Draw()
    pad.cd()
    h = ROOT.TH1F("hu", "hu", 4, 0, 4)
    h.Fill(1)
    h.Draw("][sames")
    pad.Update()
    assert h.GetListOfFunctions().FindObject("stats") is not None
    assert [getattr(obj, "classname", "") for obj, _ in snapshot.prepare(pad)][-1] == "TPaveStats"
    del c


#: Whether font 42 is a Helvetica here, as it was where ROOT drew the title these pixels
#: come from.
HELVETICA = (
    Path(fonts.face(42)).stem.lower().replace(" ", "").startswith(
        ("helvetica", "texgyreheros", "nimbussans", "arial")
    )
)


def _title_ink(canvas, path):
    """How many pixels across a pad's title its ink runs, once the canvas is printed."""
    from matplotlib.image import imread

    canvas.Print(str(path))
    grey = np.asarray(imread(str(path)))[..., :3].mean(axis=2)
    ink = grey < 0.8
    top = next(row for row, wide in enumerate(ink.sum(axis=1)) if wide > ink.shape[1] / 2)
    band = ink[: max(top - 2, 1), 100 : ink.shape[1] - 24]
    columns = np.nonzero(band)[1]
    return int(columns.max() - columns.min() + 1)


@pytest.mark.skipif(not HELVETICA, reason="ROOT's pixels here were measured in its Helvetica")
def test_a_title_is_drawn_a_size_bigger_on_a_pad_that_fills_its_canvas(tmp_path):
    """io/tree/tree201_histograms.C: ROOT draws this title 264 pixels wide on a pad filling a

    600x400 canvas and 208 on a third of a 600x1000 one. ``THistPainter``'s box is 1.2 times
    ``TLatex::GetYsize``, measured in a bare ``TLatex`` - bold font 62 - while the title is
    drawn in ``gStyle``'s regular 42. The bold face installed here is a pixel short above and
    below ROOT's own, and drawing that ink gave 236 and a picture under the similarity.
    """
    title = "hpx.GetRMS():hprof.GetMean()"
    ROOT.gStyle.SetOptStat(0)
    whole = ROOT.TCanvas("c201", "c201", 600, 400)
    ROOT.TH2F("hpxpy", title, 4, -4.0, 4.0, 4, -4.0, 4.0).Draw()
    assert _title_ink(whole, tmp_path / "whole.png") == 264
    divided = ROOT.TCanvas("d201", "d201", 600, 1000)
    divided.Divide(1, 3)
    divided.cd(1)
    ROOT.TH2F("hpxpy3", title, 4, -4.0, 4.0, 4, -4.0, 4.0).Draw()
    divided.cd(1).Update()
    assert _title_ink(divided, tmp_path / "divided.png") == 208

@pytest.mark.skipif(not HELVETICA, reason="ROOT's pixels here were measured in its Helvetica")
def test_a_formula_or_a_clamped_title_is_boxed_without_the_plain_one_s_leading(tmp_path):
    """roofit/roofit/rf710_roopoly and roofit/roostats/rs102_hypotestwithshapes: ROOT draws
    the formula title 170 pixels wide on a 400x400 canvas and the clamped one 434 on a
    700x500 canvas, and neither box has the plain title's two pixels of bold-face leading:
    a formula's scripts reach past any plain line, and a title ``PaintTitle`` clamps to 0.7
    of the pad is measured at ROOT's own size.
    """
    ROOT.gStyle.SetOptStat(0)
    formula = ROOT.TCanvas("c710", "c710", 400, 400)
    ROOT.TH2F("h710", "x^{4} - 5x^{3} + 5x^{2} + 5x - 6", 4, -4.0, 4.0, 4, -4.0, 4.0).Draw()
    assert _title_ink(formula, tmp_path / "formula.png") == 170
    clamped = ROOT.TCanvas("c102", "c102", 700, 500)
    title = "An example fit to the background-only model"
    ROOT.TH2F("h102", title, 4, -4.0, 4.0, 4, -4.0, 4.0).Draw()
    assert _title_ink(clamped, tmp_path / "clamped.png") == 434


def _boxed(hist, stat, fit=0, **style):
    """The stats box ``hist`` is painted with, and its lines."""
    for name, value in style.items():
        getattr(ROOT.gStyle, f"Set{name}")(value)
    ROOT.gStyle.SetOptStat(stat)
    ROOT.gStyle.SetOptFit(fit)
    canvas = ROOT.TCanvas("cb", "cb", 700, 500)
    hist.Draw()
    canvas.Update()
    box = hist.GetListOfFunctions().FindObject("stats")
    return box, [line.GetTitle() for line in box.GetListOfLines()]


def _live(name):
    """``gaussian()`` as a script's own ``TH1D``."""
    hist = ROOT.TH1D(name, "", 40, -4, 4)
    for x in np.random.default_rng(1).normal(size=200):
        hist.Fill(x)
    return hist


def _height_of(box):
    return round(box.GetY2NDC() - box.GetY1NDC(), 6)


def test_a_stats_box_is_as_tall_as_its_options_ask_and_says_a_range_by_its_bins():
    """The lines and heights are ROOT 6.40.04's of the same histogram."""
    h = ROOT.TH1D("h", "t", 4, 0, 4)
    for x in (0.5, 1.5, 1.5, 2.5, 2.5, 2.5, 3.5, -1, 7, 8):
        h.Fill(x)
    box, lines = _boxed(h, 222001111)
    assert lines[2:] == [
        "Mean  =  2.071", "Std Dev   = 0.9035", "Integral(w) =      7",
        "Skewness = -0.2135 #pm 0.9258", "Kurtosis = -0.7325 #pm  1.852",
    ]  # fmt: skip
    assert _height_of(box) == 0.4
    h.GetListOfFunctions().Remove(box)
    h.GetXaxis().SetRange(2, 3)
    _, lines = _boxed(h, 1001100)
    assert lines == [f"Mean  = {h.GetMean():6.4g}", f"Std Dev   = {h.GetStdDev():6.4g}",
                     "Integral =      5"]  # fmt: skip


def test_a_stats_box_takes_gstyles_formats_and_a_font_in_pixels_its_size():
    h = _live("ff")
    box, lines = _boxed(h, 1100, StatFormat="8.3f", StatFont=43, StatFontSize=14)
    assert lines[0] == f"Mean  = {h.GetMean():8.3f}"
    assert (box.members["fTextSize"], _height_of(box)) == (14, 0.08)  # quarters of fStatH
    box.SetStatFormat("4.1f")
    drawn = ROOT.gPad.GetCanvas()
    _elsewhere, _ = ROOT.TCanvas("elsewhere"), ROOT.gStyle.SetOptStat(11)
    drawn.Modified()
    drawn.Update()  # what the box says stands, once it is made, but in the current pad
    assert box.GetListOfLines()[0].GetTitle() == f"Mean  = {h.GetMean():4.1f}"


def test_the_fit_of_a_grid_is_given_a_boxs_height_more():
    h = ROOT.TH2D("g", "t", 2, 0, 2, 2, 0, 2)
    for x, y in ((0.5, 0.5), (1.5, 0.5), (1.5, 1.5)):
        h.Fill(x, y)
    fitted = Function("f", "pol1", range=(0.0, 2.0), parameters=[1.0, 0.0])
    fitted.fit_result = {"chi2": 0.0, "ndf": 1, "npfits": 3}
    h._xrd.functions.append(fitted)
    box, lines = _boxed(h, 11, 1)
    assert lines[2] == "#chi^{2} / ndf =      0 / 1" and _height_of(box) == 0.24


def test_a_stats_box_taken_out_of_the_functions_is_made_again_as_gstyle_then_says():
    h = _live("again")
    box, _ = _boxed(h, 11)
    drawn = ROOT.gPad.GetCanvas()
    _elsewhere, _ = ROOT.TCanvas("elsewhere"), ROOT.gStyle.SetOptStat(1111)
    drawn.Modified()
    drawn.Update()
    assert len(box.GetListOfLines()) == 2
    h.GetListOfFunctions().Remove(box)
    drawn.Modified()
    drawn.Update()
    other = h.GetListOfFunctions().FindObject("stats")
    assert other is not box and len(other.GetListOfLines()) == 4
