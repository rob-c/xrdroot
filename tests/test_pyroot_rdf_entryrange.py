"""ROOT's diagnostics of a frame's entry range, as ROOT makes them of a range past the data.

``RDatasetSpec.WithGlobalRange`` asks for a range of entries, and ROOT's
``dataframe_datasetspec.cxx`` checks what a range that ends after the last entry, or begins
at or after it, says: the warning of ``RLoopManager::Run``, the two errors of
``TTreeReader``, and the ``std::logic_error`` of ``TTreeProcessorMT``. Every wording below
is that test's own, which is ROOT 6.40.04's.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.rdf.entryrange import (
    BEYOND_THE_END,
    NO_SUCH_ENTRY,
    PROCESSOR_RANGE,
    READER_FAILED,
    READER_STATUS,
    STOPPED_EARLY,
)
from xrdroot.rdf.distributed import point_at

RDatasetSpec = ROOT.RDF.Experimental.RDatasetSpec


@pytest.fixture
def files(tmp_path: Any, monkeypatch: Any) -> Any:
    """One file of nine entries, in a tree ``t``, whose column ``x`` counts them."""
    monkeypatch.chdir(tmp_path)
    with xrdroot.create("range.root") as out:
        out["t"] = {"x": np.arange(9, dtype=np.uint64)}
    return tmp_path


def _framed(files: Any, begin: int, end: int | None = None) -> Any:
    spec = RDatasetSpec().AddSample(("", "t", "range.root"))
    given = (begin,) if end is None else (begin, end)
    return ROOT.RDataFrame(spec.WithGlobalRange(RDatasetSpec.REntryRange(*given)))


def _error_lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith(("Error in <", "Warning in <"))]


def test_a_range_that_ends_past_the_data_warns_as_the_loop_warns(files: Any, capsys: Any) -> None:
    """``ROOT_EXPECT_WARNING(*takeRes, "RDataFrame::Run", …)``: 8 of the 9 entries, asked for
    by a range that ends at 100."""
    frame = _framed(files, 1, 100)
    assert list(frame.Take("x").GetValue()) == list(np.arange(1, 9))
    frame.close()
    expected = STOPPED_EARLY.format(8, 1, 100, 9)
    assert _error_lines(capsys.readouterr().err) == [f"Warning in <RDataFrame::Run>: {expected}"]


def test_the_warning_of_a_range_past_the_data_is_made_once_a_frame(files: Any, capsys: Any) -> None:
    frame = _framed(files, 1, 100)
    frame.Take("x").GetValue()
    frame.Take("x").GetValue()
    frame.close()
    assert len(_error_lines(capsys.readouterr().err)) == 1


def test_a_range_that_begins_at_the_last_entry_is_refused_by_the_reader(
    files: Any, capsys: Any
) -> None:
    """``REntryRange(85, 86)`` of an 85-entry dataset: ``SetEntryBase`` says so, and the
    loop's reader answers ROOT's status 3."""
    frame = _framed(files, 9, 10)
    with pytest.raises(RuntimeError) as told:
        frame.Take("x").GetValue()
    frame.close()
    assert str(told.value) == READER_STATUS
    assert _error_lines(capsys.readouterr().err) == [
        f"Error in <TTreeReader::SetEntryBase()>: {BEYOND_THE_END.format(9, 9)}"
    ]


def test_a_range_past_the_last_entry_is_refused_by_the_reader_and_its_chain(
    files: Any, capsys: Any
) -> None:
    """``REntryRange(86, 100)``: the chain element is out of reach as well, and the loop
    could not start its reader."""
    frame = _framed(files, 10, 100)
    with pytest.raises(RuntimeError) as told:
        frame.Take("x").GetValue()
    frame.close()
    assert str(told.value) == READER_FAILED
    assert _error_lines(capsys.readouterr().err) == [
        f"Error in <TTreeReader::SetEntryBase()>: {BEYOND_THE_END.format(10, 9)}",
        f"Error in <TTreeReader::SetEntriesRange()>: {NO_SUCH_ENTRY.format(10)}",
    ]


def test_a_range_past_the_data_in_a_multi_threaded_run_is_refused_by_the_processor(
    files: Any,
) -> None:
    """``MT/RDatasetSpecTest.Ranges/0``: the loops' tasks are cut by ``TTreeProcessorMT``,
    which refuses the range before any reader walks it."""
    ROOT.EnableImplicitMT(2)
    try:
        frame = _framed(files, 9, 10)
        with pytest.raises(RuntimeError) as told:
            frame.Take("x").GetValue()
        frame.close()
    finally:
        ROOT.DisableImplicitMT()
    assert str(told.value) == PROCESSOR_RANGE.format(9, 9)


def test_a_range_shown_again_is_judged_by_the_range_it_now_shows(files: Any, capsys: Any) -> None:
    """A distributed task points the frame at its own range of the data, which says nothing
    of the range the specification asked for."""
    frame = _framed(files, 1, 100)
    frame.Take("x").GetValue()
    assert len(_error_lines(capsys.readouterr().err)) == 1
    point_at(frame._inner, 2, 5)  # what a task of a distributed frame does
    assert list(frame.Take("x").GetValue()) == [2, 3, 4]
    assert _error_lines(capsys.readouterr().err) == []


@pytest.mark.parametrize(("begin", "end"), [(2, 2), (9, 9), (100, 100), (0, None), (4, 7)])
def test_a_range_within_the_data_or_of_no_entries_says_nothing(
    files: Any, capsys: Any, begin: int, end: int | None
) -> None:
    """ROOT makes no check at all of a range that holds no entries, past the data or not:
    ``REntryRange(100, 100)`` reads nothing and says nothing."""
    frame = _framed(files, begin, end)
    assert list(frame.Take("x").GetValue()) == list(np.arange(9, dtype=np.uint64))[
        begin : begin if end is None else end
    ]
    frame.close()
    assert _error_lines(capsys.readouterr().err) == []
