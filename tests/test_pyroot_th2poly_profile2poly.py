

def test_a_slice_content_is_kept_per_bin_as_root_keeps_it():
    """``SetSliceContent`` stores what a caller sets, and an unset bin answers 0."""
    import xrdroot.pyroot as R

    profile = R.TProfile2Poly("p", "t", 0.0, 10.0, 0.0, 10.0)
    assert profile.GetSliceContent(2) == 0.0
    profile.SetSliceContent(2, 5.5)
    assert profile.GetSliceContent(2) == 5.5
    assert profile.GetSliceContent(3) == 0.0


def test_the_bin_layout_constants_are_the_values_root_reports():
    """The oracle's own values: 1048576, 2 and 8, not a guess from their names."""
    import xrdroot.pyroot as R

    assert R.TProfile2Poly.kAutoBinPTwo == 1048576
    assert R.TProfile2Poly.kDifferentBinLimits == 2
    assert R.TProfile2Poly.kDifferentNumberOfBins == 8


def test_a_point_inside_a_bins_polygon_is_inside_that_bin_only():
    """``IsInsideBin`` is ROOT's crossing count over the contour ``AddBin`` stored."""
    import xrdroot.pyroot as R

    graph = R.TGraph(4, [0.0, 5.0, 5.0, 0.0], [0.0, 0.0, 5.0, 5.0])
    profile = R.TProfile2Poly("p", "t", 0.0, 10.0, 0.0, 10.0)
    assert profile.AddBin(graph) == 1
    assert profile.IsInsideBin(1, 2.0, 2.0)
    assert not profile.IsInsideBin(1, 7.0, 7.0)
    assert not profile.IsInsideBin(0, 2.0, 2.0)
    assert not profile.IsInsideBin(9, 2.0, 2.0)
