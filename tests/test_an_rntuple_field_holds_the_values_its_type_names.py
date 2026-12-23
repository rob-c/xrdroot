"""The values an RNTuple hands back are the C++ types the field was declared with.

A field's items are not numbers and strings wherever a macro asks them to be containers:
a vector of bitsets holds bitsets, an object holds the members a file keeps of it, an
``RVec`` field holds an ``RVec``, and a string field's pointer answers the two members a
``std::string`` has and a ``str`` does not.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _written(cxx: str, name: str, entries: list) -> str:
    """A one-field RNTuple of ``entries``: a list is pushed back one item at a time, as a
    macro fills a vector, and a single value is stored into the pointer it is read through."""
    path = "values.root"
    model = ROOT.RNTupleModel.Create()
    pointer = model.MakeField[cxx](name)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", path)
    for value in entries:
        if isinstance(value, list):
            pointer.clear()
            for item in value:
                pointer.push_back(item)
        else:
            pointer[0] = value
        writer.Fill()
    writer._destruct()
    return path


def _read(cxx: str, name: str, path: str, entry: int):
    """Entry ``entry`` of the file, its field's value as the model of ``cxx`` holds it."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField[cxx](name)
    reader = ROOT.RNTupleReader.Open(ROOT.std.move(model), "ntpl", path)
    reader.LoadEntry(entry)
    held = reader.GetModel().GetDefaultEntry().GetPtr[cxx](name)
    reader._close()
    return held


def test_a_vector_of_bitsets_holds_bitsets_not_the_numbers_of_their_bits() -> None:
    """ROOT's ``rfield_vector.VectorOfBitset``: a ``std::bitset`` is a value of its own.

    The file keeps a bitset as the bits it is, so reading one back into a number and
    asking that number for ``to_string`` is not what a macro does with it.
    """
    path = _written("std::vector<std::bitset<3>>", "f", [["101", "010"], ["111"]])
    held = _read("std::vector<std::bitset<3>>", "f", path, 0)
    assert held.size() == 2
    assert [held.at(at).to_string() for at in range(2)] == ["101", "010"]
    later = _read("std::vector<std::bitset<3>>", "f", path, 1)
    assert [later.at(at).to_string() for at in range(1)] == ["111"]


def test_an_object_in_a_vector_keeps_the_members_a_file_records_of_it() -> None:
    """ROOT's ``rfield_vector.VectorOfTObject``: a record is written from its members.

    A ``TObject`` streamed as a record has ``fUniqueID`` and ``fBits``, so the object an
    entry holds carries them - ``GetUniqueID`` alone is not the member the file keeps.
    """
    path = "objects.root"
    model = ROOT.RNTupleModel.Create()
    objects = model.MakeField["std::vector<TObject>"]("objs")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", path)
    for unique in (42, 43):
        made = ROOT.TObject()
        made.SetUniqueID(unique)
        objects.push_back(made)
    writer.Fill()
    writer._destruct()

    held = _read("std::vector<TObject>", "objs", path, 0)
    assert [held.at(at).GetUniqueID() for at in range(2)] == [42, 43]


def test_an_rvec_field_holds_an_rvec_so_a_comparison_answers_an_element_at_a_time() -> None:
    """ROOT's ``rfield_vector.RVecTypeErased``: an ``RVec``'s ``==`` is its elements'.

    A ``std::vector``'s ``==`` answers one ``bool`` for the whole of it, and ``All`` of one
    ``bool`` is not the mask a macro computes from ``*v == ROOT::RVec<int>{1, 2, 3}``.
    """
    path = _written("ROOT::RVec<int>", "v", [[1, 2, 3], [42], []])
    for entry, same in ((0, [1, 2, 3]), (1, [42]), (2, [])):
        held = _read("ROOT::RVec<int>", "v", path, entry)
        assert list(held) == same
        assert bool(ROOT.VecOps.All(held == ROOT.RVecI(same))) is True


def test_a_std_vector_field_read_as_an_rvec_is_compared_element_by_element() -> None:
    """ROOT's ``rfield_vector.ReadVectorAsRVec``: the model's ``RVec`` reads a vector's items."""
    path = _written("std::vector<float>", "vec", [[1.0, 2.0, 3.0], [4.0]])
    held = _read("ROOT::RVec<float>", "vec", path, 0)
    assert list(held) == [1.0, 2.0, 3.0]
    assert bool(ROOT.VecOps.All(held == ROOT.RVecF([1.0, 2.0, 3.0]))) is True


def test_a_string_fields_pointer_answers_clear_and_empty_as_a_std_string_does() -> None:
    """ROOT's ``ntuple_multi_column.MultiColumnRepresentationString`` asks both of a pointer.

    ``ptrStr->clear()`` empties the string the pointer points at, and ``ptrStr->empty()``
    asks whether it holds one; an entry here holds the text, and a ``str`` has neither.
    """
    path = "strings.root"
    model = ROOT.RNTupleModel.Create()
    text = model.MakeField["std::string"]("str")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", path)
    text[0] = "abc"
    writer.Fill()
    text.clear()
    writer.Fill()
    writer._destruct()

    held = _read("std::string", "str", path, 0)
    assert held.empty() is False and held.value == "abc"
    held.clear()
    assert held.empty() is True and held.value == ""
    other = _read("std::string", "str", path, 1)
    assert other.empty() is True


def test_a_numbers_pointer_has_no_clear_or_empty_as_no_number_has_them() -> None:
    """Only a string has ``clear`` and ``empty``, and a pointer to a number says so."""
    path = _written("float", "px", [1.0])
    held = _read("float", "px", path, 0)
    with pytest.raises(AttributeError, match="std::string's"):
        held.clear()
    with pytest.raises(AttributeError, match="std::string's"):
        held.empty()
