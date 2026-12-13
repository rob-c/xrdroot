"""``TAxis``, a histogram's statistics and extremes, and ``TProfile``."""

from __future__ import annotations

import array
import pathlib

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.cppstd import contraction
from xrdroot.pyroot.core import axes as core_axes

DATA = pathlib.Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_an_axis_stands_alone_in_every_constructor():
    expect(
        (ROOT.TAxis().GetNbins(), 1),
        (ROOT.TAxis(4, 0, 2).GetBinWidth(1), 0.5),
    )
    uneven = ROOT.TAxis(3, [0, 1, 3, 6, 99])
    expect(
        (uneven.GetXmax(), 6),
        (bool(uneven.IsVariableBinSize()), True),
        (list(uneven.GetXbins()), [0, 1, 3, 6]),
    )


def test_an_axis_names_and_styles_itself_in_its_members():
    axis = ROOT.TH1D("h", "", 4, 0, 4).GetXaxis()
    axis.SetName("xx")
    axis.SetTitle("the x")
    expect(
        (axis.GetName(), "xx"),
        (axis.GetTitle(), "the x"),
    )
    axis.SetTitleOffset(1.4)
    axis.SetLabelSize()
    axis.SetNdivisions(505, False)
    expect(
        (axis.GetTitleOffset(), 1.4),
        (axis.GetLabelSize(), 0.035),
        (axis.GetNdivisions(), -505),
    )
    axis.SetNdivisions(510)
    assert axis.GetNdivisions() == 510
    axis.ResetAttAxis()
    assert axis.GetTitleOffset() == 1.0
    for setter, bit in (
        ("CenterTitle", core_axes.CENTER_TITLE),
        ("RotateTitle", core_axes.ROTATE_TITLE),
        ("CenterLabels", core_axes.CENTER_LABELS),
        ("SetNoExponent", core_axes.NO_EXPONENT),
        ("SetMoreLogLabels", core_axes.MORE_LOG_LABELS),
    ):
        getattr(axis, setter)()
        assert axis.TestBit(bit)
    assert axis.GetCenterTitle()


def test_the_bins_of_an_even_and_an_uneven_axis_are_roots():
    even = ROOT.TAxis(4, 0, 2)
    expect(
        ((even.GetBinLowEdge(0), even.GetBinUpEdge(5), even.GetBinCenter(5)), (-0.5, 2.5, 2.25)),
        (even.FindBin(-1), 0),
        (even.FindBin(2), 5),
        (even.FindBin(0.6), 2),
        (even.GetBinCenterLog(2), pytest.approx(np.sqrt(0.5 * 1.0))),
        (even.GetBinCenterLog(1), 0.25),
    )
    uneven = ROOT.TAxis(3, [0.0, 1.0, 3.0, 6.0])
    expect(
        (uneven.GetBinLowEdge(3), 3),
        (uneven.GetBinUpEdge(3), 6),
        (uneven.GetBinCenter(2), 2),
        (uneven.GetBinWidth(9), 3),
        (uneven.GetBinWidth(0), 1),
        (uneven.FindBin(4.0), 3),
        (uneven.GetBinLowEdge(0), -2),
        (uneven.GetBinCenter(0), -1),
    )
    lows, centres = np.zeros(3), np.zeros(3)
    uneven.GetLowEdge(lows)
    uneven.GetCenter(centres)
    expect(
        (list(lows), [0, 1, 3]),
        (list(centres), [0.5, 2, 4.5]),
    )


def test_ranges_are_set_as_root_sets_them():
    axis = ROOT.TAxis(10, 0, 10)
    axis.SetRange(3, 5)
    expect(
        ((axis.GetFirst(), axis.GetLast(), axis.GetRangeActual()), (3, 5, True)),
        (axis._row["fFirst"], 3),
        (axis._row["fLast"], 5),
    )
    axis.SetRange(0, 99)
    assert (axis.GetFirst(), axis.GetLast()) == (0, 11)
    for first, last in ((5, 3), (-1, -2), (20, 30), (0, 0)):
        axis.SetRange(first, last)
        assert (axis.GetFirst(), axis.GetLast(), axis.GetRangeActual()) == (1, 10, False)
    axis.SetRangeUser(2.0, 4.0)
    assert (axis.GetFirst(), axis.GetLast()) == (3, 4)
    axis.SetLimits(-1, 1)
    assert axis.GetXmin() == -1
    axis.Set(2, 0.0, 4.0)
    expect(
        (axis.GetNbins(), 2),
        (axis.GetBinWidth(1), 2),
    )
    axis.Set(2, array.array("d", [0, 1, 5]))
    assert axis.GetBinUpEdge(2) == 5


