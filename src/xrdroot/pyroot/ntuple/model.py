"""``RNTupleModel``: an RNTuple's fields, and the entries that hold one row of their values.

A model is made empty, ``RNTupleModel::Create()``, given fields by
``MakeField<T>(name)`` - which hands back the holder its default entry
keeps the field's value in - and is then handed to a writer, or to a
reader as the fields to read. A bare model, ``CreateBare()``, has no
default entry: whoever fills with it makes entries of their own.
"""

from __future__ import annotations

import copy
import itertools
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, ClassVar

import numpy as np

from ...cppstd.cells import AttrRef, Cell, ItemRef
from ...errors import UnsupportedFeatureError
from ...rntuple.writer import LowPrecisionSpec
from ..core.objects import typed
from ..core.stringmembers import MemberString
from ..stl import std
from .fields import (
    CARDINALITY,
    CXX,
    BadTemplateArgument,
    FieldType,
    RFieldPtr,
    _align_up,
    _ListHolder,
    _struct_layout,
    field_type,
    inherited,
    is_base,
    is_vector,
    normalised_name,
    part,
    type_alias,
    unstorable_fields,
)

__all__ = [
    "RError",
    "RException",
    "ENTupleColumnType",
    "RField",
    "RStreamerField",
    "RFieldBase",
    "RCheckResult",
    "RFieldZero",
    "RAtomicField",
    "RVectorField",
    "RRVecField",
    "ROptionalField",
    "RVariantField",
    "RTupleField",
    "RPairField",
    "RArrayField",
    "RArrayAsRVecField",
    "RSetField",
    "RSimpleField",
    "RMapField",
    "RRecordField",
    "RResult",
    "REntry",
    "RRawPtrWriteEntry",
    "RFieldToken",
    "RNTupleModel",
    "kTraitTriviallyConstructible",
    "kTraitTriviallyDestructible",
    "kTraitMappable",
    "kTraitTypeChecksum",
    "kTraitInvalidField",
    "kTraitEmulatedField",
    "kTraitExtensible",
    "kTraitSoACollection",
    "kTraitTrivialType",
]


class RException(RuntimeError):
    """``ROOT::RException``: runtime error raised by RNTuple model, field and I/O checks."""

    def what(self) -> str:
        return str(self)

    def GetError(self) -> RError:
        """``GetError()``: the error a macro reads the report of - ``ex.GetError().GetReport()``.

        The report is the message this exception was raised with, which is the sentence
        ROOT's own caller would have printed.
        """
        return RError(str(self))


class _RValueError(RException, ValueError):
    """An :class:`RException` that is also a Python ``ValueError``."""


class _RKeyError(RException, KeyError):
    """An :class:`RException` that is also a Python ``KeyError``."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


class _ColumnType(int):
    """An encoding's enumerator, which is as much an int as a column's id.

    ROOT tells a column's id from a column type by the static type of the argument it is
    given, and Python has the one integer for both: a file of six columns makes ``7`` either
    the id that must be refused or the encoding ``kReal64``, and ``ntuple_inspector`` asks
    for each in two consecutive lines. A member of the enumeration is therefore an ``int``
    that says which it is, which keeps every comparison, dictionary key and arithmetic of it
    as it was - an ``int`` subclass hashes and prints as itself - and gives ``isinstance``
    something to answer.
    """


class _EnumClass(type):
    """The class of an ``enum class`` here: ``ENTupleColumnType(kInt32)`` is its enumerator.

    C++ writes an enumerator's value as ``ENTupleColumnType::kInt32`` and a variable of the
    enumeration as ``ENTupleColumnType{x}``; a macro's brace-init arrives here as a call, so
    the class answers the value it is given rather than making an object of itself.
    """

    def __getattribute__(cls, name: str) -> Any:
        """``cls.kReal64``: the enumerator, carrying the type C++ reads off the argument."""
        found = type.__getattribute__(cls, name)
        return _ColumnType(found) if name.startswith("k") else found

    def __call__(cls, value: Any = None) -> Any:
        return value if value is not None else 0


class ENTupleColumnType(metaclass=_EnumClass):
    """``ROOT::ENTupleColumnType``: on-disk column storage encodings."""

    kUnknown = 0
    kIndex64 = 1
    kIndex32 = 2
    kSwitch = 3
    kByte = 4
    kChar = 5
    kBit = 6
    kReal64 = 7
    kReal32 = 8
    kReal16 = 9
    kInt64 = 10
    kUInt64 = 11
    kInt32 = 12
    kUInt32 = 13
    kInt16 = 14
    kUInt16 = 15
    kInt8 = 16
    kUInt8 = 17
    kSplitIndex64 = 18
    kSplitIndex32 = 19
    kSplitReal64 = 20
    kSplitReal32 = 21
    kSplitInt64 = 22
    kSplitUInt64 = 23
    kSplitInt32 = 24
    kSplitUInt32 = 25
    kSplitInt16 = 26
    kSplitUInt16 = 27
    kReal32Trunc = 28
    kReal32Quant = 29
    #: ``kMax``: one past the last kind, which a test walks every kind up to.
    kMax = 30


#: The encodings every integral field reads beside its own: ROOT lets an integer field
#: read a column of any other integer width, and one bit, whichever type wrote it.
_INTEGRAL_READINGS = (
    "kChar",
    "kInt8",
    "kUInt8",
    "kInt16",
    "kUInt16",
    "kInt32",
    "kUInt32",
    "kInt64",
    "kUInt64",
    "kSplitInt16",
    "kSplitUInt16",
    "kSplitInt32",
    "kSplitUInt32",
    "kSplitInt64",
    "kSplitUInt64",
    "kBit",
)


def _encodings(*spellings: str) -> tuple[tuple[int, ...], ...]:
    """Column codes from their enumerator names, one tuple per representation."""
    return tuple(
        tuple(getattr(ENTupleColumnType, name) for name in spelling.split("+"))
        for spelling in spellings
    )


def _readings_without(*written: str) -> tuple[tuple[int, ...], ...]:
    """The integral readings a field of the given encodings cannot take: its own."""
    return _encodings(*(name for name in _INTEGRAL_READINGS if name not in written))


#: ROOT's own table of column representations, type by type: the encodings a writer of a
#: field of that type may use, and the further ones only a reader takes. A type the table
#: does not name - a record, a collection, a class a dictionary describes - has the one
#: empty representation ``RFieldBase``'s default ``RColumnRepresentations`` holds.
_COLUMN_ENCODINGS: dict[str, tuple[tuple[tuple[int, ...], ...], tuple[tuple[int, ...], ...]]] = {
    "ROOT::RNTupleCardinality": (
        _encodings("kSplitIndex64", "kIndex64", "kSplitIndex32", "kIndex32"),
        (),
    ),
    "std::int8_t": (_encodings("kInt8"), _readings_without("kInt8")),
    "std::uint8_t": (_encodings("kUInt8"), _readings_without("kUInt8")),
    "std::byte": (_encodings("kByte"), ()),
    "bool": (_encodings("kBit"), _readings_without("kBit")),
    "float": (
        _encodings("kSplitReal32", "kReal32", "kReal16", "kReal32Trunc", "kReal32Quant"),
        _encodings("kSplitReal64", "kReal64"),
    ),
    "double": (
        _encodings(
            "kSplitReal64",
            "kReal64",
            "kSplitReal32",
            "kReal32",
            "kReal16",
            "kReal32Trunc",
            "kReal32Quant",
        ),
        (),
    ),
    "std::int16_t": (
        _encodings("kSplitInt16", "kInt16"),
        _readings_without("kInt16", "kSplitInt16"),
    ),
    "std::uint16_t": (
        _encodings("kSplitUInt16", "kUInt16"),
        _readings_without("kUInt16", "kSplitUInt16"),
    ),
    "std::int32_t": (
        _encodings("kSplitInt32", "kInt32"),
        _readings_without("kInt32", "kSplitInt32"),
    ),
    "std::uint32_t": (
        _encodings("kSplitUInt32", "kUInt32"),
        _readings_without("kUInt32", "kSplitUInt32"),
    ),
    "std::int64_t": (
        _encodings("kSplitInt64", "kInt64"),
        _readings_without("kInt64", "kSplitInt64"),
    ),
    "std::uint64_t": (
        _encodings("kSplitUInt64", "kUInt64"),
        _readings_without("kUInt64", "kSplitUInt64"),
    ),
    "std::string": (
        _encodings(
            "kSplitIndex64+kChar", "kIndex64+kChar", "kSplitIndex32+kChar", "kIndex32+kChar"
        ),
        (),
    ),
}

#: The four index encodings a collection's length is written in, which is every
#: representation a collection field has of its own: its items are collected a field lower.
_INDEX_ENCODINGS = _encodings("kSplitIndex64", "kIndex64", "kSplitIndex32", "kIndex32")

#: What a nullable field - one holding a value or none - is written in, and what it reads
#: beside that: the four index encodings of its presence, and a value it does not hold.
_NULLABLE_ENCODINGS = (_INDEX_ENCODINGS, ((),))


def _column_encodings(kind: Any) -> RFieldBase.RColumnRepresentations:
    """ROOT's encodings for a field of this type, as its ``GetColumnRepresentations()``.

    A nullable field is written in the index encodings whatever it holds, so it is the
    nullability of the type that decides and not its name; a bitset is one bit a value.
    Every other type is looked up by its normalised name, and a type the table does not
    name keeps the single empty representation ROOT's base class answers.
    """
    if kind.nullable:
        return RFieldBase.RColumnRepresentations(*_NULLABLE_ENCODINGS)
    if kind.bits:
        return RFieldBase.RColumnRepresentations(_encodings("kBit"), ())
    if kind.vector or kind.collection:
        # A collection writes the length of a value in one of the four index encodings, and
        # only a ``std::vector<bool>`` reads one more: a value that holds no item of its own.
        extra = ((),) if str(kind.cxx) == "std::vector<bool>" else ()
        return RFieldBase.RColumnRepresentations(_INDEX_ENCODINGS, extra)
    # A cardinality is one type with the name of the count it holds, so it is matched by
    # its prefix rather than by the exact spelling the table has for the bare type.
    if str(kind.cxx).startswith(CARDINALITY):
        return RFieldBase.RColumnRepresentations(*_COLUMN_ENCODINGS["ROOT::RNTupleCardinality"])
    found = _COLUMN_ENCODINGS.get(str(kind.cxx))
    if found is None:
        return RFieldBase.RColumnRepresentations()
    return RFieldBase.RColumnRepresentations(*found)


def _traits_of(kind: Any) -> int:
    """ROOT's ``fTraits`` for a field of this type, worked out from the type alone.

    The answer is built the way each of ROOT's field classes builds its own: a simple
    field starts mappable and adds the trivial type; an array keeps its item's traits less
    mappability; a variant narrows its tag's traits by every alternative's; a record - a
    pair, a tuple, a class's, an untyped one - narrows the trivial type by its members'
    and an untyped record adds extensibility; a collection of anything is none of these.

    A type nothing here declared, which a file's own description of a record or a
    collection rebuilt, is one ROOT emulated: its field class starts from no trait at all
    - there is no class to construct or to free - and says so with ``kTraitEmulatedField``.
    """
    if _emulated(kind):
        return _emulated_traits(kind) | RFieldBase.kTraitEmulatedField
    if kind.choices:
        # ROOT's variant makes its own tag, so it is never trivially made; freeing one is
        # trivial, and each alternative narrows that by what it allows.
        tag = RFieldBase.kTraitTriviallyDestructible & ~RFieldBase.kTraitTriviallyConstructible
        return _narrowed(tag, kind.choices)
    if kind.nullable:
        return _nullable_traits(kind)
    if kind.bits:
        return RFieldBase.kTraitTriviallyDestructible
    if kind.vector:
        return 0
    if kind.collection:
        return 0
    return _plain_traits(kind)


def _emulated_traits(kind: Any) -> int:
    """What an emulated field's class allows: its members' traits narrowed from nothing.

    ROOT's ``RRecordField`` and ``RVectorField`` made from a file's description start with
    no trait of their own - the class they stand in for has no constructor the dictionary
    could vouch for - and narrow that by each item's, so an emulated record of trivial
    members is trivially made and one of a ``std::string`` is not.
    """
    if kind.members is None:
        return 0
    return _narrowed(0, [one for _name, one in kind.members])


def _emulated(kind: Any) -> bool:
    """Whether a file's own description of a field rebuilt this type, ROOT's emulation.

    A class nothing here declared has no members to lay out and no checksum to keep, so a
    model reconstructs it from the file's field tree instead and marks the type as made
    that way - which is what ``kTraitEmulatedField`` reports of the field, and what a
    writer refuses a model of.
    """
    return bool(getattr(kind, "emulated", False))


def _plain_traits(kind: Any) -> int:
    """A field with no length of its own: an array of its item's traits, a record of its
    members', or a leaf of one value."""
    if kind.array:
        return _array_traits(kind)
    if kind.members is not None:
        return _record_traits(kind)
    return _leaf_traits(kind)


def _array_traits(kind: Any) -> int:
    """``std::array<T,N>``: its item's traits with mappability taken away, since the array
    is not the memory its items are laid out in. Every array type here has an item type."""
    return _traits_of(kind.item) & ~RFieldBase.kTraitMappable


def _leaf_traits(kind: Any) -> int:
    """A field of one value of its own: an ``std::atomic`` keeps its item's trivial bits, a
    number is trivially made, freed and mapped, and anything else - a ``std::string`` - is
    none of those, being made and freed a character at a time."""
    if kind.cxx.startswith("std::atomic<"):
        inner = kind.cxx[len("std::atomic<") : -1]
        return _traits_of(field_type(inner)) & RFieldBase.kTraitTrivialType
    if kind.dtype is not None:
        return RFieldBase.kTraitTrivialType | RFieldBase.kTraitMappable
    return 0


def _narrowed(start: int, items: Any) -> int:
    """These traits narrowed by every one of the given types' - ``fTraits &= item``."""
    for item in items:
        start &= _traits_of(item)
    return start


def _nullable_traits(kind: Any) -> int:
    """A ``std::optional`` keeps its item's destructibility; a ``unique_ptr`` keeps none."""
    if kind.item is None or not kind.cxx.startswith("std::optional<"):
        return 0
    return _traits_of(kind.item) & RFieldBase.kTraitTriviallyDestructible


def _record_traits(kind: Any) -> int:
    """A record's traits: its members' where it is a pair, tuple or untyped record.

    A class the dictionary describes is ROOT's ``RClassField``, whose traits are its bases'
    and then its members' on top of what the class's own constructor and destructor say.
    What a dictionary here records of a class is the layout and not those, so a class's
    record answers the trait the dictionary does give - the checksum a file matches a
    class's layout by - and claims nothing of how the class is made.
    """
    if kind.cxx and not kind.product:
        # A class's own record, not the pair or tuple that is also a record of members: the
        # field of a class the dictionary describes carries that class's layout checksum.
        return RFieldBase.kTraitTypeChecksum
    traits = _narrowed(RFieldBase.kTraitTrivialType, [one for _name, one in kind.members or ()])
    return traits if kind.cxx else traits | RFieldBase.kTraitExtensible


def _check_field_name(name: str) -> None:
    """Validate a top-level or child field name according to ROOT's RNTuple naming rules."""
    if not name:
        raise _RValueError("name cannot be empty string")
    _valid_name(name, "Field")


def _valid_name(name: str, kind: str) -> None:
    for char in name:
        if char in "./\\" or char.isspace():
            raise _RValueError(f"{kind} name '{name}' cannot contain character '{char}'")


def _location(name: Any, place: Any) -> None:
    if not str(name):
        raise _RValueError("Cannot use an empty RNTuple name.")
    if isinstance(place, str) and not place:
        raise _RValueError("Cannot use an empty storage location.")


def _check_single_subfield(item: Any) -> Any:
    """Ensure a single-child container/wrapper subfield is named ``_0``."""
    sub_name = item.GetFieldName() if hasattr(item, "GetFieldName") else str(item)
    if sub_name != "_0":
        raise _RValueError(f"invalid subfield name: '{sub_name}' (expected '_0')")
    return item


def _check_indexed_subfields(items: Any) -> list[Any]:
    """Ensure positional subfields are named ``_0``, ``_1``, ... in order."""
    collected = list(items)
    for idx, item in enumerate(collected):
        sub_name = item.GetFieldName() if hasattr(item, "GetFieldName") else str(item)
        if sub_name != f"_{idx}":
            raise _RValueError(f"invalid subfield name: '{sub_name}' (expected '_{idx}')")
    return collected

#: The schemas models are made with, one number each: a model and its clones share one.
_SCHEMAS = itertools.count(1)


class RError:
    """``ROOT::RError``: why a maker has no value, and ROOT's report of it.

    A descriptor builder in ROOT's serializer hands back one of these instead of throwing,
    so that a caller can ask what is wrong with a field it described - ``GetError()`` -
    and then say so in its own words or throw it as the validity check does.
    """

    __slots__ = ("_why",)

    def __init__(self, why: str) -> None:
        self._why = str(why)

    def GetReport(self) -> str:
        """``GetReport()``: the sentence naming what is wrong."""
        return self._why

    def __str__(self) -> str:
        return self._why

    def __repr__(self) -> str:
        return f"<RError {self._why!r}>"


