"""``TH1``, ``TH2``, ``TH3``: made, named, kept, filled and printed as ROOT's are."""

from __future__ import annotations

import array

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_every_storage_kind_is_its_own_class():
    for dimension, args in (
        (1, (2, 0, 1)),
        (2, (2, 0, 1, 2, 0, 1)),
        (3, (2, 0, 1, 2, 0, 1, 2, 0, 1)),
    ):
        for kind in "CSIFD":
            cls = getattr(ROOT, f"TH{dimension}{kind}")
            h = cls(f"h{dimension}{kind}", "t", *args)
            expect(
                (h.ClassName(), f"TH{dimension}{kind}"),
                (h.GetDimension(), dimension),
                (bool(h.InheritsFrom("TH1")), True),
                (h.KIND, kind),
            )
    expect(
        (bool(ROOT.TH1K is ROOT.TH1D), True),
        (ROOT.TH1F.CLASS_TITLE, "1-Dim histograms (one float per channel)"),
    )


def test_variable_bins_are_the_first_n_plus_one_edges():
    edges = array.array("d", [0, 1, 3, 7, 99])
    h = ROOT.TH1D("h", "", 3, edges)
    expect(
        (h.GetNbinsX(), 3),
        (h.GetXaxis().GetXmax(), 7),
        (h.GetBinWidth(2), 2),
    )
    h2 = ROOT.TH2F("h2", "", 3, edges, 2, 0, 1)
    assert (h2.GetNbinsX(), h2.GetNbinsY(), h2.GetNcells()) == (3, 2, 20)
    h3 = ROOT.TH3D("h3", "", 1, 0, 1, 1, 0, 1, 3, np.array([0.0, 1.0, 2.0, 4.0]))
    expect(
        (h3.GetNbinsZ(), 3),
        (h3.GetZaxis().GetBinUpEdge(3), 4),
    )


def test_a_default_histogram_is_kept_nowhere_and_a_copy_is():
    empty = ROOT.TH1F()
    expect(
        (empty.GetName(), ""),
        (empty.GetNbinsX(), 1),
        (bool(ROOT.gROOT.GetList().IsEmpty()), True),
    )
    h = ROOT.TH1D("h", "title;the x;the y", 4, 0, 4)
    copy = ROOT.TH1D(h)
    expect(
        (bool(copy is not h), True),
        (copy.GetName(), "h"),
        (bool(ROOT.gROOT.FindObject("h") is copy), True),
        (h.GetXaxis().GetTitle(), "the x"),
        (h.GetYaxis().GetTitle(), "the y"),
        (h.GetTitle(), "title"),
    )


def test_the_directory_switches_are_roots(capsys):
    ROOT.TH1.AddDirectory(False)
    assert not ROOT.TH1.AddDirectoryStatus()
    ROOT.TH1D("floating", "", 1, 0, 1)
    assert ROOT.gROOT.FindObject("floating") is None
    ROOT.TH1.AddDirectory(True)
    ROOT.TH1.SetDefaultSumw2(True)
    expect(
        (bool(ROOT.TH1.GetDefaultSumw2()), True),
        (ROOT.TH1D("w", "", 2, 0, 1).GetSumw2N(), 4),
    )
    ROOT.TH1.SetDefaultSumw2(False)
    h = ROOT.TH1D("h", "", 1, 0, 1)
    below = ROOT.gROOT.mkdir("below")
    h.SetDirectory(below)
    expect(
        (bool(h.GetDirectory() is below), True),
        (bool(ROOT.gROOT.FindObject("h") is None), True),
    )
    h.SetDirectory(ROOT.nullptr)
    expect(
        (bool(h.GetDirectory() is None), True),
        (bool(below.FindObject("h") is None), True),
    )
    h.SetDirectory(ROOT.gDirectory)
    assert h.GetDirectory() is ROOT.gROOT
    h.SetDirectory(0)
    assert h.GetDirectory() is None


