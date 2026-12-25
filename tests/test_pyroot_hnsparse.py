"""``THnSparse`` and ``THn`` by ROOT's names: filled, read, projected, added and written.

The expectations are what ROOT 6.40.04 prints for the same calls - a sparse histogram of
floats over the donor's three axes, in chunks of four, then a dense one - so each is held to
ROOT's bin numbers, entries, errors and messages rather than to a reading of its source.
"""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as R
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError

BINS, LOW, HIGH = [4, 3, 300], [0.0, -1.0, 0.0], [4.0, 2.0, 30.0]


def _filled() -> R.THnSparseF:
    """The macro's histogram: three fills of the first bin and one of the next."""
    sparse = R.THnSparseF("s", "floats;x;y;z", 3, BINS, LOW, HIGH, 4)
    sparse.Fill(np.array([0.5, 0.5, 1.0]))
    sparse.Fill(1.5, 0.5, 1.0)
    sparse.Fill(0.5, 0.5, 1.0, 2.5)
    return sparse


def test_a_sparse_histogram_names_its_axes_and_takes_their_titles_from_its_own():
    sparse = _filled()
    expect(
        (sparse.ClassName(), "THnSparseT<TArrayF>"),
        (sparse.GetTitle(), "floats"),
        ([sparse.GetAxis(d).GetTitle() for d in range(3)], ["x", "y", "z"]),
        (sparse.GetAxis(2).GetName(), "axis2"),
        (sparse.GetNdimensions(), 3),
        (sparse.GetListOfAxes().GetEntries(), 3),
        (sparse.GetChunkSize(), 4),
    )
    sparse.SetName("renamed")
    assert sparse.GetName() == "renamed"


def test_filling_with_the_wrong_number_of_values_is_refused_as_root_says(capsys):
    assert _filled().Fill(1.0, 2.0) == -1
    assert capsys.readouterr().err == (
        "Error in <THnSparseT<TArrayF>::Fill>: Wrong number of arguments for number of "
        "histogram axes.\n"
    )


def test_a_bin_is_found_by_its_coordinates_or_by_values_and_read_back_with_them():
    sparse = _filled()
    out = np.zeros(3, dtype=np.int32)
    expect(
        (sparse.GetBin(np.array([1, 2, 11], dtype=np.int32), False), 0),
        (sparse.GetBin(np.array([0.5, 0.5, 1.0])), 0),
        (sparse.GetBinContent(0, out), 3.5),
        (out.tolist(), [1, 2, 11]),
        (sparse.GetBinContent([1, 2, 11]), 3.5),
        (sparse.GetBinContent(7, out), 0.0),
        (out.tolist(), [-1, -1, -1]),
        (sparse.GetNbins(), 2),
        (sparse.GetEntries(), 3.0),
    )


def test_setting_and_adding_to_a_bin_counts_entries_and_its_error_as_root_does():
    sparse = _filled()
    where = [4, 3, 2]
    sparse.SetBinContent(where, 0.1)
    sparse.AddBinContent(where, 0.2)
    expect(
        (sparse.GetBinContent(where), pytest.approx(0.3)),
        (sparse.GetEntries(), 4.0),
        (sparse.GetNbins(), 3),
        (sparse.GetBinError(where), pytest.approx(0.547723, rel=1e-6)),
    )
    sparse.SetBinError(where, 0.5)
    expect(
        (sparse.GetCalculateErrors(), True),
        (sparse.GetBinError(where), 0.5),
        (sparse.GetBinError(0), pytest.approx(1.87083, rel=1e-5)),
        (sparse.GetSumw2(), 0.0),
    )
    sparse.SetBinError2(1, 4.0)
    sparse.AddBinError2(1, 5.0)
    assert sparse.GetBinError2(1) == 9.0


def test_scaling_keeps_the_entries_and_an_integral_respects_the_ranges_set():
    sparse = _filled()
    sparse.SetBinContent([4, 3, 2], 0.3)
    sparse.SetBinError([4, 3, 2], 0.5)
    sparse.Scale(2.0)
    assert (sparse.GetBinContent(0), sparse.GetEntries()) == (7.0, 4.0)
    assert sparse.GetBinError(0) == pytest.approx(3.74166, rel=1e-5)
    assert sparse.Integral(False) == pytest.approx(9.6)
    sparse.GetAxis(0).SetRange(1, 1)
    expect(
        (sparse.IsInRange([1, 2, 11]), True),
        (sparse.IsInRange([4, 3, 2]), False),
        (sparse.Integral(True), 7.0),
        (sparse.GetBinCenter([1, 2, 3]), pytest.approx([0.5, 0.5, 0.25])),
    )


