"""``TKDTreeBinning``: the leaves of ROOT's k-d tree over a data set, taken as the bins.

``TH2Poly`` is what makes it useful - a data-driven binning with no empty bin - and the
numbers here are the ones ROOT 6.40.04 answers for the same points, measured on the
oracle: the counts, the boxes, the densities, and the bins the density searches name.
ROOT's tree is what a macro's output is compared against, so the tree is ROOT's.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pyroot.core import tkdtree

#: How many points the tests bin, and how many bins they ask for.
POINTS, BINS = 200, 20


def spread(size: int = POINTS, dim: int = 2) -> np.ndarray:
    """``size`` points of ``dim`` dimensions as ROOT keeps them: one run of each dimension."""
    points = np.random.default_rng(11).normal(0.0, 1.0, (size, dim))
    return points.T.reshape(-1)


def tutorial_points() -> np.ndarray:
    """``math/kdTreeBinning.C``'s sample: 10 000 gaussian pairs, as the macro draws them."""
    drawn = ROOT.TRandom3()
    drawn.SetSeed(1)
    points = np.zeros(2 * 10000)
    for axis, (mean, sigma) in enumerate(((0.0, 2.0), (2.0, 3.0))):
        for at in range(10000):
            points[10000 * axis + at] = drawn.Gaus(mean, sigma)
    return points


def test_every_point_lands_in_exactly_one_bin() -> None:
    found = ROOT.TKDTreeBinning(POINTS, 2, spread(), BINS)
    assert (found.GetNBins(), found.GetDim()) == (BINS, 2)
    assert sum(found.GetBinContent(bin) for bin in range(BINS)) == POINTS


def test_a_bin_is_the_box_of_the_points_it_counts() -> None:
    data = spread()
    found = ROOT.TKDTreeBinning(POINTS, 2, data, BINS)
    low, high = found.GetBinsMinEdges(), found.GetBinsMaxEdges()
    points = np.asarray(data).reshape(2, POINTS).T
    assert np.shape(low) == (BINS * 2,)
    for bin in range(BINS):
        inside = np.ones(POINTS, dtype=bool)
        for axis in range(2):
            low_edge, high_edge = low[bin * 2 + axis], high[bin * 2 + axis]
            inside &= (low_edge <= points[:, axis]) & (points[:, axis] <= high_edge)
        assert found.GetBinContent(bin) <= int(inside.sum())
        assert found.GetBinMinEdges(bin).tolist() == low[bin * 2 : bin * 2 + 2].tolist()
        assert found.GetBinMaxEdges(bin).tolist() == high[bin * 2 : bin * 2 + 2].tolist()


def test_the_bins_of_neighbours_share_an_edge_rather_than_nearly_sharing_one() -> None:
    """A leaf's edge is the split value of the nearest ancestor that cut that dimension,
    so a pair of leaves either side of a cut meet on it exactly - ROOT's own boxes."""
    found = ROOT.TKDTreeBinning(POINTS, 2, spread(), BINS)
    upper = {float(found.GetBinMaxEdges(bin)[0]) for bin in range(BINS)}
    lower = {float(found.GetBinMinEdges(bin)[0]) for bin in range(BINS)}
    assert len(upper & lower) > 1


def test_the_data_extremes_are_the_ones_the_data_has() -> None:
    data = spread()
    found = ROOT.TKDTreeBinning(POINTS, 2, data, 4)
    points = np.asarray(data).reshape(2, POINTS).T
    assert (found.GetDataMin(0), found.GetDataMax(0)) == (points[:, 0].min(), points[:, 0].max())
    assert (found.GetDataMin(1), found.GetDataMax(1)) == (points[:, 1].min(), points[:, 1].max())


def test_a_group_with_no_spread_is_still_cut_in_two() -> None:
    """Eight identical points over four bins: every box has no volume, and ROOT divides by
    it all the same, so every density is infinite rather than absent."""
    found = ROOT.TKDTreeBinning(8, 2, np.ones(16), 4)
    assert sum(found.GetBinContent(bin) for bin in range(4)) == 8
    assert (found.GetBinVolume(0), found.GetBinDensity(0)) == (0.0, math.inf)


def test_a_bins_volume_and_density_are_its_box_s() -> None:
    found = ROOT.TKDTreeBinning(POINTS, 2, spread(), 10)
    assert found.GetBinVolume(0) > 0.0
    assert found.GetBinDensity(0) == found.GetBinContent(0) / found.GetBinVolume(0)


