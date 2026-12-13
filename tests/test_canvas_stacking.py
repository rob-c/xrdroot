"""What stands over what on a pad: the frame and its axes under the stats box and a legend.

``THistPainter`` paints the frame and the axes as part of the histogram, then the stats
box it hangs on it, and the pad paints a legend drawn afterwards over all of them. The
frame's outline is drawn here last of all, once the pad's range is known, so these check
the pixels: where the frame's line runs under an opaque box, the box is what shows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT

#: The canvas the pictures are drawn on, in pixels.
WIDTH, HEIGHT = 600, 400

#: How dark a pixel must be to count as a line: the frame's is black.
DARK = 100


def _picture(path: Path) -> Any:
    from PIL import Image

    return np.asarray(Image.open(path).convert("L"), dtype=int)


def _histogram(name: str) -> Any:
    made = ROOT.TH1F(name, "a gaussian", 50, -4, 4)
    random = ROOT.TRandom3(5)
    for _ in range(2000):
        made.Fill(random.Gaus())
    return made


def _frame_lines(pixels: Any, pad: Any) -> tuple[int, int]:
    """The rows and columns of the frame's top and right-hand lines, in the picture."""
    height, width = pixels.shape
    return round(pad.GetTopMargin() * height), round((1.0 - pad.GetRightMargin()) * width)


def _line_across(band: Any) -> bool:
    """Whether a row of ``band`` is mostly dark: a line running across it."""
    return bool((band <= DARK).mean(axis=1).max() >= 0.5)


def _line_down(band: Any) -> bool:
    """Whether a column of ``band`` is mostly dark: a line running down it."""
    return bool((band <= DARK).mean(axis=0).max() >= 0.5)


def test_a_legend_drawn_after_the_histogram_hides_the_frames_line_beneath_it(
    tmp_path: Path,
) -> None:
    pytest.importorskip("PIL")
    canvas = ROOT.TCanvas("stacked_legend", "", WIDTH, HEIGHT)
    histogram = _histogram("stacked_legend_h")
    histogram.SetStats(0)
    histogram.Draw()
    ROOT.TLegend(0.45, 0.45, 0.95, 0.97).Draw()  # over the frame's top-right corner
    canvas.SaveAs(str(tmp_path / "legend.png"))
    pixels = _picture(tmp_path / "legend.png")
    top, _right = _frame_lines(pixels, canvas)
    canvas.Close()
    width = pixels.shape[1]
    across = slice(round(0.55 * width), round(0.85 * width))
    assert not _line_across(pixels[top - 1: top + 2, across])


def test_the_stats_box_a_histogram_already_has_hides_the_frame_where_it_overlaps_it(
    tmp_path: Path,
) -> None:
    """A histogram drawn before carries its stats box - as one read from ROOT's own files
    does - and that box is painted with the histogram, over the frame drawn for it."""
    pytest.importorskip("PIL")
    histogram = _histogram("stacked_stats_h")
    first = ROOT.TCanvas("stacked_first", "", WIDTH, HEIGHT)
    histogram.Draw()
    first.Update()  # the stats box is made, and kept with the histogram
    canvas = ROOT.TCanvas("stacked_stats", "", WIDTH, HEIGHT)
    histogram.Draw()
    canvas.SaveAs(str(tmp_path / "stats.png"))
    pixels = _picture(tmp_path / "stats.png")
    top, right = _frame_lines(pixels, canvas)
    first.Close()
    canvas.Close()
    height, width = pixels.shape
    inside_rows = slice(top + 4, round(0.20 * height))  # inside the box, below the frame's top
    inside_columns = slice(round(0.82 * width), right - 3)  # inside the box, left of its right
    assert not _line_down(pixels[inside_rows, right - 1: right + 2])
    assert not _line_across(pixels[top - 1: top + 2, inside_columns])


