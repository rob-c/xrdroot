"""``TParallelCoord``, ``TSpider`` and ``TGL5DDataSet``: the pictures of four variables and more.

What each draws is what ROOT 6.40.04's ``TParallelCoord::Paint``, ``TParallelCoordVar::Paint``
and ``TSpider::Paint`` paint, their arithmetic followed here; the pictures themselves are the
tutorial harness's (``tree140`` to ``tree142``, ``tree502``).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.graphics import parallel, parallelcandle, spider


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def ntuple(rows=20):
    """``a`` counts up, ``b`` down, ``c`` is every other one and ``d`` is constant."""
    made = ROOT.TNtuple("nt", "nt", "a:b:c:d")
    for i in range(rows):
        made.Fill(i, rows - i, i % 2, 7)
    return made


def para(option="para", rows=20, text="a:b:c:d", selection=""):
    tree = ntuple(rows)
    ROOT.TCanvas("c1", "c1", 700, 500)
    selected = tree.Draw(text, selection, option)
    return selected, ROOT.gPad.GetListOfPrimitives().FindObject("ParaCoord")


def kinds(made):
    return [type(obj).__name__ for obj, _ in made]


def test_a_para_draw_is_an_axis_a_variable_across_the_frame_and_a_line_an_entry():
    selected, made = para()
    pieces = made.pieces()
    first = pieces[0][0]
    expect(
        ((selected, made.GetName(), made.GetTitle()), (20, "ParaCoord", "a:b:c:d")),
        ([var.GetName() for var in made.GetVarList()], ["a", "b", "c", "d"]),
        ((made.GetNvar(), made.GetNentries(), made.GetTree() is not None), (4, 20, True)),
        (kinds(pieces[:20]), ["TPolyLine"] * 20),
        (made.frame, pytest.approx((0.2, 0.1, 0.8, 0.9))),  # a gap's width each side
        ([var.GetX() for var in made.GetVarList()], pytest.approx([0.2, 0.4, 0.6, 0.8])),
        (list(first.GetX()), pytest.approx([0.2, 0.4, 0.6, 0.8])),
        (list(first.GetY()), pytest.approx([0.1, 0.9, 0.1, 0.5])),  # d is constant: midway
        # ROOT 6.40's pad holds a frame first, then the coordinates, then the title's pave
        ([obj.ClassName() for obj in ROOT.gPad.GetListOfPrimitives()],
         ["TFrame", "TParallelCoord", "TPaveText"]),
    )


def test_an_axis_spans_its_variables_values_and_counts_them():
    _, made = para()
    a = made.GetVarList().FindObject("a")
    expect(
        ((a.GetCurrentMin(), a.GetCurrentMax(), a.GetMean()), (0.0, 19.0, 9.5)),
        ((a.GetMinInit(), a.GetMaxInit(), a.GetNentries()), (0.0, 19.0, 20)),
        ((a.histogram().sum(), a.GetParallel() is made, a.GetVert()), (20, True, True)),
        ((a.GetY(), list(a.GetValues()[:2])), (0.1, [0.0, 1.0])),
    )


def test_an_axis_paints_bars_a_coloured_body_and_its_three_labels():
    _, made = para()
    b = made.GetVarList().At(1)
    painted = b.pieces()
    assert kinds(painted) == ["TBox"] * 100 + ["TLine"] * 100 + ["TLatex"] * 3
    box, option = painted[1]
    assert option == "l" and box.GetFillStyle() == 3001 and box.GetFillColor() == 809
    texts = [obj.GetTitle() for obj, _ in painted[-3:]]
    assert texts == ["b", "20", "1"]
    b.SetHistogramHeight(0)
    b.SetHistogramLineWidth(0)
    assert kinds(b.pieces()) == ["TLine"] + ["TLatex"] * 3
    b.SetHistogramBinning(0)
    assert kinds(b.pieces()) == ["TLatex"] * 3
    b.SetHistogramBinning(-1)
    assert (b.GetHistBinning(), b.GetHistogramHeight(), b.GetHistLineWidth()) == (0, 0.0, 0)
    flat = made.GetVarList().At(3)  # every value in one bin: the rest are the emptiest
    palette = ROOT.gStyle.GetColorPalette
    ends = {palette(0), palette(ROOT.gStyle.GetNumberOfColors() - 1)}
    assert {obj.GetLineColor() for obj, _ in flat._body()} == ends
    flat.SetHistogramBinning(1)  # one bin: none fuller than another
    assert [obj.GetLineColor() for obj, _ in flat._body()] == [palette(0)]


def ranged():
    """A parallel coordinates draw with ``a`` cut to 2..5 in violet and 15..30 in blue."""
    _, made = para()
    a = made.GetVarList().FindObject("a")
    a.AddRange(ROOT.TParallelCoordRange(a, 2, 5))
    made.GetCurrentSelection().SetLineColor(ROOT.kViolet)
    made.AddSelection("big")
    a.AddRange(ROOT.TParallelCoordRange(a, 15, 30))
    made.GetVarList().FindObject("b").AddRange()  # the whole axis
    return made, a


def test_ranges_make_a_selection_whose_entries_are_drawn_again_in_its_colour():
    made, a = ranged()
    first, b = made.GetSelectList().At(0), made.GetVarList().FindObject("b")
    entries = [obj for obj, option in made.pieces()
               if type(obj).__name__ == "TPolyLine" and obj.GetN() == 4 and not option]  # fmt: skip
    expect(
        ((first.GetName(), first.GetTitle(), first.GetSize()),
         ("TParallelCoordSelect", "Selection", 1)),
        ([a.Eval(i, first) for i in (1, 3)], [False, True]),
        (a.Eval(3, made.GetSelection("big")), False),
        (b.Eval(3, first), True),  # no range of b in that selection
        (len(entries), 20 + 4 + 5),  # every entry, then 2..5 in violet and 15..19 in blue
        (entries[20].GetLineColor(), ROOT.kViolet),
    )  # fmt: skip


def test_a_range_paints_its_sliders_and_says_what_it_holds():
    made, a = ranged()
    first, rng = made.GetSelectList().At(0), a.GetRanges().At(0)
    sliders = rng.pieces()
    expect(
        ([option for _, option in sliders], ["f", "f", "", "f", "f", ""]),
        (a.GetRanges().At(1).pieces()[3:], []),  # 30 is past the axis' end
        ((rng.GetMin(), rng.GetMax(), rng.GetVar() is a, rng.IsIn(4), rng.IsIn(6)),
         (2.0, 5.0, True, True, False)),
    )  # fmt: skip
    rng.SetMin(1)
    rng.SetMax(3)
    first.SetShowRanges(False)
    first.SetActivated(False)
    expect(
        ((rng.GetMin(), rng.GetMax()), (1.0, 3.0)),
        (rng.pieces(), []),
        ((first.drawn(), first.Contains(rng), first.Contains(a)), (False, True, False)),
    )


def test_selections_are_chosen_by_title_or_object_and_deleted():
    _, made = para()
    made.AddSelection("one")
    made.AddSelection("two")
    chosen, missing = made.SetCurrentSelection("one"), made.SetCurrentSelection("none")
    current = made.GetCurrentSelection().GetTitle()
    made.DeleteSelection(made.GetCurrentSelection())
    after = made.GetCurrentSelection().GetTitle()
    made.GetSelection("two").SetTitle("deux")
    expect(
        ((chosen.GetTitle(), missing, current, after), ("one", None, "one", "Selection")),
        (made.GetSelection("deux") is not None, True),
    )


def test_with_no_selection_left_a_range_has_none_to_join():
    _, made = para()
    for sel in list(made.GetSelectList()):
        made.DeleteSelection(sel)
    a = made.GetVarList().At(0)
    a.AddRange()  # ROOT's error: there is no selection to add it to
    loose = ROOT.TParallelCoordRange(a, 1, 2)
    nothing = made.GetCurrentSelection()
    made.AddSelection("again")
    made._current = None
    expect(
        ((nothing, a.GetRanges().GetSize(), loose.GetSelection()), (None, 0, None)),
        (made.GetCurrentSelection().GetTitle(), "again"),
    )


def test_variables_are_added_by_expression_or_values_and_taken_out_again(capsys):
    _, made = para()
    made.AddVariable("a*2")
    made.AddVariable("a:b")
    made.AddVariable(np.arange(20.0), "values")
    assert [var.GetName() for var in made.GetVarList()][-2:] == ["a*2", "values"]
    assert list(made.GetVariable("a*2")[:3]) == [0.0, 2.0, 4.0]
    assert made.GetVariable(0)[1] == 1.0 and made.GetVariable("nothing") is None
    assert "Only a single variable can be added at a time" in capsys.readouterr().err
    a = made.GetVarList().At(0)
    a.AddRange()
    assert made.RemoveVariable("a") and not made.RemoveVariable("a")
    assert made.GetCurrentSelection().GetSize() == 0
    alone = parallel.TParallelCoord(5)
    alone.AddVariable("x")  # no tree to draw it from
    alone.AddVariable(np.arange(5.0), "x")
    alone._place()
    assert alone.GetVarList().At(0).GetX() == 0.5
    assert kinds(alone.pieces()) == ["TBox"] * 100 + ["TLine"] * 100 + ["TLatex"] * 3
    none = parallel.TParallelCoordVar([], "none", 0, parallel.TParallelCoord(0))
    assert (none.GetCurrentMin(), none.GetCurrentMax(), none.GetMean()) == (0.0, 0.0, 0.0)


def test_the_entries_drawn_are_chosen_and_dotted_and_the_axes_rescaled():
    _, made = para()
    made.SetCurrentFirst(5)
    made.SetCurrentN(10)
    made.SetCurrentFirst(-1)
    made.SetCurrentN(99)
    assert (made.GetCurrentFirst(), made.GetCurrentN()) == (5, 10)
    made.SetCurrentFirst(15)
    assert made.GetCurrentN() == 5
    made.SetDotsSpacing(5)
    assert made.GetDotsSpacing() == 5 and ROOT.gStyle.GetLineStyleString(11) == "4 40"
    assert made.pieces()[0][0].GetLineStyle() == 11
    made.SetDotsSpacing(0)
    a = made.GetVarList().At(0)
    a.SetCurrentLimits(10, 0)
    a.SetCurrentMin(-10)
    a.SetCurrentMax(30)
    assert (a.GetCurrentMin(), a.GetCurrentMax()) == (-10.0, 30.0)
    assert a.place_of(0.0)[1] == pytest.approx(0.1 + 0.8 * 10 / 40)
    made.SetAxisHistogramHeight(0.2)
    made.SetAxisHistogramBinning(10)
    made.SetAxisHistogramLineWidth(3)
    made.SetLiveRangesUpdate(True)
    assert (a.GetHistogramHeight(), a.GetHistBinning(), a.GetHistLineWidth()) == (0.2, 10, 3)
    made.SetVertDisplay(True)
    made.SetCandleChart(False)
    made.SetGlobalScale(False)
    made.SetGlobalLogScale(False)
    a.SetLogScale(False)


@pytest.mark.parametrize(
    "call",
    [lambda m: m.SetVertDisplay(False), lambda m: m.SetGlobalLogScale(True),
     lambda m: m.GetVarList().At(0).SetLogScale(True)],
)  # fmt: skip
def test_what_parallel_coordinates_are_not_drawn_with_is_refused(call):
    _, made = para()
    with pytest.raises(UnsupportedFeatureError, match=r"vertical axes|logarithm"):
        call(made)


def test_a_para_draw_of_two_variables_with_a_selection_titles_itself_by_both(tmp_path):
    selected, made = para(text="a:b", selection="a>4")
    assert (selected, made.GetTitle(), made.GetNentries()) == (15, "a:b{a>4}", 15)
    ROOT.gPad.SaveAs(str(tmp_path / "para.png"))
    assert (tmp_path / "para.png").stat().st_size > 0
    one = parallel.TParallelCoord(ntuple(), 20)
    one.AddVariable("a")
    one._place()
    assert "TPolyLine" not in kinds(one.pieces())  # an axis alone: no lines between axes


def test_a_candle_draw_is_a_box_plot_of_each_variable_on_one_scale():
    """``TParallelCoordVar::PaintBoxPlot``: on 2000 entries the picture is ROOT's to the pixel,
    its text and its bars' hatching apart."""
    _, made = para("candle", rows=21)
    b = made.GetVarList().At(1)  # 1 to 21, on an axis from 0 to 21: 0.1 + 0.8 * b / 21
    pieces = b.pieces()[-8:-1]
    least, most, low, high, box, middle, mean = [piece for piece, _ in pieces]
    at = {value: pytest.approx(0.1 + 0.8 * value / 21) for value in (1, 6, 11, 16, 21)}
    expect(
        ([obj.ClassName() for obj in ROOT.gPad.GetListOfPrimitives()],
         ["TFrame", "TParallelCoord", "TPaveText", "TGaxis"]),
        ((made.GetGlobalMin(), made.GetGlobalMax()), (0.0, 21.0)),
        ("TPolyLine" in kinds(made.pieces()), False),
        ([least.GetY1(), most.GetY1()], [at[1], at[21]]),
        ([low.GetY2(), high.GetY1(), middle.GetY1(), mean.GetY()],
         [at[6], at[16], at[11], at[11]]),
        ((box.GetX2() - box.GetX1(), mean.GetMarkerStyle()), (pytest.approx(0.06), 24)),
        (kinds(b.pieces()[-1:]), ["TLatex"]),  # its name; the one scale says the rest
    )  # fmt: skip