def test_names_titles_bits_and_options():
    h = ROOT.TH1F("h", "t", 2, 0, 1)
    h.SetNameTitle("n", "a;b")
    expect(
        (h.GetName(), "n"),
        (h.GetTitle(), "a"),
        (h.GetXaxis().GetTitle(), "b"),
    )
    h.SetStats(False)
    expect(
        (bool(h.TestBit(ROOT.TH1.kNoStats)), True),
        (bool(h._xrd._core["TNamed"]["fBits"] & ROOT.TH1.kNoStats), True),
    )
    h.SetStats(True)
    assert not h.TestBit(ROOT.TH1.kNoStats)
    h.SetOption("hist")
    assert h.GetOption() == "hist"
    stats = np.zeros(13)
    h.Fill(0.25)
    expect(
        (h.GetStats(stats)[:4], [1.0, 1.0, 0.25, 0.0625]),
        (stats[2], 0.25),
    )


def test_print_is_roots_summary_and_bin_listing(capsys):
    h = ROOT.TH1D("h1", "one", 1, 0, 1)
    h.Fill(0.5)
    h.Print()
    h.Print("all")
    h.Print("range")
    ROOT.TH2F("h2d", "t", 2, 0, 1, 2, 0, 1).Print("base")
    w = ROOT.TH1D("w", "", 1, 0, 1)
    w.Fill(0.5, 2)
    w.Print("all")
    lines = capsys.readouterr().out.splitlines()
    expect(
        (
            lines[:5],
            [
                "TH1.Print Name  = h1, Entries= 1, Total sum= 1",
                "TH1.Print Name  = h1, Entries= 1, Total sum= 1",
                " fSumw[0]=0, x=-0.5",
                " fSumw[1]=1, x=0.5",
                " fSumw[2]=0, x=1.5",
            ],
        ),
        (
            lines[5:8],
            [
                "TH1.Print Name  = h1, Entries= 1, Total sum= 1",
                " fSumw[1]=1, x=0.5",
                "TH1.Print Name  = h2d, Entries= 0, Total sum= 0",
            ],
        ),
        (
            lines[8:10],
            [
                "          Title = t",
                "          NbinsX= 2, xmin= 0, xmax=1, NbinsY= 2, ymin= 0, ymax=1",
            ],
        ),
        (lines[11], " fSumw[0]=0, x=-0.5, error=0"),
        (lines[12], " fSumw[1]=2, x=0.5, error=2"),
    )


def test_ls_is_the_obj_line(capsys):
    ROOT.TH1D("h", "t", 1, 0, 1).ls("noaddr")
    ROOT.TH1D("g", "t", 1, 0, 1).ls()
    lines = capsys.readouterr().out.splitlines()
    expect(
        (lines[0], "OBJ: TH1D\th\tt : 0"),
        (bool(lines[1].startswith("OBJ: TH1D\tg\tt : 0 at: 0x")), True),
    )


def test_filling_by_label_puts_categories_on_the_axis():
    h = ROOT.TH1F("h", "", 3, 0, 3)
    expect(
        (h.Fill("apple"), 1),
        (h.Fill("pear", 2), 2),
        (h.Fill("apple"), 1),
        (h.GetXaxis().GetBinLabel(1), "apple"),
        (h.GetBinContent(2), 2),
        (h.GetXaxis().FindBin("pear"), 2),
        (h.GetXaxis().FindFixBin("plum"), -1),
    )
    labels = h.GetXaxis().GetLabels()
    expect(
        ([str(item) for item in labels], ["apple", "pear"]),
        (labels.At(1).GetUniqueID(), 2),
        (bool(ROOT.TH1F("g", "", 1, 0, 1).GetXaxis().GetLabels() is None), True),
    )