def test_the_value_axis_range_is_the_histograms_extremes():
    h = ROOT.TH1D("h", "", 2, 0, 2)
    h.GetYaxis().SetRangeUser(-1, 5)
    assert (h.GetMinimum(), h.GetMaximum()) == (-1, 5)
    h2 = ROOT.TH2D("h2", "", 2, 0, 2, 2, 0, 2)
    h2.GetZaxis().SetRangeUser(0, 3)
    assert h2.GetMaximum() == 3


def test_unzoom_with_a_pad_resets_the_range(monkeypatch):
    axis = ROOT.TAxis(10, 0, 10)
    axis.SetRange(2, 3)
    monkeypatch.setitem(ROOT.__dict__, "gPad", object())
    axis.UnZoom()
    assert not axis.GetRangeActual()


def test_labels_time_and_extending_are_kept_for_the_drawing():
    axis = ROOT.TAxis(3, 0, 3)
    axis.SetBinLabel(2, "two")
    axis.LabelsOption("v")
    axis.ChangeLabel(1, -1, -1, -1, -1, -1, "one")
    expect(
        (axis.GetBinLabel(2), "two"),
        (axis.GetBinLabel(1), ""),
        (axis._row["_labels_option"], "v"),
        (axis._row["_changed_labels"], [(1, -1, -1, -1, -1, -1, "one")]),
    )
    axis.SetTimeDisplay(True)
    axis.SetTimeFormat("%H:%M")
    axis.SetTimeOffset(100)
    expect(
        (bool(axis.GetTimeDisplay()), True),
        (axis.GetTimeFormat(), "%H:%M%F100"),
    )
    axis.SetCanExtend(True)
    assert axis.CanExtend()


def test_statistics_extremes_and_their_errors():
    h = ROOT.TH1D("h", "", 4, 0, 4)
    for x in (0.5, 1.5, 1.5, 3.5):
        h.Fill(x)
    expect(
        (h.GetMean(11), h.GetMeanError()),
        (h.GetStdDev(11), h.GetStdDevError()),
        (h.GetRMSError(), h.GetStdDevError()),
        (bool(h.GetSkewness(11) > 0), True),
        (bool(h.GetKurtosis(11) > 0), True),
    )
    h.SetEntries(10)
    assert h.GetEntries() == 10
    h.SetMaximum(9)
    h.SetMinimum(-9)
    assert (h.GetMaximum(), h.GetMinimum(), h.GetMaximumStored(), h.GetMinimumStored()) == (
        9,
        -9,
        9,
        -9,
    )
    h.SetMaximum()
    h.SetMinimum()
    expect(
        (h.GetMaximum(), 2),
        (h.GetMinimum(), 0),
        (h.GetMaximum(2), 1),
        (h.GetMinimum(0), 1),
        (bool(h.GetMaximum(0) == -ROOT.TMath.Infinity() or h.GetMaximum(0) < -1e38), True),
        (bool(h.GetMinimum(5) > 1e38), True),
    )
    bx = array.array("i", [0])
    expect(
        (h.GetMaximumBin(bx, array.array("i", [0]), array.array("i", [0])), 2),
        (bx[0], 2),
        (h.GetBinLowEdge(2), 1),
        (h.Interpolate(1.0), pytest.approx(1.5)),
    )
    h.GetXaxis().SetRange(3, 3)
    expect(
        (h.GetMean(), 0.0),
        (h.GetStdDev(), 0.0),
    )


def test_covariance_of_two_axes():
    h2 = ROOT.TH2D("h2", "", 10, 0, 10, 10, 0, 10)
    for x in range(10):
        h2.Fill(x + 0.5, x + 0.5)
    expect(
        (h2.GetCorrelationFactor(), pytest.approx(1.0)),
        (h2.GetCovariance(1, 1), pytest.approx(h2.GetStdDev(1) ** 2)),
        (ROOT.TH2D("e", "", 1, 0, 1, 1, 0, 1).GetCovariance(), 0.0),
        (ROOT.TH2D("f", "", 1, 0, 1, 1, 0, 1).GetCorrelationFactor(), 0.0),
    )
    h3 = ROOT.TH3D("h3", "", 2, 0, 2, 2, 0, 2, 2, 0, 2)
    h3.Fill(0.5, 0.5, 0.5)
    h3.Fill(1.5, 1.5, 1.5)
    expect(
        (h3.GetCovariance(1, 3), pytest.approx(0.25)),
        (h3.GetCovariance(3, 2), pytest.approx(0.25)),
    )


