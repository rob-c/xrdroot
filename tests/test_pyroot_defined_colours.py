"""``TColor::DefinedColors``: whether colours have been defined since it was last asked.

Every answer here is the one ROOT 6.40.04 printed for the same calls in a macro. ROOT counts a
colour twice as it is made by index - its constructor, and the ``SetRGB`` in it - once each
time its RGB is set, and once for each colour of a gradient table; more than fifty since the
last asking is a yes.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session  # noqa: F401

#: Three stops of a gradient: blue, through red, to yellow.
STOPS, RED, GREEN, BLUE = [0.0, 0.5, 1.0], [0.0, 1.0, 1.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]


def _made(count: int) -> bool:
    """``count`` new colours made by index, and what ``DefinedColors`` says of them."""
    for _ in range(count):
        ROOT.TColor(ROOT.TColor.GetFreeColorIndex(), 0.1, 0.2, 0.3)
    return ROOT.TColor.DefinedColors()


def _table(count: int, **more: bool) -> bool:
    ROOT.TColor.CreateGradientColorTable(3, STOPS, RED, GREEN, BLUE, count, **more)
    return ROOT.TColor.DefinedColors()


def test_a_session_s_first_asking_says_yes_for_roots_own_colours_and_its_second_no() -> None:
    assert ROOT.TColor.DefinedColors() is True
    assert ROOT.TColor.DefinedColors() is False


def test_twenty_six_colours_made_are_defined_colours_and_twenty_five_are_not() -> None:
    ROOT.TColor.DefinedColors()
    assert [_made(n) for n in (0, 1, 2, 10, 20, 24, 25)] == [False] * 7
    assert [_made(n) for n in (26, 30, 40, 48, 49, 50, 51, 52, 60)] == [True] * 9


def test_each_asking_counts_from_the_one_before_so_small_batches_never_add_up() -> None:
    ROOT.TColor.DefinedColors()
    assert [_made(20), _made(20), _made(20)] == [False, False, False]


def test_an_rgb_set_counts_once_and_an_opacity_set_not_at_all() -> None:
    ROOT.TColor.DefinedColors()
    red = ROOT.gROOT.GetColor(2)
    for step in range(50):
        red.SetRGB(0.5, 0.01 * step, 0.2)
    assert ROOT.TColor.DefinedColors() is False
    for step in range(51):
        red.SetRGB(0.5, 0.01 * step, 0.2)
    assert ROOT.TColor.DefinedColors() is True
    for _ in range(200):
        red.SetAlpha(0.5)
    assert ROOT.TColor.DefinedColors() is False


def test_a_gradient_table_counts_each_of_its_colours_once() -> None:
    ROOT.TColor.DefinedColors()
    assert _table(50) is False
    assert _table(51) is True
    assert _table(51, setPalette=False) is True


def test_a_colour_made_see_through_counts_as_one_made_by_index() -> None:
    ROOT.TColor.DefinedColors()
    for step in range(26):
        ROOT.TColor.GetColorTransparent(2, 0.01 * (step + 1))
    assert ROOT.TColor.DefinedColors() is True
    for step in range(25):
        ROOT.TColor.GetColorTransparent(3, 0.01 * (step + 1))
    assert ROOT.TColor.DefinedColors() is False


def test_a_palette_is_defined_colours_the_first_time_it_is_laid_and_kbird_never() -> None:
    """ROOT lays ``kBird`` as a session starts, so shading with it - which here lays it -
    defines nothing; another palette is 255 new colours once, and none when asked for again."""
    ROOT.TColor.DefinedColors()
    answers = []
    for number in (ROOT.kViridis, ROOT.kViridis, ROOT.kBird):
        ROOT.gStyle.SetPalette(number)
        ROOT.gStyle.GetColorPalette(0)
        answers.append(ROOT.TColor.DefinedColors())
    assert answers == [True, False, False]
    ROOT.gStyle.SetPalette(ROOT.kRainBow, None, 0.5)
    assert ROOT.TColor.DefinedColors() is True
    ROOT.gStyle.SetPalette(1)
    assert ROOT.TColor.DefinedColors() is False


def test_told_to_it_says_yes_always_until_it_is_told_to_count_again() -> None:
    ROOT.TColor.DefinedColors()
    assert ROOT.TColor.DefinedColors(1) is True
    assert [ROOT.TColor.DefinedColors(), ROOT.TColor.DefinedColors()] == [True, True]
    assert ROOT.TColor.DefinedColors(-1) is False
    assert ROOT.TColor.DefinedColors() is False


def test_told_to_count_again_it_counts_from_then_whatever_was_made_before() -> None:
    ROOT.TColor.DefinedColors()
    for _ in range(60):
        ROOT.TColor(ROOT.TColor.GetFreeColorIndex(), 0.1, 0.2, 0.3)
    assert ROOT.TColor.DefinedColors(-1) is False
    assert ROOT.TColor.DefinedColors() is False
    assert _made(26) is True


def test_a_canvas_is_made_json_for_the_web_after_colours_are_always_to_be_stored() -> None:
    """ROOT's regression test of issue 20018, which crashed ROOT: ``DefinedColors(1)`` and
    then a canvas serialised as the web display serialises one."""
    ROOT.gROOT.SetBatch(True)
    ROOT.TColor.DefinedColors(1)
    canvas = ROOT.TCanvas("c_regression_20018", "Basic ROOT Plot", 800, 600)
    drawn = ROOT.TH1F("h_regression_20018", "Example Histogram;X axis;Entries", 100, 0, 10)
    drawn.FillRandom("gaus", 1000)
    drawn.Draw()
    canvas.Update()
    json = ROOT.TWebCanvas.CreateCanvasJSON(canvas, 23, True)
    assert len(json.Data()) > 0
    drawn.SetDirectory(None)