def test_fill_n_takes_arrays_of_entries():
    h = ROOT.TH1D("h", "", 4, 0, 4)
    h.FillN(3, array.array("d", [0.5, 1.5, 1.5, 9]), None)
    h.FillN(2, [2.5, 3.5], [2.0, 3.0])
    expect(
        ([h.GetBinContent(b) for b in range(1, 5)], [1, 2, 2, 3]),
        (h.GetEntries(), 5),
    )
    h2 = ROOT.TH2D("h2", "", 2, 0, 2, 2, 0, 2)
    h2.FillN(2, [0.5, 1.5], [0.5, 1.5], [1.0, 1.0])
    expect(
        (h2.GetBinContent(1, 1), 1),
        (h2.GetBinContent(2, 2), 1),
    )


def test_bins_are_read_and_set_by_global_or_per_axis_number():
    h2 = ROOT.TH2D("h2", "", 2, 0, 2, 3, 0, 3)
    expect(
        (h2.GetBin(1, 2), 1 + 4 * 2),
        (h2.GetBin(9, -1), 3),
    )
    h2.SetBinContent(1, 2, 5.0)
    h2.SetBinError(1, 2, 0.5)
    expect(
        (h2.GetBinContent(9), 5),
        (h2.GetBinContent(1, 2), 5),
        (h2.GetBinError(1, 2), 0.5),
        (bool(h2.GetBinErrorLow(9) == h2.GetBinErrorUp(9) == 0.5), True),
        (h2.GetEntries(), 1),
        (h2.GetBinContent(999), 0),
        (h2.GetBinError(999), 0),
        (h2.RetrieveBinContent(9), 5),
    )
    h2.SetBinContent(999, 1.0)
    h2.SetBinError(999, 1.0)
    bx, by, bz = array.array("i", [0]), array.array("i", [0]), array.array("i", [0])
    expect(
        (h2.GetBinXYZ(9, bx, by, bz), (1, 2, 0)),
        ((bx[0], by[0], bz[0]), (1, 2, 0)),
    )
    h3 = ROOT.TH3F("h3", "", 2, 0, 2, 2, 0, 2, 2, 0, 2)
    h3.SetBinContent(1, 1, 1, 4.0)
    expect(
        (h3.GetBinContent(1, 1, 1), 4),
        (h3.GetBin(1, 1, 1), 1 + 4 + 16),
    )
    h3.Fill(0.5, 0.5, 0.5, 2.0)
    assert h3.GetBinContent(1, 1, 1) == 6


def test_the_arrays_behind_the_bins():
    h = ROOT.TH1D("h", "", 2, 0, 2)
    h.AddBinContent(1)
    h.AddBinContent(2, 3.0)
    h.Sumw2()
    h.AddBinContent(2, 2.0)
    expect(
        (list(h.GetArray()), [0, 1, 5, 0]),
        (h.GetSumw2N(), 4),
        (list(h.GetSumw2()), [0, 0, 0, 0]),
    )
    h.Sumw2(False)
    expect(
        (h.GetSumw2N(), 0),
        (len(h.GetSumw2()), 0),
    )
    h.SetBinsLength()
    h.GetArray()[1] = 9
    assert h.GetBinContent(1) == 9
    h.Reset("ICES")
    assert h.GetBinContent(1) == 9
    h.Reset()
    expect(
        (h.GetBinContent(1), 0),
        (h.GetEntries(), 0),
    )


def test_a_long_cell_keeps_its_whole_value_and_sumw2_offers_its_array():
    h = ROOT.TH1L("h", "", 2, 0, 2)
    large = (1 << 60) - 1
    h.SetBinContent(2, large)
    h.Sumw2()
    squares = h.GetSumw2().GetArray()
    assert h.At(2) == large
    assert squares is not None and len(squares) == 4
    squares[2] = 3.0
    assert h.GetSumw2()[2] == 3.0
    h.Sumw2(False)
    assert h.GetSumw2().GetArray() is None


