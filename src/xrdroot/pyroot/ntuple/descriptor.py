"""The descriptor builders, and the descriptor they build.

A page source whose storage is a test's own has no file to read a descriptor from, so it
builds one step by step: a field at a time, a column at a time, then the clusters and the
groups that list them. ROOT's serializer does the same when it reads a header and a footer,
and ROOT's own tests build descriptors by hand to ask what the descriptor refuses - a
column of a field nothing declared, a projection of a projection, a column index that
skips one - so what is here is ROOT's refusals as much as ROOT's records.
"""

from __future__ import annotations

from typing import Any

from pycxx.std.objects import Position

from ..core.objects import typed
from .fields import normalised_name
from .model import RException, RResult, _RValueError
from .views import kInvalidDescriptorId

#: ``ROOT::kInvalidNTupleIndex``: the number no entry, cluster or element index has.
kInvalidNTupleIndex = 2**64 - 1


class ENTupleStructure:
    """``ROOT::ENTupleStructure``: what a field's value is made of, as a file records it."""

    kInvalid = 0
    kPlain = 1
    kCollection = 2
    kRecord = 3
    kVariant = 4
    kStreamer = 5
    kUnknown = 6
    #: ROOT's name for a plain field before 6.42, which it still answers to.
    kLeaf = 1


class RNTupleLocatorObject64:
    """``ROOT::RNTupleLocatorObject64``: the identity of an object in a DAOS store.

    A DAOS locator names its object by a number rather than by a place in a file, so the
    position a locator keeps is one of these; ``GetLocation()`` is the number.
    """

    def __init__(self, location: Any = 0) -> None:
        self._location = int(location)

    def GetLocation(self) -> int:
        return self._location

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, RNTupleLocatorObject64) and self._location == other._location

    def __repr__(self) -> str:
        return f"<RNTupleLocatorObject64 {self._location}>"


class RNTupleLocator:
    """``ROOT::RNTupleLocator``: where in its storage a piece of an RNTuple lies.

    An attribute set's anchor is named by one, and ROOT's only kind on disk is the file's
    own: a position in bytes and the length the piece takes on storage. A DAOS store's
    locator keeps an object's identity where a file's keeps a byte offset.
    """

    kTypeFile = 0x00
    kTypeDAOS = 0x02
    #: ``kLastSerializableType``: the last kind a serialiser writes; the two above it are a
    #: page-zero locator and one this ROOT does not know.
    kLastSerializableType = 0x7F
    kTypePageZero = 0x80
    kTypeUnknown = 0x81

    def __init__(self) -> None:
        #: A locator made and not told what it is is a file's, as ROOT's compact encoding
        #: reads a zero word.
        self._type = self.kTypeFile
        self._position: int | RNTupleLocatorObject64 = 0
        self._nbytes = 0
        self._reserved = 0

    def GetType(self) -> int:
        return self._type

    def SetType(self, kind: Any) -> None:
        self._type = int(kind)

    def GetNBytesOnStorage(self) -> int:
        return self._nbytes

    def SetNBytesOnStorage(self, nbytes: Any) -> None:
        self._nbytes = int(nbytes)

    def SetPosition(self, position: Any) -> None:
        if isinstance(position, RNTupleLocatorObject64):
            self._position = position
        else:
            self._position = int(position)

    @typed
    def GetPosition(self, kind: Any = "std::uint64_t") -> Any:
        """``GetPosition<T>()``: where the piece starts, as the kind the macro asked for.

        ROOT keeps the position in a 64-bit word whichever kind of locator it is - a test
        asks for it as ``std::uint64_t``, and truncating to a narrower kind is what C++
        would do with the same word - unless it is a DAOS object, which is asked for as the
        object it is.
        """
        if str(kind) == "ROOT::RNTupleLocatorObject64":
            if isinstance(self._position, RNTupleLocatorObject64):
                return self._position
            return RNTupleLocatorObject64(self._position)
        if isinstance(self._position, RNTupleLocatorObject64):
            return self._position.GetLocation() & _mask(kind)
        return self._position & _mask(kind)

    def GetReserved(self) -> int:
        """``GetReserved()``: the eight bits a locator's head keeps beside its kind."""
        return self._reserved

    def SetReserved(self, bits: Any) -> None:
        self._reserved = int(bits) & 0xFF

    def __eq__(self, other: Any) -> bool:
        return (
            isinstance(other, RNTupleLocator)
            and (self._type, self._position, self._nbytes, self._reserved)
            == (other._type, other._position, other._nbytes, other._reserved)
        )

    def __hash__(self) -> int:
        return hash((self._type, self._nbytes, self._reserved))

    def __repr__(self) -> str:
        return f"<RNTupleLocator type {self._type} at {self._position}, {self._nbytes} bytes>"


#: How many bits a C++ integer type of this name holds, which is what a position keeps.
_INTEGER_BITS = {
    "std::uint8_t": 8, "std::uint16_t": 16, "std::uint32_t": 32, "std::uint64_t": 64,
    "unsigned char": 8, "unsigned short": 16, "unsigned int": 32, "unsigned long": 64,
    "long": 64, "int": 32, "short": 16, "char": 8,
}  # fmt: skip


def _mask(kind: Any) -> int:
    """The bits a value of the C++ integer type ``kind`` keeps, all of them where unknown."""
    bits = _INTEGER_BITS.get(str(kind))
    return (1 << bits) - 1 if bits is not None else (1 << 64) - 1


class _BuiltAttrSet:
    """One attribute set of a descriptor built by hand: its name, schema and anchor.

    ROOT's ``RNTupleAttrSetDescriptor``, which a file's footer hands out, is
    :mod:`attributes`' - the one that reads a set a file links. This is the same record
    made by a test, which is what ``RNTupleAttrSetDescriptorBuilder`` hands back.
    """

    def __init__(self) -> None:
        self._major, self._minor = 0, 0
        self._anchor_length = 0
        self._locator = RNTupleLocator()
        self._name = ""

    def GetName(self) -> str:
        return self._name

    def GetSchemaVersionMajor(self) -> int:
        return self._major

    def GetSchemaVersionMinor(self) -> int:
        return self._minor

    def GetAnchorLength(self) -> int:
        return self._anchor_length

    def GetAnchorLocator(self) -> RNTupleLocator:
        return self._locator

    def Clone(self) -> _BuiltAttrSet:
        """A copy of the set, which ROOT's ``MoveDescriptor`` hands over and the builder
        then goes on to reuse - the second set of a test is the same builder, filled again."""
        made = _BuiltAttrSet()
        made._major, made._minor = self._major, self._minor
        made._anchor_length, made._name = self._anchor_length, self._name
        made._locator = RNTupleLocator()
        made._locator.SetType(self._locator.GetType())
        made._locator.SetNBytesOnStorage(self._locator.GetNBytesOnStorage())
        made._locator.SetPosition(self._locator.GetPosition())
        return made

    def _state(self) -> tuple[Any, ...]:
        return (self._name, self._major, self._minor, self._anchor_length,
                self._locator)  # fmt: skip

    def __eq__(self, other: Any) -> bool:
        """Two attribute sets are the same one when ROOT writes the same record for them."""
        if not isinstance(other, _BuiltAttrSet):
            return NotImplemented
        return self._state() == other._state()

    def __hash__(self) -> int:
        return hash(self._state())

    def __repr__(self) -> str:
        return f"<RNTupleAttrSetDescriptor {self._name!r}>"


class RNTupleAttrSetDescriptorBuilder:
    """``RNTupleAttrSetDescriptorBuilder``: one attribute set's descriptor, a step at a time."""

    def __init__(self) -> None:
        self._set = _BuiltAttrSet()

    def SchemaVersion(self, major: Any, minor: Any) -> RNTupleAttrSetDescriptorBuilder:
        self._set._major, self._set._minor = int(major), int(minor)
        return self

    def AnchorLength(self, length: Any) -> RNTupleAttrSetDescriptorBuilder:
        self._set._anchor_length = int(length)
        return self

    def AnchorLocator(self, locator: Any) -> RNTupleAttrSetDescriptorBuilder:
        self._set._locator = locator
        return self

    def Name(self, name: Any) -> RNTupleAttrSetDescriptorBuilder:
        self._set._name = str(name)
        return self

    def MoveDescriptor(self) -> RResult:
        """The descriptor, or why the set is not one ROOT would have written."""
        made = self._set
        if not made._name:
            return RResult(error="attribute set name cannot be empty")
        if not made._anchor_length:
            return RResult(error="invalid anchor length")
        if made._locator.GetType() == RNTupleLocator.kTypeUnknown:
            return RResult(error="invalid locator type")
        return RResult(made.Clone())

    def Unwrap(self) -> _BuiltAttrSet:
        return self._set


class _Iterator(Position):
    """ROOT's iterator over a range of descriptors: the container and where it is at.

    A macro reads it three ways - ``*it`` is the element it stands at, ``it->GetFieldName()``
    is that element's own method, and ``++it`` moves it on - so an unknown attribute is the
    element's, and ``held`` reads through it as it reads through any iterator.
    """

    __slots__ = ()

    def __init__(self, container: Any, at: int = 0) -> None:
        super().__init__(container, at)

    @property
    def _position(self) -> int:
        """Where the iterator is: what tells the runtime's ``*it`` to read the element."""
        return int(self.at)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self.__deref__(), name)


