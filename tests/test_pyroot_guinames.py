"""ROOT's window names, recorded: the canvas window, the browser and the fit panel.

These are stage 5 of the rendering plan - the GUI tier's classes answering state
instead of refusing - and the tests need no display, which is the acceptance.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import Function, Histogram, TRandom3
from xrdroot.errors import UnsupportedFeatureError


def gaussian() -> Histogram:
    """A histogram of two thousand normal numbers, ready to fit."""
    made = Histogram.book("h", (20, -3, 3))
    made.fill(TRandom3(1).gaus(0.0, 1.0, n=2000))
    return made


def test_the_canvas_window_shows_its_canvas_and_saves_it_when_asked(tmp_path: Any) -> None:
    canvas = ROOT.TCanvas("recorded", "", 700, 500)
    window = ROOT.TRootCanvas(canvas, title="mine")
    assert window.GetCanvas() is canvas
    assert window.IsVisible() is False
    window.Show()
    assert window.IsVisible() is True
    assert " visible" in repr(window)
    assert window.SaveCanvas() is False
    assert window.SaveCanvas(str(tmp_path / "saved.png")) is True
    assert (tmp_path / "saved.png").stat().st_size > 100


def test_the_canvas_window_hides_and_closes_as_a_window_does() -> None:
    window = ROOT.TRootCanvas(ROOT.TCanvas("closed", "", 700, 500))
    assert window.GetWindowName() == "Canvas"
    window.Show()
    window.Hide()
    assert window.IsVisible() is False
    window.Close()
    assert window.calls == ["Show", "Hide", "Close"]
    assert " visible" not in repr(window)


def test_the_browser_window_records_what_was_opened_and_named() -> None:
    browser = ROOT.TBrowser()
    window = ROOT.TRootBrowser(browser, "browser")
    assert window.GetBrowser() is browser
    assert window.arguments == (browser,)
    assert window.GetWindowName() == "browser"
    window.Open()
    window.SetWindowName("renamed")
    assert window.GetWindowName() == "renamed"
    assert window.calls == ["Open", "SetWindowName"]


def test_the_fit_panel_performs_the_fit_it_was_modelled_with() -> None:
    panel = ROOT.TFitPanel()
    assert panel.GetWindowName() == "Fit Panel"
    assert panel.PerformFit() is None
    assert panel.GetFitResult() is None
    panel.SetModel(gaussian(), Function("g", "gaus"))
    panel.SetOptions("Q")
    assert panel.GetOptions() == "Q"
    found = panel.PerformFit()
    assert found is not None
    assert panel.GetFitResult() is found
    assert panel.calls[-1] == "PerformFit"


def test_the_fit_panel_takes_its_function_on_its_own() -> None:
    panel = ROOT.TFitPanel()
    function = Function("g", "gaus")
    panel.SetModel(gaussian())
    panel.SetFitFunction(function)
    assert panel.GetFitFunction() is function
    assert panel.PerformFit() is not None


def test_the_structure_viewer_keeps_what_it_shows_and_the_colours_it_is_given() -> None:
    shown = ROOT.TList()
    viewer = ROOT.TStructViewer(shown)
    assert viewer.GetFrame().GetWindowName() == "Struct Viewer"
    assert viewer.GetPointer() is shown
    viewer.SetPointer(None)
    assert viewer.GetPointer() is shown
    other = ROOT.TList()
    viewer.SetPointer(other, "TList")
    assert viewer.GetPointer() is other
    assert viewer.GetLinksVisibility() is True
    viewer.SetLinksVisibility(False)
    assert viewer.GetLinksVisibility() is False
    viewer.Draw()
    assert viewer.IsVisible() is True


def test_a_type_given_a_colour_twice_is_black_where_no_screen_tells_the_pixels() -> None:
    viewer = ROOT.TStructViewer()
    viewer.SetColor("TH1F", 4)
    assert viewer.GetColor("TH1F").GetNumber() == 4
    viewer.SetColor("TH1F", 2)
    assert viewer.GetColor("TH1F").GetNumber() == 1
    assert isinstance(viewer.GetColor("TGraph"), ROOT.TColor)


def test_the_structure_viewer_refuses_the_memory_no_object_here_has() -> None:
    viewer = ROOT.TStructViewer()
    for asked in (viewer.GetLevelMembersCount, viewer.GetLevelSize):
        with pytest.raises(UnsupportedFeatureError, match="bytes compiled C"):
            asked()


def test_every_pixel_is_black_and_every_colour_the_pixel_0_without_a_screen() -> None:
    colour = ROOT.gROOT.GetColor(4)
    assert (colour.GetPixel(), ROOT.TColor.Number2Pixel(4)) == (0, 0)
    assert ROOT.TColor.RGB2Pixel(10, 20, 30) == 0
    assert ROOT.TColor.GetColor(0xFF0000) == 1


def test_a_number_cast_to_a_kind_of_camera_is_that_camera() -> None:
    assert ROOT.TGLViewer.ECameraType(3) == ROOT.TGLViewer.kCameraOrthoXOY