def test_reset_stats_works_the_entries_out_from_the_bins():
    h = ROOT.TH1D("h", "", 2, 0, 2)
    h.SetBinContent(1, 4.0)
    h.SetBinContent(2, 4.0)
    assert h.GetEntries() == 2
    h.ResetStats()
    expect(
        (h.GetEntries(), 8),
        (h.GetMean(), 1.0),
    )


#: Ten fills, the first and last in the flow bins.
FLOW_FILLS = (-1.0, 0.5, 1.5, 1.5, 2.5, 3.5, 4.5, 4.5, 4.5, 7.0)


def test_reset_stats_counts_the_flow_bins_in_the_entries_as_root_640_does():
    # Each number is ROOT 6.40.04's own for the same histogram.
    h = ROOT.TH1D("h", "", 5, 0.0, 5.0)
    for x in FLOW_FILLS:
        h.Fill(x)
    h.ResetStats()
    assert h.GetEntries() == 10
    w = ROOT.TH1D("w", "", 5, 0.0, 5.0)
    w.Sumw2()
    for x in FLOW_FILLS:
        w.Fill(x, 2.0 if x > 4 else 1.0)
    w.ResetStats()
    assert w.GetEntries() == pytest.approx(8.909090909090908, rel=1e-15)  # 14 * 14 / 22
    w.Add(w, -0.5)
    assert w.GetEntries() == pytest.approx(1.7818181818181817, rel=1e-15)


def test_reset_stats_keeps_the_sign_of_a_negative_total():
    h = ROOT.TH1D("n", "", 5, 0.0, 5.0)
    h.Fill(-1.0)
    h.Fill(2.0)
    h.SetBinContent(0, -3.0)
    h.ResetStats()
    assert h.GetEntries() == -2
    s = ROOT.TH1D("s", "", 5, 0.0, 5.0)
    s.Sumw2()
    s.Fill(2.0)
    s.Fill(-1.0, -3.0)
    s.ResetStats()
    assert s.GetEntries() == pytest.approx(0.4, rel=1e-15)  # (-2)^2 / 10
    z = ROOT.TH1D("z", "", 5, 0.0, 5.0)
    z.Sumw2()
    z.Fill(2.0, 2.0)
    z.Fill(-1.0, -2.0)
    z.ResetStats()
    assert z.GetEntries() == 0


def test_reset_stats_of_a_grid_and_a_profile_takes_every_bin():
    g = ROOT.TH2D("g", "", 2, 0, 2, 2, 0, 2)
    for x, y in ((-1, -1), (0.5, 3), (0.5, 0.5)):
        g.Fill(x, y)
    g.ResetStats()
    assert g.GetEntries() == 3
    p = ROOT.TProfile("p", "", 2, 0, 2)
    for x, y in ((-1, 3), (0.5, 2), (0.5, 4)):
        p.Fill(x, y)
    p.ResetStats()
    # ROOT's 72: the means, 3 + 3, squared, over the one bin's error squared, 1/2.
    assert p.GetEntries() == pytest.approx(72.00000000000001, rel=1e-15)


def profiles_to_add():
    a, b = ROOT.TProfile("a", "", 2, 0, 2), ROOT.TProfile("b", "", 2, 0, 2)
    for x, y in ((0.5, 1.0), (1.5, 4.0), (1.5, 2.0)):
        a.Fill(x, y)
    b.Fill(0.5, 3.0, 2.0)
    b.Fill(1.5, 5.0)
    return a, b