class _Range:
    """``RNTupleDescriptor``'s range over its fields or columns: ``begin()`` and ``end()``.

    A range-for walks the elements themselves, and a program that takes an iterator walks
    them with ``++`` - both are what ROOT's iterator answers, so both are kept here.
    """

    def __init__(self, items: Any) -> None:
        self._items = list(items)

    def begin(self) -> _Iterator:
        return _Iterator(self._items, 0)

    def end(self) -> _Iterator:
        return _Iterator(self._items, len(self._items))

    def __iter__(self) -> Any:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def size(self) -> int:
        """``size()``: how many descriptors the range holds, as a container is asked."""
        return len(self._items)

    def __getitem__(self, index: Any) -> Any:
        return self._items[index]

    def __repr__(self) -> str:
        return f"<range of {len(self._items)} descriptors>"


class _BuiltField:
    """One field of a descriptor: what the file records of it, as ``RFieldDescriptor``.

    ROOT's descriptor keeps a field's number, its parent and the fields under it, the type
    it was declared with and the alias that hid the type behind a typedef, the structure of
    its value, and - for a projected field - the field it reads.
    """

    __slots__ = ("id", "field_version", "type_version", "parent", "structure", "repetitions",
                 "name", "type", "alias", "description", "source", "checksum", "soa",
                 "links", "columns", "cardinality")  # fmt: skip

    def __init__(self) -> None:
        self.id = kInvalidDescriptorId
        self.field_version, self.type_version = 0, 0
        self.parent = kInvalidDescriptorId
        self.structure = ENTupleStructure.kInvalid
        self.repetitions = 0
        self.name, self.type, self.alias, self.description = "", "", "", ""
        self.source = kInvalidDescriptorId
        self.checksum: int | None = None
        self.soa = False
        self.links: list[int] = []
        self.columns: list[int] = []
        self.cardinality = 0

    def GetId(self) -> int:
        return self.id

    def GetFieldVersion(self) -> int:
        return self.field_version

    def GetTypeVersion(self) -> int:
        return self.type_version

    def GetFieldName(self) -> str:
        return self.name

    def GetFieldDescription(self) -> str:
        return self.description

    def GetTypeName(self) -> str:
        return self.type

    def GetTypeAlias(self) -> str:
        return self.alias

    def GetNRepetitions(self) -> int:
        return self.repetitions

    def GetStructure(self) -> int:
        return self.structure

    def GetParentId(self) -> int:
        return self.parent

    def GetProjectionSourceId(self) -> int:
        return self.source

    def IsProjectedField(self) -> bool:
        return self.source != kInvalidDescriptorId

    def GetLinkIds(self) -> list[int]:
        return list(self.links)

    def GetLogicalColumnIds(self) -> list[int]:
        return list(self.columns)

    def GetColumnCardinality(self) -> int:
        return self.cardinality

    def GetTypeChecksum(self) -> int | None:
        return self.checksum

    def IsSoACollection(self) -> bool:
        return self.soa

    def Clone(self) -> _BuiltField:
        made = _BuiltField()
        for field in self.__slots__:
            setattr(made, field, getattr(self, field))
        made.links, made.columns = list(self.links), list(self.columns)
        return made

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _BuiltField):
            return NotImplemented
        return all(getattr(self, field) == getattr(other, field) for field in self.__slots__)

    def __repr__(self) -> str:
        return f"<RFieldDescriptor {self.id} {self.name!r} of {self.type!r}>"


class RFieldDescriptorBuilder:
    """``RFieldDescriptorBuilder``: one field's descriptor, named a step at a time.

    A field described without a number, without a structure, or - for a field that is a
    member of something - without a name is no field ROOT could have written, and
    ``MakeDescriptor`` is where each of those is refused, in ROOT's own words.
    """

    def __init__(self) -> None:
        self._field = _BuiltField()

    @classmethod
    def FromField(cls, field: Any) -> RFieldDescriptorBuilder:
        """The descriptor of a field a model holds, as ROOT derives it from the field."""
        made = cls()
        inner = made._field
        inner.field_version = int(field.GetFieldVersion()) if _has(field, "GetFieldVersion") else 0
        inner.type_version = int(field.GetTypeVersion()) if _has(field, "GetTypeVersion") else 0
        inner.name = str(field.GetFieldName())
        inner.description = str(field.GetDescription())
        inner.type = str(field.GetTypeName())
        inner.alias = str(field.GetTypeAlias())
        inner.structure = int(field.GetStructure())
        return made

    def FieldId(self, field_id: Any) -> RFieldDescriptorBuilder:
        self._field.id = int(field_id)
        return self

    def FieldVersion(self, version: Any) -> RFieldDescriptorBuilder:
        self._field.field_version = int(version)
        return self

    def TypeVersion(self, version: Any) -> RFieldDescriptorBuilder:
        self._field.type_version = int(version)
        return self

    def ParentId(self, parent: Any) -> RFieldDescriptorBuilder:
        self._field.parent = int(parent)
        return self

    def ProjectionSourceId(self, source: Any) -> RFieldDescriptorBuilder:
        self._field.source = int(source)
        return self

    def FieldName(self, name: Any) -> RFieldDescriptorBuilder:
        self._field.name = str(name)
        return self

    def FieldDescription(self, description: Any) -> RFieldDescriptorBuilder:
        self._field.description = str(description)
        return self

    def TypeName(self, type_name: Any) -> RFieldDescriptorBuilder:
        self._field.type = str(type_name)
        return self

    def TypeAlias(self, alias: Any) -> RFieldDescriptorBuilder:
        self._field.alias = str(alias)
        return self

    def NRepetitions(self, repetitions: Any) -> RFieldDescriptorBuilder:
        self._field.repetitions = int(repetitions)
        return self

    def Structure(self, structure: Any) -> RFieldDescriptorBuilder:
        self._field.structure = int(structure)
        return self

    def TypeChecksum(self, checksum: Any) -> RFieldDescriptorBuilder:
        self._field.checksum = None if checksum is None else int(checksum)
        return self

    def IsSoACollection(self, val: Any) -> RFieldDescriptorBuilder:
        self._field.soa = bool(val)
        return self

    def GetParentId(self) -> int:
        return self._field.parent

    def MakeDescriptor(self) -> RResult:
        """``MakeDescriptor()``: the descriptor, or why this is no field of an RNTuple."""
        inner = self._field
        if inner.id == kInvalidDescriptorId:
            return RResult(error="invalid field id")
        if inner.structure == ENTupleStructure.kInvalid:
            return RResult(error="invalid field structure")
        if inner.soa and inner.structure != ENTupleStructure.kCollection:
            return RResult(error="invalid SoA flag on non-collection field")
        # The field zero is usually named "" and would be a false positive here.
        if inner.parent != kInvalidDescriptorId:
            try:
                _check_name(inner.name)
            except RException as why:
                return RResult(error=str(why))
            if not inner.name:
                return RResult(error='name cannot be empty string ""')
        return RResult(inner)

    def Unwrap(self) -> _BuiltField:
        return self._field


def _has(obj: Any, name: str) -> bool:
    """Whether ``obj`` answers ``name``, which a model's field of an older kind may not."""
    return callable(getattr(obj, name, None))


def _check_name(name: str) -> None:
    """ROOT's rule for a field's or an RNTuple's name: no ``.``, ``/``, ``\\`` or space."""
    for char, spelled in ((".", "."), ("/", "/"), (" ", "space"), ("\\", "\\")):
        if char in name:
            raise _RValueError(f"Field name '{name}' cannot contain character '{spelled}'.")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise _RValueError(
            f"Field name '{name}' cannot contain character classified as control character. "
            f"These notably include newline, tab, carriage return."
        )


class _BuiltColumn:
    """One column of a descriptor: its two numbers, its field, and how it is stored."""

    __slots__ = ("logical", "physical", "field", "first", "index", "rep", "bits", "type",
                 "range")  # fmt: skip

    def __init__(self) -> None:
        self.logical = kInvalidDescriptorId
        self.physical = kInvalidDescriptorId
        self.field = kInvalidDescriptorId
        self.first, self.index, self.rep = 0, 0, 0
        self.bits = 0
        self.type = 0
        self.range: tuple[float, float] | None = None

    def GetLogicalId(self) -> int:
        return self.logical

    def GetPhysicalId(self) -> int:
        return self.physical

    def GetFieldId(self) -> int:
        return self.field

    def GetIndex(self) -> int:
        return self.index

    def GetRepresentationIndex(self) -> int:
        return self.rep

    def GetFirstElementIndex(self) -> int:
        return abs(self.first)

    def GetBitsOnStorage(self) -> int:
        return self.bits

    def GetType(self) -> int:
        return self.type

    def GetValueRange(self) -> tuple[float, float] | None:
        return self.range

    def IsAliasColumn(self) -> bool:
        return self.physical != self.logical

    def IsDeferredColumn(self) -> bool:
        return self.first != 0

    def IsSuppressedDeferredColumn(self) -> bool:
        return self.first < 0

    def Clone(self) -> _BuiltColumn:
        made = _BuiltColumn()
        for column in self.__slots__:
            setattr(made, column, getattr(self, column))
        return made

    def __repr__(self) -> str:
        return f"<RColumnDescriptor {self.logical} of field {self.field}>"


