"""``RNTupleModel``: an RNTuple's fields, and the entries that hold one row of their values.

A model is made empty, ``RNTupleModel::Create()``, given fields by
``MakeField<T>(name)`` - which hands back the holder its default entry
keeps the field's value in - and is then handed to a writer, or to a
reader as the fields to read. A bare model, ``CreateBare()``, has no
default entry: whoever fills with it makes entries of their own.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

import numpy as np

from ...errors import UnsupportedFeatureError
from ...rntuple.writer import LowPrecisionSpec
from ..core.objects import typed
from ..stl import std
from .fields import FieldType, RFieldPtr, field_type, inherited, is_base

__all__ = [
    "RException",
    "ENTupleColumnType",
    "RField",
    "RFieldBase",
    "RFieldZero",
    "RAtomicField",
    "RVectorField",
    "RRVecField",
    "ROptionalField",
    "RVariantField",
    "RTupleField",
    "RPairField",
    "RArrayField",
    "RSetField",
    "RMapField",
    "RRecordField",
    "RResult",
    "REntry",
    "RRawPtrWriteEntry",
    "RFieldToken",
    "RNTupleModel",
]


class RException(RuntimeError):
    """``ROOT::RException``: runtime error raised by RNTuple model, field and I/O checks."""

    def what(self) -> str:
        return str(self)


class _RValueError(RException, ValueError):
    """An :class:`RException` that is also a Python ``ValueError``."""


class _RKeyError(RException, KeyError):
    """An :class:`RException` that is also a Python ``KeyError``."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


class ENTupleColumnType:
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


def _check_field_name(name: str) -> None:
    """Validate a top-level or child field name according to ROOT's RNTuple naming rules."""
    if not name:
        raise _RValueError("name cannot be empty string")
    if "." in name:
        raise _RValueError(f"name '{name}' cannot contain character '.'")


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


class RResult:
    """``ROOT::RResult<T>``: what a maker that can fail hands back - the value, or why none.

    ``RFieldBase::Create`` returns one because the type name it is given may be
    one no dictionary describes; a macro takes the field out with ``Unwrap()``.
    xrdroot refuses such a name where it is given, in a sentence, rather than
    handing back a result that has no field in it, so every one made here does.
    """

    def __init__(self, value: Any) -> None:
        self._value = value

    def Unwrap(self) -> Any:
        """``Unwrap()``: the value, as ROOT hands it over and throws where it has none."""
        return self._value

    def IsValid(self) -> bool:
        return True

    def GetError(self) -> str:
        return ""

    def Inspect(self) -> str:
        return str(self._value)

    def __repr__(self) -> str:
        return f"<RResult {self._value!r}>"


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

    @staticmethod
    def Create(name: Any, type_name: Any, description: Any = "") -> RResult:
        """``Create(name, typeName)``: the field of that type, in an ``RResult``."""
        return RResult(RField(name, type_name, description))


class _FieldClass(type):
    """The class of ``RField<T>``: a field is an ``RField<T>`` when it holds a ``T``.

    ``RField[T]`` makes a class for the type each time it is named, and the fields
    a walk finds are made from the types the parent's holds, so whether a field is
    one - ``dynamic_cast<RField<double> *>(&field)`` - is a question of its type.
    """

    def __instancecheck__(cls, obj: Any) -> bool:
        named = cls.__dict__.get("kind_name") if cls.__dict__.get("_typed") else None
        if named is None or not isinstance(obj, RField):
            return super().__instancecheck__(obj)
        try:
            return obj.kind().cxx == field_type(named).cxx
        except UnsupportedFeatureError:
            return False