def test_two_profiles_add_as_root_adds_them_and_negative_coefficients_reset_the_sums():
    """``TProfile::Add``: ROOT 6.40.04's numbers for the same fills. ``a + b`` holds the
    means 7/3 and 11/3 from five entries; ``Add(a, b, 1, -1)`` holds -5/3 and 1/3, and
    makes its sums again from the bins, which gives ROOT's 0.2562... entries."""
    a, b = profiles_to_add()
    assert a.Add(b) is True
    expect(
        ([a.GetBinContent(i) for i in (1, 2)], [pytest.approx(7 / 3), pytest.approx(11 / 3)]),
        ([a.GetBinEntries(i) for i in (1, 2)], [3.0, 3.0]),
        (a.GetEntries(), 5.0),
    )
    a, b = profiles_to_add()
    difference = ROOT.TProfile("d", "", 2, 0, 2)
    assert difference.Add(a, b, 1.0, -1.0) is True
    expect(
        ([difference.GetBinContent(i) for i in (1, 2)],
         [pytest.approx(-5 / 3), pytest.approx(1 / 3)]),
        (difference.GetEntries(), pytest.approx(0.25622775800711745, rel=1e-12)),
    )
    total = ROOT.TProfile("t", "", 2, 0, 2)
    assert total.Add(a, b, 1.0, 1.0) is True
    assert total.GetEntries() == 5.0


def test_a_profile_adds_neither_a_histogram_nor_a_function(capsys):
    a, _ = profiles_to_add()
    assert a.Add(ROOT.TH1D("h", "", 2, 0, 2)) is False
    assert a.Add(ROOT.TH1D("h1", "", 2, 0, 2), ROOT.TH1D("h2", "", 2, 0, 2)) is False
    assert a.Add(ROOT.TF1("f", "x", 0, 2)) is False
    err = capsys.readouterr().err
    assert err.count("Error in <TProfile::Add>: Attempt to add a non-profile object") == 2
    assert "Error in <TProfile::Add>: Function not implemented for TProfile" in err


def test_a_profile_fills_a_column_at_a_time_or_an_entry_at_a_time():
    """``TProfile::Fill`` takes one entry and ``FillN`` a column of them, and the two must
    hold the same sums: a loop of ``Fill`` is how ROOT's own tests fill a profile."""
    xs = np.array([0.5, 1.5, 0.5, 0.5, -3.0])
    values = np.array([1.0, 3.0, 5.0, 2.0, 7.0])
    weights = np.array([1.0, 2.0, 1.0, 4.0, 1.0])
    looped = ROOT.TProfile("looped", "", 2, 0, 2)
    for x, value, weight in zip(xs, values, weights, strict=True):
        assert looped.Fill(x, value, weight) == looped.FindBin(x)
    column = ROOT.TProfile("column", "", 2, 0, 2)
    column.FillN(len(xs), xs, values, weights)
    expect(*(
        (list(looped.values(flow=True)), list(column.values(flow=True))),
        (list(looped.variances(flow=True)), list(column.variances(flow=True))),
        (looped.GetEntries(), column.GetEntries()),
    ))


def test_python_sees_a_histogram_as_uhi_does():
    h = ROOT.TH1D("h", "", 3, 0, 3)
    h.Fill(0.5, 2.0)
    expect(
        (list(h.values()), [2, 0, 0]),
        (list(h.variances()), [4, 0, 0]),
        (list(h.counts()), [1, 0, 0]),
        (len(h.axes), 1),
        (h.kind, "COUNT"),
        (len(h), 5),
        (bool(bool(h)), True),
        (list(h), [0, 2, 0, 0, 0]),  # every bin, the flow too, as ROOT iterates
        (bool(h[0] == pytest.approx(2) or h[0].value == pytest.approx(2)), True),
    )
    h[1] = 5.0
    assert h.GetBinContent(2) == 5
    rebinned = h[:: ROOT.uhi.rebin(3)]
    expect(
        (rebinned.GetNbinsX(), 1),
        (bool(isinstance(rebinned, ROOT.TH1)), True),
    )


