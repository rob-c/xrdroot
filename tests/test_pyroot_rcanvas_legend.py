"""ROOT 7's legend, and the image ``RCanvas::SaveAs`` draws of a canvas that holds one."""

from __future__ import annotations

import sys

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.rcanvas import lengths
from xrdroot.pyroot.rcanvas.lengths import RPadLength


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def ink(path) -> np.ndarray:
    """The picture's pixels as a mask of what is not the white page."""
    from matplotlib import image

    pixels = np.asarray(image.imread(str(path)), dtype=float)
    if pixels.max(initial=0.0) > 1.0:
        pixels = pixels / 255.0
    return pixels[..., :3].mean(axis=2) < 0.5


def _pixels(path) -> np.ndarray:
    """An image's pixels, each colour out of one."""
    from matplotlib import image

    pixels = np.asarray(image.imread(str(path)), dtype=float)
    return pixels / 255.0 if pixels.max(initial=0.0) > 1.0 else pixels


def coloured(path, colour) -> np.ndarray:
    """A mask of the pixels of one of ROOT's colours, as ``RColor`` holds it."""
    pixels = _pixels(path)
    return np.abs(pixels[..., :3] - np.array(colour) / 255.0).max(axis=2) < 0.08


def _bands(drawn: np.ndarray) -> list[tuple[int, int]]:
    """The stretches of rows of ``drawn`` that hold ink, which is one line of writing each."""
    rows = [int(row) for row in np.where(drawn.any(axis=1))[0]]
    found: list[tuple[int, int]] = []
    for row in rows:
        if found and row == found[-1][1] + 1:
            found[-1] = (found[-1][0], row)
        else:
            found.append((row, row))
    return found


def test_a_legend_is_a_pave_naming_drawables_beside_samples_of_them() -> None:
    canvas = ROOT.RCanvas.Create("legend")
    line = canvas.Draw[ROOT.RLine]()
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0.1, 0.2), ROOT.RPadExtent(0.4, 0.3))
    assert (legend.offsetX, legend.offsetY) == (RPadLength(0.1), RPadLength(0.2))
    assert (legend.width, legend.height) == (RPadLength(0.4), RPadLength(0.3))
    assert legend.NumEntries() == 0 and legend.GetTitle() == ""
    assert legend.SetTitle("title") is legend and legend.GetTitle() == "title"
    assert legend.AddEntry(line, "Line", "l") is None
    custom = legend.AddEntry("sample", "lfme")
    assert isinstance(custom, ROOT.RLegendCustomDrawable) and legend.NumEntries() == 2
    assert (legend.GetEntry(0).GetLabel(), legend.GetEntry(0).GetDrawable()) == ("Line", line)
    assert legend.onFrame is True and legend.CSS_TYPE == "legend"
    assert (ROOT.RLegend.REntry, ROOT.RLegend.RCustomDrawable) == (
        ROOT.RLegendEntry, ROOT.RLegendCustomDrawable)


def test_an_entry_holds_the_parts_of_a_sample_its_option_letters_name() -> None:
    entry = ROOT.RLegendEntry("label", "lfme")
    assert (entry.GetLine(), entry.GetFill(), entry.GetMarker(), entry.GetError()) == (
        True, True, True, True)
    assert entry.SetLabel("relabelled").GetLabel() == "relabelled"
    assert entry.SetLine(False).GetLine() is False
    assert entry.SetFill(False).GetFill() is False
    assert entry.SetMarker(False).GetMarker() is False
    assert entry.SetError(False).GetError() is False
    assert ROOT.RLegendEntry().GetLabel() == ""


def test_a_drawable_of_a_root_6_object_is_given_the_object_and_its_option() -> None:
    hist = ROOT.TH1F("h", "h", 4, 0, 1)
    drawn = ROOT.TObjectDrawable()
    assert drawn.Set(hist, "E") is drawn and drawn.GetObject() is hist
    assert (drawn.GetOption(), drawn.CSS_TYPE) == ("E", "th1f")