def test_more_bins_than_points_is_refused_in_a_sentence() -> None:
    with pytest.raises(ValueError, match="cannot hold 20 bins"):
        ROOT.TKDTreeBinning(4, 1, [1.0, 2.0, 3.0, 4.0], 20)
    with pytest.raises(ValueError, match="cannot hold 0 bins"):
        ROOT.TKDTreeBinning(4, 1, [1.0, 2.0, 3.0, 4.0], 0)


def test_a_binning_reads_only_the_values_its_size_and_dimension_ask_for() -> None:
    """ROOT reads ``dim * size`` values from the pointer it is given, so the extra coordinates
    a macro's array carries - ``&smp[size]`` handed over as a whole column - are ignored."""
    drawn = np.arange(12.0)
    found = ROOT.TKDTreeBinning(4, 1, drawn, 2)
    assert (found.GetDataMin(0), found.GetDataMax(0), found.GetBinContent(0)) == (0.0, 3.0, 2)


def test_a_binning_given_too_few_values_is_refused_in_a_sentence() -> None:
    with pytest.raises(ValueError, match="reads 6 values and was given 4"):
        ROOT.TKDTreeBinning(3, 2, [1.0, 2.0, 3.0, 4.0], 2)
    with pytest.raises(ValueError, match="was given 0"):
        ROOT.TKDTreeBinning(4, 1, None, 2)


def test_a_bin_count_that_does_not_divide_the_data_gives_the_trees_own_extra_bin() -> None:
    """Fifty points over seven bins: ROOT's bucket is seven, and the tree's eighth leaf takes
    the leftover one point - ``GetNBins`` answers the tree, not the request."""
    found = ROOT.TKDTreeBinning(50, 2, ODD, 7)
    counts = [found.GetBinContent(bin) for bin in range(found.GetNBins())]
    assert (found.GetNBins(), counts) == (8, [7] * 7 + [1])


def test_the_density_searches_name_the_bins_roof_names() -> None:
    """The four numbers ``math/kdTreeBinning.C`` prints, before and after its sort."""
    found = ROOT.TKDTreeBinning(10000, 2, tutorial_points(), 50)
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (13, 29)
    found.SortBinsByDensity()
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (0, 49)


def test_a_sorted_binning_keeps_each_bins_box_with_its_density() -> None:
    found = ROOT.TKDTreeBinning(120, 2, TWO, 12)
    densities = [found.GetBinDensity(bin) for bin in range(12)]
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (9, 7)
    found.SortBinsByDensity()
    assert densities[9] == found.GetBinDensity(0) and densities[7] == found.GetBinDensity(11)
    assert [found.GetBinDensity(bin) for bin in range(12)] == sorted(densities)


def test_a_binning_sorted_downwards_puts_the_densest_bin_first() -> None:
    found = ROOT.TKDTreeBinning(120, 2, TWO, 12)
    found.SortBinsByDensity(False)
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (11, 0)


def test_one_dimension_is_sorted_by_its_edges_rather_than_its_densities() -> None:
    """ROOT leaves a one-dimensional binning to ``SortOneDimBinEdges``: a drawn histogram
    needs a monotone axis, so this sort does nothing at all."""
    found = ROOT.TKDTreeBinning(60, 1, ONE, 6)
    before = [found.GetBinDensity(bin) for bin in range(6)]
    found.SortBinsByDensity()
    assert [found.GetBinDensity(bin) for bin in range(6)] == before
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (2, 5)


def test_one_dimensional_edges_are_sorted_along_the_axis_and_closed_at_the_top() -> None:
    found = ROOT.TKDTreeBinning(60, 1, ONE, 6)
    in_the_tree = [0.2503980162775905, 0.9643323681944285, -3.2514384154965383,
                   -0.9406998682024224, -0.2520065902673078, 0.038400261555346496]  # fmt: skip
    assert [float(edge) for edge in found.GetOneDimBinEdges()] == in_the_tree
    sorted_edges = found.SortOneDimBinEdges()
    assert [float(edge) for edge in sorted_edges] == [
        -3.2514384154965383, -0.9406998682024224, -0.2520065902673078,
        0.038400261555346496, 0.2503980162775905, 0.9643323681944285,
        1.721971643856479]  # fmt: skip
    assert [float(edge) for edge in found.GetOneDimBinEdges()] == list(sorted_edges)
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (0, 5)