class RResult:
    """``ROOT::RResult<T>``: what a maker that can fail hands back - the value, or why none.

    ``RFieldBase::Create`` returns one because the type name it is given may be
    one no dictionary describes; a macro takes the field out with ``Unwrap()``.
    xrdroot refuses such a name where it is given, in a sentence, rather than
    handing back a result that has no field in it, so every one made here does. A
    descriptor builder hands back an error instead, since what it refuses is a
    descriptor a program made rather than a type name a program asked for.
    """

    def __init__(self, value: Any = None, error: str | None = None) -> None:
        self._value = value
        self._error = None if error is None else RError(error)

    def Unwrap(self) -> Any:
        """``Unwrap()``: the value, as ROOT hands it over and throws where it has none."""
        if self._error is not None:
            raise _RValueError(self._error.GetReport())
        return self._value

    def ThrowOnError(self) -> Any:
        """``ThrowOnError()``: the value, or the exception saying why there is none."""
        return self.Unwrap()

    def IsValid(self) -> bool:
        return self._error is None

    def GetError(self) -> RError | None:
        """``GetError()``: why there is no value, and nothing at all when there is one."""
        return self._error

    def Inspect(self) -> str:
        if self._error is not None:
            return self._error.GetReport()
        return str(self._value)

    def __bool__(self) -> bool:
        return self._error is None

    def __repr__(self) -> str:
        if self._error is not None:
            return f"<RResult {self._error!r}>"
        return f"<RResult {self._value!r}>"


class _FieldObject:
    """An owning field pointer can transfer its storage, including through a void pointer."""

    _cint_cell = True

    def __init__(self, holder: Any, untyped: bool) -> None:
        self._holder = holder
        self._untyped = untyped

    @property
    def value(self) -> Any:
        return self._holder.value if isinstance(self._holder, RFieldPtr) else self._holder

    @value.setter
    def value(self, value: Any) -> None:
        if isinstance(self._holder, RFieldPtr):
            self._holder.value = value
        else:
            self._holder = value

    def __getattr__(self, name: str) -> Any:
        return getattr(self._holder, name)

    def get(self) -> Any:
        return self._holder

    def release(self) -> Any:
        held, self._holder = self._holder, None
        return held

    def _destruct(self) -> None:
        if self.release() is not None and self._untyped:
            from ..core.messages import message

            message("Warning", "[ROOT.NTuple]", "Unreleased void pointer, possibly leaking memory.")


class RCheckResult:
    """``ROOT::RFieldBase::RCheckResult``: a field of a type an RNTuple cannot store.

    ``Check`` reports one of these per field it could not make, as ROOT's walk over a
    field tree reports every ``RInvalidField`` it finds: the top field itself where no
    dictionary describes its type, or one of a record's members where the class is known
    and the member's type is not - ``Unsupported`` holds a ``std::chrono::time_point``.
    """

    __slots__ = ("fFieldName", "fTypeName", "fErrMsg")

    def __init__(self, field_name: str, type_name: str, err_msg: str) -> None:
        self.fFieldName = field_name
        self.fTypeName = type_name
        self.fErrMsg = err_msg

    def __repr__(self) -> str:
        return f"<RCheckResult {self.fFieldName!r} of {self.fTypeName}: {self.fErrMsg}>"


class _BulkState:
    """What one bulk read holds: the array, the range it covers, and which values are in it.

    ROOT's ``RFieldBase::RBulkValues`` keeps an array of values of the field's type, the
    cluster range they were read from, and a mask saying which of them have been read -
    a value read once stays, so a second read of a subrange reads only what it lacks. The
    array is kept while the range asked for fits in it, which is what makes a second read
    answer the address of the same array, one or more values along.
    """

    def __init__(self, view: Any, all_set: bool, first_entries: Any = None) -> None:
        self.view = view
        #: Where each cluster's entries begin, so that a cluster-local index is an entry.
        self.first_entries = first_entries
        #: Whether this field's bulk reads every value of the range, mask or not - ROOT's
        #: ``kAllSet``, which a number, a size, and an array or vector of mapped values is.
        self.all_set = all_set
        #: The array: values of the field's type, or the buffer a program adopted.
        self.values: Any = None
        self.capacity = 0
        self.adopted = False
        self.first_cluster = 0
        self.first_index = 0
        self.size = 0
        #: Which of the values in the array have been read.
        self.mask: list[bool] = []
        self.valid = 0

    def adopt(self, buffer: Any, capacity: int) -> None:
        """``AdoptBuffer(buf, n)``: the program's memory from now on, of ``n`` values."""
        self.values, self.capacity = buffer, capacity
        self.adopted = True
        self.size, self.valid = 0, 0
        self.mask = [False] * capacity

    def contains(self, cluster: int, index: int, size: int) -> bool:
        """Is the range asked for inside the one this array holds?"""
        return (
            cluster == self.first_cluster
            and self.first_index <= index
            and index + size <= self.first_index + self.size
        )

    def reset(self, cluster: int, index: int, size: int) -> None:
        """Start a new range: a new array when this one is too small, and nothing read."""
        if self.capacity < size:
            if self.adopted:
                raise RException("invalid attempt to bulk read beyond the adopted buffer")
            self.values = [self.blank() for _ in range(size)]
            self.capacity = size
            self.mask = [False] * size
        self.first_cluster, self.first_index, self.size = cluster, index, size
        self.mask = [False] * max(len(self.mask), size)
        self.valid = 0

    def _entry_at(self, cluster: int, index: int) -> int:
        """The entry a cluster-local index is, for a view that reads by entry number."""
        if self.first_entries is None or not 0 <= cluster < len(self.first_entries):
            return index
        return int(self.first_entries[cluster]) + index

    def blank(self) -> Any:
        """A value of the field's type as a fresh array of them holds it: zero, or empty."""
        return self.view._kind.holder() if self.view._kind is not None else None

    def read(self, offset: int, size: int, mask: Any) -> int:
        """Fill what the range lacks, and answer how many values were read."""
        read = 0
        for at in range(size):
            if not self.all_set and mask is not None and not mask[at]:
                continue
            if self.mask[offset + at]:
                continue
            entry = self._entry_at(self.first_cluster, self.first_index + offset + at)
            value = self.view.value_at(entry)
            _bulk_store(self.values, offset + at, value)
            self.mask[offset + at] = True
            read += 1
        if self.all_set:
            self.valid = self.size
        else:
            self.valid += read
        return read


def _bulk_store(buffer: Any, at: int, value: Any) -> None:
    """One value into the array a bulk read fills - or into the object the program lent it."""
    try:
        held = buffer[at]
    except (IndexError, KeyError):
        held = None
    if held is not None and hasattr(held, "assign") and not isinstance(value, (int, float, str)):
        held.assign(value)
        return
    buffer[at] = value


class _BulkPointer:
    """``void *``: the address of one value of a bulk read's array, and the values from it.

    C++ reads the values through the pointer, adds an offset to it, and compares two
    addresses; so this answers ``p[i]``, a range ``p[n:]`` that is the address ``n`` values
    along, and equality by the array and the place in it.
    """

    __slots__ = ("state", "offset")

    def __init__(self, state: _BulkState, offset: int) -> None:
        self.state, self.offset = state, offset

    def __repr__(self) -> str:
        return f"<bulk of {self.state.size - self.offset} values at {self.offset}>"

    def Get(self) -> Any:
        """``*p``: the value the pointer points at."""
        return self.state.values[self.offset]

    def __getitem__(self, at: Any) -> Any:
        if isinstance(at, slice):
            return _BulkPointer(self.state, self.offset + (at.start or 0))
        return self.state.values[self.offset + int(at)]

    def __setitem__(self, at: Any, value: Any) -> None:
        _bulk_store(self.state.values, self.offset + int(at), value)

    def at(self, at: Any) -> Any:
        index = int(at)
        if not 0 <= index < len(self.state.values) - self.offset:
            raise IndexError(f"{index} is past the {len(self.state.values) - self.offset} values")
        return self.state.values[self.offset + index]

    def size(self) -> int:
        """How many values the array holds from this address on."""
        return len(self.state.values) - self.offset

    def __add__(self, other: Any) -> Any:
        """``p + n``: the address ``n`` values along, as C++'s pointer arithmetic."""
        return _BulkPointer(self.state, self.offset + int(other))

    def __sub__(self, other: Any) -> Any:
        """``p - n``: the address ``n`` values back; ``p - q``: how many values apart."""
        if isinstance(other, _BulkPointer):
            return self.offset - other.offset
        return _BulkPointer(self.state, self.offset - int(other))

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, _BulkPointer):
            return self.state is other.state and self.offset == other.offset
        return bool(self.Get() == other)

    def __ne__(self, other: Any) -> bool:
        return not self.__eq__(other)


class RBulkValues:
    """``RFieldBase::RBulkValues``: a bulk of one field's values, and the mask of them.

    ``ReadBulk(firstIndex, mask, n)`` reads ``n`` values from the cluster-local index on,
    the ones ``mask`` asks for where the field's bulk honours it, and answers the address
    of the array's first value of that range; a value already read is not read again.
    """

    def __init__(self, other: Any = None) -> None:
        if other is None:
            raise RException(
                "an RBulkValues is made by RNTupleModel::CreateBulk or by a view's CreateBulk"
            )
        #: What the bulk holds - the one a moved bulk held, as ``std::move`` keeps it.
        self._state: _BulkState = other._state if isinstance(other, RBulkValues) else other

    def __repr__(self) -> str:
        return f"<RBulkValues of {self._state.size} values>"

    def ReadBulk(self, first: Any, mask: Any = None, size: Any = 0) -> Any:
        """``ReadBulk(firstIndex, mask, n)``: the address of the range's first value."""
        state = self._state
        cluster, index = _bulk_index(first)
        count = int(size)
        if not state.contains(cluster, index, count):
            state.reset(cluster, index, count)
        offset = index - state.first_index
        if state.valid != state.size:
            if state.values is None:
                state.reset(cluster, index, count)
            if state.valid != state.size:
                state.read(offset, count, mask)
        return _BulkPointer(state, offset)

    def AdoptBuffer(self, buffer: Any, capacity: Any) -> None:
        """``AdoptBuffer(buf, n)``: read into the program's own memory from now on."""
        self._state.adopt(buffer, int(capacity))


def _bulk_index(first: Any) -> tuple[int, int]:
    """The cluster and the index in it a bulk read starts at."""
    from .views import RNTupleLocalIndex

    if isinstance(first, RNTupleLocalIndex):
        return int(first.GetClusterId()), int(first.GetIndexInCluster())
    return 0, int(first)


def _bulk_all_set(kind: Any) -> bool:
    """Does this field's bulk read the whole range whatever the mask asks for?

    ROOT's ``kAllSet``: a field a ``ReadV`` of one column answers - a number, a size, and
    an array or a vector whose items are laid out in memory as the file keeps them. A
    collection of anything else, and a record that is not mapped, honour the mask.
    """
    if kind is None or kind.nullable or kind.choices or kind.bits:
        return False
    if kind.dtype is not None and not kind.vector:
        return True
    if kind.vector:
        return kind.dtype is not None
    if kind.item is not None:
        # A collection of values the file keeps as memory is read whole; one of anything
        # else - a string, a record that is not mapped, another collection - honours the mask.
        return _bulk_mappable(kind.item)
    return False


def _bulk_mappable(kind: Any) -> bool:
    """Is a value of this type the memory the file keeps - a bulk read's ``kAllSet`` items?"""
    if kind.nullable or kind.choices or kind.bits:
        return False
    if kind.dtype is not None and not kind.vector:
        return True
    return _bulk_mappable_items(kind)


def _bulk_mappable_items(kind: Any) -> bool:
    """Is a field of ``kind``, which is no number, made of values the file keeps as memory?"""
    if kind.array and kind.item is not None:
        return _bulk_mappable(kind.item)
    if kind.members is not None:
        return all(_bulk_mappable(one) for _, one in kind.members)
    return False


class _Selection(list[Any]):
    """``RColumnRepresentations::Selection_t``: a field's representations, one list each.

    A braced list of one representation - ``Selection_t{rep}`` - reaches this as a call with
    that representative, not with a list of it, so a representative given alone is the one
    item rather than an empty list of columns.
    """

    def __init__(self, representations: Any = ()) -> None:
        if isinstance(representations, RFieldBase.ColumnRepresentation_t):
            representations = [representations]
        super().__init__(RFieldBase.ColumnRepresentation_t(one) for one in representations)