class RField(RFieldBase, metaclass=_FieldClass):
    """``RField<T>``: a field's name and type, before a model holds it."""

    def __init__(
        self, name: Any, kind: Any = None, description: Any = "", parent: str = ""
    ) -> None:
        self._walked: list[RField] | None = None
        if isinstance(name, RField):
            self._name: str = name._name
            self._type: FieldType = name._type
            self._description: str = name._description
            self._parent: str = name._parent
            self._column_reps: list[list[int]] = [list(group) for group in name._column_reps]
            return
        self._name = str(name)
        self._type = kind if isinstance(kind, FieldType) else field_type(kind or self.kind_name)
        self._description = str(description)
        #: The qualified name of the field this one is a subfield of; empty at the top.
        self._parent = parent
        self._column_reps = []

    #: The C++ type an ``RField<T>`` made by ``RField[T]`` is of.
    kind_name = "double"

    def __class_getitem__(cls, kind: Any) -> type:
        return _FieldClass(f"RField<{kind}>", (cls,), {"kind_name": str(kind), "_typed": True})

    def __repr__(self) -> str:
        return f"<RField {self.GetQualifiedFieldName()!r} of {self._type.cxx}>"

    def GetFieldName(self) -> str:
        return self._name

    def GetQualifiedFieldName(self) -> str:
        """The name from the top field down, dotted: ``myEvents.fPt._0``."""
        return f"{self._parent}.{self._name}" if self._parent else self._name

    def GetTypeName(self) -> str:
        """The type as ROOT's files keep it: ``std::int32_t`` for ``int``."""
        return self._type.cxx

    def GetDescription(self) -> str:
        return self._description

    GetFieldDescription = GetDescription

    def SetDescription(self, description: Any) -> None:
        self._description = str(description)

    def SetColumnRepresentatives(self, reps: Any) -> None:
        """``SetColumnRepresentatives``: override on-disk column encoding representatives."""
        self._column_reps = [[int(code) for code in group] for group in reps]

    def GetColumnRepresentatives(self) -> list[list[int]]:
        """``GetColumnRepresentatives``: the configured column encoding representatives."""
        return [list(group) for group in self._column_reps]

    def Clone(self, name: Any) -> RField:
        """``Clone(newName)``: a field of the same type under another name."""
        return RField(name, self._type, self._description)

    def kind(self) -> FieldType:
        return self._type

    def _subfields(self) -> list[RField]:
        """Every field under this one, depth first: ``for (auto &field : *parent)``.

        ROOT's walk visits a class's members and what is under each - a vector's
        items, ``_0``, among them - so that one of them can be told to be stored
        another way; each field found here shares its type with the parent's, so
        what it is told changes how the parent is written.
        """
        if self._walked is None:
            here = self.GetQualifiedFieldName()
            self._walked = []
            for name, kind in _children(self._type):
                child = RField(name, kind, parent=here)
                self._walked += [child, *child._subfields()]
        return self._walked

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
        """``SetHalfPrecision()``: an IEEE half, 16 bits where a float has 32."""
        self._low_precision(LowPrecisionSpec.half(self._type.dtype))

    def SetTruncated(self, bits: Any) -> None:
        """``SetTruncated(bits)``: the value's top ``bits``, every one below dropped."""
        self._low_precision(LowPrecisionSpec.truncated(int(bits), self._type.dtype))

    def SetQuantized(self, *args: Any) -> None:
        """``SetQuantized(low, high, bits)``: a step between ``low`` and ``high``.

        ROOT 6.40 spells this ``SetQuantized(min, max, nBits)``, replacing it with
        ``SetQuantized(nBits, {min, max})``; both are taken here.
        """
        low, high, bits = _quantized_arguments(args)
        self._low_precision(LowPrecisionSpec.quantized(bits, low, high, self._type.dtype))


def _column_count(kind: FieldType) -> int:
    """Count on-disk RNTuple columns required to store a field of type ``kind``."""
    if kind.members is not None:
        return sum(_column_count(member) for _, member in kind.members)
    if kind.item is not None:
        return (0 if kind.array_size else 1) + _column_count(kind.item)
    if kind.vector or kind.dtype is None:
        return 2
    return 1


def _children(kind: FieldType) -> list[tuple[str, FieldType]]:
    """The fields right under a field of ``kind``: a record's members, a set's or a map's
    item, or a vector's items - whose type the vector keeps from then on, so that what
    they are told is what the vector is written with."""
    if kind.members is not None:
        return list(kind.members)
    if kind.item is not None:
        return [("_0", kind.item)]
    if kind.vector:
        assert kind.dtype is not None, "a vector field here holds numbers"
        if kind.leaf is None:
            kind.leaf = FieldType(kind.cxx[len("std::vector<") : -1], kind.dtype, False)
        return [("_0", kind.leaf)]
    return []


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

    def __init__(self, index: int, schema: int) -> None:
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
        raise KeyError(f"invalid field name: {name}")
    return RFieldToken(names.index(str(name)), schema)


