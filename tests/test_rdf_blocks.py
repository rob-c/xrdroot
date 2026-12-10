"""A ``DefinePerSample`` function is run as ROOT runs it: when a loop gets to a file.

What each case is told is what ROOT 6.40.04 tells the same function of the same data: a
file's entries counted from the file's own first, the two numbers of the range a frame was
given where it was given one, and ``Empty source, range: {0, 5}`` of a frame of no data.
ROOT runs the function whether a result reads its column or not - its own
``dataframe_definepersample.cxx`` counts the calls - and once for a file, however the
entries are batched.
"""

from __future__ import annotations

import os
import pickle
from typing import Any

import numpy as np

import xrdroot
from xrdroot.rdf import DisableImplicitMT, EnableImplicitMT, RDataFrame, loop
from xrdroot.rdf.distributed import point_at, point_empty_at, source_of
from xrdroot.rdf.sources import Empty
from xrdroot.rdf.tabular import Columns


def _chain(tmp_path: Any) -> list[str]:
    """Three files of two, three and four entries."""
    paths = []
    for number, values in enumerate(([0, 1], [10, 11, 12], [20, 21, 22, 23])):
        paths.append(str(tmp_path / f"r{number}.root"))
        with xrdroot.create(paths[-1]) as out:
            out["t"] = {"x": np.asarray(values, dtype=np.int32)}
    return paths


class Told:
    """A per-sample function that keeps what it was told, each time it was."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, tuple[int, int]]] = []

    def __call__(self, sample: Any) -> int:
        file = os.path.basename(os.path.dirname(sample.AsString()))
        self.seen.append((file, sample.EntryRange()))
        return len(self.seen)

    def ranges(self) -> list[tuple[int, int]]:
        return [entries for _, entries in self.seen]


def first_entry(sample: Any) -> int:
    """A function of this module's, which a worker process can be sent."""
    return int(sample.EntryRange()[0])


def test_a_file_is_told_once_however_many_batches_it_is_read_in(tmp_path: Any) -> None:
    told = Told()
    with RDataFrame("t", _chain(tmp_path), step=1) as frame:
        block = frame.DefinePerSample("block", told).Take("block")
        assert block.GetValue().tolist() == [1, 1, 2, 2, 2, 3, 3, 3, 3]
    # ROOT: r0.root/t range 0 2, r1.root/t range 0 3, r2.root/t range 0 4
    assert told.seen == [("r0.root", (0, 2)), ("r1.root", (0, 3)), ("r2.root", (0, 4))]


def test_a_function_is_run_in_every_loop_whether_a_result_reads_its_column_or_not() -> None:
    """ROOT's ``TwoExecutions``: a ``Count`` of the frame sets the function's flag, twice."""
    told = Told()
    frame = RDataFrame(1).DefinePerSample("x", told)
    assert frame.Count().GetValue() == 1 and len(told.seen) == 1
    assert frame.Count().GetValue() == 1 and len(told.seen) == 2


def test_a_column_is_run_for_as_long_as_a_frame_or_a_result_has_it(tmp_path: Any) -> None:
    told = Told()
    with RDataFrame("t", _chain(tmp_path)) as frame:
        # the frame the column was defined on is gone when the loop runs: the result has it
        assert frame.DefinePerSample("s", told).Count().GetValue() == 9 and len(told.seen) == 3
        assert frame.Count().GetValue() == 9 and len(told.seen) == 3  # and now nothing has
        assert frame._graph.per_sample == []


def test_a_frame_given_a_range_tells_every_file_that_range(tmp_path: Any) -> None:
    """ROOT gives its reader the range, and the reader's range is what a sample is told:
    ``range 1 7`` of each of the three files, with ``ChangeBeginAndEndEntries(df, 1, 7)``."""
    told = Told()
    with RDataFrame("t", _chain(tmp_path)) as frame:
        point_at(frame, 1, 7)
        assert frame.DefinePerSample("s", told).Count().GetValue() == 6
    assert told.seen == [("r0.root", (1, 7)), ("r1.root", (1, 7)), ("r2.root", (1, 7))]


def test_a_range_node_leaves_what_each_file_is_told_as_it_was(tmp_path: Any) -> None:
    told = Told()
    with RDataFrame("t", _chain(tmp_path)) as frame:
        assert frame.Range(1, 7).DefinePerSample("s", told).Count().GetValue() == 6
    assert told.ranges() == [(0, 2), (0, 3), (0, 4)]


def test_a_frame_of_no_data_is_named_by_the_entries_it_makes() -> None:
    names: list[tuple[str, bool]] = []

    def named(sample: Any) -> int:
        names.append((sample.AsString(), sample.Empty()))
        return 0

    frame = RDataFrame(5)
    assert frame.DefinePerSample("s", named).Count().GetValue() == 5
    point_empty_at(frame, 2, 6)
    assert frame.DefinePerSample("again", named).Count().GetValue() == 4
    assert names == [
        ("Empty source, range: {0, 5}", False),
        ("Empty source, range: {2, 6}", False),
    ]
    assert Empty(5).sample(0).EntryRange() == (0, 5)
    assert RDataFrame(0).DefinePerSample("s", named).Count().GetValue() == 0 and len(names) == 2


