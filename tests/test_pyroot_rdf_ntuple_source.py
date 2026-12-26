"""A frame over an RNTuple, with the counting columns ROOT's ``RNTupleDS`` adds.

ROOT's data source offers ``R_rdf_sizeof_var`` for every collection of a file - which a
frame also knows as ``#var`` - one column for each member of a collection of records, and
the columns of the file's own fields. What a frame of a ``TTree`` has none of.

The record is ROOT's ``datasource_ntuple``'s ``Electron``: a struct whose members are the
field's, which it learns from a dictionary as ROOT does - so one is built here, as that
test's ``libNTupleStruct`` is.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.pycint.library import build_dictionary
from xrdroot.pyroot.rdf.ntuplesource import (
    counted,
    short_name,
    size_name,
)

#: The record the file holds, as ``datasource_ntuple``'s ``NTupleStruct.hxx`` declares it.
ELECTRON = "struct Electron { float pt; };\n"


@pytest.fixture
def ntuple(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A file of one entry, whose fields are the test's own ``Electron`` record."""
    root = tmp_path
    monkeypatch.chdir(root)
    (root / "Electron.h").write_text(ELECTRON)
    build_dictionary("Electron", [Path("Electron.h")])
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("pt")[0] = 42.0
    jets = model.MakeField["std::vector<float>"]("jets")
    jets.push_back(1.0)
    jets.push_back(2.0)
    nnlo = model.MakeField["std::vector<std::vector<float>>"]("nnlo")
    nnlo.push_back(ROOT.std.vector["float"]([1.0]))
    electron = model.MakeField["Electron"]("electron")
    electron.pt = 137.0
    vec = model.MakeField["std::vector<Electron>"]("VecElectron")
    for _ in range(3):
        vec.push_back(electron)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", str(root / "nt.root"))
    writer.Fill()
    writer._destruct()
    return root / "nt.root"


def test_the_counting_columns_are_named_as_root_names_them() -> None:
    expect((size_name("jets"), "R_rdf_sizeof_jets"),
           (short_name("jets"), "#jets"),
           (counted("std::vector<float>"), True),
           (counted("ROOT::VecOps::RVec<std::int32_t>"), True),
           (counted("float"), False))  # fmt: skip


def test_a_frame_over_an_rntuple_has_a_count_of_every_collection(ntuple: Path) -> None:
    frame = ROOT.RDF.FromRNTuple("ntuple", str(ntuple))
    expect((frame.Max["unsigned long"]("#jets").GetValue(), 2),
           (frame.Sum["unsigned long"]("R_rdf_sizeof_jets").GetValue(), 2),
           (frame.Describe().GetNFiles(), 1))  # fmt: skip
    frame.close()


def test_a_collection_of_records_is_one_column_per_member_and_a_count_of_it(
    ntuple: Path,
) -> None:
    frame = ROOT.RDF.FromRNTuple("ntuple", str(ntuple))
    expect((frame.GetColumnType("VecElectron.pt"), "ROOT::VecOps::RVec<float>"),
           (frame.Max["unsigned long"]("R_rdf_sizeof_VecElectron").GetValue(), 3),
           (frame.Max["unsigned long"]("R_rdf_sizeof_VecElectron.pt").GetValue(), 3),
           ("VecElectron.pt" in list(frame.GetColumnNames()), True))  # fmt: skip
    frame.close()


def test_the_top_level_fields_of_an_ntuple_are_its_fields_and_no_count(ntuple: Path) -> None:
    frame = ROOT.RDF.FromRNTuple("ntuple", str(ntuple))
    expect((list(frame.GetDatasetTopLevelFieldNames()),
            ["VecElectron", "electron", "jets", "nnlo", "pt"]))  # fmt: skip
    frame.close()


