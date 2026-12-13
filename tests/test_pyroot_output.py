"""Saving live canvases as pictures, books and macros, comparing pictures, and ROOT's namespace."""

from __future__ import annotations

import importlib
import sys

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session, gaussian  # noqa: F401
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.graphics import compare, output


def _canvas():
    c = ROOT.TCanvas("c", "c", 300, 200)
    gaussian().Draw()
    return c


@pytest.mark.parametrize("suffix", ["png", "pdf", "svg", "eps", "jpg", "gif", "ps"])
def test_save_as_writes_the_format_its_suffix_names(tmp_path, suffix, capsys):
    path = tmp_path / f"c.{suffix}"
    _canvas().SaveAs(str(path))
    assert path.stat().st_size > 0
    assert f"{suffix} file {path} has been created" in capsys.readouterr().err


def test_a_gif_is_a_gif_whichever_matplotlib_draws_it(tmp_path):
    """matplotlib before 3.11 writes no GIF, so Pillow writes it from the PNG, on every one."""
    from PIL import Image

    path = tmp_path / "c.gif"
    _canvas().SaveAs(str(path))
    assert path.read_bytes()[:6] in (b"GIF87a", b"GIF89a")
    with Image.open(path) as image:
        assert image.size == (296, 172)


def test_a_png_is_the_canvas_size_in_pixels(tmp_path):
    from matplotlib.image import imread

    path = tmp_path / "c.png"
    _canvas().Print(str(path))
    assert imread(str(path)).shape[:2] == (172, 296)


def test_print_takes_its_format_from_its_option_and_a_pad_saves_alone(tmp_path):
    c = _canvas()
    c.Divide(2)
    path = tmp_path / "pad.out"
    c.cd(1).Print(str(path), "png")
    assert path.read_bytes()[:4] == b"\x89PNG"


