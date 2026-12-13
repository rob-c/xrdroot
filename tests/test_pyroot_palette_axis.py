"""``TPaletteAxis``: the scale beside a ``COLZ`` histogram, as ROOT 6.40.04 makes and answers it.

The colours and places asserted are what ROOT answered of the same histogram.
"""

from __future__ import annotations

import importlib

import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session  # noqa: F401
from xrdroot.pyroot.graphics import snapshot
from xrdroot.pyroot.graphics.paletteaxis import TPaletteAxis


@pytest.fixture
def _canvas():
    canvas = ROOT.TCanvas("c", "c", 700, 500)
    yield canvas
    canvas.Close()


def _histogram():
    made = ROOT.TH2D("h", "h;x;y;zt", 4, 0, 4, 4, 0, 4)
    made.Fill(1, 1, 5)
    made.Fill(2, 2, 3)
    return made


def _painted(canvas, option="colz"):
    hist = _histogram()
    hist.Draw(option)
    canvas.Update()
    return hist, hist.GetListOfFunctions().FindObject("palette")


def test_a_palette_is_a_pave_with_an_axis_of_its_own():
    """ROOT's own constructor call: new TPaletteAxis(4.05, 0, 4.5, 4, h)."""
    hist = _histogram()
    palette = TPaletteAxis(4.05, 0.0, 4.5, 4.0, hist)
    assert ROOT.TPaletteAxis is TPaletteAxis and issubclass(TPaletteAxis, ROOT.TPave)
    assert (palette.ClassName(), palette.GetName()) == ("TPaletteAxis", "palette")
    assert palette.GetHistogram() is hist
    assert (palette.GetX1(), palette.GetX1NDC(), palette.GetBorderSize()) == (4.05, 0.0, 4)
    axis = palette.GetAxis()
    assert (axis.GetWmin(), axis.GetWmax(), axis.GetTitle()) == (0.0, 0.0, "zt")


def test_a_palette_may_have_a_range_or_an_axis_in_place_of_a_histogram():
    ranged = TPaletteAxis(0.9, 0.1, 0.95, 0.9, 2.0, 7.0)
    assert (ranged.GetAxis().GetWmin(), ranged.GetAxis().GetWmax()) == (2.0, 7.0)
    assert ranged.GetHistogram() is None
    hist = _histogram()
    hist.GetZaxis().SetLabelSize(0.06)
    assert TPaletteAxis(0.9, 0.1, 0.95, 0.9, hist.GetZaxis()).GetAxis().GetLabelSize() == 0.06
    assert TPaletteAxis().GetName() == ""
    assert (ranged.GetBinColor(1, 1), ranged.GetValueColor(3.0)) == (0, 0)
    ranged.UnZoom()  # of nothing


def test_painting_colz_puts_the_palette_first_among_the_functions(_canvas):
    hist, palette = _painted(_canvas)
    assert [one.GetName() for one in hist.GetListOfFunctions()] == ["palette", "stats"]
    place = palette.GetX1NDC(), palette.GetY1NDC(), palette.GetX2NDC(), palette.GetY2NDC()
    assert place == pytest.approx((0.905, 0.1, 0.95, 0.9))
    assert palette.GetX1() == pytest.approx(4.025) and palette.GetX2() == pytest.approx(4.25)
    _canvas.Update()  # the one palette, made once
    assert hist.GetListOfFunctions().FindObject("palette") is palette
    assert [one for one, _ in snapshot.prepare(_canvas)].count(palette) <= 1


def test_a_histograms_functions_are_listed_as_a_list_of_paves(_canvas, capsys):
    hist, _ = _painted(_canvas)
    hist.SetStats(0)
    hist.GetListOfFunctions().ls()
    assert capsys.readouterr().out == (
        "OBJ: TList\tTList\tDoubly linked list : 0\n"
        " OBJ: TPaletteAxis\tpalette  \tX1= 4.025000 Y1=0.000000 X2=4.250000 Y2=4.000000\n"
    )


def test_a_palette_moved_stays_where_it_was_put(_canvas):
    _, palette = _painted(_canvas)
    palette.SetX1NDC(0.92)
    palette.SetX2NDC(0.97)
    _canvas.Modified()
    _canvas.Update()
    assert (palette.GetX1NDC(), palette.GetX2NDC()) == (0.92, 0.97)


@pytest.mark.parametrize("option", ["col", "box"])
def test_a_histogram_drawn_again_without_z_has_no_palette(option, _canvas):
    hist, _ = _painted(_canvas)
    hist.Draw(option)
    _canvas.Update()
    assert [one.GetName() for one in hist.GetListOfFunctions()] == ["stats"]


def test_a_palette_says_the_colour_of_a_bin_and_of_a_value(_canvas):
    _hist, palette = _painted(_canvas)
    colours = [palette.GetBinColor(2, 2), palette.GetBinColor(3, 3)]
    assert [*colours, palette.GetValueColor(2.5), palette.GetValueColor(99)] == [
        936, 1089, 1064, 1140,
    ]  # fmt: skip


def test_a_palettes_attributes_are_its_histograms_z_axiss(_canvas):
    hist, palette = _painted(_canvas)
    palette.SetLabelSize(0.07)
    palette.SetTitleOffset(0.5)
    palette.SetTitle("events")
    axis = hist.GetZaxis()
    assert (axis.GetLabelSize(), axis.GetTitleOffset(), axis.GetTitle()) == (0.07, 0.5, "events")
    alone = TPaletteAxis(0.9, 0.1, 0.95, 0.9, 2.0, 7.0)
    alone.SetLabelSize(0.07)
    alone.SetTitle("range")
    alone.SetLineWidth(3)
    own = alone.GetAxis()
    assert (own.GetLabelSize(), own.GetTitle(), own.GetLineWidth()) == (0.07, "range", 3)
    with pytest.raises(AttributeError):
        alone.SetNothingOfTheKind(1)


def test_unzoom_forgets_the_least_and_the_most_the_histogram_was_given(_canvas):
    hist, palette = _painted(_canvas)
    hist.SetMinimum(2)
    palette.UnZoom()
    assert hist.GetMinimumStored() == -1111
    solid = ROOT.TH3D("solid", "", 2, 0, 2, 2, 0, 2, 2, 0, 2)
    solid.SetMinimum(2)  # which ROOT leaves to one of three dimensions
    TPaletteAxis(0.9, 0.1, 0.95, 0.9, solid).UnZoom()
    assert solid.GetMinimumStored() == 2


@pytest.mark.parametrize("name", [
    "axisnames", "boxes", "boxplot", "colourlevels", "contourfill", "extents", "histlayers",
    "paletteaxis",
])  # fmt: skip
def test_the_canvas_package_has_its_engines_modules_by_their_names(name):
    engine = importlib.import_module(f"pycanvas.{name}")
    assert importlib.import_module(f"xrdroot.canvas.{name}") is engine


def test_a_palette_is_logarithmic_as_the_pad_is_unless_told(_canvas):
    hist, palette = _painted(_canvas)
    assert palette.GetLog() == 0
    _canvas.SetLogz()
    assert palette.GetLog() == 1
    assert [palette.GetValueColor(value) for value in (5, 0.5, 0.01)] == [1038, 1166, 1127]
    hist.SetContour(3, [0.1, 1.0, 4.0])
    assert [palette.GetValueColor(value) for value in (5, 0.5, 0.01)] == [1008, 1178, 1008]
    palette.SetLog(1)
    assert palette.GetLog() == 0
    other = _histogram()
    palette.SetHistogram(other)
    assert palette.GetHistogram() is other
