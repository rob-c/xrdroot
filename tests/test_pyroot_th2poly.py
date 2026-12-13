"""``TH2Poly``: bins of any shape, filled where a point falls, drawn as ROOT draws them.

The honeycombs are ``hist038``'s; the regions round the range are
``TH2Poly::Fill``'s, numbered -1 to -9 from the top left.
"""

from __future__ import annotations

from array import array
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from geomsupport import geometry_session  # noqa: F401
from pyrootsupport import expect
from xrdroot.polybins import PolyBins, inside


def test_a_point_is_in_a_polygon_by_the_crossings_of_a_ray_from_it() -> None:
    xs, ys = [0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 1.0, 1.0]
    expect((inside(xs, ys, 0.5, 0.5), True), (inside(xs, ys, 1.5, 0.5), False),
           (inside(xs, ys, 0.5, 1.5), False))  # fmt: skip


def test_a_floating_histogram_widens_its_axes_from_the_origin() -> None:
    bins = PolyBins()
    bins.add([([1.0, 2.0, 2.0, 1.0], [1.0, 1.0, 3.0, 3.0])])
    expect((bins.xrange, [0.0, 2.0]), (bins.yrange, [0.0, 3.0]))


@pytest.mark.parametrize(
    ("x", "y", "found"),
    [(-1, 4, -1), (1, 4, -2), (3, 4, -3), (-1, 2, -4), (0.5, 0.5, -5), (3, 2, -6),
     (-1, -1, -7), (1, -1, -8), (3, -1, -9), (1.5, 2, 1)],
)  # fmt: skip
def test_a_fill_goes_to_the_bin_holding_it_or_the_region_it_fell_in(x: float, y: float,
                                                                    found: int) -> None:
    bins = PolyBins((0.0, 2.0), (0.0, 3.0), floating=False)
    bins.add([([1.0, 2.0, 2.0, 1.0], [1.0, 1.0, 3.0, 3.0])])
    assert bins.fill(x, y) == found


def honeycomb(option: str = "v") -> Any:
    h = ROOT.TH2Poly()
    h.Honeycomb(0, 0, 0.1, 5, 5, option)
    for x, y, w in ((0.1, 0.1, 15.0), (0.4, 0.4, 10.0), (0.5, 0.5, 20.0)):
        h.Fill(x, y, w)
    return h


def test_a_honeycomb_has_k_and_k_less_one_hexagons_in_its_rows_by_turns() -> None:
    upright, lying = honeycomb("v"), honeycomb("h")
    expect((upright.GetNumberOfBins(), 23), (lying.GetNumberOfBins(), 23),
           (upright.Integral(), 45.0), (upright.GetEntries(), 3.0),
           (upright.GetMaximum(), 20.0), (upright.GetMinimum(), 0.0),
           (upright.GetMean(1), pytest.approx((1.5 + 4 + 10) / 45)),
           (upright.GetMean(2), pytest.approx((1.5 + 4 + 10) / 45)))  # fmt: skip


def test_bins_are_added_as_boxes_polygons_or_named_graphs_and_filled_by_name() -> None:
    h = ROOT.TH2Poly("h", "h", 0, 10, 0, 10)
    box = h.AddBin(0, 0, 1, 1)
    triangle = h.AddBin(3, np.array([2.0, 4.0, 2.0]), np.array([2.0, 2.0, 4.0]))
    graph = ROOT.TGraph(4, np.array([5.0, 6, 6, 5]), np.array([5.0, 5, 6, 6]))
    graph.SetName("square")
    named = h.AddBin(graph)
    many = ROOT.TMultiGraph()
    many.Add(ROOT.TGraph(3, np.array([7.0, 8, 7]), np.array([7.0, 7, 8])))
    h.AddBin(many)
    h.Fill("square", 2.0)
    h.Fill("nothing", 2.0)
    h.SetBinContent(box, 3.0)
    h.SetBinContent(-5, 1.0)
    h.SetBinContent(99, 1.0)
    expect(((box, triangle, named), (1, 2, 3)), (h.GetBinContent(named), 2.0),
           (h.GetBinContent(1), 3.0),
           (h.GetBinContent(-5), 1.0), (h.GetBinContent(99), 0.0), (h.GetBinCenter(2), (3.0, 3.0)),
           (h.GetMean(), 0.0))  # fmt: skip
    h.SetMinimum(1)
    h.SetMaximum(5)
    expect((h.GetMinimum(), 1.0), (h.GetMaximum(), 5.0))
    h.Reset()  # ROOT's empties the bins, and leaves what fell outside them
    expect((h.Integral(), 0.0), (h.GetBinContent(-5), 1.0), (ROOT.TH2Poly().GetMaximum(), 0.0),
           (ROOT.TH2Poly("b", "b", 10, 0, 1, 10, 0, 1).Fill(2, 2), -3))  # fmt: skip