def test_a_macros_float_fills_the_bin_and_sums_a_double_does():
    """A C++ ``float`` loop variable is NumPy's ``float32``: the same bin and the same sums as
    the double it is, on the quick way a fill of plain numbers takes."""
    import numpy as np

    one, other = ROOT.TH2F("f32", "", 4, 0, 4, 4, 0, 4), ROOT.TH2F("f64", "", 4, 0, 4, 4, 0, 4)
    for x in (0.5, 1.25, 3.75):
        one.Fill(np.float32(x), np.float32(x), np.float32(0.5))
        other.Fill(x, x, 0.5)
    assert [one.GetBinContent(i, i) for i in range(1, 5)] == [0.5, 0.5, 0.0, 0.5]
    assert (one.GetMean(1), one.GetSumOfWeights()) == (other.GetMean(1), other.GetSumOfWeights())
    one.Fill(np.uint8(2), np.float16(2.5))  # other kinds of number take the general way
    assert one.GetBinContent(3, 3) == 1.0


def test_set_content_takes_every_cell_at_once_flows_included() -> None:
    """ROOT's ``SetContent(const Double_t*)``: the bins and both flows, and nothing else moved.

    The frequentist upper-limit tutorials do this to a clone of their histogram,
    handing it what ``GetIntegral`` gave back.
    """
    h = ROOT.TH1F("h", "", 3, 0, 3)
    h.Fill(0.5)
    h.Fill(2.5)
    assert h.SetContent([10.0, 1.0, 2.0, 3.0, 40.0]) is True
    assert [h.GetBinContent(b) for b in range(0, 5)] == [10.0, 1.0, 2.0, 3.0, 40.0]
    # The entries and the sums are the ones the fills left: SetContent copies fArray alone.
    assert h.GetEntries() == 2
    cumulative = h.Clone("c")
    assert cumulative.SetContent(h.GetIntegral()) is True
    assert cumulative.GetBinContent(3) == h.GetIntegral()[3]
    square = ROOT.TH2D("s", "", 2, 0, 2, 2, 0, 2)
    with pytest.raises(ValueError, match="one value per cell of the histogram"):
        square.SetContent([1.0, 2.0, 3.0])
    assert square.SetContent([float(cell) for cell in range(16)]) is True
    # x fastest with a flow bin each side, as GetBin numbers them: (2, 2) is cell 10.
    assert (square.GetBinContent(1, 1), square.GetBinContent(2, 2)) == (5.0, 10.0)


def _cells(histogram):
    """ROOT's own ``test_TH1_SaveAs`` fixture: seven cells, the flow ones filled too."""
    for at, (content, error) in enumerate(
        [(5.2, 2.1), (0, 0), (10.8, 2.5), (12.3, 2.1), (9.5, 3.5), (7.3, 2.7), (15.2, 4.7)]
    ):
        histogram.SetBinContent(at, content)
        histogram.SetBinError(at, error)
    return histogram


def test_a_histogram_is_saved_as_the_text_table_root_writes(tmp_path):
    """One line per **cell**, the underflow and overflow cells included, and the file's own
    delimiter: what the 6.40 oracle writes for this histogram, byte for byte."""
    _cells(ROOT.TH1D("h", "h_title", 5, 0, 5)).SaveAs("h.csv")
    expect(
        (
            (tmp_path / "h.csv").read_text(),
            "-1,0,5.2,2.1\n0,1,0,0\n1,2,10.8,2.5\n2,3,12.3,2.1\n"
            "3,4,9.5,3.5\n4,5,7.3,2.7\n5,6,15.2,4.7\n",
        )
    )


def test_the_title_option_names_the_columns_with_the_y_axis_in_it(tmp_path):
    histogram = _cells(ROOT.TH1D("h", "h_title", 5, 0, 5))
    histogram.SaveAs("h.txt", "title")
    histogram.GetYaxis().SetTitle("counts")
    histogram.SaveAs("named.tsv", "title")
    expect(
        (
            (tmp_path / "h.txt").read_text().splitlines()[0],
            "# BinLowEdge BinUpEdge BinContent ey",
        ),
        (
            (tmp_path / "named.tsv").read_text().splitlines()[0],
            "# BinLowEdge\tBinUpEdge\tcounts\tey",
        ),
    )


