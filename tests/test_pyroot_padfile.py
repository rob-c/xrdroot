"""A canvas written to a file and read back: ``TCanvas::Write`` and ``TPad::Write``.

``tree143_drawsparse.C`` writes a canvas of two pads - parallel coordinates in one, a lego
of a ``TH3D`` in the other - and ROOT 6.40.04 reads the file this writes back and draws it;
these tests read it back here, where every record is laid out by the descriptions harvested
from ``tests/data/parallel-canvas-6.40.root``.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.canvas.model import lookup
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.graphics import hook
from xrdroot.pyroot.graphics.padfile import _block, _entry_list, _parallel


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    for _ in fresh(tmp_path):
        hook.install()  # what the session's first draw does: pads get what is drawn
        yield


def _canvas() -> ROOT.TCanvas:
    """A canvas like the tutorial's: parallel coordinates with a selection of two ranges,
    and a lego."""
    tuple_ = ROOT.TNtuple("nt", "points", "a:b:c")
    for i in range(12):
        tuple_.Fill(i % 4, i * 0.5, (i * 7) % 5)
    canvas = ROOT.TCanvas("c", "two pads")
    canvas.Divide(2)
    canvas.cd(1)
    tuple_.Draw("a:b:c", "b > 1", "para")
    para = ROOT.gPad.GetListOfPrimitives().FindObject("ParaCoord")
    para.AddSelection("picked")
    first, second = list(para.GetVarList())[:2]
    first.AddRange(ROOT.TParallelCoordRange(first, 1.0, 2.0))
    second.AddRange(ROOT.TParallelCoordRange(second, 2.0, 4.0))
    canvas.cd(2)
    cube = ROOT.TH3D("h3", "a cube", 3, 0.0, 1.0, 3, 0.0, 1.0, 3, 0.0, 1.0)
    cube.Fill(0.5, 0.5, 0.5)
    cube.Draw("lego1")
    return canvas


def test_a_canvas_is_written_with_its_pads_and_what_each_draws():
    out = ROOT.TFile("canvas.root", "RECREATE")
    canvas = _canvas()
    assert canvas.Write() == 1
    out.Close()
    with xrdroot.open_root("canvas.root") as file:
        read = file["c"]
        pads = {pad.name: pad for pad in read.walk()}
        drawn = [(getattr(obj, "classname", ""), option) for obj, option in pads["c_1"].primitives]
        para = pads["c_1"].primitives[1][0]
        expect(
            ((read.width, read.height), (696, 472)),
            (sorted(pads), ["c", "c_1", "c_2"]),
            (drawn, [("TFrame", ""), ("TParallelCoord", ""), ("TPaveText", "br")]),
            ([obj.name for obj, _ in pads["c_2"].primitives], ["h3"]),
            ((para["fNvar"], para["fNentries"], para["fTreeName"]), (3, 9, "nt")),
            (para["fCurrentEntries"]["fN"], 9),  # the entries b > 1 keeps: 3 to 11
            (len(para["fSelectList"]), 2),
        )
        block = para["fInitEntries"]["fBlocks"][0]
        assert block["fIndices"][0] == 0b111111111000  # entries 3 to 11, a bit each


def test_a_candle_chart_is_written_with_its_bits_quartiles_and_scale():
    """The bits are the ones ROOT 6.40.04 gives its own: upright, one scale, candles."""
    tuple_ = ROOT.TNtuple("nt", "points", "a:b:c:d")
    for i in range(21):
        tuple_.Fill(i, 21 - i, i % 2, 7)
    out = ROOT.TFile("candle.root", "RECREATE")
    canvas = ROOT.TCanvas("c", "candles")
    tuple_.Draw("a:b:c:d", "", "candle")
    canvas.Write()
    out.Close()
    made = _parallel(canvas.GetListOfPrimitives().FindObject("ParaCoord"), {}).members
    assert made["TNamed"]["fBits"] & 0x3EC000 == 1589248
    assert made["fVarList"].members[1].members["TNamed"]["fBits"] & 0x1C000 == 98304
    with xrdroot.open_root("candle.root") as file:
        _, (para, _), _, (axis, _) = file["c"].primitives
        b = para["fVarList"][1]
        expect(
            ((axis.classname, axis["fWmin"], axis["fWmax"]), ("TGaxis", 0.0, 21.0)),
            ([b["fQua1"], b["fMed"], b["fQua3"]], [6.0, 11.0, 16.0]),
        )


def test_an_axis_with_a_label_of_its_own_is_not_written():
    out = ROOT.TFile("axis.root", "RECREATE")
    canvas = ROOT.TCanvas("c", "c")
    axis = ROOT.TGaxis(0.1, 0.1, 0.9, 0.1, 0.0, 1.0)
    axis.ChangeLabel(1, -1, 0.0)
    canvas.add(axis, "")
    with pytest.raises(UnsupportedFeatureError, match="fNModLabs"):
        canvas.Write()
    out.Close()


def test_a_pad_is_written_alone_and_read_back_as_a_pad():
    out = ROOT.TFile("pad.root", "RECREATE")
    canvas = _canvas()
    assert canvas.GetPad(2).Write("lego") == 1
    out.Close()
    with xrdroot.open_root("pad.root") as file:
        assert file.key("lego").classname == "TPad"
        assert [obj.name for obj, _ in file["lego"].primitives] == ["h3"]


def test_one_set_of_parallel_coordinates_drawn_twice_is_written_once():
    out = ROOT.TFile("twice.root", "RECREATE")
    canvas = _canvas()
    para = canvas.GetPad(1).GetListOfPrimitives().FindObject("ParaCoord")
    canvas.GetPad(2).Add(para)
    canvas.members["fWindowWidth"] = 0  # no window: the real size is the width's
    canvas.Write()
    out.Close()
    with xrdroot.open_root("twice.root") as file:
        drawn = [getattr(obj, "classname", "") for obj, _ in file["c"].pads[1].primitives]
        assert drawn == ["TH3D", "TParallelCoord"]


def test_parallel_coordinates_of_no_tree_have_no_tree_to_name():
    out = ROOT.TFile("notree.root", "RECREATE")
    canvas = ROOT.TCanvas("c", "c")
    para = ROOT.TParallelCoord(3)
    para.AddVariable(np.array([1.0, 2.0, 3.0]), "x")
    para.Draw()
    canvas.Write()
    out.Close()
    with xrdroot.open_root("notree.root") as file:
        written = file["c"].primitives[1][0]
        assert (written["fTreeName"], written["fInitEntries"]["fFileName"]) == ("", "")


def test_an_entry_list_is_a_block_of_bits_for_each_64000_entries_as_root_keeps_them():
    """``TEntryList::Enter`` makes a block for every 64000 entries and turns each it leaves
    behind into a list of its entries when it holds fewer than 4000."""
    listed = _entry_list([5, 9, 70_000], None, None)
    first, last = listed.members["fBlocks"].members
    expect(
        ((first.members["fType"], first.members["fIndices"].tolist()), (1, [5, 9])),
        ((last.members["fType"], last.members["fN"], last.members["fNPassed"]), (0, 4000, 1)),
        (listed.members["fN"], 3),
    )
    assert _entry_list([], None, None).members["fNBlocks"] == 0
    assert _block(np.array([0, 17]), last=True).members["fIndices"][:2].tolist() == [1, 2]


def test_a_pad_holding_what_has_no_description_is_refused_by_name():
    out = ROOT.TFile("refused.root", "RECREATE")
    canvas = ROOT.TCanvas("c", "c")
    ROOT.TCurlyLine(0.1, 0.1, 0.9, 0.9).Draw()
    with pytest.raises(UnsupportedFeatureError, match="a pad holding a TPolyLine is not written"):
        canvas.Write()
    canvas.Clear()
    ROOT.TPaletteAxis().Draw()
    refused = "a pad holding a TPaletteAxis is not written: there is no description of that class"
    with pytest.raises(UnsupportedFeatureError, match=refused):
        canvas.Write()
    canvas.Clear()
    text = ROOT.TText(0.5, 0.5, "x")
    del text.members["fX"]
    text.Draw()
    with pytest.raises(UnsupportedFeatureError, match="its fX is not kept here"):
        canvas.Write()
    out.Close()


def _curve() -> ROOT.TH1F:
    """The squares of one to ten: ROOT 6.40.04's numbers below are of this, drawn."""
    made = ROOT.TH1F("h", "one", 10, 1, 11)
    for i in range(1, 11):
        made.SetBinContent(i, i * i)
    return made


