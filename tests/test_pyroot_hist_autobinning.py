"""``kAutoBinPTwo``: the axis a power-of-two histogram gives itself, and the merge of them.

Every number here is the one ROOT 6.40.04 answers for the same fills, printed by the
oracle's ``root`` for the fixtures these tests build, together with the message it prints.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh


@pytest.fixture(autouse=True)
def _session(tmp_path) -> Iterator[None]:
    yield from fresh(tmp_path)


def _p2(name: str, values: list[float], weight: float = 1.0, buffer: int | None = 100):
    """A histogram of no range autobinned by powers of two, its buffer emptied halfway in."""
    h = ROOT.TH1D(name, name, 50, 0.0, -1.0)
    h.SetBit(ROOT.TH1.kAutoBinPTwo)
    if buffer is not None:
        h.SetBuffer(buffer)
    for value in values:
        h.Fill(value, weight)
    return h


def _axis(h) -> tuple[int, float, float]:
    axis = h.GetXaxis()
    return axis.GetNbins(), axis.GetXmin(), axis.GetXmax()


def test_a_power_of_two_axis_is_the_one_root_finds_for_those_entries():
    """ROOT: a ramp of 1.0 to 11.0 gets 92 bins from 0.25 to 11.75, its 0.125 bins leaving
    a twentieth of them free at either end; -0.5 to 0.5 gets 76 bins about zero."""
    assert _axis(_p2("ramp", [1.0 + 0.1 * i for i in range(101)])) == (92, 0.25, 11.75)
    assert _axis(_p2("small", [-0.5 + 0.01 * i for i in range(101)])) == (
        76, -0.59375, 0.59375)


def test_a_power_of_two_autobin_falls_back_to_the_limits_finder_for_one_value(capsys):
    """ROOT: ``Warning in <TH1D::BufferEmpty>: inconsistency found by power-of-2 autobin
    algorithm: fallback to standard method``, and the limits finder's 50 bins from -1.7."""
    h = _p2("flat", [-0.5] * 101)
    assert "Warning in <TH1D::BufferEmpty>: inconsistency found by power-of-2 autobin " \
        "algorithm: fallback to standard method" in capsys.readouterr().err
    assert _axis(h) == (50, -1.7, 0.7)
    assert h.GetEntries() == 101.0


def test_the_side_left_free_at_the_ends_comes_from_hist_binning_auto_side():
    """ROOT reads ``Hist.Binning.Auto.Side`` for it: a fifth of the bins free at either end
    makes the same entries 114 bins from -0.890625, as the oracle prints with it set."""
    ROOT.gEnv.SetValue("Hist.Binning.Auto.Side", "0.2")
    try:
        assert _axis(_p2("small", [-0.5 + 0.01 * i for i in range(101)])) == (
            114, -0.890625, 0.890625)
    finally:
        ROOT.gEnv.SetValue("Hist.Binning.Auto.Side", "0.05")


def test_the_tutorial_s_first_histogram_takes_the_axis_root_gives_it():
    """``hist/hist101_TH1_autobinning.C``'s myh0, drawn from TRandom3(1234567)'s first 1000."""
    rndm = ROOT.TRandom3(1234567)
    values = [rndm.Gaus(3, 1) for _ in range(1001)]
    assert _axis(_p2("myh0", values, buffer=None)) == (66, -1.0, 7.25)


