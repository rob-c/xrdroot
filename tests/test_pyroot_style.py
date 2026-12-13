"""``gStyle``, ROOT's named styles, ``TColor`` and the palettes, as macros use them."""

from __future__ import annotations

import copy

import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session  # noqa: F401
from xrdroot.pyroot.graphics import colors, style


@pytest.fixture(autouse=True)
def style_is_left_as_it_was(request):
    """Put the session's style back after every test in this file.

    These are the suite's tests that set ``gStyle`` about, and a histogram copies its
    axes' label and title sizes and the y axis's title offset from it as the histogram is
    made: the 0.1 a test here writes would otherwise be in the bytes of the next file to
    write one, in whichever worker ran the pair. Asking for ``fresh_session`` here makes
    the order the suite depends on explicit - the style is made fresh, that style is
    saved, and it is given its own numbers back and made current again as the test ends,
    since a test here may have put a style of its own name in its place.
    """
    request.getfixturevalue("fresh_session")
    was = style.current_style()
    kept = copy.deepcopy(was)
    yield
    kept.Copy(was)
    was.cd()


def test_every_field_of_a_style_has_a_set_and_a_get():
    ROOT.gStyle.SetStatX(0.9)
    ROOT.gStyle.SetOptTitle(0)
    ROOT.gStyle.SetPadGridX(True)
    ROOT.gStyle.SetStatFormat("4.2f")
    assert ROOT.gStyle.GetStatX() == 0.9 and ROOT.gStyle.GetOptTitle() == 0
    assert ROOT.gStyle.GetPadGridX() == 1 and ROOT.gStyle.GetStatFormat() == "4.2f"
    ROOT.gStyle.SetHistLineWidth()  # the default, as a Set with no argument keeps it
    assert ROOT.gStyle.GetHistLineWidth() == 1
    with pytest.raises(AttributeError, match="TStyle has SetNothing"):
        ROOT.gStyle.SetNothing(1)


def test_an_axis_field_is_set_for_each_axis_named_and_the_title_for_none():
    ROOT.gStyle.SetLabelSize(0.05, "xy")
    ROOT.gStyle.SetTitleSize(0.07, "")
    ROOT.gStyle.SetTitleFontSize(0.06)
    assert ROOT.gStyle.GetLabelSize("X") == 0.05 and ROOT.gStyle.GetLabelSize("Y") == 0.05
    assert ROOT.gStyle.GetLabelSize("Z") == 0.035 and ROOT.gStyle.GetLabelSize() == 0.05
    assert ROOT.gStyle.GetTitleFontSize() == 0.06 and ROOT.gStyle.GetTitleSize("") == 0.06


@pytest.mark.parametrize(
    ("mode", "expected"),
    [(0, 0), (1111, 1111), ("nemr", 1111), ("ne", 11), ("neMRuoI", 2112211)],
)
def test_opt_stat_takes_digits_or_roots_letters(mode, expected):
    ROOT.gStyle.SetOptStat(mode)
    assert ROOT.gStyle.GetOptStat() == expected


def test_opt_stat_refuses_a_letter_it_does_not_know():
    with pytest.raises(ValueError, match="'x' is not one"):
        ROOT.gStyle.SetOptStat("nex")


def test_set_style_makes_the_named_style_current_and_get_style_finds_it():
    ROOT.set_style("Plain")
    assert ROOT.gStyle.GetName() == "Plain" and ROOT.gStyle.GetCanvasColor() == 0
    assert ROOT.gStyle.GetLabelFont("x") == 62 and repr(ROOT.gStyle) == "<TStyle 'Plain'>"
    atlas = ROOT.get_style("ATLAS")
    assert atlas.GetOptStat() == 0 and atlas.GetTitleOffset("Y") == 1.4
    assert ROOT.get_style("Nothing") is None
    with pytest.raises(ValueError, match="there is no style 'Nothing'"):
        ROOT.set_style("Nothing")
    mine = ROOT.TStyle("Mine", "my own")
    assert ROOT.get_style("Mine") is mine and mine.GetTitle() == "my own"
    mine.cd()
    assert ROOT.gStyle.GetName() == "Mine"


def test_a_style_is_copied_and_reset():
    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetLabelSize(0.1, "x")
    ROOT.gStyle.SetPalette(55)
    other = ROOT.TStyle("Other")
    ROOT.gStyle.Copy(other)
    assert other.GetOptStat() == 0 and other.GetLabelSize("x") == 0.1
    assert other.custom_palette() == ROOT.gStyle.custom_palette()
    other.Reset()
    assert other.GetOptStat() == 1111 and other.GetLabelSize("x") == 0.035


def test_set_opt_fit_and_pad_ticks():
    ROOT.gStyle.SetOptFit()
    ROOT.gStyle.SetPadTickX(1)
    assert ROOT.gStyle.GetOptFit() == 1 and ROOT.gStyle.GetPadTickX() == 1