def test_a_candle_chart_goes_back_to_lines_on_the_scale_it_had():
    _, made = para()
    made.SetGlobalScale(True)
    assert ROOT.gPad.GetListOfPrimitives().GetSize() == 4
    made.SetCandleChart(True)
    assert ROOT.gPad.GetListOfPrimitives().GetSize() == 4
    made.SetCandleChart(False)
    expect(
        (ROOT.gPad.GetListOfPrimitives().GetSize(), 3),
        (kinds(made.pieces()).count("TPolyLine"), 20),
        (made.GetVarList().At(0).GetCurrentMax(), 20.0),
    )


def test_a_candle_of_some_entries_leaves_out_what_is_under_the_axis():
    _, made = para("candle")
    a = made.GetVarList().At(0)
    made.SetCurrentN(10)
    assert parallelcandle.quartiles(a).tolist() == [2.25, 4.5, 6.75]
    a.SetCurrentMin(5)
    assert parallelcandle.quartiles(a).tolist() == [6.0, 7.0, 8.0]
    a.SetCurrentMin(50)
    assert parallelcandle.quartiles(a).tolist() == [0.0, 0.0, 0.0]


def test_coordinates_no_pad_holds_yet_take_one_scale_without_drawing_it():
    ROOT.gROOT.CloseFiles()
    made = parallel.TParallelCoord(ntuple(), 20)
    made.AddVariable("a")
    made.AddVariable("d")
    made.SetGlobalScale(True)
    assert [var.GetCurrentMax() for var in made.GetVarList()] == [19.0, 19.0]