class RFieldBase:
    """``ROOT::RFieldBase``: a field made from its C++ type's name, as ``Create`` makes one.

    ROOT builds whatever type name it is given, reading a dictionary to learn
    what a class is made of, so a field made by name is the field a templated
    ``MakeField<T>`` makes. xrdroot's entries hold the types whose layout is
    beyond doubt - a number, ``std::string``, ``std::vector`` of a number - and
    a class type, which becomes a record of the members its dictionary lists, so
    that ``AtlasLikeDataVector<CustomStruct>`` is the field ROOT writes for it.
    :func:`~.fields.field_type` refuses what is neither, in a sentence.
    """

    #: The traits ``GetTraits`` reports: what is known of a field's type without a value.
    kTraitTriviallyConstructible = 0x01
    kTraitTriviallyDestructible = 0x02
    kTraitMappable = 0x04
    kTraitTypeChecksum = 0x08
    kTraitInvalidField = 0x10
    kTraitEmulatedField = 0x20
    kTraitExtensible = 0x40
    kTraitSoACollection = 0x80
    #: Both of the traits a type with no constructor and no destructor has.
    kTraitTrivialType = kTraitTriviallyConstructible | kTraitTriviallyDestructible
    #: ``RFieldBase::RBulkValues``: the array a bulk read of this field hands out.
    RBulkValues = RBulkValues

    class ColumnRepresentation_t(list[int]):
        """Column codes, including a translated braced list of one element.

        ROOT's is a ``std::set<ENTupleColumnType>``: the columns one representation of a
        field is made of, in the order the field's own list gives them, which is what a
        macro compares against ``GetSerializationDefault()``.
        """

        def __init__(self, *codes: Any) -> None:
            values = codes[0] if len(codes) == 1 and isinstance(codes[0], Iterable) else codes
            super().__init__(values)

    class RColumnRepresentations:
        """``RFieldBase::RColumnRepresentations``: how a field's type may be stored.

        A field has one or more representations to write in - a float as a 32-bit column
        and as a 16-bit one, an integer split or whole - and possibly others it can only
        read: a 64-bit integer field reads a column of 32-bit integers, which no writer
        here produces. The first of the writing ones is the default, and the reading list
        is the writing list with the extra representations appended, as ROOT builds it.

        A field with no representation of its own - every field whose type the format keeps
        one way - holds a single empty representation on both lists, which is ROOT's own
        default and what its ``GetSerializationDefault()`` answers for a record.
        """

        #: ``Selection_t``: the representations a field may take, one list of columns each.
        Selection_t = _Selection

        def __init__(self, serialization: Any = None, deserialization: Any = ()) -> None:
            if serialization is None:
                self._writing, self._reading = _Selection([[]]), _Selection([[]])
                return
            self._writing = _Selection(serialization)
            self._reading = _Selection(list(serialization) + list(deserialization))

        def GetSerializationDefault(self) -> Any:
            """``GetSerializationDefault()``: the representation a writer uses unless told."""
            return self._writing[0]

        def GetSerializationTypes(self) -> Any:
            """``GetSerializationTypes()``: every representation a writer may use."""
            return self._writing

        def GetDeserializationTypes(self) -> Any:
            """``GetDeserializationTypes()``: those, and the ones only a reader takes."""
            return self._reading

    #: ``fPrincipalColumn``: the file column a reader reads this field's values from - what
    #: ``GetFirstElementIndex`` is asked of, and nothing for a field a model made itself or
    #: one the file keeps no column of - an empty class, or a record of them.
    _principal: Any = None
    #: The columns a reader found in the file, by qualified field name, which a walk of the
    #: field tree shares with every subfield it makes: a record keeps no column of its own,
    #: so ``fSubfields[0].GetFirstEntry()`` is how a macro asks where its values begin.
    _principals: dict[str, Any] | None = None

    #: ``fOnDiskId``: the field number the file gives this field, zero until told.
    _on_disk = -1

    def __init__(self, name: Any = "", type_name: Any = "", structure: Any = 0,
                 is_simple: bool = False) -> None:  # fmt: skip
        """``RFieldBase(name, typeName, structure, isSimple)``: what a field class of a
        program's own calls from its constructor.

        A class deriving from ROOT's field base itself rather than from ``RField<T>`` -
        ``ntuple_evolution_type``'s ``RNewStringField`` is one - constructs its values and
        says which columns they become, so what the base keeps is the name and the type name
        a file records of the field; the size, the alignment and the version are the
        deriving class's to answer. A type nothing here knows is kept by its name alone,
        as ROOT keeps the name its class declared.
        """
        self._walked: list[RField] | None = None
        self._children_of: list[RField] | None = None
        self._callbacks: list[Any] = []
        self._alias = ""
        self._name = str(name)
        self._description = ""
        self._parent = ""
        #: The type as the deriving class declared it, which a file records and a record of
        #: the class's members does not change: ``std::fancy_string`` stays that name.
        self._type_name = str(type_name)
        try:
            self._type = field_type(self._type_name)
        except UnsupportedFeatureError:
            self._type = FieldType(self._type_name, None, False)
        self._structure = int(structure or 0)
        self._is_simple = bool(is_simple)

    def GetFieldName(self) -> str:
        """``GetFieldName()``: the name the field was made with, as a macro's ``string_view``."""
        return MemberString(self._name)

    def GetQualifiedFieldName(self) -> str:
        """``GetQualifiedFieldName()``: the name from the top field down, dotted."""
        return f"{self._parent}.{self._name}" if self._parent else self._name

    def GetTypeName(self) -> str:
        """``GetTypeName()``: the type as ROOT's files keep it, which a class of a
        program's own passes to its constructor rather than reading off a dictionary."""
        return getattr(self, "_type_name", self._type.cxx)

    def kind(self) -> FieldType:
        """The type of this field's values, as the format's own description of it."""
        return self._type

    def GetFieldVersion(self) -> int:
        """``GetFieldVersion()``: the version of this field's *layout*, which a class of a
        program's own overrides and ROOT's base answers zero for."""
        return 0

    def GetTypeVersion(self) -> int:
        """``GetTypeVersion()``: the version of the C++ type the field holds, which a
        class of a program's own overrides and ROOT's base answers zero for."""
        return 0

    def Clone(self, name: Any) -> Any:
        """``Clone(newName)``: a copy of this field under another name.

        ROOT's base checks the name and leaves the copy to the class's ``CloneImpl``, which
        is the one call a field class of a program's own makes of itself: a writer clones
        every field of the model it is given, so the copy is how the model the program still
        holds stays the one it made.
        """
        _check_field_name(str(name))
        return self.CloneImpl(name)

    def CloneImpl(self, name: Any) -> Any:
        """``CloneImpl(newName)``: the copy the class's own makes, which every field class
        ROOT makes of itself declares - and a class that does not is refused here."""
        raise UnsupportedFeatureError(
            f"the field class {type(self).__name__} makes no copy of itself: ROOT's "
            "CloneImpl is what a field class implements, and a writer clones every field "
            "of the model it is given"
        )

    #: ``fDescription``: the free text a program may set on a field, empty until it does.
    _description = ""

    def GetDescription(self) -> str:
        """``GetDescription()``: the free text the field was given, empty by default."""
        return self._description

    GetFieldDescription = GetDescription

    def SetDescription(self, description: Any) -> None:
        """``SetDescription(text)``: the free text a file keeps beside the field's name."""
        self._description = str(description)

    def GetTypeAlias(self) -> str:
        """``GetTypeAlias()``: the type as the program wrote it where normalising changed
        what it names - ``SG::sgkey_t`` for ``std::uint32_t`` - and nothing where it did
        not, which is every field a program made out of fields rather than out of a name."""
        return ""

    def SetOnDiskId(self, field_id: Any) -> None:
        """``SetOnDiskId(id)``: the number the field has in the file, which a page source reads
        its columns by - a field a program made of its own has none until it is told one."""
        self._on_disk = int(field_id)

    def GetOnDiskId(self) -> int:
        """``GetOnDiskId()``: the field's number in the file, or nothing where it has none."""
        return int(self._on_disk)

    def GetParent(self) -> Any:
        """``GetParent()``: the record this field is a member of, and nothing at the top -
        where ROOT hands out the field zero, whose own parent is null."""
        return None

    def GetStructure(self) -> int:
        """``GetStructure()``: what this field's value is made of, as a file records it.

        A field class of a program's own says so in its constructor, and that answer is
        the one a file records; a field the kit made answers by what its type is.
        """
        from .descriptor import ENTupleStructure

        declared = int(getattr(self, "_structure", 0) or 0)
        if declared:
            return declared
        kind = self.kind()
        if kind.choices:
            return ENTupleStructure.kVariant
        if kind.collection:
            return ENTupleStructure.kCollection
        if kind.record:
            return ENTupleStructure.kRecord
        return ENTupleStructure.kPlain

    def GetNRepetitions(self) -> int:
        """``GetNRepetitions()``: how many values of this field one entry holds."""
        return int(self.kind().array_size) or 1

    def GetTypeChecksum(self) -> int:
        """``GetTypeChecksum()``: the checksum of the class the field's type is, and zero
        where the field is no class.

        A file tells two layouts of one class apart by the checksum the dictionary gives
        it, which is the trait ``kTraitTypeChecksum`` claims; a field of a number, of a
        string or of a container has no class behind it and answers nothing at all.
        """
        kind: Any = self.kind()
        if not _traits_of(kind) & self.kTraitTypeChecksum:
            return 0
        from ..core.reflection import TClass

        found = TClass.GetClass(kind.cxx)
        return 0 if found is None else int(found.GetCheckSum())

    def GetTraits(self) -> int:
        """``GetTraits()``: what is known of the field's type without reading a value.

        ROOT keeps the traits on the field, one bit each: a number is trivially made,
        trivially freed and mapped, so a write of it is the value's own bytes; a
        ``std::string`` is none of those, so it is appended a member at a time; a record
        holds what its members allow and no more, and an untyped one is extensible. The
        rules are ROOT 6.40's own, field class by field class (``RField.cxx``,
        ``RFieldMeta.cxx``, ``RFieldSequenceContainer.cxx``).
        """
        return _traits_of(self.kind())

    @property
    def fPrincipalColumn(self) -> Any:
        """``fPrincipalColumn``: the column a reader reads, as a macro dereferences it."""
        if self._principal is not None:
            return self._principal
        if self._principals is None:
            return None
        return self._principals.get(str(self.GetQualifiedFieldName()))

    def GetFirstEntry(self) -> int:
        """The entry at which this field's on-disk values begin.

        A field the file has always had begins at entry zero; one added to the schema
        partway through begins where it was added, and the entries before it read as its
        zeros. ROOT answers this from a field's principal column - the element index the
        column starts at, counted down to entries through the parents that repeat - which
        is what a macro reading a file's schema asks of it.
        """
        column = self.fPrincipalColumn
        if column is not None:
            return _entry_of_element(self, column.GetFirstElementIndex())
        under = self.fSubfields
        return int(under[0].GetFirstEntry()) if under else 0

    @property
    def fSubfields(self) -> list[Any]:
        """``fSubfields``: the fields under this one, as a macro walks them."""
        walk = getattr(self, "_subfields", None)
        return list(walk()) if walk is not None else []

    def AcceptVisitor(self, visitor: Any) -> None:
        """``AcceptVisitor(v)``: hand this field to the method the visitor has for its kind."""
        from .visitors import accept

        accept(visitor, self)

    def _walk(self) -> list[Any]:
        """Every field under this one, depth first: what a schema iterator hands out."""
        return self._subfields() if hasattr(self, "_subfields") else []

    def begin(self) -> RConstSchemaIterator:
        """``begin()``: the first field under this one, as ROOT's schema iterator walks."""
        return RConstSchemaIterator(self._walk())

    def end(self) -> RConstSchemaIterator:
        """``end()``: the place past the last field under this one."""
        walked = self._walk()
        return RConstSchemaIterator(walked, len(walked))

    def cbegin(self) -> RConstSchemaIterator:
        """``cbegin()``: the first field under this one, a const field's walk."""
        return self.begin()

    def cend(self) -> RConstSchemaIterator:
        """``cend()``: the place past the last field under this one."""
        return self.end()

    def _visitor_method(self) -> str:
        """The ``Visit*Field`` method of ROOT's visitor this field's kind is visited by."""
        return "VisitField"

    @staticmethod
    def Create(name: Any, type_name: Any, description: Any = "") -> RResult:
        """``Create(name, typeName)``: the field of that type, in an ``RResult``.

        The name is the one a macro wrote, which ROOT normalises before it builds the
        field - ``class CustomStruct``, ``signed``, ``SG::sgkey_t[2]`` - and the
        spelling it wrote, where normalising changed what it names, is kept as the
        field's alias.
        """
        _check_field_name(str(name))
        # Textual ROOT type declarations may include surplus closing angle brackets.
        excess = str(type_name).count(">") - str(type_name).count("<")
        written = str(type_name)
        if excess > 0 and written.rstrip().endswith(">" * excess):
            written = written.rstrip()[:-excess]
        try:
            spelled, alias = normalised_name(written), type_alias(written)
        except BadTemplateArgument as why:
            raise _RValueError(f"invalid type name {written!r}: {why}") from None
        return RResult(field_of(name, spelled, description, alias=alias))

    @staticmethod
    def Check(field_name: Any, type_name: Any) -> list[RCheckResult]:
        """``Check(name, typeName)``: what of that type no RNTuple field can hold, and why.

        ROOT builds the field with a create that hands back an invalid field instead of
        throwing, so that one question - is this type storable - answers with every
        reason it is not, rather than with the first one. The answer is empty for a type
        RNTuple can store, and a ``std::vector`` of a list for the walk's every finding.
        """
        _check_field_name(str(field_name))
        return [
            RCheckResult(name, spelled, why)
            for name, spelled, why in unstorable_fields(str(field_name), str(type_name))
        ]


class _TypeName:
    """Static RField<T>::TypeName keeps the compiler's spelling across dictionary loads."""

    def __init__(self, kind: Any) -> None:
        self.kind = kind

    def __getitem__(self, kind: Any) -> _TypeName:
        return _TypeName(kind)

    def __call__(self) -> str:
        from ..core.reflection import selected_names
        from ..stl import _spelled

        short, full = selected_names(_spelled(str(self.kind)))
        return full if full != short else field_type(self.kind).cxx


class RConstSchemaIterator:
    """``RFieldBase::RConstSchemaIterator``: a walk over a field's subtree, depth first.

    A macro steps it with ``++``, reads the field it stands at with ``itr->GetFieldName()``,
    and stops where ``cend()`` is. Here the field it stands at answers for the iterator, so
    that a call written against the iterator - as C++ writes it against the pointer - is a
    call on that field, and stepping is how many fields forward it has gone.
    """

    __slots__ = ("_at", "_fields")

    def __init__(self, fields: list[Any], at: int = 0) -> None:
        self._fields, self._at = fields, int(at)

    @property
    def value(self) -> Any:
        """``*itr``: the field the iterator stands at."""
        return self._fields[self._at]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._fields[self._at], name)

    def __add__(self, step: Any) -> RConstSchemaIterator:
        return RConstSchemaIterator(self._fields, self._at + int(step))

    def __sub__(self, step: Any) -> RConstSchemaIterator:
        return RConstSchemaIterator(self._fields, self._at - int(step))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RConstSchemaIterator):
            return NotImplemented
        return self._at == other._at and self._fields == other._fields

    def __ne__(self, other: object) -> bool:
        found = self.__eq__(other)
        return found if found is NotImplemented else not found

    def __hash__(self) -> int:
        return hash((self._at, len(self._fields)))

    def __repr__(self) -> str:
        return f"<RFieldBase::RConstSchemaIterator at {self._at} of {len(self._fields)}>"


class _FieldClass(type):
    """The class of ``RField<T>``: a field is an ``RField<T>`` when it holds a ``T``.

    ``RField[T]`` makes a class for the type each time it is named, and the fields
    a walk finds are made from the types the parent's holds, so whether a field is
    one - ``dynamic_cast<RField<double> *>(&field)`` - is a question of its type.
    """

    @property
    def TypeName(cls) -> _TypeName:
        return _TypeName(cls.__dict__.get("kind_name", "double"))

    def __instancecheck__(cls, obj: Any) -> bool:
        named = cls.__dict__.get("kind_name") if cls.__dict__.get("_typed") else None
        if named is None or not isinstance(obj, RField):
            return super().__instancecheck__(obj)
        try:
            return obj.kind().cxx == field_type(named).cxx
        except UnsupportedFeatureError:
            return False


class _TypeNames:
    """``RField<T>::TypeName()``, as a macro asks it: ``RField<float>::TypeName()``.

    ROOT's is a ``static constexpr`` of the field class, so the type is a template
    argument rather than an argument of a call: the translated macro subscripts this
    with the C++ type's name and calls what it gets back.
    """

    def __getitem__(self, kind: Any) -> Any:
        """The answer for one type: its name as ROOT's files keep it."""
        return lambda: normalised_name(kind)


