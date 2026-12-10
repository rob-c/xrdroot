"""``ROOT::Internal::RDF``'s ``CloneResultAndAction``, ``ChangeEmptyEntryRange``,
``ChangeBeginAndEndEntries``, ``ChangeSpec`` and ``TriggerRun``, with the numbers of ROOT's
own ``dataframe_cloning.cxx``."""

from __future__ import annotations

import os

import pytest

import xrdroot.pyroot as ROOT

RDF = ROOT.Internal.RDF


def _written(path, first: int, count: int) -> str:
    frame = ROOT.RDataFrame(count).Define("x", f"rdfentry_ + {first}")
    frame.Snapshot("events", str(path), ["x"])
    return str(path)


def test_a_result_booked_again_is_computed_by_the_same_loop_as_the_first():
    frame = ROOT.RDataFrame(100)
    count = frame.Count()
    clone = RDF.CloneResultAndAction(count)
    assert (count.GetValue(), clone.GetValue(), frame.GetNRuns()) == (100, 100, 1)


def test_one_booked_again_after_the_loop_ran_has_a_loop_of_its_own():
    """ROOT's ``Histo1DModelTriggerBeforeCloning``."""
    frame = ROOT.RDataFrame(100)
    booked = frame.Define("x", "rdfentry_ * 1.0").Histo1D(("name", "title", 100, 0, 100), "x")
    assert (booked.GetEntries(), booked.GetMean()) == (100, 49.5)
    clone = RDF.CloneResultAndAction(booked)
    assert (clone.GetEntries(), clone.GetMean(), frame.GetNRuns()) == (100, 49.5, 2)
    assert clone.GetValue() is not booked.GetValue()


def test_a_snapshot_booked_again_writes_into_the_file_it_is_given(tmp_path):
    options = ROOT.RDF.RSnapshotOptions()
    options.fLazy = True
    first, second = str(tmp_path / "one.root"), str(tmp_path / "two.root")
    frame = ROOT.RDataFrame(10)
    written = frame.Define("x", "10").Snapshot("events", first, ["x"], options)
    clone = RDF.CloneResultAndAction(written, second)
    assert clone.GetValue().Count().GetValue() == 10
    assert os.path.exists(first) and os.path.exists(second)
    assert frame.GetNRuns() == 1


def test_a_result_map_is_booked_again_variation_by_variation():
    """ROOT's ``VariedHisto``, and its ``VaryWithFilters`` order: run, clone, run."""
    frame = ROOT.RDataFrame(10).Define("x", "1")
    booked = frame.Vary("x", "ROOT::RVecI{-1, 2}", 2).Histo1D("x")
    histos = ROOT.RDF.Experimental.VariationsFor(booked)
    RDF.TriggerRun(frame)
    assert booked.IsReady() and frame.GetNRuns() == 1
    clones = RDF.CloneResultAndAction(histos)
    RDF.TriggerRun(frame)
    assert list(clones.GetKeys()) == list(histos.GetKeys()) == ["nominal", "x:0", "x:1"]
    for key in histos.GetKeys():
        assert clones[key] is not histos[key]
        assert (clones[key].GetMean(), clones[key].GetEntries()) == (
            histos[key].GetMean(), histos[key].GetEntries(),
        )  # fmt: skip
    assert [clones[key].GetMean() for key in clones.GetKeys()] == [1, -1, 2]
    assert frame.GetNRuns() == 2


def test_a_frame_of_no_data_is_given_other_entries_to_make():
    """ROOT's ``ChangeEmptyEntryRange``; what is taken stays the vector ``Take<T>`` gives."""
    frame = ROOT.RDataFrame(10)
    numbered = frame.Define("x", "rdfentry_")
    RDF.ChangeEmptyEntryRange(frame, (0, 4))
    first = numbered.Take["ULong64_t"]("x")
    assert list(first.GetValue()) == [0, 1, 2, 3]
    RDF.ChangeEmptyEntryRange(frame, (4, 8))
    second = RDF.CloneResultAndAction(first)
    assert list(second.GetValue()) == [4, 5, 6, 7]
    assert type(second.GetValue()) is type(first.GetValue()) and second.size() == 4
    RDF.ChangeEmptyEntryRange(frame, [8, 10])
    assert list(RDF.CloneResultAndAction(second).GetValue()) == [8, 9]
    assert frame.GetNRuns() == 3


def test_a_frame_of_a_tree_is_given_other_entries_to_read(tmp_path):
    """ROOT's ``ChangeBeginAndEndEntries``; an end past the data is the data's own."""
    frame = ROOT.RDataFrame("events", _written(tmp_path / "in.root", 0, 10))
    RDF.ChangeBeginAndEndEntries(frame, 0, 3)
    first = frame.Take["ULong64_t"]("x")
    assert list(first.GetValue()) == [0, 1, 2]
    RDF.ChangeBeginAndEndEntries(frame, 3, 7)
    second = RDF.CloneResultAndAction(first)
    assert list(second.GetValue()) == [3, 4, 5, 6]
    RDF.ChangeBeginAndEndEntries(frame, 7, 1000)
    assert list(RDF.CloneResultAndAction(second).GetValue()) == [7, 8, 9]
    assert frame.GetNRuns() == 3
    frame.close()


@pytest.mark.parametrize(
    "bounds", [(0, 30), (30, 60), (60, 90), (0, 20), (20, 50), (50, 90), (70, 900)]
)
def test_a_frame_is_given_another_dataset_spec_to_read(tmp_path, bounds):
    """ROOT's ``ChangeSpec``: whole files, part of one, and ranges across two of them."""
    files = [_written(tmp_path / f"part{at}.root", 30 * at, 30) for at in range(3)]

    def spec(begin: int, end: int):
        made = ROOT.RDF.Experimental.RDatasetSpec()
        made.AddSample(("", "events", files))
        return made.WithGlobalRange((begin, end))

    frame = ROOT.RDataFrame(spec(0, 30))
    first = frame.Take["ULong64_t"]("x")
    assert list(first.GetValue()) == list(range(30))
    RDF.ChangeSpec(frame, spec(*bounds))
    clone = RDF.CloneResultAndAction(first)
    assert list(clone.GetValue()) == list(range(bounds[0], min(bounds[1], 90)))
    assert list(first.GetValue()) == list(range(30))
    frame.close()


def test_a_spec_with_no_range_is_read_whole_and_can_still_be_changed(tmp_path):
    files = [_written(tmp_path / f"part{at}.root", 30 * at, 30) for at in range(2)]
    whole = ROOT.RDF.Experimental.RDatasetSpec()
    whole.AddSample(("", "events", files))
    frame = ROOT.RDataFrame(whole)
    count = frame.Count()
    assert count.GetValue() == 60
    part = ROOT.RDF.Experimental.RDatasetSpec()
    part.AddSample(("", "events", files[1:]))
    RDF.ChangeSpec(frame, part.WithGlobalRange((5, 30)))
    assert RDF.CloneResultAndAction(count).GetValue() == 25
    frame.close()
