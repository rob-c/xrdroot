"""What an RNTuple field holds, and where an entry keeps its value while it is filled or read.

A field is declared with a C++ type - ``int``, ``std::string``,
``std::vector<float>`` - which ROOT normalises to the name its files keep,
``std::int32_t`` for ``int``. Its value lives in a holder the model hands
out: for a number or a string a :class:`RFieldPtr`, the ``shared_ptr<T>``
a macro writes through with ``*p = v``; for a vector the ``std::vector``
itself, which a macro fills with ``push_back``. A writer reads the holders
when it fills; a reader writes into them when it loads an entry.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from functools import cache
from typing import Any, cast

import numpy as np

from ...errors import UnsupportedFeatureError
from ...pycxx.sizes import STANDARD as _STANDARD
from ...pycxx.sizes import TAGGED as _TAGGED
from ...rntuple.writer import (
    CXX,
    ArraySpec,
    CollectionSpec,
    LowPrecisionSpec,
    RecordSpec,
    StreamerSpec,
    VariantSpec,
    WrapperSpec,
)
from ..core.reflection import components, template_defaults
from ..stl import _spelled, _split_arguments, element_type, std, string

__all__ = ["CXX", "FieldType", "RFieldPtr", "field_type", "refused_class", "unstorable_fields"]


class FieldType:
    """A field's type: the C++ name ROOT's files keep, and the number type of its values.

    A class type is a *record*: the type name is the class's, as the file keeps it,
    and what it holds is its members, each a field of its own - its base classes
    first, each a record ROOT names ``:_0``, ``:_1``. ROOT learns them from the
    class's dictionary, which is where :func:`field_type` reads them. A set or a
    map is a *collection*: an item field under it - for a map the ``std::pair``
    record of the key and the value - as a ``std::vector`` has, and a vector of
    a class is one too, over the class's record.
    """

    def __init__(
        self,
        cxx: str,
        dtype: np.dtype[Any] | None,
        vector: bool,
        members: Any = None,
        bits: int = 0,
        item: FieldType | None = None,
        precision: LowPrecisionSpec | None = None,
        array_size: int = 0,
        choices: tuple[FieldType, ...] = (),
        emulated: bool = False,
        untyped: bool = False,
    ) -> None:
        self.cxx, self.dtype, self.vector = cxx, dtype, vector
        self.untyped = bool(untyped)
        #: Whether a file's own description of the field rebuilt this type, rather than a
        #: dictionary: nothing here declared the class, so ROOT's field emulation stood in
        #: for it and the field's traits say so - and a writer refuses a model of one.
        self.emulated = bool(emulated)
        self.array_size = int(array_size)
        self.choices = choices
        self.nullable = cxx.startswith(("std::optional<", "std::unique_ptr<"))
        #: For a float or a double told to be stored in fewer bits, how it is stored;
        #: ``None`` for every other field, which keeps its own type's precision.
        self.precision = precision
        #: For a ``std::bitset``, how many bits an entry holds; zero for every other field.
        self.bits = bits
        #: For a record, its members - ``(name, FieldType)`` - in the class's order;
        #: ``None`` for every other kind of field, which holds a value of its own.
        self.members: tuple[tuple[str, FieldType], ...] | None = (
            None if members is None else tuple(members)
        )
        #: For a set or a map, the type of the item under it; ``None`` for every other
        #: kind of field. A map's item is the ``std::pair`` of its key and its value.
        self.item = item
        #: For a vector, the type of its items as a field of their own - made when the
        #: field is walked, and kept, so that the items can be stored in fewer bits.
        self.leaf: FieldType | None = None
        #: For a field that has no column of its own around one other - ROOT's
        #: ``REnumField``, whose ``_0`` holds the enumeration's underlying number, and its
        #: ``RAtomicField`` around the number an atomic holds - the field under it;
        #: ``None`` for every field whose own type holds the value.
        self.wrapped: FieldType | None = None
        #: For a record of a class the dictionary knows, its version and checksum, which
        #: ROOT writes on the class's field; ``None`` for a ``std::pair`` and the rest.
        self.stamp: tuple[int, int] | None = None
        #: An opaque ROOT record takes the place of the individual member columns.
        self.streamed = False
        #: Atomic fields keep a scalar value in their sole child.
        self.atomic = cxx.startswith("std::atomic<")
        #: The column representatives a field of this type was told to be stored in -
        #: ``[[ENTupleColumnType.kReal32]]`` for a float kept as a float - and nothing while
        #: the type's own default stands. It is the type's, so that a subfield met again on
        #: a later walk of the model, and the same field of a clone, still answers it.
        self.column_reps: list[list[int]] = []
        #: Which of those representatives the field is written from now on - ROOT's
        #: ``fPrincipalColumn``'s representation, which a writer may change between
        #: clusters. Zero, the type's own first representation, until it is told otherwise.
        self.primary_rep = 0

    @property
    def collection(self) -> bool:
        """Whether this is a set or a map: a field whose value is its items'."""
        return self.item is not None and not self.array_size and not self.nullable

    @property
    def array(self) -> bool:
        """Whether this is a fixed-size ``std::array<T, N>``."""
        return self.array_size > 0

    @property
    def product(self) -> bool:
        """Pairs and tuples store numbered fields and expose positional values."""
        return self.cxx.startswith(("std::pair<", "std::tuple<"))

    @property
    def mapped(self) -> bool:
        """Whether this is a map: a collection whose item is the ``std::pair`` of a key and
        the value kept under it, rather than the element a set holds."""
        return self.collection and _keyed(self.cxx)

    @property
    def multi(self) -> bool:
        """Whether this is a multimap or a multiset: an item may be there more than once, so
        one is inserted rather than assigned under a key."""
        return "multi" in self.cxx.partition("<")[0]

    @property
    def record(self) -> bool:
        """Whether this is a record: a class type, whose value is its members'."""
        return self.members is not None

    @property
    def width(self) -> int | None:
        """The bytes every value of this type adds to its columns, or ``None`` where that
        varies - a string, a vector, a set or a map, or a record holding one."""
        return _field_width(self)

    @property
    def value_size(self) -> int:
        """``sizeof(T)``: the bytes one value of this type takes, as C++ lays it out."""
        return _layout(self)[0]

    @property
    def alignment(self) -> int:
        """``alignof(T)``: the alignment one value of this type needs in memory."""
        return _layout(self)[1]

    @property
    def spec(self) -> Any:
        """What :meth:`xrdroot.WritableFile.rntuple` declares a field of this type with."""
        return _field_spec(self)

    def holder(self) -> Any:
        """A fresh value for an entry of this field: zero, empty, or an empty vector."""
        return _field_holder(self)

    def value(self, data: Any) -> Any:
        """A value as the file gives it, held as C++ holds this type.

        A view hands out what C++ would: a ``std::bitset`` of its bits, a vector of its
        items, a set or a map of its, and a record as an object of its class - the class
        the interpreter declared, whose members are the ones the file keeps.
        """
        if self.choices or self.nullable:
            return _selected(self, data)
        if self.record:
            return _record_value(self, data)
        if self.array_size and self.item is not None:
            return _array_value(self, data)
        if self.item is not None:
            return _collection_value(self, data)
        return self._leaf_value(data)

    def _leaf_value(self, data: Any) -> Any:
        if self.atomic:
            held = self.holder()
            held.store(_scalar_value(self, data))
            return held
        if isinstance(data, std.optional):
            # A macro's ``std::optional`` handed to the item of a tagged field: the value it
            # holds, or none at all, which is what the alternative's own column keeps. C++
            # says the same thing with ``std::optional::value()``, which an empty one cannot
            # be asked - so the emptiness is answered here rather than raised there.
            return None if not data.has_value() else self._leaf_value(data.value())
        if self.vector:
            return _vector_value(self, data)
        if self.bits:
            return std.bitset[self.bits](_bits(data))
        return _scalar_value(self, data)

    def zero(self) -> Any:
        if self.nullable:
            return None
        if self.choices:  # a std::variant holds its first alternative, default-made
            first = self.choices[0].holder()
            held = _variant_class(self)()
            held.assigned_at(0, first.value if isinstance(first, RFieldPtr) else first)
            return held
        if self.bits:
            return std.bitset[self.bits]()
        return "" if self.dtype is None else self.dtype.type(0).item()


#: The C++ name a vector of each number type is made with, by NumPy name.
#: The cppstd vector each kind of number is held in. An ``int8`` is a number to ROOT - its
#: column keeps numbers - so it is held as ``std::int8_t``, and not as the ``char`` cppstd
#: gives that width, whose items are the text of one character each.
CPP_ITEMS = {"float32": "float", "float64": "double", "bool": "bool", "int8": "int8_t",
             "uint8": "uint8_t", "int16": "short", "uint16": "unsigned short",
             "int32": "int", "uint32": "unsigned int", "int64": "long",
             "uint64": "unsigned long"}  # fmt: skip


def _refusal(whole: str) -> UnsupportedFeatureError:
    return UnsupportedFeatureError(
        f"An RNTuple field of type {whole} is not supported. "
        "Use a supported field type or declare the record and its member types first."
    )


def _number(text: str, whole: str) -> np.dtype[Any] | None:
    """The NumPy type of a number spelled ``text``, ``None`` for a string; else a refusal."""
    try:
        kind = element_type(text)
    except TypeError:
        raise _refusal(whole) from None
    if kind is string:
        return None
    if isinstance(kind, np.dtype) and kind.name in CXX:
        return kind
    raise _refusal(whole)


#: How a ``std::bitset<N>`` is spelled once the ``std::`` is off, its width inside.
BITSETS = "bitset<"

#: How a ``std::atomic<T>`` is spelled once the ``std::`` is off: the number it holds is
#: the column, and the field's type name keeps the atomic.
ATOMICS = "atomic<"

#: How a projected field that reads a collection's sizes is spelled, ROOT's own type name.
CARDINALITY = "ROOT::RNTupleCardinality<"

#: How a set or a map is spelled once the ``std::`` is off, and whether it is keyed.
COLLECTIONS = {
    "set": False,
    "multiset": False,
    "unordered_set": False,
    "unordered_multiset": False,
    "map": True,
    "multimap": True,
    "unordered_map": True,
    "unordered_multimap": True,
}

#: The cppstd template a set's, a map's or a vector of a class's holder is made with, by
#: the name it is spelled with. cppstd has no unordered multiset or multimap, and the
#: ordered one of the same kinds iterates its items the same way - a key with its value -
#: so a holder keeps them there; the field itself is written as the C++ type says.
HOLDERS = {
    "vector": "vector",
    "set": "set",
    "multiset": "multiset",
    "unordered_set": "unordered_set",
    "unordered_multiset": "multiset",
    "map": "map",
    "multimap": "multimap",
    "unordered_map": "unordered_map",
    "unordered_multimap": "multimap",
}


