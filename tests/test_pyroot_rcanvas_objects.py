"""ROOT 6 objects on a ROOT 7 canvas, drawn by ROOT 6's painters, and a legend's samples of them."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from test_pyroot_rcanvas_legend import coloured, ink
from xrdroot.pyroot.graphics.pads import CANVASES, current
from xrdroot.pyroot.rcanvas import paint
from xrdroot.pyroot.rcanvas.rootobjects import _face, holds, sample_of


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def block(name="h", colour=None):
    """A histogram of one full bin in the middle of three, filled solid."""
    hist = ROOT.TH1F(name, "", 3, 0, 3)
    hist.SetBinContent(2, 1.0)
    hist.SetStats(False)
    hist.SetFillColor(ROOT.kRed if colour is None else colour)
    hist.SetLineWidth(0)
    return hist


def saved(canvas, tmp_path):
    path = tmp_path / "drawn.png"
    assert canvas.SaveAs(str(path)) is True
    return path


def canvas_of(width, height):
    canvas = ROOT.RCanvas.Create("objects")
    canvas.SetSize(width, height)
    return canvas


def test_a_histogram_is_drawn_inside_the_margins_of_its_pads_frame(tmp_path) -> None:
    canvas = canvas_of(300, 400)
    pad = canvas.AddPad(ROOT.RPadPos(0, 0.5), ROOT.RPadExtent(1, 0.5))
    margins = pad.AddFrame().margins
    margins.left, margins.right, margins.top, margins.bottom = 0.2, 0.3, 0.1, 0.1
    pad.Draw[ROOT.TObjectDrawable](block(), "HIST")
    red = coloured(saved(canvas, tmp_path), (255, 0, 0))
    rows, columns = red.any(axis=1).nonzero()[0], red.any(axis=0).nonzero()[0]
    assert 220 <= rows[0] and 376 <= rows[-1] <= 381  # the lower half, its frame 220 to 380
    assert (columns[0], columns[-1]) == pytest.approx((110, 160), abs=2)  # the middle of 60 to 210


def test_a_pad_with_no_frame_takes_the_styles_margins_and_no_canvas_is_left_behind(tmp_path):
    canvas = canvas_of(300, 300)
    canvas.Draw(block(), "HIST")
    before = (list(CANVASES), current())
    columns = coloured(saved(canvas, tmp_path), (255, 0, 0)).any(axis=0).nonzero()[0]
    assert (columns[0], columns[-1]) == pytest.approx((110, 190), abs=2)
    assert (list(CANVASES), current()) == before


def test_what_is_drawn_before_an_object_is_under_it_and_what_is_drawn_after_over_it(tmp_path):
    canvas = canvas_of(300, 300)

    def slab(colour, low, high):
        box = canvas.Draw[ROOT.RBox]([0.4, low], [0.6, high])
        box.fill.style, box.fill.color = ROOT.RAttrFill.kSolid, colour

    slab(ROOT.RColor(0, 0, 255), 0.2, 0.4)
    canvas.Draw(block(), "HIST")
    slab(ROOT.RColor(0, 255, 0), 0.5, 0.7)
    path = saved(canvas, tmp_path)
    assert coloured(path, (255, 0, 0))[210, 150] and coloured(path, (0, 255, 0))[120, 150]
    assert not coloured(path, (0, 0, 255))[210, 150]


def test_an_attribute_given_to_the_drawable_is_drawn_and_the_object_keeps_its_own(tmp_path):
    canvas = canvas_of(300, 300)
    hist = block()
    drawn = canvas.Draw(hist, "HIST")
    drawn.fill.color, drawn.fill.style = ROOT.RColor(0, 0, 255), 1001
    path = saved(canvas, tmp_path)
    assert coloured(path, (0, 0, 255)).any() and not coloured(path, (255, 0, 0)).any()
    assert hist.GetFillColor() == ROOT.kRed


def test_the_session_s_style_and_colours_are_drawn_with_and_not_called_left_out(tmp_path, capsys):
    canvas = canvas_of(100, 100)
    for kind in (ROOT.TObjectDrawable.kStyle, ROOT.TObjectDrawable.kColors):
        assert not holds(canvas.Draw[ROOT.TObjectDrawable](kind))
    assert not ink(saved(canvas, tmp_path)).any()
    assert "does not draw" not in capsys.readouterr().err


def test_a_legends_sample_has_the_attributes_of_the_object_it_stands_for() -> None:
    hist = block(colour=ROOT.kBlue)
    hist.SetLineStyle(2)
    hist.SetLineWidth(3)
    hist.SetMarkerSize(1.5)
    drawable = ROOT.TObjectDrawable(hist)
    line, fill, marker = sample_of(drawable)
    assert (line.style, line.width, marker.size) == (2, 3, 12.0)
    assert fill.color == ROOT.RColor(0, 0, 255)
    drawable.line.width = 5
    assert sample_of(drawable)[0].width == 5
    bare = sample_of(ROOT.TObjectDrawable(ROOT.TNamed("n", "")))
    assert bare[0].width == 1.0  # an object with no line is sampled in ROOT 7's own


def test_a_legend_shares_its_height_between_its_rows_and_bars_an_error(tmp_path) -> None:
    canvas = canvas_of(400, 400)
    canvas.AddFrame().margins = 0.0
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0, 0), ROOT.RPadExtent(1, 1))
    sample = ROOT.RLegendCustomDrawable()
    sample.line.color, sample.line.width = ROOT.RColor(255, 0, 0), 4
    entry = ROOT.RLegendEntry("", "le", sample)
    legend.entries.extend([entry, ROOT.RLegendEntry("", "l", sample)])
    red = coloured(saved(canvas, tmp_path), (255, 0, 0))
    assert red[98:102, 10:106].all() and red[298:302, 10:106].all()  # each in its half's middle
    assert red[45:155, 57:59].all() and not red[245:290, 57:59].any()  # a bar on the first alone


def test_a_legend_of_a_drawn_object_is_drawn_in_the_objects_colours(tmp_path) -> None:
    canvas = canvas_of(400, 400)
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0, 0), ROOT.RPadExtent(1, 1))
    legend.AddEntry(ROOT.TObjectDrawable(block()), "full", "f")
    red = coloured(saved(canvas, tmp_path), (255, 0, 0))
    assert red[50:350, 15:100].all() and not red[:, 120:].any()


def test_a_frame_told_to_draw_its_axes_draws_what_is_on_it_on_those(tmp_path, capsys) -> None:
    """df105.py: every object is drawn with ``SAME``, on the axes of the frame."""
    canvas = canvas_of(300, 300)
    frame = canvas.AddFrame()
    frame.x.min, frame.x.max, frame.y.min, frame.y.max = 0, 6, 0.1, 10
    frame.y.log, frame.drawAxes = 10, True
    frame.x.title.value, frame.x.labels.size = "across", 0.04
    canvas.Draw(block(), "HIST SAME")
    path = saved(canvas, tmp_path)
    rows, columns = (coloured(path, (255, 0, 0)).any(axis=axis).nonzero()[0] for axis in (1, 0))
    assert (columns[0], columns[-1]) == pytest.approx((70, 110), abs=2)  # 1 to 2 of 0 to 6
    assert (rows[0], rows[-1]) == pytest.approx((150, 270), abs=2)  # 1 is half of 0.1 to 10
    assert ink(path)[270:].any() and "does not draw" not in capsys.readouterr().err


def test_a_frame_with_no_range_given_has_the_first_objects_axes(tmp_path) -> None:
    canvas = canvas_of(300, 300)
    canvas.AddFrame().drawAxes = True
    canvas.Draw(block(), "HIST")
    columns = coloured(saved(canvas, tmp_path), (255, 0, 0)).any(axis=0).nonzero()[0]
    assert (columns[0], columns[-1]) == pytest.approx((110, 190), abs=2)


def test_a_pads_drawing_is_cut_off_at_its_edge(tmp_path) -> None:
    """Labels under a frame that reaches the bottom of its pad are not drawn on the next."""
    canvas = canvas_of(300, 400)
    upper = canvas.AddPad(ROOT.RPadPos(0, 0), ROOT.RPadExtent(1, 0.5))
    upper.AddFrame().margins.bottom = 0
    upper.Draw[ROOT.TObjectDrawable](block(), "HIST")
    drawn = ink(saved(canvas, tmp_path))
    assert drawn[:200].any() and not drawn[202:].any()


def test_a_text_with_markup_is_laid_out_as_a_formula_in_its_own_font_and_colour(tmp_path) -> None:
    canvas = canvas_of(400, 200)
    for font, height in ((ROOT.RAttrFont.kArialBold, 0.3), (ROOT.RAttrFont.kTimes, 0.7)):
        text = canvas.Draw[ROOT.RText]([0.5, height], "#Box^{#Box}")
        text.text.size, text.text.font, text.text.color = 0.2, font, ROOT.RColor(255, 0, 0)
    named = canvas.Draw[ROOT.RText]([0.1, 0.5], "#bar{x}")
    named.text.color = "blue"
    path = saved(canvas, tmp_path)
    red = coloured(path, (255, 0, 0))
    assert red[20:100, 150:250].any() and red[100:180, 150:250].any()
    assert not red[:, 260:].any()  # the markup itself would be wider
    assert coloured(path, (0, 0, 255))[80:120, 20:60].any()


def test_a_font_is_root_6s_of_its_family_style_and_weight() -> None:
    def face(number):
        made = ROOT.RAttrText()
        made.font = number
        return _face(made.font)

    assert [face(n) for n in (1, 2, 3, 4)] == [13, 1, 2, 3]
    assert [face(n) for n in (5, 6, 7, 8)] == [4, 5, 6, 7]
    assert [face(n) for n in (9, 12, 14)] == [8, 11, 4]  # Verdana is none of ROOT 6's


def test_a_legends_labels_are_as_tall_as_their_rows_and_room_let_them_be() -> None:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path

    legend = ROOT.RLegend()
    tall = paint._fitted(legend, [("a", paint.Rect(0, 0, 500, 60))])
    narrow = ("a label of many words", paint.Rect(0, 0, 100, 60))
    long = paint._fitted(legend, [("a", paint.Rect(0, 0, 500, 60)), narrow])
    face = FontProperties(family=paint._family(legend.text.font), size=100.0)
    wide = 1.05 * text_to_path.get_text_width_height_descent("HHHHHH", face, False)[0]
    # A row of 120 made ROOT 6.40.04 draw an H 77 pixels tall, which is Arial of 107.
    assert paint._fitted(legend, [("H", paint.Rect(0, 0, 276, 120))]) == 107.0
    assert paint._fitted(legend, [("HHHHHH", paint.Rect(0, 0, 276, 120))]) < 62.0
    assert tall == 53.0 and 1.0 <= long < tall
    within = paint._fitted(legend, [("H", paint.Rect(0, 0, 276, 120)),
                                    ("HHHHHH", paint.Rect(0, 0, wide, 120))])  # fmt: skip
    assert within == 100.0  # near enough to its room to be left as it is


def test_a_text_of_no_family_is_drawn_in_arial_or_what_stands_in_for_it(monkeypatch) -> None:
    from matplotlib.font_manager import fontManager

    font = ROOT.RAttrText().font
    for names, family in ((["Arial", "Helvetica"], "Arial"), (["Liberation Sans"],
                          "Liberation Sans"), (["DejaVu Sans"], None)):  # fmt: skip
        monkeypatch.setattr(fontManager, "ttflist", [SimpleNamespace(name=n) for n in names])
        assert paint._family(font) == family
    font.family = "Verdana"
    assert paint._family(font) == "Verdana"


def test_a_legend_of_nothing_is_its_box(tmp_path) -> None:
    canvas = canvas_of(200, 200)
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0.1, 0.1), ROOT.RPadExtent(0.5, 0.5))
    legend.fill.style, legend.fill.color = ROOT.RAttrFill.kSolid, ROOT.RColor(0, 0, 255)
    assert coloured(saved(canvas, tmp_path), (0, 0, 255)).any()


def test_a_page_s_axis_letters_are_the_size_asked_and_the_object_keeps_its_own() -> None:
    """ROOT 6 draws a text smaller than its size; ROOT 7's page does not, and its round marker
    is a whole number of pixels to its edge with a pen's width round that."""
    from xrdroot.pyroot.rcanvas.rootobjects import SHRUNK, _paged

    hist = block()
    hist.SetMarkerSize(1.2)
    hist.GetXaxis().SetLabelSize(0.04)
    hist.GetXaxis().SetTitleOffset(1.5)
    hist.GetYaxis().SetLabelSize(20)  # in pixels, for a font of precision 3
    held = ROOT.TObjectDrawable(hist, "E")
    made = _paged(held)
    assert made.GetXaxis().GetLabelSize() * SHRUNK == pytest.approx(0.04)
    assert made.GetXaxis().GetTitleOffset() / SHRUNK == pytest.approx(1.5)
    assert (made.GetYaxis().GetLabelSize(), 8 * made.GetMarkerSize()) == pytest.approx((20, 11))
    assert hist.GetXaxis().GetLabelSize() == pytest.approx(0.04)
    assert (hist.GetMarkerSize(), hist.GetXaxis().GetTitleOffset()) == pytest.approx((1.2, 1.5))
    held.line.width = 3  # a copy already, in the attributes the drawable was given
    assert _paged(held).GetLineWidth() == 3 and hist.GetLineWidth() == 0
    line = ROOT.TLine(0, 0, 1, 1)
    assert _paged(ROOT.TObjectDrawable(line, "")) is line  # with no axes to write on


def test_a_frame_s_edges_and_size_are_whole_pixels_as_a_page_s_are() -> None:
    from xrdroot.pyroot.rcanvas.rootobjects import Held, _framed

    held = Held((0.0, 0.0, 1.0, 0.5), (0.143, 0.051, 0.1, 0.02), None, [])
    left, right, bottom, top = _framed(held, (301, 401))
    edges = (left * 301, (1 - right) * 301, top * 200.5, (1 - bottom) * 200.5)
    assert edges == pytest.approx((43, 43 + 243, 4, 4 + 176))  # 43.04, 242.6, 4.01 and 176.4
