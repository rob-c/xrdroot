"""The values a vector field holds: a bitset's bits, an ``RVec``'s storage, a class's objects."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple import fields
from xrdroot.pyroot.rdf.rvec import inline_capacity


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_a_vector_of_bitsets_holds_bitsets_and_not_the_numbers_of_their_bits() -> None:
    """``std::vector<std::bitset<3>>`` keeps three bits an item, as C++ holds it: a read of
    one gives a ``std::bitset``, which answers ``to_string`` where the column's number does
    not."""
    model = ROOT.RNTupleModel.Create()
    bits = model.MakeField["std::vector<std::bitset<3>>"]("f")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", "bits.root")
    bits.emplace_back("101")
    bits.emplace_back("010")
    writer.Fill()
    writer._destruct()

    reader = ROOT.RNTupleReader.Open("ntpl", "bits.root")
    read = reader.GetModel().GetDefaultEntry().GetPtr["std::vector<std::bitset<3>>"]("f")
    reader.LoadEntry(0)
    assert [read.at(index).to_string() for index in range(read.size())] == ["101", "010"]


def test_an_rvec_is_small_until_it_grows_past_its_inline_buffer() -> None:
    """ROOT keeps an ``RVec``'s first elements inside itself and stays grown afterwards."""
    empty = ROOT.RVec["int"]()
    assert empty.isSmall()
    grown = ROOT.RVec["int"](range(260))
    assert not grown.isSmall()
    grown.clear()
    assert not grown.isSmall(), "the memory an RVec allocated is not given back, as in ROOT"


def test_an_rvec_says_whether_its_memory_is_its_own() -> None:
    """A vector is its own until it is handed memory to read through, and is then neither
    its own nor small, as ROOT's ``RVec(pointer, n)`` is neither."""
    buffer = ROOT.std.array["float", 2]()
    assert ROOT.RVec["float"]([1.0, 2.0]).Owns()
    adopted = ROOT.RVec["float"](buffer, 2)
    assert not adopted.Owns() and adopted.size() == 2
    assert not adopted.isSmall()
    buffer[0] = 3.0
    assert adopted.at(0) == 3.0, "the vector reads the memory it was handed, it does not copy"
    wider = ROOT.RVec["float"](np.zeros(2), 2)  # a pointer to another kind's memory is converted
    assert wider.size() == 2 and wider.Owns()


def test_detail_vecops_asks_an_rvec_about_its_storage() -> None:
    """``ROOT::Detail::VecOps``: the two questions ROOT's own tests ask of an ``RVec``."""
    empty = ROOT.RVec["int"]()
    assert ROOT.Detail.VecOps.IsSmall(empty) is True
    assert ROOT.Detail.VecOps.IsAdopting(empty) is False
    adopted = ROOT.RVec["float"](ROOT.std.array["float", 2](), 2)
    assert ROOT.Detail.VecOps.IsAdopting(adopted) is True
    assert ROOT.Detail.VecOps.IsSmall(adopted) is False
    assert repr(ROOT.Detail.VecOps) == "<namespace ROOT::Detail::VecOps>"


def test_an_rvec_of_a_kind_sizes_its_inline_buffer_as_root_sizes_it() -> None:
    """ROOT's ``RVecInlineStorageSize``: twelve ``int``s and eight ``double``s on x86-64."""
    assert inline_capacity(np.dtype("int32")) == 12
    assert inline_capacity(np.dtype("float64")) == 8
    assert inline_capacity(np.dtype("int8")) == 48
    assert inline_capacity(np.dtype("V256")) == 0, "eight of them would be over a kibibyte"


def test_a_vector_of_a_class_no_stand_in_holds_is_held_as_a_class() -> None:
    """``std::vector<TObject>``: the vector keeps the objects themselves, as C++ does."""
    holder = fields._field_holder(fields.field_type("std::vector<TObject>"))
    obj = ROOT.TObject()
    obj.SetUniqueID(42)
    holder.push_back(obj)
    assert holder.at(0).GetUniqueID() == 42