def test_a_sample_shows_only_the_parts_its_option_letters_name(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("samples")
    canvas.SetSize(200, 100)
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0.0, 0.0), ROOT.RPadExtent(1.0, 1.0))
    legend.corner = ROOT.RPave.kTopLeft
    legend.offsetX = legend.offsetY = 0
    legend.text.size = 0.2
    legend.border.color = ROOT.RColor("white")  # neither filled nor seen to be bordered
    legend.fill.style = ROOT.RAttrFill.kHollow
    legend.AddEntry("marker only", "m").marker.style = 4
    legend.GetEntry(0).SetLine(False)  # the letters add parts; only a setter turns one off
    legend.AddEntry("filled", "f")
    legend.AddEntry("nothing", "")
    image = tmp_path / "samples.png"
    assert canvas.SaveAs(str(image)) is True
    assert len(_bands(ink(image))) == 3  # one label a row, a sample beside the first two


@pytest.mark.parametrize(("style", "width"), [(0, 1), (1, 0), (0, 0)])
def test_a_line_of_no_style_or_no_width_is_drawn_solid_and_a_pixel_wide(
    tmp_path, style, width
) -> None:
    """ROOT 6.40.04's page drew each of these the same: 298 reddened pixels of 10,000."""
    canvas = ROOT.RCanvas.Create("no line")
    canvas.SetSize(100, 100)
    line = canvas.Draw[ROOT.RLine]([0.0, 0.0], [1.0, 1.0])
    line.line.style, line.line.width = style, width
    line.line.color = ROOT.RColor("red")
    image = tmp_path / "no-line.png"
    assert canvas.SaveAs(str(image)) is True
    pixels = _pixels(image)
    assert 250 < (pixels[..., 0] - pixels[..., 1] > 60 / 255.0).sum() < 350


#: The first 24 pixels of a line four pixels wide in each of ROOT 6.40.04's line styles, as its
#: page drew them: a dash is so many pixels long however wide the line is.
DRAWN = {
    1: "########################", 2: "###...###...###...###...",
    3: "#..#..#..#..#..#..#..#..", 4: "###....#....###....#....",
    5: "#####...#...#####...#...", 6: "#####...#...#...#...####",
    7: "#####.....#####.....####", 8: "#####...#...#...#####...",
    9: "####################....", 10: "####################....",
    11: "#...#...#...#...#...#...",
}  # fmt: skip


