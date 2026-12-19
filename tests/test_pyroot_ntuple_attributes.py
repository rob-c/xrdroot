"""RNTuple attributes: values that hold for ranges of entries, written with an RNTuple and
read back by range, and the description a model gives the RNTuple written from it."""

from __future__ import annotations

import pytest

import pyntuple
import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.attributes import RNTupleAttrError, RNTupleAttrRange
from xrdroot.pyroot.ntuple.model import RException

E = ROOT.Experimental


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _write(ranges: list[tuple[int, int]], path: str = "a.root") -> None:
    """An RNTuple of ``x`` 0, 1, ... and a ``Runs`` set giving each range its run number."""
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["double"]("x")
    file = ROOT.TFile(path, "RECREATE")
    writer = ROOT.RNTupleWriter.Append(model, "ntpl", file)
    runs = ROOT.RNTupleModel.Create()
    runs.SetDescription("the runs")
    run = runs.MakeField["std::int32_t"]("run")
    attributes = writer.CreateAttributeSet(runs, "Runs")
    assert attributes.GetModel().GetFieldNames() == ["run"]
    filled = 0
    for number, (start, length) in enumerate(ranges):
        while filled < start:
            x[0], filled = filled, filled + 1
            writer.Fill()
        pending = attributes.BeginRange()
        assert pending and pending.GetStart() == start
        for _ in range(length):
            x[0], filled = filled, filled + 1
            writer.Fill()
        run[0] = number
        attributes.CommitRange(pending)
        assert not pending and repr(pending) == "<RNTupleAttrPendingRange committed>"
    writer._destruct()
    file.Close()


def test_ranges_committed_while_filling_are_read_back_by_the_entries_they_hold() -> None:
    _write([(0, 3), (3, 2), (5, 0)])
    reader = ROOT.RNTupleReader.Open("ntpl", "a.root")
    descriptor = reader.GetDescriptor()
    assert descriptor.GetNAttributeSets() == 1
    (linked,) = descriptor.GetAttrSetIterable()
    assert (linked.GetName(), linked.GetSchemaVersionMajor(), linked.GetSchemaVersionMinor(),
            linked.GetAnchorLength()) == ("Runs", 1, 0, 78)  # fmt: skip
    runs = reader.OpenAttributeSet("Runs")
    assert runs.GetDescriptor().GetName() == "Runs"
    assert runs.GetDescriptor().GetDescription() == "the runs"
    assert (runs.GetNEntries(), list(runs.GetAttributes())) == (3, [0, 1, 2])
    run = runs.GetModel().GetDefaultEntry().GetPtr["std::int32_t"]("run")
    seen = []
    for entry in reader.GetEntryRange():
        for number in runs.GetAttributes(entry):
            held = runs.LoadEntry(number)
            seen.append((entry, run[0], held.GetFirst(), held.GetLast()))
    assert seen == [(0, 0, 0, 2), (1, 0, 0, 2), (2, 0, 0, 2), (3, 1, 3, 4), (4, 1, 3, 4)]


def test_an_attribute_entry_is_loaded_with_its_range_and_found_by_ranges_held_or_holding() -> None:
    _write([(0, 3), (3, 2), (5, 0)])
    reader = ROOT.RNTupleReader.Open("ntpl", "a.root")
    runs = reader.OpenAttributeSet("Runs")
    empty = runs.LoadEntry(2)
    assert (empty.GetFirst(), empty.GetLast(), empty.GetFirstLast()) == (None, None, None)
    assert (empty.GetStartLength(), empty.GetEnd(), empty.GetLength()) == ((5, 0), 5, 0)
    entry = runs.CreateEntry()
    assert (runs.LoadEntry(1, entry).GetFirstLast(), entry["run"]) == ((3, 4), 1)
    assert list(runs.GetAttributesContainingRange(0, 2)) == [0]
    assert list(runs.GetAttributesContainingRange(2, 4)) == []
    assert (list(runs.GetAttributesInRange(0, 5)), list(runs.GetAttributesInRange(1, 1))) == (
        [0, 1, 2], [])  # fmt: skip
    with pytest.raises(IndexError, match="has 3 entries, so there is no entry 3"):
        runs.LoadEntry(3)