def test_a_projection_onto_two_axes_is_a_th2d_named_and_counted_as_roots():
    sparse = _filled()
    sparse.GetAxis(0).SetRange(1, 1)
    made = sparse.Projection(1, 0, "E")  # y first, as ROOT's overload takes it
    expect(
        (made.ClassName(), "TH2D"),
        (made.GetName(), "s_proj_0_1"),
        (made.GetTitle(), "floats projection xy"),
        ((made.GetNbinsX(), made.GetNbinsY()), (1, 3)),
        (made.GetEntries(), 3.5),  # a range left a bin out: the effective entries
        (made.GetBinContent(1, 2), 3.5),
    )
    made.SetDirectory(None)


def test_projections_onto_one_and_three_axes_and_kept_axes():
    sparse = _filled()
    one = sparse.Projection(2)
    three = sparse.Projection(0, 1, 2, "A")
    expect(
        ((one.ClassName(), one.GetNbinsX(), one.GetEntries()), ("TH1D", 300, 3.0)),
        (one.GetXaxis().GetTitle(), "z"),
        ((three.ClassName(), three.GetBinContent(2, 2, 11)), ("TH3D", 1.0)),
    )
    sparse.SetBinContent([4, 3, 2], 0.3)
    sparse.GetAxis(2).SetRange(5, 20)
    rounded = sparse.Projection(2)  # the bin at z=2 left out: 4.5 of content counts 5
    sparse.GetAxis(2).SetRange(12, 20)
    empty = sparse.Projection(2)
    assert (rounded.GetNbinsX(), rounded.GetEntries()) == (16, 5.0)
    assert (empty.GetNbinsX(), empty.GetEntries()) == (9, 0.0)
    for made in (one, three, rounded, empty):
        made.SetDirectory(None)


def test_a_projection_onto_many_axes_is_a_sparse_histogram_too():
    sparse = _filled()
    made = sparse.Projection(2, np.array([2, 0], dtype=np.int32))
    expect(
        (made.ClassName(), "THnSparseT<TArrayF>"),
        (made.GetName(), "s_proj_2_0"),
        (made.GetNbins(), 2),
        (made.GetEntries(), 3.0),
        (made.GetAxis(0).GetNbins(), 300),
    )


def test_a_walk_over_the_bins_in_range_says_it_passed_some():
    sparse = _filled()
    sparse.GetAxis(0).SetRange(1, 1)
    walk = R.THnIter(sparse, True)
    coord = np.zeros(3, dtype=np.int32)
    assert (walk.HaveSkippedBin(), walk.RespectsAxisRange()) == (False, True)
    assert walk.Next(coord) == 0 and coord.tolist() == [1, 2, 11]
    assert walk.GetCoord(1) == 2 and not walk.HaveSkippedBin()
    assert walk.Next() == -1 and walk.HaveSkippedBin()
    assert R.THnIter(sparse).HaveSkippedBin() is False


def test_adding_a_histogram_adds_its_bins_entries_and_sums(capsys):
    sparse = _filled()
    sparse.SetBinError(0, 1.0)  # errors on: and the other has none, so its -1 is added
    other = R.THnSparseF("t", "other", 3, BINS, LOW, HIGH)
    other.Fill(np.array([0.5, 0.5, 1.0]), 3.0)
    other.SetBinContent(np.array([2, 2, 2], dtype=np.int32), 0.0)  # empty: not added
    sparse.Add(other, 2.0)
    expect(
        (sparse.GetEntries(), 3.0 + 2.0 * 2.0),
        (sparse.GetBinContent(0), 9.5),
        (sparse.GetNbins(), 2),
        (sparse.GetCalculateErrors(), False),  # 0 + 4 * -1: ROOT's errors fall away too
    )
    sparse.Add(R.THnSparseD("two", "two", 2, BINS, LOW, HIGH))
    sparse.Add(R.THnSparseD("other", "other", 3, [5, 3, 300], LOW, HIGH))
    assert capsys.readouterr().err == (
        "Warning in <THnSparseT<TArrayF>::Add>: Different number of dimensions, cannot carry "
        "out operation on the histograms\n"
        "Warning in <THnSparseT<TArrayF>::Add>: Different number of bins on axis 0, cannot "
        "carry out operation on the histograms\n"
    )


def test_errors_kept_in_both_add_their_squares_and_sums():
    first, second = _filled(), _filled()
    second.Sumw2()
    second.Fill(np.array([0.5, 0.5, 1.0]), 2.0)
    first.Add(second)
    assert first.GetCalculateErrors() and first.GetSumw() == 2.0
    assert first.GetSumwx(0) == 1.0 and first.GetSumwx2(0) == 0.5
    first.CalculateErrors(False)
    assert not first.GetCalculateErrors()
    first.CalculateErrors()
    assert first.GetCalculateErrors()