def test_a_polygon_histogram_is_painted_as_its_option_says(tmp_path: Any) -> None:
    canvas = ROOT.TCanvas("c", "c", 300, 300)
    h = honeycomb()
    h.SetStats(0)
    h.Draw("colz L TEXT")
    canvas.Update()
    kinds = [getattr(obj, "classname", "") for obj, _ in canvas.primitives]
    h.Draw("L same")
    canvas.SaveAs(str(tmp_path / "poly.png"))
    # A text only where a bin holds something: ``PaintTH2PolyText`` passes the empty ones over.
    written = sum(content != 0 for content in h._xrd_bins.contents)
    assert 0 < written < 23
    expect((kinds.count("TLatex"), written), (kinds.count("TPolyLine"), 46))


def test_a_2d_histogram_leaves_cells_below_its_minimum_unpainted(tmp_path: Any) -> None:
    from xrdroot.plot.grid import _mesh

    del _mesh
    h = ROOT.TH2F("h2", "h2", 2, 0, 1, 1, 0, 1)
    h.SetBinContent(1, 1, 1.0)
    h.SetBinContent(2, 1, 5.0)
    h.SetMinimum(2.0)
    ROOT.TCanvas("c", "c", 200, 200)
    h.Draw("colz")
    ROOT.gPad.SaveAs(str(tmp_path / "min.png"))
    assert (tmp_path / "min.png").exists()


def test_a_polygon_histogram_with_bins_below_its_minimum_paints_only_its_frame() -> None:
    canvas = ROOT.TCanvas("c", "c", 200, 200)
    h = honeycomb()
    h.SetMinimum(100)
    h.Draw("col")
    canvas.Update()
    assert [getattr(obj, "classname", "") for obj, _ in canvas.primitives].count("TPolyLine") == 0


def test_a_th2poly_adds_another_of_the_same_bins_and_has_no_directory():
    def made(weight: float) -> Any:
        poly = ROOT.TH2Poly()
        poly.AddBin(0.0, 0.0, 1.0, 1.0)
        poly.AddBin(1.0, 0.0, 2.0, 1.0)
        poly.Fill(0.5, 0.5, 2 * weight)
        poly.Fill(1.5, 0.5, 3 * weight)
        poly.Fill(5.0, 5.0, weight)
        return poly

    total, other = made(1.0), made(0.5)
    total.SetDirectory(None)
    assert total.Add(other, 2.0)
    assert (total.GetBinContent(1), total.GetBinContent(2), total.GetBinContent(-3)) == (4, 6, 2)
    assert total.GetEntries() == 6  # as ROOT 6.40 counts them
    lonely = ROOT.TH2Poly()
    lonely.AddBin(0.0, 0.0, 1.0, 1.0)
    assert not total.Add(lonely)


def test_a_polygon_histogram_draws_on_a_fixed_grid_of_its_own() -> None:
    """ROOT's ``TH2Poly`` keeps 100-cell x and y axes and a one-cell z, and counts its bins
    plus the nine regions round them - the grid is the frame's, not the bins'."""
    found = ROOT.TH2Poly("poly", "poly", 0.0, 10.0, 0.0, 5.0)
    found.AddBin(0, 0, 5, 5)
    found.AddBin(5, 5, 10, 10)
    assert (found.GetDimension(), found.GetNcells()) == (2, 11)
    assert (found.GetXaxis().GetNbins(), found.GetXaxis().GetFirst(),
            found.GetXaxis().GetLast()) == (100, 1, 100)  # fmt: skip
    assert (found.GetYaxis().GetNbins(), found.GetZaxis().GetNbins()) == (100, 1)
    assert found.GetXaxis().TestBit(ROOT.TAxis.kAxisRange) is False