def test_a_draw_of_many_variables_is_refused_without_a_picture_to_draw_them_as():
    tree = ntuple()
    assert tree.Draw("a:b:c:d", "a<3", "goff") == 3
    with pytest.raises(UnsupportedFeatureError, match="a picture of them"):
        tree.Draw("a:b:c:d:a", "", "")
    with pytest.raises(UnsupportedFeatureError, match="a picture of them"):
        tree.Draw("a:b:c:d", "", "gl5d")  # gl5d is of five variables


def test_a_gl5d_draw_keeps_five_variables_and_paints_nothing(capsys, tmp_path):
    tree = ntuple()
    ROOT.TCanvas("c5", "c5", 700, 500)
    assert tree.Draw("a:b:c:d:a", "a<5", "gl5d") == 5
    made = ROOT.gPad.GetListOfPrimitives().At(0)
    assert (made.ClassName(), made.GetNP(), made.pieces()) == ("TGL5DDataSet", 5, [])
    assert "Info in <TGL5DDataSet::TGL5DDataSet>: Number of selected rows: 5" in (
        capsys.readouterr().err
    )
    assert ROOT.TGL5DDataSet().GetNP() == 0
    ROOT.gPad.SaveAs(str(tmp_path / "gl5d.png"))
    from PIL import Image

    assert set(np.asarray(Image.open(tmp_path / "gl5d.png").convert("L")).ravel()) == {255}