def test_integrals_over_ranges_with_and_without_widths():
    h = ROOT.TH1D("h", "", 4, 0, 8)
    for x in (1, 3, 5, 7):
        h.Fill(x)
    err = array.array("d", [0])
    expect(
        (h.Integral(2, 3), 2),
        (h.Integral(2, 3, "width"), 4),
        (h.IntegralAndError(1, 4, err, ""), 4),
        (err[0], 2),
    )


def test_a_profile_is_the_mean_in_each_bin():
    p = ROOT.TProfile("p", "prof", 2, 0, 2, 0, 10, "s")
    expect(
        (p.ClassName(), "TProfile"),
        (p.GetErrorOption(), "s"),
        (p.GetYmax(), 10),
        (p.Fill(0.5, 2.0), 1),
        (p.Fill(0.5, 4.0, 3.0), 1),
        (p.Fill(1.5, 20.0), 2),
        (p.GetBinContent(1), pytest.approx(3.5)),
        (p.GetBinEntries(1), 4),
        (p.GetBinEffectiveEntries(1), pytest.approx(16 / 10)),
        (p.GetSumOfWeights(), 3.5),
    )
    p.SetErrorOption("")
    expect(
        (p.GetErrorOption(), ""),
        (bool(p.GetBinError(1) > 0), True),
        (p.GetYmin(), 0),
    )
    p.FillN(2, [1.5, 1.5], [1.0, 3.0])
    p.FillN(1, [0.5], [1.0], [1.0])
    projected = p.ProjectionX()
    expect(
        (projected.GetName(), "p_px"),
        (projected.GetBinContent(2), pytest.approx(2.0)),
        (p.ProjectionX("entries", "b").GetBinContent(2), 2),
        (ROOT.TProfile().GetNbinsX(), 1),
        (ROOT.TProfile("q", "", 2, array.array("d", [0, 1, 3])).GetNbinsX(), 2),
    )


def test_a_profile_is_drawn_in_the_style_s_histogram_attributes_as_a_histogram_is():
    """``TProfile`` is a ``TH1`` and ``TH1::Build`` dresses it from ``gStyle``.

    ROOT's own ``TProfile`` has ``fLineColor`` 602, ``gStyle``'s ``HistLineColor``,
    where a bare ``TAttLine`` starts at 1 - and that number is a byte of the file
    a profile is written to. Checked against ROOT 6.40: a fresh
    ``TProfile("b","",10,0,1,0,20)`` answers ``602``.
    """
    plain = ROOT.TProfile("a", "", 10, 0, 1, 0, 20)
    styled = ROOT.TProfile("b", "", 10, 0, 1, 0, 20)
    expect(
        (plain.GetLineColor(), 602),
        (styled.GetLineColor(), ROOT.TH1F("c", "", 10, 0, 1).GetLineColor()),
        (styled.GetLineStyle(), 1),
        (styled.GetFillStyle(), 1001),
    )


def test_two_and_three_dimensional_profiles():
    p2 = ROOT.TProfile2D("p2", "", 2, 0, 2, 2, 0, 2, 0, 100)
    p2.Fill(0.5, 0.5, 3.0)
    p2.Fill(0.5, 0.5, 5.0)
    expect(
        (p2.GetBinContent(1, 1), 4),
        (p2.ClassName(), "TProfile2D"),
        (p2.GetYmin(), 0),
    )
    p3 = ROOT.TProfile3D("p3", "", 1, 0, 1, 1, 0, 1, 1, 0, 1)
    p3.Fill(0.5, 0.5, 0.5, 7.0)
    assert p3.GetBinContent(1, 1, 1) == 7