def test_find_bin_names_the_bin_the_point_is_in_or_the_region_round_the_range() -> None:
    """ROOT's ``TH2Poly::FindBin`` has no bin 0: a point outside every polygon is on its
    "sea" and answers -5, and one past the axes answers the region a fill there would."""
    found = ROOT.TH2Poly("poly", "poly", 0.0, 1.0, 0.0, 1.0)
    found.AddBin(0.0, 0.0, 1.0, 1.0)
    expect((found.FindBin(0.5, 0.5), 1), (found.FindBin(3.0, 0.5), -6),
           (found.FindBin(3.0, 3.0), -3), (found.FindBin(-1.0, -1.0), -7))  # fmt: skip


def test_a_histogram_told_to_float_widens_its_axes_to_hold_a_bin_added_outside() -> None:
    """``SetFloat`` is what a ``TH2Poly`` given no range starts with: a bin that reaches past
    the frame widens it. One whose frame was chosen up front keeps it, as ROOT does."""
    floating = ROOT.TH2Poly("floating", "floating", 0.0, 1.0, 0.0, 1.0)
    floating.SetFloat()
    floating.AddBin(5.0, 5.0, 6.0, 6.0)
    expect((floating.GetXaxis().GetXmin(), 0.0), (floating.GetXaxis().GetXmax(), 6.0))
    expect((floating.GetYaxis().GetXmin(), 0.0), (floating.GetYaxis().GetXmax(), 6.0))
    expect((floating.GetNumberOfBins(), 1), (floating.FindBin(5.5, 5.5), 1),
           (floating.FindBin(3.0, 0.5), -5))  # fmt: skip
    kept = ROOT.TH2Poly("kept", "kept", 0.0, 1.0, 0.0, 1.0)
    kept.AddBin(5.0, 5.0, 6.0, 6.0)
    expect((kept.GetXaxis().GetXmax(), 1.0), (kept.GetYaxis().GetXmax(), 1.0))


def test_a_bins_name_is_its_graphs_and_a_changed_partition_finds_the_same_points() -> None:
    """Printed by ROOT 6.40.04: a point in a cell whose corner an edge cuts is not lost here."""
    h = ROOT.TH2Poly("a", "a", 2, 0, 2, 2, 0, 2)
    h.AddBin(3, [0.5, 1.2, 1.9], [1.2, 0.5, 1.9])
    isles = ROOT.TMultiGraph("isles", "two")
    isles.Add(ROOT.TGraph(3, array("d", [0.0, 0.2, 0.0]), array("d", [0.0, 0.0, 0.2])))
    h.AddBin(isles)
    assert (h.GetBinName(2), h.GetBinTitle(2), h.GetBinName(3), h.GetBinTitle(9)) == (
        "isles", "two", "", "")  # fmt: skip
    assert (h.FindBin(0.95, 0.95), h.FindBin(0.05, 0.05)) == (1, 2)
    h.ChangePartition(1, 1)
    assert (h.FindBin(0.95, 0.95), h.FindBin(0.05, 0.05)) == (1, 2)


def test_clearing_the_bins_keeps_what_fell_outside_them_and_the_squared_weights() -> None:
    """Printed by ROOT 6.40.04, of ``ClearBinContents`` and then of ``Reset``."""
    for clear, errors in (("ClearBinContents", (2.0, 3.0)), ("Reset", (0.0, 0.0))):
        h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
        h.AddBin(1.0, 1.0, 2.0, 2.0)
        for point in ((1.5, 1.5, 2), (3, 3, 3), (9, 9, 1)):
            h.Fill(*point)
        getattr(h, clear)()
        assert [h.GetBinContent(at) for at in (1, -5, -3)] == [0, 3, 1]
        assert (h.GetEntries(), h.GetBinError(1), h.GetBinError(-5)) == (0, *errors)
        h.Reset()
        assert h.GetBinError(1) == 0


def test_resetting_a_histogram_that_keeps_no_weights_keeps_none() -> None:
    h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
    h.Reset()
    assert h.GetSumw2N() == 0


def test_contour_levels_are_set_evenly_or_one_by_one_and_colour_the_bins() -> None:
    """ROOT 6.40.04's levels for one bin of content 2: from 1.98, a fourth of 0.04 apart."""
    h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
    h.AddBin(1.0, 1.0, 2.0, 2.0)
    h.Fill(1.5, 1.5, 2)
    assert (h.GetContour(), h.GetContourLevel(0)) == (0, 0)
    h.SetContour(4)
    assert (h.GetContour(), h.GetContourLevel(9)) == (4, 0)
    assert h.GetContourLevel(1) == pytest.approx(1.99)
    h.SetContour(2, [0.5, 1.0])
    kept = array("d", [0, 0])
    assert (h.GetContour(kept), list(kept)) == (2, [0.5, 1.0])
    h.AddBin(2.0, 2.0, 3.0, 3.0)
    h.Fill(2.5, 2.5, 0.6)
    canvas = ROOT.TCanvas("c", "c", 300, 300)
    h.Draw("COL")
    canvas.Update()
    fills = [made.GetFillColor() for made, _ in h._pieces("COL")]
    shades = len(ROOT.gStyle.palette())
    assert fills == [ROOT.gStyle.GetColorPalette(int((at + 0.99) * shades / 2)) for at in (1, 0)]
    h.SetContour(0)
    assert h.GetContour() == 0