def test_each_line_style_is_dashed_in_the_pixels_roots_page_dashes_it_in(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("dashes")
    canvas.SetSize(100, 120)
    for style in DRAWN:
        at = style / 12
        line = canvas.Draw[ROOT.RLine](ROOT.RPadPos(0.0, at), ROOT.RPadPos(1.0, at))
        line.line.style, line.line.width = style, 4
    image = tmp_path / "dashes.png"
    assert canvas.SaveAs(str(image)) is True
    dark = _pixels(image)[..., 0] < 0.5
    drawn = {style: "".join(".#"[int(on)] for on in dark[120 - 10 * style, :24]) for style in DRAWN}
    assert drawn == DRAWN


def test_a_legend_takes_its_title_alone_or_with_its_place() -> None:
    assert ROOT.RLegend("only a title").GetTitle() == "only a title"
    both = ROOT.RLegend(ROOT.RPadPos(0.1, 0.1), ROOT.RPadExtent(0.2, 0.2), "and a title")
    assert (both.GetTitle(), both.width) == ("and a title", RPadLength(0.2))
    assert ROOT.RLegend().GetTitle() == ""


def test_a_custom_drawable_holds_the_attributes_its_sample_is_drawn_with() -> None:
    sample = ROOT.RLegendCustomDrawable()
    sample.line.color = ROOT.RColor("red")
    sample.line.width = 3
    sample.fill.style = ROOT.RAttrFill.k3004
    sample.marker.style = 4
    assert (sample.line.width, sample.line.color) == (3, ROOT.RColor("red"))
    assert sample.fill.style == 3004
    assert sample.marker.style == 4 and sample.CSS_TYPE == "lentry"


def test_a_legend_saves_a_picture_of_its_box_its_title_and_both_labels(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("legend image")
    canvas.SetSize(400, 300)
    pad = canvas.AddPad(ROOT.RPadPos(0, 0), ROOT.RPadExtent(1, 1))
    frame = pad.AddFrame()
    frame.margins.left = frame.margins.right = frame.margins.top = frame.margins.bottom = 0.1
    legend = pad.Draw[ROOT.RLegend](ROOT.RPadPos(0.1, 0.2), ROOT.RPadExtent(0.3, 0.4))
    legend.SetTitle("A legend")
    legend.text.size = 0.06
    legend.border.color = ROOT.RColor("red")
    legend.border.style = ROOT.RAttrLine.kSolid
    legend.border.width = 2
    legend.fill.style = ROOT.RAttrFill.k3005
    legend.AddEntry(pad.Draw[ROOT.RLine](), "first", "l")
    legend.AddEntry("second", "l")
    image = tmp_path / "legend.png"
    assert canvas.SaveAs(str(image)) is True
    drawn = ink(image)
    assert drawn.shape == (300, 400)
    # the box: 0.1 of the pad in from the frame's right, 0.3 wide, 0.2 up from its top
    left, right, top = int(400 * 0.5), int(400 * 0.8), int(300 * 0.3)
    assert coloured(image, (255, 0, 0))[top:top + 120, left - 1:left + 2].any()
    assert coloured(image, (255, 0, 0))[top:top + 120, right - 2:right + 1].any()
    # the title and the two labels, a row each from the top of the box down
    bands = _bands(drawn[top + 3:top + 117, left + 3:right - 3])
    assert len(bands) == 3


def test_the_picture_holds_the_primitives_each_pad_draws(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("everything")
    canvas.SetSize(300, 200)
    canvas.Draw[ROOT.RBox]([0.0, 0.0], [1.0, 1.0]).fill.color = ROOT.RColor(0, 0, 255)
    canvas.GetPrimitives()[0].fill.style = ROOT.RAttrFill.kSolid
    canvas.Draw[ROOT.RLine]([0.0, 0.0], [1.0, 1.0]).line.color = ROOT.RColor("red")
    canvas.Draw[ROOT.RMarker]([0.5, 0.5]).marker.color = ROOT.RColor(0, 128, 0)
    canvas.Draw[ROOT.RText]([0.5, 0.1], "written")
    pave = canvas.Draw[ROOT.RPaveText]()
    pave.AddLine("one")
    pave.AddLine("two")
    pave.border.color, pave.border.width = ROOT.RColor(255, 165, 0), 3
    canvas.Draw[ROOT.RFrameTitle]("titled")
    axis = canvas.Draw[ROOT.RAxisDrawable]([0.1, 0.9], False, 0.5)
    axis.SetLabels(["left", "right"])
    image = tmp_path / "everything.png"
    assert canvas.SaveAs(str(image)) is True
    assert coloured(image, (0, 0, 255)).any()  # the filled box
    assert coloured(image, (255, 0, 0)).any()  # the line
    assert coloured(image, (255, 165, 0)).any()  # the pave
    assert ink(image).any()  # the text, the marker, the title and the axis


def test_a_text_size_below_one_is_a_fraction_of_the_pad_and_above_it_is_pixels(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("sizes")
    canvas.SetSize(200, 200)
    small = canvas.Draw[ROOT.RText]([0.1, 0.7], "small")
    small.text.size = 0.05  # ten pixels: smaller, and some FreeTypes leave no pixel dark
    large = canvas.Draw[ROOT.RText]([0.1, 0.2], "large")
    large.text.size = 0.2
    image = tmp_path / "sizes.png"
    assert canvas.SaveAs(str(image)) is True
    rows = np.where(ink(image).any(axis=1))[0]
    upper, lower = rows[rows < 100], rows[rows >= 100]
    assert (lower.max() - lower.min()) > 3 * (upper.max() - upper.min())


def test_a_pave_is_drawn_from_the_corner_of_the_frame_it_is_bound_to(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("corners")
    canvas.SetSize(200, 200)
    pad = canvas.AddPad(ROOT.RPadPos(0, 0), ROOT.RPadExtent(1, 1))
    frame = pad.AddFrame()
    frame.margins.left = frame.margins.bottom = 0.25
    frame.margins.right = frame.margins.top = 0.0
    for corner in (ROOT.RPave.kTopLeft, ROOT.RPave.kBottomRight):
        pave = pad.Draw[ROOT.RPave]()
        pave.corner = corner
        pave.width, pave.height = 0.25, 0.25
        pave.offsetX = pave.offsetY = 0
        pave.fill.style, pave.fill.color = ROOT.RAttrFill.kSolid, ROOT.RColor(255, 0, 0)
    image = tmp_path / "corners.png"
    assert canvas.SaveAs(str(image)) is True
    red = coloured(image, (255, 0, 0))
    assert red[0:50, 50:100].any()  # the pad's top left, the frame starting 50 pixels in
    assert red[100:150, 150:200].any()  # the frame's bottom right


def test_a_pad_inside_a_pad_is_drawn_where_it_is_put(tmp_path) -> None:
    """A pad's place is counted from the top, as ROOT's page has it: in its df104.png the pad
    at ``RPadPos(0, 0)`` is the upper one."""
    canvas = ROOT.RCanvas.Create("nested")
    canvas.SetSize(200, 200)
    outer = canvas.AddPad(ROOT.RPadPos(0, 0), ROOT.RPadExtent(0.5, 1.0))
    inner = outer.AddPad(ROOT.RPadPos(0, 0.5), ROOT.RPadExtent(1.0, 0.5))
    inner.Draw[ROOT.RBox]([0, 0], [1, 1]).fill.color = ROOT.RColor(0, 0, 255)
    inner.GetPrimitives()[0].fill.style = ROOT.RAttrFill.kSolid
    image = tmp_path / "nested.png"
    assert canvas.SaveAs(str(image)) is True
    blue = coloured(image, (0, 0, 255))
    assert blue[100:200, 0:100].any() and not blue[:90, :].any()


def test_what_the_picture_cannot_hold_is_named_in_a_warning(tmp_path, capsys) -> None:
    canvas = ROOT.RCanvas.Create("refused")
    frame = canvas.AddFrame()
    frame.drawAxes = True
    canvas.Draw[ROOT.RFont]("Comic", "comic.woff2")
    image = tmp_path / "refused.png"
    assert canvas.SaveAs(str(image)) is True
    said = capsys.readouterr().err
    assert "Warning in <RCanvas::SaveAs>: canvas refused holds 2 things this does not draw" in said
    assert "the frame's axes, RFont" in said


def test_a_suffix_no_picture_is_written_in_is_refused(capsys) -> None:
    canvas = ROOT.RCanvas.Create("formats")
    assert canvas.SaveAs("canvas.gif") is False
    assert "the image canvas.gif cannot be written" in capsys.readouterr().err
    assert canvas.SaveAs("canvas.PNG") is True


def test_a_canvas_is_written_as_svg_and_pdf_too(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("vector")
    canvas.Draw[ROOT.RText]([0.5, 0.5], "vector")
    for name, starts in (("c.svg", b"<?xml"), ("c.pdf", b"%PDF")):
        assert canvas.SaveAs(str(tmp_path / name)) is True
        assert (tmp_path / name).read_bytes().startswith(starts)


def test_making_the_image_of_a_canvas_needs_matplotlib(monkeypatch) -> None:
    canvas = ROOT.RCanvas.Create("without matplotlib")
    monkeypatch.setitem(sys.modules, "matplotlib.figure", None)
    with pytest.raises(UnsupportedFeatureError, match="pip install matplotlib"):
        canvas.SaveAs("canvas.png")


def test_a_length_in_pixels_and_in_user_units_lands_where_root_puts_it(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("units")
    canvas.SetSize(100, 100)
    line = canvas.Draw[ROOT.RLine]()
    line.p1 = lengths.RPadPos(RPadLength.Pixel(10), RPadLength.User(0.5))
    line.p2 = lengths.RPadPos(RPadLength.Pixel(90), RPadLength.User(0.5))
    line.line.color = ROOT.RColor("red")
    line.line.width = 2
    image = tmp_path / "units.png"
    assert canvas.SaveAs(str(image)) is True
    red = coloured(image, (255, 0, 0))
    assert red[48:52, 10:90].any()  # a horizontal line half way up, from 10 to 90 pixels


def test_a_pave_texts_lines_are_one_a_row_from_the_top_of_it(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("pave text")
    canvas.SetSize(200, 200)
    pave = canvas.Draw[ROOT.RPaveText]()
    pave.width, pave.height = 0.5, 0.5
    pave.AddLine("top")
    pave.AddLine("bottom")
    pave.text.size = 0.08
    image = tmp_path / "pave.png"
    assert canvas.SaveAs(str(image)) is True
    drawn = ink(image)
    assert drawn.any()
    assert drawn[0:100, 100:200].any() and drawn[100:200, 100:200].any()


def test_an_axis_drawable_labels_each_unit_of_itself_unless_they_are_hidden(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("axes")
    canvas.SetSize(200, 200)
    labelled = canvas.Draw[ROOT.RAxisDrawable]([0.1, 0.5], False, 0.8)
    labelled.SetLabels(["one", "two"])
    numbered = canvas.Draw[ROOT.RAxisDrawable]([0.1, 0.2], False, 0.4)
    numbered.axis.max = 2.0
    hidden = canvas.Draw[ROOT.RAxisDrawable]([0.9, 0.2], True, 0.5)
    hidden.axis.labels.hide = True
    image = tmp_path / "axes.png"
    assert canvas.SaveAs(str(image)) is True
    assert ink(image).any()
    assert canvas.SaveAs(str(tmp_path / "axes.svg")) is True


def test_a_legend_of_a_pad_that_has_no_frame_is_placed_on_the_pad(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("no frame")
    canvas.SetSize(100, 100)
    legend = canvas.Draw[ROOT.RLegend](ROOT.RPadPos(0.0, 0.0), ROOT.RPadExtent(0.5, 0.5))
    legend.onFrame = False
    legend.corner = ROOT.RPave.kTopLeft
    legend.offsetX = legend.offsetY = 0
    legend.fill.style, legend.fill.color = ROOT.RAttrFill.kSolid, ROOT.RColor(0, 0, 255)
    legend.AddEntry("only", "l")
    image = tmp_path / "no-frame.png"
    assert canvas.SaveAs(str(image)) is True
    blue = coloured(image, (0, 0, 255))
    assert blue[0:50, 0:50].any() and not blue[60:, 60:].any()


#: The rows ROOT 6.40.04's page drew an ``H`` of 40 pixels in, at 150 down a pad, by how the
#: text is aligned: standing on that row, centred on it, and hanging from it.
ROWS = {"kLeftBottom": (121, 150), "kLeftCenter": (131, 160), "kLeftTop": (153, 182)}


@pytest.mark.parametrize("align", ROWS)
def test_a_text_is_placed_by_its_baseline_as_roots_page_places_it(tmp_path, align) -> None:
    canvas = ROOT.RCanvas.Create(align)
    canvas.SetSize(100, 300)
    text = canvas.Draw[ROOT.RText](ROOT.RPadPos(0.5, 0.5), "H")
    text.text.align, text.text.size = getattr(ROOT.RAttrText, align), 40
    image = tmp_path / "text.png"
    assert canvas.SaveAs(str(image)) is True
    rows = np.where((_pixels(image)[..., 0] < 0.6).any(axis=1))[0]
    assert abs(rows.min() - ROWS[align][0]) <= 2 and abs(rows.max() + 1 - ROWS[align][1]) <= 1


def test_a_turned_text_is_moved_to_its_baseline_along_its_own_turn(tmp_path) -> None:
    canvas = ROOT.RCanvas.Create("turned")
    canvas.SetSize(300, 100)
    text = canvas.Draw[ROOT.RText](ROOT.RPadPos(0.5, 0.5), "H")
    text.text.align, text.text.size = ROOT.RAttrText.kCenterTop, 40
    text.text.angle = 90
    image = tmp_path / "text.png"
    assert canvas.SaveAs(str(image)) is True
    columns = np.where((_pixels(image)[..., 0] < 0.6).any(axis=0))[0]
    # matplotlib before 3.11 and FreeType hinting on Linux shift a turned glyph's baseline edge
    # by up to three pixels while keeping its span within two pixels of ROOT's 29px
    assert abs(columns.min() - 153) <= 3 and abs(columns.max() + 1 - 182) <= 2
    assert abs(np.ptp(columns) + 1 - 29) <= 2