def _read(*pads):
    """Each pad written into one file, and its members as they are read back."""
    out = ROOT.TFile("pads.root", "RECREATE")
    for pad in pads:
        pad.Write()
    out.Close()
    with xrdroot.open_root("pads.root") as file:
        return [file[pad.GetName()] for pad in pads]


def _kinds(pad) -> list[str]:
    return [getattr(obj, "classname", "") for obj, _ in pad.primitives]


RANGE = ("fX1", "fY1", "fX2", "fY2", "fUxmin", "fUymin", "fUxmax", "fUymax")


def test_a_painted_pad_is_written_with_its_frame_its_title_and_the_range_they_are_in():
    canvas, hist, line = ROOT.TCanvas("c", "c"), _curve(), ROOT.TLine(2, 10, 8, 50)
    hist.Draw()
    canvas.Update()
    line.Draw()  # after the title was made, so after it in ROOT's list
    (read,) = _read(canvas)
    frame, _, title, _ = (obj for obj, _ in read.primitives)
    range_ = [-0.25, -13.125, 12.25, 118.125, 1.0, 0.0, 11.0, 105.0]
    assert _kinds(read) == ["TFrame", "TH1F", "TPaveText", "TLine"]
    assert [lookup(read, name) for name in RANGE] == pytest.approx(range_)
    assert [frame[name] for name in RANGE[:4]] == pytest.approx([1.0, 0.0, 11.0, 105.0])
    assert title["fX1"] == pytest.approx(-0.25 + 12.5 * title["fX1NDC"])
    assert title["fY2"] == pytest.approx(-13.125 + 131.25 * 0.995)


