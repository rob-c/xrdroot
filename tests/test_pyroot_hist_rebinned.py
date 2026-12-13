"""A histogram whose axes were changed after it was booked: ``TAxis::SetLimits`` and ``Set``,
and ``RebinX``, ``RebinY`` and ``RebinZ`` of one axis among several. ROOT 6.40.04's numbers."""

from __future__ import annotations

import array

import pytest

import xrdroot.pyroot as ROOT


def spread(count: int = 60) -> list[float]:
    """Values over -3.5 to 4.5 in an order of no axis."""
    return [(at * 37 % 101) / 101.0 * 8 - 3.5 for at in range(count)]


def contents(h) -> list[float]:
    return [h.GetBinContent(bin) for bin in range(h.GetNcells())]


def test_a_histogram_fills_and_reads_by_the_limits_its_axis_was_given() -> None:
    h = ROOT.TH1D("h", "", 10, -4, 4)
    for x in spread():
        h.Fill(x)
    h.GetXaxis().SetLimits(0, 16)
    graph = ROOT.TGraph(h)
    assert list(graph.GetX()) == pytest.approx([0.8 + 1.6 * at for at in range(10)])
    for x in (0.5, 1.6, 15.9, 16, -1):
        h.Fill(x)
    h.FillN(3, array.array("d", [1.6, 3.2, 7]), array.array("d", [1, 1, 2]))
    assert contents(h) == [1, 4, 8, 7, 6, 8, 6, 6, 6, 6, 7, 4]
    assert (h.Interpolate(5.3), h.FindBin(1.6)) == (pytest.approx(6.1875), 2)
    assert h.Integral("width") == pytest.approx(102.4)


def test_an_axis_set_again_to_as_many_bins_is_the_one_filled() -> None:
    h = ROOT.TH1D("h", "", 4, array.array("d", [0, 1, 3, 4, 9]))
    axis = h.GetXaxis()
    axis.Set(4, array.array("d", [0, 2, 3, 5, 6]))
    h.Fill(1.5)
    h.Fill(2.5)
    axis.Set(4, 0.0, 8.0)
    h.Fill(1.5)
    h.Fill(2.5)
    axis.SetLimits(-4, 4)
    h.Fill(1.5)
    assert contents(h) == [0, 2, 2, 1, 0, 0]


def test_an_axis_set_to_another_number_of_bins_leaves_the_cells_the_histogram_has() -> None:
    h = ROOT.TH1D("h", "", 4, 0, 4)
    h.Fill(0.5)
    h.GetXaxis().Set(2, 0.0, 4.0)
    assert (h.GetXaxis().GetNbins(), h.GetBinContent(1)) == (2, 1.0)
    h.SetBins(2, 0.0, 4.0)
    h.Fill(3.5)
    assert contents(h) == [0, 0, 1, 0]


@pytest.mark.parametrize(
    ("name", "bins"), [("RebinX", (3, 4, 4)), ("RebinY", (6, 2, 4)), ("RebinZ", (6, 4, 2))]
)
def test_one_axis_of_three_is_rebinned_and_the_others_left(name, bins) -> None:
    h = ROOT.TH3D("h", "", 6, -4, 4, 4, -4, 4, 4, -4, 4)
    for x in spread():
        h.Fill(x, -x / 2, x / 3)
    made = getattr(h, name)(2, "made")
    assert (made.GetNbinsX(), made.GetNbinsY(), made.GetNbinsZ()) == bins
    assert (made.GetName(), h.GetNcells(), made.Integral()) == ("made", 8 * 6 * 6, h.Integral())
    assert getattr(h, name)(2) is h
    assert contents(h) == contents(made)


def test_a_planes_x_is_rebinned_alone() -> None:
    h = ROOT.TH2D("h", "", 6, -4, 4, 4, -4, 4)
    for x in spread():
        h.Fill(x, -x / 2)
    h.RebinX(3)
    assert (h.GetNbinsX(), h.GetNbinsY()) == (2, 4)
    line = ROOT.TH1D("line", "", 6, -4, 4)
    assert line.RebinX(3) is line and line.GetNbinsX() == 2


def test_axes_vary_together_in_bins_set_by_hand() -> None:
    """Of bins set by hand ROOT works it out from them; there are no running sums to take."""
    h = ROOT.TH2D("h", "", 3, 0, 3, 3, 0, 3)
    for bin in (1, 2, 3):
        h.SetBinContent(bin, bin, 2.0)
    assert h.GetCorrelationFactor() == pytest.approx(1.0)
    assert h.GetCovariance() == pytest.approx(2 / 3)
    h.SetBinContent(1, 3, 2.0)
    h.GetXaxis().SetRange(2, 3)
    assert h.GetCovariance() == pytest.approx(0.25)
    assert h.GetCorrelationFactor(2, 2) == 1.0


def test_an_axis_the_histogram_has_not_is_reported_as_root_reports_it(capfd) -> None:
    h = ROOT.TH2D("unrelated", "", 3, 0, 3, 3, 0, 3)
    assert (h.GetCovariance(1, 3), h.GetCorrelationFactor(0, 1)) == (0.0, 0.0)
    assert capfd.readouterr().err.splitlines() == [
        "Error in <TH2D::GetCovariance>: Wrong parameters",
        "Error in <TH2D::GetCorrelationFactor>: Wrong parameters",
    ]


def test_a_projection_of_a_last_bin_before_the_first_is_empty() -> None:
    h = ROOT.TH2D("h", "", 4, 0, 4, 4, 0, 4)
    for x in (0.5, 1.5, 1.6, 3):
        h.Fill(x, x / 2)
    made = [h.ProjectionX("a", 3, 2), h.ProjectionY("b", 3, 2), h.ProfileX("c", 3, 2)]
    made.append(h.ProfileY("d", 3, 2))
    assert [one.GetEntries() for one in made] == [0.0] * 4
    assert h.ProjectionX("e").GetEntries() == h.ProjectionY("f", 0, -1).GetEntries() == 4.0