class REntry:
    """``REntry``: one value per field - the holders a fill reads and a read writes into.

    A field is named by its name, or by the :class:`RFieldToken` its model gave out.
    """

    def __init__(self, fields: dict[str, RField], schema: int = 0) -> None:
        self._values = {name: field.kind().holder() for name, field in fields.items()}
        self._fields = fields
        #: The schema of the model the entry was made from; tokens of another are refused.
        self._schema = schema

    def __iter__(self) -> Iterator[RValue]:
        return (RValue(self._fields[name], held) for name, held in self._values.items())

    def GetToken(self, name: Any) -> RFieldToken:
        """``GetToken(name)``: the field's token, which names it in this entry's schema."""
        return _token(self._values, name, self._schema)

    def _name(self, key: Any) -> str:
        """The field a name or a token names; a token of another schema is ROOT's error."""
        if not isinstance(key, RFieldToken):
            return str(key)
        if key.schema != self._schema:
            raise RuntimeError("invalid token for this entry, make sure to use a token from a "
                               "model with the same schema as this entry.")  # fmt: skip
        return list(self._values)[key.index]

    def _held(self, name: Any) -> Any:
        found = self._values.get(self._name(name))
        if found is None:
            raise KeyError(f"invalid field name: {name}; this entry has "
                           f"{', '.join(self._values) or 'no fields'}")  # fmt: skip
        return found

    @typed
    def GetPtr(self, kind: Any, name: Any) -> Any:
        """``GetPtr<T>(name)``: the holder of the field's value in this entry."""
        return self._held(name)

    @typed
    def BindValue(self, kind: Any, name: Any, value: Any) -> None:
        """``BindValue(name, ptr)``: the field's value is kept in ``ptr`` from now on."""
        self._held(name)
        self._values[self._name(name)] = value

    def values(self) -> dict[str, Any]:
        """The holders, by field name, as a writer reads them."""
        return self._values

    def kind(self, name: str) -> FieldType:
        """The type of the field called ``name``, which says how its holder is filled."""
        return self._fields[name].kind()

    def __getitem__(self, name: Any) -> Any:
        """``entry[name]``: the field's value - what PyROOT's ``GetPtr<T>(name)`` hands back."""
        held = self._held(name)
        return held.value if isinstance(held, RFieldPtr) else held

    def __setitem__(self, name: Any, value: Any) -> None:
        """``entry[name] = value``: the value into the holder, typed as the field is.

        The field's type decides what may be stored: a number for a number,
        a ``str`` for a ``std::string``, a sequence of numbers for a vector.
        Anything else is a ``TypeError``, as storing through a
        ``shared_ptr<T>`` of another type is in cppyy.
        """
        held, field = self._held(name), self._fields[self._name(name)]
        if field.kind().product:
            _put_product(held, field.kind().value(value))
        elif field.kind().record:
            _put_members(held, field.kind(), _stored(field, value))
        elif field.kind().collection:
            _fill(held, field, value)
        elif isinstance(held, RFieldPtr):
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
    if kind.record:
        if not isinstance(value, Mapping):
            raise TypeError(f"{where}, so it holds a dict of its members, not a "
                            f"{type(value).__name__}")  # fmt: skip
        return dict(value)
    if kind.bits:
        return _bitset_value(kind.bits, value)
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
        raise TypeError(
            f"{where}, so it holds the items of a list, not a {type(value).__name__}"
        )
    pairs = value.items() if isinstance(value, Mapping) else value
    held.clear()
    for item in pairs:
        _put_item(held, kind, item)


