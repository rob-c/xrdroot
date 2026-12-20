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
from .model import RException, RResult, _RValueError, normalised_name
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
        self._type, self._position, self._nbytes = self.kTypeFile, 0, 0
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


class _HeaderExtension:
    """The fields and columns a header extension added, as the descriptor keeps them.

    An RNTuple written into with a model that grew - a field declared after entries were
    already written - records the new fields in an extension the header does not hold, and
    a descriptor says which fields and columns came from there.
    """

    def __init__(self) -> None:
        self.fields: list[int] = []
        self.columns: list[int] = []

    def MarkExtendedField(self, field: _BuiltField) -> None:
        self.fields.append(field.GetId())

    def MarkExtendedColumn(self, column: _BuiltColumn) -> None:
        self.columns.append(column.GetLogicalId())

    def GetNFields(self) -> int:
        return len(self.fields)

    def GetNLogicalColumns(self) -> int:
        return len(self.columns)

    def GetNPhysicalColumns(self) -> int:
        """The extension's columns that are stored themselves, an alias column's page
        being another field's."""
        return len([column for column in self.columns if not self._is_alias(column)])

    def _is_alias(self, logical: int) -> bool:
        return getattr(self, "_descriptor", None) is not None and (
            self._descriptor.GetColumnDescriptor(logical).IsAliasColumn()  # type: ignore[union-attr]
        )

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
        self._groups: list[Any] = []
        self._attribute_sets: list[_BuiltAttrSet] = []
        self._features: set[int] = set()
        self._extension: _HeaderExtension | None = None
        self._n_physical = 0
        self._n_entries = 0
        self._n_clusters = 0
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
        if column.IsAliasColumn():
            physical = self._columns.get(int(column.GetPhysicalId()))
            if physical is None or physical.GetType() != column.GetType():
                return RResult(error="alias column type mismatch")
        if self._logical_of(field, column.GetIndex(), column.GetRepresentationIndex()) is not None:
            return RResult(error="column index clash")
        if column.GetIndex() > 0 and self._logical_of(
            field, column.GetIndex() - 1, column.GetRepresentationIndex()
        ) is None:  # fmt: skip
            return RResult(error="out of bounds column index")
        if column.GetRepresentationIndex() > 0:
            if self._logical_of(field, 0, column.GetRepresentationIndex() - 1) is None:
                return RResult(error="out of bounds representation index")
            if column.GetIndex() >= field.cardinality:
                return RResult(error="irregular column representations")
        else:
            field.cardinality = column.GetIndex() + 1
        field.columns.append(int(column.GetLogicalId()))
        if not column.IsAliasColumn():
            self._n_physical += 1
        self._columns[int(column.GetLogicalId())] = column.Clone()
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
        self._n_entries = max(
            self._n_entries, int(cluster.GetFirstEntryIndex()) + int(cluster.GetNEntries())
        )
        self._n_clusters += 1
        self._clusters[int(cluster.GetId())] = cluster
        return self

    def AddClusterGroup(self, group: Any) -> RNTupleDescriptorBuilder:
        self._n_entries = max(
            self._n_entries, int(group.GetMinEntry()) + int(group.GetEntrySpan())
        )
        self._n_clusters = max(self._n_clusters, int(group.GetNClusters()))
        self._groups.append(group)
        return self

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
        """``MoveDescriptor()``: the descriptor, once it is one ROOT could have written."""
        self.EnsureValidDescriptor().ThrowOnError()
        return _BuiltDescriptor(self)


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
                 "_attribute_sets", "_on_disk")  # fmt: skip

    def __init__(self, builder: RNTupleDescriptorBuilder) -> None:
        self._clusters = dict(builder._clusters)
        self._order = list(builder._clusters)
        grouped = [each for group in builder._groups for each in group.GetClusterIds()]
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
        return len(self._clusters)

    def GetNClusterGroups(self) -> int:
        return len(self._clusters)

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
        return self._grouped[at + 1]

    def GetClusterDescriptor(self, cluster_id: Any) -> Any:
        """One cluster by its number."""
        found = self._clusters.get(int(cluster_id))
        if found is None:
            raise KeyError(f"this RNTuple descriptor has no cluster {cluster_id}")
        return found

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