def test_a_name_is_what_is_saved_when_none_is_given(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = _canvas()
    c.SaveAs()
    c.Print()
    assert (tmp_path / "c.png").exists() and (tmp_path / "c.ps").exists()


def test_a_pad_is_written_as_the_c_macro_that_draws_it_again(tmp_path, capsys):
    """ROOT's ``SaveAs("x.C")`` writes the calls that draw the pad again, not a picture."""
    c = ROOT.TCanvas("mac", "a macro", 300, 200)
    line = ROOT.TLine(0.1, 0.2, 0.9, 0.8)
    line.SetLineColor(2)
    line.Draw("l")
    ROOT.TLatex(0.1, 0.5, 'says "hi"').Draw()
    path = tmp_path / "sg-macro.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert "void sg_macro()" in written  # the function ``.x`` finds by the file's name
    assert 'TCanvas *mac = new TCanvas("mac", "a macro", 10, 10, 300, 200);' in written
    assert "new TLine(0.1, 0.2, 0.9, 0.8);" in written
    assert "tline1->SetLineColor(2);" in written and 'tline1->Draw("l");' in written
    assert 'new TLatex(0.1, 0.5, "says \\"hi\\"");' in written
    assert f"macro file {path} has been created" in capsys.readouterr().err


def test_the_macro_of_a_pad_runs_again_and_draws_what_was_saved(tmp_path):
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("mac", "a macro", 300, 200)
    ROOT.TLine(0.1, 0.2, 0.9, 0.8).Draw()
    c.SaveAs(str(tmp_path / "again.C"))
    run(tmp_path / "again.C", use_cache=False)
    drawn = [obj for obj, _ in ROOT.gPad.GetCanvas().primitives if obj.ClassName() == "TLine"]
    assert [(obj.members["fX1"], obj.members["fY2"]) for obj in drawn] == [(0.1, 0.8)]


def test_a_macro_literal_is_the_c_that_writes_the_value_again():
    from xrdroot.pyroot.graphics import macro

    assert (macro._literal(True), macro._literal(False)) == ("true", "false")
    assert (macro._literal(2), macro._literal(0.5)) == ("2", "0.5")
    assert macro._literal('a"b\\c') == '"a\\"b\\\\c"'


def test_a_polyline_is_written_point_by_point_as_the_pad_drew_it(tmp_path):
    """ROOT's constructor takes the arrays; a macro's points are the ones set by name."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("poly", "poly", 300, 200)
    line = ROOT.TPolyLine(2, [0.1, 0.5], [0.2, 0.6])
    line.SetLineWidth(3)
    line.Draw("F")
    path = tmp_path / "sg_poly.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert "TPolyLine *tpolyline1 = new TPolyLine(2);" in written
    assert "tpolyline1->SetPoint(0, 0.1, 0.2);" in written
    assert "tpolyline1->SetLineWidth(3);" in written and 'tpolyline1->Draw("F");' in written
    run(path, use_cache=False)
    drawn = [o for o, option in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TPolyLine"]
    assert [(list(o.members["fX"]), list(o.members["fY"])) for o in drawn] == [
        ([0.1, 0.5], [0.2, 0.6])
    ]


def test_a_polyline_is_written_only_as_far_as_its_points_go(tmp_path):
    """A count set past the points it holds writes the points there are, not an IndexError."""
    from xrdroot.pyroot.graphics import macro

    c = ROOT.TCanvas("short", "short", 300, 200)
    line = ROOT.TPolyLine(4, [0.0], [0.0])
    line.members["fN"] = 4
    line.Draw()
    c.SaveAs(str(tmp_path / "short.C"))
    written = (tmp_path / "short.C").read_text()
    assert "new TPolyLine(4);" in written
    assert written.count("SetPoint(") == 1
    assert macro.POINTS["TPolyLine"] == ("fN", "fX", "fY")


def test_a_pad_of_pads_is_written_as_the_pads_it_was_divided_into(tmp_path):
    """``Divide`` makes pads: the macro makes each, enters it, draws what is in it, and leaves."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("divided", "divided", 400, 300)
    c.Divide(2, 1)
    c.cd(1)
    ROOT.TEllipse(0.5, 0.5, 0.2, 0.2).Draw()
    path = tmp_path / "sg_divided.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert 'TPad *tpad1 = new TPad("divided_1", "divided_1", 0.01, 0.01, 0.49, 0.99);' in written
    assert "tpad1->cd();" in written and "   divided->cd();" in written
    order = [written.index(part) for part in ("tpad1->cd();", "TEllipse", "divided->cd();")]
    assert order == sorted(order)
    run(path, use_cache=False)
    canvas = ROOT.gPad.GetCanvas()
    pads = [o for o, _ in canvas.primitives if o.ClassName() == "TPad"]
    assert [(o.GetName(), o.members["fWNDC"]) for o in pads] == [
        ("divided_1", pytest.approx(0.48)), ("divided_2", pytest.approx(0.48)),
    ]  # fmt: skip
    assert [o.ClassName() for o, _ in pads[0].primitives] == ["TEllipse"]


def test_a_member_only_a_set_of_its_own_reaches_is_written_as_that_set(tmp_path):
    """``TArrow``'s angle has no attribute group's setter, and is still the arrow's own."""
    c = ROOT.TCanvas("arrow", "arrow", 300, 200)
    arrow = ROOT.TArrow(0.1, 0.1, 0.9, 0.9, 0.05, "|>")
    arrow.SetAngle(40)
    arrow.Draw()
    c.SaveAs(str(tmp_path / "arrow.C"))
    written = (tmp_path / "arrow.C").read_text()
    assert 'new TArrow(0.1, 0.1, 0.9, 0.9, 0.05, "|>");' in written
    assert "tarrow1->SetAngle(40);" in written


def test_a_pave_label_and_a_crown_are_written_with_the_arguments_their_constructors_take(tmp_path):
    """A pave's label and a crown's radii are its constructor's, in ROOT's order."""
    c = ROOT.TCanvas("round", "round", 300, 200)
    ROOT.TPaveLabel(0.1, 0.8, 0.9, 0.95, "a label").Draw()
    ROOT.TCrown(0.5, 0.5, 0.2, 0.3, 45.0, 315.0).Draw()
    c.SaveAs(str(tmp_path / "round.C"))
    written = (tmp_path / "round.C").read_text()
    assert 'new TPaveLabel(0.1, 0.8, 0.9, 0.95, "a label", "br");' in written
    assert "new TCrown(0.5, 0.5, 0.2, 0.3, 45, 315);" in written


def test_a_pad_drawing_a_class_with_no_known_constructor_is_refused_by_name(tmp_path):
    c = ROOT.TCanvas("wrapped", "wrapped", 300, 200)
    ROOT.TGraphMultiErrors(2).Draw()
    refused = "A pad drawing a TGraphMultiErrors is not yet"
    with pytest.raises(UnsupportedFeatureError, match=refused):
        c.SaveAs(str(tmp_path / "c.C"))
    with pytest.raises(UnsupportedFeatureError, match=r"knows no constructor for this one"):
        c.Print(str(tmp_path / "c"), "cxx")


def test_a_pad_saved_as_a_root_file_is_in_it_and_the_directory_stays(tmp_path, capsys):
    """As ``TPad::Print`` has ``SaveObjectAs`` do it, by the name's suffix or by the option."""
    kept = ROOT.TFile(str(tmp_path / "kept.root"), "RECREATE")
    canvas = _canvas()
    for name, option in (("c.root", ""), ("c", "root")):
        canvas.Print(str(tmp_path / name), option)
        assert ROOT.gDirectory.GetName() == kept.GetName()
        said = f"Info in <TCanvas::SaveAs>: ROOT file {tmp_path / name} has been created"
        assert said in capsys.readouterr().err
        with ROOT.TDirectory.TContext():
            back = ROOT.TFile(str(tmp_path / name))
            assert back.Get(canvas.GetName()).ClassName() == "TCanvas"
            back.Close()
    with pytest.raises(UnsupportedFeatureError, match="names a root file"):
        output.produce(canvas, str(tmp_path / "d.root"))
    kept.Close()


def test_a_format_this_does_not_write_is_refused_by_name(tmp_path):
    with pytest.raises(ValueError, match="asks for 'xpm', which this does not write"):
        _canvas().SaveAs(str(tmp_path / "c.xpm"))
    with pytest.raises(ValueError, match="'no format'"):
        _canvas().SaveAs(str(tmp_path / "c"))


def test_a_pdf_book_is_opened_filled_and_closed_as_roots_brackets_say(tmp_path):
    c = _canvas()
    book = tmp_path / "book.pdf"
    c.Print(f"{book}[")
    c.Print(str(book))
    c.Print(str(book))
    c.Print(f"{book}]")
    assert str(book) not in output.BOOKS and book.read_bytes().count(b"/Type /Page") >= 2
    other = tmp_path / "other.pdf"
    c.Print(f"{other}(")
    c.Print(f"{other})")
    assert other.exists() and not output.BOOKS
    c.Print(f"{other}]")  # closing a book not open is nothing
    lone = tmp_path / "lone.pdf"
    c.Print(f"{lone})")
    assert lone.exists()
    c.Print(f"{tmp_path / 'left.pdf'}[")
    output.close_books()
    assert not output.BOOKS
    c.Print(f"{tmp_path / 'blank.pdf'}[")
    c.Print(f"{tmp_path / 'blank.pdf'}]")
    # a book no page was added to is no file, whichever matplotlib - and none warns of it
    assert not (tmp_path / "left.pdf").exists() and not (tmp_path / "blank.pdf").exists()


def test_compare_images_is_one_for_the_same_picture_and_less_for_another(tmp_path):
    first, second = tmp_path / "a.png", tmp_path / "b.png"
    _canvas().SaveAs(str(first))
    c = ROOT.TCanvas("d", "d", 300, 200)
    ROOT.TLatex(0.2, 0.5, "different").Draw()
    c.SaveAs(str(second))
    assert compare.compare_images(first, first) == pytest.approx(1.0)
    assert compare.compare_images(first, second) < 0.9
    assert ROOT.compare_images(str(first), np.ones((50, 50))) < 1.0


def test_compare_images_works_on_arrays_and_tiny_pictures():
    ones = np.ones((4, 4, 3), dtype=np.uint8) * 255
    assert compare.compare_images(ones, ones) == 1.0
    assert compare.compare_images(np.zeros((4, 4)), np.ones((4, 4))) == 0.0
    rng = np.random.default_rng(3)
    noise = rng.random((64, 64))
    assert compare._ssim(noise, noise) == pytest.approx(1.0)


def test_compare_images_uses_scikit_image_when_there_is_one(monkeypatch):
    import types

    fake = types.ModuleType("skimage.metrics")
    fake.structural_similarity = lambda a, b, data_range: 0.25
    monkeypatch.setitem(sys.modules, "skimage", types.ModuleType("skimage"))
    monkeypatch.setitem(sys.modules, "skimage.metrics", fake)
    assert compare.compare_images(np.ones((20, 20)), np.ones((20, 20))) == 0.25
    assert compare.compare_images(np.ones((4, 4)), np.ones((4, 4))) == 1.0  # too small for it


def test_compare_images_falls_back_to_numpy_without_scikit_image(monkeypatch):
    monkeypatch.setitem(sys.modules, "skimage.metrics", None)
    assert compare.compare_images(np.ones((20, 20)), np.ones((20, 20))) == pytest.approx(1.0)


def test_the_namespace_has_the_graphics_and_refuses_what_it_lacks_by_name():
    assert ROOT.TCanvas is ROOT.graphics.TCanvas and ROOT.kBird == 57
    assert "TCanvas" in ROOT.__all__ and "gStyle" in ROOT.__all__
    with pytest.raises(AttributeError, match=r"ROOT has TNothing; xrdroot\.pyroot does not yet"):
        ROOT.TNothing  # noqa: B018


def test_a_module_not_on_this_branch_is_passed_over(monkeypatch):
    monkeypatch.setattr(ROOT, "SUBMODULES", ["graphics", "absent"])
    ROOT._gather()
    assert "TCanvas" in ROOT.__all__


def test_the_default_draw_hook_remembers_what_was_drawn():
    core = importlib.import_module("xrdroot.pyroot.core")
    from xrdroot.pyroot.graphics import hook

    core.set_draw_hook(core._remember)
    try:
        core.draw_hook("thing", "opt")
        assert core.DRAWN[-1] == ("thing", "opt")
    finally:
        hook.install()


def _pie_canvas():
    c = ROOT.TCanvas("pie", "pie", 400, 400)
    pie = ROOT.TPie("pie1", "a pie", 3, [0.2, 1.1, 0.6], [2, 3, 4])
    pie.SetCircle(0.5, 0.45, 0.3)
    pie.SetEntryRadiusOffset(1, 0.1)
    pie.SetEntryFillStyle(0, 3030)
    pie.Draw("3d rsc")
    return c


def test_a_pie_is_written_as_the_circle_and_the_slices_the_pad_gave_it(tmp_path):
    """A pie's constructor is told only how many slices it has; ROOT's macro sets each one."""
    from xrdroot.pyroot.graphics import macro

    path = tmp_path / "pie.C"
    _pie_canvas().SaveAs(str(path))
    written = path.read_text()
    assert 'TPie *tpie1 = new TPie("pie1", "a pie", 3);' in written
    assert "tpie1->SetCircle(0.5, 0.45, 0.3);" in written
    assert "tpie1->GetSlice(1)->SetValue(1.1);" in written
    assert "tpie1->GetSlice(1)->SetRadiusOffset(0.1);" in written
    assert "tpie1->GetSlice(0)->SetFillStyle(3030);" in written
    assert written.index("SetCircle(") < written.index("GetSlice(0)")  # the pie, then its slices
    assert macro.PIECES["TPie"][0] == "fPieSlices"


def test_the_macro_of_a_pie_draws_the_slices_the_pie_was_saved_with(tmp_path):
    from xrdroot.pycint.execute import run

    path = tmp_path / "pie.C"
    _pie_canvas().SaveAs(str(path))
    run(path, use_cache=False)
    drawn = [o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TPie"]
    assert [(one.members["fRadiusOffset"], one.members["fFillStyle"]) for one in
            drawn[0].members["fPieSlices"]] == [(0.0, 3030), (0.1, 1001), (0.0, 1001)]  # fmt: skip


def test_a_pie_of_no_slices_is_written_as_the_count_it_has(tmp_path):
    """A pie made without values has no slice to give anything to, and is still written."""
    c = ROOT.TCanvas("empty", "empty", 300, 300)
    ROOT.TPie("none", "no values", 0).Draw()
    c.SaveAs(str(tmp_path / "empty.C"))
    written = (tmp_path / "empty.C").read_text()
    assert 'TPie *tpie1 = new TPie("none", "no values", 0);' in written
    assert "GetSlice(" not in written


def test_a_pie_made_from_a_histogram_is_written_by_the_slices_the_bins_gave_it(tmp_path):
    hist = ROOT.TH1F("h", "h", 3, 0.0, 3.0)
    for at, value in enumerate((1.0, 2.0, 3.0), start=1):
        hist.SetBinContent(at, value)
        hist.GetXaxis().SetBinLabel(at, f"bin{at}")
    c = ROOT.TCanvas("pieh", "pieh", 300, 300)
    ROOT.TPie(hist).Draw()
    c.SaveAs(str(tmp_path / "pieh.C"))
    written = (tmp_path / "pieh.C").read_text()
    assert 'TPie *tpie1 = new TPie("h", "h", 3);' in written
    assert 'tpie1->GetSlice(2)->SetTitle("bin3");' in written
    assert "tpie1->GetSlice(2)->SetValue(3);" in written


def _pave_text_canvas():
    """A pave of text with a stacked line, a placed line, a drawing line and a label."""
    c = ROOT.TCanvas("pavetext", "a pave of text", 300, 200)
    pave = ROOT.TPaveText(0.05, 0.1, 0.95, 0.8)
    pave.AddText("#frac{2s}{#pi#alpha^{2}}")
    placed = pave.AddText(0.1, 0.2, "placed")
    placed.SetTextColor(2)
    pave.AddLine(0.1, 0.3, 0.4, 0.5).SetLineColor(3)
    pave.SetLabel("Born equation")
    pave.Draw()
    return c


def test_a_pave_of_text_is_written_as_the_lines_it_was_given(tmp_path):
    """ROOT's macro makes the pave empty and adds each of its lines back to it."""
    path = tmp_path / "pave.C"
    _pave_text_canvas().SaveAs(str(path))
    written = path.read_text()
    assert 'TPaveText *tpavetext1 = new TPaveText(0.05, 0.1, 0.95, 0.8, "br");' in written
    assert 'tpavetext1->SetLabel("Born equation");' in written
    # A line no ``AddText(x, y, text)`` placed is the one the pave stacks, so only its text is
    # given - ROOT's own test, and a placed line keeps the coordinates it was put at.
    assert 'TLatex *tpavetext1_text0 = tpavetext1->AddText("#frac{2s}{#pi#alpha^{2}}");' in written
    assert 'TLatex *tpavetext1_text1 = tpavetext1->AddText(0.1, 0.2, "placed");' in written
    assert "tpavetext1_text1->SetTextColor(2);" in written
    assert "TLine *tpavetext1_line2 = tpavetext1->AddLine(0.1, 0.3, 0.4, 0.5);" in written
    assert "tpavetext1_line2->SetLineColor(3);" in written
    assert written.index("SetLabel(") < written.index("AddText(")  # the pave, then its lines


def test_the_macro_of_a_pave_of_text_draws_the_lines_it_was_saved_with(tmp_path):
    from xrdroot.pycint.execute import run

    path = tmp_path / "paveagain.C"
    _pave_text_canvas().SaveAs(str(path))
    run(path, use_cache=False)
    paves = [o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TPaveText"]
    assert [line.classname for line in paves[0].members["fLines"]] == ["TLatex", "TLatex", "TLine"]
    stacked, placed = paves[0].members["fLines"][:2]
    assert (stacked.members["fX"], stacked.members["fY"]) == (0.0, 0.0)  # still stacked
    assert (placed.members["fX"], placed.members["fTextColor"]) == (0.1, 2)
    assert paves[0].members["fLabel"] == "Born equation"


def test_either_coordinate_of_a_placed_line_is_enough_to_write_both(tmp_path):
    """ROOT asks only whether either coordinate is set, and a line at the origin stacks."""
    from xrdroot.pyroot.graphics import macro

    edge = ROOT.TPaveText().AddText(0.0, 0.5, "on the left")
    corner = ROOT.TPaveText().AddText(0.0, 0.0, "at the corner")
    assert macro._line_arguments(edge, "TLatex") == '0, 0.5, "on the left"'
    assert macro._line_arguments(corner, "TLatex") == '"at the corner"'


def test_a_mathtext_is_written_with_the_text_it_draws(tmp_path):
    """A ``TMathText``'s ``DrawMathText`` puts a text primitive in the pad, which a macro makes."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("math", "math", 300, 200)
    math = ROOT.TMathText()
    math.SetTextSize(0.06)
    math.DrawMathText(0.5, 0.8, r"W_{\delta_1\rho_1}^{3\beta}")
    path = tmp_path / "math.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert 'new TMathText(0.5, 0.8, "W_{\\\\delta_1\\\\rho_1}^{3\\\\beta}");' in written
    assert "TMathText *tmathtext1 = new TMathText(0.5, 0.8," in written
    assert "tmathtext1->SetTextSize(0.06);" in written
    run(path, use_cache=False)
    drawn = [o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TMathText"]
    assert [o.members["fTitle"] for o in drawn] == [r"W_{\delta_1\rho_1}^{3\beta}"]


def _graph_canvas():
    """A graph with two points, drawn with a title and a title on one of its axes."""
    c = ROOT.TCanvas("gr", "a graph", 300, 200)  # not "graph": ROOT's graph variable is that
    graph = ROOT.TGraph(2)
    graph.SetPoint(0, 0.5, 1.5)
    graph.SetPoint(1, 1.5, 2.5)
    graph.SetLineColor(2)
    graph.SetMarkerStyle(21)
    graph.SetTitle("a simple graph")
    graph.GetXaxis().SetTitle("X title")
    graph.Draw("ACP")
    return c


def test_a_graph_is_written_as_the_two_arrays_roots_own_saveprimitive_writes(tmp_path):
    """``TGraph::SavePrimitive``: the points are two ``std::vector<Double_t>`` and the constructor
    is given their ``data()``, not one ``SetPoint`` a point - measured off the 6.40 oracle's own
    ``C_Output.C``, whose graph lines these are character for character."""
    path = tmp_path / "sg_graph.C"
    _graph_canvas().SaveAs(str(path))
    written = path.read_text()
    assert "std::vector<Double_t> graph_x_vect0{ 0.5, 1.5 };" in written
    assert "std::vector<Double_t> graph_y_vect1{ 1.5, 2.5 };" in written
    assert "TGraph *graph = new TGraph(2, graph_x_vect0.data(), graph_y_vect1.data());" in written
    assert "graph->SetLineColor(2);" in written and "graph->SetMarkerStyle(21);" in written
    assert 'graph->SetName("Graph");' in written and 'graph->SetTitle("a simple graph");' in written
    assert 'graph->GetXaxis()->SetTitle("X title");' in written
    assert 'graph->Draw("ACP");' in written


def test_the_macro_of_a_graph_draws_the_points_and_titles_it_was_saved_with(tmp_path):
    """An axis no title was given to is not written, and the one that was is."""
    from xrdroot.pycint.execute import run

    path = tmp_path / "graphagain.C"
    _graph_canvas().SaveAs(str(path))
    run(path, use_cache=False)
    drawn = next(o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TGraph")
    assert [(drawn.GetPointX(at), drawn.GetPointY(at)) for at in range(2)] == [
        (0.5, 1.5), (1.5, 2.5),
    ]
    assert drawn.GetMarkerStyle() == 21 and drawn.GetXaxis().GetTitle() == "X title"
    assert drawn.GetYaxis().GetTitle() == ""


def test_the_errors_of_a_graph_are_written_with_the_arguments_each_kind_takes():
    """A symmetric error is two numbers and an asymmetric one four: ROOT's own arguments."""
    from xrdroot.pyroot.graphics import macro

    even, odd = ROOT.TGraphErrors(1), ROOT.TGraphAsymmErrors(1)
    for graph in (even, odd):
        graph.SetPoint(0, 1.0, 2.0)
    even.SetPointError(0, 0.1, 0.2)
    odd.SetPointError(0, 0.1, 0.2, 0.3, 0.4)
    assert macro._graph(even, "TGraphErrors", "g") == [
        "   TGraphErrors *g = new TGraphErrors(1);",
        "   g->SetPoint(0, 1, 2);",
        "   g->SetPointError(0, 0.1, 0.2);",
    ]
    assert macro._graph(odd, "TGraphAsymmErrors", "g")[2] == (
        "   g->SetPointError(0, 0.1, 0.2, 0.3, 0.4);"
    )
    assert macro._point_errors(ROOT.TGraph(1), "TGraph", "g", 0) == []  # a graph has none


def test_a_graph_with_no_title_is_written_without_the_set_that_would_set_one():
    """A title is one of TNamed's, not an attribute group's: only one there is gets a Set."""
    from xrdroot.pyroot.graphics import macro

    graph = ROOT.TGraph(1)
    graph.SetTitle("")
    lines = macro._api_setters(graph, "g")
    assert not [line for line in lines if "SetTitle" in line]
    graph.SetTitle("named")
    assert '   g->SetTitle("named");' in macro._api_setters(graph, "g")


def test_a_graph_is_written_only_as_far_as_its_points_go():
    """A count set past the points it holds writes the points there are, not an IndexError."""
    from xrdroot.pyroot.graphics import macro

    class Short:
        def GetN(self):
            return 3

        def GetX(self):
            return [0.0]

        def GetY(self):
            return [0.0]

    assert macro._graph(Short(), "TGraph", "g")[1:] == ["   g->SetPoint(0, 0, 0);"]


def test_a_multigraph_is_written_as_the_graphs_it_holds_and_then_given_them(tmp_path):
    """A multigraph's graphs are not the pad's primitives: each takes the next variable name."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("multi", "multi", 300, 200)
    multi = ROOT.TMultiGraph()
    multi.SetTitle("exclusion graphs")
    for color in (2, 4):
        graph = ROOT.TGraph(1)
        graph.SetPoint(0, 0.5, float(color))
        graph.SetLineColor(color)
        multi.Add(graph)
    multi.Draw("AC")
    path = tmp_path / "multi.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert "TMultiGraph *tmultigraph1 = new TMultiGraph();" in written
    assert 'tmultigraph1->SetTitle("exclusion graphs");' in written
    assert "TGraph *tgraph2 = new TGraph(1);" in written  # the canvas took 1
    assert "tmultigraph1->Add(tgraph2);" in written and "tmultigraph1->Add(tgraph3);" in written
    assert written.index("Add(tgraph2)") < written.index("Add(tgraph3)")
    run(path, use_cache=False)
    drawn = [o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TMultiGraph"]
    assert [one.GetLineColor() for one in drawn[0].GetListOfGraphs()] == [2, 4]


def test_a_histogram_is_written_from_its_binning_and_given_every_bin(tmp_path):
    """A histogram's bins are its content: a macro makes the binning and then fills them."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("hist", "hist", 300, 200)
    hist = ROOT.TH1F("h", "a histogram", 2, 0.0, 2.0)
    hist.SetBinContent(1, 1.5)
    hist.SetBinError(1, 0.5)
    hist.SetBinContent(2, 2.5)
    hist.SetFillColor(5)
    hist.GetXaxis().SetTitle("x")
    hist.Draw("HIST")
    path = tmp_path / "sg_hist.C"
    c.SaveAs(str(path))
    written = path.read_text()
    # ``h__N``, the name ROOT's own ProvideSaveName gives a histogram with no directory
    name = written.split("TH1F *")[1].split(" = new TH1F")[0]
    assert name.startswith("h__") and name[3:].isdigit()
    assert f'TH1F *{name} = new TH1F("h", "a histogram", 2, 0, 2);' in written
    assert f"{name}->SetBinContent(1,1.5);" in written and f"{name}->SetBinError(1,0.5);" in written
    assert f"{name}->SetBinContent(2,2.5);" in written
    assert f"{name}->SetBinError(2," not in written  # a bin with no error written is zero
    run(path, use_cache=False)
    drawn = [o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TH1F"][-1]
    # ROOT's own order is every content, then every error, and its ``Sumw2()`` - which the first
    # ``SetBinError`` calls - takes the contents that are there as the squared weights. So a bin
    # with no error of its own comes back with the root of its content, in ROOT and here alike.
    assert [(drawn.GetBinContent(at), drawn.GetBinError(at)) for at in (1, 2)] == [
        (1.5, 0.5), (2.5, 1.5811388300841898),
    ]
    assert (drawn.GetFillColor(), drawn.GetXaxis().GetTitle()) == (5, "x")


def test_an_axis_is_written_where_it_runs_and_with_the_labels_it_was_given(tmp_path):
    """A ``TGaxis`` is its two ends, the range it says, its divisions, and its own sizes."""
    from xrdroot.pycint.execute import run

    c = ROOT.TCanvas("axis", "axis", 300, 200)
    axis = ROOT.TGaxis(0.1, 0.1, 0.9, 0.1, 0.0, 10.0, 510, "")
    axis.SetLabelSize(0.05)
    axis.SetTitleSize(0.06)
    axis.SetLineColor(2)
    axis.Draw()
    path = tmp_path / "sg_axis.C"
    c.SaveAs(str(path))
    written = path.read_text()
    assert 'TGaxis *tgaxis1 = new TGaxis(0.1, 0.1, 0.9, 0.1, 0, 10, 510, "");' in written
    assert "tgaxis1->SetLabelSize(0.05);" in written
    assert "tgaxis1->SetTitleSize(0.06);" in written and "tgaxis1->SetLineColor(2);" in written
    run(path, use_cache=False)
    drawn = next(o for o, _ in ROOT.gPad.GetCanvas().primitives if o.ClassName() == "TGaxis")
    assert (drawn.members["fWmax"], drawn.members["fX2"]) == (10.0, 0.9)
    assert (drawn.members["fLabelSize"], drawn.members["fTitleSize"]) == (0.05, 0.06)