class RField(RFieldBase, metaclass=_FieldClass):
    """``RField<T>``: a field's name and type, before a model holds it."""

    def __init__(
        self, name: Any, kind: Any = None, description: Any = "", parent: str = "",
        alias: str = "",
    ) -> None:
        self._walked: list[RField] | None = None
        self._children_of: list[RField] | None = None
        self._callbacks: list[Any] = []
        #: The spelling a macro wrote where normalising it changed what it names.
        self._alias = str(alias)
        if isinstance(name, RField):
            self._callbacks = name._callbacks.copy()
            self._name: str = name._name
            self._type: FieldType = name._type
            self._cardinality: bool = name._cardinality
            self._description: str = name._description
            self._parent: str = name._parent
            self._alias = str(alias) or name._alias
            return
        self._name = str(name)
        try:
            self._type = (
                kind if isinstance(kind, FieldType) else field_type(kind or self.kind_name)
            )
        except UnsupportedFeatureError as why:
            # ROOT's ``RFieldBase::Create`` answers an error rather than throwing, and every
            # way a program asks a field of a type name - ``Create``, ``MakeField<T>`` - goes
            # through ``Unwrap`` or the model, which throw ``ROOT::RException``. A type name
            # ROOT refuses is that exception, not a gap in what xrdroot can do.
            raise RException(str(why)) from None
        self._cardinality = str(kind or self.kind_name).startswith("ROOT::RNTupleCardinality<")
        self._description = str(description)
        #: The qualified name of the field this one is a subfield of; empty at the top.
        self._parent = parent

    #: The C++ type an ``RField<T>`` made by ``RField[T]`` is of.
    kind_name = "double"

    #: ``RField<T>::TypeName()``: the name of ``T`` as ROOT's files keep it.
    TypeName = _TypeNames()

    def __class_getitem__(cls, kind: Any) -> type:
        return _FieldClass(f"RField<{kind}>", (cls,), {"kind_name": str(kind), "_typed": True})

    def __repr__(self) -> str:
        return f"<RField {self.GetQualifiedFieldName()!r} of {self._type.cxx}>"

    def GetFieldName(self) -> str:
        return MemberString(self._name)

    def GetQualifiedFieldName(self) -> str:
        """The name from the top field down, dotted: ``myEvents.fPt._0``."""
        return f"{self._parent}.{self._name}" if self._parent else self._name

    def GetTypeName(self) -> str:
        """The type as ROOT's files keep it: ``std::int32_t`` for ``int``."""
        if getattr(self, "_cardinality", False) and not self._type.cxx.startswith(
            "ROOT::RNTupleCardinality<"
        ):
            return f"ROOT::RNTupleCardinality<{self._type.cxx}>"
        return self._type.cxx

    def GetTypeAlias(self) -> str:
        """``GetTypeAlias()``: the name a macro wrote where normalising it changed what
        it names - ``SG::sgkey_t`` for ``std::uint32_t`` - and nothing where it did not."""
        return self._alias

    def GetDescription(self) -> str:
        return self._description

    GetFieldDescription = GetDescription

    def GetValueSize(self) -> int:
        """``GetValueSize()``: the bytes one value of this field's type takes in memory."""
        return self._type.value_size

    def GetAlignment(self) -> int:
        """``GetAlignment()``: the alignment one value of this field's type needs."""
        return self._type.alignment

    def SetDescription(self, description: Any) -> None:
        self._description = str(description)

    def GetColumnRepresentations(self) -> RFieldBase.RColumnRepresentations:
        """``GetColumnRepresentations()``: how a field of this type may be stored.

        ROOT answers this from the field's C++ type and not from what the program told the
        field: a float may be written as a split 32-bit column, a plain one, a half, a
        truncated one and a quantised one, and it reads a 64-bit column as well. A record
        or a collection keeps ROOT's own empty representation, being no column of its own.
        """
        return _column_encodings(self.kind())

    def SetColumnRepresentatives(self, reps: Any) -> None:
        """``SetColumnRepresentatives``: override on-disk column encoding representatives.

        The representatives are the type's, not this field object's: a walk over a model
        makes a field for each subfield every time it is asked, and a clone of the model
        makes its own, so what was told to one of them has to be where the type keeps it -
        which is what makes ``SetColumnRepresentatives`` on ``v._0`` a change the clone of
        the model still answers. A representative the type has no encoding for is ROOT's
        own refusal, in ROOT's words, which is how a program learns a float is no bit.
        """
        encodings = self.GetColumnRepresentations()
        allowed = [tuple(sorted(one)) for one in encodings.GetSerializationTypes()]
        selected = []
        for given in _Selection(reps):
            wanted = tuple(sorted(int(code) for code in given))
            if wanted not in allowed:
                raise _RValueError("invalid column representative")
            selected.append(list(encodings.GetSerializationTypes()[allowed.index(wanted)]))
        if selected == [[ENTupleColumnType.kReal16]]:
            self._low_precision(LowPrecisionSpec.half(self._type.dtype))
        self._type.column_reps = selected

    def GetColumnRepresentatives(self) -> list[list[int]]:
        """``GetColumnRepresentatives``: the configured column encoding representatives.

        A field no program told anything about is stored in its type's default encoding,
        which is the first one a writer of that type may use - one split 32-bit column for
        an integer, one half for a ``SetHalfPrecision()`` float - so the answer is a list of
        one representation even where nothing was configured. ROOT's default of a type that
        keeps no column of its own is the single empty representation.
        """
        if not self._type.column_reps:
            return [list(self.GetColumnRepresentations().GetSerializationDefault())]
        return [list(group) for group in self._type.column_reps]

    def SetPrimaryColumnRepresentation(self, index: Any) -> None:
        """Which representative the field is written from now on.

        ROOT's ``RFieldRepresentationModifier::SetPrimaryColumnRepresentation(field, i)``
        points the field's *principal column* at representation ``i``; the writer then
        writes that representation live and the others suppressed, which is how one file
        holds a value stored two ways with a different one live in each cluster. A
        representation the field was never told to have is ROOT's own assertion failure
        here, in ROOT's words for what a program did wrong.
        """
        wanted = int(index)
        if not self._type.column_reps:
            raise _RValueError(
                f"field '{self.GetFieldName()}' has no column representatives to choose "
                "from: tell it SetColumnRepresentatives first"
            )
        if not 0 <= wanted < len(self._type.column_reps):
            raise _RValueError(
                f"invalid representation index {wanted} for field '{self.GetFieldName()}', "
                f"which has {len(self._type.column_reps)}"
            )
        self._type.primary_rep = wanted

    def GetPrimaryColumnRepresentation(self) -> int:
        """``GetPrimaryColumnRepresentation()``: which representative is written live."""
        return self._type.primary_rep

    @property
    def _column_reps(self) -> list[list[int]]:
        """The representatives the field's type is stored in, which every walk shares."""
        return self._type.column_reps

    @_column_reps.setter
    def _column_reps(self, given: Any) -> None:
        self._type.column_reps = [list(group) for group in given]

    def Clone(self, name: Any) -> RField:
        """``Clone(newName)``: a field of the same type under another name.

        ROOT's clone makes the copy a field is made with, so the new name is held to
        the naming rules a field's own is: a derived field cannot be named ``a.b``.
        """
        _check_field_name(str(name))
        made = RStreamerField(self, self._type) if self._type.streamed else RField(self)
        made._name = str(name)
        return made

    @typed
    def CreateObject(self, kind: Any) -> Any:
        """Construct independent storage using this field's actual type and initialisers."""
        untyped = str(kind) == "void"
        if kind is not None and not untyped and field_type(kind).cxx != self._type.cxx:
            raise RException(f"Cannot create a {kind} from a field of type {self._type.cxx}.")
        return _FieldObject(self._type.holder(), untyped)

    def CreateValue(self) -> RValue:
        return RValue(self, self._type.holder())

    def AddReadCallback(self, callback: Any) -> None:
        """Run callbacks in registration order after loading the field's value."""
        self._callbacks.append(callback)

    def kind(self) -> FieldType:
        return self._type

    def _child_fields(self) -> list[RField]:
        """The fields right under this one: a record's members, a vector's items, ``_0``,
        and nothing under the field of one value."""
        here = self.GetQualifiedFieldName()
        made = [field_of(name, kind, parent=here) for name, kind in _children(self._type)]
        for child in made:
            child._principals = self._principals
        return made

    def _own_children(self) -> list[RField]:
        """The fields right under this one, made once, as ROOT holds them.

        A field made from a type name spells its children out of that type, so making them
        a second time would hand out a second set: a program that tells one of them how it
        is stored and then reads the field again reads the one it told.
        """
        if self._children_of is None:
            self._children_of = self._child_fields()
        return self._children_of

    def _subfields(self) -> list[RField]:
        """Every field under this one, depth first: ROOT's ``RConstSchemaIterator``.

        ROOT's schema iterator walks a field's whole subtree in depth-first search order -
        the members of a class and what is under each, a vector's items among them - while
        ``GetConstSubfields`` hands out a field's own members and no more, which is what a
        program asks for a member by name through.
        """
        if self._walked is None:
            self._walked = []
            for child in self._own_children():
                self._walked += [child, *child._subfields()]
        return self._walked

    def GetMutableSubfields(self) -> list[RField]:
        """``GetMutableSubfields()``: the fields under this one, to be told how they are
        written - ROOT's direct members, a vector's items ``_0`` among them."""
        return self._own_children()

    def GetConstSubfields(self) -> list[RField]:
        """``GetConstSubfields()``: the fields right under this one.

        ROOT hands out a field's own members and nothing deeper - a record of a record's
        members answers one field per member - which is what a program walks to find a
        member by its name in the file's tree.
        """
        return self._own_children()

    def AcceptVisitor(self, visitor: Any) -> None:
        """``AcceptVisitor(v)``: hand this field to the method the visitor has for its kind."""
        from .visitors import accept

        accept(visitor, self)

    def _visitor_method(self) -> str:
        """The ``Visit*Field`` method of ROOT's field visitor this field's kind is visited by."""
        return _visitor_method(self._type)

    def __len__(self) -> int:
        return len(self._subfields())

    def __getitem__(self, index: int) -> RField:
        return self._subfields()[index]

    def __iter__(self) -> Iterator[RField]:
        return iter(self._subfields())

    def _low_precision(self, precision: LowPrecisionSpec) -> None:
        """Store this field in fewer bits than its type holds, as ROOT's columns do.

        Only a field holding one ``float`` or one ``double`` has a precision to give
        up - a vector's items are a field of their own, one lower, which a walk over
        the vector's field reaches.
        """
        if not _stores_one_float(self._type):
            raise UnsupportedFeatureError(
                f"the RNTuple field {self._name!r} is a {self._type.cxx}, and only a field "
                f"holding one float or one double has fewer bits to be stored in; a "
                f"vector's items are a field of their own, one lower"
            )
        self._type.precision = precision

    def SetHalfPrecision(self) -> None:
        """``SetHalfPrecision()``: an IEEE half, 16 bits where a float has 32.

        ROOT's own definition of it is ``SetColumnRepresentatives({{kReal16}})``, so a field
        told this is a field whose representative is the half-precision column - which is
        what a program reads back, and what a writer stores.
        """
        self.SetColumnRepresentatives([[ENTupleColumnType.kReal16]])

    def SetTruncated(self, bits: Any) -> None:
        """``SetTruncated(bits)``: the value's top ``bits``, every one below dropped."""
        self._low_precision(LowPrecisionSpec.truncated(int(bits), self._type.dtype))

    def SetDouble32(self) -> None:
        """``SetDouble32()``: a ``double`` stored in 32 bits, as the ``Double32_t`` typedef is.

        ROOT keeps the normalised name - the field is a ``double`` - and writes the
        typedef the macro asked for as the field's alias, which is what tells a reader
        the column holds a float's worth of it; a wrapper field around it then spells
        its own type with that alias, ``std::vector<Double32_t>``.
        """
        if self._type.cxx != "double":
            raise UnsupportedFeatureError(
                f"SetDouble32() is for a field of one double, and the RNTuple field "
                f"{self._name!r} is a {self._type.cxx}"
            )
        self._alias = "Double32_t"
        self._low_precision(LowPrecisionSpec.single(self._type.dtype))

    def SetQuantized(self, *args: Any) -> None:
        """``SetQuantized(low, high, bits)``: a step between ``low`` and ``high``.

        ROOT 6.40 spells this ``SetQuantized(min, max, nBits)``, replacing it with
        ``SetQuantized(nBits, {min, max})``; both are taken here.
        """
        low, high, bits = _quantized_arguments(args)
        self._low_precision(LowPrecisionSpec.quantized(bits, low, high, self._type.dtype))


class RRealField(RField, metaclass=_FieldClass):
    """``ROOT::RRealField<T>``: a field of one real number, which ``RField<T>`` already is.

    ROOT keeps a field of one ``float`` or one ``double`` in a class of its own so that a
    macro can cast the field to it -
    ``dynamic_cast<RRealField<float> &>(model.GetMutableField("pt"))`` - and tell the writer
    to keep fewer bits of the number. A field of one number is an
    ``RField`` here whatever the number is, so the cast is answered by the field's own
    type, as ``RField<float>`` is: the class names the template and holds no rules of its
    own.
    """


class RSimpleField(RField, metaclass=_FieldClass):
    """``ROOT::RSimpleField<T>``: a field of one plain value, its column a subclass's to name.

    ROOT's own fields of the built-in types derive from it - ``RField<float>`` is an
    ``RSimpleField<float>`` - and so does a program's field for a type of its own: it says
    how its column is stored and leaves the value, its size and its alignment to this
    class. A field of a trivial type is what C++ makes of it - made from any bit pattern
    and freed by doing nothing - which is the trait the class exists for.

    ``RSimpleField<T>(name, typeName)`` is how a derived field's constructor names itself;
    ``RSimpleField.Create`` is not here, since ROOT makes these fields of a type the
    program's own class names rather than of a spelling a file holds.
    """

    def __init__(self, name: Any, type_name: Any = None) -> None:
        from .descriptor import ENTupleStructure

        written = self.kind_name if type_name is None else str(type_name)
        RFieldBase.__init__(self, name, written, ENTupleStructure.kPlain, True)

    #: The C++ type an ``RSimpleField<T>`` made by ``RSimpleField[T]`` is of.
    kind_name = "double"

    def __class_getitem__(cls, kind: Any) -> type:
        """``RSimpleField<T>``: the class of ROOT's field of that type, made when asked."""
        return _FieldClass(
            f"RSimpleField<{kind}>", (cls,), {"kind_name": str(kind), "_typed": True}
        )

    def kind(self) -> FieldType:
        return self._type

    def GetTraits(self) -> int:
        """``GetTraits()``: a simple field's type is trivially made and trivially freed.

        ROOT's ``RSimpleField`` sets ``kTraitTrivialType`` in its constructor, whatever its
        column representations are; a subclass that knows more - a class's checksum, a
        mappable layout - adds to that itself.
        """
        return self.kTraitTrivialType

    def Clone(self, name: Any) -> RSimpleField:
        """``Clone(newName)``: a field of the same type under another name."""
        _check_field_name(str(name))
        made = RSimpleField(name, self._type.cxx)
        made._type = self._type
        made._alias = self._alias
        return made


def _column_count(kind: FieldType) -> int:
    """Count on-disk RNTuple columns required to store a field of type ``kind``."""
    if kind.choices:
        return 1 + sum(_column_count(choice) for choice in kind.choices)
    if kind.members is not None:
        return 2 if kind.streamed else sum(_column_count(member) for _, member in kind.members)
    if kind.item is not None:
        return (0 if kind.array_size else 1) + _column_count(kind.item)
    if kind.vector or kind.dtype is None:
        return 2
    return 1


class RStreamerField(RField):
    """A class written as a ROOT object record with a shared streamer dictionary."""

    def __init__(self, name: Any, kind: Any, description: Any = "", parent: str = "") -> None:
        from .fields import streamed_type

        held = kind if isinstance(kind, FieldType) else streamed_type(str(kind))
        super().__init__(name, held, description, parent)

    def GetStructure(self) -> int:
        """``GetStructure()``: a class's bytes, which is the streamer structure."""
        from .descriptor import ENTupleStructure

        return ENTupleStructure.kStreamer


def field_of(
    name: Any, kind: Any, description: Any = "", parent: str = "", alias: str = ""
) -> RField:
    made = RField(name, kind, description, parent, alias=alias)
    return RStreamerField(made, made.kind()) if made.kind().streamed else made


def _atomic_child(kind: FieldType) -> list[tuple[str, FieldType]]:
    """The sole ``_0`` subfield carrying an atomic field's underlying number."""
    if kind.leaf is not None:
        return [("_0", kind.leaf)]
    assert kind.dtype is not None
    return [("_0", FieldType(CXX[kind.dtype.name], kind.dtype, False))]


def _vector_child(kind: FieldType) -> list[tuple[str, FieldType]]:
    """The ``_0`` item subfield of a numeric vector, cached on ``kind.leaf``."""
    assert kind.dtype is not None, "a vector field here holds numbers"
    if kind.leaf is None:
        kind.leaf = FieldType(kind.cxx.partition("<")[2][:-1], kind.dtype, False)
    return [("_0", kind.leaf)]


def _children(kind: FieldType) -> list[tuple[str, FieldType]]:
    """The fields right under a field of ``kind``: a record's members, a set's or a map's
    item, a vector's items - whose type the vector keeps from then on, so that what
    they are told is what the vector is written with - or the number an atomic holds."""
    if kind.atomic:
        return _atomic_child(kind)
    if kind.choices:
        return [(f"_{index}", choice) for index, choice in enumerate(kind.choices)]
    if kind.members is not None:
        return list(kind.members)
    if kind.item is not None:
        return [("_0", kind.item)]
    if kind.vector:
        return _vector_child(kind)
    return []


#: ``ROOT::RFieldBase::kTraitTriviallyConstructible``: any bit pattern is a value of the type.
kTraitTriviallyConstructible = RFieldBase.kTraitTriviallyConstructible
#: ``ROOT::RFieldBase::kTraitTriviallyDestructible``: freeing the memory is the cleanup.
kTraitTriviallyDestructible = RFieldBase.kTraitTriviallyDestructible
#: ``ROOT::RFieldBase::kTraitMappable``: a fundamental type that maps as-is to one column.
kTraitMappable = RFieldBase.kTraitMappable
#: ``ROOT::RFieldBase::kTraitTypeChecksum``: the class's checksum is known, and kept.
kTraitTypeChecksum = RFieldBase.kTraitTypeChecksum
#: ``ROOT::RFieldBase::kTraitInvalidField``: the field stands for a type no dictionary has.
kTraitInvalidField = RFieldBase.kTraitInvalidField
#: ``ROOT::RFieldBase::kTraitEmulatedField``: a class rebuilt from what a file says.
kTraitEmulatedField = RFieldBase.kTraitEmulatedField
#: ``ROOT::RFieldBase::kTraitExtensible``: item fields can be attached once connected.
kTraitExtensible = RFieldBase.kTraitExtensible
#: ``ROOT::RFieldBase::kTraitSoACollection``: a collection in struct-of-arrays layout.
kTraitSoACollection = RFieldBase.kTraitSoACollection
#: ``ROOT::RFieldBase::kTraitTrivialType``: a type with no constructor or destructor.
kTraitTrivialType = RFieldBase.kTraitTrivialType

#: The ``Visit*Field`` method of ROOT's visitor each number type is visited by.
_NUMBER_VISITS = {
    "bool": "VisitBoolField",
    "std::byte": "VisitByteField",
    "char": "VisitCharField",
    "double": "VisitDoubleField",
    "float": "VisitFloatField",
    "std::int8_t": "VisitInt8Field",
    "std::int16_t": "VisitInt16Field",
    "std::int32_t": "VisitInt32Field",
    "std::int64_t": "VisitInt64Field",
    "std::uint8_t": "VisitUInt8Field",
    "std::uint16_t": "VisitUInt16Field",
    "std::uint32_t": "VisitUInt32Field",
    "std::uint64_t": "VisitUInt64Field",
}


def _scalar_visitor_method(kind: FieldType) -> str:
    """The ``Visit*Field`` method for a string, vector, record or fundamental field."""
    if kind.cxx == "std::string":
        return "VisitStringField"
    if kind.vector:
        return "VisitVectorBoolField" if kind.dtype == np.bool_ else "VisitVectorField"
    if kind.record:
        return "VisitRecordField"
    return _NUMBER_VISITS.get(kind.cxx, "VisitField")


def _visitor_method(kind: FieldType) -> str:
    """The ``Visit*Field`` method a field of ``kind`` is handed to, by what it holds."""
    if kind.choices:
        return "VisitVariantField"
    if kind.cxx.startswith("std::atomic<"):
        return "VisitAtomicField"
    if kind.cxx.startswith("ROOT::RNTupleCardinality<"):
        return "VisitCardinalityField"
    if kind.nullable:
        return "VisitNullableField"
    if kind.bits:
        return "VisitBitsetField"
    return _scalar_visitor_method(kind)


def _stores_one_float(kind: FieldType) -> bool:
    """Whether a field holds one float or one double - the only field with bits to give up."""
    if kind.vector or kind.record or kind.collection:
        return False
    return kind.dtype is not None and kind.dtype.name in ("float32", "float64")


def _quantized_arguments(given: tuple[Any, ...]) -> tuple[float, float, int]:
    """The range and the bits of a ``SetQuantized`` call, in either spelling ROOT has."""
    if len(given) == 3:
        low, high, bits = given
    elif len(given) == 2:
        bits, (low, high) = given
    else:
        raise TypeError(
            "SetQuantized takes the range and the bits - SetQuantized(min, max, nBits), or "
            "SetQuantized(nBits, (min, max))"
        )
    return float(low), float(high), int(bits)