def test_print_says_what_roots_print_says(capsys):
    sparse = _filled()
    sparse.SetBinContent([4, 3, 2], 0.3)
    sparse.Print("asm")
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith('THnSparseT<TArrayF> (*0x') and lines[0].endswith('"s" "floats"')
    assert lines[1:] == [
        "  3 dimensions, 4 entries in 3 filled bins",
        '    axis 0 "x": 4 bins (0..4), variable bin sizes',
        '    axis 1 "y": 3 bins (-1..2), variable bin sizes',
        '    axis 2 "z": 300 bins (0..30), variable bin sizes',
        "  without error calculation",
        "  coordinates stored in 1 chunks of 4 entries",
        "    0.000331126 of bins filled using 0.00419426 of memory compared to an array",
    ]
    sparse.Sumw2()
    sparse.Print("s")
    assert capsys.readouterr().out.splitlines()[2:] == [
        "  with error calculation", "    Sum(w)=0, Sum(w^2)=0",
        "    axis 0: Sum(w*x)=0, Sum(w*x^2)=0", "    axis 1: Sum(w*x)=0, Sum(w*x^2)=0",
        "    axis 2: Sum(w*x)=0, Sum(w*x^2)=0",
    ]  # fmt: skip


def test_an_empty_histogram_cannot_say_how_much_memory_a_bin_takes(capsys):
    empty = R.THnSparseF("e", "e;a;b", 2, BINS, LOW, HIGH)
    assert empty.GetSparseFractionMem() == -1.0
    assert capsys.readouterr().err == (
        "Warning in <THnSparseT<TArrayF>::GetSparseFractionMem>: Cannot determine type of "
        "elements!\n"
    )
    assert (empty.GetNChunks(), empty.GetSparseFractionBins()) == (0, 0.0)
    assert empty.GetAxis(1).GetTitle() == "b"


def test_the_entries_are_printed_in_the_four_ways_roots_reference_shows(capsys):
    """roottest's ``hist/misc/testSparse.cxx`` asks for the entries four times: by bin number
    in the order they were filled, the same with the empty bins left out, along the axes so a
    raster of coordinates comes out, and along the axes with the empty ones left out.
    """
    sparse = R.THnSparseF("sparseHist", "sparseHist", 3, [5, 2, 2], [0.0] * 3, [5.0, 2.0, 2.0])
    sparse.Fill([3, 0, 1])
    sparse.Fill([3, 0, 1])
    sparse.Fill([0, 1, 0])
    sparse.PrintEntries()
    sparse.PrintEntries(0, -1, "0")
    sparse.PrintEntries(0, -1, "x")
    sparse.PrintEntries(0, -1, "0x")
    lines = capsys.readouterr().out.splitlines()
    # ``GetNbins`` counts the two bins filled, so the two plain walks print both and stop.
    assert lines[0:2] == ["Bin at (4,1,2) = 2", "Bin at (1,2,1) = 1"]
    assert lines[2:4] == lines[0:2]
    # ``x`` walks (5+2)*(2+2)*(2+2) = 112 bins, under- and overflow included, the last axis
    # fastest - as the reference has it, one ``Bin at (0,0,0) = 0`` through ``(6,3,3) = 0``.
    assert lines[4] == "Bin at (0,0,0) = 0"
    assert lines[5] == "Bin at (0,0,1) = 0"
    assert (lines[29], lines[74]) == ("Bin at (1,2,1) = 1", "Bin at (4,1,2) = 2")
    assert lines[115] == "Bin at (6,3,3) = 0"
    assert lines[116:] == ["Bin at (1,2,1) = 1", "Bin at (4,1,2) = 2"]
    assert len(lines) == 118


def test_a_bin_whose_error_is_kept_is_printed_with_it(capsys):
    """ROOT prints ``(+/- %g)`` per bin only when the histogram keeps the squared weights."""
    sparse = R.THnSparseD("e", "e;a;b", 2, [2, 2], [0.0, 0.0], [2.0, 2.0])
    sparse.Sumw2()
    sparse.Fill([0.5, 0.5])
    sparse.Fill([0.5, 0.5])
    sparse.PrintEntries()
    assert capsys.readouterr().out == "Bin at (1,1) = 2 (+/- 1.41421)\n"


def test_a_bin_holding_nothing_is_left_out_and_the_walk_stops_at_the_last_bin(capsys):
    """A bin emptied after it was filled is made but holds nothing, so ``0`` leaves it out - and
    the walk then stops at the histogram's last bin instead of looking for one more for ever."""
    sparse = R.THnSparseD("e", "e;a;b", 2, [2, 2], [0.0, 0.0], [2.0, 2.0])
    sparse.Fill([0.5, 0.5])
    sparse.Fill([1.5, 1.5])
    sparse.SetBinContent(sparse.GetBin([0.5, 0.5]), 0.0)
    sparse.PrintEntries(0, -1, "0")
    assert capsys.readouterr().out == "Bin at (2,2) = 1\n"


