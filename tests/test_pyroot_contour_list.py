"""``"CONT LIST"``: a painted histogram's contours as graphs, against ROOT 6.40.04's."""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT
from pyrootgraphics import fresh_session  # noqa: F401 - the levels are the current pad's scale's
from xrdroot.canvas.contourlist import joined, level_order
from xrdroot.pyroot.graphics.contourlist import _mode


def _saddle(log=False):
    """A histogram with a maximum and a minimum: ``sin x sin y``, or its exponential."""
    h = ROOT.TH2D("h", "h", 24, 0, 2 * math.pi, 20, 0, math.pi)
    for i in range(1, 25):
        for j in range(1, 21):
            x, y = h.GetXaxis().GetBinCenter(i), h.GetYaxis().GetBinCenter(j)
            z = math.sin(x) * math.sin(y)
            h.SetBinContent(i, j, math.exp(z) if log else z)
    return h


def _painted(h, option):
    canvas = ROOT.TCanvas("c", "c", 400, 400)
    h.Draw(option)
    canvas.Update()
    return canvas, ROOT.gROOT.GetListOfSpecials().FindObject("contours")



@pytest.fixture(autouse=True)
def no_contours():
    yield
    specials = ROOT.gROOT.GetListOfSpecials()
    specials.Remove(specials.FindObject("contours"))


def test_levels_below_zero_come_first_from_the_highest_of_them_down():
    assert level_order([-0.7, -0.1, 0.0, 0.4]) == [1, 0, 2, 3]
    assert level_order([-2.0, -1.0]) == [1, 0]


def test_segments_join_at_either_end_and_one_on_the_frames_edge_starts_no_curve():
    segments = [((2, 2), (3, 2)), ((1, 2), (2, 2)), ((3, 2), (3, 3)), ((5, 5), (6, 5))]
    assert joined(segments, (0.0, 0.0)) == [[(1, 2), (2, 2), (3, 2), (3, 3)], [(5, 5), (6, 5)]]
    assert joined([((2, 2), (3, 2)), ((0, 5), (1, 5))], (0.0, 0.0)) == [[(2, 2), (3, 2)]]
    assert joined([], (0.0, 0.0)) == []


def test_only_the_line_and_filled_contours_make_lists():
    modes = [_mode(one) for one in ("CONT Z LIST", "cont1 list", "CONT4 LIST", "CONT", "LIST")]
    assert modes == ["", "1", None, None, None]


#: What ROOT 6.40.04 leaves for each way of drawing: every curve's points and its first one.
LISTS = {
    "given": [(57, 5.10509, 2.92317), (41, 5.10509, 2.43475), (53, 2.23865, 2.74889),
              (33, 1.97015, 2.27765)],
    "even": [(53, 5.10509, 2.77634), None, (53, 2.08976, 2.74889)],
    "part": [(26, 4.58149, 2.80192), None, (30, 1.1781, 2.77634)],
    "logz": [(53, 5.10509, 2.77634), None, (53, 2.08976, 2.74889)],
    "logs": [(45, 0.68514, 3.17883), (45, 0.68514, 2.59998), (45, 0.352161, 2.59181)],
    "floor": [(50, 0.1309, 2.28182), (20, 3.01376, 3.06305), (20, 3.21263, 3.06305)],
}  # fmt: skip


def _agrees(contours, wanted):
    for at, one in enumerate(wanted):
        graphs = list(contours.At(at))
        assert len(graphs) == (one is not None)
        for graph in graphs:
            found = (graph.GetN(), graph.GetX()[0], graph.GetY()[0])
            assert found == pytest.approx(one, rel=1e-5)


def test_the_curves_of_levels_given_are_roots_and_each_painting_makes_them_again():
    h = _saddle()
    h.SetLineWidth(3)
    h.SetContour(4, [-0.6, -0.2, 0.3, 0.7])
    looks = {"": "GetFillColor", "1": "GetLineColor", "2": "GetLineStyle", "3": "GetLineStyle"}
    shades = {"": (1050, 987, 1114, 1178), "1": (1050, 987, 1114, 1178), "2": (5, 2, 4, 3),
              "3": (1, 1, 1, 1)}  # fmt: skip
    for mode, asked in looks.items():
        _, contours = _painted(h, f"CONT{mode} LIST")
        _agrees(contours, LISTS["given"])
        graphs = [contours.At(at).First() for at in range(4)]
        assert tuple(getattr(graph, asked)() for graph in graphs) == shades[mode]
        assert [graph.GetLineWidth() for graph in graphs] == [3] * 4
    specials = ROOT.gROOT.GetListOfSpecials()
    assert [one.GetName() for one in specials].count("contours") == 1


def test_even_levels_are_made_as_the_pad_is_painted_over_the_bins_it_shows():
    h = _saddle()
    h.SetContour(3)
    _agrees(_painted(h, "CONT3 LIST")[1], LISTS["even"])
    h.GetXaxis().SetRange(5, 18)
    _agrees(_painted(h, "CONT1 LIST")[1], LISTS["part"])


def _logarithmic(h, logx):
    canvas = ROOT.TCanvas("c", "c", 400, 400)
    canvas.SetLogx(logx)
    canvas.SetLogz()
    h.Draw("CONT1 LIST")
    canvas.Update()
    return ROOT.gROOT.GetListOfSpecials().FindObject("contours")


def test_levels_and_places_are_powers_of_ten_on_logarithmic_axes():
    h = _saddle(log=True)
    h.SetContour(3)
    _agrees(_logarithmic(h, 0), LISTS["logz"])
    h.SetContour(3, [-1.0, 0.6, 1.5])
    _agrees(_logarithmic(h, 1), LISTS["logs"])


def test_contents_not_above_zero_stand_at_the_foot_of_a_logarithmic_axis():
    count = ROOT.gStyle.GetNumberContours()
    ROOT.gStyle.SetNumberContours(3)
    try:
        _agrees(_logarithmic(_saddle(), 0), LISTS["floor"])
    finally:
        ROOT.gStyle.SetNumberContours(count)


def test_a_flat_histogram_has_its_levels_opened_out_about_its_content():
    h = ROOT.TH2D("flat", "flat", 1, 0, 1, 1, 0, 1)
    h.SetBinContent(1, 1, 2)
    h.SetContour(4)
    assert [h.GetContourLevel(i) for i in range(4)] == pytest.approx([1.98, 1.99, 2.0, 2.01])


def test_levels_on_a_logarithmic_pad_are_even_in_the_logarithm():
    """ROOT 6.40.04's levels of a content of 50: from a thousandth of it, or from the minimum
    set, and nothing but zeros where no content has a logarithm."""
    canvas = ROOT.TCanvas("c", "c", 400, 400)
    canvas.SetLogz()
    h = ROOT.TH2D("logz", "", 2, 0, 2, 2, 0, 2)
    h.Fill(0.5, 0.5, 50)
    found = []
    for least in (None, 0.5):
        if least is not None:
            h.SetMinimum(least)
        h.SetContour(4)
        found.append([h.GetContourLevel(i) for i in range(4)])
    assert found[0] == pytest.approx([-1.301029996, -0.5510299957, 0.1989700043, 0.9489700043])
    assert found[1] == pytest.approx([-0.3010299957, 0.1989700043, 0.6989700043, 1.198970004])
    h.Scale(-1)
    h.SetMinimum()
    h.SetContour(4)
    assert [h.GetContourLevel(i) for i in range(4)] == [0.0] * 4