def test_painting_a_stack_gives_its_frame_the_stacks_titles_and_keeps_its_range() -> None:
    """ROOT's ``Paint`` titles the frame each time: an axis title given by hand lasts until then
    if the stack's title has axis titles, and its range and its limits are the pad's."""
    stack, held = ROOT.THStack("hs", "st;sx;sy"), ROOT.TH1D("held", "one;its x;its y", 4, 0, 4)
    stack.Add(held)
    canvas = ROOT.TCanvas("stacked", "", 400, 400)
    stack.Draw("hist")
    canvas.Update()
    axis = stack.GetXaxis()
    axis.SetTitle("mine")
    axis.SetRangeUser(1, 3)
    stack.SetMaximum(20)
    canvas.Modified()
    canvas.Update()
    assert (axis.GetTitle(), axis.GetFirst(), axis.GetLast()) == ("sx", 2, 3)
    assert [canvas.GetUxmin(), canvas.GetUxmax(), canvas.GetUymax()] == [1, 3, 20]
    stack.SetTitle("plain")
    axis.SetTitle("mine")
    canvas.Modified()
    canvas.Update()
    assert (axis.GetTitle(), stack.GetHistogram().GetTitle()) == ("mine", "plain")
    empty = ROOT.THStack("none", "")
    empty.Draw()
    canvas.Update()
    assert empty.GetHistogram() is None
    canvas.Close()


def test_a_frame_with_no_heights_kept_for_it_is_drawn_over_what_came_before() -> None:
    """Nothing owned the frame - no data was painted - so it stands over the pad's drawing."""
    from xrdroot.canvas.scene import Scene

    scene = Scene.__new__(Scene)
    scene.depth, scene.frame_depth, scene.owner = 7, None, None
    with scene.in_frame():
        scene.layer()  # drawn at the next height, above the seven before it
    assert scene.depth == 8
    scene.keep_frame("anything")  # no owner: nothing kept
    assert scene.frame_depth is None
    scene.depth, scene.frame_depth = 20, 3
    with scene.in_frame():
        scene.layer()  # drawn at the kept height, just above the owner's data
        assert scene.depth == 4
    assert scene.depth == 20  # and what follows carries on above everything drawn


def _boxed_bottom_line(tmp_path: Path, name: str, again: bool) -> bool:
    """Whether the frame's bottom line shows through an opaque box drawn over it after the
    histogram - its axes drawn ``again`` with ``AXIS SAME`` after the box, or not."""
    canvas = ROOT.TCanvas(name, "", WIDTH, HEIGHT)
    histogram = _histogram(f"{name}_h")
    histogram.SetStats(0)
    histogram.Draw()
    box = ROOT.TBox(-2.0, -20.0, 2.0, 20.0)  # across the frame's bottom line, the x axis
    box.SetFillStyle(1001)
    box.SetFillColor(ROOT.kYellow)
    box.Draw()
    if again:
        histogram.Draw("AXIS SAME")
    canvas.SaveAs(str(tmp_path / f"{name}.png"))
    pixels = _picture(tmp_path / f"{name}.png")
    bottom = round((1.0 - canvas.GetBottomMargin()) * pixels.shape[0])
    canvas.Close()
    width = pixels.shape[1]
    inside = slice(round(0.42 * width), round(0.58 * width))  # within the box, between ticks
    return _line_across(pixels[bottom - 2: bottom + 3, inside])


def test_the_owners_axes_drawn_again_stand_over_what_was_drawn_between(tmp_path: Path) -> None:
    """``RooPlot::Draw`` ends with its frame's ``Draw("AXISSAME")``, so ROOT's axes stand
    over the curves and points of the plot: the owner drawn again so raises its frame."""
    pytest.importorskip("PIL")
    assert not _boxed_bottom_line(tmp_path, "boxed_once", again=False)
    assert _boxed_bottom_line(tmp_path, "boxed_again", again=True)


def test_axes_drawn_on_their_own_raise_no_frame() -> None:
    """``AXIS`` alone draws a frame of its own, owned by nothing drawn before it."""
    from xrdroot.canvas.data import paint_histogram

    class Untouched:
        def raise_frame(self, obj: Any) -> None:
            raise AssertionError("AXIS without SAME kept the heights of a frame")

    paint_histogram(Untouched(), None, "AXIS")  # type: ignore[arg-type]
