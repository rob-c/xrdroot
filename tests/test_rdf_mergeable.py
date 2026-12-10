"""A result's partial, asked for outside any distributed task: ROOT's ``GetMergeableValue``."""

from __future__ import annotations

from typing import Any

from xrdroot.ndhist import DenseHistogram, booked_axis
from xrdroot.rdf import RDataFrame
from xrdroot.rdf.distributed import mergeable


def _frame(entries: int = 10) -> RDataFrame:
    return RDataFrame(entries).Define("x", "rdfentry_ * 1.0")


def test_asking_runs_the_loop_once_for_everything_booked_and_gives_each_its_value() -> None:
    frame = _frame()
    mean, total = frame.Mean("x"), frame.Sum("x")
    partial = mergeable(mean)
    assert frame.GetNRuns() == 1
    assert (mean.IsReady(), total.IsReady()) == (True, True)
    assert (mean.GetValue(), total.GetValue(), partial.GetValue()) == (4.5, 45.0, 4.5)
    assert frame.GetNRuns() == 1
    assert mergeable(total).GetValue() == 45.0 and frame.GetNRuns() == 1


def test_the_partial_handed_out_is_a_copy_so_adding_to_it_changes_nothing_else() -> None:
    frame = _frame()
    count = frame.Count()
    first, second = mergeable(count), mergeable(count)
    first.Merge(second)
    assert (first.GetValue(), second.GetValue(), count.GetValue()) == (20, 10, 10)
    assert mergeable(count).GetValue() == 10


def test_a_result_that_has_its_value_already_is_made_again_for_its_partial() -> None:
    """The accumulator a finished value came from is gone, so a loop of the result's own
    makes it again - a mean's sum and count, which add up exactly with another frame's."""
    one, two = _frame(10), _frame(20)
    first, second = one.Mean("x"), two.Mean("x")
    assert first.GetValue() == 4.5
    merged = mergeable(first)
    merged.Merge(mergeable(second))
    assert merged.GetValue() == (4.5 * 10 + 9.5 * 20) / 30.0
    assert one.GetNRuns() == 1  # the loop for the partial is not one a program asked for


def test_a_histogram_of_many_axes_is_added_entry_by_entry() -> None:
    axes = [booked_axis(at, 4, 0.0, 10.0) for at in range(2)]
    model = DenseHistogram.booked("TArrayD", {"fName": "h", "fTitle": "h"}, axes)
    booked = [_frame().HistoND(model, ["x", "x"]) for _ in range(2)]
    merged = mergeable(booked[0])
    merged.Merge(mergeable(booked[1]))
    assert (merged.GetValue().entries, booked[0].GetValue().entries) == (20.0, 10.0)


def test_a_snapshots_partial_is_the_file_it_wrote(tmp_path: Any) -> None:
    written = _frame().Snapshot("t", str(tmp_path / "out.root"), ["x"], lazy=True)
    assert mergeable(written).GetValue() == ("t", str(tmp_path / "out.root"))
    assert written.GetValue().Count().GetValue() == 10