class RFieldToken:
    """``ROOT::RFieldToken``: a top-level field found once by name, to be used without the name.

    ``GetToken(name)`` gives the field's place among the model's fields and the model's
    schema, so that an entry of a model with other fields refuses it; a clone of a model
    keeps its schema, which is how a token taken before a writer copies the model still
    binds the entries the writer's copy makes.
    """

    __slots__ = ("index", "schema")

    def __init__(self, index: int = -1, schema: int = 0) -> None:
        self.index, self.schema = index, schema

    def __repr__(self) -> str:
        return f"<RFieldToken {self.index} of schema {self.schema}>"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RFieldToken):
            return NotImplemented
        return (self.index, self.schema) == (other.index, other.schema)

    def __hash__(self) -> int:
        return hash((self.index, self.schema))


def _token(fields: Mapping[str, Any], name: Any, schema: int) -> RFieldToken:
    """The token of the top-level field ``name`` among ``fields``, or ROOT's refusal."""
    names = list(fields)
    if str(name) not in names:
        raise _RKeyError(f"invalid field name: {name}")
    return RFieldToken(names.index(str(name)), schema)


def _entry_of_element(field: Any, index: Any) -> int:
    """The entry an element of a field's column is, counted back through its parents.

    A collection's items repeat as many times as the entry holds of them, and a field under
    a collection or a variant has no entry of its own - every entry holds some of them.
    """
    from .descriptor import ENTupleStructure

    result = int(index)
    node: Any = field
    while node is not None:
        parent = node.GetParent()
        if parent is not None and parent.GetStructure() in (
            ENTupleStructure.kCollection,
            ENTupleStructure.kVariant,
        ):
            return 0
        result //= max(int(node.GetNRepetitions()), 1)
        node = parent
    return result


def _member_kind(kind: FieldType, name: str) -> FieldType:
    """The type of a record's member called ``name``, as the record's type lists it."""
    for member_name, member in kind.members or ():
        if member_name == name:
            return member
    raise _RKeyError(f"invalid field name: {name}; a {kind.cxx} has no such member")


def _member_value(value: Any, name: str, kind: FieldType) -> Any:
    """One member of a record's value: a ``std::pair``'s ``_0`` is its first value.

    A pair and a tuple are held as the values their members are, in the order their names
    number them, so ``_0`` is the first of them; a class's member is the attribute of that
    name, and a record held as a mapping is its key.
    """
    if isinstance(value, Mapping):
        return value[name]
    if kind.product and kind.members is not None:
        return list(value)[[member for member, _kind in kind.members].index(name)]
    return part(value, name)


def _stepped(value: Any, step: str, kind: FieldType) -> tuple[Any, FieldType]:
    """One step down a record's members: the member's value, and the type it is of."""
    return _member_value(value, step, kind), _member_kind(kind, step)


def _member_holder(value: Any, name: str, kind: FieldType) -> Any:
    """The holder of a record's member: the member itself for one held whole - a record, a
    vector, or a value of a pair - and otherwise a reference that stores through its owner."""
    member = _member_kind(kind, name)
    if isinstance(value, Mapping):
        return value[name]
    if member.record or member.vector or kind.product:
        return _member_value(value, name, kind)
    return AttrRef(value, name)


class REntry:
    """``REntry``: one value per field - the holders a fill reads and a read writes into.

    A field is named by its name, or by the :class:`RFieldToken` its model gave out.
    """

    def __init__(self, fields: dict[str, RField], schema: int = 0, *, bare: bool = False) -> None:
        self._values = {
            name: None if bare else _field_holder(field) for name, field in fields.items()
        }
        self._model_id = self._schema_id = schema
        self._fields = fields
        self._registered: dict[str, RField] = {}
        #: The registered subfields a program bound a pointer to, by qualified name: ROOT's
        #: ``BindRawPtr("record.member", ptr)`` re-points the member's value, and a read of
        #: it reads through the pointer the program gave.
        self._bound: dict[str, Any] = {}
        #: The schema of the model the entry was made from; tokens of another are refused.
        self._schema = schema

    def GetModelId(self) -> int:
        return self._model_id

    def GetSchemaId(self) -> int:
        return self._schema_id

    def HasField(self, name: Any) -> bool:
        return str(name) in self._values or str(name) in self._registered

    def GetTypeName(self, key: Any) -> str:
        self._held(key)
        name = self._name(key)
        return self._field(name).GetTypeName()

    def EmplaceNewValue(self, key: Any) -> None:
        self._held(key)
        name = self._name(key)
        self._rebind(name, self.kind(name).holder())

    def __iter__(self) -> Iterator[RValue]:
        return (RValue(self._fields[name], held) for name, held in self._values.items())

    def begin(self) -> RValue:
        """``begin()``: the entry's first value, as ``entry.begin()->GetField()`` reads it."""
        for value in self:
            return value
        raise RException("this entry has no field to begin at")

    def GetToken(self, name: Any) -> RFieldToken:
        """``GetToken(name)``: the field's token, which names it in this entry's schema."""
        return _token(self._values | self._registered, name, self._schema)

    def _name(self, key: Any) -> str:
        """The field a name or a token names; a token of another schema is ROOT's error."""
        if not isinstance(key, RFieldToken):
            return str(key)
        names = [*self._values, *self._registered]
        if key.schema != self._schema or not 0 <= key.index < len(names):
            raise RException("invalid token for this entry, make sure to use a token from a "
                               "model with the same schema as this entry.")  # fmt: skip
        return names[key.index]

    def _held(self, name: Any) -> Any:
        key = self._name(name)
        if key in self._bound:
            return self._bound[key]
        if key in self._registered:
            head, *path, member = key.split(".")
            parent, kind = self._values[head], self._fields[head].kind()
            if parent is None:  # a bare entry binds its values; it holds none of its own
                return None
            for step in path:
                parent, kind = _stepped(parent, step, kind)
            return _member_holder(parent, member, kind)
        if key not in self._values:
            raise _RKeyError(f"invalid field name: {name}; this entry has "
                             f"{', '.join(self._values) or 'no fields'}")  # fmt: skip
        return self._values[key]

    @typed
    def GetPtr(self, kind: Any, name: Any) -> Any:
        """``GetPtr<T>(name)``: the holder of the field's value in this entry."""
        self._check_type(kind, name)
        return self._held(name)

    def _check_type(self, kind: Any, name: Any) -> None:
        if kind is not None and str(kind) != "void":
            actual = self.GetTypeName(name)
            if field_type(kind).cxx != actual:
                raise RException(f"Field {name} has type {actual}, incompatible with {kind}.")

    @typed
    def BindValue(self, kind: Any, name: Any, value: Any) -> None:
        """``BindValue(name, ptr)``: the field's value is kept in ``ptr`` from now on."""
        self._check_type(kind, name)
        self._held(name)
        self._rebind(self._name(name), value)

    def _rebind(self, name: str, value: Any) -> None:
        if value is None:
            raise RException(f"Cannot bind a null pointer to field '{name}'.")
        if isinstance(value, RFieldPtr):
            self._check_type(value.kind.cxx, name)
        if isinstance(value, Cell):
            self._check_type(value.ctype, name)
        if name in self._registered:
            # A member reference - ``&record.member`` of an object the entry already holds -
            # is not kept: the object it points into is where a read goes anyway, and the
            # reference was taken before the object's member held anything.
            if not isinstance(value, (AttrRef, ItemRef)):
                self._bound[name] = value
            return
        self._values[name] = value

    def BindRawPtr(self, key: Any, pointer: Any) -> None:
        self.BindValue(key, pointer)

    def values(self) -> dict[str, Any]:
        """The holders, by field name, as a writer reads them."""
        return self._values

    def kind(self, name: str) -> FieldType:
        """The type of the field called ``name``, which says how its holder is filled."""
        return self._field(name).kind()

    def _field(self, name: str) -> RField:
        return self._fields[name] if name in self._fields else self._registered[name]

    def __getitem__(self, name: Any) -> Any:
        """``entry[name]``: the field's value - what PyROOT's ``GetPtr<T>(name)`` hands back."""
        held = self._held(name)
        return held.value if isinstance(held, (RFieldPtr, AttrRef, Cell, ItemRef)) else held

    def __setitem__(self, name: Any, value: Any) -> None:
        """``entry[name] = value``: the value into the holder, typed as the field is.

        The field's type decides what may be stored: a number for a number,
        a ``str`` for a ``std::string``, a sequence of numbers for a vector.
        Anything else is a ``TypeError``, as storing through a
        ``shared_ptr<T>`` of another type is in cppyy.
        """
        held, field = self._held(name), self._field(self._name(name))
        if field.kind().atomic:
            held.store(value)
        elif field.kind().product:
            _put_product(held, field.kind().value(value))
        elif field.kind().record:
            _put_members(held, field.kind(), _stored(field, value))
        elif field.kind().collection:
            _fill(held, field, value)
        elif isinstance(held, (RFieldPtr, AttrRef, Cell, ItemRef)):
            held.value = _stored(field, value)
        else:
            held.assign(value)


def _put_product(held: Any, value: Any) -> None:
    if isinstance(held, RFieldPtr):
        held.value = value
    else:
        held.first, held.second = value


def _put_members(held: Any, kind: FieldType, members: Mapping[str, Any]) -> None:
    """A record's holder given its members' values: a ``dict`` updated, an object's members set.

    A member that is itself a class, given as a mapping, is set member by member in the
    object the holder already has, as C++'s ``p->fPos = {...}`` sets the one it holds.
    """
    if isinstance(held, dict):
        held.update(members)
        return
    inner = dict(kind.members or ())
    for name, value in members.items():
        if is_base(name):  # a base class's members are the object's own
            _put_members(held, inner[name], inherited(value))
        elif isinstance(value, Mapping) and name in inner and inner[name].record:
            _put_members(getattr(held, name), inner[name], value)
        else:
            setattr(held, name, value)


def _stored(field: RField, value: Any) -> Any:
    """``value`` as the field's own type, or a ``TypeError`` naming both."""
    kind = field.kind()
    where = f"the RNTuple field {field.GetFieldName()!r} is a {field.GetTypeName()}"
    if kind.choices or kind.nullable:
        return kind.value(value)
    if kind.record:
        if not isinstance(value, Mapping):
            raise TypeError(f"{where}, so it holds a dict of its members, not a "
                            f"{type(value).__name__}")  # fmt: skip
        return dict(value)
    if kind.bits:
        return _bitset_value(kind.bits, value)
    return _stored_scalar(kind, value, where)


def _stored_scalar(kind: FieldType, value: Any, where: str) -> Any:
    if kind.dtype is None:
        if not isinstance(value, str):
            raise TypeError(f"{where}, so it holds a str, not a {type(value).__name__}")
        return str(value)
    whole = isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))
    if not (whole or isinstance(value, (float, np.floating))):
        raise TypeError(f"{where}, so it holds a number, not a {type(value).__name__}")
    return kind.dtype.type(value).item()


def _fill(held: Any, field: RField, value: Any) -> None:
    """A set's, a map's or a vector of a class's holder given the items an entry is to hold.

    C++ has no assignment of a list to a container either, so an entry is filled
    the way a macro fills one: what the holder held is cleared, then an item is
    inserted - for a map a key, and the value kept with it - or, to a vector, pushed
    back: an object of the class, made from its members where those are given.
    """
    kind = field.kind()
    assert kind.item is not None
    where = f"the RNTuple field {field.GetFieldName()!r} is a {field.GetTypeName()}"
    if not isinstance(value, Iterable) or isinstance(value, (str, bytes)):
        raise TypeError(f"{where}, so it holds the items of a list, not a {type(value).__name__}")
    pairs = value.items() if isinstance(value, Mapping) else value
    held.clear()
    for item in pairs:
        _put_item(held, kind, item)


def _needs_item_conversion(item_kind: FieldType, item: Any) -> bool:
    """Whether an item pushed onto a vector-like holder must be wrapped as ``item_kind``."""
    return (
        item_kind.product
        or bool(item_kind.bits)
        or isinstance(item, Mapping)
        or bool(item_kind.choices)
        or item_kind.collection
    )


def _put_mapped_item(held: Any, kind: FieldType, item: Any) -> None:
    """Insert one ``(key, value)`` pair into a map or multimap holder."""
    assert kind.item is not None
    key, kept = item
    (_, key_kind), (_, value_kind) = kind.item.members or ()
    pair = (key_kind.value(key), value_kind.value(kept))
    if kind.multi:  # a key may come more than once: the pair is inserted
        held.insert(pair)
    else:
        held[pair[0]] = pair[1]


def _put_item(held: Any, kind: FieldType, item: Any) -> None:
    """One item into a container: pushed back onto a vector - an object of its class, made
    from its members when those are given - inserted into a set, or for a map a key and
    the value kept with it.

    Whether the items are a map's is the *field's* to say, not the holder's: every holder
    here can be assigned into by a position, so a set of a class's objects would otherwise
    be read as a key with a value. A map's value is made a value of its own type too, since
    a record's row is its members' values and what the map keeps is the object C++ has.
    """
    assert kind.item is not None
    if is_vector(kind.cxx) or not str(kind.cxx):
        # A structural collection - one a file names no type for - is held as the list its
        # records are read into, so it is filled as a vector is: what its holder can take.
        value = kind.item.value(item) if _needs_item_conversion(kind.item, item) else item
        held.push_back(value)
    elif not kind.mapped:  # a set: the element itself, made a value of its own type
        held.insert(kind.item.value(item) if kind.item.record else item)
    else:
        _put_mapped_item(held, kind, item)


def _bitset_value(size: int, value: Any) -> Any:
    """A ``std::bitset`` of ``size`` bits from a number, or from another bitset's bits."""
    handed = getattr(value, "to_ulong", None)
    return std.bitset[size](value if handed is None else handed())


class RRawPtrWriteEntry(REntry):
    """``ROOT::Detail::RRawPtrWriteEntry``: an entry a fill reads through pointers bound to it.

    A framework keeps its values where it likes and binds each field to one,
    ``BindRawPtr(token, &value)``, before every fill; what is bound is read when the
    entry is filled - the value a cell or a member reference holds then, or the object
    itself. Until a field is bound it holds its type's zero.
    """


class RValue:
    """One of an entry's values, as iterating the entry gives it: the field, and its holder."""

    def __init__(self, field: RField, held: Any) -> None:
        self._field, self._held = field, held

    def GetField(self) -> RField:
        return self._field

    @typed
    def GetPtr(self, kind: Any) -> Any:
        if kind is not None and str(kind) != "void":
            if field_type(kind).cxx != self._field.GetTypeName():
                raise RException(f"Cannot access a {self._field.GetTypeName()} as {kind}.")
        return self._held

    @typed
    def GetRef(self, kind: Any) -> Any:
        held = self.GetPtr[kind]()
        return held.value if isinstance(held, RFieldPtr) else held

    def EmplaceNew(self) -> None:
        self._held = self._field.kind().holder()


class _Projection:
    """A projected field, and the field each of its fields reads its values from.

    ``sources`` maps the projected field's qualified name - and every subfield's - to
    the qualified name of the field whose values it shows, the answer the mapping
    function gave for it.
    """

    __slots__ = ("field", "sources")

    def __init__(self, field: RField, sources: dict[str, str]) -> None:
        #: The projected field itself, made from the field it projects.
        self.field: RField = field
        self.sources = sources

    def __repr__(self) -> str:
        return f"<projection of {self.field.GetFieldName()!r} onto {self.sources}>"

    def source_of_top(self) -> str:
        """The source the writer records for the projected field itself: for a vector,
        the items under its source, which is what the file's field is made from.

        A vector is asked about by its type's name rather than by the kind's own ``vector``
        flag: a vector of numbers *is* a field of them, but a vector of anything else - a
        class, a string, another collection - is a collection over its items, and the
        writer makes the projection from the items either way. ROOT's own model maps the
        projected field onto its source's items for both.
        """
        name = self.field.GetQualifiedFieldName()
        if is_vector(self.field.kind().cxx):
            return self.sources[f"{name}._0"]
        return self.sources[name]


def _warn_projection_representation(field: RField) -> None:
    """ROOT's word about a projected field that was told how its values are stored.

    A projected field has no column of its own - it reads the columns of the field it
    projects - so a low-precision spelling it was given changes nothing, and ROOT says so
    where the field is added rather than leaving a reader to wonder why the file's column
    type is not the one the model asked for.
    """
    told = [sub for sub in _tree(field) if sub.kind().precision is not None]
    if not told:
        return
    from ..core.messages import message

    into = [sub.GetQualifiedFieldName() for sub in told]
    message(
        "Warning",
        "[RProjectedFields]",
        f"setting a column representation on a projected field has no effect: "
        f"{', '.join(into)} reads the columns of the field it projects, so it is stored "
        "as that field is",
    )


def _source_of(mapping: Any, field: Any) -> str:
    """What the mapping answers for a projected field: the qualified name it reads from.

    ROOT asks the mapping once for the field and once for each of its subfields, so a
    projected ``std::vector<float>`` names the source vector for itself and the source
    vector's items for its ``_0``.
    """
    return str(mapping(field.GetQualifiedFieldName()))


def _dictionary_knows(cxx: str) -> bool:
    """Whether the dictionary describes a class, so that a field of it knows its layout."""
    from ..core.reflection import TClass

    try:
        return TClass.GetClass(cxx) is not None
    except Exception:  # a dictionary xrdroot cannot read describes nothing
        return False


