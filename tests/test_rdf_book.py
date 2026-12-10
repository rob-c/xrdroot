"""``RDataFrame::Book``: a custom action written as ROOT's ``Detail::RDF::RActionImpl``.

ROOT's own tests write a helper class deriving from ``RActionImpl<Helper>`` and book it;
the framework calls the helper's ``Initialize``, then ``Exec`` once per entry - with the
slot first, then the booked columns - then ``Finalize``, and the result is what the
helper's ``GetResultPtr`` points at.
"""

from __future__ import annotations

import copy

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.objects import Pair
from xrdroot.pyroot.rdf.entrywise import _Told, per_entry


class Counter(ROOT.Detail.RDF.RActionImpl["Counter"]):
    """``CounterHelper`` of ``CounterHelper.h``: counts the entries it is told about."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[int] = []
        self.finalized = 0
        self.result = 0

    def GetResultPtr(self) -> int:
        """What ``Finalize`` left: a ``shared_ptr<int>`` reads as the number it points at."""
        return self.result

    def Initialize(self) -> None:
        self.calls.clear()

    def Exec(self, slot: int) -> None:
        self.calls.append(int(slot))
        self.result += 1

    def Finalize(self) -> None:
        self.finalized += 1

    def GetActionName(self) -> str:
        return "Counter"


class ColumnSum(ROOT.Detail.RDF.RActionImpl["ColumnSum"]):
    """A helper whose ``Exec`` takes the slot and one booked column."""

    def __init__(self) -> None:
        self.total = 0.0
        self.slots: set[int] = set()

    def GetResultPtr(self) -> float:
        return self.total

    def Initialize(self) -> None:
        self.total = 0.0

    def Exec(self, slot: int, value: float) -> None:
        self.slots.add(int(slot))
        self.total += float(value)

    def Finalize(self) -> None:
        return None


def test_ra_action_impl_is_one_base_for_every_spelling_of_the_helper() -> None:
    assert ROOT.Detail.RDF.RActionImpl["Counter"] is ROOT.Detail.RDF.RActionImpl
    assert issubclass(Counter, ROOT.Detail.RDF.RActionImpl)
    def looked_up() -> object:
        return ROOT.Detail.RDF.Nowhere  # type: ignore[attr-defined]

    with pytest.raises(AttributeError, match=r"ROOT has Detail\.RDF\.Nowhere"):
        looked_up()


def test_a_booked_helper_is_told_each_entry_between_initialize_and_finalize() -> None:
    frame = ROOT.RDataFrame(5)
    helper = Counter()
    booked = frame.Book(helper, {})
    assert booked.GetValue() == 5
    assert helper.calls == [0] * 5
    assert helper.finalized == 1


def test_a_booked_column_reaches_the_helpers_exec() -> None:
    frame = ROOT.RDataFrame(4).Define("x", "rdfentry_ + 0.5")
    helper = ColumnSum()
    booked = frame.Book(helper, {"x"})
    assert booked.GetValue() == pytest.approx(0.5 + 1.5 + 2.5 + 3.5)
    assert helper.slots == {0}


def test_a_frame_booked_twice_with_helpers_runs_one_loop_for_both() -> None:
    frame = ROOT.RDataFrame(3).Define("x", "1.0")
    first, second = ColumnSum(), ColumnSum()
    one = frame.Book(first, {"x"})
    two = frame.Book(second, {"x"})
    assert one.GetValue() == 3.0 and two.GetValue() == 3.0


def test_an_object_without_exec_is_filled_a_batch_at_a_time() -> None:
    """RooFit's helpers take a whole column at once, and are filled that way."""

    class Filler:
        def __init__(self) -> None:
            self.rows = 0
            self.names: set[str] = set()

        def fill_columns(self, columns: dict[str, object]) -> None:
            self.names |= set(columns)
            self.rows += len(next(iter(columns.values())))

        def result(self) -> int:
            return self.rows

    frame = ROOT.RDataFrame(7).Define("x", "rdfentry_ * 1.0")
    filled = Filler()
    booked = frame.Book(filled, {"x"})
    assert booked.GetValue() == 7
    assert filled.names == {"x"}


def test_a_frames_book_fills_a_roofit_dataset_helper() -> None:
    """ROOT's own ``RooDataSetHelper``/``RooDataHistHelper`` are ``Book``'s sinks.

    The columns are matched to the helper's variables by position, and the booked value is
    the data object the loop filled.
    """
    x = ROOT.RooRealVar("x", "x", 0, 10)
    y = ROOT.RooRealVar("y", "y", 0, 10)
    frame = ROOT.RDataFrame(4).Define("x", "rdfentry_ * 1.0").Define("y", "rdfentry_ * 2.0")
    data = frame.Book(ROOT.RooDataSetHelper("d", "d", ROOT.RooArgSet(x, y)), {"x", "y"}).GetValue()
    assert data.numEntries() == 4
    helper = ROOT.RooDataHistHelper("h", "h", ROOT.RooArgSet(x, y))
    helper.Fill(1.0, 2.0)  # a macro may fill one entry itself
    hist = frame.Book(helper, {"x", "y"}).GetValue()
    assert hist.sumEntries() == 5.0  # a binned helper counts its bins, not its events