def _put_item(held: Any, kind: FieldType, item: Any) -> None:
    """One item into a container: pushed back onto a vector - an object of its class, made
    from its members when those are given - inserted into a set, or for a map a key and
    the value kept with it."""
    assert kind.item is not None
    if kind.cxx.startswith("std::vector<"):
        convert = kind.item.product or isinstance(item, Mapping)
        held.push_back(kind.item.value(item) if convert else item)
    elif not kind.item.record:
        held.insert(item)
    elif hasattr(held, "__setitem__"):  # a map: the value kept under its key
        key, kept = item
        held[key] = kept
    else:  # a multimap: the pair inserted, so that a key may come more than once
        key, kept = item
        held.insert((key, kept))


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

    def BindRawPtr(self, key: Any, pointer: Any) -> None:
        """``BindRawPtr(token, ptr)``: the field is read from ``ptr`` when the entry is filled."""
        self._held(key)
        self._values[self._name(key)] = pointer


class RValue:
    """One of an entry's values, as iterating the entry gives it: the field, and its holder."""

    def __init__(self, field: RField, held: Any) -> None:
        self._field, self._held = field, held

    def GetField(self) -> RField:
        return self._field

    @typed
    def GetPtr(self, kind: Any) -> Any:
        return self._held


class RNTupleModel:
    """``ROOT::RNTupleModel``: the fields, in order, and - unless it is bare - a default entry."""

    def __init__(self, bare: bool = False) -> None:
        self._fields: dict[str, RField] = {}
        self._schema = next(_SCHEMAS)
        self._entry: REntry | None = None if bare else REntry({}, self._schema)
        self._frozen = False
        self._description = ""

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
        field = RField(name, kind, description)
        self.AddField(field)
        return None if self._entry is None else self._entry.GetPtr(field.GetFieldName())

    def AddField(self, field: RField) -> None:
        """``AddField``: a field made apart - an ``RField`` or a clone of another model's."""
        name = field.GetFieldName()
        if self._frozen:
            raise RException("invalid attempt to modify frozen model: a model a writer or a "
                             "reader holds has the fields it was given")  # fmt: skip
        _check_field_name(name)
        if name in self._fields:
            raise _RValueError(f"field name '{name}' already exists in NTuple model")
        self._fields[name] = field
        if self._entry is not None:
            self._entry._values[name] = field.kind().holder()
            self._entry._fields = self._fields

    def GetField(self, name: Any) -> RField:
        wanted = str(name)
        if not wanted:
            raise _RKeyError("invalid field: ''")
        found = self._fields.get(wanted)
        if found is not None:
            return found
        head, sep, _ = wanted.partition(".")
        if sep and head in self._fields:
            for sub in self._fields[head]._subfields():
                if sub.GetQualifiedFieldName() == wanted:
                    return sub
        raise _RKeyError(f"invalid field: {name}")

    def GetConstField(self, name: Any) -> RField:
        """``GetConstField(name)``: look up a top-level or nested field by qualified name."""
        return self.GetField(name)

    def GetMutableField(self, name: Any) -> RField:
        """``GetMutableField(name)``: look up a field while the model is unfrozen."""
        if self._frozen:
            raise RException("invalid attempt to modify frozen model")
        return self.GetField(name)

    def GetConstFieldZero(self) -> RFieldZero:
        """``GetConstFieldZero()``: root container field holding every top-level field."""
        zero = RFieldZero()
        for field in self._fields.values():
            zero._children[field.GetFieldName()] = field
        return zero

    def GetMutableFieldZero(self) -> RFieldZero:
        """``GetMutableFieldZero()``: mutable root field, refused once the model is frozen."""
        if self._frozen:
            raise RException("invalid attempt to modify frozen model")
        return self.GetConstFieldZero()

    def GetFieldNames(self) -> list[str]:
        return list(self._fields)

    def GetToken(self, name: Any) -> RFieldToken:
        """``GetToken(name)``: a top-level field's token, which binds an entry's value faster
        than its name - in this model, its clones, and the entries any of them make."""
        return _token(self._fields, name, self._schema)

    def fields(self) -> dict[str, RField]:
        return self._fields

    def GetDefaultEntry(self) -> REntry:
        if self._entry is None:
            raise RuntimeError("invalid attempt to use default entry of bare model: a bare "
                               "model's fills each bring an entry, CreateEntry()'s")  # fmt: skip
        return self._entry

    def CreateEntry(self) -> REntry:
        """``CreateEntry()``: an entry of fresh values, one per field."""
        return REntry(self._fields, self._schema)

    CreateBareEntry = CreateEntry

    def CreateRawPtrWriteEntry(self) -> RRawPtrWriteEntry:
        """``CreateRawPtrWriteEntry()``: an entry to bind the values a fill reads to, one by one."""
        return RRawPtrWriteEntry(self._fields, self._schema)

    def SetDescription(self, description: Any) -> None:
        """``SetDescription(text)``: what the RNTuple written from this model says it is."""
        self._description = str(description)

    def GetDescription(self) -> str:
        return self._description

    def Freeze(self) -> None:
        self._frozen = True

    def IsFrozen(self) -> bool:
        return self._frozen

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
        made._schema = self._schema
        if made._entry is not None:
            made._entry._schema = self._schema
        made._description = self._description
        for field in self._fields.values():
            made.AddField(field.Clone(field.GetFieldName()))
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
        made = self.Clone()
        made._entry = self._entry
        return made


