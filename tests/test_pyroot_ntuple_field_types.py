"""The types an RNTuple field is made of, as ROOT's files keep them.

A field's type name is not the name a macro wrote: ROOT normalises it to the name its
columns are written under, and the fields it makes of one type name are ROOT's own - an
enumeration is a field with no column of its own around the number it is stored as, a
``char`` is a column of characters rather than the ``std::int8_t`` of its width, and a
member marked ``//!`` is no member a file keeps.

The classes and enumerations here are declared in the interpreter session, as a macro's
header is, so that the dictionary ROOT reads them from is the one a program has.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.core import troot
from xrdroot.pyroot.ntuple.fields import FieldType, RFieldPtr, field_type
from xrdroot.pyroot.ntuple.model import RException
from xrdroot.rntuple.writer import WrapperSpec


@pytest.fixture(autouse=True)
def _session(tmp_path: Any) -> Any:
    yield from fresh(tmp_path)


#: A class whose one member is marked ``//!``, which no ROOT file keeps.
WITH_TRANSIENT = """
struct WithTransient {
   int a;
   int b; //! kept out of the file
};
"""

#: A class with an empty base beside one member: C++ gives the base no room in it.
WITH_EMPTY_BASE = """
struct EmptyBase {};
struct WithEmptyBase : EmptyBase { std::uint64_t u; };
"""


def test_a_char_keeps_the_column_of_characters_rather_than_the_int8_of_its_width() -> None:
    """``char``, ``signed char`` and ``unsigned char`` are three types to ROOT: the first
    is a column of characters, the others the fixed-width integers of that width."""
    assert field_type("char").cxx == "char"
    char = field_type("char")
    assert char.dtype is not None and char.dtype.name == "int8"
    assert field_type("signed char").cxx == "std::int8_t"
    assert field_type("unsigned char").cxx == "std::uint8_t"


def test_a_byte_is_a_column_of_bytes_under_its_own_name() -> None:
    assert field_type("std::byte").cxx == "std::byte"
    byte = field_type("std::byte")
    assert byte.dtype is not None and byte.dtype.name == "uint8"


def test_a_vector_of_characters_is_named_by_the_characters_it_holds() -> None:
    """A vector's items are a field of their own, so the vector's name has the item's -
    ``std::vector<char>`` and not the ``std::vector<std::int8_t>`` of its column."""
    assert field_type("std::vector<char>").cxx == "std::vector<char>"
    assert field_type("std::vector<std::byte>").cxx == "std::vector<std::byte>"
    assert field_type("std::vector<int8_t>").cxx == "std::vector<std::int8_t>"


def test_an_atomic_is_named_by_the_number_it_wraps_as_the_file_names_it() -> None:
    """ROOT writes an atomic as a field with no column of its own around the number's
    field, so the atomic's name holds the number's normalised name."""
    kind = field_type("std::atomic<long>")
    assert kind.cxx == "std::atomic<std::int64_t>"
    assert kind.value_size == 8
    assert isinstance(kind.spec, WrapperSpec)
    assert kind.spec.cxx == "std::atomic<std::int64_t>"
    assert kind.spec.item == "std::int64_t"


def test_an_enumeration_is_a_field_named_by_the_enumeration() -> None:
    """ROOT's ``REnumField``: the field keeps the enumeration's own name, and the one
    column under it is the number the enumeration is stored as."""
    ROOT.gInterpreter.Declare("enum class Width : unsigned int { kA = 0, kB = 4294967295u };")
    kind = field_type("Width")
    assert kind.cxx == "Width"
    assert kind.dtype is not None and kind.dtype.name == "uint32"
    assert kind.value_size == 4
    assert isinstance(kind.spec, WrapperSpec)
    assert kind.spec.cxx == "Width"
    assert kind.spec.item == "std::uint32_t"


def test_a_vector_of_an_enumeration_is_named_by_the_enumeration() -> None:
    ROOT.gInterpreter.Declare("enum class Narrow : short { kA = 0 };")
    assert field_type("std::vector<Narrow>").cxx == "std::vector<Narrow>"
    narrow = field_type("Narrow")
    assert narrow.dtype is not None and narrow.dtype.name == "int16"


def test_an_enumeration_stored_as_a_number_no_field_holds_is_refused() -> None:
    """C++ declares no enumeration stored as a float, and ROOT refuses one an interpreter
    reports rather than write a column of a number that is not the enumeration's."""
    #: ``kFloat16_t``, the code of a half-precision float: no C++ enumeration takes one.
    troot._ENUMS["Oddly"] = troot.TEnum("Oddly", (), "", 19)
    try:
        with pytest.raises(RException, match="Unsupported underlying integral type"):
            field_type("Oddly")
    finally:
        del troot._ENUMS["Oddly"]