class Samples(ROOT.Detail.RDF.RActionImpl["Samples"]):
    """``SampleHelper`` of ROOT's ``dataframe_samplecallback.cxx``: it keeps what its sample
    callback is told, and counts nothing in ``Exec``."""

    def __init__(self) -> None:
        self.seen: list[tuple[int, object]] = []

    def GetResultPtr(self) -> list[tuple[int, object]]:
        return self.seen

    def Initialize(self) -> None:
        return None

    def Exec(self, slot: int) -> None:
        return None

    def Finalize(self) -> None:
        return None

    def GetSampleCallback(self) -> object:
        return lambda slot, sample: self.seen.append((int(slot), sample))


def _files(tmp_path: object, entries: tuple[int, ...]) -> list[str]:
    paths = []
    for number, count in enumerate(entries):
        paths.append(f"{tmp_path}/samples{number}.root")
        with xrdroot.create(paths[-1]) as out:
            out["t"] = {"x": np.arange(count, dtype=np.int32)}
    return paths


def test_a_helpers_sample_callback_is_told_each_file_a_loop_gets_to(tmp_path) -> None:
    """ROOT's ``TChainSampleID``: a helper booked on five files of one entry is told five
    samples, each ``<file>/t`` with the range ``(0, 1)`` - a ``std::pair`` to a C++ callback."""
    paths = _files(tmp_path, (1, 1, 2))
    told = ROOT.RDataFrame("t", paths).Book(Samples(), []).GetValue()
    assert [slot for slot, _ in told] == [0, 0, 0]
    assert [sample.AsString() for _, sample in told] == [f"{path}/t" for path in paths]
    assert [sample.EntryRange() for _, sample in told] == [Pair(0, 1), Pair(0, 1), Pair(0, 2)]
    assert [sample.NEntries() for _, sample in told] == [1, 1, 2]
    kept = copy.copy(told[2][1])  # ``fSamples->emplace_back(db)`` copies what it was given
    assert kept == told[2][1] and kept.Contains("samples2") and not kept.Contains("samples0")


def test_a_frame_of_no_data_tells_a_helper_its_entries_or_nothing_without_a_callback() -> None:
    (told,) = ROOT.RDataFrame(7).Book(Samples(), []).GetValue()
    assert (told[1].AsString(), told[1].EntryRange()) == ("Empty source, range: {0, 7}", Pair(0, 7))
    assert ROOT.RDataFrame(0).Book(Samples(), []).GetValue() == []  # a loop over nothing
    assert ROOT.RDataFrame(7).Book(Counter(), []).GetValue() == 7


def test_with_threads_a_helper_is_told_each_task_root_cuts_the_data_into() -> None:
    """ROOT's ``EmptySource`` and ``DataSource``: two tasks a slot of a frame of no data, and
    a range a slot of a data source - which is of no sample, and says so."""
    try:
        ROOT.EnableImplicitMT(2)
        empty = ROOT.RDataFrame(5).Book(Samples(), []).GetValue()
        trivial = ROOT.RDF.MakeTrivialDataFrame(5).Book(Samples(), []).GetValue()
        few = ROOT.RDF.MakeTrivialDataFrame(1).Book(Samples(), []).GetValue()
    finally:
        ROOT.DisableImplicitMT()
    ranges = [sample.EntryRange() for _, sample in empty]
    assert ranges == [Pair(0, 2), Pair(2, 3), Pair(3, 4), Pair(4, 5)]
    assert [(sample.AsString(), sample.EntryRange()) for _, sample in trivial] == [
        ("", Pair(0, 0)),
        ("", Pair(0, 0)),
    ]
    assert len(few) == 1  # fewer entries than slots are the one range that is not empty
    assert len(ROOT.RDF.MakeTrivialDataFrame(5).Book(Samples(), []).GetValue()) == 1


def test_the_trivial_frame_is_a_data_source_of_its_own_as_it_is_roots() -> None:
    frame = ROOT.RDF.MakeTrivialDataFrame(5)
    assert frame.Describe().AsString(True) == "Dataframe from datasource TrivialDS"
    assert (frame.GetColumnType("col0"), frame.Sum("col0").GetValue()) == ("ULong64_t", 10)
    source = frame._inner._graph.source
    assert source.spans(0, 10, 100, 4) == [(0, 2), (2, 4), (4, 6), (6, 10)]  # ROOT: 4 calls
    assert source.spans(0, 3, 100, 4) == [(0, 3)] and source.spans(0, 11, 4, 1) == [
        (0, 4), (4, 8), (8, 11),
    ]  # fmt: skip


def test_only_a_helper_and_its_columns_are_given_the_view_a_cxx_callback_reads() -> None:
    helper = Samples()
    assert per_entry("Book", [helper, []])[2:] == [_Told]
    assert per_entry("Book", [helper]) == [helper]