#: The bits a column of each type keeps, for the kinds whose width is its type's.
_COLUMN_BITS = {
    1: (64, 64), 2: (32, 32), 3: (96, 96), 4: (8, 8), 5: (8, 8), 6: (1, 1), 7: (64, 64),
    8: (32, 32), 9: (16, 16), 10: (64, 64), 11: (64, 64), 12: (32, 32), 13: (32, 32),
    14: (16, 16), 15: (16, 16), 16: (8, 8), 17: (8, 8), 18: (64, 64), 19: (32, 32),
    20: (64, 64), 21: (32, 32), 22: (64, 64), 23: (64, 64), 24: (32, 32), 25: (32, 32),
    26: (16, 16), 27: (16, 16), 28: (10, 31), 29: (1, 32),
}  # fmt: skip


class RColumnDescriptorBuilder:
    """``RColumnDescriptorBuilder``: one column's descriptor, a step at a time."""

    def __init__(self) -> None:
        self._column = _BuiltColumn()

    def LogicalColumnId(self, column_id: Any) -> RColumnDescriptorBuilder:
        self._column.logical = int(column_id)
        return self

    def PhysicalColumnId(self, column_id: Any) -> RColumnDescriptorBuilder:
        self._column.physical = int(column_id)
        return self

    def BitsOnStorage(self, bits: Any) -> RColumnDescriptorBuilder:
        self._column.bits = int(bits)
        return self

    def Type(self, kind: Any) -> RColumnDescriptorBuilder:
        self._column.type = int(kind)
        return self

    def FieldId(self, field_id: Any) -> RColumnDescriptorBuilder:
        self._column.field = int(field_id)
        return self

    def Index(self, index: Any) -> RColumnDescriptorBuilder:
        self._column.index = int(index)
        return self

    def FirstElementIndex(self, index: Any) -> RColumnDescriptorBuilder:
        self._column.first = int(index)
        return self

    def RepresentationIndex(self, rep: Any) -> RColumnDescriptorBuilder:
        self._column.rep = int(rep)
        return self

    def SetSuppressedDeferred(self) -> RColumnDescriptorBuilder:
        """A column whose pages are held elsewhere: its first element is written negative."""
        self._column.first = -abs(self._column.first)
        return self

    def ValueRange(self, low: Any, high: Any = None) -> RColumnDescriptorBuilder:
        given = low if high is None else (low, high)
        self._column.range = None if given is None else (float(given[0]), float(given[1]))
        return self

    def MakeDescriptor(self) -> RResult:
        """``MakeDescriptor()``: the column, or why this is no column of an RNTuple.

        A column of a type this reading does not know - one a later ROOT writes - is not
        refused: what is stored in it cannot be read, but what it says about itself can.
        """
        column = self._column
        if column.logical == kInvalidDescriptorId:
            return RResult(error="invalid logical column id")
        if column.physical == kInvalidDescriptorId:
            return RResult(error="invalid physical column id")
        if column.field == kInvalidDescriptorId:
            return RResult(error="invalid field id, dangling column")
        limits = _COLUMN_BITS.get(column.type)
        if limits is not None and not limits[0] <= column.bits <= limits[1]:
            return RResult(error="invalid column bit width")
        return RResult(column)

    def Unwrap(self) -> _BuiltColumn:
        return self._column

    def GetFieldId(self) -> int:
        return self._column.field

    def GetLogicalId(self) -> int:
        return self._column.logical

    def GetPhysicalId(self) -> int:
        return self._column.physical

    def GetIndex(self) -> int:
        return self._column.index

    def GetRepresentationIndex(self) -> int:
        return self._column.rep

    def GetType(self) -> int:
        return self._column.type

    def GetValueRange(self) -> tuple[float, float] | None:
        return self._column.range


def _optional(value: Any) -> int | None:
    """``std::optional<std::uint32_t>``: the number a compression setting is, or nothing.

    A macro writes an unset optional as ``{}``, which a translated brace-init spells ``[]``;
    a column that is deferred or suppressed has no compression settings at all.
    """
    if value is None or value == []:
        return None
    return int(value)


class RClusterDescriptor:
    """``ROOT::RClusterDescriptor``: a cluster - its entries, and each column's window.

    A cluster is a run of consecutive entries written together. For every physical column
    of the schema it records the window of the column's elements the cluster holds and the
    pages those elements lie in, which is what a page list in a file spells out. The three
    nested classes are ROOT's, under the names a macro writes them by.
    """

    class RColumnRange:
        """``RClusterDescriptor::RColumnRange``: one column's elements in one cluster."""

        __slots__ = ("_physical", "_first", "_n", "_compression", "_suppressed")

        def __init__(self, physical: Any = kInvalidDescriptorId,
                     first: Any = kInvalidNTupleIndex, n: Any = kInvalidNTupleIndex,
                     compression: Any = None, suppressed: Any = False) -> None:  # fmt: skip
            self._physical = int(physical)
            self._first = int(first)
            self._n = int(n)
            self._compression = _optional(compression)
            self._suppressed = bool(suppressed)

        def GetPhysicalColumnId(self) -> int:
            return self._physical

        def SetPhysicalColumnId(self, physical: Any) -> None:
            self._physical = int(physical)

        def GetFirstElementIndex(self) -> int:
            return self._first

        def SetFirstElementIndex(self, index: Any) -> None:
            self._first = int(index)

        def IncrementFirstElementIndex(self, by: Any) -> None:
            self._first += int(by)

        def GetNElements(self) -> int:
            return self._n

        def SetNElements(self, n: Any) -> None:
            self._n = int(n)

        def IncrementNElements(self, by: Any) -> None:
            self._n += int(by)

        def GetCompressionSettings(self) -> int | None:
            return self._compression

        def SetCompressionSettings(self, compression: Any) -> None:
            self._compression = _optional(compression)

        def IsSuppressed(self) -> bool:
            return self._suppressed

        def SetIsSuppressed(self, suppressed: Any) -> None:
            self._suppressed = bool(suppressed)

        def Contains(self, index: Any) -> bool:
            """Is this element of the column one the cluster holds?"""
            return self._first <= int(index) < self._first + self._n

        def _state(self) -> tuple[Any, ...]:
            return (self._physical, self._first, self._n, self._compression,
                    self._suppressed)  # fmt: skip

        def __eq__(self, other: Any) -> bool:
            if not isinstance(other, RClusterDescriptor.RColumnRange):
                return NotImplemented
            return self._state() == other._state()

        def __repr__(self) -> str:
            return (f"<RColumnRange column {self._physical}: elements {self._first}"
                    f"+{self._n}{' suppressed' if self._suppressed else ''}>")  # fmt: skip

    class RPageInfo:
        """``RClusterDescriptor::RPageInfo``: one page - its elements, place and checksum."""

        __slots__ = ("_locator", "_n", "_checksum")

        def __init__(self, n: Any = 0xFFFFFFFF, locator: Any = None,
                     checksum: Any = False) -> None:  # fmt: skip
            self._locator = RNTupleLocator() if locator is None else locator
            self._n = int(n)
            self._checksum = bool(checksum)

        def GetLocator(self) -> RNTupleLocator:
            return self._locator

        def SetLocator(self, locator: Any) -> None:
            self._locator = locator

        def GetNElements(self) -> int:
            return self._n

        def SetNElements(self, n: Any) -> None:
            self._n = int(n)

        def HasChecksum(self) -> bool:
            return self._checksum

        def SetHasChecksum(self, checksum: Any) -> None:
            self._checksum = bool(checksum)

        def __eq__(self, other: Any) -> bool:
            if not isinstance(other, RClusterDescriptor.RPageInfo):
                return NotImplemented
            return (self._locator, self._n, self._checksum) == (
                other._locator, other._n, other._checksum,
            )  # fmt: skip

        def __repr__(self) -> str:
            where = self._locator.GetPosition()
            return f"<RPageInfo {self._n} elements at {where}>"

    class RPageRange:
        """``RClusterDescriptor::RPageRange``: the pages a column's elements lie in."""

        __slots__ = ("_physical", "_infos")

        def __init__(self, physical: Any = kInvalidDescriptorId, infos: Any = None) -> None:
            self._physical = int(physical)
            self._infos = _vector_of_pages([] if infos is None else infos)

        def GetPhysicalColumnId(self) -> int:
            return self._physical

        def SetPhysicalColumnId(self, physical: Any) -> None:
            self._physical = int(physical)

        def GetPageInfos(self) -> Any:
            return self._infos

        def Clone(self) -> RClusterDescriptor.RPageRange:
            made = RClusterDescriptor.RPageRange(self._physical)
            for info in self._infos:
                made._infos.emplace_back(
                    RClusterDescriptor.RPageInfo(info.GetNElements(),
                                                 _locator_copy(info.GetLocator()),
                                                 info.HasChecksum())
                )  # fmt: skip
            return made

        def __eq__(self, other: Any) -> bool:
            if not isinstance(other, RClusterDescriptor.RPageRange):
                return NotImplemented
            return (self._physical, list(self._infos)) == (other._physical, list(other._infos))

        def __repr__(self) -> str:
            return f"<RPageRange column {self._physical} with {len(self._infos)} pages>"

    __slots__ = ("_id", "_first", "_n_entries", "_ranges", "_pages")

    def __init__(self) -> None:
        self._id = kInvalidDescriptorId
        self._first = kInvalidNTupleIndex
        self._n_entries = kInvalidNTupleIndex
        self._ranges: dict[int, Any] = {}
        self._pages: dict[int, Any] = {}

    def GetId(self) -> int:
        return self._id

    def GetFirstEntryIndex(self) -> int:
        return self._first

    def GetNEntries(self) -> int:
        return self._n_entries

    def GetColumnRange(self, physical: Any) -> Any:
        return self._ranges[int(physical)]

    def GetPageRange(self, physical: Any) -> Any:
        return self._pages[int(physical)]

    def GetColumnRangeIterable(self) -> _Range:
        return _Range([self._ranges[key] for key in sorted(self._ranges)])

    def ContainsColumn(self, physical: Any) -> bool:
        return int(physical) in self._ranges

    def GetNBytesOnStorage(self) -> int:
        """Every byte the cluster's pages take, as the page list's locators say."""
        return sum(int(page.GetLocator().GetNBytesOnStorage())
                   for pages in self._pages.values() for page in pages.GetPageInfos())  # fmt: skip

    def Clone(self) -> RClusterDescriptor:
        made = RClusterDescriptor()
        made._id, made._first, made._n_entries = self._id, self._first, self._n_entries
        made._ranges = {
            key: RClusterDescriptor.RColumnRange(*range_._state())
            for key, range_ in self._ranges.items()
        }
        made._pages = {key: pages.Clone() for key, pages in self._pages.items()}
        return made

    def __repr__(self) -> str:
        return (f"<RClusterDescriptor {self._id}: entries {self._first}+{self._n_entries},"
                f" {len(self._ranges)} columns>")  # fmt: skip