def _tree(field: Any) -> list[Any]:
    """A field and every field under it, depth first, as a projection maps them."""
    return [field, *field._subfields()]


def _field_holder(field: Any) -> Any:
    """A fresh value for an entry of a field: what C++ holds before anything is filled in.

    A field the program composed out of fields - a record of them, a vector of such a
    record - has no class name for the stand-ins to build, so its holder is what the items
    it is made of hold: a record of fields is a mapping by member name, and a collection of
    an item with no type name at all, or of one a file's description rebuilt because no
    dictionary declared it, is a list - the shape cppstd has no stand-in for, so it is the
    list that answers the calls a macro makes of a vector of them.
    """
    kind = field.kind()
    if kind.item is not None and (not kind.item.cxx or _emulated(kind.item)):
        return _ListHolder()
    return kind.holder()


def _members_of(field: Any) -> list[Any]:
    """The field objects right under one, as a record or a wrapper field holds them.

    A field made from a type name spells its children out of that type, so walking it makes
    fresh fields each time; a record or a wrapper a program made holds the very fields it
    was given, which is what a dotted name looks a member up through and what a model
    updater adds a member to.
    """
    held = getattr(field, "_items", None)
    if held is not None:
        return list(held)
    items = getattr(field, "_item_fields", None)
    if items is not None:
        return list(items())
    return list(field.GetSubFields()) if hasattr(field, "GetSubFields") else []


def _walk_of(field: Any) -> list[Any]:
    """Every field under one, depth first: the children its type spells, or the ones it holds."""
    walk = getattr(field, "_subfields", None)
    return list(walk()) if walk is not None else []


def _named_member(field: Any, wanted: str) -> Any:
    """A member of a field, by dotted name, walked through the fields the field holds.

    ``v._0.r4`` is a record a program made inside a collection inside nothing the field's
    type names, so the walk goes through the member objects rather than through a spelling.
    """
    head, _, tail = wanted.partition(".")
    for item in _members_of(field):
        if item.GetFieldName() != head:
            continue
        found = _named_member(item, tail) if tail else item
        if found is not None:
            return found
    return None


def _holder(fields: Any, wanted: Any) -> Any:
    """The field of a walk that holds ``wanted`` as a member, and nothing if none does."""
    for field in fields:
        for item in _members_of(field):
            if item is wanted:
                return field
            found = _holder([item], wanted)
            if found is not None:
                return found
    return None


def _check_projection_nesting(field: Any, sources: dict[str, str]) -> None:
    """Every projected subfield must map to a field within its parent's source field."""
    for sub in field._subfields():
        where = sub.GetQualifiedFieldName()
        parent = where.rpartition(".")[0]
        parent_source = sources.get(parent)
        child_source = sources.get(where, "")
        if parent_source and not child_source.startswith(parent_source + "."):
            raise RException(
                f"field mapping structure mismatch: {where} must map to a field within "
                f"{parent_source}, not {child_source}"
            )


def _check_projection(model: Any, where: str, source: str, wanted: FieldType) -> None:
    """ROOT's refusals for a mapping: a field that is not there, one that is a projection
    already, the projected field itself, and one whose type or structure does not fit."""
    if source == where:
        raise RException(f"projection of itself: the field {where} is projected onto {source}")
    if source in model._projected:
        raise RException(
            f"projection of an already projected field: {source} is a projection, and a "
            "projection reads a field the model holds"
        )
    if not model._has_field(source):
        raise RException(f"no such field: {source}, which the projection of {where} reads from")
    _check_projection_types(where, source, wanted, model.GetField(source).kind())


def _check_projection_types(where: str, source: str, wanted: FieldType, found: FieldType) -> None:
    """A projection shows the same type as the field it reads: a vector of a vector's
    items, or the very type - never a scalar where a vector is, nor ``int`` for a float."""
    if wanted.cxx.startswith(CARDINALITY):
        # A cardinality shows a collection's length, so what it reads is the collection.
        if not (found.vector or found.collection):
            raise RException(
                f"field mapping structural mismatch: {where} is a {wanted.cxx} and {source} "
                f"is a {found.cxx}, whose cardinality cannot be projected onto a non-collection"
            )
        return
    if wanted.vector:
        # A projected vector shows a collection's items, so the field it reads must be a
        # collection of its own; the items are compared one field lower, as ``_0``.
        if not (found.vector or found.collection):
            raise RException(
                f"field mapping structural mismatch: {where} is a {wanted.cxx} and {source} "
                f"is a {found.cxx}, which a vector cannot be projected onto"
            )
        return
    if wanted.cxx != found.cxx:
        raise RException(
            f"field mapping type mismatch: {where} is a {wanted.cxx} and {source} is a "
            f"{found.cxx}, and a projection shows the field it reads"
        )


def _under_collection(model: Any, name: str) -> str:
    """The collection or fixed-size array ``name`` lies in, or nothing where it lies in none.

    A field's dotted name is its parents': an item of a vector, ``nnlo._0``, lies in the
    collection ``nnlo``, and a member of a fixed-size array, ``lorentz._0``, in ``lorentz``.
    """
    above = name.rpartition(".")[0]
    while above:
        try:
            kind = model.GetField(above).kind()
        except KeyError:
            return ""
        if kind.vector or kind.collection or kind.array:
            return above
        above = above.rpartition(".")[0]
    return ""


def _check_projection_kinds(model: Any, field: RField, sources: dict[str, str]) -> None:
    """ROOT's refusals for the kinds of field a projection cannot show, or read from.

    ``AddProjectedField`` documents them: a projection of a field holding a ``std::variant``
    or of a fixed-size array is unsupported; and a collection shows another collection's
    items only where what it reads is the whole collection, since a collection of
    collections projected onto one of scalars would show a nesting the file does not have.
    """
    kind = field.kind()
    where = field.GetQualifiedFieldName()
    if kind.choices:
        raise RException(
            f"unsupported field mapping of {where}: a projection shows one field, and a "
            f"{kind.cxx} holds an alternative at a time, which ROOT cannot project"
        )
    if kind.vector or kind.collection:
        source = sources[where]
        inside = _under_collection(model, source)
        if inside:
            raise RException(
                f"field mapping structure mismatch: {source} is a field under the collection "
                f"{inside}, so {where} would show a collection of its items where the file "
                "holds a collection of collections"
            )
    for sub in _tree(field):
        source = sources[sub.GetQualifiedFieldName()]
        inside = _under_collection(model, source)
        if inside and model.GetField(inside).kind().array:
            raise RException(
                f"unsupported field mapping of {source}: a projection of the fixed-size "
                f"array {inside} is unsupported, since its members are one value of it"
            )


class RNTupleModel:
    """``ROOT::RNTupleModel``: the fields, in order, and - unless it is bare - a default entry."""

    def __init__(self, bare: bool = False) -> None:
        self._fields: dict[str, RField] = {}
        self._registered: dict[str, RField] = {}
        #: The projected fields, by name: a field whose values another field already holds.
        self._projected: dict[str, _Projection] = {}
        self._model_id = self._schema_id = self._schema = next(_SCHEMAS)
        self._entry: REntry | None = None if bare else REntry({}, self._schema)
        self._frozen = False
        #: Whether the model is past its end: frozen, then let go, and never again changed.
        self._expired = False
        #: Whether an ``RNTupleModelUpdater`` is between ``BeginUpdate`` and ``CommitUpdate``:
        #: the model is unfrozen for the fields it grows, and no entry can be made from it.
        self._updating = False
        self._description = ""
        #: The reader that holds this model, whose pages a bulk read reads from.
        self._bulk_source: Any = None

    @staticmethod
    def Create() -> RNTupleModel:
        return RNTupleModel()

    @staticmethod
    def CreateBare() -> RNTupleModel:
        """``CreateBare()``: a model with no default entry; fills bring their own."""
        return RNTupleModel(bare=True)

    def __repr__(self) -> str:
        return f"<RNTupleModel of {', '.join(self._fields) or 'no fields'}>"

    @typed
    def MakeField(self, kind: Any, name: Any, description: Any = "") -> Any:
        """``MakeField<T>(name)``: a new field, and the holder of its value in the default entry."""
        return self._made_field(kind, name, description)

    def _made_field(self, kind: Any, name: Any, description: Any = "") -> Any:
        """``MakeField``'s work, for a caller that already knows the type it wants - the
        model updater, whose ``MakeField<T>`` is the model's own."""
        field = field_of(name, kind, description)
        self.AddField(field)
        return None if self._entry is None else self._entry.GetPtr(field.GetFieldName())

    def AddField(self, field: RField) -> None:
        """``AddField``: a field made apart - an ``RField`` or a clone of another model's."""
        name = self._new_name(field)
        self._fields[name] = field
        if self._entry is not None:
            self._entry._values[name] = _field_holder(field)
            self._entry._fields = self._fields

    def _new_name(self, field: RField) -> str:
        if field is None:
            raise RException("Cannot add a null field to an RNTuple model.")
        name = field.GetFieldName()
        self._check_mutable()
        _check_field_name(name)
        if name in self._fields or name in self._projected:
            raise _RValueError(f"field name '{name}' already exists in NTuple model")
        return name

    def GetField(self, name: Any) -> RField:
        wanted = str(name)
        if not wanted:
            raise _RKeyError("invalid field: ''")
        found = self._fields.get(wanted)
        if found is not None:
            return found
        if wanted in self._projected:
            return self._projected[wanted].field
        under: RField | None = self._nested(wanted)
        if under is None:
            raise _RKeyError(f"invalid field: {name}")
        return under

    def _nested(self, wanted: str) -> Any:
        """A field under a top-level one, by dotted name, and nothing if it is not there.

        The name walks the fields a top-level field's own type spells - ``myEvents.fPt`` -
        and, for a record or a wrapper a program made itself, the member fields it holds:
        ``v._0`` is the item record of a vector the program made, whose type names nothing.
        """
        head, sep, tail = wanted.partition(".")
        if not sep:
            return None
        held = [self._fields.get(head)]
        projection = self._projected.get(head)
        held.append(None if projection is None else projection.field)
        for field in held:
            if field is None:
                continue
            for sub in _walk_of(field):
                if sub.GetQualifiedFieldName() == wanted:
                    return sub
            found = _named_member(field, tail)
            if found is not None:
                return found
        return None

    def _extend_record(self, parent: Any, field: Any) -> None:
        """``AddField(field, parent)``: a member added to an untyped record of the model.

        A record made of fields alone has no class behind it, so its layout is the fields it
        holds: a member added to it mid-file makes it a wider record, which is what a model
        updater's late extension is for. The checks, and their order, are ROOT's own
        (``RNTupleModelChangeset::GetParentRecordField``): a bare model first, then the
        field the member joins, then what that field is and what holds it.
        """
        record = self._record_to_extend(str(parent))
        record.AddItem(field)

    def _record_to_extend(self, parent: str) -> RRecordField:
        """The untyped record a member joins, or ROOT's refusal to find one."""
        if not self.IsBare():
            raise RException(
                "invalid attempt to late-model-extend an untyped record of a non-bare model"
            )
        record = self.GetMutableField(parent)
        if not isinstance(record, RRecordField) or record.GetTypeName():
            raise RException(
                f"invalid attempt to extend a field that is not an untyped record: {parent}"
            )
        above = _holder(self._fields.values(), record)
        while above is not None:
            if not isinstance(above, RRecordField):
                raise RException(
                    "invalid attempt to extend an untyped record that has a non-record "
                    f"parent: {parent}"
                )
            above = _holder(self._fields.values(), above)
        return record

    def AddProjectedField(self, field: Any, mapping: Any) -> RResult:
        """``AddProjectedField(field, mapping)``: a field whose values another field holds.

        ``mapping`` is called with the projected field's qualified name, and with each of
        its subfields', and answers the qualified name of the field the values are read
        from: ``[](const auto &name) { return "met"; }`` projects onto ``met``, and a
        projected ``std::vector<float>`` maps its own name onto the source vector and
        ``alias._0`` onto the vector's items. The source is a field the model already
        has - a projected field's source is never another projection, and never itself -
        and it holds the same type, or for a collection the same items. A projected
        field has no column of its own: the writer records which field it reads.
        """
        self._check_mutable()
        if field is None:
            raise RException("Cannot add a null field to an RNTuple model.")
        name = field.GetFieldName()
        _check_field_name(name)
        if name in self._fields or name in self._projected:
            raise _RValueError(f"field name '{name}' already exists in NTuple model")
        projection = _Projection(field, self._mapped(field, mapping))
        _warn_projection_representation(field)
        self._projected[name] = projection
        return RResult(None)

    def _mapped(self, field: Any, mapping: Any) -> dict[str, str]:
        """Every source name the mapping gives, checked against the fields the model has."""
        sources = {field.GetQualifiedFieldName(): _source_of(mapping, field)}
        for sub in field._subfields():
            sources[sub.GetQualifiedFieldName()] = _source_of(mapping, sub)
        _check_projection_kinds(self, field, sources)
        _check_projection_nesting(field, sources)
        for wanted in _tree(field):
            where = wanted.GetQualifiedFieldName()
            _check_projection(self, where, sources[where], wanted.kind())
        return sources

    def _has_field(self, name: str) -> bool:
        """Whether a qualified name is a field the model holds - one of its own, or a
        projected field's."""
        try:
            self.GetField(name)
        except KeyError:
            return False
        return True

    def _check_mutable(self) -> None:
        """ROOT's refusal to change a model a writer or a reader holds, or one let go."""
        if self._expired:
            raise RException(
                "invalid attempt to modify expired model: it was expired by its writer, "
                "and nothing can be added to it again"
            )
        if self._frozen:
            raise RException(
                "invalid attempt to modify frozen model: a model a writer or a reader "
                "holds has the fields it was given"
            )

    def projected(self) -> dict[str, _Projection]:
        """The projected fields, by name, as a writer records them in the file."""
        return self._projected

    def GetConstField(self, name: Any) -> RField:
        """``GetConstField(name)``: look up a top-level or nested field by qualified name."""
        return self.GetField(name)

    def GetMutableField(self, name: Any) -> RField:
        """``GetMutableField(name)``: look up a field while the model is unfrozen."""
        self._check_mutable()
        return self.GetField(name)

    def GetConstFieldZero(self) -> RFieldZero:
        """``GetConstFieldZero()``: root container field holding every top-level field."""
        zero = RFieldZero()
        for field in self._fields.values():
            zero._children[field.GetFieldName()] = field
        return zero

    def GetMutableFieldZero(self) -> RFieldZero:
        """``GetMutableFieldZero()``: mutable root field, refused once the model is frozen."""
        self._check_mutable()
        return self.GetConstFieldZero()

    def GetFieldNames(self) -> list[str]:
        return list(self._fields)

    def GetToken(self, name: Any) -> RFieldToken:
        """``GetToken(name)``: a top-level field's token, which binds an entry's value faster
        than its name - in this model, its clones, and the entries any of them make."""
        return _token(self._fields | self._registered, name, self._schema)

    def RegisterSubfield(self, name: Any) -> None:
        """Expose a record member through the same storage as its enclosing field.

        A registered member is read and written through its top-level field's value, so
        only a member of a record can be one: a name that is a top-level field's, one
        registered already, one the model does not hold, and one under a collection, a
        fixed-sized array or a ``std::variant`` are each refused in ROOT's own sentence,
        in ROOT's order - before the frozen model is, since a name that is no member is
        no member of a frozen model either.
        """
        key = str(name)
        if not key:
            raise RException("no field name provided")
        if key in self._fields:
            raise RException(f'cannot register top-level field "{key}" as a subfield')
        if key in self._registered:
            raise RException(f'subfield "{key}" already registered')
        self._check_mutable()
        field = self._subfield_or_refusal(key)
        self._require_registrable(field)
        self._registered[key] = field
        if self._entry is not None:
            self._entry._registered = self._registered

    def _subfield_or_refusal(self, key: str) -> RField:
        """The field a qualified name walks to, or ROOT's refusal to find one."""
        try:
            return self.GetField(key)
        except KeyError:
            raise RException(f'could not find subfield "{key}" in model') from None

    def _require_registrable(self, field: RField) -> None:
        """ROOT's refusals of a name that is no record member, or is under a collection."""
        key = str(field.GetQualifiedFieldName())
        parent = field._parent
        if not parent or not self.GetField(parent).kind().record:
            raise RException(f"'{key}' is not a record member")
        while parent:
            above = self.GetField(parent)
            kind = above.kind()
            if kind.collection or kind.array or kind.choices:
                raise RException(
                    "registering a subfield as part of a collection, fixed-sized array "
                    "or std::variant is not supported"
                )
            parent = above._parent

    def fields(self) -> dict[str, RField]:
        return self._fields

    def GetDefaultEntry(self) -> REntry:
        if self._entry is None:
            raise RException("invalid attempt to use default entry of bare model: a bare "
                               "model's fills each bring an entry, CreateEntry()'s")  # fmt: skip
        return self._entry

    def CreateEntry(self) -> REntry:
        """``CreateEntry()``: an entry of fresh values, one per field."""
        from ..core.troot import gInterpreter

        self._check_live()
        if self._updating:
            raise RException(
                "invalid attempt to create entry from unfrozen model: a model being "
                "extended by an RNTupleModelUpdater makes no entry until CommitUpdate()"
            )
        if not self._frozen and gInterpreter.GetCurrentMacroName():
            raise RException("invalid attempt to create entry from unfrozen model")
        return self._identify(REntry(self._fields, self._schema))

    def CreateBareEntry(self) -> REntry:
        """A frozen model can bind external addresses without allocating field holders."""
        self._check_live()
        return self._identify(REntry(self._fields, self._schema, bare=self._frozen))

    def CreateBulk(self, name: Any) -> Any:
        """``CreateBulk(name)``: a top-level field's values read a range at a time.

        The values come from the pages of the file the model's reader opened, so a bulk is
        a model's to make only while a reader holds it: a writer's model, which no page
        source made, has nothing to read a range from.
        """
        self._check_live()
        key = str(name)
        if key not in self._fields and key not in self._projected:
            raise _RKeyError(f"invalid field name: {name}")
        ref = self._bulk_source
        source = ref() if callable(ref) else ref
        if source is None:
            raise UnsupportedFeatureError(
                f"the bulk values of {key!r} are read from a file, and this model has no "
                f"reader: make the bulk from the model of an RNTupleReader, or call "
                f"CreateBulk() on the field's view, reader->GetView<T>(name).CreateBulk()"
            )
        kind = self.GetField(key).kind()
        return RBulkValues(_BulkState(source._bulk_view(key, kind), _bulk_all_set(kind),
                                      source._bulk_first_entries()))  # fmt: skip

    def _check_live(self) -> None:
        """ROOT's refusal to make an entry from, or read bulk values out of, a model let go."""
        if self._expired:
            raise RException(
                "invalid attempt to use an expired model: its entry was let go with it"
            )

    def Expire(self) -> None:
        """``Expire()``: let the model go, once what it built has been written.

        ROOT frees the fields a model owns when the writer that took it is done with
        them, and what a caller still holds - the default entry, and the tokens taken
        from it - keeps the values they were given, under no model id at all. A model
        is expired only once; one that was never frozen cannot be expired, because
        nothing has been written from it yet.
        """
        if self._expired:
            return
        if not self._frozen:
            raise RException(
                "invalid attempt to expire unfrozen model: a model is expired once a "
                "writer has written it, and freezing it first is what lets a writer "
                "take it"
            )
        self._expired = True
        self._model_id = 0
        self._registered = {}
        self._projected = {}
        self._description = ""

    def IsExpired(self) -> bool:
        return self._expired

    def GetRegisteredSubfieldNames(self) -> Any:
        """``GetRegisteredSubfieldNames()``: the members exposed through their parent."""
        return std.set[str](self._registered)

    def _identify(self, entry: REntry) -> REntry:
        entry._registered = self._registered
        entry._model_id = self._model_id
        entry._schema_id = self._schema_id
        return entry

    def _check_entry(self, entry: REntry) -> None:
        if entry.GetModelId() != self._model_id:
            raise RException("mismatch between entry and model")
        if any(held is None for held in entry.values().values()):
            raise RException("cannot use an entry with unbound fields")

    def get(self) -> RNTupleModel:
        return self

    def IsBare(self) -> bool:
        return self._entry is None

    def GetModelId(self) -> int:
        return self._model_id

    def GetSchemaId(self) -> int:
        return self._schema_id

    def reset(self) -> None:
        """Release the model's storage without disturbing entries that outlive it."""
        self._fields = {}
        self._registered = {}
        self._projected = {}
        self._entry = None
        self._frozen = True
        self._model_id = self._schema_id = self._schema = next(_SCHEMAS)

    def Unfreeze(self) -> None:
        """Invalidate old entries and tokens before allowing schema changes."""
        if self._expired:
            raise RException(
                "invalid attempt to unfreeze expired model: it is past the point of "
                "taking fields again"
            )
        if self._frozen:
            self._frozen = False
            self._model_id = self._schema_id = self._schema = next(_SCHEMAS)
            if self._entry is not None:
                self._entry._schema = self._schema
                self._identify(self._entry)

    def CreateRawPtrWriteEntry(self) -> RRawPtrWriteEntry:
        """``CreateRawPtrWriteEntry()``: an entry to bind the values a fill reads to, one by one."""
        entry = RRawPtrWriteEntry(self._fields, self._schema)
        self._identify(entry)
        return entry

    def SetDescription(self, description: Any) -> None:
        """``SetDescription(text)``: what the RNTuple written from this model says it is."""
        self._check_mutable()
        self._description = str(description)

    def GetDescription(self) -> str:
        return self._description

    def Freeze(self) -> None:
        """``Freeze()``: no field can be added after this, and a writer can take the model."""
        if self._expired:
            raise RException(
                "invalid attempt to freeze expired model: it was let go by its writer, "
                "and there is nothing left to freeze"
            )
        self._frozen = True

    def IsFrozen(self) -> bool:
        """``IsFrozen()``: whether fields are fixed - also once the model is expired."""
        return self._frozen or self._expired

    def EstimateWriteMemoryUsage(self, options: Any = None) -> int:
        """``EstimateWriteMemoryUsage(options)``: estimated page and cluster buffer bytes."""
        from .writing import RNTupleWriteOptions

        opts = options if options is not None else RNTupleWriteOptions()
        columns = sum(_column_count(field.kind()) for field in self._fields.values())
        budget = int(opts.GetPageBufferBudget())
        page_mem = budget if budget else columns * int(opts.GetMaxUnzippedPageSize())
        if not opts.GetUseBufferedWrite():
            return page_mem
        imt = 1 if opts.GetUseImplicitMT() == RNTupleWriteOptions.EImplicitMT.kOff else 3
        return (
            page_mem
            + columns * int(opts.GetInitialUnzippedPageSize())
            + imt * int(opts.GetApproxZippedClusterSize())
        )

    def Clone(self) -> RNTupleModel:
        made = RNTupleModel(bare=self._entry is None)
        # Clones accept existing field tokens. Only frozen schemas share a public id.
        made._schema = self._schema
        if self._frozen:
            made._schema_id = self._schema_id
        if made._entry is not None:
            made._entry._schema = self._schema
            made._identify(made._entry)
        made._description = self._description
        for field in self._fields.values():
            made.AddField(field.Clone(field.GetFieldName()))
        made._projected = self._projected.copy()
        for name in self._registered:
            made.RegisterSubfield(name)
        for name, projection in self._projected.items():
            made._projected[name] = _Projection(
                projection.field.Clone(name), dict(projection.sources)
            )
        made._frozen = self._frozen
        return made

    def _handed_over(self) -> RNTupleModel:
        """The model a writer or a reader holds, cloned from the one handed in.

        ROOT's Python layer clones the model it is given, so that the caller's
        own stays open to a ``MakeField`` afterwards - and it can do that
        without losing anything there, because a Python model has no default
        entry. Here one does, since it is what a translated macro fills
        through, so the clone keeps the caller's default entry: ``Fill()``
        with no entry writes what the caller put in it.
        """
        if self._expired:
            raise RException(
                "invalid attempt to use an expired model: a writer or a reader takes a "
                "model whose fields are still there to write or to read"
            )
        made = self.Clone()
        made._model_id, made._schema_id = self._model_id, self._schema_id
        made._entry = self._entry
        return made


