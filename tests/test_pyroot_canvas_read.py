"""A canvas read from a file is a ``TCanvas`` again: drawn into, searched, saved, written."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


@pytest.fixture(autouse=True)
def _in_its_own_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def _canvas():
    canvas = ROOT.TCanvas("c", "a title", 400, 300)
    canvas.SetLogy()
    hist = ROOT.TH1F("h", "h", 4, 0, 1)
    hist.Fill(0.3, 7)
    hist.Draw("hist")
    legend = ROOT.TLegend(0.2, 0.6, 0.5, 0.8)
    legend.AddEntry(hist, "counts", "l")
    legend.Draw()
    return canvas


def _through_a_file(canvas, name="c.root"):
    out = ROOT.TFile(name, "RECREATE")
    canvas.Write("c")
    out.Close()
    return ROOT.TFile(name)


def test_a_canvas_read_is_current_and_listed_only_once_it_is_drawn():
    """The order ROOT 6.40.04 has it in: ``gPad`` from ``Get`` on, a canvas of ``gROOT``'s
    from ``Draw``."""
    made = _canvas()
    back = _through_a_file(made)
    made.Close()
    before = ROOT.gROOT.GetListOfCanvases().GetSize()
    canvas = back.Get("c")
    assert ROOT.gPad.GetName() == "c"
    assert ROOT.gROOT.GetListOfCanvases().GetSize() == before
    canvas.Draw()
    canvas.Draw()
    assert ROOT.gROOT.GetListOfCanvases().FindObject("c") is canvas


def test_what_a_canvas_read_draws_is_found_and_drawn_over():
    canvas = _through_a_file(_canvas()).Get("c")
    assert type(canvas) is ROOT.TCanvas
    assert (canvas.GetTitle(), canvas.GetWw(), canvas.GetWh()) == ("a title", 396, 272)
    assert canvas.GetLogy() == 1
    hist = canvas.GetPrimitive("h")
    assert (type(hist), hist.GetEntries()) == (ROOT.TH1F, 1.0)
    (entry,) = canvas.GetPrimitive("TPave").GetListOfPrimitives()
    assert entry.GetObject() is hist
    canvas.cd()
    ROOT.TLine(0, 0, 1, 1).Draw()
    assert [each.ClassName() for each in canvas.GetListOfPrimitives()] == [
        "TH1F", "TLegend", "TLine"]  # fmt: skip


def test_a_canvas_read_and_written_again_makes_the_same_picture(tmp_path):
    canvas = _canvas()
    canvas.SaveAs("first.png")
    once = _through_a_file(canvas).Get("c")
    once.SaveAs("second.png")
    twice = _through_a_file(once, "again.root").Get("c")
    twice.SaveAs("third.png")
    first, second, third = ((tmp_path / f"{n}.png").read_bytes()
                            for n in ("first", "second", "third"))  # fmt: skip
    assert first == second == third


def test_a_canvas_comes_back_from_the_file_it_is_being_written_to():
    """What ``roottest/root/io/pointers/restoreCanvas.C`` does, with a ``TMemFile``."""
    out = ROOT.TMemFile("held.root", "NEW")
    out.WriteTObject(_canvas())
    back = out.Get("c")
    assert type(back) is ROOT.TCanvas
    assert [type(each) for each in back.GetListOfPrimitives()] == [ROOT.TH1F, ROOT.TLegend]


def test_a_divided_canvas_comes_back_with_its_pads_and_their_numbers():
    canvas = ROOT.TCanvas("c", "c")
    canvas.Divide(2, 1)
    canvas.cd(2)
    ROOT.TH1F("inner", "", 2, 0, 1).Draw()
    back = _through_a_file(canvas).Get("c")
    second = back.cd(2)
    assert (second.GetName(), second.GetMother() is back) == ("c_2", True)
    assert second.GetPrimitive("inner").GetNbinsX() == 2


def test_the_colours_a_canvas_was_saved_with_become_the_sessions():
    from types import SimpleNamespace

    from xrdroot.pyroot.graphics.padread import _coloured

    colour = SimpleNamespace(members={
        "TNamed": {"fName": "mine", "fTitle": ""},
        "fNumber": 1500, "fRed": 0.25, "fGreen": 0.5, "fBlue": 0.75, "fAlpha": 1.0,
    })  # fmt: skip
    _coloured(SimpleNamespace(colors=[[colour]]))
    made = ROOT.gROOT.GetColor(1500)
    assert (made.GetName(), made.GetRed(), made.GetBlue()) == ("mine", 0.25, 0.75)
