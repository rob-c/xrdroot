"""Histograms of categories: filled by label, doubled when full, deflated and sorted as ROOT's."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


NAMES = ["a", "b", "c", "d", "e"]


def _labels(h):
    axis = h.GetXaxis()
    return [(axis.GetBinLabel(i), h.GetBinContent(i)) for i in range(1, h.GetNbinsX() + 1)]


def test_a_new_label_takes_the_next_bin_and_a_full_axis_doubles():
    h = ROOT.TH1D("h", "test", 3, 0, 3)
    h.SetCanExtend(ROOT.TH1.kAllAxes)
    for i in range(40):
        h.Fill(NAMES[(i * 7) % 5], 1 + i % 3)
    expect((h.GetNbinsX(), 6), (h.GetXaxis().GetXmax(), 6.0), (h.GetMean(), 0.0))
    h.LabelsDeflate()
    expect(
        (h.GetNbinsX(), 5),
        (h.GetEntries(), 40.0),
        (_labels(h)[:2], [("a", 16.0), ("c", 15.0)]),
        (round(h.GetBinError(3), 6), 6.403124),
    )
    h.LabelsDeflate()
    h.LabelsInflate()
    assert h.GetNbinsX() == 10


def test_a_first_label_makes_the_axis_one_of_categories_that_may_grow():
    h = ROOT.TH1F("h", "", 2, 0, 2)
    h.Fill("x")
    h.Fill("y")
    h.Fill("z", 2.0)
    axis = h.GetXaxis()
    expect(
        ((axis.CanExtend(), axis.IsAlphanumeric(), axis.CanBeAlphanumeric()), (True, True, True)),
        (h.GetNbinsX(), 4),
        (_labels(h)[2], ("z", 2.0)),
        (h.GetMean(), 0.0),
    )
    assert h.Fill("x") == 1
    assert h.Fill(ROOT.TString("y-and-more")(0, 1), 1.0) == 2  # a TString's text is its label


@pytest.mark.parametrize("kind,contents", [
    ("C", [-127., 0., 0., 0.]),
    ("F", [2., 0.10000000149011612, -0.30000001192092896, 0.20000000298023224]),
    ("D", [2., .1, -.3, .2]),
])
def test_weighted_labels_keep_roots_storage_precision_and_running_squares(kind, contents):
    h = getattr(ROOT, "TH1" + kind)("weighted_labels", "", 2, 0., 2.)
    weights = [("a", 1.), ("b", .1), ("a", 8388609.),
               ("c", -.3), ("d", .2), ("a", -8388608.)]
    assert [h.Fill(ROOT.TString(label), weight) for label, weight in weights] == [1, 2, 1, 3, 4, 1]
    # ROOT 6.40.04: sequential IEEE arithmetic, with no platform-dependent libm calls.
    assert h.GetEntries() == 6.
    assert h.GetNbinsX() == 4
    assert [h.GetBinContent(i) for i in range(6)] == [0., *contents, 0.]
    assert h.GetSumw2().tolist() == [0., 140737505132546., 0.010000000000000002,
                                   .09, 0.04000000000000001, 0.]
    assert h.GetStats() == [1.9999999981373549, 140737505132546.16, *([0.] * 11)]


def test_an_axis_that_cannot_be_of_categories_ignores_a_new_label(capsys):
    h = ROOT.TH1D("h", "", 2, [0.0, 1.0, 3.0])
    plain = ROOT.TH1D("p", "", 2, 0, 2)
    plain.GetXaxis().SetNoAlphanumeric()
    expect(
        (h.Fill("x"), -1),
        (plain.Fill("y"), -1),
        (plain.GetXaxis().IsAlphanumeric(), False),
        ("not alphanumeric - ignore it" in capsys.readouterr().err, True),
    )
    plain.GetXaxis().SetNoAlphanumeric(False)
    assert plain.GetXaxis().CanBeAlphanumeric()


def test_labels_on_a_fixed_axis_fill_without_growing_it_and_keep_their_moments():
    h = ROOT.TH1D("h", "", 3, 0, 3)
    h.Fill("a")
    h.GetXaxis().SetCanExtend(False)
    h.Fill("b", 3.0)
    expect((h.GetNbinsX(), 3), (h.GetMean(), 1.125), (h.SetCanExtend(ROOT.TH1.kXaxis), 0))
    assert h.SetCanExtend(ROOT.TH1.kNoAxis) == ROOT.TH1.kXaxis


def test_both_axes_of_a_two_dimensional_histogram_grow_and_deflate():
    h2 = ROOT.TH2F("h2", "", 2, 0, 2, 2, 0, 2)
    h2.SetCanExtend(ROOT.TH1.kAllAxes)
    for i in range(30):
        h2.Fill(NAMES[i % 5], NAMES[(i * 3) % 4], 1.0)
    expect((h2.GetNbinsX(), 8), (h2.GetNbinsY(), 4))
    h2.LabelsDeflate("X")
    h2.LabelsDeflate("Y")
    h2.LabelsOption("v")
    cells = [h2.GetBinContent(i, j) for i in range(1, 6) for j in range(1, 5)]
    expect(
        ((h2.GetNbinsX(), h2.GetNbinsY(), h2.GetEntries()), (5, 4, 30.0)),
        (cells[:6], [2.0, 2.0, 1.0, 1.0, 1.0, 2.0]),
        (h2.GetXaxis()._row["_labels_option"], "v"),
    )


def test_the_last_way_of_turning_labels_is_the_one_bit_the_axis_has(capsys):
    """ROOT's ``LabelsOption`` looks for ``h``, ``v``, ``u`` and ``d`` in turn, and keeps one."""
    h = ROOT.TH1D("turned", "", 2, 0, 2)
    turned = ROOT.TAxis.kLabelsHori | ROOT.TAxis.kLabelsVert | ROOT.TAxis.kLabelsUp
    turned |= ROOT.TAxis.kLabelsDown
    h.LabelsOption("v")
    assert "Warning in <TH1D::LabelsOption>: Axis xaxis has no labels!" in capsys.readouterr().err
    assert h.GetXaxis().TestBits(turned) == 0
    h.GetXaxis().SetBinLabel(1, "one")
    for option, bit in (("v", "Vert"), ("h", "Hori"), ("vu", "Up"), ("D", "Down"), (">", "Down")):
        h.LabelsOption(option)
        assert h.GetXaxis().TestBits(turned) == getattr(ROOT.TAxis, f"kLabels{bit}")


