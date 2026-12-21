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

from ...cppstd.cells import AttrRef, Cell, ItemRef
from ...errors import UnsupportedFeatureError
from ...rntuple.writer import LowPrecisionSpec
from ..core.objects import typed
from ..core.stringmembers import MemberString
from ..stl import std
from .fields import FieldType, RFieldPtr, field_type, inherited, is_base

__all__ = [
    "RException",
    "ENTupleColumnType",
    "RField",
    "RStreamerField",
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

    class ColumnRepresentation_t(list[int]):
        """Column codes, including a translated braced list of one element."""

        def __init__(self, *codes: Any) -> None:
            values = codes[0] if len(codes) == 1 and isinstance(codes[0], Iterable) else codes
            super().__init__(values)

    @staticmethod
    def Create(name: Any, type_name: Any, description: Any = "") -> RResult:
        """``Create(name, typeName)``: the field of that type, in an ``RResult``."""
        _check_field_name(str(name))
        spelling = str(type_name).strip()
        # Textual ROOT type declarations may include surplus closing angle brackets.
        excess = spelling.count(">") - spelling.count("<")
        if excess > 0 and spelling.endswith(">" * excess):
            spelling = spelling[:-excess]
        return RResult(field_of(name, spelling, description))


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


class RField(RFieldBase, metaclass=_FieldClass):
    """``RField<T>``: a field's name and type, before a model holds it."""

    def __init__(
        self, name: Any, kind: Any = None, description: Any = "", parent: str = ""
    ) -> None:
        self._walked: list[RField] | None = None
        self._callbacks: list[Any] = []
        if isinstance(name, RField):
            self._callbacks = name._callbacks.copy()
            self._name: str = name._name
            self._type: FieldType = name._type
            self._cardinality: bool = name._cardinality
            self._description: str = name._description
            self._parent: str = name._parent
            self._column_reps: list[list[int]] = [list(group) for group in name._column_reps]
            return
        self._name = str(name)
        self._type = kind if isinstance(kind, FieldType) else field_type(kind or self.kind_name)
        self._cardinality = str(kind or self.kind_name).startswith("ROOT::RNTupleCardinality<")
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
        return MemberString(self._name)

    def GetQualifiedFieldName(self) -> str:
        """The name from the top field down, dotted: ``myEvents.fPt._0``."""
        return f"{self._parent}.{self._name}" if self._parent else self._name

    def GetTypeName(self) -> str:
        """The type as ROOT's files keep it: ``std::int32_t`` for ``int``."""
        if self._cardinality:
            return f"ROOT::RNTupleCardinality<{self._type.cxx}>"
        return self._type.cxx

    def GetDescription(self) -> str:
        return self._description

    GetFieldDescription = GetDescription

    def SetDescription(self, description: Any) -> None:
        self._description = str(description)

    def SetColumnRepresentatives(self, reps: Any) -> None:
        """``SetColumnRepresentatives``: override on-disk column encoding representatives."""
        selected = [[int(code) for code in group] for group in reps]
        if selected == [[ENTupleColumnType.kReal16]]:
            self.SetHalfPrecision()
        self._column_reps = selected

    def GetColumnRepresentatives(self) -> list[list[int]]:
        """``GetColumnRepresentatives``: the configured column encoding representatives."""
        return [list(group) for group in self._column_reps]

    def Clone(self, name: Any) -> RField:
        """``Clone(newName)``: a field of the same type under another name."""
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
                child = field_of(name, kind, parent=here)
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


def field_of(name: Any, kind: Any, description: Any = "", parent: str = "") -> RField:
    made = RField(name, kind, description, parent)
    return RStreamerField(made, made.kind()) if made.kind().streamed else made


def _children(kind: FieldType) -> list[tuple[str, FieldType]]:
    """The fields right under a field of ``kind``: a record's members, a set's or a map's
    item, or a vector's items - whose type the vector keeps from then on, so that what
    they are told is what the vector is written with."""
    if kind.atomic:
        assert kind.leaf is not None
        return [("_0", kind.leaf)]
    if kind.choices:
        return [(f"_{index}", choice) for index, choice in enumerate(kind.choices)]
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


class REntry:
    """``REntry``: one value per field - the holders a fill reads and a read writes into.

    A field is named by its name, or by the :class:`RFieldToken` its model gave out.
    """

    def __init__(self, fields: dict[str, RField], schema: int = 0, *, bare: bool = False) -> None:
        self._values = {name: None if bare else field.kind().holder()
                        for name, field in fields.items()}
        self._model_id = self._schema_id = schema
        self._fields = fields
        self._registered: dict[str, RField] = {}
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
        if key in self._registered:
            head, *path, member = key.split(".")
            parent = self._values[head]
            for step in path:
                parent = getattr(parent, step)
            kind = self._registered[key].kind()
            if kind.record or kind.vector:
                return getattr(parent, member)
            return AttrRef(parent, member)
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
        if name in self._registered:
            raise RException("A registered subfield is bound through its parent record.")
        if value is None:
            raise RException(f"Cannot bind a null pointer to field '{name}'.")
        if isinstance(value, RFieldPtr):
            self._check_type(value.kind.cxx, name)
        if isinstance(value, Cell):
            self._check_type(value.ctype, name)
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
        convert = (kind.item.product or isinstance(item, Mapping) or bool(kind.item.choices)
                   or kind.item.collection)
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


class RNTupleModel:
    """``ROOT::RNTupleModel``: the fields, in order, and - unless it is bare - a default entry."""

    def __init__(self, bare: bool = False) -> None:
        self._fields: dict[str, RField] = {}
        self._registered: dict[str, RField] = {}
        self._projected: dict[str, tuple[str, str]] = {}
        self._model_id = self._schema_id = self._schema = next(_SCHEMAS)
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
        field = field_of(name, kind, description)
        self.AddField(field)
        return None if self._entry is None else self._entry.GetPtr(field.GetFieldName())

    def AddField(self, field: RField) -> None:
        """``AddField``: a field made apart - an ``RField`` or a clone of another model's."""
        name = self._new_name(field)
        self._fields[name] = field
        if self._entry is not None:
            self._entry._values[name] = field.kind().holder()
            self._entry._fields = self._fields

    def _new_name(self, field: RField) -> str:
        if field is None:
            raise RException("Cannot add a null field to an RNTuple model.")
        name = field.GetFieldName()
        if self._frozen:
            raise RException("invalid attempt to modify frozen model: a model a writer or a "
                             "reader holds has the fields it was given")  # fmt: skip
        _check_field_name(name)
        if name in self._fields or name in self._projected:
            raise _RValueError(f"field name '{name}' already exists in NTuple model")
        return name

    def AddProjectedField(self, field: RField, mapping: Any) -> RResult:
        """A projection reuses existing columns without adding a value to the fill entry."""
        name = self._new_name(field)
        target = str(mapping(name))
        source = self.GetField(target)
        if field._cardinality:
            if not (source.kind().vector or source.kind().collection):
                raise RException("A cardinality projection requires a collection.")
        elif field.kind().vector:
            member = str(mapping(f"{name}._0"))
            if not member.startswith(f"{target}._0."):
                raise RException("A vector projection must map its item within the collection.")
            self._check_projection(field[0], self.GetField(member))
            target = member
        else:
            self._check_projection(field, source)
        self._projected[name] = (field.GetTypeName(), target)
        return RResult(None)

    @staticmethod
    def _check_projection(field: RField, source: RField) -> None:
        if len(field) or field.GetTypeName() != source.GetTypeName():
            raise RException("Projected leaves must match the type of their source.")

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
        return _token(self._fields | self._registered, name, self._schema)

    def RegisterSubfield(self, name: Any) -> None:
        """Expose a record member through the same storage as its enclosing field."""
        if self._frozen:
            raise RException("invalid attempt to modify frozen model")
        key = str(name)
        field = self.GetField(key)
        parent = key.rpartition(".")[0]
        if not parent or not self.GetField(parent).kind().record:
            raise RException(f"'{key}' is not a record member")
        self._registered[key] = field
        if self._entry is not None:
            self._entry._registered = self._registered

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

        if not self._frozen and gInterpreter.GetCurrentMacroName():
            raise RException("invalid attempt to create entry from unfrozen model")
        return self._identify(REntry(self._fields, self._schema))

    def CreateBareEntry(self) -> REntry:
        """A frozen model can bind external addresses without allocating field holders."""
        return self._identify(REntry(self._fields, self._schema, bare=self._frozen))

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
        if self._frozen:
            raise RException("invalid attempt to modify frozen model")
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
        made = self.Clone()
        made._model_id, made._schema_id = self._model_id, self._schema_id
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

    @staticmethod
    def CreateUntyped(name: Any, item: Any) -> RField:
        """Use the supplied item layout without naming a C++ collection class."""
        return RField(name, FieldType("", None, False, item=_check_single_subfield(item).kind()))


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

    def kind(self) -> FieldType:
        members = [(str(item.GetFieldName()), item.kind()) for item in self._items]
        return FieldType("", None, False, members=members)

    def GetFieldName(self) -> str:
        return self._name