def test_a_palette_is_one_of_roots_by_number_or_name_or_one_of_ones_own():
    assert ROOT.gStyle.custom_palette() is None  # kBird, until told
    assert ROOT.gStyle.GetNumberOfColors() == 255
    first = ROOT.gStyle.GetColorPalette(0)
    assert colors.rgb_of(first) == pytest.approx((53 / 255, 42 / 255, 134 / 255), abs=0.01)
    ROOT.gStyle.SetPalette(ROOT.kRainBow)
    rainbow = ROOT.gStyle.custom_palette()
    assert len(rainbow) == 255 and colors.rgb_of(rainbow[0]) == pytest.approx((0, 0, 99 / 255))
    ROOT.gStyle.SetPalette(ROOT.kRainBow)
    assert ROOT.gStyle.custom_palette() == rainbow  # laid once
    ROOT.gStyle.SetPalette(1)
    assert ROOT.gStyle.custom_palette() == [*range(51, 100), 632]  # as ROOT 6.40's is
    ROOT.gStyle.SetPalette(3, [2, 3, 4])
    assert ROOT.gStyle.palette() == [2, 3, 4] and ROOT.gStyle.GetColorPalette(4) == 3
    ROOT.gStyle.SetPalette(ROOT.kBird)
    assert ROOT.gStyle.custom_palette() is None


def test_the_fifty_colours_root_began_with_are_palette_0_and_the_first_few_any_up_to_50():
    ROOT.gStyle.SetPalette(0)
    assert len(ROOT.gStyle.palette()) == 50 and ROOT.gStyle.palette()[::16] == [19, 27, 41, 2]
    ROOT.gStyle.SetPalette(7)
    assert ROOT.gStyle.palette() == [19, 18, 17, 16, 15, 14, 13]


#: A colour a third of the way along each of ROOT's palettes from 51, as ROOT 6.40.04 prints it.
THIRDS = """
0f0148 565656 8a1e02 3c3a63 1caac8 e8bd08 0a98cd 26752f 331a04 6f00a9 000834 3000e6 425e44 9fb4c2
698055 537478 523b47 186e10 d1a53e f08549 175f72 b0a485 a65791 ae3c60 b22129 83633e 3d6030 495954
533b29 be8610 5f3257 595f73 6c7249 63de60 7daeb2 6d60c0 94c6df 788466 88bd97 954a2c daa48d 8f908d
3d4542 471422 9d7862 695433 592512 ae7e2f 9f481c a71808 885f32 3f5e63 9c2935 a8b3dd 85a8d1 792036
118049 50713e 3b76ca 45291a 276a57 244d71 575c6d
""".split()


def test_every_palette_of_roots_is_laid_in_its_own_colours(capfd):
    """``palettes.C`` draws with them all."""
    found = []
    for number in range(51, 114):
        ROOT.gStyle.SetPalette(number)
        found.append(ROOT.gROOT.GetColor(ROOT.gStyle.GetColorPalette(85)).AsHexString()[1:])
    assert found == THIRDS
    last = ROOT.gStyle.palette()
    ROOT.gStyle.SetPalette(114)
    assert capfd.readouterr().err == "Error in <SetPalette>: Unknown palette number 114\n"
    assert ROOT.gStyle.palette() == last


def test_tcolor_finds_a_colour_by_value_or_makes_it():
    assert ROOT.TColor.GetColor("#ff0000") == 2 and ROOT.TColor.GetColor(1.0, 0.0, 0.0) == 2
    made = ROOT.TColor.GetColor(10, 20, 30)
    assert made == ROOT.TColor.GetFreeColorIndex() - 1 == 1179  # after kBird's, as in ROOT
    assert ROOT.TColor.GetColor(10, 20, 30) == made
    with pytest.raises(ValueError, match="'red' is not"):
        ROOT.TColor.GetColor("red")
    with pytest.raises(TypeError, match="not 2 arguments"):
        ROOT.TColor.GetColor(1, 2)


def test_tcolor_reads_an_opacity_from_the_last_two_of_eight_hex_places():
    color = ROOT.gROOT.GetColor(ROOT.TColor.GetColor("#b0b0b077"))
    assert round(color.GetRed(), 6) == 0.690196 and round(color.GetAlpha(), 6) == 0.466667


def test_a_tcolor_is_a_colour_of_the_table():
    c = ROOT.TColor(1500, 0.5, 0.25, 1.0, "mine", 0.5)
    assert (c.GetNumber(), c.GetName(), c.GetAlpha()) == (1500, "mine", 0.5)
    assert (c.GetRed(), c.GetGreen(), c.GetBlue()) == (0.5, 0.25, 1.0)
    c.SetRGB(1.0, 1.0, 1.0)
    c.SetAlpha(1.0)
    assert c.AsHexString() == "#ffffff" and repr(c) == "<TColor 1500 #ffffff>"
    assert ROOT.TColor().GetName() == "Color1501"