class RFieldZero(RFieldBase):
    """``ROOT::RFieldZero``: synthetic root field owning an RNTuple's top-level fields."""

    def __init__(self) -> None:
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


class _SingleSubfield(RFieldBase):
    """Base for RNTuple wrapper/collection fields requiring one subfield named ``_0``."""

    def __init__(self, name: Any, item: Any) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        self._item = _check_single_subfield(item)

    def GetFieldName(self) -> str:
        return self._name


class RAtomicField(_SingleSubfield):
    """``ROOT::RAtomicField``: atomic wrapper field with ``_0`` inner subfield."""


class RVectorField(_SingleSubfield):
    """``ROOT::RVectorField``: ``std::vector`` field with ``_0`` item subfield."""


class RRVecField(_SingleSubfield):
    """``ROOT::RRVecField``: ``ROOT::RVec`` field with ``_0`` item subfield."""


class ROptionalField(_SingleSubfield):
    """``ROOT::ROptionalField``: ``std::optional`` field with ``_0`` value subfield."""


class RArrayField(_SingleSubfield):
    """``ROOT::RArrayField``: fixed-length ``std::array`` field with ``_0`` item subfield."""

    def __init__(self, name: Any, item: Any, array_length: int) -> None:
        super().__init__(name, item)
        self._array_length = int(array_length)


class RSetField(_SingleSubfield):
    """``ROOT::RSetField``: ``std::set`` / ``std::unordered_set`` field with ``_0`` item."""

    class ESetType:
        kSet = 0
        kUnorderedSet = 1
        kMultiSet = 2
        kUnorderedMultiSet = 3

    def __init__(self, name: Any, set_type: Any, item: Any) -> None:
        super().__init__(name, item)
        self._set_type = int(set_type)


class RMapField(_SingleSubfield):
    """``ROOT::RMapField``: ``std::map`` / ``std::unordered_map`` field with ``_0`` pair."""

    class EMapType:
        kMap = 0
        kUnorderedMap = 1
        kMultiMap = 2
        kUnorderedMultiMap = 3

    def __init__(self, name: Any, map_type: Any, item: Any) -> None:
        super().__init__(name, item)
        self._map_type = int(map_type)


class _MultiSubfield(RFieldBase):
    """Base for positional composite fields requiring subfields named ``_0``, ``_1``, ..."""

    def __init__(self, name: Any, items: Any) -> None:
        self._name = str(name)
        _check_field_name(self._name)
        self._items = _check_indexed_subfields(items)

    def GetFieldName(self) -> str:
        return self._name


class RVariantField(_MultiSubfield):
    """``ROOT::RVariantField``: ``std::variant`` field with indexed ``_i`` alternatives."""


class RTupleField(_MultiSubfield):
    """``ROOT::RTupleField``: ``std::tuple`` field with indexed ``_i`` elements."""


class RPairField(_MultiSubfield):
    """``ROOT::RPairField``: ``std::pair`` field with ``_0`` and ``_1`` elements."""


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