def test_a_histogram_without_squared_weights_writes_three_columns(tmp_path):
    """``SetBinError`` is what gives a histogram weights to write an error from; the cells of a
    histogram filled outright have none, and ROOT leaves the column off."""
    histogram = ROOT.TH1D("h", "h", 2, 0, 2)
    histogram.SetBinContent(1, 3.0)
    histogram.SaveAs("plain.csv")
    expect(((tmp_path / "plain.csv").read_text(), "-1,0,0\n0,1,3\n1,2,0\n2,3,0\n"))
    histogram.Sumw2()
    histogram.SaveAs("weighted.csv")
    expect((len((tmp_path / "weighted.csv").read_text().splitlines()[0].split(",")), 4))


def test_the_flow_cells_edges_are_a_width_past_each_end():
    histogram = ROOT.TH1D("h", "h", 5, 0, 5)
    expect(
        (histogram.GetBinLowEdge(0), -1.0),
        (histogram.GetBinUpEdge(0), 0.0),
        (histogram.GetBinLowEdge(6), 5.0),
        (histogram.GetBinUpEdge(6), 6.0),
        (histogram.GetNcells(), 7),
    )


def test_a_name_that_is_no_text_format_is_still_saved_as_a_root_file():
    histogram = ROOT.TH1D("h", "h", 2, 0, 2)
    histogram.SaveAs("h.dat")
    expect((ROOT.TFile("h.dat").Get("h") is not None, True))


def _saved_macro(histogram, name):
    """The lines of the macro ROOT writes for ``histogram``, its two comment lines taken off:
    ``{`` first, then ROOT's blank line, then the statements and the closing brace."""
    histogram.SaveAs(name)
    with open(name, encoding="utf-8") as handle:
        return [line for line in handle.read().splitlines() if not line.startswith("//")]


def _variable(lines):
    """The C++ variable the macro's constructor line makes."""
    return lines[2].split()[1].lstrip("*")


def test_a_histogram_is_saved_as_the_macro_root_writes(tmp_path):
    """ROOT's own `test_TH1_SaveAs` pins these lines in a reference of its own: a blank line, the
    constructor, a ``SetBinContent`` per **non-empty** cell and a ``SetBinError`` per cell that has
    one, then the entries, the fill, the line colour as the channels it means, three axes' fonts
    and a ``Draw``. The 6.40 oracle writes the same file for this histogram, byte for byte."""
    lines = _saved_macro(_cells(ROOT.TH1D("h", "h_title", 5, 0, 5)), "ours.C")
    name = _variable(lines)
    expect(
        (lines[0], "{"),
        (lines[1], "   "),
        (lines[2], f'   TH1D *{name} = new TH1D("h", "h_title", 5, 0, 5);'),
        ([line for line in lines if "SetBinError" in line][:2],
         [f"   {name}->SetBinError(0,2.1);", f"   {name}->SetBinError(2,2.5);"]),
        (next(line for line in lines if "SetBinContent" in line),
         f"   {name}->SetBinContent(0,5.2);"),
        (f"   {name}->SetEntries(7);" in lines, True),
        (f"   {name}->SetFillColor(0);" in lines, True),
        (f"   {name}->SetFillStyle(1001);" in lines, True),
        (f'   {name}->SetLineColor(TColor::GetColor("#000099"));' in lines, True),
        (f"   {name}->GetXaxis()->SetLabelFont(42);" in lines, True),
        (f"   {name}->GetXaxis()->SetTitleOffset(1);" in lines, True),
        (lines[-2], f"   {name}->Draw();"),
        (lines[-1], "}"),
    )


def test_the_macro_names_a_variable_after_the_histogram_and_a_count():
    """``ProvideSaveName``: two histograms of one name in one macro do not collide, and the count
    is what makes them different."""
    histogram = ROOT.TH1D("counted", "t", 2, 0, 2)
    first = _variable(_saved_macro(histogram, "one.C"))
    second = _variable(_saved_macro(histogram, "two.C"))
    expect((first.startswith("counted__"), True), (first == second, False))