def test_a_spider_view_draws_an_entry_a_pad_its_polygon_over_the_averages(tmp_path):
    tree = ntuple()
    canvas = ROOT.TCanvas("c1", "c1", 700, 700)
    view = ROOT.TSpider(tree, "a:b:c:sin(a)", "a>2", "average")
    view.Draw()
    pads = [canvas.cd(i) for i in (1, 2, 3, 4)]
    drawn = [(obj.ClassName(), option) for obj, option in pads[0].primitives]
    entry = pads[0].primitives[-2][0]  # the entry's polygon: a is 3, its smallest
    expect(
        (list(view.shown()), [3, 4, 5, 6]),
        ((view.GetNx(), view.GetNy(), view.GetNcols(), view.GetDisplayAverage()),
         (2, 2, 4, True)),
        (drawn[0], ("TGraphPolargram", "pn")),  # then the spokes and circle it paints
        (drawn[-5:], [("TPolyLine", ""), ("TPolyLine", "f"), ("TPolyLine", "f"),
                      ("TPolyLine", ""), ("TSpider", "")]),
        ([obj.GetTitle() for obj, _ in view.pieces(pads[0])][:4],
         ["#3", "a", "[3.000,19.000]", "b"]),
        ([obj.GetTitle() for obj, _ in view.pieces(pads[1])], ["#4", "a", "b", "c", "sin(a)"]),
        (view.pieces(canvas), []),
        ((entry.GetX()[0], entry.GetFillStyle()), (pytest.approx(0.0), 3003)),
    )  # fmt: skip
    canvas.SaveAs(str(tmp_path / "spider.png"))
    canvas.Selected(canvas, view, 1)


