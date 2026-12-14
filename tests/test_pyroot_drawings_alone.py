"""A drawing written to a file by itself, and read back as the drawing it was."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT

#: What each drawing is made by, and what ROOT 6.40.04's ``TBufferJSON::ToJSON(obj, 3)`` prints
#: of the one its own macro made alike, wrote to a file and read back.
DRAWINGS = {
    "TCrown": (
        lambda: ROOT.TCrown(0, 0, 1, 2),
        '"fLineColor":1,"fLineStyle":1,"fLineWidth":1,"fFillColor":0,"fFillStyle":1001,"fX1":0,'
        '"fY1":0,"fR1":1,"fR2":2,"fPhimin":0,"fPhimax":360,"fTheta":0,"fYXRatio":1}',
    ),
    "TArc": (
        lambda: ROOT.TArc(0, 0, 1),
        '"fLineColor":1,"fLineStyle":1,"fLineWidth":1,"fFillColor":0,"fFillStyle":1001,"fX1":0,'
        '"fY1":0,"fR1":1,"fR2":1,"fPhimin":0,"fPhimax":360,"fTheta":0}',
    ),
    "TMathText": (
        lambda: ROOT.TMathText(0, 0, "a"),
        '"fName":"","fTitle":"a","fTextAngle":0,"fTextSize":0.05,"fTextAlign":11,"fTextColor":1,'
        '"fTextFont":62,"fX":0,"fY":0,"fFillColor":0,"fFillStyle":1001}',
    ),
    "TAnnotation": (
        lambda: ROOT.TAnnotation(0, 0, 0, "a"),
        '"fName":"","fTitle":"a","fTextAngle":0,"fTextSize":0.05,"fTextAlign":11,"fTextColor":1,'
        '"fTextFont":62,"fX":0,"fY":0,"fLineColor":1,"fLineStyle":1,"fLineWidth":2,'
        '"fLimitFactorSize":3,"fOriginSize":0.04,"fZ":0}',
    ),
}


@pytest.fixture(autouse=True)
def _in_its_own_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def _through_a_file(drawing):
    out = ROOT.TFile("d.root", "RECREATE")
    assert drawing.Write("k") == 1
    out.Close()
    return ROOT.TFile("d.root").Get("k")


@pytest.mark.parametrize("classname", DRAWINGS)
def test_a_drawing_read_back_is_the_one_root_reads(classname):
    make, wanted = DRAWINGS[classname]
    back = _through_a_file(make())
    assert type(back) is getattr(ROOT, classname)
    front = f'{{"_typename":"{classname}","fUniqueID":0,"fBits":0,'
    assert str(ROOT.TBufferJSON.ToJSON(back, 3)) == front + wanted


def test_a_pave_comes_back_with_its_lines_and_where_it_was_placed():
    pave = ROOT.TPaveText(0.1, 0.2, 0.3, 0.4, "NDC")
    pave.AddText("hello").SetTextColor(2)
    back = _through_a_file(pave)
    (line,) = back.GetListOfLines()
    assert (line.ClassName(), line.GetTitle(), line.GetTextColor()) == ("TLatex", "hello", 2)
    assert (back.GetX1NDC(), back.GetY2NDC()) == (0.1, 0.4)
    in_units = _through_a_file(ROOT.TPaveText(1, 2, 3, 4))
    assert (in_units.GetX2(), in_units.GetX2NDC()) == (3.0, 0.0)


def test_a_stats_box_alone_points_back_at_no_histogram():
    assert _through_a_file(ROOT.TPaveStats(0.1, 0.1, 0.4, 0.4)).ClassName() == "TPaveStats"


def test_a_legend_comes_back_with_what_its_entries_stand_for():
    hist = ROOT.TH1F("h", "h", 2, 0, 1)
    legend = ROOT.TLegend(0.1, 0.1, 0.5, 0.5)
    legend.AddEntry(hist, "counts", "l")
    legend.AddEntry(None, "words", "")
    first, second = _through_a_file(legend).GetListOfPrimitives()
    assert (first.GetLabel(), first.GetOption(), first.GetObject().GetName()) == (
        "counts", "l", "h")  # fmt: skip
    assert (second.GetLabel(), second.GetObject()) == ("words", None)


def test_a_legends_entry_in_a_canvas_is_the_histogram_the_canvas_draws():
    """Written once, and pointed back to: ROOT reads the two as one object, and so does this."""
    out = ROOT.TFile("c.root", "RECREATE")
    canvas, hist = ROOT.TCanvas("c", "c"), ROOT.TH1F("h", "h", 2, 0, 1)
    hist.Draw()
    legend = ROOT.TLegend(0.1, 0.1, 0.5, 0.5)
    legend.AddEntry(hist, "counts", "l")
    legend.Draw()
    canvas.Write()
    out.Close()
    back = ROOT.TFile("c.root").Get("c")
    (entry,) = back.GetPrimitive("TPave").GetListOfPrimitives()
    assert entry.GetObject() is back.GetPrimitive("h")