def test_columns_in_memory_are_of_no_sample_as_a_data_source_is_to_root() -> None:
    """ROOT tells a function of an ``RDataSource``'s entries - a CSV file's, ``Cache``'s -
    an empty ``RSampleInfo``: no name, and the range ``0 0``."""
    told: list[Any] = []

    def kept(sample: Any) -> int:
        told.append((sample.AsString(), sample.EntryRange(), sample.Empty()))
        return 7

    source = Columns({"x": np.arange(4.0)}, {"x": "double"}, "columns in a test")
    assert RDataFrame(source).DefinePerSample("s", kept).Sum("s").GetValue() == 28
    assert told == [("", (0, 0), True)]


def test_with_threads_a_frame_of_no_data_is_two_tasks_a_slot_each_told_its_own() -> None:
    """ROOT's ``NoJitting`` counts ``min(entries, 2 * slots)`` calls, and with two threads
    tells a frame of five entries ``{0, 2}``, ``{2, 3}``, ``{3, 4}`` and ``{4, 5}``."""
    told = Told()
    try:
        EnableImplicitMT(2)
        frame = RDataFrame(5).DefinePerSample("s", told)
        assert frame.Take("s").GetValue().tolist() == [1, 1, 2, 3, 4]
        assert told.ranges() == [(0, 2), (2, 3), (3, 4), (4, 5)]
        none = RDataFrame(0).DefinePerSample("s", told)
        assert none.Count().GetValue() == 0 and len(told.seen) == 4
        moved = RDataFrame(3)
        point_empty_at(moved, 0, 9)  # a window on the entries is cut as they are
        assert moved.DefinePerSample("s", first_entry).Take("s").GetValue().tolist() == [
            0, 0, 0, 3, 3, 5, 5, 7, 7,
        ]  # fmt: skip
    finally:
        DisableImplicitMT()
    assert Empty(100).spans(0, 100, 10, 2) == [(0, 25), (25, 50), (50, 75), (75, 100)]
    assert Empty(3).spans(0, 3, 10, 18) == [(0, 1), (1, 2), (2, 3)]
    assert Empty(20).spans(17, 20, 10, 2) == [(17, 20)]  # never past the end
    assert Empty(25).spans(0, 25, 10, 1) == [(0, 10), (10, 20), (20, 25)]


def test_a_few_entries_are_read_here_and_many_are_sent_cut_as_roots_tasks_are() -> None:
    try:
        EnableImplicitMT(2)
        few, many = RDataFrame(5), RDataFrame(10, step=2)
        sent = many.DefinePerSample("first", first_entry).Take("first")
        plans = [
            loop.Plan(source_of(each), [], [], each._graph.step, 2) for each in (few, many)
        ]
        for plan in plans:
            plan.implicit = True
        assert [plan.several() for plan in plans] == [False, True]
        assert plans[1].tasks() == [(0, 3, 0), (3, 6, 0), (6, 8, 0), (8, 10, 0)]
        assert sent.GetValue().tolist() == [0, 0, 0, 3, 3, 3, 6, 6, 8, 8]
    finally:
        DisableImplicitMT()


def test_a_plan_sent_to_a_worker_takes_its_per_sample_columns_with_it() -> None:
    frame = RDataFrame(4).DefinePerSample("first", first_entry)
    total = frame.Sum("first")
    plan = loop.Plan(source_of(frame), [total._action], [], 2, 2, frame._graph.sampled())
    plan.implicit = True
    arrived = pickle.loads(pickle.dumps(plan))
    assert (arrived.implicit, arrived.workers, len(arrived.sampled)) == (True, 1, 1)
    assert arrived.sampled[0] is arrived.actions[0].inputs[0]  # the one column, not a copy
    parts, _ = loop.run_task(arrived, (2, 4, 0))
    assert arrived.actions[0].finish(parts[0], {}) == 4  # entries 2 and 3, each told (2, 4)


class Heard:
    """A ``Book`` helper that counts no entries and keeps what its sample callback is told."""

    def __init__(self) -> None:
        self.told: list[Any] = []

    def GetResultPtr(self) -> list[Any]:
        return self.told

    def Initialize(self) -> None:
        return None

    def Exec(self, slot: int) -> None:
        return None

    def Finalize(self) -> None:
        return None

    def GetSampleCallback(self) -> Any:
        return lambda slot, sample: self.told.append((slot, sample))


def test_a_booked_helpers_callback_is_given_the_frames_own_sample_or_a_view_of_it(
    tmp_path: Any,
) -> None:
    """ROOT's ``AddSampleCallback``: asked for once when the helper is booked, and called
    at each file. A layer with a view of its own to give - C++'s - says how it is made."""
    with RDataFrame("t", _chain(tmp_path), step=1) as frame:
        plain = frame.Book(Heard(), []).GetValue()
        viewed = frame.Book(Heard(), [], lambda sample: sample.NEntries()).GetValue()
    assert [(slot, sample.EntryRange()) for slot, sample in plain] == [
        (0, (0, 2)), (0, (0, 3)), (0, (0, 4)),
    ]  # fmt: skip
    assert viewed == [(0, 2), (0, 3), (0, 4)]
