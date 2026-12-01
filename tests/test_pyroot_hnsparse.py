"""``THnSparseD`` keeps only the bins it was given and builds the dense array on demand."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as R


def test_three_fills_into_two_bins_keep_both_and_sum_to_three():
    hist = R.THnSparseD("h", "two axes", 2, 10, 0.0, 10.0)
    for x, y in ((1.0, 1.0), (2.0, 2.0), (2.0, 2.0)):
        hist.Fill([x, y])
    assert hist.GetEntries() == 3.0
    assert hist.GetNbinsFilled() == 2
    assert hist.GetNdim() == 2
    assert hist.GetNbins(1) == 10


def test_a_coordinate_lands_in_the_bin_its_range_puts_it_in():
    hist = R.THnSparseD(ndims=1, nbins=10, low=0.0, high=10.0)
    hist.Fill(0.5)                 # x = 0.5 of 0..10 in ten bins -> bin 1
    assert hist.GetBinContent([1]) == 1.0
    assert hist.GetBinContent([0]) == 0.0


def test_a_coordinate_below_or_above_the_range_goes_to_under_or_overflow():
    hist = R.THnSparseD(ndims=1, nbins=10, low=0.0, high=10.0)
    hist.Fill(-3.0)
    hist.Fill(99.0)
    assert hist.GetBinContent([0]) == 1.0     # underflow
    assert hist.GetBinContent([11]) == 1.0    # overflow


def test_setting_an_axis_range_changes_which_bin_a_coordinate_lands_in():
    hist = R.THnSparseD(ndims=1, nbins=10, low=0.0, high=1.0)
    hist.SetAxisRange(0.0, 10.0, 0)
    hist.Fill(9.5)
    assert hist.GetBinContent([10]) == 1.0


def test_setbincontent_creates_a_bin_and_getbincontent_reads_it_back():
    hist = R.THnSparseD(ndims=2, nbins=(4, 4))
    hist.SetBinContent([2, 3], 7.5)
    assert hist.GetBinContent([2, 3]) == 7.5
    assert hist.GetEntries() == 7.5


def test_a_projection_sums_the_axes_it_was_not_given():
    hist = R.THnSparseD(ndims=2, nbins=(3, 5), low=0.0, high=5.0)
    hist.SetBinContent([1, 1], 2.0)
    hist.SetBinContent([1, 2], 3.0)
    along_x = hist.Projection(0)
    assert along_x.shape == (5,)          # three bins plus under and overflow
    assert along_x[1] == 5.0
    full = hist.Projection()
    assert full.shape == (5, 7) and full[1, 2] == 3.0


def test_a_fill_with_the_wrong_number_of_coordinates_is_refused():
    hist = R.THnSparseD(ndims=2, nbins=(4, 4))
    with pytest.raises(ValueError, match="2 axes was given 1"):
        hist.Fill([1.0])


def test_an_empty_histogram_has_no_bins_and_projects_to_zeros():
    hist = R.THnSparseD(ndims=1, nbins=3)
    assert hist.GetEntries() == 0.0
    assert hist.GetNbinsFilled() == 0
    assert np.array_equal(hist.Projection(), np.zeros(5))