def _record_value(kind: FieldType, data: Any) -> Any:
    """A record as an object of its class, its members under their names - or, where no
    dictionary here declares the class, the members' values alone, as a ``dict``. A base
    class's members are the object's own, as C++ lays a derived object out."""
    if isinstance(data, bytes):
        from ..core.declared import made_from
        from .streaming import unpack

        return made_from(kind.cxx, unpack(kind.cxx, data))
    assert kind.members is not None
    if kind.product:
        return _product_value(kind, data)
    if not isinstance(data, Mapping):
        return data
    members = {
        name: member.value(data[key])
        for name, member in kind.members
        if (key := data_key(name, member)) in data
    }
    return _made_record(kind, members)


def _made_record(kind: FieldType, members: dict[str, Any]) -> Any:
    """The object a declared record becomes, or the plain members when no class is known."""
    made = _default_object(kind.cxx)
    if made is None:
        return members
    for name, held in members.items():
        if is_base(name):
            for inner, value in inherited(held).items():
                setattr(made, inner, value)
        else:
            setattr(made, name, held)
    return made


def is_base(name: str) -> bool:
    """Whether a record's member is a base class, which ROOT names ``:_0``, ``:_1``..."""
    return name.startswith(":")


def data_key(name: str, member: FieldType) -> str:
    """Where a record's member is in the values a file's reader gives: under its name, or for
    a base class under the class's - which is how a reader of the file names it."""
    return member.cxx if is_base(name) else name


def inherited(value: Any) -> dict[str, Any]:
    """A base class's members, by name: of the ``dict`` it was read as, or of its object."""
    return value if isinstance(value, dict) else vars(value)


def _has(made: Any, name: str) -> bool:
    """Whether an object holds a record's member: a base class always, it being the object."""
    return is_base(name) or hasattr(made, name)


def part(held: Any, name: str) -> Any:
    """A record's member of an object: the object itself for a base class, which C++ lays
    out inside it, and the attribute of that name for any other."""
    return held if is_base(name) else getattr(held, name)


def _selected(kind: FieldType, data: Any) -> Any:
    """A variant as C++ holds it: the alternative the value's tag names, with its value.

    The tag is kept rather than read back off the value, because two alternatives may be
    one Python type - a ``float`` and a ``std::optional<int>`` holding nothing - which is
    what makes ``ptr->index()`` the answer the file's column gave.
    """
    if kind.item is not None:  # an optional or a unique_ptr: its value, or nothing
        return _optional_value(kind.item, data)
    held = _variant_class(kind)()
    if data is None:  # no alternative holds it: a copy that threw left it valueless
        held.assigned_at(std.variant.valueless_index)
        return held
    index, item = data
    if not isinstance(index, (int, np.integer)) or not 0 <= index < len(kind.choices):
        raise ValueError(f"Invalid alternative {index!r} for {kind.cxx}.")
    held.assigned_at(int(index), kind.choices[index].value(item))
    return held


def _optional_value(kind: FieldType, data: Any) -> Any:
    """A value a nullable field is given, as the file keeps it: the value, or ``None``.

    A macro hands a field a filled ``std::optional`` - ``var1 = std::optional<int>(42)``, or
    the empty ``std::optional<int>()`` the package of a variant's alternative is - where a
    file's own column gives the value itself or nothing. So an optional the program made is
    read as the value it holds or as none at all, which is what ``std::optional::value()``
    would have to be asked for, and what the empty one cannot be asked at all.
    """
    if isinstance(data, std.optional):
        return kind.value(data.value()) if data.has_value() else None
    return None if data is None else kind.value(data)


def _collection_value(kind: FieldType, data: Any) -> Any:
    """A collection's items in the container an entry holds them in.

    A map's item is the ``std::pair`` of its key and its value, so a row of the file is a
    key and the value kept under it; a set's or a vector's item is the element itself, put
    in as a macro puts one in - inserted into a set, pushed back onto a vector. Each is
    made a value of the field's own type - an object of the class a record is - because a
    row of the file is the members' values, and what a view hands out is the object C++ would.
    """
    held = kind.holder()
    assert kind.item is not None
    rows = data.items() if isinstance(data, Mapping) else data
    if kind.mapped:
        (_, key_field), (_, value_field) = kind.item.members or ()
        for key, value in rows:
            pair = (key_field.value(key), value_field.value(value))
            if kind.multi:  # a key may come more than once: the pair is inserted
                held.insert(pair)
            else:
                held[pair[0]] = pair[1]
        return held
    append = held.push_back if is_vector(kind.cxx) else held.insert
    for item in rows:
        append(kind.item.value(item))
    return held


def _keyed(cxx: str) -> bool:
    """Whether a set's or a map's name is a map's: it holds a key with its value."""
    return COLLECTIONS.get(cxx.partition("<")[0].rpartition("::")[2], False)


def _vector_value(kind: FieldType, data: Any) -> Any:
    """A vector's items, in a ``std::vector`` of the field's own element type."""
    vector = kind.holder()
    vector.assign(data)
    return vector


def _scalar_value(kind: FieldType, data: Any) -> Any:
    """A number as the type the file keeps it as, or a string's text."""
    found = data.item() if isinstance(data, np.generic) else data
    return str(found) if kind.dtype is None else kind.dtype.type(found).item()


def _bits(data: Any) -> int:
    """The number a column of a ``std::bitset``'s bits is, lowest bit first."""
    return sum(int(bool(bit)) << at for at, bit in enumerate(data))


def _class_object(cxx: str) -> Any:
    """The class this session's interpreter makes of a C++ name, or ``None`` for no class.

    ROOT asks cling for the class a type name declares, which is how an instance of a
    template no dictionary registered - ``EdmHash<1>``, whose argument is an integer - is
    made on demand, and it is that class which says what the record's members are.
    """
    from ..stl import _resolve_root_type

    try:
        found = _resolve_root_type(cxx)
    except Exception:  # a name no class here answers, or one whose template no resolver knows
        return None
    return found if isinstance(found, type) else None


def _default_object(cxx: str) -> Any:
    """An object of a class the interpreter declared, default-constructed - or ``None``.

    ROOT reads the class's dictionary for both the members a record is laid out of and
    the object one is filled from, so what the file holds of a class nobody declared
    here is its members' zeros alone.
    """
    found = _class_object(cxx)
    if found is None:
        return None
    try:
        return found()
    except Exception:  # a class with no constructor a dictionary here gives: no object
        return None


def _member_holder(name: str, member: FieldType, made: Any) -> Any:
    """A record member's holder: what the object's own member holds, or the member's zero.

    ``made`` is the default-constructed object of the class the member belongs to, or
    ``None`` where no dictionary here declared that class.
    """
    value = None if made is None else (made if is_base(name) else getattr(made, name, None))
    if member.record:
        return {sub: _member_holder(sub, sub_kind, value) for sub, sub_kind in member.members or ()}
    held = member.holder()
    if value is None:
        return held
    if isinstance(held, RFieldPtr):  # a number, a string or a bitset: held by a pointer
        held.value = value
        return held
    return value  # a vector, a set or a map: the object's own, which a fill reads


def _resolved_type(spelled: str) -> Any:
    """A collection's element type as the object a fill holds: an ``std::array<T, N>`` is the
    ``array<T, N>`` this library makes of it, not the ``vector<T>`` a standard library's own
    table of templates would make of a name it never learned.
    """
    from ..stl import _resolve_root_type

    try:
        found = _resolve_root_type(spelled)
    except Exception:
        return spelled
    return spelled if found is None else found


def _container_class(cxx: str) -> Any:
    """The cppstd class an entry of a collection field holds its items in.

    A ``std::vector`` and ROOT's ``RVec`` are the one object here, as the two fields are
    the one layout: what the file records is the name the declaration spelled.
    """
    head, _sep, rest = cxx.partition("<")
    name = "vector" if "RVec" in head else head.rpartition("::")[2]
    template = getattr(std, HOLDERS[name])
    spelled = [one.strip() for one in _split_arguments(rest[:-1])]
    arguments = [_resolved_type(one) for one in spelled]
    try:
        return template[arguments[0]] if len(arguments) == 1 else template[tuple(arguments)]
    except TypeError:
        # A class that is no stand-in of cppstd's - ROOT's own TObject, which the file keeps
        # as the members it has - is held as the C++ name it was declared with, as a vector
        # of pointers to a class is: what is pushed into it is the object itself.
        return template[spelled[0]] if len(spelled) == 1 else template[tuple(spelled)]


def _bitset(text: str) -> int | None:
    """How many bits a ``std::bitset`` is of, or ``None`` if ``text`` is no bitset's name."""
    if not text.startswith(BITSETS) or not text.endswith(">"):
        return None
    written = text[len(BITSETS) : -1].strip()
    return int(written) if written.isdigit() else None


#: How a vector's C++ name starts, however it is spelled.
VECTORS = ("vector<", "std::vector<", "ROOT::VecOps::RVec<", "ROOT::RVec<", "RVec<")

#: ROOT's ``RVec.hxx`` typedefs of ``ROOT::VecOps::RVec``, by the name a macro writes: the
#: dictionary resolves the typedef, so the field - and the file - keeps the template's name.
RVEC_ALIASES = {"ROOT::RVecB": "bool", "ROOT::RVecC": "char", "ROOT::RVecD": "double",
                "ROOT::RVecF": "float", "ROOT::RVecI": "int", "ROOT::RVecL": "std::int64_t",
                "ROOT::RVecLL": "std::int64_t", "ROOT::RVecU": "unsigned int",
                "ROOT::RVecUL": "std::uint64_t", "ROOT::RVecULL": "std::uint64_t"}  # fmt: skip

#: The name a vector's field is written under. ROOT has a field class of its own for an
#: ``RVec`` - ``RRVecField`` - so a file keeps the name the macro's type spells, and the
#: two are read and written alike; what differs is only what the file says the field is.
VECTOR_HEADS = {"vector": "std::vector", "rvec": "ROOT::VecOps::RVec"}


def is_vector(cxx: Any) -> bool:
    """Whether a type name is a vector's - a ``std::vector`` or the ``RVec`` ROOT also has."""
    return str(cxx).startswith(VECTORS)


def vector_head(text: str) -> str:
    """The name an instantiated vector is written under: the RVec's own, or ``std::vector``."""
    head = text.partition("<")[0]
    return VECTOR_HEADS["rvec"] if "RVec" in head else VECTOR_HEADS["vector"]


def _empty_base(name: str, member: FieldType) -> bool:
    """Whether a record's member is a base class that holds nothing of its own.

    C++ gives an empty base class no room in the object that derives from it - the
    empty-base optimisation a standard layout type has had since C++11 - so it takes no
    byte of ``sizeof``: ``TestEBO``'s ``EmptyStruct`` base beside a ``std::uint64_t``
    member is eight bytes, not sixteen.
    """
    return is_base(name) and member.members == () and not member.bits and not member.dtype


#: Shorthand names used in translated declarations and nested fields.
_RVEC_TYPES = {
    prefix + "RVec" + suffix: f"ROOT::RVec<{item}>"
    for prefix in ("", "ROOT::", "ROOT::VecOps::")
    for suffix, item in (("I", "int"), ("F", "float"), ("D", "double"),
                         ("B", "bool"), ("L", "long"), ("C", "char"),
                         ("U", "unsigned int"), ("UL", "unsigned long"),
                         ("LL", "long long"), ("ULL", "unsigned long long"))
}