def test_sorting_one_dimensional_edges_downwards_answers_the_upper_ones() -> None:
    """ROOT hands back the closing list a histogram drawn right to left wants: the upper
    edges from the top down, ended by the lowest bin's lower edge."""
    found = ROOT.TKDTreeBinning(60, 1, ONE, 6)
    upper = [float(edge) for edge in found.SortOneDimBinEdges(False)]
    assert upper == [
        1.721971643856479, 0.9643323681944285, 0.2503980162775905,
        0.038400261555346496, -0.2520065902673078, -0.9406998682024224,
        -3.2514384154965383]  # fmt: skip
    assert [float(edge) for edge in found.GetOneDimBinEdges()] == upper[1:]  # the lowers
    assert (found.GetBinMinDensity(), found.GetBinMaxDensity()) == (5, 0)


def test_a_two_dimensional_binning_has_no_single_edge_list_to_ask_about() -> None:
    found = ROOT.TKDTreeBinning(120, 2, TWO, 12)
    with pytest.raises(ValueError, match="GetOneDimBinEdges answers for one-dimensional"):
        found.GetOneDimBinEdges()
    with pytest.raises(ValueError, match="SortOneDimBinEdges sorts one-dimensional"):
        found.SortOneDimBinEdges()


def test_a_node_past_the_terminal_row_gives_its_left_child_one_bucket() -> None:
    """ROOT's rows stop at ``fRowT0``, and past it a node hands one bucket to the left and
    the rest to its right. The tree ROOT builds never asks - its splits end there - so the
    arithmetic is asked here, where a negative row would otherwise shift by a negative."""
    assert tkdtree._left_count(8, 3, 1, 0) == 1


def test_a_node_with_fewer_spare_buckets_than_half_a_row_splits_in_the_middle() -> None:
    """A node whose buckets fill four fifths of a row gives its right child that half row."""
    assert tkdtree._left_count(5, 0, 1, 2) == 3


def test_a_binning_becomes_a_polygons_bins_with_every_count_kept() -> None:
    bins = ROOT.TKDTreeBinning(400, 2, spread(400), 32)
    low, high = bins.GetBinsMinEdges(), bins.GetBinsMaxEdges()
    poly = ROOT.TH2Poly("kd", "kd", bins.GetDataMin(0), bins.GetDataMax(0),
                        bins.GetDataMin(1), bins.GetDataMax(1))  # fmt: skip
    for number in range(bins.GetNBins()):
        poly.AddBin(low[number * 2], low[number * 2 + 1], high[number * 2], high[number * 2 + 1])
        poly.SetBinContent(number + 1, bins.GetBinContent(number))
    expect((poly.GetNumberOfBins(), 34), (poly.Integral(), 400))  # 32 bins of 12 leaves 16
    expect((sum(poly.GetBinContent(bin) for bin in ROOT.THistRange(poly)), 400))


#: The samples the numbers above were measured on, drawn in this order from one generator:
#: 120 points of two dimensions into 12 bins, 60 of one into 6, and 50 of two into 7 - which
#: does not divide them, so the tree's own eighth bin takes the leftover point.
_DRAWN = np.random.default_rng(7)
TWO = _DRAWN.normal(0.0, 1.0, (120, 2)).T.reshape(-1)
ONE = _DRAWN.normal(0.0, 1.0, 60)
ODD = _DRAWN.normal(0.0, 1.0, (50, 2)).T.reshape(-1)


def test_findbin_follows_the_tree_to_the_leaf_and_its_sorted_position() -> None:
    """``FindBin`` walks the cuts ROOT recorded, then maps a sorted bin back to its new place."""
    data = spread(120, 2)
    bins = ROOT.TKDTreeBinning(120, 2, data, 12)
    for at in (0, 17, 119):
        point = (float(data[at]), float(data[120 + at]))
        number = bins.FindBin(point)
        low, high = bins.GetBinMinEdges(number), bins.GetBinMaxEdges(number)
        assert low[0] <= point[0] <= high[0] and low[1] <= point[1] <= high[1]
        center = bins.GetBinCenter(number)
        assert tuple(center) == tuple((low + high) / 2.0)
    assert bins.GetTree().GetNNodes() + 1 == bins.GetNBins()
    bins.SortBinsByDensity(True)
    for at in (0, 17, 119):
        point = (float(data[at]), float(data[120 + at]))
        number = bins.FindBin(point)
        low, high = bins.GetBinMinEdges(number), bins.GetBinMaxEdges(number)
        assert low[0] <= point[0] <= high[0] and low[1] <= point[1] <= high[1]


def test_findbin_follows_one_dimensional_bins_after_their_edges_are_sorted() -> None:
    bins = ROOT.TKDTreeBinning(60, 1, ONE, 6)
    bins.SortOneDimBinEdges(True)
    point = float(ONE[0])
    number = bins.FindBin([point])
    assert bins.GetBinMinEdges(number) <= point <= bins.GetBinMaxEdges(number)
