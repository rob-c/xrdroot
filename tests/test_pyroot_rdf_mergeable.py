"""``ROOT::Detail::RDF::GetMergeableValue`` and ``MergeValues``, with the numbers and the
refusals of ROOT's own ``dataframe_merge_results.cxx``."""

from __future__ import annotations

import pickle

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
    # C++ catches a std::invalid_argument; ROOT's Python test of the same expects the
    # TypeError cppyy makes of an overloaded template that threw.
    assert isinstance(told.value, TypeError)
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
    assert MergeValues(first, second) is None  # ROOT's overload of references is void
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


def test_a_pickled_value_comes_back_as_the_value_and_is_added_to_where_it_is():
    """ROOT's own Python test: merge two means, pickle, and merge again."""
    one, two = ROOT.RDataFrame(10), ROOT.RDataFrame(20)
    held = [GetMergeableValue(each.Mean("rdfentry_")) for each in (one, two)]
    first, second = (pickle.loads(pickle.dumps(each)) for each in held)
    assert all(bool(each) for each in held)  # pickling moves nothing
    assert MergeValues(first, second) is None
    merged = (4.5 * 10 + 9.5 * 20) / 30.0
    assert first.GetValue() == pytest.approx(merged, rel=1e-15)
    assert second.GetValue() == 9.5
    again, other = pickle.loads(pickle.dumps(first)), pickle.loads(pickle.dumps(second))
    MergeValues(again, other)
    assert again.GetValue() == pytest.approx((merged * 30 + 9.5 * 20) / 50.0, rel=1e-15)


def test_pickled_histograms_cut_flows_and_variations_are_merged_as_values():
    frame = ROOT.RDataFrame(100)
    booked = frame.Histo1D("rdfentry_")
    first, second = (pickle.loads(pickle.dumps(GetMergeableValue(booked))) for _ in range(2))
    MergeValues(first, second)
    assert (first.GetValue().GetEntries(), first.GetValue().GetMean()) == (200, 49.5)
    cuts = [_frame(100, scale).Filter("x>25.", "Cut1").Report() for scale in (1, 2)]
    passed, other = (pickle.loads(pickle.dumps(GetMergeableValue(each))) for each in cuts)
    MergeValues(passed, other)
    assert passed.GetValue().AsString() == (
        "Cut1                : pass=161        all=200        -- eff=80.50 % "
        "cumulative eff=80.50 %\n"
    )
    varied = ROOT.RDataFrame(10).Define("x", "1").Vary("x", "ROOT::RVecI{-1, 2}", ["down", "up"])
    maps = ROOT.RDF.Experimental.VariationsFor(varied.Histo1D("x"))
    one, two = (pickle.loads(pickle.dumps(GetMergeableValue(maps))) for _ in range(2))
    MergeValues(one, two)
    assert [str(key) for key in one.GetKeys()] == ["nominal", "x:down", "x:up"]
    found = [one.GetVariation(key) for key in one.GetKeys()]
    assert [(each.GetEntries(), each.GetMean()) for each in found] == [(20, 1), (20, -1), (20, 2)]


def test_what_detail_rdf_does_not_have_is_said_so():
    with pytest.raises(AttributeError) as told:
        getattr(ROOT.Detail.RDF, "Nothing")  # noqa: B009 - the lookup is what is tested
    assert str(told.value) == "ROOT has Detail.RDF.Nothing; xrdroot.pyroot does not yet"