def test_merging_power_of_two_histograms_makes_root_s_axis_and_counts():
    """ROOT merges the tutorial's ten histograms onto 57 bins from -0.5 to 6.625, of which
    10007 of the 10010 entries' weights are inside, and its mean is the sums' own."""
    rndm = ROOT.TRandom3(1234567)
    listed = ROOT.TList()
    listed.SetOwner(True)
    for j in range(10):
        h = ROOT.TH1D(f"myh{j}", "Auto P2, merged", 50, 0.0, -1.0)
        h.SetBit(ROOT.TH1.kAutoBinPTwo)
        for _ in range(1001):
            h.Fill(rndm.Gaus(3, 1))
        listed.Add(h)
    merged = listed.First()
    listed.Remove(merged)
    assert merged.Merge(listed) == 10010
    assert _axis(merged) == (57, -0.5, 6.625)
    assert (merged.GetEntries(), merged.GetSumOfWeights()) == (10010.0, 10007.0)
    assert merged.GetMean() == pytest.approx(3.011423589, rel=1e-9)
    assert merged.GetRMS() == pytest.approx(0.997275417, rel=1e-9)


def test_a_power_of_two_merge_adds_the_bins_at_their_centres_and_the_squares_too():
    """ROOT: three weighted histograms of 92 bins, 606 of weight inside, and the errors
    are the squares of the weights added bin by bin."""
    listed = ROOT.TList()
    listed.SetOwner(True)
    for j in range(3):
        listed.Add(_p2(f"w{j}", [1.0 + 0.1 * i + j * 0.05 for i in range(101)], 2.0))
    merged = listed.First()
    listed.Remove(merged)
    assert merged.Merge(listed) == 303
    assert _axis(merged) == (92, 0.25, 11.75)
    assert (merged.GetBinError(1), merged.GetBinError(20)) == (0.0, 3.4641016151377544)
    assert merged.GetSumOfWeights() == 606.0


def _booked(name: str, nbins: int, low: float, high: float):
    """A histogram of a range it was given, autobinned by powers of two."""
    h = ROOT.TH1D(name, name, nbins, low, high)
    h.SetBit(ROOT.TH1.kAutoBinPTwo)
    return h


def test_the_wider_bin_of_the_two_is_the_one_the_merge_is_binned_in():
    """ROOT: 8 bins of one and 4 of two merge into the 4 bins the wider one has."""
    first, second = _booked("a", 8, -1.0, 7.0), _booked("b", 4, -1.0, 7.0)
    first.Fill(3.0)
    second.Fill(3.0)
    assert first.Merge(_listing([second])) == 2
    assert _axis(first) == (4, -1.0, 7.0)
    assert (first.GetEntries(), first.GetSumOfWeights()) == (2.0, 2.0)


def test_power_of_two_ranges_that_do_not_meet_are_taken_together_while_nothing_fell_off():
    """ROOT: 8 bins of 20 to 28 and 8 of 0 to 8 - neither with anything beyond its ends -
    merge into the 28 bins that hold both, in either order."""
    for names in (("c", "d"), ("e", "f")):
        near, far = _booked(names[0], 8, 20.0, 28.0), _booked(names[1], 8, 0.0, 8.0)
        near.Fill(24.0)
        far.Fill(4.0)
        assert near.Merge(_listing([far])) == 2
        assert _axis(near) == (28, 0.0, 28.0)


def test_a_range_that_meets_another_keeps_the_entries_beyond_its_own_end():
    """ROOT: an entry in the overflow bin does not stop a merge of ranges that meet, and the
    merged histogram holds it as its own overflow."""
    first, second = _booked("g", 8, 0.0, 8.0), _booked("h", 8, 0.0, 8.0)
    first.Fill(4.0)
    first.Fill(100.0)
    second.Fill(4.0)
    assert first.Merge(_listing([second])) == 3
    assert _axis(first) == (8, 0.0, 8.0)
    assert (first.GetSumOfWeights(), first.GetBinContent(9)) == (2.0, 1.0)


def test_power_of_two_bins_whose_edges_are_a_fraction_of_a_bin_apart_are_refused():
    """ROOT refuses these with ``limits are inconsistent``: the wider bin's edges do not fall
    on the narrower one's, so a bin of one is not a whole number of bins of the other."""
    offset = _booked("i", 8, 0.0, 8.0)
    offset.Fill(4.0)
    half = _booked("j", 4, 0.5, 8.5)
    half.Fill(4.0)
    with pytest.raises(ValueError, match="bin edges of the two axes do not meet"):
        offset.Merge(_listing([half]))