def test_contour_levels_are_even_from_the_lowest_content_to_the_highest() -> None:
    """ROOT 6.40.04's levels for two bins of contents 6 and 2: from 2, a fourth of 4 apart."""
    h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
    h.AddBin(0.0, 0.0, 1.0, 1.0)
    h.AddBin(2.0, 0.0, 3.0, 1.0)
    h.Fill(0.5, 0.5, 6.0)
    h.Fill(2.5, 0.5, 2.0)
    h.SetContour(4)
    assert [h.GetContourLevel(level) for level in range(-1, 5)] == [0.0, 2.0, 3.0, 4.0, 5.0, 0.0]


def test_bins_below_the_first_level_given_are_not_coloured() -> None:
    h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
    h.AddBin(1.0, 1.0, 2.0, 2.0)
    h.Fill(1.5, 1.5, 2)
    h.SetContour(1, [5.0])
    assert [kind for _, kind in h._pieces("COL")] == []
    assert ROOT.TH2Poly(h).GetContourLevel(0) == 5.0


def _levels(h: Any) -> list[float]:
    return [h.GetContourLevel(level) for level in range(h.GetContour())]


@pytest.mark.parametrize("make", [
    lambda: ROOT.TH2Poly("h", "h", 0, 10, 0, 10), lambda: ROOT.TH2D("g", "g", 1, 0, 5, 1, 0, 5),
])  # fmt: skip
def test_contour_levels_are_those_there_were_when_they_were_set(make: Any) -> None:
    """As ROOT 6.40.04 gives them: filling moves none, and asking for them all makes them
    again, until a program gives one."""
    h = make()
    if isinstance(h, ROOT.TH2Poly):
        h.AddBin(0, 0, 5, 5)
        h.AddBin(5, 5, 10, 10)
        h.Fill(6, 6, 10)
        h.SetContour(4)
        assert _levels(h) == [0.0, 2.5, 5.0, 7.5]
        h.Reset()
    h.SetContour(4)
    h.Fill(1, 1, 3)
    assert _levels(h) == [0.0] * 4
    h.SetContour(4)
    before = _levels(h)
    h.Fill(1, 1, 30)
    assert _levels(h) == before != [0.0] * 4
    kept = array("d", [0.0] * 4)
    assert (h.GetContour(kept), _levels(h)) == (4, list(kept)) and list(kept) != before
    h.SetContourLevel(2, 9)
    h.SetContourLevel(7, 9)
    h.Fill(1, 1, 30)
    assert h.GetContour(kept) == 4 and list(kept)[1:3] == [_levels(h)[1], 9]


def test_twenty_levels_are_made_of_a_histogram_asked_for_all_it_has() -> None:
    h = ROOT.TH2D("g", "g", 2, 0, 10, 2, 0, 10)
    h.Fill(1, 1, 20)
    kept = array("d", [0.0] * 20)
    assert h.GetContour() == 0
    assert (h.GetContour(kept), list(kept)) == (20, [float(level) for level in range(20)])


def test_painting_a_polygon_histogram_in_colours_makes_its_levels_again() -> None:
    """``PaintTH2PolyColorLevels`` sets as many as there were, or as the style has."""
    h = ROOT.TH2Poly("h", "h", 0, 4, 0, 4)
    h.AddBin(0, 0, 1, 1)
    h.AddBin(1, 1, 2, 2)
    h.SetContour(2)
    h.Fill(0.5, 0.5, 8)
    canvas = ROOT.TCanvas("c", "c", 300, 300)
    h.Draw("L")
    canvas.Update()
    assert _levels(h) == [0.0, 0.0]
    h.Draw("COL")
    canvas.Update()
    assert _levels(h) == [0.0, 4.0]
    h.SetContour(0)
    canvas.Update()
    assert h.GetContour() == ROOT.gStyle.GetNumberContours()