def _locator_copy(locator: Any) -> RNTupleLocator:
    """A locator as ROOT copies one: the same kind, place and length, a separate object."""
    made = RNTupleLocator()
    made.SetType(locator.GetType())
    made.SetNBytesOnStorage(locator.GetNBytesOnStorage())
    made.SetPosition(locator.GetPosition())
    return made


def _vector_of_pages(infos: Any) -> Any:
    """ROOT's ``std::vector<RPageInfo>``, which a macro appends a page to."""
    from ..stl import std

    return std.vector["ROOT::RNTupleDescriptor::RPageRange::RPageInfo"](infos)


class RClusterDescriptorBuilder:
    """``RClusterDescriptorBuilder``: one cluster's descriptor, a column window at a time."""

    def __init__(self) -> None:
        self._cluster = RClusterDescriptor()
        self._suppressed: dict[int, Any] = {}

    def ClusterId(self, cluster_id: Any) -> RClusterDescriptorBuilder:
        self._cluster._id = int(cluster_id)
        return self

    def FirstEntryIndex(self, index: Any) -> RClusterDescriptorBuilder:
        self._cluster._first = int(index)
        return self

    def NEntries(self, n: Any) -> RClusterDescriptorBuilder:
        self._cluster._n_entries = int(n)
        return self

    def CommitColumnRange(self, physical: Any, first: Any, compression: Any,
                          pages: Any) -> RResult:  # fmt: skip
        """One column's window and pages, counted from the pages it is given."""
        key = int(physical)
        if key != int(pages.GetPhysicalColumnId()):
            return RResult(error="column ID mismatch")
        if key in self._cluster._ranges:
            return RResult(error="column ID conflict")
        held = RClusterDescriptor.RColumnRange(key, first, 0, compression)
        for info in pages.GetPageInfos():
            held.IncrementNElements(info.GetNElements())
        self._cluster._pages[key] = pages.Clone()
        self._cluster._ranges[key] = held
        return RResult(True)

    def MarkSuppressedColumnRange(self, physical: Any) -> RResult:
        """A column this cluster has no page of, whose window the primary column's is."""
        key = int(physical)
        if key in self._cluster._ranges:
            return RResult(error="column ID conflict")
        held = RClusterDescriptor.RColumnRange(key)
        held.SetIsSuppressed(True)
        self._cluster._ranges[key] = held
        self._suppressed[key] = held
        return RResult(True)

    def CommitSuppressedColumnRanges(self, desc: Any) -> RResult:
        """Fill each suppressed window from the column of another representation."""
        for key, held in self._suppressed.items():
            found = _other_representation(desc, self._cluster, key)
            if found is None:
                return RResult(
                    error=f"cannot find non-suppressed column for column ID {key}, "
                    f"cluster ID: {self._cluster.GetId()}"
                )
            held.SetFirstElementIndex(found.GetFirstElementIndex())
            held.SetNElements(found.GetNElements())
        return RResult(True)

    def AddExtendedColumnRanges(self, desc: Any) -> RClusterDescriptorBuilder:
        """``AddExtendedColumnRanges(desc)``: a window for every column a later model added.

        A cluster written before a model grew has no metadata for the columns that came
        after it, so a reader synthesises their windows: all of the cluster's entries for a
        field's own column, and the same window as the first representation for any further
        representation of it. The pages are ROOT's page-zero ones, which a page source fills
        from the values it already holds.
        """
        if desc.GetHeaderExtension() is None:
            return self
        for field in desc.GetTopLevelFields():
            self._extend_subtree(desc, field.GetId(), max(int(field.GetNRepetitions()), 1))
        return self

    def _extend_subtree(self, desc: Any, field_id: Any, repetitions: int) -> None:
        for column in desc.GetColumnIterable(field_id):
            self._extend_column(desc, field_id, column, repetitions)
        for child in desc.GetFieldIterable(field_id):
            self._extend_subtree(
                desc, child.GetId(), max(int(child.GetNRepetitions()), 1) * repetitions
            )

    def _extend_column(self, desc: Any, field_id: Any, column: Any, reps: int) -> None:
        physical = int(column.GetPhysicalId())
        if physical not in self._cluster._ranges:
            held = RClusterDescriptor.RColumnRange(physical, 0, 0, None,
                                                   column.IsSuppressedDeferredColumn())  # fmt: skip
            self._cluster._ranges[physical] = held
        held = self._cluster._ranges[physical]
        if not column.IsDeferredColumn():
            if not held.IsSuppressed():
                self._cluster._pages.setdefault(
                    physical, RClusterDescriptor.RPageRange(physical)
                )
            return
        self._defer_window(desc, field_id, column, held, physical, reps)
        if not held.IsSuppressed():
            self._cluster._pages[physical] = _synthetic_pages(
                RClusterDescriptor, physical, held, int(column.GetBitsOnStorage())
            )

    def _defer_window(self, desc: Any, field_id: Any, column: Any, held: Any, physical: int,
                      reps: int) -> None:  # fmt: skip
        """The window a deferred column would have had if it had not been deferred."""
        if int(column.GetRepresentationIndex()) == 0:
            held.SetFirstElementIndex(int(self._cluster.GetFirstEntryIndex()) * reps)
            held.SetNElements(int(self._cluster.GetNEntries()) * reps)
            return
        field = desc.GetFieldDescriptor(field_id)
        first = int(field.GetLogicalColumnIds()[int(column.GetIndex())])
        from_first = self._cluster._ranges[first]
        held.SetFirstElementIndex(from_first.GetFirstElementIndex())
        held.SetNElements(from_first.GetNElements())

    def GetColumnRange(self, physical: Any) -> Any:
        return self._cluster.GetColumnRange(physical)

    def MoveDescriptor(self) -> RResult:
        """The cluster, or why nothing would have written it."""
        if self._cluster._id == kInvalidDescriptorId:
            return RResult(error="unset cluster ID")
        if self._cluster._n_entries == 0:
            return RResult(error="empty cluster")
        for key in self._cluster._pages:
            if key not in self._cluster._ranges:
                return RResult(error="missing column range")
        made = self._cluster
        self._cluster = RClusterDescriptor()
        self._suppressed = {}
        return RResult(made)

    def Unwrap(self) -> RClusterDescriptor:
        return self._cluster


#: ``ROOT::Internal::RPage::kPageZeroSize``: the bytes a page-zero locator stands for.
_PAGE_ZERO_SIZE = 64 * 1024


