"""A merge refuses a source whose schema is not the destination's, in ROOT's own words.

ROOT's ``RNTupleMerger`` compares the two schemas before it copies a page, and says why it
will not go on in a report a caller reads: a field of the model the source does not have is
"missing the following fields", a source field the model does not have is a Strict refusal
of "extra fields", and a shared field of another C++ type is "type incompatible". Each line
under the heading is the field's name and then its type, as ROOT lists them.
"""

from __future__ import annotations

from xrdroot import pyroot as ROOT
from xrdroot.pyroot.ntuple.importer import (
    ENTupleMergingMode,
    RNTupleMergeOptions,
    RNTupleMerger,
)


def _written(path: str, fields: dict[str, str], first: int) -> None:
    """One RNTuple of the fields named, a hundred entries, by each field's C++ type."""
    model = ROOT.RNTupleModel.Create()
    held = [model.MakeField['int'](name) if kind == "int" else model.MakeField['float'](name)
            for name, kind in fields.items()]  # fmt: skip
    writer = ROOT.RNTupleWriter.Recreate(model, "ntuple", path)
    for i in range(100):
        for cell in held:
            cell.value = first + i
        writer.Fill()
    writer.reset()


def _merged(tmp_path, paths, mode: int):
    """The sources at ``paths`` merged into one output in ``mode``, and the result."""
    options = ROOT.RNTupleWriteOptions()
    sink = ROOT.RPageSinkFile("ntuple", f"{tmp_path}/out.root", options)
    sources = [ROOT.Internal.RPageSource.Create("ntuple", path) for path in paths]
    merge_options = RNTupleMergeOptions()
    merge_options.fMergingMode = mode
    return RNTupleMerger(sink).Merge(sources, merge_options)


def test_a_source_missing_a_field_is_refused_by_name_and_type(tmp_path) -> None:
    """Strict mode refuses a source that has not every field the model has."""
    _written(f"{tmp_path}/one.root", {"foo": "int", "bar": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"bar": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kStrict)  # fmt: skip
    assert bool(result) is False
    assert "Source RNTuple is missing the following fields:\n  foo : std::int32_t" in (
        result.GetError().GetReport())


def test_filter_mode_refuses_a_source_missing_a_field_too(tmp_path) -> None:
    """``kFilter`` keeps the model and refuses a source that cannot fill it either."""
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"bar": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kFilter)  # fmt: skip
    assert bool(result) is False
    assert "missing the following field" in result.GetError().GetReport()


def test_strict_mode_refuses_a_source_field_the_model_has_not(tmp_path) -> None:
    """A source field the model does not have is a Strict refusal, in ROOT's words."""
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"foo": "int", "bar": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kStrict)  # fmt: skip
    assert bool(result) is False
    assert "Source RNTuple has extra fields that the destination RNTuple doesn't have:" in (
        result.GetError().GetReport())
    assert "\n  bar : std::int32_t" in result.GetError().GetReport()


def test_the_extra_field_widens_nothing_under_filter(tmp_path) -> None:
    """``kFilter`` merges a source whose extra fields it drops, and the merge goes on."""
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"foo": "int", "bar": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kFilter)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert reader.GetNEntries() == 200
    assert reader.GetView['int']("foo")(100) == 1


def test_a_field_of_another_cpp_type_is_refused_as_incompatible(tmp_path) -> None:
    """A shared field of another type is refused whatever the mode, with both names."""
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"foo": "float"}, 1)
    for mode in (ENTupleMergingMode.kFilter, ENTupleMergingMode.kStrict,
                 ENTupleMergingMode.kUnion):  # fmt: skip
        result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"], mode)
        assert bool(result) is False
        report = result.GetError().GetReport()
        assert "type incompatible" in report
        assert "(old: std::int32_t, new: float)" in report


def test_union_mode_widens_rather_than_refusing_a_source(tmp_path) -> None:
    """``kUnion`` is the mode that has no refusal: it widens the model instead.

    A source carrying a field the model has not grows the destination's schema, and the
    entries merged before that field existed read as its type's default value - zero - as
    ROOT's own union merge writes them.
    """
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"foo": "int", "bar": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kUnion)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert reader.GetNEntries() == 200
    foo, bar = reader.GetView['int']("foo"), reader.GetView['int']("bar")
    assert [foo(at) for at in (0, 99, 100, 199)] == [0, 99, 1, 100]
    assert [bar(at) for at in (0, 99, 100, 199)] == [0, 0, 1, 100]


def test_strict_mode_merges_a_source_of_the_very_same_schema(tmp_path) -> None:
    """Strict refuses a difference, and a source that differs in nothing is merged."""
    _written(f"{tmp_path}/one.root", {"foo": "int"}, 0)
    _written(f"{tmp_path}/two.root", {"foo": "int"}, 1)
    result = _merged(tmp_path, [f"{tmp_path}/one.root", f"{tmp_path}/two.root"],
                     ENTupleMergingMode.kStrict)  # fmt: skip
    assert bool(result) is True
    reader = ROOT.RNTupleReader.Open("ntuple", f"{tmp_path}/out.root")
    assert reader.GetNEntries() == 200
    assert [reader.GetView['int']("foo")(at) for at in (0, 99, 100, 199)] == [0, 99, 1, 100]
