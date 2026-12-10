"""One graph run again over other entries: ROOT's ``ChangeEmptyEntryRange``,
``ChangeBeginAndEndEntries``, ``ChangeSpec``, ``CloneResultAndAction`` and ``TriggerRun``,
as the engine has them - with the numbers of ROOT's ``dataframe_cloning.cxx``."""

from __future__ import annotations

from typing import Any

import numpy as np

import xrdroot
from xrdroot.cppstd.containers import std
from xrdroot.rdf import RDataFrame, variations_for
from xrdroot.rdf.distributed import (
    Window,
    mergeable,
    point_at,
    point_empty_at,
    rebook,
    run,
    source_of,
)
from xrdroot.rdf.sources import Empty, SampleInfo


def _tree(path: Any, first: int, count: int = 10) -> str:
    with xrdroot.create(str(path)) as out:
        out.tree("t", {"x": int}).extend({"x": np.arange(first, first + count)})
    return str(path)


def test_a_frame_of_no_data_makes_other_entries_for_what_is_booked_again() -> None:
    """ROOT's ``ChangeEmptyEntryRange`` case: three ranges, three loops, each result its own."""
    frame = RDataFrame(10)
    numbered = frame.Define("x", "rdfentry_")
    point_empty_at(frame, 0, 4)
    first = numbered.Take("x")
    assert list(first.GetValue()) == [0, 1, 2, 3]
    point_empty_at(frame, 4, 8)
    second = rebook(first)
    assert list(second.GetValue()) == [4, 5, 6, 7]
    point_empty_at(frame, 8, 10)
    third = rebook(second)
    assert list(third.GetValue()) == [8, 9]
    assert (list(first.GetValue()), frame.GetNRuns()) == ([0, 1, 2, 3], 3)


def test_a_frame_of_no_data_makes_as_many_entries_as_its_new_range_takes() -> None:
    frame = RDataFrame(10)
    point_empty_at(frame, 20, 23)
    assert list(frame.Define("x", "rdfentry_").Take("x").GetValue()) == [20, 21, 22]
    window = source_of(frame)
    assert isinstance(window, Window) and isinstance(window.inner, Empty)
    assert (len(window.inner), window.start, window.stop) == (23, 20, 23)


def test_a_frame_of_data_is_left_as_it_is_by_a_range_for_no_data(tmp_path: Any) -> None:
    with RDataFrame("t", _tree(tmp_path / "a.root", 0)) as frame:
        before = source_of(frame)
        point_empty_at(frame, 2, 4)
        assert source_of(frame) is before
        assert frame.Count().GetValue() == 10
        point_at(frame, 2, 4)
        point_empty_at(frame, 0, 1)  # nor one that is already shown a range of
        assert list(frame.Take("x").GetValue()) == [2, 3]


def test_a_frame_is_pointed_at_a_range_of_its_data_and_then_at_other_data(tmp_path: Any) -> None:
    """``ChangeBeginAndEndEntries``, then ``ChangeSpec``: the graph stays, the data changes."""
    one, two = _tree(tmp_path / "a.root", 0), _tree(tmp_path / "b.root", 100)
    with RDataFrame("t", one) as frame, RDataFrame("t", two) as other:
        doubled = frame.Define("y", "x * 2")
        point_at(frame, 0, 3)
        first = doubled.Take("y")
        assert list(first.GetValue()) == [0, 2, 4]
        point_at(frame, 3, 7)
        second = rebook(first)
        assert list(second.GetValue()) == [6, 8, 10, 12]
        point_at(frame, 8, 10, source_of(other))
        assert list(rebook(second).GetValue()) == [216, 218]
        assert (list(first.GetValue()), frame.GetNRuns()) == ([0, 2, 4], 3)


def test_closing_a_frame_pointed_at_a_range_closes_the_files_the_frame_opened(
    tmp_path: Any,
) -> None:
    frame = RDataFrame("t", _tree(tmp_path / "a.root", 0))
    opened = source_of(frame)
    point_at(frame, 2, 4)
    assert source_of(frame).owned and frame.Count().GetValue() == 2
    frame.close()
    assert opened.table._links[0].file is None or opened.table._links[0].file.closed


def test_a_loop_run_by_hand_leaves_each_result_its_value_and_its_partial() -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    mean, total = frame.Mean("x"), frame.Sum("x")
    run(frame)
    assert (mean.IsReady(), total.IsReady(), frame.GetNRuns()) == (True, True, 1)
    assert (mean.GetValue(), total.GetValue()) == (4.5, 45.0)
    merged = mergeable(mean)
    merged.Merge(mergeable(mean))
    assert (merged.GetValue(), frame.GetNRuns()) == (4.5, 1)
    run(frame)  # ROOT's loop runs, and is counted, with nothing booked too
    assert frame.GetNRuns() == 2


def test_the_results_of_every_variation_are_booked_again_under_their_keys() -> None:
    frame = RDataFrame(10).Define("x", "1.0")
    varied = frame.Vary("x", lambda: np.array([-1.0, 2.0]), ["down", "up"])
    sums = variations_for(varied.Sum("x"))
    run(frame)
    again = rebook(sums)
    assert again.keys() == sums.keys() == ["nominal", "x:down", "x:up"]
    assert all(not each.IsReady() for each in again.results.values())
    assert [again[key] for key in again.keys()] == [10.0, -10.0, 20.0]
    assert [sums[key] for key in sums.keys()] == [10.0, -10.0, 20.0]
    assert frame.GetNRuns() == 2


def test_a_sample_is_asked_for_part_of_its_name_by_whatever_spells_a_string() -> None:
    """A translated C++ program asks with a ``std::string``, which is not Python's ``str``."""
    sample = SampleInfo("data.1.root/events", (0, 10))
    assert sample.Contains("data.1") and sample.Contains(std.string("1.root"))
    assert not sample.Contains(std.string("data.2"))
