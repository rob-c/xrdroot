"""Emulating a class no dictionary declares: ROOT's ``fEmulateUnknownTypes``.

ROOT rebuilds a field of such a class from the file's own description of it - a record of
the members the file keeps, a collection of the items under it - and refuses the model
outright when it is not told to. The fixture is a file ROOT itself wrote, whose ``TopStruct``
nothing here declares; every value asserted below was read off ROOT 6.40.04's own answer for
the same file, so the shapes are the format's and not this layer's idea of it.
"""

from __future__ import annotations

import pathlib

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.model import RFieldBase, RFieldZero
from xrdroot.pyroot.ntuple.reading import (
    _emulated_from_disk,
    _needs_emulation,
    _unknown_type,
    _unknown_types,
)

DATA = pathlib.Path(__file__).parent / "data" / "rntuple"
UNDECLARED = DATA / "test_nested_structs_rntuple_v1-0-0-0.root"


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _options(emulate: bool) -> ROOT.RNTupleDescriptor.RCreateModelOptions:
    options = ROOT.RNTupleDescriptor.RCreateModelOptions()
    options.SetEmulateUnknownTypes(emulate)
    return options


def _reader(options: ROOT.RNTupleDescriptor.RCreateModelOptions | None = None) -> object:
    if options is None:
        return ROOT.RNTupleReader.Open("ntuple", str(UNDECLARED))
    return ROOT.RNTupleReader.Open(options, "ntuple", str(UNDECLARED))


def test_a_field_of_a_class_nothing_declares_refuses_a_model_that_does_not_emulate() -> None:
    reader = _reader()
    with pytest.raises(ROOT.RException) as refused:
        reader.GetDescriptor().CreateModel(_options(False))
    assert "unknown type: TopStruct" in refused.value.GetError().GetReport()
    assert refused.value.what() == str(refused.value)


def test_a_reader_without_emulation_refuses_the_model_it_is_asked_for() -> None:
    reader = _reader()
    with pytest.raises(ROOT.RException, match="unknown type: TopStruct"):
        reader.GetModel()
    assert reader.GetNEntries() == 10


def test_an_emulated_record_is_the_files_own_description_of_it() -> None:
    model = _reader().GetDescriptor().CreateModel(_options(True))
    field = model.GetConstField("my_struct")
    assert field.GetTypeName() == "TopStruct"
    assert field.GetStructure() == ROOT.ENTupleStructure.kRecord
    # ROOT's emulated record starts from no trait at all and says it is emulated.
    assert field.GetTraits() == RFieldBase.kTraitEmulatedField
    assert [one.GetFieldName() for one in field.GetConstSubfields()] == ["i", "sub_struct"]
    i, sub = field.GetConstSubfields()
    assert (i.GetTypeName(), i.GetStructure(), i.GetTraits()) == (
        "std::int32_t",
        ROOT.ENTupleStructure.kPlain,
        RFieldBase.kTraitTrivialType | RFieldBase.kTraitMappable,
    )  # fmt: skip
    assert (sub.GetTypeName(), sub.GetStructure()) == ("SubStruct", ROOT.ENTupleStructure.kRecord)


def test_a_reader_told_to_emulate_loads_an_entry_into_the_record_it_rebuilt() -> None:
    reader = _reader(_options(True))
    assert reader.GetNEntries() == 10
    reader.LoadEntry(2)
    held = reader.GetModel().GetDefaultEntry().GetPtr("my_struct")
    assert held["i"] == 2
    assert held["sub_struct"]["i"] == 3
    assert held["sub_struct"]["sub_sub_struct"]["i"] == 4
    assert list(held["sub_struct"]["sub_sub_struct"]["v"]) == [2, 3]


def test_a_type_holding_an_undeclared_class_at_any_depth_needs_emulating() -> None:
    from xrdroot.pyroot.ntuple.fields import field_type

    plain = field_type("std::int32_t")
    assert not _needs_emulation(plain)
    assert _needs_emulation(field_type("TopStruct"))
    assert _needs_emulation(field_type("std::vector<TopStruct>"))
    assert _unknown_type(field_type("std::vector<TopStruct>")) == "unknown type: TopStruct"
    assert _unknown_types(_reader()._ntuple) == ["unknown type: TopStruct"]


def test_a_file_whose_fields_all_have_dictionaries_refuses_nothing() -> None:
    with xrdroot.create("plain.root") as out:
        out.rntuple("events", {"n": "std::int32_t"}).extend({"n": [1]})
    reader = ROOT.RNTupleReader.Open("events", "plain.root")
    assert _unknown_types(reader._ntuple) == []
    assert reader.GetModel().GetFieldNames() == ["n"]


class _Field:
    """One field of a schema this test writes by hand, shaped as the engine's is."""

    def __init__(self, ident: int, name: str, type_name: str, role: int,
                 parent: int = 0, children: list[int] | None = None) -> None:  # fmt: skip
        self.id, self.name, self.type, self.role = ident, name, type_name, role
        self.parent, self.children = parent, list(children or [])
        self.flags, self.source, self.array_size = 0, -1, 0


class _Schema:
    def __init__(self, fields: list[_Field]) -> None:
        self.fields, self.columns, self.aliases = fields, [], []


class _Ntuple:
    """The least of a file an emulated kind is rebuilt from: its schema."""

    def __init__(self, fields: list[_Field]) -> None:
        self._store = type("Store", (), {"schema": _Schema(fields)})()
        self.cxx_types = lambda: {field.name: field.type for field in fields if field.parent == 0}


def test_an_emulated_collection_keeps_the_files_name_and_takes_its_items() -> None:
    ntuple = _Ntuple([_Field(0, "outers", "std::vector<TopStruct>", 1, children=[1]),
                      _Field(1, "_0", "TopStruct", 2, children=[2]),
                      _Field(2, "i", "std::int32_t", 0, parent=1)])  # fmt: skip
    kind = _emulated_from_disk(ntuple, 0)
    assert (kind.cxx, kind.collection, kind.item.cxx) == (
        "std::vector<TopStruct>",
        True,
        "TopStruct",
    )
    assert getattr(kind, "emulated", False) is False
    assert kind.item.members[0][0] == "i"


def test_a_field_the_file_describes_as_neither_a_record_nor_a_collection_is_refused() -> None:
    ntuple = _Ntuple([_Field(0, "weird", "TopStruct", 4)])
    with pytest.raises(ROOT.RException, match="unknown type: TopStruct"):
        _emulated_from_disk(ntuple, 0)


def test_the_field_zero_hands_out_the_fields_it_holds() -> None:
    zero = RFieldZero()
    field = ROOT.RFieldBase.Create("n", "std::int32_t").Unwrap()
    zero.Attach(field)
    assert len(zero) == 1 and zero.GetSubFields() == [field]
    start, end = zero.begin(), zero.end()
    assert start != end and start.GetFieldName() == "n" and end - 1 == start