def test_set_axis_range_takes_the_bins_of_its_ends_or_past_the_axes_the_contents_range():
    h = ROOT.TH1F("hsar", "", 10, 0, 10)
    h.SetAxisRange(2.5, 6.5)
    assert (h.GetXaxis().GetFirst(), h.GetXaxis().GetLast()) == (3, 7)
    h.SetAxisRange(1, 50, "Y")
    assert (h.GetMinimum(), h.GetMaximum()) == (1.0, 50.0)
    h.SetAxisRange(0.5, 1.5, "w")
    h.SetAxisRange(0.5, 1.5, "")
    assert (h.GetXaxis().GetFirst(), h.GetXaxis().GetLast()) == (3, 7)
    h2 = ROOT.TH2F("h2sar", "", 4, 0, 4, 8, 0, 8)
    h2.SetAxisRange(2.5, 5.5, "y")
    assert (h2.GetYaxis().GetFirst(), h2.GetYaxis().GetLast()) == (3, 6)


def test_a_polyline_is_named_as_its_class_until_it_is_given_a_name():
    marker = ROOT.TPolyMarker(2, [0.0, 1.0], [2.0, 3.0])
    assert marker.GetName() == "TPolyMarker"
    marker.SetName("mine")
    assert (marker.GetName(), ROOT.TPolyLine().GetName()) == ("mine", "TPolyLine")


def test_a_histogram_sets_an_attribute_on_the_axes_it_names():
    h = ROOT.TH2F("axesset", "", 2, 0, 1, 2, 0, 1)
    h.SetNdivisions(505, "xy")
    h.SetLabelSize(0.07, "YQ")  # a letter that names no axis is passed over
    h.SetTitleOffset(1.5)
    assert (h.GetXaxis().GetNdivisions(), h.GetYaxis().GetNdivisions()) == (505, 505)
    assert h.GetYaxis().GetLabelSize() == pytest.approx(0.07)
    assert h.GetXaxis().GetTitleOffset() == pytest.approx(1.5)


def test_set_tick_size_is_set_tick_length():
    axis = ROOT.TH1F("hts", "", 2, 0, 1).GetXaxis()
    axis.SetTickSize(0.07)
    assert axis.GetTickLength() == pytest.approx(0.07)


def test_an_axiss_uneven_edges_are_a_tarrayd():
    edges = ROOT.TH1D("ux", "", 3, array.array("d", [0, 1, 3, 6])).GetXaxis().GetXbins()
    assert (edges.size(), edges.GetSize(), edges.At(2)) == (4, 4, 3.0)
    assert ROOT.TH1D("ex", "", 3, 0, 3).GetXaxis().GetXbins().size() == 0
    stats = [0.0] * 2
    ROOT.TH1D("st", "", 3, 0, 3).GetStats(stats)
    assert stats == [0.0, 0.0]  # only as many sums as there is room for


def test_an_axis_carries_roots_status_bits_by_name():
    """``TAxis::EStatusBits`` is a bit of the axis's status word: ``kAxisRange`` is set when
    the axis shows a range rather than all its bins, and a macro names it, it does not
    write ``1 << 11``."""
    axis = ROOT.TH1D("bits", "", 10, 0, 10).GetXaxis()
    expect(
        (ROOT.TAxis.kAxisRange, 1 << 11),
        (ROOT.TAxis.kIsInteger, 1 << 22),
        (ROOT.TAxis.kMoreLogLabels, 1 << 23),
        (ROOT.TAxis.kCenterLabels, 1 << 14),  # bit 13 belongs to TObject
    )
    axis.SetRange(2, 4)
    assert axis.TestBit(ROOT.TAxis.kAxisRange)
    axis.SetBit(ROOT.TAxis.kIsInteger)
    assert axis.TestBit(ROOT.TAxis.kAxisRange) and axis.TestBit(ROOT.TAxis.kIsInteger)