def test_a_histogram_whose_name_is_no_cpp_identifier_is_saved_under_roots_spelling():
    """``MapCppName``: ROOT's own `testMapCppName` saves histograms whose names are punctuation,
    and the name it writes is ``ROOT::TMetaUtils::GetCppName``'s encoding of it, not an
    underscore a character. Measured off the 6.40 oracle's own ``C_Output.C`` for that test,
    where this name is that variable character for character."""
    odd = "<[ !@$%&^*().,[]/+=-&:|'~]>"
    variable = _variable(_saved_macro(ROOT.TH1D(odd, "t", 2, 0, 2), "odd.C"))
    mapped, _, count = variable.rpartition("__")
    expect((mapped, "lEoBsPnOaTdApEaNhAmUoPcPdOcOoBcBdIpLeQmIaNcLoRsQwAcBgR"),
           (count.isdigit(), True))  # fmt: skip


def test_the_palette_colour_a_histogram_keeps_is_written_with_its_channels():
    """``TColor::SavePrimitiveColor``: a colour of ROOT's own 228 is its number, and one above them
    is ``TColor::GetColor`` of the channels the palette gives it."""
    from xrdroot.colors import saved

    expect(
        (saved(1), "1"),
        (saved(602), 'TColor::GetColor("#000099")'),
        (saved(999999), "999999"),
    )


def test_an_axis_a_program_looked_at_is_written_and_a_default_one_is_left_out():
    histogram = ROOT.TH1D("h", "t", 2, 0, 2)
    histogram.GetXaxis().SetTitle("energy")
    histogram.GetXaxis().SetLabelColor(2)
    histogram.GetYaxis().SetLabelFont(62)
    lines = _saved_macro(histogram, "axes.C")
    name = _variable(lines)
    expect(
        (f'   {name}->GetXaxis()->SetTitle("energy");' in lines, True),
        (f"   {name}->GetXaxis()->SetLabelColor(2);" in lines, True),
        (f"   {name}->GetYaxis()->SetLabelFont(62);" in lines, False),
        # ROOT's own default for the y axis is no title offset at all, so it is not written
        (any("GetYaxis()->SetTitleOffset" in line for line in lines), False),
    )


def test_a_draw_is_left_out_when_the_option_says_nodraw():
    """``SavePrimitiveDraw``: a histogram saved as part of something larger is not drawn by it."""
    written: list[str] = []
    ROOT.TH1D("h", "t", 2, 0, 2).SavePrimitive(written, "nodraw")
    expect((any("Draw(" in line for line in written), False), (len(written) > 2, True))


def test_a_histogram_a_program_took_out_of_a_directory_and_marked_is_written_so():
    """ROOT writes the three lines its own ``fDirectory``, ``kNoStats`` and ``fOption`` ask for, and
    a histogram it holds in a directory or does not mark writes none of them."""
    ROOT.TH1D.AddDirectory(False)
    try:
        histogram = ROOT.TH1D("h", "t", 2, 0, 2)
        histogram.SetStats(False)
        histogram.SetOption("HIST")
    finally:
        ROOT.TH1D.AddDirectory(True)
    lines = _saved_macro(histogram, "look.C")
    name = _variable(lines)
    expect(
        (f"   {name}->SetDirectory(nullptr);" in lines, True),
        (f"   {name}->SetStats(0);" in lines, True),
        (f'   {name}->SetOption("HIST");' in lines, True),
    )


def test_a_name_root_leaves_alone_gets_no_count_appended():
    """``ProvideSaveName`` leaves a name holding ``Graph`` or ``_stack_`` as it is, and a ``colz``
    option with it - those are the members of something larger ROOT has already named."""
    histogram = ROOT.TH1D("_stack_0", "t", 2, 0, 2)
    expect((_variable(_saved_macro(histogram, "stack.C")), "_stack_0"))

