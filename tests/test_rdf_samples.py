"""The named sample a file of the data is part of, as a ``DefinePerSample`` function is told it.

Data made from a specification of samples says which sample each of its files belongs to;
the loop hands a batch's sample its name, its number and its metadata with the file's own
name and entries. The engine only passes the sample on: what it is, the layer above says.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot
from xrdroot.rdf import RDataFrame
from xrdroot.rdf.distributed import Window, source_of
from xrdroot.rdf.sources import NO_SAMPLE, SampleInfo


class _Metadata:
    def __init__(self, **values: Any) -> None:
        self.values = values

    def GetI(self, key: str) -> Any:
        return self.values[key]

    GetD = GetS = GetI


class _Sample:
    """What a layer above gives for a sample: its name, its number and its metadata."""

    def __init__(self, name: str, number: int, **values: Any) -> None:
        self.name, self.number, self.metadata = name, number, _Metadata(**values)

    def GetSampleName(self) -> str:
        return self.name

    def GetSampleId(self) -> int:
        return self.number

    def GetMetaData(self) -> _Metadata:
        return self.metadata


def _chain(tmp_path: Any) -> list[str]:
    paths = []
    for number, values in enumerate(([0, 1], [2, 3, 4], [5, 6, 7, 8])):
        paths.append(str(tmp_path / f"part{number}.root"))
        with xrdroot.create(paths[-1]) as out:
            out["t"] = {"x": np.asarray(values, dtype=np.int32)}
    return paths


def test_sample_information_gives_its_samples_name_number_and_metadata() -> None:
    told = SampleInfo("a.root/t", (4, 9), _Sample("signal", 2, n=3, lumi=1.5, tag="sim"))
    assert (told.GetSampleName(), told.GetSampleId()) == ("signal", 2)
    assert (told.GetI("n"), told.GetD("lumi"), told.GetS("tag")) == (3, 1.5, "sim")
    assert (told.NEntries(), told.Empty(), SampleInfo("", (0, 0)).Empty()) == (5, False, True)


def test_sample_information_of_no_sample_refuses_in_roots_words() -> None:
    """ROOT's ``RSampleInfo::ThrowIfNoSample``, a ``std::logic_error``, for every getter."""
    alone = SampleInfo("a.root/t", (0, 5))
    asked = [alone.GetSampleName, alone.GetSampleId, lambda: alone.GetI("n"),
             lambda: alone.GetD("lumi"), lambda: alone.GetS("tag")]  # fmt: skip
    for ask in asked:
        with pytest.raises(RuntimeError) as told:
            ask()
        assert str(told.value) == NO_SAMPLE
    assert NO_SAMPLE == "RSampleInfo: sample data was requested but no samples are available."


def test_sample_information_is_the_same_when_it_is_of_the_same_file_and_tree() -> None:
    """ROOT's ``operator==`` compares the identifiers alone, not the entries or the sample."""
    first, again = SampleInfo("a.root/t", (0, 5)), SampleInfo("a.root/t", (5, 9), _Sample("s", 1))
    assert first == again and first != SampleInfo("b.root/t", (0, 5)) and first != "a.root/t"
    assert len({first, again, SampleInfo("b.root/t", (0, 5))}) == 2


def test_a_loop_tells_each_batch_the_sample_its_file_is_part_of(tmp_path: Any) -> None:
    paths = _chain(tmp_path)
    with RDataFrame("t", paths) as frame:
        signal, data = _Sample("signal", 0, lumi=1.5), _Sample("data", 1, lumi=0.5)
        source_of(frame).samples = [signal, signal, data]
        named = frame.DefinePerSample("name", lambda sample: sample.GetSampleName())
        scaled = frame.DefinePerSample("lumi", lambda sample: sample.GetD("lumi"))
        numbered = frame.DefinePerSample("number", lambda sample: sample.GetSampleId())
        names, lumis = named.Take("name"), scaled.Take("lumi")
        assert numbered.Take("number").GetValue().tolist() == [0] * 5 + [1] * 4
        assert names.GetValue().tolist() == ["signal"] * 5 + ["data"] * 4
        assert lumis.GetValue().tolist() == [1.5] * 5 + [0.5] * 4


def test_a_file_past_the_samples_given_is_of_none(tmp_path: Any) -> None:
    paths = _chain(tmp_path)
    with RDataFrame("t", paths) as frame:
        source = source_of(frame)
        source.samples = [_Sample("signal", 0)]
        first = source.told(0, 0, 2)
        assert first.GetSampleName() == "signal" and first.AsString() != ""
        assert source.told(1, 2, 5).sample is None
        # the entries a task reads of a file are counted within the file, as ROOT counts them
        assert source.told(2, 5, 9).EntryRange() == (0, 4) == source.sample(2).EntryRange()
        assert source.told(2, 6, 8).EntryRange() == (1, 3)


def test_a_window_on_the_data_shows_the_samples_the_data_has(tmp_path: Any) -> None:
    paths = _chain(tmp_path)
    with RDataFrame("t", paths) as whole, RDataFrame("t", paths[:1]) as other:
        inner, signal = source_of(whole), _Sample("signal", 0)
        inner.samples = [signal] * 3
        window = Window(inner, 1, 6)
        last = window.told(2, 5, 6)
        assert list(window.samples) == [signal] * 3 and last.GetSampleName() == "signal"
        # ROOT's reader is given the window, and says that range of every file it gets to
        assert last.EntryRange() == (1, 6) == window.told(0, 1, 2).EntryRange()
        assert window.sample(2).EntryRange() == (0, 4)  # the file itself is as it was
        window.change(source_of(other), 0, 2)  # other data, which was given no samples
        assert list(window.samples) == [] and window.told(0, 0, 2).sample is None


def test_a_batch_of_no_entries_asks_nothing_of_a_per_sample_function(tmp_path: Any) -> None:
    """ROOT calls the function when its loop gets to a file; a loop over nothing gets to
    none, so a function that reads its sample's metadata is not called without one."""
    asked: list[Any] = []

    def lumi(sample: Any) -> float:
        asked.append(sample)
        return float(sample.GetD("lumi"))

    paths = _chain(tmp_path)
    with RDataFrame("t", paths) as frame:
        inner = source_of(frame)
        inner.samples = [_Sample("signal", 0, lumi=1.5)] * 3
        with RDataFrame(Window(inner, 2, 2)) as nothing:
            taken = nothing.DefinePerSample("lumi", lumi).Take("lumi").GetValue()
        assert len(taken) == 0 and asked == []
        with RDataFrame(Window(inner, 1, 3)) as some:
            assert some.DefinePerSample("lumi", lumi).Take("lumi").GetValue().tolist() == [1.5] * 2
        assert [each.AsString() for each in asked] == [f"{paths[0]}/t", f"{paths[1]}/t"]