def test_the_attribute_set_is_an_rntuple_no_directory_lists() -> None:
    _write([(0, 2)])
    assert [key.name for key in xrdroot.open_root("a.root").all_keys()] == ["ntpl"]
    ntuple = pyntuple.open("a.root")
    assert ntuple.attribute_sets == ["Runs"]
    runs = ntuple.attribute_set("Runs")
    assert runs["_rangeStart"].array().tolist() == [0] and runs["_rangeLen"].array().tolist() == [2]
    assert list(runs["_userData"].array()) == [{"run": 0}]
    with pytest.raises(KeyError, match="'Other' is not an attribute set of 'ntpl'; there is Runs"):
        ntuple.attribute_set("Other")


def test_an_attribute_schema_of_another_major_version_is_refused() -> None:
    _write([(0, 1)])
    ntuple = pyntuple.open("a.root")
    ntuple._store.schema.attributes[0].version = (2, 0)
    assert repr(ntuple._store.schema.attributes[0]) == "<AttributeSet 'Runs' of schema 2.0>"
    with pytest.raises(pyntuple.UnsupportedFeatureError, match=r"schema version 2\.0"):
        ntuple.attribute_set("Runs")


def test_an_rntuple_without_attributes_links_none_and_its_model_says_what_it_is() -> None:
    model = ROOT.RNTupleModel.Create()
    model.SetDescription("some numbers")
    model.MakeField["float"]("x")
    assert model.Clone().GetDescription() == "some numbers"
    with ROOT.RNTupleWriter.Recreate(model, "plain", "b.root") as writer:
        writer.Fill()
    reader = ROOT.RNTupleReader.Open("plain", "b.root")
    assert reader.GetDescriptor().GetDescription() == "some numbers"
    assert list(reader.GetDescriptor().GetAttrSetIterable()) == []
    assert pyntuple.open("b.root").attribute_sets == []


def test_a_range_is_committed_once_from_an_entry_given_and_a_closed_set_takes_no_more() -> None:
    main = ROOT.RNTupleModel.Create()
    main.MakeField["int"]("i")
    writer = ROOT.RNTupleWriter.Recreate(main, "n", "c.root")
    runs = ROOT.RNTupleModel.CreateBare()
    runs.MakeField["std::string"]("tag")
    attributes = writer.CreateAttributeSet(runs, "Tags")
    entry = attributes.CreateEntry()
    entry["tag"] = "first"
    pending = attributes.BeginRange()
    writer.Fill()
    assert repr(pending) == "<RNTupleAttrPendingRange from entry 0>"
    attributes.CommitRange(pending, entry)
    with pytest.raises(RNTupleAttrError,
                       match="was not created by it or was already committed"):  # fmt: skip
        attributes.CommitRange(pending, entry)
    with pytest.raises(RNTupleAttrError, match="the start of an invalid AttrPendingRange"):
        pending.GetStart()
    writer.CloseAttributeSet(attributes)
    with pytest.raises(RNTupleAttrError, match="'Tags' was closed, so it takes no more ranges"):
        attributes.BeginRange()
    with pytest.raises(RException, match="but one already exists with that name"):
        writer.CreateAttributeSet(ROOT.RNTupleModel.Create(), "Tags")
    writer.reset()
    tags = ROOT.RNTupleReader.Open("n", "c.root").OpenAttributeSet("Tags")
    held = tags.GetModel().GetDefaultEntry().GetPtr["std::string"]("tag")
    assert tags.LoadEntry(0).GetFirstLast() == (0, 0) and held[0] == "first"


def test_a_range_is_made_from_its_start_and_its_end_or_its_length() -> None:
    assert E.RNTupleAttrRange.FromStartEnd(2, 5).GetStartLength() == (2, 3)
    assert repr(E.RNTupleAttrRange.FromStartLength(2, 3)) == "<RNTupleAttrRange [2, 5)>"
    assert RNTupleAttrRange().GetFirst() is None
    with pytest.raises(RNTupleAttrError, match="cannot end at 1, before its start 2"):
        E.RNTupleAttrRange.FromStartEnd(2, 1)
    assert E.RNTupleAttrSetReader is not None and E.RNTupleAttrSetWriter is not None
    assert E.RNTupleAttrPendingRange is not None and E.RNTupleAttrSetDescriptor is not None