def _synthetic_pages(cluster: Any, physical: int, held: Any, bits: int) -> Any:
    """The page-zero pages a deferred column's window is filled from, as ROOT makes them."""
    per_page = _PAGE_ZERO_SIZE // max(bits // 8, 1)
    pages = cluster.RPageRange(physical)
    remaining = int(held.GetNElements()) - sum(
        int(page.GetNElements()) for page in pages.GetPageInfos()
    )
    if remaining < 0:
        raise _RValueError("invalid attempt to shrink RPageRange")
    while remaining > 0:
        count = min(per_page, remaining)
        locator = RNTupleLocator()
        locator.SetType(RNTupleLocator.kTypePageZero)
        locator.SetNBytesOnStorage(count * max(bits // 8, 1))
        pages.GetPageInfos().emplace_back(cluster.RPageInfo(count, locator, False))
        remaining -= count
    return pages


def _other_representation(desc: Any, cluster: Any, physical: int) -> Any:
    """The window of the same column index in another representation, if the cluster has
    one - the column a suppressed window takes its elements from, as ROOT takes it."""
    column = desc.GetColumnDescriptor(physical)
    field = desc.GetFieldDescriptor(column.GetFieldId())
    for other in field.GetLogicalColumnIds():
        held = desc.GetColumnDescriptor(other)
        if held.GetRepresentationIndex() == column.GetRepresentationIndex():
            continue
        if held.GetIndex() != column.GetIndex():
            continue
        if not cluster.ContainsColumn(held.GetPhysicalId()):
            continue
        found = cluster.GetColumnRange(held.GetPhysicalId())
        if not found.IsSuppressed():
            return found
    return None


class RClusterGroupDescriptor:
    """``RClusterGroupDescriptor``: which clusters one page list in a footer describes.

    A cluster group is what a footer writes instead of one descriptor per cluster: where
    the page list of its clusters lies, how long it is, and the entries the group spans.
    """

    __slots__ = ("_id", "_locator", "_length", "_min_entry", "_span", "_n_clusters",
                 "_cluster_ids", "_details")  # fmt: skip

    def __init__(self) -> None:
        self._id = kInvalidDescriptorId
        self._locator = RNTupleLocator()
        self._length, self._min_entry, self._span = 0, 0, 0
        self._n_clusters = 0
        self._cluster_ids: list[int] = []
        self._details = False

    def GetId(self) -> int:
        return self._id

    def GetPageListLocator(self) -> RNTupleLocator:
        return self._locator

    def GetPageListLength(self) -> int:
        return self._length

    def GetMinEntry(self) -> int:
        return self._min_entry

    def GetEntrySpan(self) -> int:
        return self._span

    def GetNClusters(self) -> int:
        return self._n_clusters

    def GetClusterIds(self) -> list[int]:
        return self._cluster_ids

    def HasClusterDetails(self) -> bool:
        return self._details

    def CloneSummary(self) -> RClusterGroupDescriptor:
        made = RClusterGroupDescriptor()
        for part in ("_id", "_length", "_min_entry", "_span", "_n_clusters", "_details"):
            setattr(made, part, getattr(self, part))
        made._locator = _locator_copy(self._locator)
        return made

    def Clone(self) -> RClusterGroupDescriptor:
        made = self.CloneSummary()
        made._cluster_ids = list(self._cluster_ids)
        return made

    def __repr__(self) -> str:
        return (f"<RClusterGroupDescriptor {self._id}: {self._n_clusters} clusters from"
                f" entry {self._min_entry} spanning {self._span}>")  # fmt: skip


class RClusterGroupDescriptorBuilder:
    """``RClusterGroupDescriptorBuilder``: one cluster group's descriptor, a step at a time."""

    def __init__(self) -> None:
        self._group = RClusterGroupDescriptor()

    @classmethod
    def FromSummary(cls, group: Any) -> RClusterGroupDescriptorBuilder:
        made = cls()
        made.ClusterGroupId(group.GetId())
        made.PageListLocator(group.GetPageListLocator())
        made.PageListLength(group.GetPageListLength())
        made.MinEntry(group.GetMinEntry())
        made.EntrySpan(group.GetEntrySpan())
        made.NClusters(group.GetNClusters())
        return made

    def ClusterGroupId(self, group_id: Any) -> RClusterGroupDescriptorBuilder:
        self._group._id = int(group_id)
        return self

    def PageListLocator(self, locator: Any) -> RClusterGroupDescriptorBuilder:
        self._group._locator = locator
        return self

    def PageListLength(self, length: Any) -> RClusterGroupDescriptorBuilder:
        self._group._length = int(length)
        return self

    def MinEntry(self, entry: Any) -> RClusterGroupDescriptorBuilder:
        self._group._min_entry = int(entry)
        return self

    def EntrySpan(self, span: Any) -> RClusterGroupDescriptorBuilder:
        self._group._span = int(span)
        return self

    def NClusters(self, n: Any) -> RClusterGroupDescriptorBuilder:
        self._group._n_clusters = int(n)
        return self

    def AddSortedClusters(self, cluster_ids: Any) -> None:
        """The group's clusters, in the order their entries lie in."""
        if len(cluster_ids) != self._group._n_clusters:
            raise RException("mismatch of number of clusters")
        self._group._cluster_ids = [int(each) for each in cluster_ids]
        self._group._details = True

    def MoveDescriptor(self) -> RResult:
        if self._group._id == kInvalidDescriptorId:
            return RResult(error="unset cluster group ID")
        made = self._group
        self._group = RClusterGroupDescriptor()
        return RResult(made)

    def Unwrap(self) -> RClusterGroupDescriptor:
        return self._group


class RExtraTypeInfoDescriptor:
    """``RExtraTypeInfoDescriptor``: a piece of type information a file carries beside the
    schema - today, a class's streamer info, as the string the anchor holds."""

    __slots__ = ("_content_id", "_type_version", "_type_name", "_content")

    def __init__(self) -> None:
        self._content_id = 0
        self._type_version = 0
        self._type_name = ""
        self._content = ""

    def GetContentId(self) -> int:
        return self._content_id

    def GetTypeVersion(self) -> int:
        return self._type_version

    def GetTypeName(self) -> str:
        return self._type_name

    def GetContent(self) -> str:
        return self._content

    def _state(self) -> tuple[Any, ...]:
        return (self._content_id, self._type_version, self._type_name, self._content)

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, RExtraTypeInfoDescriptor):
            return NotImplemented
        return self._state() == other._state()

    def __repr__(self) -> str:
        return f"<RExtraTypeInfoDescriptor {self._content_id} for {self._type_name!r}>"


class RExtraTypeInfoDescriptorBuilder:
    """``RExtraTypeInfoDescriptorBuilder``: one extra type info's descriptor, a step at a time."""

    def __init__(self) -> None:
        self._info = RExtraTypeInfoDescriptor()

    def ContentId(self, content_id: Any) -> RExtraTypeInfoDescriptorBuilder:
        self._info._content_id = int(content_id)
        return self

    def TypeVersion(self, version: Any) -> RExtraTypeInfoDescriptorBuilder:
        self._info._type_version = int(version)
        return self

    def TypeName(self, name: Any) -> RExtraTypeInfoDescriptorBuilder:
        self._info._type_name = str(name)
        return self

    def Content(self, content: Any) -> RExtraTypeInfoDescriptorBuilder:
        self._info._content = str(content)
        return self

    def MoveDescriptor(self) -> RResult:
        if self._info._content_id == 0:
            raise RException("invalid extra type info content id")
        made = self._info
        self._info = RExtraTypeInfoDescriptor()
        return RResult(made)

    def Unwrap(self) -> RExtraTypeInfoDescriptor:
        return self._info


class _HeaderExtension:
    """The fields and columns a header extension added, as the descriptor keeps them.

    An RNTuple written into with a model that grew - a field declared after entries were
    already written - records the new fields in an extension the header does not hold, and
    a descriptor says which fields and columns came from there.
    """

    def __init__(self) -> None:
        self.fields: list[int] = []
        self.columns: list[int] = []
        #: The columns that extend a field of the *regular* header with another
        #: representation. ROOT serialises those in the extension without their field.
        self.representations: list[int] = []
        self._physical = 0
        self._descriptor: Any = None

    def MarkExtendedField(self, field: _BuiltField) -> None:
        self.fields.append(field.GetId())

    def MarkExtendedColumn(self, column: _BuiltColumn) -> None:
        self.columns.append(column.GetLogicalId())
        if not column.IsAliasColumn():
            self._physical += 1
        if column.GetFieldId() not in self.fields:
            self.representations.append(column.GetLogicalId())

    def GetNFields(self) -> int:
        return len(self.fields)

    def GetNLogicalColumns(self) -> int:
        return len(self.columns)

    def GetNPhysicalColumns(self) -> int:
        """The extension's columns that are stored themselves, an alias column's page
        being another field's."""
        return self._physical

    def GetExtendedColumnRepresentations(self) -> list[int]:
        """``GetExtendedColumnRepresentations()``: the columns that extend a regular
        field's own column with another representation of it."""
        return self.representations

    def ContainsField(self, field_id: Any) -> bool:
        return int(field_id) in self.fields

    def ContainsExtendedColumnRepresentation(self, column: Any) -> bool:
        return int(column) in self.representations

    def GetTopMostFields(self, desc: Any) -> list[int]:
        """``GetTopMostFields(desc)``: the extension's fields that nothing in it holds, in
        the order they were declared - the top-level fields of the extension."""
        inside = set(self.fields)
        return [
            field for field in self.fields
            if desc.GetFieldDescriptor(field).GetParentId() not in inside
        ]  # fmt: skip


class RNTupleDescriptorBuilder:
    """``RNTupleDescriptorBuilder``: a descriptor made by hand, field and column by column.

    Each part is added in the order a file holds it, and each is checked against what is
    already there: a column of a field nothing declared, a field linked twice, a projection
    of a projection. ROOT's answers are kept word for word, since a program that builds a
    descriptor to see one refused is reading the sentence.
    """

    def __init__(self) -> None:
        self._name, self._description = "", ""
        self._epoch, self._major, self._minor, self._patch = 0, 0, 0, 0
        self._fields: dict[int, _BuiltField] = {}
        self._columns: dict[int, _BuiltColumn] = {}
        self._zero: int = kInvalidDescriptorId
        self._clusters: dict[int, Any] = {}
        self._groups: dict[int, Any] = {}
        self._group_summaries = 0
        self._extra_type_infos: list[RExtraTypeInfoDescriptor] = []
        self._attribute_sets: list[_BuiltAttrSet] = []
        self._features: set[int] = set()
        self._extension: _HeaderExtension | None = None
        self._n_physical = 0
        self._n_entries = 0
        self._on_disk_header: tuple[int, int, int] = (0, 0, 0)

    def SetVersionForWriting(self) -> RNTupleDescriptorBuilder:
        """Use the format version this library writes, which a source checks only on a file."""
        from .browsing import RNTuple

        return self.SetVersion(*RNTuple.version_written())

    def SetVersion(self, epoch: Any, major: Any, minor: Any,
                   patch: Any) -> RNTupleDescriptorBuilder:  # fmt: skip
        if int(epoch) != 1:
            raise _RValueError(f"unsupported RNTuple epoch version: {int(epoch)}")
        self._epoch, self._major = int(epoch), int(major)
        self._minor, self._patch = int(minor), int(patch)
        return self

    def SetNTuple(self, name: Any, description: Any = "") -> RNTupleDescriptorBuilder:
        self._name, self._description = str(name), str(description)
        return self

    def SetFeature(self, flag: Any) -> RNTupleDescriptorBuilder:
        if int(flag) % 64 == 0:
            raise _RValueError(f"invalid feature flag: {int(flag)}")
        self._features.add(int(flag))
        return self

    def SetOnDiskHeaderXxHash3(self, value: Any) -> RNTupleDescriptorBuilder:
        self._on_disk_header = (int(value), self._on_disk_header[1], self._on_disk_header[2])
        return self

    def SetOnDiskHeaderSize(self, size: Any) -> RNTupleDescriptorBuilder:
        self._on_disk_header = (self._on_disk_header[0], int(size), self._on_disk_header[2])
        return self

    def AddToOnDiskFooterSize(self, size: Any) -> RNTupleDescriptorBuilder:
        self._on_disk_header = (
            self._on_disk_header[0], self._on_disk_header[1], self._on_disk_header[2] + int(size),
        )  # fmt: skip
        return self

    def AddField(self, field: Any) -> RNTupleDescriptorBuilder:
        self._fields[field.GetId()] = field.Clone()
        if self._extension is not None:
            self._extension.MarkExtendedField(field)
        if not field.GetFieldName() and field.GetParentId() == kInvalidDescriptorId:
            self._zero = field.GetId()
        return self

    def _exists(self, field_id: int, what: str) -> RResult:
        if int(field_id) not in self._fields:
            return RResult(error=f"{what} with id '{int(field_id)}' doesn't exist")
        return RResult(True)

    def AddFieldLink(self, field_id: Any, link_id: Any) -> RResult:
        """``AddFieldLink(field, child)``: one field becomes a member of another."""
        for found in (self._exists(field_id, "field"),):
            if not found:
                return found
        if int(link_id) not in self._fields:
            return RResult(
                error=f"child field with id '{int(link_id)}' doesn't exist in NTuple"
            )
        if int(link_id) == self._zero:
            raise_ = "cannot make FieldZero a child field"
            return RResult(error=raise_)
        parent = self._fields[int(link_id)].GetParentId()
        if parent != kInvalidDescriptorId and parent != int(field_id):
            return RResult(
                error=f"field '{int(link_id)}' already has a parent ('{int(parent)}')"
            )
        if int(field_id) == int(link_id):
            return RResult(
                error=f"cannot make field '{int(field_id)}' a child of itself"
            )
        self._fields[int(link_id)].parent = int(field_id)
        self._fields[int(field_id)].links.append(int(link_id))
        return RResult(True)

    def AddFieldProjection(self, source_id: Any, target_id: Any) -> RResult:
        """``AddFieldProjection(source, target)``: a field shows another field's values."""
        found = self._exists(source_id, "field")
        if not found:
            return found
        if int(target_id) not in self._fields:
            return RResult(
                error=f"projected field with id '{int(target_id)}' doesn't exist in NTuple"
            )
        return self._project(int(source_id), int(target_id))

    def _project(self, source: int, target: int) -> RResult:
        if target == self._zero:
            return RResult(error="cannot make FieldZero a projected field")
        if source == target:
            return RResult(
                error=f"cannot make field '{target}' a projection of itself"
            )
        if self._fields[source].IsProjectedField():
            return RResult(
                error=f"cannot make field '{target}' a projection of an already projected "
                f"field"
            )
        held = self._fields[target]
        if held.IsProjectedField() and held.GetProjectionSourceId() != source:
            return RResult(
                error=f"field '{target}' has already a projection source "
                f"('{held.GetProjectionSourceId()}')"
            )
        held.source = source
        return RResult(True)

    def AddColumn(self, column: Any) -> RResult:
        """``AddColumn(column)``: one column joins the field it holds, at its index."""
        field_id = int(column.GetFieldId())
        found = self._exists(field_id, "field")
        if not found:
            return found
        field = self._fields[field_id]
        error = self._column_error(field, column)
        if error is not None:
            return RResult(error=error)
        if column.GetRepresentationIndex() <= 0:
            field.cardinality = column.GetIndex() + 1
        return self._record_column(field, column)

    def _column_error(self, field: _BuiltField, column: Any) -> str | None:
        """Why ``column`` cannot join ``field``, or ``None`` when its placement is valid."""
        if column.IsAliasColumn():
            physical = self._columns.get(int(column.GetPhysicalId()))
            if physical is None or physical.GetType() != column.GetType():
                return "alias column type mismatch"
        index, rep = column.GetIndex(), column.GetRepresentationIndex()
        if self._logical_of(field, index, rep) is not None:
            return "column index clash"
        if index > 0 and self._logical_of(field, index - 1, rep) is None:
            return "out of bounds column index"
        if rep > 0:
            return self._representation_error(field, index, rep)
        return None

    def _representation_error(self, field: _BuiltField, index: int, rep: int) -> str | None:
        """Validate a non-primary representation index against ``field``'s cardinality."""
        if self._logical_of(field, 0, rep - 1) is None:
            return "out of bounds representation index"
        if index >= field.cardinality:
            return "irregular column representations"
        return None

    def _record_column(self, field: _BuiltField, column: Any) -> RResult:
        """Store a validated column on ``field`` and update physical and extension counts."""
        logical = int(column.GetLogicalId())
        field.columns.append(logical)
        if not column.IsAliasColumn():
            self._n_physical += 1
        self._columns[logical] = column.Clone()
        if self._extension is not None:
            self._extension.MarkExtendedColumn(column)
        return RResult(True)

    def _logical_of(self, field: _BuiltField, index: int, rep: int) -> int | None:
        """The column a field holds at one index of one representation, if it holds one."""
        at = rep * field.cardinality + index
        if 0 <= at < len(field.columns):
            return field.columns[at]
        return None

    def AddCluster(self, cluster: Any) -> RNTupleDescriptorBuilder:
        if int(cluster.GetId()) in self._clusters:
            raise _RValueError("cluster id clash")
        self._n_entries = max(
            self._n_entries, int(cluster.GetFirstEntryIndex()) + int(cluster.GetNEntries())
        )
        self._clusters[int(cluster.GetId())] = cluster
        return self

    def AddClusterGroup(self, group: Any) -> RNTupleDescriptorBuilder:
        """``AddClusterGroup(group)``: one page list's clusters, and the entries they span."""
        if int(group.GetId()) in self._groups:
            raise _RValueError("cluster group id clash")
        self._n_entries = max(
            self._n_entries, int(group.GetMinEntry()) + int(group.GetEntrySpan())
        )
        self._group_summaries += int(group.GetNClusters())
        self._groups[int(group.GetId())] = group
        return self

    def AddExtraTypeInfo(self, info: Any) -> RResult:
        """``AddExtraTypeInfo(info)``: a class's streamer info, once."""
        if info in self._extra_type_infos:
            return RResult(error="extra type info duplicates")
        self._extra_type_infos.append(info)
        return RResult(True)

    def ShiftAliasColumns(self, offset: Any) -> None:
        """``ShiftAliasColumns(n)``: move the alias columns a later block of columns comes
        before, which is what a header read after an extension needs."""
        if not self._columns:
            return
        for logical in sorted(self._columns, reverse=True):
            if logical < self._n_physical:
                continue
            column = self._columns.pop(logical)
            moved = column.Clone()
            moved.logical = logical + int(offset)
            self._columns[moved.logical] = moved
            for field in self._fields.values():
                field.columns = [moved.logical if link == logical else link
                                 for link in field.columns]  # fmt: skip

    def AddAttributeSet(self, attr_set: Any) -> RNTupleDescriptorBuilder:
        self._attribute_sets.append(attr_set)
        return self

    def BeginHeaderExtension(self) -> RNTupleDescriptorBuilder:
        """Everything added from here on is part of the header extension."""
        self._extension = _HeaderExtension()
        return self

    def EnsureValidDescriptor(self) -> RResult:
        """``EnsureValidDescriptor()``: whether what was added makes a descriptor ROOT reads.

        The epoch must be one this format has - a descriptor read from a file no source
        checks twice - and every field that is no field zero must say whose member it is.
        A header extension is where the check stops: its fields arrived after the header,
        so the header cannot be held to them.
        """
        if self._epoch != 1:
            return RResult(error="unset or unsupported RNTuple epoch version")
        try:
            _check_name(self._name)
        except RException as why:
            return RResult(error=str(why))
        return RResult(True)

    def GetDescriptor(self) -> _BuiltDescriptor:
        """``GetDescriptor()``: what has been added so far, as it would be read."""
        return _BuiltDescriptor(self)

    def MoveDescriptor(self) -> _BuiltDescriptor:
        """``MoveDescriptor()``: the descriptor, once it is one ROOT could have written.

        ROOT *moves* the descriptor out - what it built is what the builder no longer
        holds, and a second ``MoveDescriptor`` answers what was added since.
        """
        self.EnsureValidDescriptor().ThrowOnError()
        made = _BuiltDescriptor(self)
        RNTupleDescriptorBuilder.__init__(self)
        return made


def CloneDescriptorSchema(descriptor: Any) -> _BuiltDescriptor:
    """``ROOT::Internal::CloneDescriptorSchema(desc)``: a descriptor's schema, and no pages.

    A program that reads a file's fields - which ones, of what type, in what columns - has
    no use for its clusters, its entries or the sizes its header and footer take on disk,
    and ROOT hands it a descriptor with those left out: the fields and columns as they were
    read, an on-disk size of nothing, and the header extension, which says which of them a
    later model added.
    """
    builder = RNTupleDescriptorBuilder()
    builder.SetNTuple(descriptor.GetName(), descriptor.GetDescription())
    schema = descriptor._ntuple._store.schema
    builder._fields = {
        int(field.GetId()): _field_of(field)
        for field in (descriptor._field_descriptor(each) for each in schema.fields)
    }
    columns = list(descriptor.GetColumnIterable())
    builder._columns = {int(column.GetLogicalId()): _column_of(column) for column in columns}
    aliases = getattr(getattr(descriptor, "_ntuple", None), "_store", None)
    for column, field in getattr(getattr(aliases, "schema", None), "aliases", ()):
        _add_alias(builder, columns, int(column), int(field))
    builder._zero = _add_zero(builder)
    builder._n_physical = int(descriptor.GetNPhysicalColumns())
    extension = descriptor.GetHeaderExtension()
    if extension is not None:
        made = _HeaderExtension()
        made.fields = list(extension.fields)
        made.columns = list(extension.columns)
        builder._extension = made
    return _BuiltDescriptor(builder)


def _add_zero(builder: RNTupleDescriptorBuilder) -> int:
    """The field zero a descriptor counts among its fields, which a file does not hold.

    ROOT's descriptor numbers it 0 and the fields that hold values after it; a schema this
    reads numbers the value-holding fields from 0, so the zero is given the number after
    the last one - nothing reads it, and the count is ROOT's.
    """
    zero = _BuiltField()
    zero.id = max(builder._fields, default=-1) + 1
    zero.structure = ENTupleStructure.kRecord
    builder._fields[zero.id] = zero
    return zero.id


def _add_alias(builder: RNTupleDescriptorBuilder, columns: Any, source: int,
               field: int) -> None:  # fmt: skip
    """A projected field's alias column: a column of its own that reads another's pages."""
    stored = next((column for column in columns if int(column.GetLogicalId()) == source), None)
    if stored is None:
        return
    made = _column_of(stored)
    made.logical = max(builder._columns, default=-1) + 1
    made.field = field
    builder._columns[made.logical] = made


def _field_of(field: Any) -> _BuiltField:
    """A field of a reading descriptor as the builder holds one."""
    made = _BuiltField()
    made.id = int(field.GetId())
    made.field_version = int(field.GetFieldVersion())
    made.type_version = int(field.GetTypeVersion())
    made.parent = int(field.GetParentId())
    made.structure = int(field.GetStructure())
    made.repetitions = int(getattr(field, "GetNRepetitions", lambda: 0)())
    made.name = str(field.GetFieldName())
    made.type = str(field.GetTypeName())
    made.alias = str(field.GetTypeAlias())
    made.description = str(field.GetFieldDescription())
    made.source = int(field.GetProjectionSourceId())
    made.checksum = field.GetTypeChecksum()
    made.links = [int(child) for child in field.GetLinkIds()]
    made.columns = [int(column) for column in field.GetLogicalColumnIds()]
    return made


def _column_of(column: Any) -> _BuiltColumn:
    """A column of a reading descriptor as the builder holds one."""
    made = _BuiltColumn()
    made.logical = int(column.GetLogicalId())
    made.physical = int(column.GetPhysicalId())
    made.field = int(column.GetFieldId())
    made.first = int(column.GetFirstElementIndex())
    made.index = int(column.GetIndex())
    made.rep = int(column.GetRepresentationIndex())
    made.bits = int(column.GetBitsOnStorage())
    made.type = int(column.GetType())
    return made


class _BuiltDescriptor:
    """A descriptor built by :class:`RNTupleDescriptorBuilder`, answering what a pool asks."""

    __slots__ = ("_order", "_clusters", "_grouped", "_name", "_description", "_fields",
                 "_columns", "_zero", "_extension", "_version", "_physical", "_entries",
                 "_attribute_sets", "_on_disk", "_groups", "_group_summaries",
                 "_extra_type_infos", "_features")  # fmt: skip

    def __init__(self, builder: RNTupleDescriptorBuilder) -> None:
        self._clusters = dict(builder._clusters)
        self._order = list(builder._clusters)
        self._groups = dict(builder._groups)
        self._group_summaries = builder._group_summaries
        self._extra_type_infos = list(builder._extra_type_infos)
        self._features = set(builder._features)
        grouped = [each for group in builder._groups.values() for each in group.GetClusterIds()]
        self._grouped = [each for each in grouped if each in self._clusters] or list(self._order)
        self._name, self._description = builder._name, builder._description
        self._fields = {key: field.Clone() for key, field in builder._fields.items()}
        self._columns = {key: column.Clone() for key, column in builder._columns.items()}
        self._zero = builder._zero
        self._extension = builder._extension
        if self._extension is not None:
            self._extension._descriptor = self
        self._version = (
            builder._epoch << 48 | builder._major << 32 | builder._minor << 16 | builder._patch
        )
        self._physical = builder._n_physical
        self._entries = builder._n_entries
        self._attribute_sets = list(builder._attribute_sets)
        self._on_disk = builder._on_disk_header

    def GetName(self) -> str:
        return self._name

    def GetDescription(self) -> str:
        return self._description

    def GetVersion(self) -> int:
        """``GetVersion()``: the format version, epoch above major above minor above patch."""
        return self._version

    def GetFieldZeroId(self) -> int:
        return self._zero

    def GetNFields(self) -> int:
        return len(self._fields)

    def GetNLogicalColumns(self) -> int:
        return len(self._columns)

    def GetNPhysicalColumns(self) -> int:
        return self._physical

    def GetNClusters(self) -> int:
        """How many clusters the footer's groups announce.

        ROOT counts them as the groups add them up, so a descriptor read from a header and
        a footer answers their sum before any page list arrived; a descriptor built by hand
        with clusters and no group answers the clusters it holds.
        """
        return max(self._group_summaries, len(self._clusters))

    def GetNActiveClusters(self) -> int:
        """How many clusters a page list brought the details of, which is what a reader
        needs before it can find a page."""
        return len(self._clusters)

    def GetNClusterGroups(self) -> int:
        return len(self._groups)

    def GetNExtraTypeInfos(self) -> int:
        return len(self._extra_type_infos)

    def GetExtraTypeInfoIterable(self) -> _Range:
        """``GetExtraTypeInfoIterable()``: the type information a footer carried."""
        return _Range(self._extra_type_infos)

    def GetClusterIterable(self) -> _Range:
        """``GetClusterIterable()``: the clusters whose details arrived, in group order."""
        return _Range([self._clusters[each] for each in self._order if each in self._clusters])

    def GetClusterGroupDescriptor(self, group_id: Any) -> Any:
        found = self._groups.get(int(group_id))
        if found is None:
            raise _RValueError(f"there is no cluster group {int(group_id)} in this RNTuple")
        return found

    def GetClusterGroupIterable(self) -> _Range:
        return _Range([self._groups[key] for key in sorted(self._groups)])

    def GetFeatureFlags(self) -> list[int]:
        """``GetFeatureFlags()``: the flags as the words a header and a footer write.

        The builder keeps them as bit numbers - ROOT's ``SetFeature`` takes one - and a
        file holds them sixty-four to a word, every word but the last marked by its top bit.
        """
        words: list[int] = [0]
        base = 0
        for flag in sorted(self._features):
            if flag % 64 == 0:
                raise _RValueError(f"invalid feature flag: {flag}")
            while flag > base + 63:
                words.append(0)
                base += 64
            words[-1] |= 1 << (flag - base)
        return words

    def AddClusterGroupDetails(self, group_id: Any, clusters: Any) -> RResult:
        """``AddClusterGroupDetails(id, clusters)``: a page list's clusters join the group.

        ROOT fills a group's details in one go, once its page list has been read, and
        refuses a second helping of them - which is what reading one page list twice is.
        """
        found = self._groups.get(int(group_id))
        if found is None:
            return RResult(error="invalid attempt to add details of unknown cluster group")
        if found.HasClusterDetails():
            return RResult(error="invalid attempt to re-populate cluster group details")
        held = list(clusters)
        if found.GetNClusters() != len(held):
            return RResult(error="mismatch of number of clusters")
        for cluster in held:
            if int(cluster.GetId()) in self._clusters:
                return RResult(error="invalid attempt to re-populate existing cluster")
        self._store_cluster_group_details(int(group_id), found, held)
        return RResult(True)

    def _store_cluster_group_details(self, group_id: int, found: Any, held: list[Any]) -> None:
        """Record validated cluster details on ``found`` in ascending entry order."""
        by_entry = sorted(held, key=lambda cluster: cluster.GetFirstEntryIndex())
        for cluster in held:
            self._clusters[int(cluster.GetId())] = cluster
        ids = [int(cluster.GetId()) for cluster in by_entry]
        made = RClusterGroupDescriptorBuilder.FromSummary(found)
        made.AddSortedClusters(ids)
        self._groups[group_id] = made.MoveDescriptor().Unwrap()
        self._order = ids

    def FindLogicalColumnId(self, field_id: Any, index: Any, rep: Any = 0) -> int:
        """``FindLogicalColumnId(field, columnIndex, representationIndex)``: which column of
        a field stores that index in that representation."""
        held = self._fields.get(int(field_id))
        if held is None or int(index) >= held.GetColumnCardinality():
            return kInvalidDescriptorId
        at = int(rep) * held.GetColumnCardinality() + int(index)
        columns = held.GetLogicalColumnIds()
        if at >= len(columns):
            return kInvalidDescriptorId
        return int(columns[at])

    def FindClusterId(self, physical: Any, index: Any) -> int:
        """``FindClusterId(columnId, index)``: the cluster whose window of that column holds
        that element of it, or ``kInvalidDescriptorId``.

        A descriptor with no cluster group has no element to point at, and a column no
        cluster holds is nowhere: ROOT answers the invalid id for both.
        """
        if not self._groups:
            return kInvalidDescriptorId
        wanted, at = int(physical), int(index)
        for key in sorted(self._groups):
            for cluster_id in self._groups[key].GetClusterIds():
                cluster = self._clusters.get(int(cluster_id))
                if cluster is None or not cluster.ContainsColumn(wanted):
                    return kInvalidDescriptorId
                if cluster.GetColumnRange(wanted).Contains(at):
                    return int(cluster_id)
        return kInvalidDescriptorId

    def GetNEntries(self) -> int:
        """Every entry of every cluster, as the clusters claim them."""
        return self._entries

    def GetNAttributeSets(self) -> int:
        return len(self._attribute_sets)

    def GetAttrSetIterable(self) -> _Range:
        """``GetAttrSetIterable()``: the attribute sets the footer links, in its order."""
        return _Range(self._attribute_sets)

    def GetOnDiskHeaderXxHash3(self) -> int:
        return self._on_disk[0]

    def GetOnDiskHeaderSize(self) -> int:
        return self._on_disk[1]

    def GetOnDiskFooterSize(self) -> int:
        return self._on_disk[2]

    def GetHeaderExtension(self) -> _HeaderExtension | None:
        """``GetHeaderExtension()``: the fields and columns a later model added, if any."""
        return self._extension

    def GetFieldDescriptor(self, which: Any) -> _BuiltField:
        found = self._fields.get(int(which))
        if found is None:
            raise _RValueError(f"there is no field {int(which)} in this RNTuple")
        return found

    def GetColumnDescriptor(self, which: Any) -> _BuiltColumn:
        found = self._columns.get(int(which))
        if found is None:
            raise _RValueError(f"there is no column {int(which)} in this RNTuple")
        return found

    def GetTopLevelFields(self, sort: Any = None) -> _Range:
        """``GetTopLevelFields([cmp])``: the fields nothing holds, in the order the file
        lists them - or, given a comparison of ids, in the order that comparison makes."""
        found = [field for field in self._fields.values() if field.GetParentId() == self._zero]
        if sort is None:
            return _Range(found)
        return _Range(sorted(found, key=_ByComparison(sort)))

    def GetFieldIterable(self, field: Any) -> _Range:
        """``GetFieldIterable(field)``: the fields directly under one, in schema order."""
        wanted = int(field.GetId() if hasattr(field, "GetId") else field)
        return _Range(
            [each for each in self._fields.values()
             if each.GetParentId() == wanted and each.GetId() != wanted]
        )  # fmt: skip

    def GetColumnIterable(self, field: Any = None) -> _Range:
        """``GetColumnIterable([field])``: the columns of one field, or of the RNTuple.

        A field's columns come in the order its representations list them, and the field
        zero - which no column belongs to - holds none.
        """
        if field is None:
            return _Range(self._columns.values())
        wanted = int(field.GetId() if hasattr(field, "GetId") else field)
        held = self._fields.get(wanted)
        if held is None:
            return _Range([])
        return _Range(
            [self._columns[column] for column in held.GetLogicalColumnIds()
             if column in self._columns]
        )  # fmt: skip

    def GetTypeNameForComparison(self, field: Any) -> str:
        """``GetTypeNameForComparison(field)``: the type name, as the file's version wrote it.

        ROOT before format version 1.0.0.1 did not renormalise a type name it recorded, so a
        file from then names ``Template<Template<float> >`` where the layout is the one
        ``Template<Template<float>>`` names; comparing a field of such a file is what this
        hides.
        """
        name = str(field.GetTypeName())
        if self._version & 0xFFFF < 1 and (self._version >> 32) & 0xFFFF == 0:
            return normalised_name(name)
        return name

    def FindNextClusterId(self, cluster_id: Any) -> int:
        """The cluster after this one in the groups' order, or ``kInvalidNTupleIndex``."""
        try:
            at = self._grouped.index(int(cluster_id))
        except ValueError:
            return kInvalidNTupleIndex
        if at + 1 == len(self._grouped):
            return kInvalidNTupleIndex
        return int(self._grouped[at + 1])

    def GetClusterDescriptor(self, cluster_id: Any) -> Any:
        """One cluster by its number."""
        found = self._clusters.get(int(cluster_id))
        if found is None:
            raise KeyError(f"this RNTuple descriptor has no cluster {cluster_id}")
        return found

    def Clone(self) -> _BuiltDescriptor:
        """``Clone()``: the same descriptor, which a test then reads further into."""
        builder = RNTupleDescriptorBuilder()
        builder._name, builder._description = self._name, self._description
        builder._fields = {key: field.Clone() for key, field in self._fields.items()}
        builder._columns = {key: column.Clone() for key, column in self._columns.items()}
        builder._zero = self._zero
        builder._n_physical = self._physical
        builder._n_entries = self._entries
        builder._clusters = {key: cluster.Clone() for key, cluster in self._clusters.items()}
        builder._groups = {key: group.Clone() for key, group in self._groups.items()}
        builder._group_summaries = self._group_summaries
        builder._extra_type_infos = list(self._extra_type_infos)
        builder._attribute_sets = list(self._attribute_sets)
        builder._features = set(self._features)
        builder._extension = self._extension
        builder._on_disk_header = self._on_disk
        epoch = (self._version >> 48) & 0xFFFF
        major = (self._version >> 32) & 0xFFFF
        builder._epoch, builder._major = epoch, major
        builder._minor, builder._patch = (self._version >> 16) & 0xFFFF, self._version & 0xFFFF
        made = _BuiltDescriptor(builder)
        made._order = list(self._order)
        return made

    def FindFieldId(self, name: Any, parent: Any = None) -> int:
        for field in self._fields.values():
            if field.GetFieldName() != str(name):
                continue
            if parent is None or field.GetParentId() == int(parent):
                return field.GetId()
        return kInvalidDescriptorId

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, _BuiltDescriptor):
            return NotImplemented
        return (self._name, self._fields, self._columns) == (
            other._name, other._fields, other._columns,
        )  # fmt: skip


class _ByComparison:
    """A sort key made of ROOT's comparison of two field ids, as ``std::sort`` uses it."""

    def __init__(self, compare: Any) -> None:
        self._compare = compare

    def __call__(self, field: _BuiltField) -> Any:
        compare = self._compare

        class _Key:
            def __init__(self, held: _BuiltField) -> None:
                self._held = held

            def __lt__(self, other: Any) -> bool:
                return bool(compare(self._held.GetId(), other._held.GetId()))

        return _Key(field)
