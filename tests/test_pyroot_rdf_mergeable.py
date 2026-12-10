"""``ROOT::Detail::RDF::GetMergeableValue`` and ``MergeValues``, with the numbers and the
refusals of ROOT's own ``dataframe_merge_results.cxx``."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT

GetMergeableValue = ROOT.Detail.RDF.GetMergeableValue
MergeValues = ROOT.Detail.RDF.MergeValues


def _frame(entries: int = 100, scale: int = 1):
    return ROOT.RDataFrame(entries).Define("x", f"rdfentry_ * {scale}.0")


def test_two_counts_of_one_frame_add_up_and_the_values_moved_in_are_left_null():
    count = ROOT.RDataFrame(100).Count()
    first, second = GetMergeableValue(count), GetMergeableValue(count)
    assert isinstance(first, ROOT.Detail.RDF.RMergeableValue) and bool(first)
    merged = MergeValues(first, second)
    assert merged.GetValue() == 200
    assert (bool(first), bool(second), bool(merged)) == (False, False, True)
    assert count.GetValue() == 100


def test_means_deviations_and_statistics_add_up_as_if_one_loop_had_seen_all():
    one, two = _frame(10), _frame(20)
    mean = MergeValues(GetMergeableValue(one.Mean("x")), GetMergeableValue(two.Mean("x")))
    assert mean.GetValue() == pytest.approx((4.5 * 10 + 9.5 * 20) / 30.0, rel=1e-15)
    spread = MergeValues(
        GetMergeableValue(_frame().StdDev("x")), GetMergeableValue(_frame().StdDev("x"))
    )
    # 28.938506974784449 is ROOT's own expectation; summing in another order than ROOT's
    # running mean rounds the last digits differently.
    assert spread.GetValue() == pytest.approx(28.938506974784449, rel=1e-14)
    stats = MergeValues(
        GetMergeableValue(_frame().Stats("x")), GetMergeableValue(_frame().Stats("x"))
    ).GetValue()
    assert (stats.GetN(), stats.GetMean(), stats.GetMin(), stats.GetMax()) == (200, 49.5, 0, 99)


def test_five_histograms_are_merged_in_one_call():
    booked = [_frame().Histo1D(("h", "h", 100, 0.0, 100.0), "x") for _ in range(5)]
    merged = MergeValues(*(GetMergeableValue(each) for each in booked)).GetValue()
    assert (merged.GetEntries(), merged.GetMean()) == (500.0, 49.5)
    assert booked[0].GetValue().GetEntries() == 100.0


def test_results_of_different_actions_are_refused_in_roots_words():
    """ROOT's ``WrongMergeMinMax``: a minimum and a maximum are the same type of value and
    still not to be added."""
    frame = _frame()
    least, most = GetMergeableValue(frame.Min("x")), GetMergeableValue(frame.Max("x"))
    with pytest.raises(ValueError) as told:
        MergeValues(least, most)
    assert str(told.value) == "Results from different actions cannot be merged together."
    with pytest.raises(ValueError, match="different actions"):
        least.Merge(frame.Min("x"))
    assert MergeValues(least, GetMergeableValue(frame.Min("x"))).GetValue() == 0.0


def test_cut_flows_add_up_cut_by_cut_and_only_of_the_same_cuts():
    def report(scale: int, second: str = "Cut2"):
        return _frame(100, scale).Filter("x>25.", "Cut1").Filter("x>50.", second).Report()

    merged = MergeValues(GetMergeableValue(report(1)), GetMergeableValue(report(2))).GetValue()
    assert merged.AsString() == (
        "Cut1                : pass=161        all=200        -- eff=80.50 % "
        "cumulative eff=80.50 %\n"
        "Cut2                : pass=123        all=161        -- eff=76.40 % "
        "cumulative eff=61.50 %\n"
    )
    with pytest.raises(RuntimeError) as told:
        MergeValues(GetMergeableValue(report(1)), GetMergeableValue(report(1, "Other")))
    assert str(told.value) == "Cutflow report with different cut names cannot be merged."


def test_varied_results_are_merged_key_by_key_in_place():
    """ROOT's ``MergeVariedHisto``."""
    frame = ROOT.RDataFrame(10).Define("x", "1")
    booked = frame.Vary("x", "ROOT::RVecI{-1, 2}", 2).Histo1D("x")
    VariationsFor = ROOT.RDF.Experimental.VariationsFor
    first = GetMergeableValue(VariationsFor(booked))
    second = GetMergeableValue(VariationsFor(booked))
    assert MergeValues(first, second) is first
    keys = first.GetKeys()
    assert isinstance(keys, ROOT.std.vector["std::string"])
    assert list(keys) == ["nominal", "x:0", "x:1"]
    found = [first.GetVariation(key) for key in keys]
    assert [(each.GetMean(), each.GetEntries()) for each in found] == [(1, 20), (-1, 20), (2, 20)]
    assert repr(first) == "<RMergeableVariations of nominal, x:0, x:1>"
    with pytest.raises(RuntimeError) as told:
        first.GetVariation("x:2")
    assert str(told.value) == 'RMergeableVariations: no result with key "x:2".'
    other = GetMergeableValue(VariationsFor(frame.Histo1D("x")))
    with pytest.raises(ValueError, match="different actions"):
        MergeValues(first, other)
    with pytest.raises(ValueError, match="different actions"):
        first.Merge(GetMergeableValue(booked))


def test_what_detail_rdf_does_not_have_is_said_so():
    with pytest.raises(AttributeError) as told:
        getattr(ROOT.Detail.RDF, "Nothing")  # noqa: B009 - the lookup is what is tested
    assert str(told.value) == "ROOT has Detail.RDF.Nothing; xrdroot.pyroot does not yet"