def test_a_data_source_over_an_ntuple_lists_root_s_columns_and_types(ntuple: Path) -> None:
    source = ROOT.RDF.RNTupleDS("ntuple", str(ntuple))
    names = list(source.GetColumnNames())
    expect((len(names), 11),
           (source.HasColumn("R_rdf_sizeof_jets"), True),
           (source.HasColumn("#jets"), False),  # ROOT lists the long name alone
           (source.HasColumn("Address"), False),
           (source.GetTypeName("pt"), "float"),
           # ROOT names a count as `GetRenormalizedTypeName(typeid(std::size_t))` does
           (source.GetTypeName("R_rdf_sizeof_jets"), "std::uint64_t"),
           (source.GetNFiles(), 1))  # fmt: skip
    with pytest.raises(RuntimeError) as raised:
        source.GetTypeName("Address")
    assert 'RNTupleDS: There is no column with name "Address"' in str(raised.value)
    source.close()


def test_a_frame_of_a_data_source_of_the_kits_own_reads_its_columns(ntuple: Path) -> None:
    frame = ROOT.RDataFrame(ROOT.RDF.RNTupleDS("ntuple", str(ntuple)))
    expect((frame.Sum["float"]("pt").GetValue(), 42.0),
           (frame.Count().GetValue(), 1))  # fmt: skip
    frame.close()


def test_a_tree_s_frame_has_no_counting_columns(tmp_path: Path) -> None:
    import xrdroot

    with xrdroot.create(str(tmp_path / "tree.root")) as handle:
        handle["events"] = {"pt": np.arange(3.0)}
    frame = ROOT.RDataFrame("events", str(tmp_path / "tree.root"))
    expect((list(frame.GetColumnNames()), ["pt"]),
           (frame.GetColumnType("pt"), "Double_t"))  # fmt: skip
    frame.close()


def test_the_member_types_of_a_collection_of_records_come_from_the_record(
    ntuple: Path,
) -> None:
    from xrdroot.pyroot.rdf.ntuplesource import _is_record, _member_types

    expect((_is_record("std::vector<Electron>"), True),
           (_is_record("std::vector<float>"), False),
           (_is_record("std::array<float,3>"), False),
           (_member_types("std::vector<Electron>"), {"pt": "float"}))  # fmt: skip


def test_an_rvec_typedef_is_the_rvec_of_the_number_it_names() -> None:
    from xrdroot.pyroot.ntuple.fields import field_type

    expect((field_type("ROOT::RVecI").cxx, "ROOT::VecOps::RVec<std::int32_t>"),
           (field_type("ROOT::RVecF").cxx, "ROOT::VecOps::RVec<float>"),
           (field_type("ROOT::RVecULL").vector, True))  # fmt: skip