def test_a_member_marked_transient_is_no_column_of_its_record() -> None:
    """ROOT's ``//!`` comment keeps a member out of the file, so a record has no field
    for it and a reader leaves it the value the class's constructor gave it."""
    ROOT.gInterpreter.Declare(WITH_TRANSIENT)
    kind = field_type("WithTransient")
    assert kind.members is not None
    assert [name for name, _member in kind.members] == ["a"]


def test_an_empty_base_class_takes_no_byte_of_the_record_that_derives_from_it() -> None:
    """The empty-base optimisation a standard layout type has had since C++11: the base
    is a field of the record with no member of its own, and ``sizeof`` counts nothing
    for it."""
    ROOT.gInterpreter.Declare(WITH_EMPTY_BASE)
    kind = field_type("WithEmptyBase")
    assert kind.members is not None
    assert [name for name, _member in kind.members] == [":_0", "u"]
    assert kind.value_size == 8
    assert kind.alignment == 8


def test_a_record_of_only_an_empty_base_is_still_one_byte() -> None:
    ROOT.gInterpreter.Declare(WITH_EMPTY_BASE)
    assert field_type("EmptyBase").value_size == 1


def test_a_wrapped_field_is_as_large_as_the_field_it_wraps() -> None:
    """A wrapper has no column and no storage of its own: its value size is the value
    under it, as ROOT's ``REnumField`` answers its subfield's."""
    inner = FieldType("std::int8_t", field_type("std::int8_t").dtype, False)
    outer = FieldType("Wrap", inner.dtype, False)
    outer.wrapped = inner
    assert (outer.value_size, outer.alignment) == (1, 1)


def test_a_unique_ptrs_holder_answers_its_own_get_and_reset() -> None:
    """``p->get()`` and ``p->reset(q)`` are the unique pointer's, which the entry reaches
    through the holder a macro writes ``*p`` through: the pointee, or nothing at all."""
    holder = RFieldPtr(field_type("std::unique_ptr<int>"))
    assert holder.get() is None
    holder.reset(7)
    assert holder.get() == 7
    holder.reset()
    assert holder.get() is None


def test_a_numbers_holder_is_the_pointer_a_macro_stores_through() -> None:
    holder = RFieldPtr(field_type("std::int32_t"))
    assert holder.get() is holder
    holder.value = 42
    assert holder.get() is holder and holder.value == 42


def test_an_array_spelled_the_way_cpp_spells_it_is_the_std_array_of_its_items() -> None:
    """``float[2]`` and ``int[2][3]`` are the ``std::array`` the items make, outermost
    first: a macro asks for a field by the spelling it gave the type."""
    assert field_type("float[2]").cxx == "std::array<float,2>"
    assert field_type("unsigned char[4]").cxx == "std::array<std::uint8_t,4>"
    assert field_type("int[2][3]").cxx == "std::array<std::array<std::int32_t,3>,2>"


#: A class with array members, as ``StructWithArrays`` in ntuple_types declares them.
WITH_ARRAYS = """
struct WithArrays {
   unsigned char c[4];
   int i[2][1];
};
"""


def test_an_array_member_is_a_field_of_every_one_of_its_items() -> None:
    """A member declared ``unsigned char c[4]`` holds four columns' worth of items, not the
    single number its bare type names - and the record is as large as C++ lays it out."""
    ROOT.gInterpreter.Declare(WITH_ARRAYS)
    record = field_type("WithArrays")
    members = dict(record.members or ())
    assert members["c"].cxx == "std::array<std::uint8_t,4>"
    assert members["i"].cxx == "std::array<std::array<std::int32_t,1>,2>"
    assert record.value_size == 4 + 8