def _record_width(members: tuple[tuple[str, FieldType], ...]) -> int | None:
    """Total fixed byte width of a record's members, or ``None`` if any varies."""
    widths = [member.width for name, member in members if not _empty_base(name, member)]
    return None if None in widths else sum(cast(list[int], widths))


def _field_width(kind: FieldType) -> int | None:
    """Fixed byte width of ``kind``, or ``None`` for variable-length fields."""
    if kind.members is not None:
        return None if kind.streamed else _record_width(kind.members)
    if kind.array_size and kind.item is not None:
        inner = kind.item.width
        return None if inner is None else inner * kind.array_size
    if kind.item is not None or kind.vector or kind.dtype is None:
        return kind.bits or None
    return int(kind.dtype.itemsize)


def _align_up(size: int, align: int) -> int:
    """``size`` rounded up to the next multiple of ``align``."""
    return -(-size // align) * align


def _struct_layout(parts: list[tuple[int, int]]) -> tuple[int, int]:
    """A struct's fields laid out as C++ lays them: each at the next offset its alignment
    allows, the whole rounded up to the strictest, and an empty one a single byte."""
    offset, align = 0, 1
    for size, own in parts:
        offset = _align_up(offset, own) + size
        align = max(align, own)
    return _align_up(max(offset, 1), align), align


def _tagged_layout(parts: list[tuple[int, int]], tag: tuple[int, int]) -> tuple[int, int]:
    """``std::variant``'s and ``std::optional``'s: room for the largest alternative, then
    the tag - libc++ keeps a four-byte ``int`` for a variant's and a byte for an optional's.
    """
    size = max((part[0] for part in parts), default=0)
    align = max([part[1] for part in parts] + [tag[1]])
    return _align_up(_align_up(size, tag[1]) + tag[0], align), align


def _bitset_layout(bits: int) -> tuple[int, int]:
    """libc++'s ``std::bitset<N>``: as many 64-bit words as the bits need, one at the least."""
    word = _STANDARD["std::vector"][1]
    return max(1, -(-bits // (word * 8))) * word, word


def _standard_layout(cxx: str) -> tuple[int, int]:
    """The size and alignment of a container, as libc++ holds its pointers: a vector, a
    set and a map three of them, an unordered one five."""
    return _STANDARD.get(cxx.split("<", 1)[0], _STANDARD["std::vector"])


def _layout(kind: FieldType) -> tuple[int, int]:
    """What ``sizeof(T)`` and ``alignof(T)`` answer for this field's C++ type.

    libc++'s numbers, as :mod:`xrdroot.pycxx.sizes` has them - the same tables the
    translator reads a ``sizeof`` in a macro from, so that a field's ``GetValueSize()``
    and the ``sizeof`` beside it in a test agree: a number is its width, a ``std::string``
    or a container the pointers libc++ holds, a record its members laid out as a struct's,
    a ``std::variant`` its largest alternative with the tag beside it, and a
    ``std::optional`` its value and a byte.
    """
    if kind.choices:
        return _tagged_layout([_layout(choice) for choice in kind.choices],
                              _TAGGED["std::variant"])
    if kind.nullable:
        inner = () if kind.item is None else (_layout(kind.item),)
        return _tagged_layout(list(inner), _TAGGED["std::optional"])
    if kind.members is not None:
        return _record_layout(kind.members)
    if kind.wrapped is not None:
        return _layout(kind.wrapped)
    return _leaf_layout(kind)


def _record_layout(members: tuple[tuple[str, FieldType], ...]) -> tuple[int, int]:
    """A record's members laid out as a struct's, an empty base class taking no room."""
    return _struct_layout([_layout(member) for name, member in members
                           if not _empty_base(name, member)])  # fmt: skip


def _leaf_layout(kind: FieldType) -> tuple[int, int]:
    """The layout of a field whose own type holds its value: an array, a bitset, a
    container, a number, or a string."""
    if kind.array_size and kind.item is not None:
        size, align = _layout(kind.item)
        return size * kind.array_size, align
    if kind.bits:
        return _bitset_layout(kind.bits)
    if kind.item is not None or kind.vector:
        return _standard_layout(kind.cxx)
    if kind.dtype is not None:
        return int(kind.dtype.itemsize), int(kind.dtype.itemsize)
    return _STANDARD["std::string"]


def _item_spec(kind: FieldType) -> Any:
    """Writer spec for a fixed-size array or variable-length collection field."""
    assert kind.item is not None
    if kind.array_size:
        return ArraySpec(kind.cxx, kind.item.spec, kind.array_size)
    return CollectionSpec("" if kind.untyped else kind.cxx, kind.item.spec)


def _field_spec(kind: FieldType) -> Any:
    """Convert a :class:`FieldType` into the declaration ``WritableFile.rntuple`` takes."""
    if kind.streamed:
        return StreamerSpec(kind.cxx, kind.stamp)
    if kind.choices:
        return VariantSpec(*(option.spec for option in kind.choices))
    if kind.precision is not None:
        return kind.precision
    if kind.record:
        assert kind.members is not None
        return RecordSpec(kind.cxx, [(n, m.spec) for n, m in kind.members], kind.stamp)
    if kind.item is not None:
        return _item_spec(kind)
    return _leaf_spec(kind)


def _leaf_spec(kind: FieldType) -> Any:
    if kind.wrapped is not None:
        # A field with no column of its own around one other - ROOT's ``REnumField`` around
        # the enumeration's number, its ``RAtomicField`` around an atomic's - is written as
        # the wrapper it is: the field keeps its own name, and ``_0`` under it is the field
        # the column belongs to.
        return WrapperSpec(kind.cxx, kind.wrapped.spec)
    if kind.atomic:
        assert kind.leaf is not None
        return WrapperSpec(kind.cxx, kind.leaf.spec)
    if kind.leaf is not None and kind.leaf.precision is not None:
        return [kind.leaf.precision]
    return _rvec_or_leaf_spec(kind)


def _rvec_or_leaf_spec(kind: FieldType) -> Any:
    """An RVec of numbers is a collection under its own spelling; anything else is its column."""
    if kind.vector and kind.dtype is not None and kind.cxx.startswith("ROOT::VecOps::RVec<"):
        return CollectionSpec(kind.cxx, kind.dtype)
    return kind.cxx if (kind.bits or kind.dtype is not None) else str


def _product_value(kind: FieldType, data: Any) -> Any:
    members = kind.members or ()
    values = tuple(m.value(v) for (_, m), v in zip(members, data, strict=True))
    if kind.cxx.startswith("std::pair<"):
        return std.pair[members[0][1].cxx, members[1][1].cxx](*values)
    return values


def _product_holder(kind: FieldType) -> Any:
    fields = kind.members or ()
    if kind.cxx.startswith("std::pair<"):
        return std.pair[fields[0][1].cxx, fields[1][1].cxx]()
    held = RFieldPtr(kind)
    items = [item.holder() for _, item in fields]
    held.value = tuple(v.value if isinstance(v, RFieldPtr) else v for v in items)
    return held


@cache
def _vector_storage(item: str) -> type:
    """An entry owns the vector. Assignment through GetPtr keeps that vector in place."""
    vector = std.vector[item]
    return type(vector.__name__, (vector,), {"_assign": vector.assign, "__slots__": ()})


class _ListHolder(list[Any]):
    """A container an entry holds where cppstd has no stand-in for its items.

    A ``std::bitset`` and a tagged alternative are values of their own, not element
    types a ``std::vector`` of cppstd's can be made of, so the items are kept in a list
    that answers what a macro asks of a vector: ``push_back``, ``emplace_back``,
    ``size`` and ``at``.
    """

    push_back = list.append
    emplace_back = list.append

    def size(self) -> int:
        return len(self)

    def at(self, index: int) -> Any:
        return self[index]


class _ChoiceVector(_ListHolder):
    """A vector over a tagged field keeps the alternative index with every element.

    A ``std::variant`` converts from any of its alternatives, so a vector of variants takes
    one as readily as a variant - ``emplace_back(std::optional<int>(42))`` - and an item
    that is no variant of the field's is held as the alternative it is, with the tag that
    alternative's index is.
    """

    #: The tagged field the items are held as, which the entry hands to the vector it makes.
    kind: FieldType

    def __init__(self, kind: FieldType) -> None:
        super().__init__()
        self.kind = kind

    def push_back(self, value: Any) -> None:
        self.append(self._alternative(value))

    emplace_back = push_back

    def _alternative(self, value: Any) -> Any:
        """``value`` as this vector's items are held: a variant, or the alternative it is.

        A ``std::optional`` field's item is the value or nothing, which is what an entry
        keeps; a variant's is the variant, made of the alternative the program named -
        the converting constructor C++ would have used - or the variant itself when it is
        already one of these alternatives, which is what a read hands the vector.
        """
        if not self.kind.choices:
            return value
        if isinstance(value, _variant_class(self.kind)):
            return value
        return _variant_of(self.kind, value)


def _variant_of(kind: FieldType, value: Any) -> Any:
    """A variant of ``kind``'s alternatives holding ``value``, as C++'s constructor makes one.

    A value that is no number or string of its own - an ``std::optional``, a variant - takes
    the alternative whose shape it is, because a variant here matches a value by its Python
    kind alone and an ``std::optional<int>`` is not a ``float``.
    """
    held = _variant_class(kind)()
    held.assigned_at(_alternative_index(kind, value), value)
    return held


def _alternative_index(kind: FieldType, value: Any) -> int:
    """Which of ``kind``'s alternatives C++'s converting constructor takes for ``value``."""
    for at, choice in enumerate(kind.choices):
        if choice.nullable and (value is None or isinstance(value, cast(Any, std.optional))):
            return at
        if choice.choices and isinstance(value, cast(Any, std.variant)):
            return at
    made = _variant_class(kind)(value)  # a number, a string or a record: the engine's own
    return int(made.index())


def _choice_item(kind: FieldType) -> FieldType:
    """The tagged field a vector's items are held as, walked down the collections above it."""
    while is_vector(kind.cxx) and kind.item is not None:
        kind = kind.item
    return kind


def _item_holder(kind: FieldType) -> Any:
    """Construct a fresh default holder for an array or collection field."""
    assert kind.item is not None
    if kind.untyped or not kind.cxx:
        return _ListHolder()
    if _choice_vector(kind):
        return _ChoiceVector(_choice_item(kind))
    if kind.array_size:
        return _array_holder(kind.item, kind.array_size)
    if kind.item.bits:  # a bitset is a value of its own, not an element type
        return _ListHolder()
    return _container_class(kind.cxx)()


def _vector_holder(kind: FieldType) -> Any:
    """Construct a fresh default holder for a numeric vector or RVec field."""
    rvec = _rvec_class_of(kind.cxx)
    if rvec is not None:
        return rvec()
    return _vector_storage(CPP_ITEMS[str(kind.dtype)])()


def _field_holder(kind: FieldType) -> Any:
    """Construct a fresh default entry holder for ``kind``."""
    if kind.record:
        return _record_holder(kind)
    if kind.nullable:
        return RFieldPtr(kind)
    if kind.item is not None:
        return _item_holder(kind)
    if kind.atomic:
        return std.atomic[CPP_ITEMS[str(kind.dtype)]]()
    if kind.vector:
        return _vector_holder(kind)
    return RFieldPtr(kind)


def _rvec_class_of(cxx: str) -> Any:
    """ROOT's ``RVec`` class of a field declared as one, or ``None`` for a plain vector.

    A field of ``ROOT::VecOps::RVec<T>`` keeps its items in an ``RVec``, as C++ holds one:
    ``*v == ROOT::RVec<int>{1, 2, 3}`` answers an element for each element, where a
    ``std::vector``'s ``==`` answers one ``bool`` for the whole of it - and ``All`` of a
    single ``bool`` is not the mask a macro computes. A ``std::vector<T>`` field keeps them
    in a vector, as it did before.
    """
    if "RVec" not in cxx.partition("<")[0]:
        return None
    from ..stl import _resolve_root_type

    return _resolve_root_type(cxx)


def _record_holder(kind: FieldType) -> Any:
    if kind.product:
        return _product_holder(kind)
    assert kind.members is not None
    made = _default_object(kind.cxx)
    if made is not None and all(_has(made, name) for name, _ in kind.members):
        return made
    return {name: _member_holder(name, member, made) for name, member in kind.members}


class _ArrayItems(list[Any]):
    """A ``std::array<T, N>`` whose items are holders rather than plain numbers.

    A list, because that is what the items are here, and with the ``value`` a macro writes
    through: ``*p = {...}`` copies into the array element by element, which is what C++
    does - the array the entry holds stays the same array, as an array the length of which
    is part of its type must. Without it the assignment would land on the list itself, and
    a ``std::array`` would hold the object that was assigned to it rather than its items.
    """

    __slots__ = ()

    @property
    def value(self) -> _ArrayItems:
        return self

    @value.setter
    def value(self, given: Any) -> None:
        items = list(given)
        if len(items) != len(self):
            raise ValueError(
                f"a std::array of {len(self)} items is given {len(items)}: the length of a "
                f"std::array is part of its type, and C++ has no assignment of another "
                f"number of items"
            )
        for at, one in enumerate(items):
            self[at] = one

    def at(self, at: Any) -> Any:
        """``array.at(i)``: an item, refusing an index outside the array as C++ does."""
        index = int(at)
        if not 0 <= index < len(self):
            raise IndexError(f"array::at: __n (which is {index}) >= _Nm (which is {len(self)})")
        return self[index]


def _array_holder(item: FieldType, size: int) -> Any:
    """A fresh ``std::array<T, N>`` holder for a fixed-size array field."""
    if item.dtype is not None and not item.vector:
        element = "char" if item.cxx == "char" else CPP_ITEMS[str(item.dtype)]
        return std.array[element, size]()
    return _ArrayItems(item.holder() for _ in range(size))


def _array_value(kind: FieldType, data: Any) -> Any:
    """A fixed-size ``std::array<T, N>`` populated from the file's entry row."""
    assert kind.item is not None
    held = _array_holder(kind.item, kind.array_size)
    for idx, elem in enumerate(data):
        held[idx] = kind.item.value(elem)
    return held


def _fixed_array(text: str) -> tuple[str, int] | None:
    """Parse ``array<T, N>`` (after stripping ``std::``) into ``(T, N)`` or ``None``."""
    if not text.startswith("array<") or not text.endswith(">"):
        return None
    args = _split_arguments(text[len("array<") : -1])
    if len(args) != 2 or not args[1].strip().isdigit():
        return None
    return args[0].strip(), int(args[1].strip())


#: The alternatives a ``std::variant`` field may hold. ROOT's ``RVariantField`` keeps the
#: tag in a byte, which most compilers give up at 255 alternatives - MSVC at 128 - so
#: ``kMaxVariants`` is 125 and a wider variant has no field to be written with.
MAX_VARIANT_ALTERNATIVES = 125

#: The type names a C++ compiler lays out and ROOT's ``Create`` has no branch for: a
#: ``long double``'s width is the platform's, so no field of it is written - and ROOT
#: says so as an unknown type, not as one it knows and cannot store.
_NO_FIELD_TYPE = frozenset({"long double"})

#: ROOT's ``TClass::kHasTClassInit``: the state a class with a **compiled dictionary** reports,
#: where ``kInterpreted`` (3) is a declaration the session made and no dictionary describes.
DICTIONARIED_STATE = 4


def _class_missing(text: str) -> bool:
    """Whether a class-like name is one no dictionary in the session describes.

    A component of a type name is a class when it is capitalised, so a misspelt
    ``flaot`` is not one; a class nothing describes has no dictionary, and that is what
    makes its name unknown rather than one ROOT knows and cannot store.
    """
    if not _is_class(text):
        return False
    from ..core.reflection import TClass

    found = TClass.GetClass(text)
    return found is None or not found.HasDictionary() or TClass.GetDict(text) is None


def refused_class(cxx: Any) -> str:
    """ROOT's own reason for refusing an RNTuple field of a class type, and ``""`` when it has none.

    ``RFieldMeta::EnsureValidClass`` asks the class table for the type, and a name nothing in
    the session describes has no class to lay a record out from - ROOT says so as "no I/O
    support for type X". ``EnsureValidUserClass`` then refuses ``TObject`` itself, which is
    only reachable through ``RField<TObject>``, and a class no member-wise write can split -
    one a custom streamer hides (``TString``, ``TGraph``) - while an **empty** class, whose
    size is one byte at most, is stored all the same.

    Only a field the writer makes is refused: a reader's fields come from a file, which holds
    the class's own layout and needs no dictionary of the session's. A name spelled as a template
    is left to the kit's own vocabulary - ``ROOT::RVec<int>`` is a field of ROOT's own, not a
    class its table has to describe - and a lower-case name is no class of ROOT's at all
    (``std::string``). A **qualified** class name is asked of the table like any other: ROOT's
    ``TClass::GetClass("my::Struct")`` answers nothing for a class no dictionary describes.
    """
    text = _spelled(str(cxx))
    if "<" in text or not _is_class(text) or _rvec_spelling(text) is not None:
        return ""
    if text == "TObject":
        return "TObject is only supported through RField<TObject>"
    if _undescribed(text):
        return f"RField: no I/O support for type {text}"
    answers = _split_and_size(text)
    if answers is None:
        return ""
    unsplit, size = answers
    if unsplit and size > 1:
        return f"{text} cannot be stored natively in RNTuple"
    return ""


def _split_and_size(text: str) -> tuple[bool, int] | None:
    """Whether a class cannot be split and how many bytes it holds, or ``None`` when its
    dictionary is one xrdroot cannot read - and then nothing says it cannot be stored."""
    from ..core.reflection import TClass

    try:
        found = cast("TClass", TClass.GetClass(text))
        return not found.CanSplit(), found.Size()
    except Exception:  # a dictionary xrdroot cannot read: neither answer is known
        return None


def _undescribed(text: str) -> bool:
    """Whether nothing in the session describes this class: no layout a file gave it, no
    declaration the interpreter holds, and no dictionary the class table can answer.

    ``TClass::GetClass`` is asked last because it is the one that **loads** a dictionary within
    reach - ``build dictionary``'s ``libNAME.xrdlib`` sitting in the working directory, as
    ROOT's own dictionary would - and answers a class with no dictionary at all just the same,
    which is why the state it reports is what decides.
    """
    from ..core.declared import find_class
    from ..core.reflection import FILE_INFOS, TClass

    if text in FILE_INFOS or find_class(text) is not None:
        return False
    try:
        return int(cast("TClass", TClass.GetClass(text)).GetState()) < DICTIONARIED_STATE
    except Exception:  # a class the table cannot describe at all: nothing describes it
        return True


def _class_members(cxx: str) -> tuple[list[Any], list[str]]:
    """What a class's dictionary declares: its data members, and the bases a macro made.

    A dictionary the kit cannot read declares nothing, and then a record holds no
    member of it; a library's base - ``TObject`` - is no member of any record here.
    """
    from ..core.reflection import TClass

    try:
        found = TClass.GetClass(cxx)
        declared = [] if found is None else found._fields()
        bases = [] if found is None else [b for b in found._base_names() if _declared(b)]
    except Exception:  # a dictionary xrdroot cannot read: no member of it is known
        return [], []
    if not declared and not bases:
        return _made_members(cxx)
    return list(declared), list(bases)


def _made_members(cxx: str) -> tuple[list[Any], list[str]]:
    """The members of a class the interpreter makes on demand, or nothing for no such class.

    A template's instance that a dictionary registered no class for - ``EdmHash<1>`` - is
    made by the interpreter when the name is asked for, and its translation is where its
    members are: ROOT answers them from cling, which has the same declaration.
    """
    made = _class_object(cxx)
    layout = getattr(made, "_cxx_layout_", None)
    if layout is None:
        return [], []
    _own, bases, fields = layout
    if any(_squashed(str(spelled)) in _parameters(cxx) for _n, spelled, _c, _d in fields):
        # The translation under the name is the template's own, its members still the
        # parameters' names - no instance of it - and a parameter is no type a field is.
        return [], []
    return [tuple(one) for one in fields], [str(base) for base in bases if _declared(str(base))]


def _parameters(cxx: str) -> frozenset[str]:
    """The names a class template declares its parameters by, and none for a plain class."""
    declared = template_defaults(cxx.split("<", 1)[0])
    return frozenset(declared[0]) if declared is not None else frozenset()


def _member_spellings(cxx: str) -> list[tuple[str, str]]:
    """The names and type names of the data members a class's dictionary declares.

    A member's type is not resolved here: a check walks the members itself, and one
    member whose type no field can hold must not stop the others being reported.
    """
    declared, _bases = _class_members(cxx)
    return [(str(name), str(spelled)) for name, spelled, _comment, _dims in declared]


def _why_no_field(qualified: str, type_name: str, text: str) -> list[tuple[str, str, str]]:
    """ROOT's reason a type name no field can hold is not a field's.

    A type of the standard library that RNTuple has no field for - ``std::random_device``
    - is one ROOT knows and cannot store; a name that is no type at all - ``flaot`` - is
    one it does not know, which it says differently.
    """
    if not _is_class(text) and "::" not in type_name:
        return [(qualified, type_name, f"unknown type: {type_name}")]
    return [(qualified, type_name, f"{type_name} is not supported")]


def _unstorable_members(
    qualified: str, type_name: str, text: str, seen: frozenset[str]
) -> list[tuple[str, str, str]]:
    """The members of a record that no field can hold, or the reason the record is not one.

    A class the dictionary describes is a record, and a walk of it reports what of each
    member is not storable, member by member, as ROOT's walk of the field tree does.
    """
    members = [] if type_name.startswith("std::") else _member_spellings(type_name)
    # A class holding itself by value is one the walk has already reported, and one no
    # dictionary describes has no member to walk into: neither has a member to report.
    if not members or type_name in seen:
        return _why_no_field(qualified, type_name, text)
    inner = seen | {type_name}
    return [
        found
        for member, spelled in members
        for found in unstorable_fields(f"{qualified}.{member}", spelled, inner)
    ]


def unstorable_fields(
    qualified: str, type_name: str, seen: frozenset[str] = frozenset()
) -> list[tuple[str, str, str]]:
    """What of a type an RNTuple cannot store, as ``(field name, type name, why)`` triples.

    ROOT's ``RFieldBase::Check`` makes the field a type name declares and lets a part
    its dictionary cannot describe stand as an ``RInvalidField`` rather than throw, then
    reports every one a walk of the field tree finds: the field itself where its type is
    unknown, or the members of a record whose class is known and whose member types are
    not - ``Unsupported`` holds a ``std::chrono::time_point`` and a ``std::random_device``.
    Nothing here is raised, so a check reports every reason a type is not storable.
    """
    name = " ".join(str(type_name).split())
    if not name:
        return [(qualified, "", f"no type name specified for field '{qualified}'")]
    text = _spelled(name)
    if text.startswith("array<") and _fixed_array(text) is None:
        return [(qualified, name, "the template list for std::array must have exactly "
                 "two elements")]
    if text in _NO_FIELD_TYPE:
        return [(qualified, name, f"unknown type: {name}")]
    if _class_missing(text):
        return [(qualified, name, f"unknown type: {name}")]
    try:
        field_type(name, seen)
    except UnsupportedFeatureError:
        return _unstorable_members(qualified, name, text, seen)
    return []


#: ROOT's own names for an ``RVec`` of each number - ``ROOT::RVecI`` is
#: ``ROOT::VecOps::RVec<int>`` - which a macro's ``MakeField<ROOT::RVecI>`` names.
RVEC_SPELLINGS = {"RVecB": "bool", "RVecC": "char", "RVecD": "double", "RVecF": "float",
                  "RVecI": "int", "RVecL": "long", "RVecS": "short"}  # fmt: skip


def _rvec_spelling(text: str) -> str | None:
    """The type an ``RVec`` of a number is named by, or ``None`` for any other name."""
    scope, _, head = text.rpartition("::")
    if head not in RVEC_SPELLINGS or scope not in ("ROOT", "ROOT::VecOps"):
        return None
    return f"ROOT::VecOps::RVec<{RVEC_SPELLINGS[head]}>"


def _special_type(text: str, seen: frozenset[str]) -> FieldType | None:
    """Resolve wrapped and fixed-width C++ types, or ``None`` if ``text`` is not one."""
    if text.startswith("ROOT::RNTupleCardinality<") and text.endswith(">"):
        return _cardinality_type(text, seen)
    if text.startswith(ATOMICS) and text.endswith(">"):
        return _atomic_type(text, seen)
    bits = _bitset(text)
    if bits is not None:
        return FieldType(f"std::{BITSETS}{bits}>", None, False, bits=bits)
    fixed = _fixed_array(text)
    if fixed is not None:
        return _array_type(fixed, seen)
    return None


def field_type(cxx: Any, seen: frozenset[str] = frozenset()) -> FieldType:
    """The field type a C++ type name declares: ``int`` is ROOT's ``std::int32_t``.

    An array written as C++ writes it - ``float[2]``, ``int[2][3]`` - is the
    ``std::array`` its items make of it, as the normalised name of the same type is:
    a macro asks for a field of it by the spelling it gave the type, and the file
    keeps the one the items make.

    ``seen`` is the classes already being laid out, so that a class holding one of
    itself by value - which no RNTuple record can be written from - is refused
    rather than descended into for ever.
    """
    text = _spelled(_written_array(str(cxx)))
    spelled = _rvec_spelling(text)
    if spelled is not None:
        return field_type(spelled, seen)
    if text.startswith(("variant<", "optional<", "unique_ptr<")):
        return _alternative_type(text, seen)
    special = _special_type(text, seen)
    if special is not None:
        return special
    return _structured_type(text, str(cxx), seen)


def _written_array(cxx: str) -> str:
    """The type an array suffix names, in the ``std::array`` form the file keeps.

    A macro writes ``float[2]`` and ``int[2][3]``; the normalised name of either is
    the ``std::array`` of what the items make, outermost first, which is what a field
    of that type is called.
    """
    return normalised_name(cxx) if "[" in cxx else cxx


def _cardinality_type(text: str, seen: frozenset[str]) -> FieldType:
    """A projected field that reads a collection's sizes: it keeps ROOT's type name, which
    is how a file records the field, and takes the number type of the count it holds."""
    counted = field_type(text.partition("<")[2][:-1], seen)
    return FieldType(f"{CARDINALITY}{counted.cxx}>", counted.dtype, False)


def _atomic_type(text: str, seen: frozenset[str]) -> FieldType:
    """``std::atomic<T>``, stored as T's column and keeping its own type name - the
    number's name normalised, since ROOT names the field by its subfield:
    ``std::atomic<long>`` is ``std::atomic<std::int64_t>`` in the file."""
    inner = field_type(text.partition("<")[2][:-1], seen)
    if inner.dtype is None or inner.vector or inner.record or inner.collection:
        raise _refusal(f"std::atomic<{inner.cxx}>")
    made = FieldType(f"std::atomic<{inner.cxx}>", inner.dtype, False)
    made.wrapped = inner
    return made


def _array_type(fixed: tuple[str, int], seen: frozenset[str]) -> FieldType:
    """A ``std::array<T,N>``, written by the name its items make of it."""
    item = field_type(fixed[0], seen)
    return FieldType(
        f"std::array<{item.cxx},{fixed[1]}>", None, False, item=item, array_size=fixed[1]
    )


def _structured_type(text: str, cxx: str, seen: frozenset[str]) -> FieldType:
    if text.startswith(("pair<", "tuple<")) and text.endswith(">"):
        return _product(text, seen)
    alias = RVEC_ALIASES.get(text)
    if alias is not None:
        return _vector_type(f"RVec<{alias}>", str(cxx), seen)
    found = _collection(text)
    if found is not None:
        return _collection_type(*found, str(cxx), seen)
    if text.startswith(VECTORS) and text.endswith(">"):
        return _vector_type(text, str(cxx), seen)
    return _plain_or_record(text, str(cxx), seen)


def _choice_vector(kind: FieldType) -> bool:
    while is_vector(kind.cxx) and kind.item is not None:
        kind = kind.item
    return bool(kind.choices) or kind.nullable


def _alternative_type(text: str, seen: frozenset[str]) -> FieldType:
    head, _, rest = text.partition("<")
    if not rest.endswith(">") or not rest[:-1]:
        raise _refusal(text)
    kinds = tuple(field_type(arg, seen) for arg in _split_arguments(rest[:-1]))
    name = f"std::{head}<{','.join(kind.cxx for kind in kinds)}>"
    if head == "variant":
        _check_variant_alternatives(kinds)
        return FieldType(name, None, False, choices=kinds)
    if len(kinds) != 1:
        raise _refusal(text)
    return FieldType(name, None, False, item=kinds[0])


def _check_variant_alternatives(kinds: tuple[FieldType, ...]) -> None:
    """Refuse a variant wider than ROOT's ``RVariantField`` can tag, as its constructor does.

    ROOT keeps the alternative's index in the tag its compiler lays a ``std::variant``
    out with, and refuses more than ``kMaxVariants`` of them rather than write a tag
    that wraps: the file would say the entry holds an alternative it does not.
    """
    if 0 < len(kinds) <= MAX_VARIANT_ALTERNATIVES:
        return
    from .model import RException

    raise RException(
        f"invalid number of variant fields (outside [1..{MAX_VARIANT_ALTERNATIVES}])"
    )


#: The byte-wide types that are not the integer of their width, by the spelling a macro
#: wrote: ROOT gives a ``char`` a column of characters and a ``std::byte`` a column of
#: bytes, where ``signed char`` and ``unsigned char`` resolve to ``std::int8_t`` and
#: ``std::uint8_t`` and have the number's own columns. ``int8_t`` is one of those:
#: resolving the typedef gives ``signed char``, so only the name written is a ``char``.
BYTES = {
    "byte": ("std::byte", np.dtype("uint8")),
    "std::byte": ("std::byte", np.dtype("uint8")),
    "char": ("char", np.dtype("int8")),
    "Char_t": ("char", np.dtype("int8")),
}  # fmt: skip


def _byte(cxx: str) -> tuple[str, np.dtype[Any]] | None:
    """The name and the NumPy type of a byte-wide type a macro wrote, or ``None``.

    Read off the spelling as written and never off the type it resolves to: a ``Char_t``
    is a ``char``, while ``int8_t`` resolves to ``signed char`` and is a ``std::int8_t``
    - the one is the name of a type of ROOT's own, the other a typedef of an integer.
    """
    return BYTES.get(_squashed(str(cxx)))


def _number_name(text: str, found: np.dtype[Any]) -> str:
    """The name ROOT's files keep for the number spelled ``text``.

    A ``char`` stays a ``char`` and a ``std::byte`` a byte - their columns are not the
    integers' of that width - and every other number is the fixed-width name of its column.
    """
    kept = BYTES.get(text)
    return kept[0] if kept is not None else CXX[found.name]


def _plain_or_record(text: str, cxx: str, seen: frozenset[str]) -> FieldType:
    kept = _byte(cxx)
    if kept is not None:
        return FieldType(kept[0], kept[1], False)
    try:
        found = _number(text, cxx)
    except UnsupportedFeatureError:
        enumerated = _enumeration(text, cxx, seen)
        if enumerated is not None:
            return enumerated
        if not _is_class(text):
            raise
        from ..core.reflection import dictionary_name

        return _record(dictionary_name(text), seen)
    return FieldType("std::string" if found is None else _number_name(text, found), found, False)


def _product(text: str, seen: frozenset[str]) -> FieldType:
    head, _, rest = text.partition("<")
    items = _split_arguments(rest[:-1])
    if head == "pair" and len(items) != 2:
        raise _refusal(text)
    members = [(f"_{at}", field_type(item, seen)) for at, item in enumerate(items)]
    arguments = ",".join(item.cxx for _, item in members)
    return FieldType(f"std::{head}<{arguments}>", None, False, members)


def _vector_type(text: str, whole: str, seen: frozenset[str]) -> FieldType:
    """A vector: of numbers a column of its items, of anything else a collection over it.

    A number has a column of its own, so a vector of numbers is one field. An item with
    a field of its own - a ``std::string``, a ``std::array``, a ``std::bitset``, a
    record, another collection - makes the vector a collection over that field, which
    is what ROOT writes: an offset column and the items' own field under it.
    """
    inner = text[text.index("<") + 1 : -1]
    head = vector_head(text)
    try:
        item = _number(inner, whole)
    except UnsupportedFeatureError:
        return _collection_over(inner, seen, head)
    if item is None:  # a string's own field is the one under the collection
        return _collection_over(inner, seen, head)
    return FieldType(f"{head}<{_number_name(inner, item)}>", item, True)


def _collection_over(inner: str, seen: frozenset[str], head: str = "std::vector") -> FieldType:
    """A vector whose items are a field of their own, under the collection that holds them.

    A ``std::vector`` and an ``ROOT::RVec`` are stored alike - an offset column and the
    items' own field under it - but ROOT has a field class for each, so the name the file
    keeps is the one the macro's type spelled: ``ROOT::VecOps::RVec<double>`` for an
    ``RVec``, which is what ROOT writes and what a file written by ROOT says.
    """
    item = field_type(inner, seen)
    return FieldType(f"{head}<{item.cxx}>", None, False, item=item)


def _collection(text: str) -> tuple[str, list[str]] | None:
    """A set's or a map's name with the ``std::`` off, and its template arguments."""
    head, sep, rest = text.partition("<")
    if not (sep and head in COLLECTIONS and rest.endswith(">")):
        return None
    return head, _split_arguments(rest[:-1])


def _collection_type(
    head: str, arguments: list[str], whole: str, seen: frozenset[str]
) -> FieldType:
    """A set or a map as a collection: the item under it, and for a map the ``std::pair``.

    ROOT writes a map as a collection over the record of its key and its value, which
    is what a reader of either library reads back as a key and a value.
    """
    if len(arguments) != (2 if COLLECTIONS[head] else 1):
        raise _refusal(whole)
    if not COLLECTIONS[head]:
        item = field_type(arguments[0], seen)
        return FieldType(f"std::{head}<{item.cxx}>", None, False, item=item)
    key, value = field_type(arguments[0], seen), field_type(arguments[1], seen)
    pair = FieldType(f"std::pair<{key.cxx},{value.cxx}>", None, False, (("_0", key), ("_1", value)))
    return FieldType(f"std::{head}<{key.cxx},{value.cxx}>", None, False, item=pair)


def _is_class(text: str) -> bool:
    """Whether a type name names a class: every class in the dictionary is capitalised,
    where a name that is merely misspelt - ``flaot`` - is not."""
    head = text.split("<", 1)[0].rsplit("::", 1)[-1]
    return head[:1].isupper() and "*" not in head and "&" not in head


#: The C++ name of each ``EDataType`` code a ``TEnum`` answers as its underlying type, by
#: the field ROOT's ``REnumField`` makes of it - a ``Bool_t``, a ``Char_t``, an ``Int_t`` -
#: which this module spells as the name the file keeps.
ENUM_UNDERLYING = {
    18: "bool",
    1: "char",
    11: "unsigned char",
    2: "short",
    12: "unsigned short",
    3: "int",
    13: "unsigned int",
    4: "long",
    14: "unsigned long",
    16: "long long",
    17: "unsigned long long",
}  # fmt: skip


def _enumeration(text: str, cxx: str, seen: frozenset[str]) -> FieldType | None:
    """An enumeration the interpreter declares, as ROOT's ``REnumField`` holds it.

    ROOT makes a field of an enumeration only after every other type has been tried, and
    makes it a field with no column of its own around the number the enumeration is stored
    as - so ``CustomEnumUInt32`` is a ``std::uint32_t`` column named by the enumeration. A
    name no ``TEnum`` answers is not an enumeration, and the caller reads it as a class.
    """
    from ..core.troot import TEnum

    found = TEnum.GetEnum(text)
    if found is None:
        found = TEnum.GetEnum(cxx)
    if found is None:
        return None
    underlying = ENUM_UNDERLYING.get(int(found.GetUnderlyingType()))
    if underlying is None:
        from .model import RException

        raise RException(
            f"Unsupported underlying integral type for enum type {found.GetQualifiedName()}"
        )
    number = field_type(underlying, seen)
    made = FieldType(str(found.GetQualifiedName()), number.dtype, False)
    made.wrapped = number
    return made


def _record(cxx: str, seen: frozenset[str]) -> FieldType:
    """A class type as a record: its name as the file keeps it, and its members.

    ROOT reads the class's dictionary for the members it lays the record out of. A
    class no dictionary describes is a record with no members, which is what ROOT
    writes for a class that holds nothing - the members of the base classes come out
    as subfields ROOT names ``:_0``, which hold nothing either.

    The class is asked for by the name it is written with, since that is the name its
    dictionary registers it under - ``DataVector<int,double>`` - and the file keeps the
    normalised one, ``DataVector<std::int32_t,double>``, as ROOT's own name for a field
    is always the normalised name.
    """
    if cxx in seen:
        raise UnsupportedFeatureError(
            f"an RNTuple field of type {cxx} is not supported: the class holds a {cxx} of "
            f"itself by value, which an RNTuple record cannot be laid out from, because "
            f"each member would have to be written as the record that holds it."
        )
    from .streaming import requested

    if requested(cxx):
        return streamed_type(cxx)
    from ..core.reflection import selected_names

    short, full = selected_names(cxx)
    stored = short if full != short else normalised_name(cxx)
    made = FieldType(stored, None, False, _members(cxx, seen))
    made.stamp = _stamp(cxx)
    return made


def streamed_type(cxx: str) -> FieldType:
    """Streamed objects have a dictionary and no native subfields."""
    made = FieldType(cxx, None, False, ())
    made.stamp = _stamp(cxx)
    made.streamed = True
    return made


def _stamp(cxx: str) -> tuple[int, int] | None:
    """The class's version and checksum, as ROOT's ``RClassField`` writes them, or ``None``
    where no layout of it is known. A class declared without ``ClassDef`` - version -1
    here - is version 1 to ROOT's interpreter, which is what its field says."""
    from ..core.reflection import TClass

    try:
        found = TClass.GetClass(cxx)
        stamp = (0, 0) if found is None else (found.GetClassVersion(), found.GetCheckSum())
    except Exception:  # a dictionary xrdroot cannot read: neither is known
        return None
    version, checksum = stamp
    return (1 if version < 0 else version, checksum) if checksum else None


def _members(cxx: str, seen: frozenset[str]) -> list[tuple[str, FieldType]]:
    """The members the class's dictionary lists, each a field of its own, its bases first.

    The class's own data members are what the dictionary declares beneath it: ROOT
    lists the enum constants it declares among its members too, and a record holds
    none of those. Each base class a macro declared is a record of its own ahead of
    them, which ROOT names ``:_0``, ``:_1`` in the order the class derives; a library's
    base - ``TObject`` - is left out, its members being no attributes of the object
    here. A library the kit cannot read describes nothing, and then there are no members.
    """
    declared, bases = _class_members(cxx)
    inner = seen | {cxx}
    return [(f":_{at}", _record(base, inner)) for at, base in enumerate(bases)] + [
        (str(name), field_type(_dimensioned(spelled, dims), inner))
        for name, spelled, comment, dims in declared
        if not _transient(comment)
    ]


def _dimensioned(spelled: str, dims: tuple[Any, ...]) -> str:
    """A member's type with the extents its declaration gave it: ``char[4]``, ``int[2][1]``.

    The dictionary lists them outermost first, as the declaration writes them, so
    ``int i[2][1]`` is two of one - which is the ``std::array<std::array<int,1>,2>``
    the member's field is laid out from, not the single number the bare type names.
    """
    return spelled + "".join(f"[{extent}]" for extent in dims)


def _transient(comment: Any) -> bool:
    """Whether a member's comment marks it ``//!``, which no file keeps.

    ROOT's rule is the comment's: a ``!`` before the ``[`` of a dimension list says the
    member is transient, so ``float b_f2 = 0.0; ///<!`` is a member a record has no
    column for - and a reader leaves it the value its constructor gave it.
    """
    written = str(comment or "")
    return "!" in written.split("[", 1)[0]


def _declared(cxx: str) -> bool:
    """Whether a macro declared the class ``cxx``, so that its members are an object's own."""
    from ..core.reflection import TClass

    found = TClass.GetClass(cxx)
    return found is not None and found._cxx_fields() is not None


def _is_character(value: Any) -> bool:
    """Whether a value assigned to a field is a C++ ``char``, which a string takes as text."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


class RFieldPtr:
    """``std::shared_ptr<T>`` to a number, a string or a variant an entry holds: ``*p`` is
    ``p.value``, and ``p->name`` asks the object pointed at.

    A ``char *`` taken over the value - ``reinterpret_cast<char *>(&val)[b]``, which is how
    a split column is packed and an unsplit one read back byte by byte - walks the memory
    the number is stored in, so this answers the C++ type the field was declared with,
    which the cell contract names ``ctype``.
    """

    #: What tells the macro runtime's ``deref`` that ``*p`` is this holder's value.
    _cint_cell = True

    def __init__(self, kind: FieldType) -> None:
        self.kind = kind
        self._value: Any = kind.zero()

    @property
    def ctype(self) -> str:
        """``Cell.ctype``: the C++ spelling the field was declared with."""
        return self.kind.cxx

    @property
    def value(self) -> Any:
        """``*p``: what the object pointed at holds now."""
        return self._value

    @value.setter
    def value(self, value: Any) -> None:
        """``*p = value``: stored into the object pointed at, as C++ stores it.

        A ``std::variant`` is stored into in place - the holder stays the one variant, as
        the object C++ writes through does - so the alternative is the value's type's, and
        a copy that throws leaves the variant valueless. A ``std::byte`` keeps the number
        its column holds: C++ stores the byte object the macro assigned, and the
        one-byte column under it is the value - which is what a reader hands back and
        what ROOT's own ``to_integer`` reads from it. A ``std::string`` given a number takes
        the one character it names, which is ``std::string::operator=(char)``.
        """
        if self.kind.cxx == "std::byte" and value is not None:
            self._value = int(value)
            return
        if self.kind.cxx == "std::string" and _is_character(value):
            # ``std::string::operator=(char)``: a number stored into a string is the one
            # character it names, cut to a ``char`` as C++ cuts it, so that a macro's
            # ``*fieldFoo = (char)(i + 'A')`` fills the field with ``"A"`` and not with 65.
            self._value = chr(int(value) & 0xFF)
            return
        if self.kind.choices:
            _store_variant(self.kind, self._value, value)
            return
        self._value = value

    def clear(self) -> None:
        """``p->clear()`` of a field of ``std::string``: the text emptied, in place.

        C++'s pointer to a string points at the string itself, which ``clear`` empties
        without making another one; an entry here holds the text, so emptying it is
        storing the empty text into the value the writer reads next.
        """
        self._text_only("clear")
        self._value = ""

    def empty(self) -> bool:
        """``p->empty()`` of a field of ``std::string``: whether the text it holds is none."""
        self._text_only("empty")
        return not self._value

    def _text_only(self, name: str) -> None:
        """The refusal C++ makes: ``empty`` and ``clear`` are the string's own members."""
        if self.kind.dtype is not None:
            raise AttributeError(
                f"`{name}` is a std::string's, and this pointer holds a {self.kind.cxx}"
            )

    def reset(self, value: Any = None) -> None:
        """``p->reset()``, or ``p->reset(q)``: ``unique_ptr::reset`` of a field's pointer.

        A macro writes ``fielduniqueptr->reset()`` for the pointer a field of
        ``std::unique_ptr<T>`` holds, which is this holder's value; what it is given becomes
        what the field holds - nothing at all when it is given nothing - and the entry reads
        the field as that until it is stored again.
        """
        if value is not None:
            self._value = value
            return
        self._value = None if self.kind.nullable or self.kind.item is None else (
            self.kind.item.zero()
        )

    def assigned(self, value: Any) -> Any:
        """``*p = v`` where ``p`` points at a value that keeps its identity, as an atomic's.

        A ``*p = v`` that is the whole statement - an atomic's store, which replaces the
        value the object holds - is what the translated macro writes as ``p.assigned(v)``.
        The value is answered back, so that the same call reads in an expression.
        """
        self.value = value
        return value

    def __getattr__(self, name: str) -> Any:
        """``p->name``: what the object pointed at answers - ``index()`` of a variant.

        A pointer to a field of ``std::string`` points at the string itself, whose
        ``assign`` writes its characters where they are - ``(*(*p))->assign("abc")``, a
        pointer to a pointer to a string, stores the new text into the entry's own. It is
        answered here rather than by a method of this class, because an ``assign`` that is
        always there is the container-refilling protocol's to find, and a number's pointer
        is no container.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        if name == "assign" and self._is_text():
            return self._assigned
        return getattr(self._value, name)

    def _is_text(self) -> bool:
        """Whether the value this points at is a ``std::string``'s text - or the one a chain
        of pointers under it points at, which ``(*(*p))->assign(text)`` is the one of."""
        kind = self.kind
        while kind.nullable and kind.item is not None:
            kind = kind.item
        return kind.dtype is None and kind.item is None and not (
            kind.vector or kind.record or kind.choices or kind.bits
        )

    def _assigned(self, text: Any) -> None:
        """``p->assign(text)``: the text the string holds, replaced by another."""
        self._value = str(text)

    def c_str(self) -> str:
        return str(self.value)

    def get(self) -> Any:
        """``p.get()``: the pointer to the value an entry holds - or, for a field of a
        ``std::unique_ptr<T>``, ROOT's ``p->get()``, which is the unique pointer's own
        ``get``: the object it holds, or nothing while it holds none.

        A macro writes both through the same call, because the holder is the pointer in
        both cases: ``*p`` stores the number, and ``p->reset()`` or ``p->get()`` asks the
        unique pointer the field holds.
        """
        if self.kind.nullable:
            held = self._value
            return held if not hasattr(held, "get") else held.get()
        return self

    def __repr__(self) -> str:
        return f"<shared_ptr<{self.kind.cxx}> holding {self._value!r}>"

    def __getitem__(self, index: int) -> Any:
        return self._value

    def __setitem__(self, index: int, value: Any) -> None:
        self.value = value


#: The plain spelling of a fixed-width integer typedef, which names the same C++ type: a
#: file keeps the normalised name - ``std::int32_t`` for an ``int`` - while a macro asks
#: for the alternative by the name it wrote, ``std::get_if<int>``, and a ``std::variant``
#: here tells its alternatives apart by name.
PLAIN_INTS = {"std::int8_t": "signed char", "std::uint8_t": "unsigned char",
              "std::int16_t": "short", "std::uint16_t": "unsigned short",
              "std::int32_t": "int", "std::uint32_t": "unsigned int",
              "std::int64_t": "long long", "std::uint64_t": "unsigned long long"}  # fmt: skip


@cache
def _variant_class(kind: FieldType) -> Any:
    """The ``std::variant`` class an entry of this field holds its alternative in.

    The alternatives are spelled as a macro spells them, not as the file keeps them: the
    tag decides which one is held, and ``std::get_if<int>``, ``std::holds_alternative<int>``
    and ``*p = 4`` all ask for it by the name the program wrote.
    """
    return cast(Any, std.variant)[tuple(_macro_spelling(choice.cxx)
                                         for choice in kind.choices)]


#: The fixed-width names, longest first, so that no prefix of one is rewritten as another's.
_FIXED_WIDTH = sorted(PLAIN_INTS.items(), key=lambda pair: -len(pair[0]))


def _macro_spelling(cxx: str) -> str:
    """``cxx`` as a macro spells it: every fixed-width typedef written the plain C++ way.

    A file keeps ``std::int32_t`` where the macro wrote ``int``, and the name reaches into
    a template's arguments as well - the file's ``std::optional<std::int32_t>`` is the
    macro's ``std::optional<int>`` - so the whole name is rewritten, not only its head. A
    ``std::variant`` here tells its alternatives apart by name, so an alternative that is
    the program's own class only matches the one made here when the two are spelled alike.
    """
    for fixed, plain in _FIXED_WIDTH:
        cxx = cxx.replace(fixed, plain)
    return cxx


def _store_variant(kind: FieldType, held: Any, value: Any) -> None:
    """``v = value``: C++'s ``std::variant::operator=`` into the variant already held.

    ``None`` is a variant nothing holds - what a file's tag of nothing reads back as - and
    any other value, a variant included, is copied in as the operator copies it. A variant
    assigned into a variant keeps the alternative *it* holds rather than one read back off
    the Python value: two alternatives may be one Python type, and the tag is what C++
    copies - which is how the file's own tag survives a read.

    The ``(index, value)`` pair an entry hands out for a variant is the same tagged
    alternative, so that what an entry gives can be given back to it.
    """
    if value is None:
        held.assigned_at(std.variant.valueless_index)
    elif isinstance(value, cast(Any, std.variant)):
        index = int(value.index())
        held.assigned_at(index, _copied_alternative(held, value.held, index))
    elif isinstance(value, tuple) and len(value) == 2:
        index, item = value
        if not isinstance(index, (int, np.integer)) or not 0 <= index < len(kind.choices):
            raise ValueError(f"Invalid alternative {index!r} for {kind.cxx}.")
        held.assigned_at(int(index), kind.choices[int(index)].value(item))
    else:
        held.assigned(value)


def _copied_alternative(held: Any, value: Any, index: int) -> Any:
    """``value`` as C++'s copy assignment puts it in ``held``: a copy, and no alternative
    at all when that copy throws.

    ``std::variant::operator=(const variant &)`` destroys the alternative the target held
    before it copy-constructs the one it takes, so a copy constructor that throws leaves
    the target ``valueless_by_exception()`` - which is what
    ``*ptrV = ThrowForVariant()`` asks of it afterwards, and what a file then writes as
    no alternative at all.
    """
    try:
        return copy.deepcopy(value)
    except Exception:
        held.assigned_at(std.variant.valueless_index)
        raise


#: The C++ spellings ROOT's files never keep, and the fixed-width names they become.
FUNDAMENTAL_NAMES: dict[str, str] = {
    "signed": "std::int32_t",
    "signed int": "std::int32_t",
    "int": "std::int32_t",
    "unsigned": "std::uint32_t",
    "unsigned int": "std::uint32_t",
    "long": "std::int64_t",
    "long int": "std::int64_t",
    "long long": "std::int64_t",
    "unsigned long": "std::uint64_t",
    "unsigned long int": "std::uint64_t",
    "unsigned long long": "std::uint64_t",
    "short": "std::int16_t",
    "short int": "std::int16_t",
    "unsigned short": "std::uint16_t",
    "unsigned short int": "std::uint16_t",
    "signed char": "std::int8_t",
    "unsigned char": "std::uint8_t",
    "char": "char",
    "bool": "bool",
    "float": "float",
    "double": "double",
    "void": "void",
}

#: ROOT's own spellings of a type that no table of typedefs here resolves.
ROOT_SPELLINGS: dict[str, str] = {
    "string": "std::string",
    "wstring": "std::wstring",
    "Double32_t": "double",
    "Double64_t": "double",
    "Float16_t": "float",
    "std::string::value_type": "char",
    "string::value_type": "char",
    # The fixed-width integers of one byte are ``signed char``/``unsigned char``, and only
    # the names ``char`` and ``Char_t`` are the character type: the streamer layout's table
    # of typedefs spells ``int8_t`` as ``char``, which is the same one byte and not the same
    # type name, so the type name is kept apart here.
    "int8_t": "signed char",
    "uint8_t": "unsigned char",
}

#: The containers ROOT's files name with their ``std::``: a macro may write either.
STD_CONTAINERS = frozenset({
    "vector", "map", "multimap", "set", "multiset", "unordered_map", "unordered_set",
    "unordered_multimap", "unordered_multiset", "pair", "tuple", "array", "string",
    "bitset", "variant", "optional", "unique_ptr", "shared_ptr",
})  # fmt: skip


def normalised_name(text: Any) -> str:
    """A C++ type name as ROOT's files keep it, from the name a macro wrote.

    ``RFieldBase::Create`` and ``ROOT::Internal::GetRenormalizedTypeName`` both answer
    this: ``class``/``struct``/``enum`` and a leading ``::`` go, ``signed`` and the
    other fundamentals become the fixed-width names of the columns, an array suffix
    ``T[N]`` becomes ``std::array<T,N>`` - outermost first, so ``T[2][3]`` is a two of
    three - an integer template argument loses its suffix and its base, and a container
    ROOT keeps under ``std`` is given it. CV qualifiers are kept only inside the
    template arguments of a user's own class, which is where the type is the user's to
    qualify. A typedef ROOT knows - ``size_t``, ``Bool_t``, ``Double32_t`` - is
    resolved.
    """
    return _normalised(_squashed(text), False, "all")


def type_alias(text: Any) -> str:
    """The name as the macro wrote it, where normalising it changed what it names.

    ROOT keeps an alias only for a name a typedef hides a type behind - ``SG::sgkey_t``
    for ``std::uint32_t``, ``size_t`` for ``std::uint64_t`` - and not for a fundamental
    ROOT spells differently, nor for the ``class`` and ``const`` it drops: ``signed`` is
    ``std::int32_t`` and nothing else.
    """
    spelled = _normalised(_squashed(text), False, "keywords")
    return "" if spelled == normalised_name(text) else spelled


def _squashed(text: Any) -> str:
    """A type name with its runs of whitespace made one space, and its ends trimmed."""
    return " ".join(str(text).split())


def needs_meta_name_as_alias(text: Any, out: Any = None) -> bool:
    """``ROOT::Internal::NeedsMetaNameAsAlias(name, alias)``: whether a type name must keep
    the spelling a macro wrote as its alias - and, into ``out``, the alias to keep.

    ROOT's dictionary names a class template by the arguments it was written with, so a
    type whose meta name is a user's own template - ``MyClass<Long64_t>`` - is registered
    as ``MyClass<Long64_t>`` while the field's type name has the argument resolved. The
    alias is what puts the two back together. A ``std`` container needs none: ROOT resolves
    its arguments in the type name itself, and a class with no arguments has nothing to
    resolve, which is why ``std::map<Long64_t, MyClass>`` asks for no alias while
    ``std::map<Long64_t, MyClass<Long64_t>>`` does.

    ``out`` is the cell the translated macro hands a ``std::string&``: writing the alias
    into it is how a C++ out-parameter is answered here.
    """
    written = _squashed(text)
    if out is not None and hasattr(out, "value"):
        out.value = _meta_name(written, True)
    return _meta_needs_alias(written)


def _meta_name(s: str, resolve: bool) -> str:
    """A type name as an alias keeps it: the arguments of a ``std`` template - at the top of
    the name, or inside another ``std`` template - are resolved, and those of a user's own
    template are left exactly as written, which is the name its dictionary knows it by.
    """
    s = s.strip()
    while s.startswith("::"):
        s = s[2:].lstrip()
    at = s.find("<")
    close = _matching(s, at) if at > 0 else None
    if close is None:
        return _meta_plain(s, resolve)
    head = s[:at].strip()
    inner = ",".join(
        _meta_name(argument, resolve and _is_std_template(head))
        for argument in _split_arguments(s[at + 1 : close])
    )
    tail = s[close + 1 :].strip().lstrip(":")
    spelled = f"{_head_name(_stripped(head).strip())}<{inner}>"
    return spelled if not tail else f"{spelled}::{_meta_plain(tail, False)}"


def _matching(s: str, at: int) -> int | None:
    """Where the ``<`` at ``at`` is closed, or ``None`` for one no ``>`` closes."""
    depth = 0
    for index in range(at, len(s)):
        depth += (s[index] == "<") - (s[index] == ">")
        if depth == 0:
            return index
    return None


def _meta_plain(name: str, resolve: bool) -> str:
    """A name with no template of its own: resolved where the alias may be, else as it was
    written - a ``Long64_t`` the user's own template keeps, since that is what instantiated
    the class."""
    _kept, bare = _qualifiers(name)
    found = _resolve(bare, True) if resolve else None
    return bare if found is None else found


def _is_std_template(head: str) -> bool:
    """Is this template's name one ROOT itself names, whose arguments a type name resolves?"""
    return not _is_user_template(head)


def _meta_needs_alias(s: str) -> bool:
    """Whether the name holds a user's own template with arguments - the one case where the
    dictionary's name and the type name disagree."""
    at = s.find("<")
    close = _matching(s, at) if at > 0 else None
    if close is not None:
        head = _stripped(s[:at].strip())
        arguments = _split_arguments(s[at + 1 : close])
        if arguments and _is_user_template(head):
            return True
        return any(_meta_needs_alias(argument) for argument in arguments)
    return False


def _normalised(s: str, keep_cv: bool, spell: str) -> str:
    """``s`` normalised; ``keep_cv`` keeps ``const``/``volatile`` where a user's class is
    the template being filled, and ``spell`` says how far a name is resolved: ``all``
    resolves the typedefs too, ``keywords`` only the fundamentals."""
    s = _stripped(s)
    base, count = _array_suffix(s)
    if count is not None:
        return f"std::array<{_normalised(base, keep_cv, spell)},{count}>"
    if "<" not in s:
        return _plain(s, keep_cv, spell)
    return _qualified(s, keep_cv, spell)


def _qualified(s: str, keep_cv: bool, spell: str) -> str:
    """A type name with a template in it, normalised one scope component at a time.

    ``DataVector<int>::Inner`` is the class ``DataVector`` - made ``DataVector<int,double>``
    by the default its dictionary declares - and the class ``Inner`` inside that instance.
    A component ROOT names with its own scope - ``vector`` of ``std::vector``, ``RVec`` of
    ``ROOT::VecOps::RVec`` - replaces the scope before it, as ROOT writes the whole name.
    """
    qualifiers, bare = _qualifiers(s)
    spelled: list[str] = []
    scope: list[str] = []
    for at, (name, arguments) in enumerate(components(bare)):
        scope.append(name)
        here = keep_cv if at == 0 else False
        if not arguments:
            spelled = _emitted(spelled, _plain(name, here, spell))
            continue
        filled = _with_defaults("::".join(scope), arguments)
        if filled is None:
            spelled = _emitted(spelled, _plain(name, here, spell))
            continue
        inner = ",".join(
            _normalised(argument, _is_user_template(name), spell) for argument in filled
        )
        spelled = _emitted(spelled, f"{_head(name, here)}<{inner}>")
    made = "::".join(spelled)
    return f"{' '.join(qualifiers)} {made}" if keep_cv and qualifiers else made


def _emitted(scope: list[str], component: str) -> list[str]:
    """``scope`` with ``component`` under it - or, for a name ROOT writes with a scope of its
    own, the name alone, that scope being the whole of it."""
    if component.split("<", 1)[0].count("::"):
        return [component]
    return [*scope, component]


def _with_defaults(key: str, arguments: list[str]) -> list[str] | None:
    """A class template's arguments with the defaults its dictionary declares filled in.

    ``DataVector<int>`` is ``DataVector<int,double>`` because the template's second parameter
    is defaulted: ROOT asks cling for the class and gets that instance. ``None`` where the
    name gives fewer arguments than the defaults fill, which is no class at all.
    """
    declared = template_defaults(key)
    if declared is None:
        return arguments
    parameters, defaults = declared
    if len(arguments) > len(parameters):
        return arguments
    given = list(arguments)
    for at in range(len(given), len(parameters)):
        default = defaults[at] if at < len(defaults) else None
        if default is None:
            return None
        given.append(default)
    return given


def _stripped(s: str) -> str:
    """A name without the ``class``/``struct``/``enum`` ROOT never keeps, or a leading ``::``."""
    while True:
        for word in ("class ", "struct ", "enum "):
            if s.startswith(word):
                s = s[len(word) :].lstrip()
                break
        else:
            return s[2:].lstrip() if s.startswith("::") else s


def _array_suffix(s: str) -> tuple[str, str | None]:
    """The name and the outermost array suffix's length - ``SG::sgkey_t[2]`` is one of
    two - or the name alone, with ``None`` for a name that is not an array of a length.

    The outermost suffix is the first one: ``T[2][3]`` is two arrays of three, which is
    how ROOT wraps it, ``std::array<std::array<T,3>,2>``.
    """
    at = _first_suffix(s)
    if at is None:
        return s, None
    close = s.find("]", at)
    count = _integer(s[at + 1 : close].strip())
    if count is None:
        return s, None
    return s[:at].rstrip() + s[close + 1 :], count


def _first_suffix(s: str) -> int | None:
    """Where the first ``[`` outside any angle brackets is, if there is one."""
    depth = 0
    for at, char in enumerate(s):
        depth += (char == "<") - (char == ">")
        if char == "[" and depth == 0:
            return at if "]" in s[at:] else None
    return None


def _template(s: str) -> tuple[str, str | None]:
    """A template's name and what stands between its angle brackets, or the name alone."""
    at = s.find("<")
    if at <= 0 or not s.endswith(">"):
        return s, None
    return s[:at].strip(), s[at + 1 : -1]


class BadTemplateArgument(ValueError):
    """An integer template argument that names no instantiation C++ can make.

    ``IntegerTemplates<-1u,0u>`` is a negative value written as an unsigned literal, and
    ``IntegerTemplates<1u,0x>`` is no integer at all: ROOT refuses both rather than read a
    type name nothing was compiled for. The caller turns this into the exception ROOT
    raises, which is the model's ``RException`` - this module naming no ROOT type.
    """


#: The largest value a signed 64-bit integer holds: a literal past it is written with a
#: ``u``, as ROOT writes it in a type name.
SIGNED_LIMIT = 2**63


def _integer(text: str) -> str | None:
    """An integer template argument as ROOT's files keep it: ``0x02`` is ``2``, and
    ``1000lu`` is ``1000``.

    A value too large for a signed 64-bit integer keeps a ``u`` - C++ made it unsigned to
    have it at all - and a literal that is negative and unsigned, or that is no integer
    where it means to be one, is a :class:`BadTemplateArgument`.
    """
    digits = text.rstrip("lLuU")
    unsigned = "u" in text[len(digits) :].lower()
    try:
        value = int(digits, 0)
    except ValueError:
        if not digits[:1].isdigit() and digits[:1] != "-":
            return None  # a name, not a literal: the argument of a template of types
        raise BadTemplateArgument(
            f"the template argument {text!r} is not an integer, and a type name with one "
            f"in it names no class C++ could instantiate"
        ) from None
    if unsigned and value < 0:
        raise BadTemplateArgument(
            f"the template argument {text!r} is negative and written as an unsigned "
            f"literal, which C++ cannot make and ROOT will not read"
        )
    if value >= SIGNED_LIMIT:
        return f"{value}u"
    return str(value)


def _is_user_template(head: str) -> bool:
    """Whether a template's name is a user's own class, which keeps CV qualifiers."""
    name = _stripped(head).strip()
    return bool(name) and name[:1].isupper() and not name.startswith(("std::", "ROOT::"))


def _head(head: str, keep_cv: bool) -> str:
    """A template's name, with ``std::`` where ROOT keeps a container there, and with the
    CV qualifiers of the template itself dropped unless they are the argument's to keep."""
    qualifiers, bare = _qualifiers(_stripped(head).strip())
    return f"{' '.join(qualifiers)} {_head_name(bare)}" if keep_cv and qualifiers else (
        _head_name(bare)
    )  # fmt: skip


def _head_name(bare: str) -> str:
    """A template's name with the ``std::`` - or ``ROOT::VecOps::`` - ROOT's meta names
    leave off a container or an RVec."""
    if bare in STD_CONTAINERS:
        return f"std::{bare}"
    return {
        "RVec": "ROOT::VecOps::RVec",
        "ROOT::RVec": "ROOT::VecOps::RVec",
        "atomic": "std::atomic",
    }.get(bare, bare)


def _plain(name: str, keep_cv: bool, spell: str) -> str:
    """A name that is not a template: its CV qualifiers as far as they are kept, the
    integer it is where it is one, and the type it names."""
    qualifiers, bare = _qualifiers(name)
    count = _integer(bare)
    if count is not None:
        return count
    spelled = _resolve(bare, spell == "all")
    named = bare if spelled is None else spelled
    if keep_cv and qualifiers:
        return f"{' '.join(qualifiers)} {named}"
    return named


def _qualifiers(name: str) -> tuple[list[str], str]:
    """A name's ``const`` and ``volatile``, in ROOT's order, and the name they qualify."""
    found: set[str] = set()
    bare = name
    while True:
        for word in ("const", "volatile"):
            if bare.startswith(word + " "):
                found.add(word)
                bare = bare[len(word) :].lstrip()
                break
            if bare.endswith(" " + word):
                found.add(word)
                bare = bare[: -len(word) - 1].rstrip()
                break
        else:
            break
    return [word for word in ("const", "volatile") if word in found], bare


def _resolve(bare: str, typedefs: bool) -> str | None:
    """The name ROOT's files keep for a non-template spelling, or ``None`` where the
    spelling is a name of its own - a class, or a typedef no table here knows."""
    seen = bare
    for _ in range(4):
        found = FUNDAMENTAL_NAMES.get(seen)
        if found is None and typedefs:
            found = ROOT_SPELLINGS.get(seen) or _known_typedef(seen) or _rvec_normalised(seen)
        if found is None:
            return None if seen == bare else seen
        if seen == found:
            return found
        seen = found
    return seen


def _rvec_normalised(name: str) -> str | None:
    """Expand an ``RVec`` typedef such as ``ROOT::RVecI`` to its normalised template name."""
    spelled = _rvec_spelling(name)
    if spelled is None and name in RVEC_ALIASES:
        spelled = f"ROOT::VecOps::RVec<{RVEC_ALIASES[name]}>"
    return None if spelled is None else _normalised(spelled, False, "all")


def _known_typedef(name: str) -> str | None:
    """A typedef of ROOT's own from the table of them the interpreter keeps."""
    from ..core import reflection

    found = getattr(reflection, "TYPEDEFS", None)
    return None if found is None else found.get(name)