def test_labelled_bins_sort_by_label_or_by_content_errors_and_all():
    h = ROOT.TH1D("h", "", 3, 0, 3)
    h.Sumw2()
    for name, w in (("c", 1), ("a", 3), ("b", 2), ("d", 5), ("c", 1)):
        h.Fill(name, w)
    h.LabelsOption("a")
    alphabetical = _labels(h)[:4]
    h.LabelsOption(">")
    down = _labels(h)[:4]
    h.LabelsOption("<")
    expect(
        (alphabetical, [("a", 3.0), ("b", 2.0), ("c", 2.0), ("d", 5.0)]),
        (down, [("d", 5.0), ("a", 3.0), ("b", 2.0), ("c", 2.0)]),
        (_labels(h)[:4], [("b", 2.0), ("c", 2.0), ("a", 3.0), ("d", 5.0)]),
        (round(h.GetBinError(2), 4), 1.4142),
    )
    plain = ROOT.TH1D("p", "", 2, 0, 2)
    plain.Fill("q")
    plain.LabelsOption("a")
    assert _labels(plain) == [("q", 1.0), ("", 0.0)]


def test_an_axis_of_no_range_is_filled_by_label_and_buffers_a_number():
    """df029: ``TH1F("h", "", 7, 0, -1)`` filled by label is ROOT's ``0`` to ``7`` of them."""
    h = ROOT.TH1F("unranged", "", 7, 0, -1)
    for label in ("Linux", "win32", "Linux", "macosx64"):
        h.Fill(label, 1)
    h.GetXaxis().LabelsOption("a")  # the axis hands the sorting to its histogram, as ROOT's does
    h.LabelsDeflate("X")
    labels = [h.GetXaxis().GetBinLabel(i) for i in range(1, h.GetNbinsX() + 1)]
    assert labels == ["Linux", "macosx64", "win32"] and h.GetBinContent(1) == 2
    assert h.Fill(1.0) == -2  # into the buffer of the axis booked with no range, as ROOT's
    # Read, it is filled at 1 on the labels' range, which it keeps: ROOT 6.40's numbers.
    assert (h.GetEntries(), h.GetBinContent(2), h.GetXaxis().GetXmax()) == (5.0, 2.0, 3.0)
    loose = ROOT.TAxis(3, 0.0, 1.0)
    loose.LabelsOption("v")
    assert loose._row["_labels_option"] == "v"


