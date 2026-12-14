"""``TGraphStruct``, its nodes and its edges: as ROOT 6.40 has, draws and saves them."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import cint

DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def canvas():
    made = ROOT.TCanvas("c", "c", 800, 600)
    yield made
    made.Close()


def _pair():
    made = ROOT.TGraphStruct()
    one, other = made.AddNode("n0", 'A "a"'), made.AddNode("n1", "b")
    return made, one, other, made.AddEdge(one, other)


def test_a_macro_of_a_structure_says_what_root_says(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    cint.run(str(DATA / "graph_struct.C"))
    printed = [line for line in capsys.readouterr().out.splitlines() if line]
    assert printed == (DATA / "graph_struct-6.40.txt").read_text().splitlines()


def test_a_node_is_an_ellipse_with_its_title_across_it_and_an_edge_a_line_and_an_arrow():
    made, one, other, edge = _pair()
    assert edge.pieces() == []  # it is nowhere yet
    one.SetTextColor(2)
    one.SetFillColor(5)
    edge.SetLineColor(4)
    edge.SetLineWidth(3)
    made.Draw()
    (shape, _), (text, _) = one.pieces()
    assert [shape.members[m] for m in ("fX1", "fY1", "fR1", "fR2")] == [27, 90, 27, 18]
    assert (shape.GetFillColor(), text.GetTextColor(), text.GetTextAlign()) == (5, 2, 22)
    assert (text.GetTitle(), other.pieces()[1][0].GetTitle()) == ('A "a"', "b")
    (line, _), (arrow, option) = edge.pieces()
    assert (line.GetLineColor(), line.GetLineWidth()) == (4, 3)
    assert (arrow.GetLineWidth(), arrow.GetFillColor(), option) == (1, 4, "|>")


def test_a_structure_is_drawn_in_the_colours_its_nodes_and_edges_have(canvas, tmp_path):
    from matplotlib.image import imread

    made, one, other, edge = _pair()
    one.SetFillColor(ROOT.kRed)
    other.SetFillColor(ROOT.kGreen)
    edge.SetLineColor(ROOT.kBlue)
    made.Draw()
    canvas.SaveAs(str(tmp_path / "c.png"))
    seen = np.rint(imread(tmp_path / "c.png")[:, :, :3]).astype(int)
    rows = [np.nonzero((seen == ink).all(axis=2))[0].mean()
            for ink in ([1, 0, 0], [0, 0, 1], [0, 1, 0])]  # fmt: skip
    assert rows == sorted(rows)  # red above the blue arrow, which points down to green


def test_a_canvas_with_a_structure_is_saved_as_the_macro_root_writes(canvas, tmp_path):
    """Every line of it but for the node ROOT names ``9 x`` in C++, which no compiler takes."""
    made = ROOT.TGraphStruct()
    one, other = made.AddNode("n0", 'A "a"'), made.AddNode("9 x", "b")
    edge = made.AddEdge(one, other)
    one.SetTextColor(ROOT.kRed)
    one.SetFillColor(ROOT.kViolet - 9)
    one.SetFillStyle(3004)
    other.SetLineColor(ROOT.kBlue)
    other.SetLineStyle(2)
    other.SetLineWidth(3)
    other.SetTextFont(132)
    edge.SetLineColor(ROOT.kRed - 3)
    edge.SetLineStyle(2)
    edge.SetLineWidth(4)
    made.AddEdge(other, one)
    made.Draw()
    canvas.SaveAs(str(tmp_path / "again.C"))
    text = (tmp_path / "again.C").read_text()
    roots = (DATA / "graph_struct_saved-6.40.C").read_text().replace("9 x-", "graphnode1-")
    roots = roots.replace("*9 x ", "*graphnode1 ").replace(", 9 x", ", graphnode1")
    assert roots.replace("(9 x,", "(graphnode1,") in text
    ROOT.gROOT.Macro(str(tmp_path / "again.C"))
    drawn = [held.GetName() for held in ROOT.gPad.GetListOfPrimitives()]
    assert drawn == ["TGraphStruct", "n0", "9 x", "TGraphEdge", "TGraphEdge"]


def test_a_macro_finds_the_headers_of_the_classes_there_are_and_of_no_others(tmp_path, capsys):
    """``__has_include("TGraphStruct.h")``, which ROOT's gr016_struct.C asks before it draws."""
    macro = tmp_path / "has.C"
    macro.write_text("\n".join([
        "void has() {", "int found = 0;",
        '#if __has_include("TGraphStruct.h")', "found += 1;", "#endif",
        '#if __has_include("TNoSuchClass.h")', "found += 10;", "#endif",
        'printf("%d\\n", found);', "}",
    ]))  # fmt: skip
    cint.run(str(macro))
    assert capsys.readouterr().out == "1\n"