class RFieldZero(RFieldBase):
    """``ROOT::RFieldZero``: synthetic root field owning an RNTuple's top-level fields.

    A walk over a model's fields goes through it - ``for (auto &f :
    model->GetMutableFieldZero())`` - which yields the top-level fields in the order
    they were added, as ROOT's own iteration does.
    """

    def __init__(self) -> None:
        """``RFieldZero()``: ROOT's synthetic root field, a record of no name and no type.

        A descriptor builder asked for one - ``RFieldDescriptorBuilder::FromField(
        ROOT::RFieldZero())`` - asks the base for the names, the structure and the traits a
        field of the file is written from, so the zero field is one of the base's like any
        other and simply has no name.
        """
        from .descriptor import ENTupleStructure

        RFieldBase.__init__(self, "", "", int(ENTupleStructure.kRecord), False)
        self._children: dict[str, Any] = {}

    def GetFieldName(self) -> str:
        return ""

    def GetQualifiedFieldName(self) -> str:
        return ""

    def Attach(self, field: Any) -> None:
        name = field.GetFieldName()
        _check_field_name(name)
        if name in self._children:
            raise _RValueError(f"duplicate field name: '{name}'")
        self._children[name] = field

    def GetSubFields(self) -> list[Any]:
        return list(self._children.values())

    def GetMutableSubfields(self) -> list[Any]:
        """``GetMutableSubfields()``: the top-level fields, to be told how they are written."""
        return self.GetSubFields()

    def GetField(self, name: Any) -> Any:
        """``GetField(name)``: a top-level field by name, or ROOT's refusal."""
        wanted = str(name)
        if wanted not in self._children:
            raise _RKeyError(f"invalid field name: {wanted}")
        return self._children[wanted]

    def __len__(self) -> int:
        return len(self._children)

    def __iter__(self) -> Iterator[Any]:
        """``for (auto &f : fieldZero)``: every field under it, depth first, as ROOT walks.

        ROOT's walk over a field takes in the fields under it and the fields under those -
        a vector's items ``_0`` among them - so a walk over the zero field is a walk over
        the whole schema, the top-level fields in the order they were added.
        """
        return iter(self._walk())

    def _walk(self) -> list[Any]:
        """The top-level fields and everything under each of them, depth first."""
        found: list[Any] = []
        for child in self._children.values():
            under = child._walk() if hasattr(child, "_walk") else []
            found += [child, *under]
        return found

    def AcceptVisitor(self, visitor: Any) -> None:
        """``AcceptVisitor(v)``: every top-level field handed to the visitor in turn."""
        from .visitors import accept

        accept(visitor, self)

    def _visitor_method(self) -> str:
        return "VisitFieldZero"

    def GetConstSubfields(self) -> list[Any]:
        """``GetConstSubfields()``: the top-level fields, as a const model hands them out.

        ROOT's const twin of ``GetSubFields`` returns the same fields; a model read back
        from a file is const, so a program asks for them this way.
        """
        return list(self._children.values())


class _DerivedField(RFieldBase):
    """A field ROOT makes out of the fields it holds, and names its type from theirs.

    ROOT's own wrapper fields take the item fields and spell the type out of them:
    ``RVectorField``'s is ``std::vector<`` and its item's type name, and its alias, where
    an item carries one, the same with the aliases - ``std::vector<Double32_t>`` for a
    vector of a ``SetDouble32()`` double, which is the typedef a file records beside the
    normalised ``std::vector<double>`` the columns hold.
    """

    #: The name the field's type is written under, before its template arguments.
    _head = ""
    _item: Any

    def _item_fields(self) -> list[Any]:
        """The fields this one is made of, in the order its type lists them."""
        return [self._item]

    def _spelled(self, use_aliases: bool) -> str:
        return f"{self._head}<{_type_list(self._item_fields(), use_aliases)}>"

    def GetTypeName(self) -> str:
        return self._spelled(False)

    def GetTypeAlias(self) -> str:
        """The type with its items' aliases where they have any, and nothing if they have not."""
        spelled = self._spelled(True)
        return "" if spelled == self.GetTypeName() else spelled

    def GetSubFields(self) -> list[Any]:
        return self._item_fields()

    def GetConstSubfields(self) -> list[Any]:
        return self._item_fields()

    def GetMutableSubfields(self) -> list[Any]:
        return self._item_fields()

    def kind(self) -> Any:
        """The field's type, read back from the name its items spell - a vector of a double
        is a column of doubles, a pair is the record of its two."""
        return field_type(self.GetTypeName())

    def _kind_of_collection(self) -> Any:
        """A collection's type, which a name cannot spell when its item has none.

        ``RVectorField::CreateUntyped`` takes an item a program made itself - a record of
        fields alone - whose type name is empty, so the collection's name has nothing between
        its brackets and reading it back would refuse. ROOT never reads its own name back:
        the type is the item *field*, which is what this composes.
        """
        spelled = self.GetTypeName()
        if all(one.GetTypeName() for one in self._item_fields()):
            return field_type(spelled)
        return FieldType(spelled, None, False, item=self._item.kind())

    def GetValueSize(self) -> int:
        """``GetValueSize()``: ``sizeof`` of the type its items make."""
        return int(self.kind().value_size)

    def GetAlignment(self) -> int:
        """``GetAlignment()``: ``alignof`` of the type its items make."""
        return int(self.kind().alignment)


def _type_list(items: list[Any], use_aliases: bool) -> str:
    """ROOT's ``GetTypeList``: each item's type, or its alias where that names it better."""
    return ",".join(
        (item.GetTypeAlias() if use_aliases else "") or item.GetTypeName() for item in items
    )


class _SingleSubfield(_DerivedField):
    """Base for RNTuple wrapper/collection fields requiring one subfield named ``_0``."""

    def __init__(self, name: Any, item: Any) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        self._item = _check_single_subfield(item)

    def GetFieldName(self) -> str:
        return self._name

    def Clone(self, name: Any) -> _SingleSubfield:
        """``Clone(newName)``: the same field over a copy of its item, under another name.

        A writer extends its own copy of a model, so a vector's item record has to be a
        record of its own: what a program goes on holding must not grow with the file. The
        item keeps the name it has - ``_0`` - and its own clones are its own to make.
        """
        _check_field_name(str(name))
        made = copy.copy(self)
        made._name = str(name)
        made._item = self._item.Clone(self._item.GetFieldName())
        return made


class RAtomicField(_SingleSubfield):
    """``ROOT::RAtomicField``: atomic wrapper field with ``_0`` inner subfield."""

    _head = "std::atomic"


class RVectorField(_SingleSubfield):
    """``ROOT::RVectorField``: ``std::vector`` field with ``_0`` item subfield."""

    _head = "std::vector"
    _untyped = False

    def kind(self) -> Any:
        if self._untyped:
            return FieldType(
                self.GetTypeName(), None, False, item=self._item.kind(), untyped=True
            )
        return self._kind_of_collection()

    @staticmethod
    def CreateUntyped(fieldName: Any, itemField: Any) -> RVectorField:
        """``CreateUntyped(name, item)``: a vector field of an item a program made itself -
        a record of fields, say, whose class C++ knows and this translation only sees as
        fields."""
        made = RVectorField(fieldName, itemField)
        made._untyped = True
        return made


class RRVecField(_SingleSubfield):
    """``ROOT::RRVecField``: ``ROOT::RVec`` field with ``_0`` item subfield."""

    _head = "ROOT::VecOps::RVec"

    def kind(self) -> Any:
        return self._kind_of_collection()


class ROptionalField(_SingleSubfield):
    """``ROOT::ROptionalField``: ``std::optional`` field with ``_0`` value subfield."""

    _head = "std::optional"


class RArrayField(_SingleSubfield):
    """``ROOT::RArrayField``: fixed-length ``std::array`` field with ``_0`` item subfield."""

    def __init__(self, name: Any, item: Any, array_length: int) -> None:
        super().__init__(name, item)
        self._array_length = int(array_length)

    def _spelled(self, use_aliases: bool) -> str:
        """``std::array<T,N>``: the item's type under the length the array is of."""
        return f"std::array<{_type_list(self._item_fields(), use_aliases)},{self._array_length}>"


class RArrayAsRVecField(RFieldBase):
    """``ROOT::RArrayAsRVecField``: a fixed-size array read as a ``ROOT::VecOps::RVec<T>``.

    The field's type name stays the RVec's, which is what a file written from it says,
    and its single subfield ``_0`` holds the item; the array length is what the column
    says, zero for an RVec whose length is a column of its own.
    """

    def __init__(self, name: Any, item: Any, array_length: int = 0) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        self._item = _check_single_subfield(item)
        self._array_length = int(array_length)
        inner = self._item.kind()
        self._type = FieldType(f"ROOT::VecOps::RVec<{inner.cxx}>", inner.dtype, True, item=inner)

    def GetFieldName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        return self._type.cxx

    def kind(self) -> FieldType:
        return self._type

    def _child_fields(self) -> list[RField]:
        return [self._item]

    def _visitor_method(self) -> str:
        return "VisitArrayAsRVecField"

    def GetArrayLength(self) -> int:
        return self._array_length


class RSetField(_SingleSubfield):
    """``ROOT::RSetField``: ``std::set`` / ``std::unordered_set`` field with ``_0`` item."""

    class ESetType:
        kSet = 0
        kUnorderedSet = 1
        kMultiSet = 2
        kUnorderedMultiSet = 3

    #: The name each kind of set's type is written under, by ``ESetType``.
    _SET_HEADS: ClassVar[dict[int, str]] = {
        0: "std::set", 1: "std::unordered_set", 2: "std::multiset",
        3: "std::unordered_multiset",
    }  # fmt: skip

    def __init__(self, name: Any, set_type: Any, item: Any) -> None:
        super().__init__(name, item)
        self._set_type = int(set_type)

    @property
    def _head(self) -> str:  # type: ignore[override]
        return self._SET_HEADS[self._set_type]