def test_a_spider_view_in_segments_makes_its_own_canvas_when_there_is_none():
    tree = ntuple()
    from xrdroot.pyroot.graphics.pads import set_current

    set_current(None)
    view = spider.TSpider(tree, "a:b:c", "", "segment,average", 3, 1)
    view.SetNx(1)
    view.SetNy(2)
    view.Draw()
    screen = ROOT.gROOT.GetListOfCanvases().FindObject("screen")
    # 256 by 512 pixels of window, less ROOT's window borders
    assert (screen.GetWw(), screen.GetWh(), list(view.shown())) == (252, 484, [1, 2])
    arcs = [obj.ClassName() for obj, _ in screen.cd(1).primitives]
    assert arcs.count("TArc") == 6  # three averaged a slice wide, three of the entry
    view.SetDisplayAverage(False)
    view.SetSegmentDisplay(False)
    assert not view.GetDisplayAverage() and not view.GetSegmentDisplay()
    again = ROOT.TCanvas("again", "again", 500, 500)
    view.Draw()  # polygons now, and no averages
    shapes = [obj.ClassName() for obj, _ in again.cd(2).primitives]
    assert shapes.count("TArc") == 0 and shapes[-3:] == ["TPolyLine", "TPolyLine", "TSpider"]
    empty = spider.TSpider()
    assert (empty.GetNcols(), list(empty.shown()), empty._ranges()[0].size) == (0, [], 0)


