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
    ROOT.TCrown(0.5, 0.5, 0.1, 0.2).Draw()
    with pytest.raises(UnsupportedFeatureError, match="a pad holding a TCrown is not written"):
        canvas.Write()
    canvas.Clear()
    ROOT.TArc(0.5, 0.5, 0.2).Draw()
    refused = "a pad holding a TArc is not written: there is no description of that class to write"
    with pytest.raises(UnsupportedFeatureError, match=refused):
        canvas.Write()
    canvas.Clear()
    text = ROOT.TText(0.5, 0.5, "x")
    del text.members["fX"]
    text.Draw()
    with pytest.raises(UnsupportedFeatureError, match="its fX is not kept here"):
        canvas.Write()
    out.Close()
