"""A vector whose items are a field of their own: the collection ROOT writes over it.

``ROOT`` writes a ``std::vector<T>`` as one column of numbers when ``T`` is a number
and as a collection over ``T``'s own field otherwise, so a vector of strings, of
``std::array``s or of records is a collection. ``rfield_vector``'s
``VectorOfString`` asks for the first of those, and ``ntuple_show``'s
``std::vector<std::array<float,2>>`` for the second.
"""

from __future__ import annotations

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.fields import field_type


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def _written(cxx: str, value) -> list:
    """The one entry holding ``value``, written and read back from the file's columns."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField[cxx]("v")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntpl", "vector.root")
    writer.Fill()  # an empty vector first: the file's first entry holds nothing
    writer.GetModel().GetDefaultEntry()["v"] = value
    writer.Fill()
    writer._destruct()
    with xrdroot.open_root("vector.root") as opened:
        return opened["ntpl"]["v"].array()


def test_a_vector_of_strings_is_a_collection_over_the_string_field() -> None:
    assert field_type("std::vector<std::string>").cxx == "std::vector<std::string>"
    assert _written("std::vector<std::string>", ["abc", "", "de"])[1] == ["abc", "", "de"]


def test_a_vector_of_arrays_is_a_collection_over_the_array_field() -> None:
    """A fixed-size array has a field of its own, so the vector is a collection over it;
    the entry holds the items the way cppstd's ``std::array`` does."""
    kind = field_type("std::vector<std::array<float,2>>")
    assert (kind.cxx, kind.item.cxx, kind.item.array_size) == (
        "std::vector<std::array<float,2>>", "std::array<float,2>", 2)  # fmt: skip
    entries = _written("std::vector<std::array<float,2>>", [[1.0, 2.0], [3.0, 4.0]])
    assert [list(item) for item in entries[1]] == [[1.0, 2.0], [3.0, 4.0]]


def test_an_rvec_of_a_record_is_the_std_vector_field_of_the_same_items() -> None:
    """``ROOT::RVec<T>`` keeps ROOT's ``ROOT::VecOps::RVec<T>`` field name, matching
    ``RRVecField`` while storing its items in the same collection layout."""
    assert field_type("ROOT::RVec<TVector3>").cxx == "ROOT::VecOps::RVec<TVector3>"


def test_an_rvec_of_numbers_keeps_its_spelling_in_the_files_descriptor() -> None:
    model = ROOT.RNTupleModel.Create()
    rvec = model.MakeField["ROOT::RVecI"]("rvec")
    rvec.push_back(1)
    rvec.push_back(2)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", "rvec.root")
    writer.Fill()
    writer._destruct()
    reader = ROOT.RNTupleReader.Open("ntpl", "rvec.root")
    descriptor = reader.GetDescriptor()
    field = descriptor.GetFieldDescriptor(descriptor.FindFieldId("rvec"))
    assert field.GetTypeName() == "ROOT::VecOps::RVec<std::int32_t>"