@pytest.mark.parametrize(
    ("turn", "align", "angle"),
    [(0.0, 21, -90.0), (math.pi / 2, 21, 0.0), (3 * math.pi / 4, 21, 405.0),
     (math.pi, 23, 450.0), (5 * math.pi / 4, 23, -45.0), (7 * math.pi / 4, 23, 405.0)],
)  # fmt: skip
def test_a_spokes_label_is_aligned_and_turned_as_tspider_finds(turn, align, angle):
    assert (spider._align(turn), spider._angle(turn)) == (align, pytest.approx(angle))


def test_a_line_style_is_set_from_its_dashes_for_every_pad():
    ROOT.gStyle.SetLineStyleString(20, "8 4 2 4")
    ROOT.gStyle.SetLineStyleString(40, "1 1")
    ROOT.gStyle.SetLineStyleString(21, "")
    assert ROOT.gStyle.GetLineStyleString(20) == "8 4 2 4"
    assert ROOT.gStyle.GetLineStyleString(40) == ROOT.gStyle.GetLineStyleString(21) == ""
    assert ROOT.gStyle.GetLineStyleString() == ""


def test_a_jpeg_is_written_at_the_quality_tasimage_writes_one(tmp_path):
    """libjpeg's standard luminance table doubled, which is what ROOT's JPEGs carry."""
    from PIL import Image

    ROOT.TCanvas("cj", "cj", 200, 200)
    ROOT.gPad.SaveAs(str(tmp_path / "plain.jpg"))
    tables = Image.open(tmp_path / "plain.jpg").quantization
    assert list(tables[0])[:8] == [32, 22, 20, 32, 48, 80, 102, 122]


def test_see_through_lines_laid_over_each_other_darken_as_tasimage_lays_them(tmp_path):
    """Black at alpha 0.5 is 127 of 255: each line keeps 128/256 of what is under it, so three
    over white leave 255 / 8; the lines of one look are drawn as one artist, and a line of
    another look, a line of no width and an area between them each in their turn."""
    from PIL import Image

    clear = ROOT.TColor.GetColorTransparent(1, 0.5)
    pad = ROOT.TCanvas("ct", "ct", 100, 100)
    for at, (width, option) in enumerate([(1, ""), (1, ""), (1, ""), (0, ""), (0, ""),
                                          (1, "f"), (2, "")]):  # fmt: skip
        line = ROOT.TPolyLine(3, [0.1, 0.5, 0.9], [0.5, 0.5, 0.5] if at < 3 else [0.2] * 3)
        line.SetLineColor(clear)
        line.SetLineWidth(width)
        line.SetBit(1 << 14, at == 6)  # in the pad's fractions, which is where it is here
        pad.add(line, option)
    pad.SaveAs(str(tmp_path / "clear.png"))
    pixels = np.asarray(Image.open(tmp_path / "clear.png").convert("L"))
    shades = sorted(set(pixels.ravel().tolist()))
    assert abs(shades[0] - 255 / 8) <= 1.5 and 127 in shades  # three lines, and one


def test_a_string_is_kept_for_getval_as_the_code_of_its_first_character(tmp_path):
    """ROOT 6.40.04's ``GetVal`` of ``Division`` for ``PS``, ``EP`` and an empty string."""
    import xrdroot
    from xrdroot.pyroot.trees import wrap

    path = str(tmp_path / "words.root")
    with xrdroot.create(path) as f:
        f.tree("s", {"d": str}).extend({"d": ["PS", "EP", ""]})
    with xrdroot.open_root(path) as f:
        tree = wrap(f["s"])
        assert tree.Draw("d:d:d:d", "", "goff") == 3
        assert list(tree.GetVal(0)) == [80.0, 69.0, 0.0]