def test_a_power_of_two_axis_of_no_width_at_all_is_refused():
    """ROOT refuses such an axis itself (``RecomputeAxisLimits``: "no binning not supported"),
    and no constructor here books one, so the two axes it would merge are stood in for."""
    from types import SimpleNamespace

    from xrdroot.pyroot.core import histops

    flat = SimpleNamespace(nbins=4, low=1.0, high=1.0, free=True, width=0.0)
    with pytest.raises(ValueError, match="bins of no width"):
        histops._widened(8, 0.0, 8.0, True, flat)


def test_a_merge_that_includes_an_empty_histogram_counts_only_the_entries_there_are():
    """ROOT: the empty one's axis takes part in the range and its sums do not."""
    full, empty = _booked("n", 8, -1.0, 7.0), _booked("o", 8, -1.0, 7.0)
    full.Fill(3.0)
    assert full.Merge(_listing([empty])) == 1
    assert _axis(full) == (8, -1.0, 7.0)
    assert (full.GetEntries(), full.GetSumOfWeights()) == (1.0, 1.0)


def test_power_of_two_histograms_whose_bins_are_out_of_ratio_are_refused():
    first = ROOT.TH1D("p1", "p1", 8, -1.0, 7.0)
    first.SetBit(ROOT.TH1.kAutoBinPTwo)
    first.Fill(0.0)
    second = ROOT.TH1D("p2", "p2", 12, -1.0, 7.0)
    second.SetBit(ROOT.TH1.kAutoBinPTwo)
    second.Fill(0.0)
    with pytest.raises(ValueError, match="not in integer ratio"):
        first.Merge(_listing([second]))


def test_power_of_two_histograms_that_do_not_meet_are_refused_when_entries_fell_off():
    here = ROOT.TH1D("d1", "d1", 8, -1.0, 7.0)
    here.SetBit(ROOT.TH1.kAutoBinPTwo)
    here.Fill(0.0)
    here.Fill(100.0)  # past the end: the overflow bin stops the range stretching
    there = ROOT.TH1D("d2", "d2", 8, 100.0, 108.0)
    there.SetBit(ROOT.TH1.kAutoBinPTwo)
    there.Fill(104.0)
    with pytest.raises(ValueError, match="do not meet"):
        here.Merge(_listing([there]))


def test_a_power_of_two_merge_of_histograms_with_nothing_in_them_leaves_them_alone():
    empty = ROOT.TH1D("e1", "e1", 8, -1.0, 7.0)
    empty.SetBit(ROOT.TH1.kAutoBinPTwo)
    other = ROOT.TH1D("e2", "e2", 8, -1.0, 7.0)
    other.SetBit(ROOT.TH1.kAutoBinPTwo)
    assert empty.Merge(_listing([other])) == 0
    assert _axis(empty) == (8, -1.0, 7.0)


def test_a_merge_of_power_of_two_histograms_of_two_axes_is_refused():
    plane = ROOT.TH2D("m1", "m1", 4, 0, 1, 4, 0, 1)
    plane.SetBit(ROOT.TH1.kAutoBinPTwo)
    plane.Fill(0.5, 0.5)
    other = ROOT.TH2D("m2", "m2", 4, 0, 1, 4, 0, 1)
    other.SetBit(ROOT.TH1.kAutoBinPTwo)
    other.Fill(0.5, 0.5)
    with pytest.raises(ValueError, match="only one-dimensional histograms"):
        plane.Merge(_listing([other]))


def _listing(hists) -> ROOT.TList:
    """A ``TList`` of the histograms, as ``TH1::Merge`` is given one."""
    listed = ROOT.TList()
    listed.SetOwner(True)
    for h in hists:
        listed.Add(h)
    return listed