class RMapField(_SingleSubfield):
    """``ROOT::RMapField``: ``std::map`` / ``std::unordered_map`` field with ``_0`` pair."""

    class EMapType:
        kMap = 0
        kUnorderedMap = 1
        kMultiMap = 2
        kUnorderedMultiMap = 3

    #: The name each kind of map's type is written under, by ``EMapType``, and the type of
    #: argument list a map's item field is - ROOT names a map after the pair it holds.
    _MAP_HEADS: ClassVar[dict[int, str]] = {
        0: "std::map", 1: "std::unordered_map", 2: "std::multimap",
        3: "std::unordered_multimap",
    }  # fmt: skip

    def __init__(self, name: Any, map_type: Any, item: Any) -> None:
        super().__init__(name, item)
        self._map_type = int(map_type)

    def _item_fields(self) -> list[Any]:
        """A map is made of its pair field - ``_0``'s two halves - as ROOT builds the name."""
        pair = self._item
        return list(getattr(pair, "_items", None) or [pair])

    def _spelled(self, use_aliases: bool) -> str:
        head = self._MAP_HEADS[self._map_type]
        return f"{head}<{_type_list(self._item_fields(), use_aliases)}>"


class _MultiSubfield(_DerivedField):
    """Base for positional composite fields requiring subfields named ``_0``, ``_1``, ..."""

    def __init__(self, name: Any, items: Any) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        self._items = _check_indexed_subfields(items)

    def GetFieldName(self) -> str:
        return self._name

    def _item_fields(self) -> list[Any]:
        return self._items

    def Clone(self, name: Any) -> _MultiSubfield:
        """``Clone(newName)``: the same field over copies of its items, under another name.

        Each item is cloned by its own ``Clone`` and keeps the indexed name it has -
        ``_0``, ``_1`` - which is what makes the clone's type the one this field's is.
        """
        _check_field_name(str(name))
        made = copy.copy(self)
        made._name = str(name)
        made._items = [item.Clone(item.GetFieldName()) for item in self._items]
        return made


class RVariantField(_MultiSubfield):
    """``ROOT::RVariantField``: ``std::variant`` field with indexed ``_i`` alternatives."""

    _head = "std::variant"


class RTupleField(_MultiSubfield):
    """``ROOT::RTupleField``: ``std::tuple`` field with indexed ``_i`` elements."""

    _head = "std::tuple"


class RPairField(_MultiSubfield):
    """``ROOT::RPairField``: ``std::pair`` field with ``_0`` and ``_1`` elements."""

    _head = "std::pair"


class RRecordField(RFieldBase):
    """``ROOT::RRecordField``: untyped/typed struct field refusing duplicate member names."""

    def __init__(self, name: Any, items: Any) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        seen: set[str] = set()
        self._items: list[Any] = []
        for item in items:
            sub_name = item.GetFieldName()
            _check_field_name(sub_name)
            if sub_name in seen:
                raise _RValueError(f"duplicate field name: '{sub_name}'")
            seen.add(sub_name)
            self._items.append(item)

    def GetFieldName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        """``GetTypeName()``: the class's name, and nothing for a record of fields alone."""
        return ""

    def GetSubFields(self) -> list[Any]:
        return list(self._items)

    GetConstSubfields = GetSubFields

    def GetMutableSubfields(self) -> list[Any]:
        """``GetMutableSubfields()``: the members, which a model updater adds to."""
        return list(self._items)

    def AddItem(self, item: Any) -> None:
        """``AddItem(item)``: a member added to the record, its name checked as it is made.

        Nothing here keeps a C++ layout to rework - the members are the layout, and a walk
        of them is where ``GetOffsets`` and ``GetValueSize`` read it from - so a member
        that joins late is the same as one the record was made with.
        """
        sub_name = item.GetFieldName()
        _check_field_name(sub_name)
        if any(one.GetFieldName() == sub_name for one in self._items):
            raise _RValueError(f"duplicate field name: {sub_name}")
        self._items.append(item)

    def kind(self) -> FieldType:
        """The type of a record of these members: what their own types make of it.

        An untyped record has no class name for a file to keep, so its type is the one its
        members spell, read off them each time they are asked for - a record a writer
        extends mid-file has one member more than it had before the update.
        """
        return FieldType(
            "", None, False, members=[(item.GetFieldName(), item.kind()) for item in self._items]
        )

    def Clone(self, name: Any) -> RRecordField:
        """``Clone(newName)``: the same record under another name, members and all.

        A clone's members are clones of this record's, so that a writer extending a schema
        extends its own copy of the model and not the one the program still holds.
        """
        _check_field_name(str(name))
        return RRecordField(name, [item.Clone(item.GetFieldName()) for item in self._items])

    def GetOffsets(self) -> list[int]:
        """``GetOffsets()``: where each member starts in the record, in bytes.

        The offsets are C++'s: each member at the next place its own alignment allows,
        which is what a program reading a member through the record's memory adds to it.
        A member that is a record of fields of its own takes the size its own members lay
        out, so a record grown a member deep inside grows every record above it as well -
        an empty one is a single byte, as C++ makes it.
        """
        offsets: list[int] = []
        at = 0
        for item in self._items:
            at = _align_up(at, item.GetAlignment())
            offsets.append(at)
            at += item.GetValueSize()
        return offsets

    def GetAlignment(self) -> int:
        """``GetAlignment()``: the strictest alignment among its members."""
        return max((item.GetAlignment() for item in self._items), default=1)

    def GetValueSize(self) -> int:
        """``GetValueSize()``: the members laid out as C++ lays a struct out, padded at the
        end to the strictest alignment of them."""
        parts = [(item.GetValueSize(), item.GetAlignment()) for item in self._items]
        return int(_struct_layout(parts)[0])


class RFieldRepresentationModifier:
    """``ROOT::Internal::RFieldRepresentationModifier``: what tells a field how it is written.

    A field may be stored in more than one representation - a float as a 32-bit one and as a
    16-bit one - and a writer keeps one of them live per cluster. ROOT hands that choice to
    the field itself, through the field's principal column, which is what this sets.
    """

    @staticmethod
    def SetPrimaryColumnRepresentation(field: Any, index: Any) -> None:
        """``SetPrimaryColumnRepresentation(field, i)``: write representation ``i`` live."""
        if not isinstance(field, RFieldBase):
            raise _RValueError(
                "SetPrimaryColumnRepresentation takes a field of an RNTuple, not "
                f"a {type(field).__name__}"
            )
        target: Any = field
        target.SetPrimaryColumnRepresentation(index)


#: ``ROOT::ENTupleStructure`` as ROOT spells it in a diagnostic: ``RNTupleTypes.hxx``'s own
#: table, which a refusal of a field kept in another way quotes.
_STRUCTURE_NAMES = ("Invalid", "Plain", "Collection", "Record", "Variant", "Streamer", "Unknown")

#: ``ROOT::ENTupleStructure::kRecord``, which a class field's members are reconciled against.
_RECORD_ROLE = _STRUCTURE_NAMES.index("Record")
#: ``ROOT::ENTupleStructure::kStreamer``, which a streamed field is reconciled against.
_STREAMER_ROLE = _STRUCTURE_NAMES.index("Streamer")


def _structure_name(role: Any) -> str:
    """ROOT's spelling of a structural role, as ``operator<<(ENTupleStructure)`` makes it."""
    number = int(role)
    return _STRUCTURE_NAMES[number] if 0 <= number < len(_STRUCTURE_NAMES) else "(invalid)"


def _describes_members(kind: FieldType) -> bool:
    """Whether a field's type is a class a dictionary describes member by member.

    Only such a field is reconciled name by name: a number, a string and a container are
    their own type name's story, and a class whose dictionary declared nothing has no
    member to compare - an empty struct is written as the field alone.
    """
    return bool(kind.record) and bool(kind.members)


def ensure_matching_on_disk(model: Any, descriptor: Any) -> None:
    """ROOT's refusal of a model that the file's own fields cannot be read into.

    A reader connects each field of its model to the field the file records of that name,
    and ROOT refuses the two where they disagree in a way no automatic evolution covers -
    ``RFieldBase::ReconcileOnDiskField``, and the class fields' own
    ``BeforeConnectPageSource``. A model made *from* the file is held to the same rules when
    it is handed out: a class whose dictionary no longer describes the record the file was
    written with has members of other types, or other base classes, than it had then, and
    the file cannot be read into it however the classes are named.

    A class field is held to its structure - a record is not read as a collection - while
    its type name and its type version are left out, which is ROOT's own relaxation for a
    class: I/O rules and a renamed class change those, and the record's members are what
    says whether it may be read at all. A member the class declares that the file keeps
    nowhere is the model's own, which a reader fills and no column answers.
    """
    #: The file's top-level fields by name, which a descriptor hands out once: asking it for
    #: each of a hundred thousand fields by number is a walk of all of them every time.
    tops = {str(field.GetFieldName()): field for field in descriptor.GetTopLevelFields()}
    for name, field in model.fields().items():
        described = tops.get(str(field.GetFieldName()))
        if described is None:
            continue
        _refuse_a_different_field(field, described, str(name))
        if _describes_members(field.kind()) and int(described.GetStructure()) == _RECORD_ROLE:
            _matching_record(field.kind(), described, descriptor, str(name))


def _role_mismatch(field: Any, kind: FieldType, described: Any) -> str | None:
    """Structural-role mismatch clause between ``field`` and ``described``, or ``None``."""
    streamed_field = bool(kind.streamed)
    class_field = bool(kind.record) and not streamed_field
    theirs = int(described.GetStructure())
    if streamed_field != (theirs == _STREAMER_ROLE) or class_field != (theirs == _RECORD_ROLE):
        return (
            f" structural role {_structure_name(field.GetStructure())} vs. "
            f"{_structure_name(theirs)};"
        )
    return None


def _type_or_repetition_mismatches(kind: FieldType, described: Any) -> list[str]:
    """Type-name and repetition-count mismatch clauses between ``kind`` and ``described``."""
    reasons: list[str] = []
    class_field = bool(kind.record) and not bool(kind.streamed)
    on_disk = str(described.GetTypeName())
    if not class_field and on_disk and not _castable(kind, on_disk):
        # A field the file names no type for is structural - a collection's own header, the
        # cardinality it counts with - and the role comparison above is the whole of what
        # ROOT asks of it: there is no type name to read a field as.
        reasons.append(f" incompatible on-disk type name {described.GetTypeName()};")
    repetitions = int(kind.array_size or 0)
    if repetitions and repetitions != _recorded_repetitions(described):
        reasons.append(f" repetition count {repetitions} vs. {_recorded_repetitions(described)};")
    return reasons


def _refuse_a_different_field(field: Any, described: Any, qualified: str) -> None:
    """ROOT's ``EnsureMatchingOnDiskField``: the ways a field differs from the file's own.

    The structure, the type name and the number of repetitions are what a reader cannot
    work around, and ROOT words the differences together, one clause each, in the order its
    own comparison reports them.

    What a reader cannot read is a class where the file keeps a field of another shape, or
    the other way round - a record read as a collection has no member of it anywhere in the
    file. The rest of a role is the field's own type's: this layer answers a vector a plain
    field where ROOT answers a collection, and every file of a vector is read all the same.
    """
    kind = field.kind()
    role = _role_mismatch(field, kind, described)
    reasons = ([role] if role is not None else []) + _type_or_repetition_mismatches(kind, described)
    if not reasons:
        return
    raise RException(
        f"in-memory field {qualified} of type {field.GetTypeName()} is incompatible with "
        f"on-disk field {described.GetFieldName()}:" + "".join(reasons)
    )


def _recorded_repetitions(described: Any) -> int:
    """The repetitions the file records of a field, which a ``std::array``'s length sets."""
    return int(described.GetNRepetitions())


def _matching_record(kind: FieldType, described: Any, descriptor: Any, qualified: str) -> None:
    """A class field's members and base classes reconciled with the record the file keeps.

    ROOT reads a record by its members' names, so a member the class declares that the file
    keeps as another type than the class declares it is a record that cannot be read into
    the class at all - which is what it refuses, where a member added since the file was
    written is simply not filled. Base classes are matched by their names in the file, and
    ROOT does not support changing how many of them there are, except from or to none.
    """
    recorded = [descriptor.GetFieldDescriptor(found) for found in described.GetLinkIds()]
    _refuse_other_bases(_bases_of(kind), _bases_of_record(recorded), kind, qualified)
    by_name = {str(field.GetFieldName()): field for field in recorded}
    for name, member in kind.members or ():
        found = by_name.get(name)
        if found is not None:
            _matching_member(name, member, found, descriptor)


def _bases_of(kind: FieldType) -> list[Any]:
    """The base classes a class's dictionary declares, each a record of the class."""
    return [member for name, member in kind.members or () if is_base(name)]


def _bases_of_record(recorded: list[Any]) -> list[Any]:
    """The base classes the file keeps of a record: ROOT names those ``:_0``, ``:_1``."""
    return [field for field in recorded if str(field.GetFieldName()).startswith(":")]


def _matching_member(name: str, member: FieldType, found: Any, descriptor: Any) -> None:
    """One member the class declares, held to the field the file keeps of that name.

    An I/O rule reads the file's type into the class's, so a member a rule maps is left to
    it; every other member must be of the type the class declares, and a member of a class
    is reconciled by its own members.
    """
    if _ruled(member, found):
        return
    _refuse_another_member_type(name, member, found)
    if bool(member.record) and int(found.GetStructure()) == _RECORD_ROLE:
        _matching_record(member, found, descriptor, name)


def _refuse_other_bases(
    made: list[Any], recorded: list[Any], kind: FieldType, qualified: str
) -> None:
    """ROOT's refusal to read a class whose number of base classes changed.

    A class that gained its first base, or lost its only one, reads: the members of each are
    the members of the record either way. Any other change of how many bases there are makes
    two records of one name that no rule maps onto each other.
    """
    if not made or not recorded or len(made) == len(recorded):
        return
    raise RException(
        f"incompatible number of base classes for field {qualified}: {kind.cxx}, "
        f"{len(made)} base classes in memory vs. {len(recorded)} base classes on-disk"
    )


def _ruled(member: FieldType, recorded: Any) -> bool:
    """Whether an I/O rule maps the file's type of a member onto the one the class declares.

    ROOT reads a member through the rules a dictionary registered for the type the file
    keeps it as - a class renamed or given other members - and only where there are none
    does the type name have to be the same in both.
    """
    if not bool(member.record):
        return False
    from ..core.schemarules import rules_for

    rules = rules_for(str(member.cxx), create=False)
    if rules is None:
        return False
    version = int(recorded.GetTypeVersion()) if hasattr(recorded, "GetTypeVersion") else 0
    return bool(rules.FindRules(str(recorded.GetTypeName()), version))


def _refuse_another_member_type(name: str, member: FieldType, recorded: Any) -> None:
    """ROOT's refusal of a member whose type the file keeps as another type.

    A record of that type is refused here too: a class renamed without a rule is a record
    no reader knows how to lay out, however similar its members look.
    """
    if _castable(member, str(recorded.GetTypeName())):
        return
    raise RException(
        f"incompatible type name for field {name}: {member.cxx} vs. {recorded.GetTypeName()}"
    )


#: The NumPy kinds of an integer: a bool and every signed and unsigned width are one family,
#: which a macro's ``char``, ``bool`` and ``int16_t`` are all read across - ROOT's own
#: ``RFieldBase`` accepts the cast, and ``ntuple_cast`` is what holds it to it.
_INTEGERS = frozenset("iub")


def _castable(kind: FieldType, kept_as: str) -> bool:
    """Whether ROOT reads a field kept as ``kept_as`` into a field of ``kind``.

    A number is read as another number of its family - a ``bool`` column into an ``int``
    field, an ``int`` into a ``float`` - and a collection of numbers as a collection of
    other numbers; a class is never read as another class here, since a renamed class is
    a record no member of which need be the same. A type name this layer cannot read is no
    cast it knows of.
    """
    try:
        theirs = field_type(kept_as)
    except (UnsupportedFeatureError, RException, ValueError):
        return False
    return _same_shape(kind, theirs)


def _same_shape(mine: FieldType, theirs: FieldType) -> bool:
    """Whether two types are the same but for the numbers in them."""
    if len(mine.choices) != len(theirs.choices):
        return False
    if mine.choices:
        return all(
            _same_shape(one, other) for one, other in zip(mine.choices, theirs.choices, strict=True)
        )
    return _same_container_shape(mine, theirs)


def _same_container_shape(mine: FieldType, theirs: FieldType) -> bool:
    """Whether two containers or two leaves are of one shape, their numbers aside."""
    if bool(mine.record) != bool(theirs.record) or bool(mine.vector) != bool(theirs.vector):
        return False
    if (mine.item is None) != (theirs.item is None):
        return False
    if mine.item is not None and theirs.item is not None:
        return _same_shape(mine.item, theirs.item)
    return _same_number_shape(mine, theirs)


def _same_number_shape(mine: FieldType, theirs: FieldType) -> bool:
    """Whether two leaves hold castable numbers - or the same type, having none."""
    if mine.dtype is None or theirs.dtype is None:
        return str(mine.cxx) == str(theirs.cxx)
    return mine.dtype.kind == theirs.dtype.kind or {mine.dtype.kind, theirs.dtype.kind} <= _INTEGERS