def test_colours_made_brighter_darker_or_transparent():
    bright, dark = ROOT.TColor.GetColorBright(2), ROOT.TColor.GetColorDark(2)
    assert colors.rgb_of(bright)[0] == 1.0 and colors.rgb_of(dark)[0] == pytest.approx(0.7)
    see_through = ROOT.TColor.GetColorTransparent(4, 0.3)
    assert colors.ALPHA[see_through] == 0.3


def test_a_gradient_colour_table_becomes_the_palette():
    first = ROOT.TColor.CreateGradientColorTable(
        3, [0.0, 0.5, 1.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], 50
    )
    assert ROOT.TColor.GetNumberOfColors() == 50 and ROOT.TColor.GetPalette()[0] == first
    assert colors.rgb_of(first) == (1.0, 0.0, 0.0)
    ROOT.TColor.CreateGradientColorTable(2, [0, 1], [0, 1], [0, 1], [0, 1], 10, 1.0, False)
    assert ROOT.TColor.GetNumberOfColors() == 50
    ROOT.TColor.SetPalette(2, [5, 6])
    assert ROOT.gStyle.palette() == [5, 6]


def test_the_style_module_knows_its_names():
    assert style.gStyle.GetName() == "Modern" and "Classic" in style.STYLES


def test_a_palette_by_number_takes_a_null_for_its_colours_and_an_opacity():
    from xrdroot.pyroot.graphics import colors

    ROOT.gStyle.SetPalette(ROOT.kBird, 0, 0.6)
    laid = ROOT.gStyle.palette()
    assert len(laid) == 255 and colors.ALPHA[laid[0]] == pytest.approx(0.6)
    ROOT.gStyle.SetPalette(ROOT.kBird, 0)  # the same colours, opaque again
    assert ROOT.gStyle.palette() == laid and colors.ALPHA[laid[0]] == 1.0
    ROOT.gStyle.SetPalette(62, 0, 0.5)
    laid = ROOT.gStyle.palette()
    ROOT.gStyle.SetPalette(62)
    assert ROOT.gStyle.palette() == laid and colors.ALPHA[laid[3]] == 1.0


def _drawn_in_ninths():
    hist = ROOT.TH1F("inthepad", "", 9, 0.0, 9.0)
    for at in range(9):
        hist.Fill(at + 0.5, 10 - abs(at - 4))
    return hist


def test_an_option_of_the_stats_set_on_the_current_style_paints_the_pad_again():
    canvas, hist = ROOT.TCanvas("painted", ""), _drawn_in_ninths()
    hist.Draw()
    ROOT.gPad.GetListOfPrimitives().Add(ROOT.TLine(0, 0, 1, 1))
    ROOT.TLine(0, 0, 1, 1).Draw()  # has no functions to look through
    ROOT.TGraph(2).Draw("L")  # has, and no box among them
    assert hist.GetListOfFunctions().FindObject("stats") is None
    ROOT.gStyle.SetOptStat(1100)
    box = hist.GetListOfFunctions().FindObject("stats")
    assert box is not None and not canvas.IsModified()
    ROOT.gStyle.SetOptStat(11)
    ROOT.gStyle.SetOptFit(1)
    assert (box.GetOptStat(), box.GetOptFit()) == (11, 1)


def test_a_style_that_is_not_the_current_one_paints_nothing():
    _canvas, hist = ROOT.TCanvas("unpainted", ""), _drawn_in_ninths()
    hist.Draw()
    ROOT.TStyle("aside", "").SetOptStat(11)
    assert hist.GetListOfFunctions().FindObject("stats") is None


def test_a_fit_draws_its_histogram_unless_the_pad_has_it_or_the_option_says_not_to():
    hist, other = _drawn_in_ninths(), _drawn_in_ninths()
    hist.Fit("gaus", "q0")
    hist.Fit("gaus", "qn")
    assert not ROOT.gPad  # neither asked for a drawing
    hist.Fit("gaus", "q")
    assert ROOT.gPad.GetName() == "c1"  # ROOT makes its default canvas for it
    ROOT.gPad.Modified(False)
    hist.Fit("gaus", "q")
    assert list(ROOT.gPad.GetListOfPrimitives()) == [hist]
    assert ROOT.gPad.IsModified()
    other.Fit("gaus", "q", "same")
    assert len(ROOT.gPad.primitives) == 2
    ROOT.TH1F("empty", "", 2, 0.0, 1.0).Fit("gaus", "q")
    assert len(ROOT.gPad.primitives) == 2  # nothing was fitted, and nothing drawn