def test_a_title_with_more_axes_than_the_histogram_is_refused_as_root_does(capsys):
    R.THnSparseD("e", "a;b;c;d;extra", 3, BINS, LOW, HIGH)
    assert capsys.readouterr().err == (
        "Error in <THnBase::SetTitle>: Trying to assign a title to axis 4 for a 3-dimensional "
        "histogram.\n"
    )


def test_a_histogram_made_from_axes_keeps_their_titles_over_its_own():
    axes = [R.TAxis(4, 0.0, 4.0), R.TAxis(3, -1.0, 2.0)]
    axes[0].SetTitle("kept")
    made = R.THnSparseI("i", "made;given;also", axes)
    assert [made.GetAxis(d).GetTitle() for d in range(2)] == ["kept", "also"]
    edges = R.THnSparseD("v", "v", 2, [2, 3], [[0.0, 1.0, 5.0], [0.0, 1.0, 2.0, 4.0]])
    assert edges.GetAxis(0).GetXbins()[2] == 5.0
    edges.SetBinEdges(1, [0.0, 2.0, 3.0, 4.0])
    assert edges.GetAxis(1).GetBinUpEdge(1) == 2.0
    assert R.THnSparseC().GetNdimensions() == 0
    made.Reset()
    assert made.GetNbins() == 0


def test_a_dense_histogram_numbers_its_cells_as_roots_grid_does(capsys):
    dense = R.THnD("d", "dense", 3, BINS, LOW, HIGH)
    dense.Fill(np.array([0.5, 0.5, 1.0]), 0.5)
    coord = np.zeros(3, dtype=np.int32)
    bin = dense.GetBin(np.array([0.5, 0.5, 1.0]))
    expect(
        ((dense.ClassName(), dense.GetNbins(), bin), ("THnT<double>", 9060, 2125)),
        (dense.GetBinContent(bin, coord), 0.5),
        (coord.tolist(), [1, 2, 11]),
        (dense.GetWeightSum(), 0.0),
    )
    dense.Print("s")
    assert capsys.readouterr().out.splitlines()[1:] == [
        "  3 dimensions, 1 entries in 9060 filled bins", "  without error calculation",
    ]  # fmt: skip
    dense.SetEntries(5.0)
    assert dense.GetEntries() == 5.0
    assert R.THnL64 is R.THnL


def test_sparse_and_dense_histograms_are_written_and_read_back_as_roots_classes(tmp_path):
    path = str(tmp_path / "many.root")
    out = R.TFile(path, "RECREATE")
    sparse = _filled()
    dense = R.THnF("d", "dense", 3, BINS, LOW, HIGH)
    dense.Fill(np.array([0.5, 0.5, 1.0]))
    sparse.Write()
    dense.Write()
    out.Close()
    back = R.TFile(path)
    read, again = back.Get("s"), back.Get("d")
    expect(
        ((type(read).__name__, read.ClassName()), ("THnSparseF", "THnSparseT<TArrayF>")),
        ((read.GetNbins(), read.GetEntries()), (2, 3.0)),
        (read.GetAxis(0).GetTitle(), "x"),
        ((type(again).__name__, again.GetBinContent([1, 2, 11])), ("THnF", 1.0)),
    )
    back.Close()
    with xrdroot.open_root(path) as file:
        assert file.key("s").classname == "THnSparseT<TArrayF>"


def test_histograms_without_errors_scale_add_and_print_their_counts_alone(capsys):
    """No errors kept: a scale leaves the squares alone, an addition adds no sums but the
    entries, and a plain ``Print`` says only how full it is."""
    first, second = _filled(), _filled()
    first.Scale(0.5)
    first.Add(second)
    expect(
        (first.GetBinContent(0), 3.5 * 0.5 + 3.5),
        (first.GetEntries(), 6.0),
        (first.GetCalculateErrors(), False),
    )
    first.SetTitle("again;u")
    assert (first.GetTitle(), first.GetAxis(0).GetTitle()) == ("again", "u")
    first.Print()
    assert len(capsys.readouterr().out.splitlines()) == 2
    walk = R.THnIter(first)
    assert (walk.Next(), walk.Next()) == (0, 1)


@pytest.mark.parametrize(
    ("number", "named"),
    [("float", "THnF"), ("Double_t", "THnD"), (int, "THnI"), ("char", "THnC"),
     ("short", "THnS"), ("Long64_t", "THnL")],
)  # fmt: skip
def test_a_dense_histogram_is_named_by_its_template_too(number, named) -> None:
    assert R.THnT[number] is getattr(R, named)


def test_a_dense_histogram_of_a_number_root_does_not_build_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="ROOT builds THnT for char, short"):
        R.THnT["bool"]