def test_an_axis_of_no_bins_is_given_one_with_roots_warning(capsys):
    """pdf012: a count at or below zero is one bin, said as each constructor says it."""
    flat = ROOT.TH1D("nobins", "", -3, 0, 1)
    plane = ROOT.TH2D("noplane", "", 0, 0, 1, -1, 0, 1)
    assert flat.GetNbinsX() == 1 and (plane.GetNbinsX(), plane.GetNbinsY()) == (1, 1)
    assert capsys.readouterr().err.splitlines() == [
        "Warning in <TH1::TH1>: nbins is <=0 - set to nbins = 1",
        "Warning in <TH1::TH1>: nbins is <=0 - set to nbins = 1",
        "Warning in <TH2::TH2>: nbinsy is <=0 - set to nbinsy = 1",
    ]


def test_a_profiles_labelled_bins_sort_by_their_means_and_keep_their_entries():
    """ROOT 6.40.04's order for these: DE=4 from one entry, CH=3.5 from two, FR=3.33 from three."""
    p = ROOT.TProfile("p", "", 3, 0, 3)
    p.Sumw2()
    for at, name in enumerate(("FR", "CH", "DE")):
        p.GetXaxis().SetBinLabel(at + 1, name)
    for at, cost in ((0, 1), (1, 2), (0, 3), (2, 4), (1, 5), (0, 6)):
        p.Fill(at + 0.5, cost)
    p.LabelsOption(">")
    expect(
        ([(label, round(mean, 4)) for label, mean in _labels(p)],
         [("DE", 4.0), ("CH", 3.5), ("FR", 3.3333)]),
        ([p.GetBinEntries(i) for i in (1, 2, 3)], [1.0, 2.0, 3.0]),
    )  # fmt: skip


def test_a_draw_replaces_the_histogram_it_made_last_time_whatever_its_shape():
    t = ROOT.TTree("t", "t")
    import array

    x = array.array("d", [0.0])
    t.Branch("x", x, "x/D")
    for value in (1.0, 2.0, 3.0):
        x[0] = value
        t.Fill()
    t.Draw("x", "", "goff")
    t.Draw("x:x", "", "goff")
    made = [obj.ClassName() for obj in ROOT.gDirectory.GetList() if obj.GetName() == "htemp"]
    assert made == ["TH2F"]


def test_a_pad_brings_the_format_its_style_writes_numbers_in():
    from xrdroot.pyroot.graphics.snapshot import model

    held = ROOT.gStyle.GetPaintTextFormat()
    canvas = ROOT.TCanvas("labels_format", "", 300, 300)
    h = ROOT.TH2F("labels_h2", "", 2, 0, 2, 2, 0, 2)
    h.Fill(0.5, 0.5, 0.126)
    h.Draw("col text")
    try:
        ROOT.gStyle.SetPaintTextFormat("4.2f")
        assert model(canvas).get("fPaintTextFormat") == "4.2f"
    finally:
        ROOT.gStyle.SetPaintTextFormat(held)
        canvas.Close()