def _nested_ntuple(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A file holding records, collections of them, nested records and an RVec field."""
    from xrdroot.pyroot.ntuple.fields import field_type

    monkeypatch.chdir(tmp_path)
    (tmp_path / "NestedStruct.h").write_text(
        "#include <vector>\n"
        "struct NestedElectron { float pt; };\n"
        "struct NestedJet { std::vector<NestedElectron> electrons; };\n"
    )
    build_dictionary("NestedStruct", [Path("NestedStruct.h")])
    model = ROOT.RNTupleModel.Create()
    electron = model.MakeField["NestedElectron"]("electron")
    electron.pt = 137.0
    assert field_type("NestedElectron").value(electron) is electron
    vec = model.MakeField["std::vector<NestedElectron>"]("VecElectron")
    for _ in range(2):
        vec.push_back(electron)
    jet = model.MakeField["NestedJet"]("jet")
    jet.electrons.push_back(electron)
    jets = model.MakeField["std::vector<NestedJet>"]("jets")
    jets.push_back(jet)
    rvec = model.MakeField["ROOT::RVecI"]("rvec")
    rvec.push_back(1)
    writer = ROOT.RNTupleWriter.Recreate(
        ROOT.std.move(model), "ntuple", str(tmp_path / "nested.root")
    )
    writer.Fill()
    writer._destruct()
    return tmp_path / "nested.root"


def test_nested_records_are_objects_and_an_rvec_keeps_its_spelling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _nested_ntuple(tmp_path, monkeypatch)
    source = ROOT.RDF.RNTupleDS("ntuple", str(path))
    expect(
        (source.GetTypeName("rvec"), "ROOT::VecOps::RVec<std::int32_t>"),
        (source.GetTypeName("VecElectron.pt"), "ROOT::VecOps::RVec<float>"),
        (
            source.GetTypeName("jets.electrons.pt"),
            "ROOT::VecOps::RVec<ROOT::VecOps::RVec<float>>",
        ),
    )
    source.SetNSlots(1)
    source.Initialize()
    one = source._value("electron", 0)
    listed = source._value("VecElectron", 0)
    jet_one = source._value("jet", 0)
    jets_one = source._value("jets", 0)
    nested = source._value("jets.electrons", 0)
    expect(
        (one.pt, 137.0),
        ([item.pt for item in listed], [137.0, 137.0]),
        (jet_one.electrons[0].pt, 137.0),
        (jets_one[0].electrons[0].pt, 137.0),
        (nested[0][0].pt, 137.0),
    )
    source.close()


def test_a_define_reads_a_record_and_a_collection_of_records_as_objects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _nested_ntuple(tmp_path, monkeypatch)
    frame = ROOT.RDataFrame(ROOT.RDF.RNTupleDS("ntuple", str(path)))
    seen: list[tuple[float, float]] = []

    def total(es: list, vss: list) -> np.ndarray:
        for electron, electrons in zip(es, vss, strict=True):
            seen.append((electron.pt, electrons[0].pt))
        return np.asarray(
            [electron.pt + electrons[0].pt for electron, electrons in zip(es, vss, strict=True)],
            dtype=np.float64,
        )

    result = frame.Define("total", total, ["electron", "VecElectron"]).Sum["double"]("total")
    assert result.GetValue() == 274.0 and seen == [(137.0, 137.0)]
    frame.close()


def test_the_sequence_element_of_an_array_ignores_its_size() -> None:
    from xrdroot.pyroot.ntuple.fields import field_type
    from xrdroot.pyroot.rdf.ntuplesource import (
        _converted_value,
        _needs_objects,
        _sequence_element,
        _values_as,
    )
    from xrdroot.pyroot.rdf.readers import _element

    expect(
        (_sequence_element("std::array<float,2>"), "float"),
        (_sequence_element("std::vector<NestedElectron>"), "NestedElectron"),
        (_sequence_element("float"), ""),
        (_needs_objects("std::vector<NestedElectron>"), True),
        (_needs_objects("std::vector<float>"), False),
        (_converted_value("std::vector<NestedElectron>", 7), 7),
        (_values_as("NestedElectron", 7), 7),
        (
            _element(field_type("ROOT::VecOps::RVec<ROOT::VecOps::RVec<float>>")),
            "std::vector<float>",
        ),
    )


def test_a_member_read_from_an_object_and_not_a_dict() -> None:
    from xrdroot.pyroot.rdf.ntuplesource import _member_of

    class Held:
        pt = 3.0

    assert _member_of(Held(), "pt") == 3.0


def test_a_projected_count_is_the_type_it_counts() -> None:
    from xrdroot.pyroot.rdf.ntuplesource import _renamed

    expect((_renamed("ROOT::RNTupleCardinality<std::uint64_t>"), "std::uint64_t"),
           (_renamed("std::vector<float>"), "std::vector<float>"),
           (_renamed(None), ""))  # fmt: skip


def test_an_empty_collection_survives_a_projection_and_a_count() -> None:
    from xrdroot.pyroot.rdf.ntuplesource import _lengths, _project

    assert list(_lengths([[], []])) == [0, 0]
    assert list(_project([], "pt").lengths()) == []  # fmt: skip


def test_a_missing_file_is_not_opened_for_its_counts(tmp_path: Path) -> None:
    with pytest.raises(Exception) as raised:
        ROOT.RDF.FromRNTuple("ntuple", str(tmp_path / "gone.root"))
    assert "gone.root" in str(raised.value)


def test_a_reader_of_a_source_reads_one_entry_of_a_column(ntuple: Path) -> None:
    source = ROOT.RDF.RNTupleDS("ntuple", str(ntuple))
    source.Initialize()
    expect((source._value("pt", 0), 42.0),
           (float(source._value("R_rdf_sizeof_jets", 0)), 2.0),
           (list(source._value("VecElectron.pt", 0)), [137.0, 137.0, 137.0]),
           (source.GetTypeName("electron"), "Electron"))  # fmt: skip
    source.close()