def test_a_pad_that_is_not_painted_is_written_as_it_is():
    canvas, hist = ROOT.TCanvas("c", "c"), _curve()
    hist.Draw()
    bare, line = ROOT.TCanvas("bare", "bare"), ROOT.TLine(1, 1, 8, 8)
    bare.Range(0, 0, 10, 20)
    line.Draw()
    bare.Update()
    drawn, ranged = _read(canvas, bare)
    assert _kinds(drawn) == ["TH1F"] and _kinds(ranged) == ["TLine"]
    assert [lookup(drawn, name) for name in RANGE] == [0.0, 0.0, 1.0, 1.0] * 2
    assert [lookup(ranged, name) for name in RANGE] == [0.0, 0.0, 10.0, 20.0] * 2


def test_a_stats_box_is_written_among_its_histograms_functions_once_for_every_pad():
    canvas, hist = ROOT.TCanvas("c", "c"), _curve()
    canvas.Divide(2, 1)
    for number in (1, 2):
        canvas.cd(number)
        hist.Draw()
        ROOT.gPad.Update()
    (read,) = _read(canvas)
    held = [obj for pad, _ in read.primitives for obj, _ in pad.primitives
            if getattr(obj, "classname", "") == "TH1F"]  # fmt: skip
    assert held[0] is held[1]
    assert [one.classname for one in held[0].functions] == ["TPaveStats"]
    assert hist._xrd.functions == []  # the box is the file's: here it is no fit


def test_a_pad_lists_its_frame_first_and_finds_a_stats_box_it_does_not_list():
    canvas, hist = ROOT.TCanvas("c", "c"), _curve()
    hist.Draw()
    canvas.Update()
    listed = [obj.ClassName() for obj in canvas.GetListOfPrimitives()]
    assert listed == ["TFrame", "TH1F", "TPaveText"]
    assert canvas.FindObject("TFrame") is canvas.GetFrame()
    assert canvas.GetPrimitive("stats") is hist.GetListOfFunctions().FindObject("stats")
    flat = ROOT.TH2F("h2", "two", 2, 0, 2, 2, 0, 2)
    flat.Fill(0.5, 0.5)
    flat.Draw("lego")
    canvas.Update()
    assert "TFrame" not in [obj.ClassName() for obj in canvas.GetListOfPrimitives()]


def test_a_title_a_pad_draws_itself_is_not_listed_twice():
    canvas, hist = ROOT.TCanvas("c", "c"), _curve()
    hist.Draw()
    canvas.Update()
    title = canvas.GetPrimitive("title")
    title.Draw()
    assert [obj.ClassName() for obj in canvas.GetListOfPrimitives()].count("TPaveText") == 1


def _own_title(*lines):
    """A histogram drawn under a ``title`` pave of the macro's own, and the pave."""
    canvas, hist = ROOT.TCanvas("c", "c", 700, 500), _curve()
    hist.Draw()
    pave = ROOT.TPaveText(0.1, 0.9, 0.3, 0.99, "blNDC")
    pave.SetName("title")
    for line in lines:
        pave.AddText(line)
    pave.Draw()
    return canvas, hist, pave


def test_a_title_pave_of_the_macros_own_is_given_the_title_in_its_first_line():
    """The widths ROOT 6.40.04 gives it: its own the first time, then what the title needs."""
    canvas, hist, pave = _own_title("mine", "and more")
    hist.SetTitle("a long title for it")
    canvas.Update()
    assert [pave.GetLine(at).GetTitle() for at in (0, 1)] == ["a long title for it", "and more"]
    assert pave.GetX2NDC() == pytest.approx(0.3)
    canvas.Update()
    assert pave.GetX2NDC() == pytest.approx(0.3)
    hist.SetTitle("a considerably longer title for it")
    canvas.Update()
    assert pave.GetX2NDC() == pytest.approx(0.632931, abs=0.002)
    assert [obj.ClassName() for obj in canvas.GetListOfPrimitives()].count("TPaveText") == 1


def test_an_empty_title_pave_is_how_a_pad_is_drawn_without_a_title():
    """As ``palettes.C`` draws its own in its place."""
    canvas, _hist, pave = _own_title()
    canvas.Update()
    assert canvas.GetPrimitive("title") is pave and pave.GetLine(0) is None


def test_a_style_with_no_titles_takes_the_macros_title_pave_away():
    canvas, _hist, _pave = _own_title("mine")
    ROOT.gStyle.SetOptTitle(0)
    try:
        canvas.Update()
    finally:
        ROOT.gStyle.SetOptTitle(1)
    assert canvas.GetPrimitive("title") is None


def test_a_histogram_told_to_have_no_title_leaves_the_macros_pave_as_it_is():
    canvas, hist, pave = _own_title("mine")
    hist.SetBit(ROOT.TH1.kNoTitle)
    canvas.Update()
    assert canvas.GetPrimitive("title") is pave and pave.GetLine(0).GetTitle() == "mine"