def test_an_axis_roots_own_constructor_checks_its_limits_and_reports_them(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``TAxis::Set`` *reports* a binning it cannot use and leaves the default axis - it does
    not raise - and ROOT's own ``TAxis.EqualBinEdges`` case expects exactly these two lines:
    equal edges, and a limit that is not a finite number. ``TAxis(edges)`` is ROOT's
    constructor from a vector of them, which a macro writes as ``TAxis _({1, 1})``."""
    assert ROOT.TAxis([0.0, 1.0, 2.0]).GetNbins() == 2
    assert ROOT.TAxis([1.0, 1.0]).GetNbins() == 1
    assert capsys.readouterr().err == (
        "Error in <TAxis::Set>: bin edges must be in increasing order\n"
    )
    for low, high in ((-float("inf"), 0.0), (0.0, float("inf")), (float("nan"), 0.0)):
        assert ROOT.TAxis(1, low, high).GetNbins() == 1
        assert capsys.readouterr().err == (
            "Error in <TAxis::Set>: Axis limits need to be finite numbers\n"
        )
    assert ROOT.TAxis(1, 0.0, 1.0).GetNbins() == 1
    assert ROOT.TH1D("h", "", 2, array.array("d", [0, 1, 3])).GetXaxis().GetNbins() == 2


def test_a_labelled_axis_keeps_its_labels_through_a_file() -> None:
    """ROOT streams an axis' names as ``fLabels``: the named bins as ``TObjString``\\ s, each
    with its bin number as its ``fUniqueID`` - so a histogram read back names its bins."""
    made = ROOT.TH1D("lab", "", 3, 0.0, 3.0)
    made.GetXaxis().SetBinLabel(1, "A")
    made.GetXaxis().SetBinLabel(3, "C")
    holder = ROOT.TFile("labelled.root", "RECREATE")
    made.Write()
    holder.Close()

    back = ROOT.TFile("labelled.root").Get("lab")
    labels = back.GetXaxis().GetLabels()
    expect(
        (labels.GetEntries(), 2),
        ([labels.At(at).GetName() for at in range(2)], ["A", "C"]),
        ([labels.At(at).GetUniqueID() for at in range(2)], [1, 3]),
        (back.GetXaxis().GetBinLabel(2), ""),
    )  # fmt: skip


def test_the_labels_a_file_holds_are_the_ones_root_writes_for_them() -> None:
    """The layout is ROOT 6.40's own: measured off a file the oracle wrote, and compared here
    with what this kit writes for the same two labels."""
    import xrdroot

    made = ROOT.TH1D("lab", "", 3, 0.0, 3.0)
    made.GetXaxis().SetBinLabel(1, "A")
    made.GetXaxis().SetBinLabel(3, "C")
    holder = ROOT.TFile("ours.root", "RECREATE")
    made.Write()
    holder.Close()
    theirs_path = str(DATA / "labels-6.40.root")
    with xrdroot.open_root("ours.root") as ours, xrdroot.open_root(theirs_path) as theirs:
        expect(
            (ours["lab"].members["TH1"]["fXaxis"]["fLabels"],
             theirs["lab"].members["TH1"]["fXaxis"]["fLabels"]),
        )  # fmt: skip


def test_a_root_written_histogram_comes_back_with_the_bin_names_it_was_given() -> None:
    back = ROOT.TFile(str(DATA / "labels-6.40.root")).Get("lab")
    labels = back.GetXaxis().GetLabels()
    expect(
        ([labels.At(at).GetName() for at in range(labels.GetEntries())], ["A", "C"]),
        (back.GetXaxis().GetBinLabel(3), "C"),
    )  # fmt: skip


def test_an_axis_no_one_labelled_writes_no_list_at_all() -> None:
    import xrdroot

    made = ROOT.TH1D("plain", "", 2, 0.0, 2.0)
    holder = ROOT.TFile("plain.root", "RECREATE")
    made.Write()
    holder.Close()
    with xrdroot.open_root("plain.root") as f:
        expect((f["plain"].members["TH1"]["fXaxis"]["fLabels"], None))  # fmt: skip
    expect((ROOT.TFile("plain.root").Get("plain").GetXaxis().GetLabels(), None))  # fmt: skip


#: ROOT 6.40.04's centres of seven bins from 0.1 to 0.93 whose last bit the fusing moves.
FUSED_CENTRES = {2: 0.27785714285714286, 6: 0.7521428571428572}
APART_CENTRES = {2: 0.2778571428571429, 6: 0.7521428571428571}


@pytest.mark.parametrize(("fuses", "centres"), [(True, FUSED_CENTRES), (False, APART_CENTRES)])
def test_a_bins_centre_is_rounded_once_where_roots_compiler_fuses(monkeypatch, fuses, centres):
    monkeypatch.setattr(contraction, "CONTRACTS", fuses)
    axis = ROOT.TAxis(7, 0.1, 0.93)
    assert {bin: axis.GetBinCenter(bin) for bin in centres} == centres
    assert (axis.GetBinLowEdge(1), axis.GetBinUpEdge(7)) == (0.1, 0.93)
