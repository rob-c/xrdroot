"""Reading an RNTuple an entry at a time: ``RNTupleReader``, its views, and what it prints.

A reader opens the RNTuple of a file by name - with a model saying which
fields to read, or with the model of every field it can hold - and
``LoadEntry(i)`` puts entry ``i``'s values in the model's default entry, in
the holders ``MakeField`` handed out. A view, ``GetView<T>(name)``, reads
one field by entry number, or a vector's items by their own number
(``"vpx._0"``). The values come from :mod:`xrdroot.rntuple`, a field's
whole column at a time, the first time a field is asked for.
"""

from __future__ import annotations

import weakref
from collections.abc import Iterator
from typing import Any, NoReturn

import numpy as np

from ...cppstd.cells import AttrRef, Cell, ItemRef
from ...cppstd.streams import cout, ostream
from ...errors import FormatError, UnsupportedFeatureError
from ...rntuple.pages import RPageSourceFile as _EnginePageSourceFile
from ..core.objects import typed
from ..stl import std
from .context import Guarded
from .details import print_details
from .fields import CXX, FieldType, RFieldPtr, data_key, field_type, normalised_name
from .metrics import ReaderMetrics, RNTupleMetrics
from .model import (
    ENTupleColumnType,
    REntry,
    RException,
    RField,
    RNTupleModel,
    _fill,
    _location,
    _put_members,
    ensure_matching_on_disk,
    field_of,
)
from .printing import field_tree, info_text, json_text

__all__ = ["RNTupleReader", "RNTupleView", "ENTupleInfo", "RNTupleDescriptor", "RActiveEntryToken",
           "GetProjectedFieldsOfModel", "RProjectedFields",
           "RClusterDescriptor", "RColumnRange", "RPageRange", "RPageInfo", "RPageSource",
           "RPageSourceFile", "RClusterPool", "ROnDiskPage"]  # fmt: skip


class ENTupleInfo:
    """``ENTupleInfo``: what ``PrintInfo`` prints."""

    kSummary = 0
    kStorageDetails = 1
    kMetrics = 2


def _opened(
    args: tuple[Any, ...],
) -> tuple[RNTupleModel | None, Any, Any, Any]:
    """The model, the options, the RNTuple's name and where it is, from ``Open``'s arguments.

    ROOT overloads ``Open`` on what a reader is given: a model to read into, the options a
    model of the file is to be made with, or neither, and then the RNTuple either by name
    and place or as the one a file handed out.
    """
    rest, options, model = _asked(list(args))
    if rest and hasattr(rest[0], "num_entries"):  # file->Get<ROOT::RNTuple>(name)
        return model, options, rest[0], None
    if len(rest) < 2:
        raise TypeError("RNTupleReader::Open takes a model or not, then the RNTuple's name and "
                        "the file it is in - or an RNTuple a file gave")  # fmt: skip
    return model, options, rest[0], rest[1]


def _asked(args: list[Any]) -> tuple[list[Any], Any, Any]:
    """The options and the model a reader was handed, and the RNTuple's name and place left."""
    made = RNTupleDescriptor.RCreateModelOptions
    options = args.pop(0) if args and isinstance(args[0], made) else None
    if args and isinstance(args[0], RNTupleModel):
        return args[1:], options, args[0]
    return args, options, None


def _ntuple(name: Any, place: Any) -> tuple[Any, Any]:
    """The RNTuple, and the file opened to read it if this opened one."""
    if place is None:
        return name, None
    _location(name, place)
    name = str(name).lstrip("/")
    reading = _settled(place)
    if reading is not None:  # an open TFile
        return reading[str(name)], None
    from ...file import open_root

    opened = open_root(str(place))
    try:
        return opened[name], opened
    except Exception:
        opened.close()
        raise


class _OptionalInt(int):
    """``std::optional<int>``-compatible integer supporting ``.value()`` and plain int use."""

    def value(self) -> int:
        return int(self)

    def has_value(self) -> bool:
        return True


def _settled(place: Any) -> Any:
    """What an open file holds, read from the bytes written into it where it is a file kept
    in memory - a ``TMemFile`` - and one written into, with nothing yet to read.

    An RNTuple written into a ``TMemFile`` goes into the file's bytes when the file is
    finished, and ROOT reads it back while the file is still open; here the writing side
    is let go first, so that what was written is the file the reading side finds. What
    follows a read is a file open for reading, as a ``TMemFile`` is once written.
    """
    writing, memory = getattr(place, "_writing", None), getattr(place, "_memory", None)
    if writing is not None and memory is not None:
        from ...file import open_root

        if hasattr(writing, "checkpoint"):
            writing.checkpoint()
        else:
            writing.close()
            place._writing = None
        place._reading = opened = open_root(memory)
        place._keys_from(opened)
        return opened
    return getattr(place, "_reading", None)


class _FieldLookupError(KeyError, IndexError):
    """Missing field logical id: satisfies both ``KeyError`` and ``IndexError`` callers."""

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


#: ``ROOT::kInvalidDescriptorId``: the number no field, column or cluster has.
kInvalidDescriptorId = 2**64 - 1


class RFieldDescriptor:
    """``ROOT::RFieldDescriptor``: metadata of one field inside an :class:`RNTupleDescriptor`."""

    def __init__(self, field: Any, columns: list[Any] | None = None) -> None:
        self._field = field
        #: The RNTuple's columns, which a field's type of storage is looked up in.
        self._columns = columns or []

    def GetFieldName(self) -> str:
        return str(self._field.name)

    def GetTypeName(self) -> str:
        return str(self._field.type)

    def GetTypeAlias(self) -> str:
        """``GetTypeAlias()``: the name the field's type was written with, where a typedef
        hid what it names - ``SG::sgkey_t`` for a ``std::uint32_t`` - and nothing where
        the file's type name is the whole story."""
        return str(getattr(self._field, "alias", ""))

    def GetFieldDescription(self) -> str:
        return str(self._field.description)

    def GetFieldVersion(self) -> int:
        """``GetFieldVersion()``: the version of the mechanics that wrote this field."""
        return int(getattr(self._field, "version", 0))

    def GetTypeVersion(self) -> int:
        """``GetTypeVersion()``: the class's own version, which its ``ClassDef`` declares."""
        return int(getattr(self._field, "type_version", 0))

    def GetTypeChecksum(self) -> int | None:
        """``GetTypeChecksum()``: the checksum of the class's layout, where the file has one.

        Only a field of a class with a dictionary records one, which the field's flags say:
        ``kTypeChecksum`` of ``ROOT::ENTupleFieldFlag``.
        """
        if not int(getattr(self._field, "flags", 0)) & 0x04:
            return None
        return int(getattr(self._field, "checksum", 0))

    def GetStructure(self) -> int:
        """``GetStructure()``: what the field's value is made of, as ``ENTupleStructure`` names it.

        A file numbers the roles from plain as zero - ``RNTupleSerializer::
        SerializeFieldStructure`` writes ``kPlain`` as ``0x00`` - while ROOT's enumeration
        counts from ``kInvalid``, so a plain field is ``kPlain`` and one past the file's
        number. A program compares what it is given here against ``ENTupleStructure``, so
        the file's number is what this converts.
        """
        from .descriptor import ENTupleStructure

        on_disk = int(getattr(self._field, "role", 0))
        return (
            on_disk + 1 if on_disk + 1 <= ENTupleStructure.kStreamer else ENTupleStructure.kUnknown
        )

    def GetLogicalId(self) -> int:
        return int(self._field.id)

    def GetId(self) -> int:
        """``GetId()``: the field's number, which ROOT's descriptor and builder both answer."""
        return int(self._field.id)

    def GetParentId(self) -> int:
        return int(self._field.parent)

    def GetNRepetitions(self) -> int:
        """``GetNRepetitions()``: how many values of the field one entry holds, which a
        file records under ``kFlagRepetitiveField`` for a fixed-size array and leaves out
        for every other field - ROOT's model answers one for those, and its descriptor
        answers what the flag has, which is nothing."""
        return int(getattr(self._field, "array_size", 0))

    def IsProjectedField(self) -> bool:
        """Whether the field is a projection: a name the model computed its value for."""
        return self.GetProjectionSourceId() != kInvalidDescriptorId

    def GetProjectionSourceId(self) -> int:
        """The field a projected field's values come from, and nothing for any other field.

        A projected field's record carries the flag and the id of the field it reads -
        ``kProjected`` and the link to its source - which is what ROOT answers from.
        """
        if not int(getattr(self._field, "flags", 0)) & 0x02:
            return kInvalidDescriptorId
        return int(getattr(self._field, "source", -1))

    def GetColumnCardinality(self) -> int:
        """``GetColumnCardinality()``: how many columns the field's default representation
        is stored in - zero for a field that holds one of its own, a record's members."""
        return len(self._representatives()[0])

    def GetColumnRepresentatives(self) -> list[list[int]]:
        """``GetColumnRepresentatives()``: how each of the field's representations is stored,
        as ``ROOT::ENTupleColumnType`` values - the codes a program compares by."""
        return [
            [RColumnDescriptor(self._column_of(column)).GetType() for column in group]
            for group in self._representatives()
        ]

    def _column_of(self, column: int) -> Any:
        """A schema column by its number."""
        return self._columns[int(column)]

    def GetLogicalColumnIds(self) -> list[int]:
        """``GetLogicalColumnIds()``: every column the field is stored in, its representations
        one after another - so a field kept two ways names two columns here, and
        ``GetLogicalColumnId(index, rep)`` is the ``rep * cardinality + index``-th of them.
        """
        return [int(column) for group in self._representatives() for column in group]

    def GetLogicalColumnId(self, columnIndex: Any, representationIndex: Any = 0) -> int:
        """One column's logical id, by which column of which representation it is."""
        groups = self._representatives()
        rep = int(representationIndex)
        if rep >= len(groups) or int(columnIndex) >= len(groups[rep]):
            return kInvalidDescriptorId
        return int(groups[rep][int(columnIndex)])

    def GetPhysicalColumnId(self, columnIndex: Any, representationIndex: Any = 0) -> int:
        """``GetPhysicalColumnId(i)``: where the ``i``-th column is stored.

        A column here is stored once, whatever names it answers to, so the physical id is
        the logical one: an alias column reads another field's page rather than a copy.
        """
        return self.GetLogicalColumnId(columnIndex, representationIndex)

    def _representatives(self) -> list[list[int]]:
        """The field's columns, grouped by representation, as the descriptor holds them."""
        return [
            [int(column) for column in group]
            for group in getattr(self._field, "columns", None) or []
        ]

    def GetLinkIds(self) -> list[int]:
        """``GetLinkIds()``: the fields this one links to - its children, in schema order.

        A record links to each of its members, the base classes first: ROOT names those
        ``:_0``, ``:_1``, and it is the id of one of those a program asks for to find a
        member the base class declares.
        """
        return [int(field) for field in getattr(self._field, "children", ())]


class _FieldZero:
    """The field a schema is walked from: the field zero a file records, or the one it lacks.

    ROOT's descriptor holds a field whose name is empty and whose parent is no field, and
    every top-level field is its child. A file written here records no such field, so the
    descriptor answers this stand-in instead: it names no place of its own, and the fields
    it links to are the top-level ones, in schema order.
    """

    def __init__(self, children: list[int]) -> None:
        self._children = list(children)

    def GetId(self) -> int:
        return kInvalidDescriptorId

    def GetParentId(self) -> int:
        """From the file's own point of view a field zero is the field that has no parent."""
        return kInvalidDescriptorId

    def GetFieldName(self) -> str:
        return ""

    def GetTypeName(self) -> str:
        return ""

    def GetFieldDescription(self) -> str:
        return ""

    def GetFieldVersion(self) -> int:
        return 0

    def GetLinkIds(self) -> list[int]:
        return list(self._children)


class RNTupleDescriptor:
    """``RNTupleDescriptor``: the RNTuple's name, description and size, as its header says."""

    #: ``kFeatureFlag_NestedDeferredColumns``: a deferred column of a collection was extended
    #: past what the header held, which happens when two RNTuples whose collection columns are
    #: encoded differently are merged. Added in 1.1.0.0 of the format.
    kFeatureFlag_NestedDeferredColumns = 0
    #: ``kFeatureFlag_COUNT``: how many flags the format defines, which is where a new one
    #: joins and what a reader compares a file's flags against.
    kFeatureFlag_COUNT = 1
    #: ``kFeatureFlag_Test``: the flag a test writes to say a file needs what this reader has
    #: not, which is how ROOT's forward-compatibility tests are written.
    kFeatureFlag_Test = 137

    def __init__(self, ntuple: Any = None, reader: Any = None) -> None:
        self._ntuple = ntuple
        #: The reader the descriptor came from: it owns the file the pages are read from,
        #: so a descriptor outliving its reader would otherwise find the file closed.
        self._reader = reader

    def GetName(self) -> str:
        return str(self._ntuple.name)

    def GetDescription(self) -> str:
        return str(self._ntuple.description)

    def GetNEntries(self) -> int:
        return len(self._ntuple)

    class RCreateModelOptions:
        """What a reconstructed schema holds: a default entry, the projections, and emulation.

        ROOT's ``CreateModel`` makes a model of the fields a file holds as it finds them,
        and a projected field is one of them: it is a field the file has a record of, so a
        model asked to reconstruct projections holds it as a projection again, mapped onto
        the field it reads - which is what makes a reader of it a reader of that field.

        A field of a class no dictionary declares cannot be a field of its class, and ROOT
        refuses the model rather than making a partial one; with emulation on, the field is
        rebuilt from the file's own description of it instead - a record of its members, or
        a collection of them - and marked ``kTraitEmulatedField``, which a writer refuses.
        """

        bare = False
        reconstruct_projections = False
        emulate_unknown_types = False

        def SetCreateBare(self, bare: bool) -> None:
            self.bare = bool(bare)

        def GetCreateBare(self) -> bool:
            return self.bare

        def SetReconstructProjections(self, reconstruct: bool) -> None:
            self.reconstruct_projections = bool(reconstruct)

        def GetReconstructProjections(self) -> bool:
            return self.reconstruct_projections

        def SetEmulateUnknownTypes(self, emulate: bool) -> None:
            self.emulate_unknown_types = bool(emulate)

        def GetEmulateUnknownTypes(self) -> bool:
            return self.emulate_unknown_types

    def CreateModel(self, options: RCreateModelOptions | None = None) -> RNTupleModel:
        """``CreateModel([options])``: a model of the file's fields, as its schema holds them.

        This is the one place a model of a file is refused: ROOT's reader builds its model
        when the model is asked for, and this layer when the reader is made, so the refusal
        of a class nothing declared is the descriptor's own here and the reader's there.
        """
        made = RNTupleDescriptor.RCreateModelOptions() if options is None else options
        model = _model_of(
            self._ntuple,
            bare=made.GetCreateBare(),
            projections=made.GetReconstructProjections(),
            emulate=made.GetEmulateUnknownTypes(),
            strict=True,
        )
        model.Freeze()
        return model

    def GetFieldZeroId(self) -> int:
        """``GetFieldZeroId()``: the synthetic top field's number, which a file does not hold.

        ROOT's descriptor gives the field zero a number of its own only where its schema
        records one; a file's schema starts at the first field that holds a value, so the
        number here is the one no field has.
        """
        return kInvalidDescriptorId

    def GetNClusters(self) -> int:
        return int(self._ntuple.num_clusters)

    def GetNElements(self, column: Any) -> int:
        """``GetNElements(id)``: how many elements a physical column holds, all clusters in.

        A column suppressed in a cluster is one another representation of its field took,
        so it holds nothing there; a column that starts partway through the file is counted
        only from where it starts.
        """
        wanted = int(column)
        total = 0
        for cluster in self.GetClusterIterable():
            if not cluster.ContainsColumn(wanted):
                continue
            held = cluster.GetColumnRange(wanted)
            if not held.IsSuppressed():
                total += held.GetNElements()
        return total

    def GetNActiveClusters(self) -> int:
        """``GetNActiveClusters()``: the clusters no later cluster group supersedes.

        Only a cluster group that re-writes a cluster it already holds makes a cluster
        inactive, which happens when a page is appended to a cluster committed earlier; a
        file whose page sink always starts a new cluster - every file written here - has as
        many active clusters as clusters.
        """
        return int(self._ntuple.num_clusters)

    def GetNClusterGroups(self) -> int:
        """``GetNClusterGroups()``: how many cluster groups the footer lists.

        A group is what a ``CommitClusterGroup`` closes, and a footer written here groups
        every cluster, so a file never told to commit a group has one for all of them.
        """
        return len(self._ntuple._store.groups)

    def GetAttrSetIterable(self) -> Any:
        """The attribute sets the RNTuple's footer links, as ``RNTupleAttrSetDescriptor``\\ s -
        a range, which a program walks or compares ``begin()`` and ``end()`` of."""
        from .attributes import RNTupleAttrSetDescriptor
        from .descriptor import _Range

        linked = self._ntuple._store.schema.attributes
        return _Range(RNTupleAttrSetDescriptor(each) for each in linked)

    def GetNAttributeSets(self) -> int:
        return len(self._ntuple._store.schema.attributes)

    def GetNFields(self) -> int:
        """Every field, the hidden top one ROOT counts included."""
        return len(self._ntuple._store.schema.fields) + 1

    def GetTopLevelFields(self, sort: Any = None) -> Any:
        """``GetTopLevelFields([cmp])``: the fields nothing holds, in schema order.

        Given a comparison of two field ids, ROOT hands the fields out in the order that
        comparison makes, which is how a program sorts them by name or by type name.
        """
        from .descriptor import _ByComparison, _Range

        found = [
            self._field_descriptor(field)
            for field in self._ntuple._store.schema.fields
            if getattr(field, "top", True)
        ]
        if sort is None:
            return _Range(found)
        return _Range(sorted(found, key=_ByComparison(sort)))

    def GetFieldIterable(self, field: Any) -> Any:
        """``GetFieldIterable(field)``: the fields directly under one, in schema order."""
        from .descriptor import _Range

        wanted = int(field.GetLogicalId() if hasattr(field, "GetLogicalId") else field)
        return _Range(
            [
                self._field_descriptor(each)
                for each in self._ntuple._store.schema.fields
                if int(getattr(each, "parent", -1)) == wanted and int(each.id) != wanted
            ]
        )

    def GetColumnIterable(self, field: Any = None) -> Any:
        """``GetColumnIterable([field])``: the columns of one field, or of the RNTuple.

        A field's columns come in the order its representations list them, so the index
        of each is the place it holds there - which is what a program comparing the
        columns of a field against the field's own numbers reads.
        """
        from .descriptor import _Range

        columns = self._ntuple._store.schema.columns
        if field is None:
            return _Range([RColumnDescriptor(column) for column in columns])
        wanted = int(field.GetLogicalId() if hasattr(field, "GetLogicalId") else field)
        held = [column for column in columns if int(column.field) == wanted]
        return _Range(
            [RColumnDescriptor(column, at) for at, column in enumerate(self._ordered(held))]
        )

    def _ordered(self, held: list[Any]) -> list[Any]:
        """A field's columns by representation and then by index, as a file lists them."""
        groups: dict[int, list[Any]] = {}
        for column in held:
            groups.setdefault(int(getattr(column, "rep", 0)), []).append(column)
        return [column for rep in sorted(groups) for column in groups[rep]]

    def GetNLogicalColumns(self) -> int:
        """``GetNLogicalColumns()``: every column, an alias column among them.

        A projected field reads another field's pages through an alias column, which a
        descriptor counts as a column of its own even though the file stores it once.
        """
        schema = self._ntuple._store.schema
        return len(schema.columns) + len(schema.aliases)

    def GetNPhysicalColumns(self) -> int:
        """``GetNPhysicalColumns()``: the columns the file stores, no alias column."""
        return len(self._ntuple._store.schema.columns)

    def GetQualifiedFieldName(self, fieldId: Any) -> str:
        """``GetQualifiedFieldName(id)``: the field's name from the top field down, dotted."""
        from .views import kInvalidDescriptorId as _invalid

        if int(fieldId) == _invalid:
            return ""
        names: list[str] = []
        here = next(
            (field for field in self._ntuple._store.schema.fields
             if int(field.id) == int(fieldId)),
            None,
        )  # fmt: skip
        while here is not None:
            names.append(str(here.name))
            if bool(getattr(here, "top", False)):
                break
            here = next(
                (field for field in self._ntuple._store.schema.fields
                 if int(field.id) == int(here.parent)),
                None,
            )  # fmt: skip
        return ".".join(reversed(names))

    def GetHeaderExtension(self) -> Any:
        """``GetHeaderExtension()``: the fields a later model added, which this reading
        folds into the schema as it reads the footer.

        A field written after the header has no place in it: the footer's extension says
        what came after, and a descriptor of the file says which fields and columns those
        were - which is what ``ROOT::Internal::CloneDescriptorSchema`` keeps.
        """
        from .descriptor import _HeaderExtension

        extended = _extended_fields(self._ntuple._store.schema)
        if not extended:
            return None
        made = _HeaderExtension()
        made.fields = [int(field.id) for field in extended]
        made.columns = [column for field in extended for column in _field_column_ids(field)]
        return made

    def GetOnDiskHeaderXxHash3(self) -> int:
        return int(getattr(self._ntuple._store, "header_xxhash3", 0))

    def GetOnDiskHeaderSize(self) -> int:
        return int(getattr(self._ntuple._store, "header_size", 0))

    def GetOnDiskFooterSize(self) -> int:
        return int(getattr(self._ntuple._store, "footer_size", 0))

    def GetVersion(self) -> int:
        """``GetVersion()``: the format version the file was written to, packed as ROOT packs
        it - the epoch above the major version above the minor one above the patch."""
        version = tuple(int(part) for part in self._ntuple.version)[:4]
        version = (*version, 0, 0, 0, 0)[:4]
        return version[0] << 48 | version[1] << 32 | version[2] << 16 | version[3]

    def Clone(self) -> RNTupleDescriptor:
        """``Clone()``: another descriptor of the same RNTuple, equal to this one."""
        made = RNTupleDescriptor(self._ntuple, self._reader)
        return made

    def __eq__(self, other: Any) -> bool:
        """Two descriptors are equal when they name the same RNTuple of the same fields."""
        if not isinstance(other, RNTupleDescriptor):
            return NotImplemented
        return (self.GetName(), self._schema_of(), self.GetNEntries()) == (
            other.GetName(), other._schema_of(), other.GetNEntries(),
        )  # fmt: skip

    def __hash__(self) -> int:
        return hash((self.GetName(), self.GetNEntries()))

    def _schema_of(self) -> tuple[Any, ...]:
        schema = self._ntuple._store.schema
        return tuple(
            (int(field.id), str(field.name), str(field.type), int(field.parent))
            for field in schema.fields
        )

    def _field_descriptor(self, field: Any) -> RFieldDescriptor:
        """A field's descriptor, with the columns its type of storage is looked up in."""
        return RFieldDescriptor(field, self._ntuple._store.schema.columns)

    def FindFieldId(self, name: Any, parent: Any = None) -> int:
        """``FindFieldId(name[, parent])``: the field's logical id, or ``kInvalidDescriptorId``.

        Given a parent, only that field's own children are looked through, which is how a
        program names a collection's subfield - ``FindFieldId("_0", FindFieldId("ids"))``.
        Dotted paths step from the top (or ``parent``) down through each child.
        """
        wanted = str(name)
        if "." in wanted:
            current = kInvalidDescriptorId if parent is None else int(parent)
            for key in wanted.split("."):
                current = self._child_id(key, current)
                if current == kInvalidDescriptorId:
                    break
            return current
        if parent is None:
            return self._unparented_field_id(wanted)
        for field in self._ntuple._store.schema.fields:
            if field.name == wanted and int(field.parent) == int(parent):
                return int(field.id)
        return kInvalidDescriptorId

    def _unparented_field_id(self, wanted: str) -> int:
        fields = self._ntuple._store.schema.fields
        for field in fields:
            if field.name == wanted and int(field.parent) == int(field.id):
                return int(field.id)
        for field in fields:
            if field.name == wanted:
                return int(field.id)
        return kInvalidDescriptorId

    def _child_id(self, name: str, parent: int) -> int:
        for field in self._ntuple._store.schema.fields:
            owner = kInvalidDescriptorId if field.top else int(field.parent)
            if owner == parent and field.name == name:
                return int(field.id)
        return kInvalidDescriptorId

    def FindPhysicalColumnId(
        self, fieldId: Any, representationIndex: Any = 0, index: Any = 0
    ) -> int:
        """``FindPhysicalColumnId(fieldId, rep, index)``: which column of the descriptor
        holds the ``index``-th column of a field's ``rep``-th representation.

        A field's value may be spread over several columns and over more than one
        representation; the number is the column's place in the cluster's own columns.
        """
        wanted = [column for column in self._ntuple._store.schema.columns
                  if int(column.field) == int(fieldId)
                  and int(getattr(column, "rep", 0)) == int(representationIndex)]  # fmt: skip
        at = int(index)
        if not 0 <= at < len(wanted):
            return kInvalidDescriptorId
        return int(wanted[at].id)

    def FindClusterId(self, columnId: Any, index: Any) -> int:
        """``FindClusterId(columnId, i)``: the cluster whose column holds the ``i``-th
        element of that column, or ``kInvalidDescriptorId`` when the column stops first."""
        seen, number = 0, 0
        store = self._ntuple._store
        for group in range(len(store.groups)):
            for cluster in store.clusters(group):
                held = self._elements_of(cluster, int(columnId))
                if seen <= int(index) < seen + held:
                    return number
                seen += held
                number += 1
        return kInvalidDescriptorId

    def _elements_of(self, cluster: Any, column: int) -> int:
        """How many elements one column of a cluster holds."""
        if 0 <= column < len(cluster.columns):
            return int(cluster.columns[column].total)
        return 0

    def GetFieldDescriptor(self, which: Any) -> RFieldDescriptor:
        """``GetFieldDescriptor(id)``, by a field's logical id or by its name."""
        fields = self._ntuple._store.schema.fields
        if isinstance(which, str):
            return self._field_descriptor(fields[self.FindFieldId(which)])
        for field in fields:
            if int(field.id) == int(which):
                return self._field_descriptor(field)
        raise _FieldLookupError(f"there is no field with logical id {which} in this RNTuple")

    def GetColumnDescriptor(self, which: Any) -> RColumnDescriptor:
        """``GetColumnDescriptor(id)``: one physical column of the RNTuple, by its number."""
        columns = self._ntuple._store.schema.columns
        wanted = int(which)
        if 0 <= wanted < len(columns) and int(columns[wanted].id) == wanted:
            return RColumnDescriptor(columns[wanted])
        for column in columns:
            if int(column.id) == wanted:
                return RColumnDescriptor(column)
        raise KeyError(f"there is no column {wanted} in this RNTuple")

    def FindLogicalColumnId(self, fieldId: Any, columnIndex: Any = 0,
                            representationIndex: Any = 0) -> int:  # fmt: skip
        """``FindLogicalColumnId(fieldId, column, rep)``: the field's ``column``-th column of
        its ``rep``-th representation, or ``kInvalidDescriptorId`` where it holds none."""
        for field in self._ntuple._store.schema.fields:
            if int(field.id) == int(fieldId):
                found = self._field_descriptor(field)
                return found.GetLogicalColumnId(columnIndex, representationIndex)
        return kInvalidDescriptorId

    def GetClusterDescriptor(self, index: int) -> RClusterDescriptor:
        """The ``index``-th cluster, in the order the groups list them."""
        cluster = self._cluster(int(index))
        return RClusterDescriptor(
            cluster, _columns(self._ntuple._store.schema), self._ntuple._store.schema,
            int(index),
        )  # fmt: skip

    def GetClusterIterable(self) -> Any:
        """``GetClusterIterable()``: every cluster, in the order the groups list them."""
        from .descriptor import _Range

        schema = self._ntuple._store.schema
        names = _columns(schema)
        return _Range(
            RClusterDescriptor(self._cluster(index), names, schema, index)
            for index in range(self.GetNClusters())
        )

    def GetFieldZero(self) -> Any:
        """``GetFieldZero()``: the field whose children are the top-level ones.

        A file may record a field zero of its own - a field with no name whose parent is no
        field - and this library's schema does not: a top-level field is its own parent
        there. What a descriptor still owes is the node a field tree is walked from and the
        graph a field tree is drawn as, so the field zero is answered here as that node.
        """
        return _FieldZero([field.GetId() for field in self.GetTopLevelFields()])

    def _cluster(self, index: int) -> Any:
        """One cluster by its place in the page lists, reading the groups as it goes."""
        store = self._ntuple._store
        seen = 0
        for group in range(len(store.groups)):
            for cluster in store.clusters(group):
                if seen == index:
                    return cluster
                seen += 1
        raise IndexError(f"this RNTuple has {seen} clusters, so there is no cluster {index}")


class RColumnDescriptor:
    """``ROOT::RColumnDescriptor``: one physical column's encoding and the field it holds.

    The column is stored once whichever fields answer to it - an alias column is the page
    of the field it projects - so a column has one physical number here, its own.
    """

    def __init__(self, column: Any, index: int = 0) -> None:
        self._column = column
        #: Which of the field's columns of one representation this is.
        self._index = int(index)

    def GetIndex(self) -> int:
        """``GetIndex()``: which column of the field's representation this one is."""
        return self._index

    def GetPhysicalId(self) -> int:
        return int(self._column.id)

    def GetLogicalId(self) -> int:
        return int(self._column.id)

    def GetFieldId(self) -> int:
        return int(self._column.field)

    def GetRepresentationIndex(self) -> int:
        """``GetRepresentationIndex()``: which of the field's representations this column is."""
        return int(getattr(self._column, "rep", 0))

    def GetType(self) -> int:
        """``GetType()``: the column's encoding, ``ROOT::ENTupleColumnType``.

        The number a file keeps for an encoding is not the number the C++ enumeration
        gives it, so the file's is looked up in the table of encodings by name.
        """
        from ...rntuple.columns import ENCODINGS

        found = ENCODINGS.get(int(self._column.type))
        if found is None:
            return ENTupleColumnType.kUnknown
        return int(getattr(ENTupleColumnType, "k" + found.name, ENTupleColumnType.kUnknown))

    def GetBitsOnStorage(self) -> int:
        return int(self._column.bits)

    def GetFirstElementIndex(self) -> int:
        """``GetFirstElementIndex()``: the element of the column this one holds first.

        Zero for a column the file has always had, and the element a column added partway
        through begins at - the entries before it read as its zeros.
        """
        if not int(getattr(self._column, "flags", 0)) & 0x01:
            return 0
        return int(getattr(self._column, "first", 0))

    def GetElementSize(self) -> int:
        """``GetElementSize()``: the bytes one element takes on disk, one bit rounded up."""
        return (int(self._column.bits) + 7) // 8

    def GetValueSize(self) -> int:
        return self.GetElementSize()

    def IsDeferred(self) -> bool:
        """Whether the column starts partway through the file, its first elements zero."""
        return bool(int(getattr(self._column, "flags", 0)) & 0x01)

    def IsDeferredColumn(self) -> bool:
        """``IsDeferredColumn()``: ROOT's spelling of a column that begins after element zero.

        ROOT answers it by the column's first element index rather than by a flag: a field
        the schema gained partway through a file begins at the entry it was added at, and
        every element before that one reads as its type's default.
        """
        return self.GetFirstElementIndex() != 0

    def IsAliasColumn(self) -> bool:
        """Whether this column is a projected field's name for another field's pages.

        A descriptor of a file lists the columns it stores; an alias column is the one a
        projected field reads through, and the file keeps it in the footer's list of
        projections rather than among its columns - so no column walked here is an alias.
        """
        return False

    def IsSuppressed(self) -> bool:
        """A column is never suppressed here: every page written holds its values."""
        return False

    def __repr__(self) -> str:
        return f"<RColumnDescriptor {self.GetPhysicalId()} of type {self.GetType():#x}>"


class RClusterDescriptor:
    """``RNTupleDescriptor::RClusterDescriptor``: one cluster's pages, column by column."""

    def __init__(self, cluster: Any, columns: list[str], schema: Any = None,
                 cluster_id: Any = None) -> None:  # fmt: skip
        self._cluster = cluster
        self._columns = columns
        #: The cluster's number, which is its place in the page lists - a file records no
        #: id of its own for one, and ROOT numbers them the way the groups list them.
        self._id = cluster_id
        #: The schema the cluster's columns belong to, which says which other representation
        #: of a field a suppressed column range takes its window from.
        self._schema = schema

    def GetId(self) -> int:
        """``GetId()``: the cluster's number, which a page's file name among others says."""
        return int(self._id or 0)

    def GetFirstEntryIndex(self) -> int:
        return int(self._cluster.first_entry)

    def GetNEntries(self) -> int:
        return int(self._cluster.entries)

    def GetNBytesOnStorage(self) -> int:
        """``GetNBytesOnStorage()``: the bytes every page of the cluster takes on disk."""
        return sum(
            int(size) for pages in self._cluster.columns for size in getattr(pages, "sizes", ())
        )

    def ContainsColumn(self, column: Any) -> bool:
        """``ContainsColumn(id)``: whether the cluster holds any pages of that column.

        A cluster holds a page list for every column of the schema, so a column the file
        gained after this cluster was written has a list of no pages here - and a column
        suppressed in this cluster is one whose pages another representation took.
        """
        index = self._column_id(column)
        return 0 <= index < len(self._cluster.columns) and bool(self._cluster.columns[index].counts)

    def GetColumnRange(self, column: int | str) -> RColumnRange:
        index = self._column_id(column)
        if not 0 <= index < len(self._cluster.columns):
            raise IndexError(f"No physical column {index} is present in this cluster.")
        return RColumnRange(index, self._cluster, self._schema)

    def GetPageRange(self, column: int | str) -> RPageRange:
        """The pages of one column in this cluster, by the column's name as well as its number."""
        return RPageRange(self._cluster, self._column_id(column))

    def Clone(self) -> RClusterDescriptor:
        """``Clone()``: the same cluster's page lists under a descriptor of their own.

        A test clones a cluster out of the descriptor guard it was read from so that the
        cluster stays readable after the guard has gone - here the clone holds the same
        pages, which the reader's own store keeps alive for the source's lifetime.
        """
        return RClusterDescriptor(self._cluster, self._columns, self._schema, self._id)

    def _column_id(self, column: Any) -> int:
        if isinstance(column, str):
            if column not in self._columns:
                raise KeyError(f"this RNTuple has no column called {column!r}")
            return self._columns.index(column)
        return int(column)


class RColumnRange:
    """A physical column's element interval and compression in one cluster.

    A column range of a representation another one took the cluster's values for is
    suppressed: no pages and no compression settings, and the window - where the elements
    start and how many there are - is the live representation's, as ROOT fills it in
    ``RClusterDescriptorBuilder::CommitSuppressedColumnRanges``.
    """

    def __init__(self, column: int, cluster: Any, schema: Any = None) -> None:
        self._column = column
        self._cluster = cluster
        self._schema = schema
        self._pages = cluster.columns[column]

    def GetPhysicalColumnId(self) -> int:
        return self._column

    def GetFirstElementIndex(self) -> int:
        live = self._live()
        return int((self._pages if live is None else live).first)

    def GetNElements(self) -> int:
        live = self._live()
        return int((self._pages if live is None else live).total)

    def GetCompressionSettings(self) -> _OptionalInt | None:
        return None if self.IsSuppressed() else _OptionalInt(int(self._pages.compression))

    def IsSuppressed(self) -> bool:
        return bool(self._pages.suppressed)

    def _live(self) -> Any:
        """The page list of the representation whose values this cluster holds instead, or
        ``None`` for a column that holds its own - and for one whose live column this
        cluster has nothing of either."""
        if not self.IsSuppressed() or self._schema is None:
            return None
        field = self._schema.columns[self._column].field
        groups = self._schema.fields[field].columns
        at = self._representation_index(groups)
        return None if at is None else self._live_at(groups, at)

    def _representation_index(self, groups: Any) -> int | None:
        """This column's slot within the representation group that contains it, if any."""
        for group in groups:
            if self._column in group:
                return int(group.index(self._column))
        return None

    def _live_at(self, groups: Any, at: int) -> Any:
        """The first unsuppressed sibling representation's pages at slot ``at``, or ``None``."""
        for group in groups:
            other = group[at] if at < len(group) else None
            if other is None or other >= len(self._cluster.columns):
                continue
            pages = self._cluster.columns[other]
            if not pages.suppressed:
                return pages
        return None


class RPageRange:
    """``RPageRange``: the pages a column has in one cluster, and where each starts."""

    def __init__(self, cluster: Any, column: int) -> None:
        self._column = column
        self._pages = cluster.columns[column] if 0 <= column < len(cluster.columns) else None

    def GetPhysicalColumnId(self) -> int:
        return self._column

    def GetNPages(self) -> int:
        return 0 if self._pages is None else len(self._pages.counts)

    def Find(self, index: Any) -> RPageInfo:
        """``Find(i)``: the ``i``-th page of this column, which is the page holding the
        column's element number ``i`` - pages hold elements in order, one after another."""
        started = 0
        for at in range(self.GetNPages()):
            page = RPageInfo(self._pages, at)
            if started <= int(index) < started + page.GetNElements():
                return page
            started += page.GetNElements()
        raise RException(
            f"column {self._column} has no page holding element {index}: its pages hold "
            f"{started} elements"
        )

    def GetPageInfos(self) -> Any:
        """The pages as ROOT's ``std::vector<RPageInfo>``, which the macro indexes with ``at``."""
        from ..stl import std

        pages = self._pages
        found = (
            []
            if pages is None or pages.suppressed
            else [RPageInfo(pages, index) for index in range(len(pages.counts))]
        )
        return std.vector["ROOT::RNTupleDescriptor::RPageRange::RPageInfo"](found)


class RPageInfo:
    """``RPageInfo``: one page's elements, bytes and place in the file."""

    def __init__(self, pages: Any, index: int) -> None:
        self._pages = pages
        self._index = index

    def GetNElements(self) -> int:
        return int(self._pages.counts[self._index])

    def HasChecksum(self) -> bool:
        return bool(self._pages.checked[self._index])

    def GetElementIndex(self) -> int:
        """How many elements of the column come before this page."""
        return int(self._pages.first) + int(self._pages.starts[self._index])

    def GetSize(self) -> int:
        return int(self._pages.sizes[self._index])

    def GetLocator(self) -> RPageLocator:
        """``GetLocator()``: where the page lies in the file, and how many bytes it takes."""
        return RPageLocator(int(self._pages.offsets[self._index]), self.GetSize())

    def __deepcopy__(self, memo: Any = None) -> RPageInfo:
        """A copy of a page is its place, not a copy of the pages it came from.

        ROOT's ``RPageInfo`` is four numbers; here it is an index into the pages its column
        holds in the cluster, and those pages belong to the descriptor and are never written
        through. A ``std::vector`` of pages copies each element as C++ copies one, and a copy
        that took the pages with it would copy a million-entry table once per page, which is
        what ``GetPageInfos`` did before this: forty seconds for four thousand pages.
        """
        del memo
        return RPageInfo(self._pages, self._index)


class RPageLocator:
    """``RPageStorage::RPageLocator``: a page's byte offset and how many bytes it has there.

    A pair, for a caller that unpacks one - which is how a page's place was first read
    here - and ROOT's two getters, which is how a program asks for it.
    """

    __slots__ = ("_offset", "_nbytes")

    def __init__(self, offset: int, nbytes: int) -> None:
        self._offset, self._nbytes = int(offset), int(nbytes)

    def GetOffset(self) -> int:
        return self._offset

    def GetNBytesOnStorage(self) -> int:
        return self._nbytes

    def __iter__(self) -> Any:
        """The pair itself: ``offset, size = page.GetLocator()`` unpacks as it always did."""
        return iter((self._offset, self._nbytes))

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, RPageLocator)
                and (other._offset, other._nbytes) == (self._offset, self._nbytes))  # fmt: skip

    def __hash__(self) -> int:
        return hash((self._offset, self._nbytes))

    def __repr__(self) -> str:
        return f"<RPageLocator at {self._offset} for {self._nbytes} bytes>"


def _columns(schema: Any) -> list[str]:
    """A name for every column, in column-id order: the field it belongs to.

    A field with several representations has one column per representation, so the name is
    the field's and the page range is picked by number when that matters.
    """
    names: list[str] = []
    for column in schema.columns:
        field = schema.fields[column.field] if column.field < len(schema.fields) else None
        names.append(field.name if field is not None else f"column {column.id}")
    return names


def _shape_of(name: str) -> Any:
    """The shape of a field's type, by the type name a file keeps."""
    try:
        return _shape(field_type(name))
    except UnsupportedFeatureError:
        return name


def _shape(kind: Any) -> str:
    """A field type's shape: what is left of it when every number is the same number.

    ROOT lets a view of one number read another - a ``float`` as a ``double``, a
    ``std::array<std::int8_t,4>`` as a ``std::array<char,4>`` - so whether a view fits the
    field it reads is a question of the shape, not of the names: what a record's members
    are, how many items an array holds and what kind of collection it is are what must
    match.
    """
    if kind is None:
        return "?"
    if kind.dtype is not None:
        return "number"
    if kind.bits:
        return f"bitset{kind.bits}"
    if kind.choices:
        return "variant(" + ",".join(_shape(choice) for choice in kind.choices) + ")"
    if kind.members is not None:
        # A record is read as the class it is: ROOT casts a number, not a class, so a
        # ``DataVector<int,float>`` is no view of a ``DataVector<int,double>``.
        return str(kind.cxx)
    if kind.item is not None:
        length = kind.array_size or ""
        return f"array{length}<{_shape(kind.item)}>"
    return str(kind.cxx)


def _check_versions(name: str, wanted: str, described: Any) -> None:
    """ROOT's version half of ``EnsureMatchingOnDiskField``: a field of the file's own name.

    The type name being the same, the layout may still not be: a class that declared a
    field version or a type version other than the one the file was written with describes
    other bytes under the same name. A class's own type version is the dictionary's, which
    this layer holds elsewhere, so a record is left to :func:`~.model.ensure_matching_on_disk`.
    """
    if described is None or field_type(wanted).record:
        return
    reasons: list[str] = []
    if int(described.GetFieldVersion()) != 0:
        reasons.append(f" field version 0 vs. {int(described.GetFieldVersion())};")
    if int(described.GetTypeVersion()) != 0:
        reasons.append(f" type version 0 vs. {int(described.GetTypeVersion())};")
    if reasons:
        raise RException(
            f"in-memory field {name} of type {wanted} is incompatible with on-disk field "
            f"{described.GetFieldName()}:" + "".join(reasons)
        )


#: How many values a fixed-size field's type repeats, as the file's own record of the field
#: counts them; ``None`` where the file's field says nothing of repetitions.
def _recorded_repetitions(described: Any) -> int | None:
    """The repetitions a field descriptor records, and nothing where it records none."""
    if described is None:
        return None
    return int(getattr(described, "GetNRepetitions", lambda: 0)())


def _incompatible(name: str, wanted: str, found: str, theirs: Any, described: Any) -> str:
    """ROOT's sentence for a view whose type is not the field's, one clause per difference.

    ROOT's ``EnsureMatchingOnDiskField`` names the differences it finds in the order its own
    comparison reports them: how many values a fixed-size field repeats, and - for a field of
    one value, where no number conversion covers the gap - the type name the file keeps. A
    difference neither clause covers keeps this layer's own wording, which says which view
    would have read the field.
    """
    mine = _repetitions_of(wanted)
    recorded = _recorded_repetitions(described)
    if mine is not None and recorded:
        return (
            f"in-memory field {name} of type {wanted} is incompatible with on-disk field "
            f"{name}: repetition count {mine} vs. {recorded};"
        )
    if _leaf_shape(theirs):
        return (
            f"in-memory field {name} of type {wanted} is incompatible with on-disk field "
            f"{name}: incompatible on-disk type name {found};"
        )
    return (
        f"the field {name!r} is a {found}, which is not what a view of {wanted} reads"
    )


def _repetitions_of(name: str) -> int | None:
    """How many values a type of that name repeats, and nothing for a type of one value."""
    try:
        return int(field_type(name).array_size) or None
    except UnsupportedFeatureError:
        return None


#: The two type names ROOT lets a view reach across: ``EnsureMatchingTypePrefix`` of a pair's
#: reconcile accepts a tuple's of its own and the other way round, and what tells them apart
#: then is how many subfields the file kept.
_PRODUCTS = frozenset({"std::pair", "std::tuple"})


def _product_subfields_mismatch(wanted: str, found: str, described: Any) -> str | None:
    """ROOT's sentence for a pair or tuple read as the other, and nothing where it allows it.

    A ``GetView<std::tuple<char>>`` of a field the file kept as a ``std::pair<char,float>``
    passes ROOT's prefix check - both are written ``std::pair<`` or ``std::tuple<`` - and
    then ``RPairField`` and ``RTupleField`` throw on the count of subfields the file kept,
    which is the sentence the class's own reconcile says. Only when neither name is one of
    those two is the difference another one's to explain.
    """
    if _product_of(wanted) is None or _product_of(found) is None:
        return None
    on_disk = len(described.GetLinkIds()) if described is not None else 0
    if _product_of(wanted) == "std::pair":
        # ``RPairField`` is always two values, so only the file's count can be wrong.
        if on_disk == 2:
            return None
        return f"invalid number of on-disk subfields for std::pair {on_disk}"
    count = _product_count(wanted)
    return (
        None
        if on_disk == count
        else f"invalid number of on-disk subfields for std::tuple {on_disk} vs. {count}"
    )


def _product_of(name: str) -> str | None:
    """``std::pair`` or ``std::tuple`` for a name of one of those, and nothing for another."""
    head = name.split("<")[0]
    return head if head in _PRODUCTS else None


def _product_count(name: str) -> int:
    """How many subfields a pair's or tuple's type name lists, nesting counted not at all."""
    inside = name[name.find("<") + 1 : name.rfind(">")]
    return 1 + sum(
        1 for depth, char in _nested(inside) if char == "," and depth == 0
    )


def _nested(text: str) -> Iterator[tuple[int, str]]:
    """Each character of a type's arguments with how deep inside an argument it is."""
    depth = 0
    for char in text:
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        yield depth, char


def _leaf_shape(shape: Any) -> bool:
    """Whether a shape is one value's - a number, a string, a bitset - and no structure's."""
    return not str(shape).startswith(("array", "variant(")) and "," not in str(shape)


def _readable(ntuple: Any) -> dict[str, FieldType]:
    """The type of every top field this layer can read a value of, by name."""
    found = {}
    for name, cxx in ntuple.cxx_types().items():
        try:
            kind = field_type(cxx)
            if hasattr(ntuple, "_store") and ntuple._store.schema.extra_type_info:
                _on_disk(kind, ntuple._store.schema, ntuple[name].node.field)
            found[name] = kind
        except UnsupportedFeatureError:
            described = _described(ntuple, name)
            if described is None:
                continue  # a nested collection or a variant: read through views of its parts
            found[name] = described
    return found


def _on_disk(kind: FieldType, schema: Any, field: Any) -> None:
    """An explicit RStreamerField overrides the default for this particular field."""
    from ...rntuple.schema import STREAMER
    from .model import _children

    if field.role == STREAMER:
        kind.streamed = True
        kind.members = ()
        return
    children = {schema.fields[i].name: schema.fields[i] for i in field.children}
    for name, child in _children(kind):
        if name in children:
            _on_disk(child, schema, children[name])


def _described(ntuple: Any, name: str) -> FieldType | None:
    """The type a field's C++ name does not give but the file's own field tree does.

    A collection made untyped - ROOT's ``RVectorField::CreateUntyped`` over a record, as an
    RNTuple a test fills through a ``std::vector`` of a class it declares is - has no C++
    type name of its own, so what an item is comes from the field kept under it: the record
    the file describes, and the leaves below that. A name that is a type of its own - a
    variant's, a nested collection's - is ``None`` here, read through views of its parts.
    """
    node = _top_field(ntuple, name)
    if node is None or not node.children:
        return None
    spelled = node.type.strip()
    if spelled and not spelled.endswith("<>"):
        return None
    fields = {field.id: field for field in ntuple._store.schema.fields}
    return FieldType(node.type, None, False, item=_described_record(fields, node.children[0]))


def _described_record(fields: dict[int, Any], ident: int) -> FieldType:
    """A record as the file's field tree keeps it: its members, each a field of its own."""
    node = fields[ident]
    members = [(fields[child].name, _described_record(fields, child)) for child in node.children]
    return FieldType(node.type, None, False, members=members)


def _top_field(ntuple: Any, name: str) -> Any:
    """The file's own description of a top-level field, by the name a reader asks for."""
    for field in ntuple._store.schema.fields:
        if field.top and field.name == name:
            return field
    return None


def _model_of(
    ntuple: Any, *, bare: bool = False, projections: bool = False,
    emulate: bool = False, strict: bool = False,
) -> RNTupleModel:  # fmt: skip
    """A model of every field this layer can hold an entry's value of.

    A class type is held as an object of the class a macro or a script declared, as
    ROOT's own model of the file holds it - ``ntpl017_shared_reader`` loads its
    ``Point2D`` entry by entry. With ``projections``, the fields the file records as
    projections are added as projections of the ones they read, which is ROOT's
    ``RCreateModelOptions``.

    A class nothing here declared has no members to lay out and no object to load a value
    into, which is what ROOT's field emulation stands in for: emulating, the model holds
    the record or the collection the file's own description of the field spells out.
    Without it ROOT refuses the model outright rather than making a partial one, so
    ``strict`` raises the descriptor's refusal and a reader - which ROOT makes its model of
    only when the model is asked for - leaves the field out and refuses in ``GetModel``.
    """
    model = RNTupleModel(bare=bare)
    #: The file's projected fields, which a model asked for them holds as projections; one
    #: not asked for holds each as the field it is, read through the column it aliases.
    projected = (
        {f.name for f in ntuple._store.schema.fields if _is_projection(f)} if projections else set()
    )
    principals = _principals(ntuple)
    for name, kind in _readable(ntuple).items():
        if name in projected:
            continue
        held = _held_kind(ntuple, name, kind, emulate=emulate, strict=strict)
        if held is None:
            continue
        field = field_of(name, held)
        field._column_reps = _representations(ntuple, name)
        field._principals = principals
        model.AddField(field)
    if projections:
        _add_projections(ntuple, model)
    return model


def _add_projections(ntuple: Any, model: RNTupleModel) -> None:
    """Add the file's projected fields to the model made from it, as projections again.

    The file records, for the projected field and for each field under it, the field it
    reads - ``vecSize`` reads the collection ``vec``, and ``aliasVec._0`` the item field
    ``vec._0`` - so the mapping a model is given is the descriptor's own answer, read by
    the projected field's qualified name.
    """
    schema = ntuple._store.schema
    by_id = _fields_by_id(schema)
    for field in schema.fields:
        if not getattr(field, "top", True) or not _is_projection(field):
            continue
        kind = field_type(field.type)
        sources: dict[str, str] = {}
        for under in [field, *_under(schema, field, by_id)]:
            source = by_id.get(int(getattr(under, "source", -1)))
            if source is not None:
                sources[_qualified(schema, under, by_id)] = _qualified(schema, source, by_id)
        if _qualified(schema, field, by_id) not in sources:
            continue
        model.AddProjectedField(RField(field.name, kind), _by_name(sources))


def _by_name(sources: dict[str, str]) -> Any:
    """The mapping a model takes: the qualified name of the field each name reads."""
    return lambda name: sources[str(name)]


def _is_projection(field: Any) -> bool:
    """Whether a field's record says it is a projection, as ``RFieldDescriptor`` reads it."""
    return bool(int(getattr(field, "flags", 0)) & 0x02) and int(getattr(field, "source", -1)) >= 0


def _fields_by_id(schema: Any) -> dict[int, Any]:
    """Every field of a schema by its id, for the walks that follow a child or a parent.

    One index serves every walk over one schema: a model may hold a hundred thousand
    fields (``ntuple_limits`` writes exactly that), and an index built per field walked
    costs the square of them.
    """
    return {int(field.id): field for field in schema.fields}


def _under(schema: Any, field: Any, by_id: dict[int, Any] | None = None) -> list[Any]:
    """Every field under this one, depth first, as the file's schema links its children."""
    found: list[Any] = []
    index = _fields_by_id(schema) if by_id is None else by_id
    for child in getattr(field, "children", ()):
        under = index.get(int(child))
        if under is not None:
            found += [under, *_under(schema, under, index)]
    return found


def _qualified(schema: Any, field: Any, by_id: dict[int, Any] | None = None) -> str:
    """A field's qualified name: its parents' names, dotted, from the top field down."""
    index = _fields_by_id(schema) if by_id is None else by_id
    names: list[str] = []
    here: Any = field
    while here is not None and not getattr(here, "top", True):
        names.append(str(here.name))
        here = index.get(int(getattr(here, "parent", -1)))
    if here is not None:
        names.append(str(here.name))
    return ".".join(reversed(names))


def _deferred_column_ids(schema: Any) -> set[int]:
    """The columns the file began partway through: what a header extension brought."""
    return {
        int(column.id) for column in schema.columns
        if int(getattr(column, "flags", 0)) & 0x01
    }  # fmt: skip


def _field_column_ids(field: Any) -> list[int]:
    """Every column id of a field across all of its representations."""
    return [int(column) for group in field.columns for column in group]


def _extended_fields(schema: Any) -> list[Any]:
    """The fields added after the header, identified by carrying a deferred column."""
    deferred = _deferred_column_ids(schema)
    return [field for field in schema.fields if deferred.intersection(_field_column_ids(field))]


class _FileColumn:
    """``RFieldBase::fPrincipalColumn``: the column a field's values lie in.

    A macro asks it where the field's values begin - ``GetFirstElementIndex()`` - which is
    zero for a field the file has always had and the entry a late-added field starts at, so
    that the entries written before it read as its zeros.
    """

    def __init__(self, first: int) -> None:
        self._first = int(first)

    def GetFirstElementIndex(self) -> int:
        return self._first

    def __repr__(self) -> str:
        return f"<column from element {self._first}>"


def _principals(ntuple: Any) -> dict[str, Any]:
    """Each field's first column in the file, by qualified name."""
    if not hasattr(ntuple, "_store"):
        return {}
    schema = ntuple._store.schema
    firsts: dict[int, _FileColumn] = {}
    for column in schema.columns:
        deferred = bool(int(getattr(column, "flags", 0)) & 0x01)
        first = int(getattr(column, "first", 0)) if deferred else 0
        firsts.setdefault(int(column.field), _FileColumn(first))
    by_id = _fields_by_id(schema)
    found: dict[str, Any] = {}
    for field in schema.fields:
        found[_qualified(schema, field, by_id)] = _first_below(schema, field, firsts)
    return found


def _first_below(schema: Any, field: Any, firsts: dict[int, _FileColumn]) -> Any:
    """The first column a field or anything under it is read from, depth first.

    ROOT attaches a field to the first column of its own or of its first subfield, so a
    record answers where its first member's values begin.
    """
    if int(field.id) in firsts:
        return firsts[int(field.id)]
    for child in field.children:
        made = _first_below(schema, schema.fields[int(child)], firsts)
        if made is not None:
            return made
    return None


def _representations(ntuple: Any, name: str) -> list[list[int]]:
    """Column codes on disk are distinct from the public C++ enumeration."""
    from ...rntuple.columns import ENCODINGS

    if not hasattr(ntuple, "_store"):
        return []
    columns = ntuple._store.schema.columns
    return [
        [
            getattr(
                ENTupleColumnType,
                "k" + ENCODINGS[columns[index].type].name,
                ENTupleColumnType.kUnknown,
            )
            for index in rep
        ]
        for rep in ntuple[name].node.reps
    ]


def _undeclared(kind: FieldType) -> bool:
    """Whether a record's class is one nothing here declared, so that no object holds it.

    A structural record - the one a collection's members are kept in - has no class of its
    own, which is why a file names no type for it; a model holds it as the mapping of its
    members, which is the shape ROOT gives it and not a class nothing declared. A class
    nothing declared has a name: the name is what is undeclared.
    """
    if not kind.record or not isinstance(kind.holder(), dict):
        return False
    return bool(str(kind.cxx))


def _needs_emulation(kind: FieldType) -> bool:
    """Whether any part of a field's type is a class nothing here declared.

    ROOT refuses a field whose type needs a class it has no dictionary for, at whichever
    depth that class sits - a vector of it, a record holding it - and rebuilds the whole
    field from the file's description when it is told to emulate it.
    """
    if _undeclared(kind):
        return True
    if kind.item is not None and not str(kind.cxx):
        # A structural collection, which a file names no type for: the item it holds and
        # the members of that are the file's own shape, which a model builds itself.
        return False
    if kind.item is not None and _needs_emulation(kind.item):
        return True
    return any(_needs_emulation(member) for _name, member in kind.members or ())


def _undeclared_name(kind: FieldType) -> str | None:
    """The first class of a type that nothing here declared, whichever depth it sits at."""
    if _undeclared(kind):
        return str(kind.cxx)
    parts = [kind.item, *(member for _name, member in kind.members or ())]
    for part in parts:
        if part is not None and (found := _undeclared_name(part)) is not None:
            return found
    return None


def _unknown_type(kind: FieldType) -> str:
    """What ROOT reports of a field whose type holds a class it has no dictionary for."""
    return f"unknown type: {_undeclared_name(kind)}"


def _unknown_types(ntuple: Any) -> list[str]:
    """What ROOT reports of each top field whose type holds a class nothing declared."""
    return [
        _unknown_type(kind)
        for kind in _readable(ntuple).values()
        if _needs_emulation(kind)
    ]  # fmt: skip


def _held_kind(
    ntuple: Any, name: str, kind: FieldType, *, emulate: bool, strict: bool
) -> FieldType | None:
    """The type a model holds a field as, and nothing where it holds no field of it.

    A type nothing here declared is no field of a model unless the model was told to
    emulate it, which is the field rebuilt from the file's own description of it; a
    descriptor's ``CreateModel`` refuses the file over it, and a reader - whose model ROOT
    makes only when the model is asked for - leaves the field out and refuses then.
    """
    if not _needs_emulation(kind):
        return kind
    if not emulate:
        if strict:
            raise RException(_unknown_type(kind))
        return None
    top = _top_field(ntuple, name)
    if top is None:
        raise RException(_unknown_type(kind))
    return _emulated_from_disk(ntuple, int(top.id))


def _emulated_from_disk(ntuple: Any, ident: int) -> FieldType:
    """One field of a file's own description, rebuilt as the type it says it is.

    ROOT's ``RFieldBase::Create`` builds a field of its type name first and, where the
    class behind the name has no dictionary, rebuilds the field from the descriptor: a
    record as its members' fields, a collection - a class with a collection proxy, whose
    type name is no container's - as the items the file keeps under it. What comes back is
    marked emulated, which is the trait a writer refuses a model of.

    A record is its members' fields, each read from the file's tree again; a container
    keeps the type its name spells and takes the item the file keeps under it; and a leaf's
    name is one this layer reads whole, so nothing is left to emulate there.
    """
    schema = ntuple._store.schema
    node = _fields_by_id(schema)[int(ident)]
    kind = _named_kind(node)
    if kind is None or _needs_emulation(kind):
        return _rebuilt(ntuple, node, schema)
    return kind


def _named_kind(node: Any) -> FieldType | None:
    """The type a field's name declares, and nothing where no dictionary here declares it."""
    try:
        return field_type(str(node.type))
    except UnsupportedFeatureError:
        return None


def _rebuilt(ntuple: Any, node: Any, schema: Any) -> FieldType:
    """A record, or a class the file writes as a collection, as the fields the file keeps."""
    from .descriptor import ENTupleStructure

    described = RFieldDescriptor(node, schema.columns)
    links = [int(child) for child in described.GetLinkIds()]
    named = _named_kind(node)
    if named is not None and named.item is not None and links:
        named.item = _emulated_from_disk(ntuple, links[0])
        return named
    if described.GetStructure() == ENTupleStructure.kRecord:
        fields = _fields_by_id(schema)
        members = [(str(fields[child].name), _emulated_from_disk(ntuple, child)) for child in links]
        return _emulated(FieldType(str(node.type), None, False, members))
    if described.GetStructure() == ENTupleStructure.kCollection and links:
        item = _emulated_from_disk(ntuple, links[0])
        return _emulated(FieldType(str(node.type), None, False, item=item))
    raise RException(f"unknown type: {node.type}")


def _emulated(kind: FieldType) -> FieldType:
    """The type of a field ROOT emulated, which ``GetTraits`` reports of the field.

    The flag is set rather than passed because it is what a file's own description of a
    field says and not what its type's name says: ``FieldType`` is a type name read into
    members, and one rebuilt from a file is the same type name read from a file - the
    difference is where it came from, which the field's traits report.
    """
    setattr(kind, "emulated", True)  # noqa: B010 - a flag on a type name, not a field
    return kind


def _load_record(held: Any, value: Any, kind: FieldType) -> None:
    """Populate a record holder, skipping fields absent from an older file (schema evolution)."""
    if isinstance(value, bytes):
        from ..core.declared import _fill
        from .streaming import unpack

        _fill(held, type(held), unpack(kind.cxx, value))
        return
    members = {
        name: member.value(value[key])
        for name, member in (kind.members or ())
        if (key := data_key(name, member)) in value
    }
    _put_members(held, kind, members)


def _load_array(held: Any, value: Any, item: FieldType) -> None:
    """Populate a fixed-size ``std::array<T, N>`` holder element by element."""
    for idx, elem in enumerate(value):
        held[idx] = item.value(elem)


def _load(held: Any, value: Any, kind: FieldType | None = None,
          disk: FieldType | None = None) -> None:  # fmt: skip
    """Put one entry's value in its holder: a number or string, a vector's items, or - for a
    record, whose field type ``kind`` names its members - each member's value.

    ``disk`` is the type the file keeps the field as, which a model may hold another way: a
    reader of a ``float`` column through a model of ``double`` converts it as ROOT does, and
    refuses what ROOT refuses - a value the field's type cannot hold.
    """
    if kind is not None and kind.atomic:
        held.store(value)
    elif kind is not None and kind.product:
        from .model import _put_product

        _put_product(held, kind.value(value))
    elif isinstance(held, RFieldPtr):
        held.value = _cast(held.kind, value, disk) if kind is not None else held.kind.value(value)
    elif isinstance(held, (AttrRef, Cell, ItemRef)):
        held.value = value
    elif kind is not None and kind.members is not None:
        _load_record(held, value, kind)
    else:
        _load_items(held, value, kind)


def _load_items(held: Any, value: Any, kind: FieldType | None) -> None:
    """Keep the bound container alive while replacing the items of the previous entry."""
    if kind is None or kind.item is None:
        held.assign(value)
    elif kind.array_size:
        _load_array(held, value, kind.item)
    else:
        _fill(held, RField("", kind), value)


def _check_model_castable(model: RNTupleModel, ntuple: Any) -> None:
    """ROOT's refusal to read a column as a field of another kind of number.

    A model a reader is given holds the fields it will read the file's values into, and a
    value is read as the field's type: an integer column into a float field, or a real one
    into an integer field, has no value of the asked-for shape - ROOT throws where the
    reader is made, before any entry is read. A float column read as a double is not that:
    every value of it is a value of the wider type, and an integer is read as an integer of
    any width, with each value's range checked as it is read.
    """
    ensure_matching_on_disk(model, RNTupleDescriptor(ntuple))
    for name, made in model.fields().items():
        mine = made.kind()
        theirs = _file_kind(ntuple, name)
        if theirs is None:
            continue
        _check_family(name, _number_of(mine), _number_of(theirs))


def _file_kind(ntuple: Any, name: str) -> FieldType | None:
    """The type the file keeps a field as; ``None`` where it keeps no field of that name."""
    try:
        return field_type(ntuple[name].cxx_type)
    except (AttributeError, KeyError, UnsupportedFeatureError):
        return None


def _number_of(kind: FieldType) -> Any:
    """The number type a field or a collection of them holds, or ``None`` for anything else."""
    if kind.dtype is not None and not kind.record:
        return kind.dtype
    if kind.item is not None and kind.item.dtype is not None:
        return kind.item.dtype
    return None


#: The NumPy kinds of an integer: a bool and every signed and unsigned width are one family,
#: which a macro's ``char``, ``bool`` and ``int16_t`` are all read across.
INTEGERS = frozenset("iub")


def _check_family(name: str, mine: Any, theirs: Any) -> None:
    """Refuse a field of one number family reading a column of the other."""
    if mine is None or theirs is None or mine.kind == theirs.kind:
        return
    if {mine.kind, theirs.kind} <= INTEGERS:
        return
    raise RException(
        f"the field {name!r} is a {CXX[theirs.name]} in the file and a {CXX[mine.name]} in "
        "the model, and a real number is not read as an integer nor an integer as a real "
        "one: declare the field with the other type, or read the file's own field"
    )


class RProjectedFields:
    """``ROOT::Internal::RProjectedFields``: the projected fields a model holds.

    A projected field is not one of the model's own fields - it has no column and takes no
    value - so it is held apart, in a field zero of its own, and a program asks that one
    for the projections as it asks the model for its fields.
    """

    def __init__(self, model: RNTupleModel) -> None:
        self._model = model

    def GetFieldZero(self) -> Any:
        """``GetFieldZero()``: the container of the projected fields, in the order added."""
        from .model import RFieldZero

        zero = RFieldZero()
        for name, projection in self._model.projected().items():
            zero.Attach(projection.field)
            del name
        return zero

    def IsEmpty(self) -> bool:
        return not self._model.projected()

    def GetSourceField(self, target: Any) -> Any:
        """``GetSourceField(target)``: the field a projected field reads its values from."""
        for projection in self._model.projected().values():
            if projection.field is target:
                return self._model.GetField(projection.sources[target.GetQualifiedFieldName()])
        raise RException(f"{target.GetQualifiedFieldName()} is not a projected field of this model")


def GetProjectedFieldsOfModel(model: RNTupleModel) -> RProjectedFields:
    """``ROOT::Internal::GetProjectedFieldsOfModel(model)``: the model's projections."""
    return RProjectedFields(model)


class RNTupleReader(Guarded):
    """``ROOT::RNTupleReader``: an RNTuple's entries, loaded one at a time into a model's entry.

    A reader is a context manager too, as ROOT's Python layer makes it: the
    end of the ``with`` block lets the file go and refuses the reader from
    then on (see :mod:`.context`).
    """

    CONTEXT_NAME = "RNTupleReader"

    def __init__(self, ntuple: Any, model: RNTupleModel | None, file: Any = None,
                 options: Any = None) -> None:  # fmt: skip
        self._ntuple, self._file = ntuple, file
        #: ROOT's ``fCreateModelOptions``: what a model of the file is made with, which
        #: decides whether a class nothing here declared is emulated from the file's own
        #: description of it or refused.
        self._options = RNTupleDescriptor.RCreateModelOptions() if options is None else options
        if model is not None and model.projected():
            raise RException(
                "a model has projected fields, so this reader cannot be made of it: a "
                "projection shows the values of the field it reads, so a reader made of "
                "one would read that field twice. Read the file's own model, and the "
                "fields it records as projections with it"
            )
        if model is not None:
            _check_model_castable(model, ntuple)
        #: Whether the model has been reconciled with the file's own fields, which ROOT does
        #: when the model is handed out rather than when the reader is made.
        self._reconciled = model is not None
        self._model = model._handed_over() if model is not None else _model_of(
            ntuple,
            projections=self._options.GetReconstructProjections(),
            emulate=self._options.GetEmulateUnknownTypes(),
        )  # fmt: skip
        self._model.Freeze()
        self._model._bulk_source = weakref.ref(self)
        self._columns: dict[str, Any] = {}
        #: The plan an entry of the model is loaded by: the fields' types, the types the file
        #: keeps them as, and what each of them converts a value with - properties of the file
        #: and the model, which a walk of a million entries asked of every one of them.
        self._plan: list[tuple[Any, ...]] | None = None
        self._plan_for: Any = None
        self._plan_len = -1
        self._metrics = ReaderMetrics(ntuple._store)
        #: What this reader's entry tokens pin, which outlives the reader itself.
        self._active_entries = _ActiveEntriesControlBlock(self._metrics)
        #: The warning ROOT's ``DeserializeFooter`` prints of a footer that links attribute
        #: sets: the feature is experimental, and a reader is told so once.
        from .attributes import announce

        announce(len(ntuple._store.schema.attributes))

    @staticmethod
    def Open(*args: Any) -> RNTupleReader:
        """``Open([options][, model,] name, path)``, or ``Open(...[,] ntuple)`` of a file's."""
        model, options, name, place = _opened(args)
        ntuple, file = _ntuple(name, place)
        return RNTupleReader(ntuple, model, file, options)

    def __repr__(self) -> str:
        return f"<RNTupleReader of {self._ntuple.name!r}, {len(self._ntuple)} entries>"

    def __iter__(self) -> Iterator[int]:
        return iter(range(len(self._ntuple)))

    def GetEntryRange(self) -> range:
        return range(len(self._ntuple))

    def GetNEntries(self) -> int:
        return len(self._ntuple)

    def GetModel(self) -> RNTupleModel:
        """``GetModel()``: the model this reader holds, reconciled with the file's fields.

        ROOT builds a model from the descriptor and connects it to the page source when it
        is asked for, so a class whose dictionary describes other members than the file's
        record holds is refused there and not when the reader was made - and so is a class
        no dictionary here declares, which a model is made of only when the reader was
        given the options that emulate it.
        """
        if not self._reconciled:
            unknown = _unknown_types(self._ntuple)
            if unknown and not self._options.GetEmulateUnknownTypes():
                raise RException(unknown[0])
            ensure_matching_on_disk(self._model, self.GetDescriptor())
            self._reconciled = True
        return self._model

    def CreateEntry(self) -> REntry:
        """``CreateEntry()``: an entry of fresh values, one per field this reader holds."""
        return self._model.CreateEntry()

    def GetDescriptor(self) -> RNTupleDescriptor:
        return RNTupleDescriptor(self._ntuple, self)

    def OpenAttributeSet(self, name: Any) -> Any:
        """``OpenAttributeSet(name)``: a reader of one of the RNTuple's attribute sets."""
        from .attributes import RNTupleAttrSetReader

        return RNTupleAttrSetReader(self._ntuple.attribute_set(str(name)), self)

    def get(self) -> RNTupleReader:
        return self

    def __del__(self) -> None:
        """The file this reader opened is closed with it, as ROOT's reader closes its own."""
        self._close()

    def _close(self) -> None:
        block = getattr(self, "_active_entries", None)
        if block is not None:
            block.close()
        if getattr(self, "_file", None) is not None:
            self._file.close()

    def column(self, name: str) -> Any:
        """A field's values, every entry's, as a view or a loaded entry reads them - counted
        by the reader's metrics, once they are on.

        A view asks for its column once per item it hands out, so the column already
        read, with nothing left for the metrics to count, is answered first and alone.
        """
        found = self._columns.get(name)
        if found is None or self._metrics.counts(name):
            return self._metrics.reading(name, lambda: self._read(name))
        return found

    def _read(self, name: str) -> Any:
        """A field's values, every entry's, read the first time they are asked for.

        A page whose checksum is wrong stops the reading here rather than being decoded
        into numbers: ROOT's reader throws an ``RException`` for a damaged page, and so
        does this one, whichever page of the column it is.
        """
        if name not in self._columns:
            self._unzip_wholly(name)
            try:
                self._columns[name] = self._items(name)
            except FormatError as why:
                raise RException(str(why)) from None
        return self._columns[name]

    def _unzip_wholly(self, name: str) -> None:
        """Check every page of the clusters this field is in, as ROOT's parallel unzip does.

        With implicit MT on, a cluster's pages are unsealed together - the reading is spread
        over the threads - so a damaged page anywhere in a cluster the field lives in fails
        the reading of it, whether or not that page holds any of its values.
        """
        try:
            from ...rdf.frame import IsImplicitMTEnabled
        except ImportError:  # no RDataFrame here: nothing is read in parallel
            return
        if not IsImplicitMTEnabled():
            return
        from ..ntuple.pages import every_sealed_page as _every_sealed_page

        for cluster in self._clusters_of(name):
            for column, raw, summed in _every_sealed_page(self._ntuple, cluster):
                _verified_sealed_page(column, raw, summed)

    def _clusters_of(self, name: str) -> list[int]:
        """The clusters the field's columns have pages in, by the page list's numbering."""
        store = self._ntuple._store
        columns = {int(column) for group in self._ntuple[name].node.reps for column in group}
        found: list[int] = []
        seen = 0
        for group in range(len(store.groups)):
            for cluster in store.clusters(group):
                if any(
                    0 <= column < len(cluster.columns) and cluster.columns[column].counts
                    for column in columns
                ):
                    found.append(seen)
                seen += 1
        return found

    def _items(self, name: str) -> Any:
        """A collection's item views use flat indices even across empty entries."""
        if "._0." in name:
            prefix, member = name.rsplit("._0.", 1)
            return [item[member] for item in self._read(prefix + "._0")]
        head, _, rest = name.rpartition(".")
        if head and rest == "_0":
            rows = self._read(head)
            if isinstance(rows, list):
                return [item for row in rows for item in row]
            return rows.flat
        return self._ntuple[name].array(tagged=True)

    def _bulk_view(self, name: str, kind: Any) -> RNTupleView:
        """The view a bulk read of ``name`` walks: values of the field's own type."""
        return RNTupleView(self, name, None if kind is None else kind.cxx)

    def _bulk_first_entries(self) -> list[int]:
        """Where each cluster's entries begin, which is what a bulk's local index counts from."""
        from .metrics import _clusters

        return [int(cluster.first_entry) for cluster in _clusters(self._ntuple._store)]

    def EnableMetrics(self) -> None:
        """``EnableMetrics()``: the reader counts what it reads from now on."""
        self._metrics.metrics.Enable()

    def GetMetrics(self) -> RNTupleMetrics:
        """``GetMetrics()``: the reader's counters, ``RNTupleReader.RPageSourceFile.*``."""
        return self._metrics.metrics

    def CreateActiveEntryToken(self) -> RActiveEntryToken:
        """``CreateActiveEntryToken()``: a token saying which entry a thread is about to use."""
        return RActiveEntryToken(self._active_entries)

    def LoadEntry(self, entry: Any, into: Any = None) -> None:
        """``LoadEntry(i)``: entry ``i``'s values put in the default entry, or in ``into``."""
        number = int(entry)
        if not 0 <= number < self.GetNEntries():
            #: ROOT's ``RPageSource::LoadEntry`` refuses an entry the source has not got,
            #: in these words, before it reads any column of it.
            raise RException(f"entry with index {number} out of bounds")
        target = self._model.GetDefaultEntry() if into is None else into
        self._model._check_entry(target)
        # The fields this entry loads are the source's active columns, so that what the
        # page source counts is this entry's pages and not a view's whole column.
        for name in target.values():
            self._metrics.attach(name)
        for name, held, kind, disk, same, callbacks, evolving in self._loading(target):
            value = self.column(name)[number]
            if same is None:
                _load(held, value, kind, disk)
            else:
                held.value = same(value)
            if evolving:
                self._evolve(name, kind, value, held)
            for callback in callbacks:
                callback(held)
        self._metrics.load_entry(number, list(target.values()))

    def _loading(self, target: Any) -> list[tuple[Any, ...]]:
        """How each of ``target``'s fields is loaded, worked out once for the entry's model.

        A field's type, the type the file keeps it as, and the conversion between the two are
        properties of the file and of the model rather than of the entry: ``_disk_type``
        parses the file's spelling of a type, which a walk of a million entries of a field
        would otherwise parse a million times to be told the same type. A field the file
        keeps as the model holds it needs no conversion at all, which is the common fill of
        a reader - the same test :meth:`_cast` makes for every value, made once here.
        """
        values = target.values()
        if self._plan is not None and self._plan_for is target and self._plan_len == len(values):
            return self._plan
        plan: list[tuple[Any, ...]] = []
        for name, held in values.items():
            kind = target.kind(name)
            disk = _disk_type(self, name, kind)
            plan.append((name, held, kind, disk, _same_type(held, kind, disk),
                         self._model.GetField(name)._callbacks,
                         kind is not None and kind.record))  # fmt: skip
        self._plan, self._plan_for, self._plan_len = plan, target, len(values)
        return plan

    def _evolve(self, name: str, kind: FieldType | None, value: Any, held: Any) -> None:
        """Match dictionary rules against the stored class version before running assignments."""
        from ..core.schemarules import rules_for

        if kind is None or not kind.record:
            return
        rules = rules_for(kind.cxx, create=False)
        if rules is None:
            return
        field = self._ntuple[name].node.field
        for rule in rules.FindRules(field.type, field.type_version):
            rule.Apply(value, held)

    @typed
    def GetView(self, kind: Any, name: Any, *rest: Any) -> RNTupleView:
        """``GetView<T>(name[, ptr])``, or ``GetView(name, ptr[, typeName])``: one field's
        values by number, ``view(i)`` - as ``T``, or into memory the program lends the view.

        ROOT makes four calls of one name here: a view of ``T``; a view of ``T`` that
        reads into a pointer; a view of no type that reads into a pointer, its type
        being the file's; and that one with a type named, ``typeid(T)`` or its
        spelling, which the values are converted to as a ``GetView<T>`` would.
        """
        field_name = str(name)
        self._check_field(field_name)
        pointer = rest[0] if rest else None
        if len(rest) > 1:
            target = _named_type(rest[1])
            return RNTupleView(self, field_name, None, bound=pointer, type_name=target.cxx,
                               target=target)  # fmt: skip
        if kind is not None and not _is_void(kind):
            self._check_castable(field_name, kind)
        return RNTupleView(self, field_name, kind, bound=pointer)

    def _check_castable(self, name: str, kind: Any) -> None:
        """ROOT refuses a view of a type the field it reads is not, before a value is read.

        A field's type is the normalised name the file keeps, so the type a view is asked
        for is normalised the same way: a ``GetView<DataVector<int>>`` is a view of the
        field of a ``DataVector<int,double>`` - the default its dictionary declares - and
        not of the one of a ``DataVector<int,float>``, which ROOT throws on. A number is a
        view of any number the field holds - ROOT converts a ``float`` to a ``double``, and
        a ``std::int8_t`` to a ``char`` - so only a type with no number to it is held to
        its name.

        A field of the same name is held to its versions, which is ROOT's
        ``EnsureMatchingOnDiskField``: a view's own field answers the versions its class
        declares, and a file written by a class that declared others is refused, never
        read as if the classes agreed.
        """
        wanted = normalised_name(kind)
        found = self._field_type_name(name)
        if found is None:
            return
        described = self._field_descriptor(name)
        if found == wanted:
            _check_versions(name, wanted, described)
            return
        theirs = _shape_of(found)
        if _shape(field_type(kind)) != theirs:
            raise RException(
                _product_subfields_mismatch(wanted, found, described)
                or _incompatible(name, wanted, found, theirs, described)
            )

    def _field_descriptor(self, name: str) -> Any:
        """The file's own record of a field by name, and nothing where it keeps none."""
        descriptor = self.GetDescriptor()
        field_id = descriptor.FindFieldId(name)
        if field_id == kInvalidDescriptorId:
            return None
        return descriptor.GetFieldDescriptor(field_id)

    def _field_type_name(self, name: str) -> str | None:
        """The type name of a field by name - a record's member by its dotted name too.

        ``None`` where the reader holds no such field, which is no comparison to make:
        a name the file keeps but no dictionary describes is still a name a view may read.
        """
        descriptor = self.GetDescriptor()
        field_id = descriptor.FindFieldId(name)
        if field_id != kInvalidDescriptorId:
            return descriptor.GetFieldDescriptor(field_id).GetTypeName()
        try:
            return str(self._model.GetField(name).kind().cxx)
        except (KeyError, AttributeError, RException):
            return None

    @typed
    def GetDirectAccessView(self, kind: Any, name: Any) -> RNTupleView:
        """``GetDirectAccessView<T>(name)``: one field's values by the number each has
        from the start of its column, every entry's without a load."""
        field_name = str(name)
        self._check_field(field_name)
        return RNTupleView(self, field_name, kind)

    def _check_field(self, name: str) -> None:
        """A field of this RNTuple, by name, or a refusal naming it and the RNTuple.

        A collection's items are fields of their own, named ``_0`` under it, and a
        vector of vectors nests one deeper; they are asked for the same way.
        """
        if name in self._ntuple:
            return
        head, _, rest = name.partition(".")
        if rest and set(rest.split(".")) == {"_0"} and _is_collection(self._ntuple, head):
            return
        raise RException(f"no field named '{name}' in RNTuple '{self._ntuple.name}'")

    def GetCollectionView(self, name: Any) -> Any:
        """``GetCollectionView(name)``: a vector field's sizes, and views of its items."""
        from .views import RNTupleCollectionView

        self._check_field(str(name))
        return RNTupleCollectionView(self, str(name))

    def PrintInfo(self, what: Any = ENTupleInfo.kSummary, output: ostream | None = None) -> None:
        """``PrintInfo([what[, os]])``: the summary box of the RNTuple's fields, the storage
        its pages take, or the reader's metrics, written to ``std::cout`` or ``os``."""
        stream, kind = cout if output is None else output, int(what)
        if kind == ENTupleInfo.kStorageDetails:
            print_details(self._ntuple, stream)
        elif kind == ENTupleInfo.kMetrics:
            self._metrics.metrics.Print(stream)
        else:
            stream.write(info_text(self._ntuple))

    def Show(self, entry: Any, output: ostream | None = None) -> None:
        """``Show(i[, os])``: entry ``i`` in JSON, as ROOT writes it to ``std::cout`` or
        ``os`` - every field of the RNTuple this layer can read, a record's members
        among them, whichever the reader's model reads. ROOT shows an entry through a
        reader of its own, so what it reads is not counted by this one's metrics."""
        stream = cout if output is None else output
        values = {name: self._read(name)[int(entry)] for name in _readable(self._ntuple)}
        stream.write(json_text(values, stream, field_tree(self._ntuple)))


class RPageSourceFile(_EnginePageSourceFile):
    """Access a file's descriptor and restrict reads to an entry range.

    ROOT's one class is both halves: a source a program asks for entries by range and
    sealed pages of - the reader's view here - and the page-level machinery a cluster
    pool reads clusters through, which the engine's own class is. This is the engine's
    class with the reader's view laid over it, so a translated program that names
    ``ROOT::Internal::RPageSourceFile`` in full is answered by the one object ROOT's
    name stands for: ``SetEntryRange`` refuses a range past the dataset's end in ROOT's
    words, and ``LoadClusters`` reads the clusters the file's pages make.
    """

    def __init__(self, name: str, path: str, options: Any = None) -> None:
        super().__init__(str(name), str(path), options)
        self._name, self._path = name, path
        self._reader: RNTupleReader | None = None
        self._range = range(0)

    def Attach(self) -> None:
        if self._reader is None:
            super().Attach()
            self._reader = RNTupleReader.Open(self._name, self._path)
            self._range = self._reader.GetEntryRange()

    @staticmethod
    def Create(name: Any, path: Any, options: Any = None) -> RPageSourceFile:
        """``RPageSource::Create(ntupleName, path)``: a file's page source, already attached.

        ROOT's factory hands back a source ready to be read from, which
        ``RNTupleJoinTable::Add`` and every other user of one takes as it is; the
        ``Attach`` a file source needs is done here rather than left to the caller.
        """
        source = RPageSourceFile(str(name), str(path), options)
        source.Attach()
        return source

    def _attached(self) -> RNTupleReader:
        if self._reader is None:
            raise RException("Call Attach before using an RNTuple page source.")
        return self._reader

    def GetNEntries(self) -> int:
        return self._attached().GetNEntries()

    def SetEntryRange(self, bounds: Any) -> None:
        start, count = bounds
        if start < 0 or count < 0 or start + count > self.GetNEntries():
            raise RException("invalid entry range for this page source")
        self._range = range(start, start + count)

    def GetEntryRange(self) -> Any:
        return self._range

    def GetSharedDescriptorGuard(self) -> Any:
        return self._attached().GetDescriptor()

    def Close(self) -> None:
        if self._reader is not None:
            self._reader._close()
            self._reader = None

    _destruct = Close

    def LoadSealedPage(self, columnId: Any, index: Any, sealedPage: Any) -> None:
        """``LoadSealedPage(columnId, index, sealedPage)``: one page's bytes, still sealed.

        ``index`` names the element by its cluster and its place in it, and the page the
        element lies in is the one read - as the page lies on disk, compressed, with the
        checksum computed for it. A damaged page is refused here rather than decoded into
        numbers that look like data, which is what ROOT's page source does when it checks
        the page checksum. A sealed page given no buffer is told the size it needs.
        """
        from ..ntuple.pages import sealed_page as _sealed_page

        index = _local_index(index)
        ntuple = self._attached()._ntuple
        raw, elements, summed = _sealed_page(ntuple, int(columnId), index)
        _verified_sealed_page(int(columnId), raw, summed)
        sealedPage.SetNElements(elements)
        sealedPage.SetHasChecksum(summed)
        _filled_sealed_page(sealedPage, raw)


def _local_index(index: Any) -> Any:
    """An element's place in its cluster, from the pair a brace-init spells.

    ``LoadSealedPage(0, {0, 0}, page)`` is ``RNTupleLocalIndex{0, 0}`` to C++, which
    converts a braced pair into the class and which arrives here as a list of two numbers;
    a program that named the class itself hands one over already.
    """
    from .views import RNTupleLocalIndex

    if isinstance(index, (list, tuple)) and len(index) == 2:
        return RNTupleLocalIndex(index[0], index[1])
    return index


#: ``ROOT::Internal::RPageSource``: the one kind of page source here, a file's own.
RPageSource = RPageSourceFile


def _verified_sealed_page(column: int, raw: bytes, summed: bool) -> None:
    """Refuse a page whose checksum is not the one computed for its bytes.

    ROOT checks the page checksum where a page is unsealed, and so does this: a check is
    eight bytes of XXH3 against eight bytes read beside the page, which is cheap enough to
    do every time and the only way a damaged page is told from a page of odd numbers.
    """
    if not summed:
        return
    from ...rntuple.checksum import checksum

    if checksum(raw[:-8]) != int.from_bytes(raw[-8:], "little"):
        raise RException(
            f"the RNTuple page checksum of column {column} does not match the page: the "
            "eight bytes stored after it are not the checksum of what precedes them, so "
            "the file is damaged there and the page cannot be read"
        )


def _filled_sealed_page(sealedPage: Any, raw: bytes) -> None:
    """Copy a page's bytes into the buffer a program lent it, or say how many it needs."""
    intended = sealedPage.GetBuffer()
    sealedPage.SetBufferSize(len(raw))
    if intended is None:
        return
    if len(intended) < len(raw):
        raise RException(
            f"the buffer given for a sealed page holds {len(intended)} bytes, and the page "
            f"takes {len(raw)}; a page source reads a page whole or not at all"
        )
    intended.view(np.uint8)[: len(raw)] = np.frombuffer(raw, dtype=np.uint8)


class _ActiveEntriesControlBlock:
    """``RNTupleReader::RActiveEntriesControlBlock``: what a reader and its tokens share.

    A token pins the cluster of the entry it names, so that two threads reading different
    entries of one reader do not evict each other's pages. The pinning belongs to the
    reader's page source, and the block is a ``shared_ptr`` so that a token outlives the
    reader: once the reader is gone the block has no page source, and a token's
    ``SetEntryNumber`` keeps the number and pins nothing - which is what ROOT does, and why
    ``token.SetEntryNumber`` after ``reader.reset()`` is no error.
    """

    def __init__(self, pools: Any) -> None:
        self._pools = pools
        self._pins: dict[int, int] = {}
        self._closed = False

    def close(self) -> None:
        """The reader let its page source go: what a token does now pins nothing."""
        self._closed = True

    def activate(self, entry: int) -> None:
        """Pin the cluster of ``entry``, refusing a number no cluster holds."""
        if self._closed:
            return
        cluster = self._pools.page_pools().cluster_of_entry(entry)
        if cluster is None:
            raise RException(f"entry number {entry} out of range")
        count = self._pins.get(cluster, 0)
        self._pins[cluster] = count + 1
        if count == 0:
            self._pools.page_pools().pin(cluster)

    def deactivate(self, entry: int) -> None:
        """Let the cluster of ``entry`` go, once no token holds it any more."""
        if self._closed:
            return
        cluster = self._pools.page_pools().cluster_of_entry(entry)
        if cluster is None:
            return
        count = self._pins.get(cluster, 0) - 1
        if count > 0:
            self._pins[cluster] = count
            return
        self._pins.pop(cluster, None)
        self._pools.page_pools().unpin(cluster)


class ROnDiskPage:
    """``ROOT::Internal::ROnDiskPage``: raw compressed bytes of one on-disk RNTuple page."""

    class Key:
        """Lookup key pairing a physical column ID with its page index in a cluster."""

        def __init__(self, physical_column_id: Any = 0, page_no: Any = 0) -> None:
            self.fPhysicalColumnId = int(physical_column_id)
            self.fPageNo = int(page_no)

    def __init__(self, data: bytes) -> None:
        self._data = data

    def GetAddress(self) -> bytes:
        return self._data

    def GetSize(self) -> int:
        return len(self._data)


class _LoadedCluster:
    """One loaded cluster returned by :meth:`RClusterPool.GetCluster`."""

    def __init__(self, source: Any, cluster: RClusterDescriptor) -> None:
        self._source = source
        self._cluster = cluster

    def GetOnDiskPage(self, key: ROnDiskPage.Key) -> ROnDiskPage | None:
        pages = self._cluster.GetPageRange(key.fPhysicalColumnId).GetPageInfos()
        if not 0 <= key.fPageNo < len(pages):
            return None
        offset, size = pages[key.fPageNo].GetLocator()
        raw = bytes(self._source.read(offset, size))
        return ROnDiskPage(raw)


class RClusterPool:
    """``ROOT::Internal::RClusterPool``: reads raw on-disk clusters from an ``RPageSourceFile``."""

    def __init__(self, source: RPageSourceFile) -> None:
        self._source = source

    def GetCluster(self, cluster_id: Any, columns: Any = ()) -> _LoadedCluster:
        del columns
        reader = self._source._attached()
        desc = reader.GetDescriptor()
        cluster = desc.GetClusterDescriptor(int(cluster_id))
        return _LoadedCluster(reader._ntuple._store.source, cluster)


class RActiveEntryToken:
    """``RNTupleReader::RActiveEntryToken``: the entry a thread sharing a reader is about to use.

    ROOT pins that entry's cluster in its page source's caches, so that two threads reading
    different entries do not evict each other's pages: a pinned cluster's pages stay in the
    page pool when no reading holds them, and the cluster stays in the cluster pool, so
    reading the entry again reads nothing. The token keeps the entry number, and the pins
    its control block holds, which outlive the reader.
    """

    def __init__(self, control: _ActiveEntriesControlBlock | None = None) -> None:
        self._control = control
        self._entry: int | None = None

    def __copy__(self) -> RActiveEntryToken:
        """A copy of a token pins the same entry again, as ``RActiveEntryToken(other)`` does."""
        copied = RActiveEntryToken(self._control)
        copied.SetEntryNumber(self.GetEntryNumber())
        return copied

    def __deepcopy__(self, memo: dict[int, Any]) -> RActiveEntryToken:
        """The same as ``__copy__``: C++'s copy of a token shares the control block, and pins
        the same entry again - only the pin count grows, so only it is copied."""
        return self.__copy__()

    def SetEntryNumber(self, entry: Any) -> None:
        """Name an entry: its cluster is pinned before the previous entry's is unpinned."""
        number = int(entry)
        if number == self._entry or number == 2**64 - 1:
            return
        if self._control is not None:
            self._control.activate(number)
            if self._entry is not None:
                self._control.deactivate(self._entry)
        self._entry = number

    def GetEntryNumber(self) -> int:
        """The entry set, or ``kInvalidNTupleIndex`` before one is."""
        return 2**64 - 1 if self._entry is None else self._entry

    def Reset(self) -> None:
        """Release the entry number, and with it the cluster it pinned."""
        if self._entry is None:
            return
        if self._control is not None:
            self._control.deactivate(self._entry)
        self._entry = None


def _field_of(ntuple: Any, name: str) -> Any:
    """A field of an RNTuple by name - a record's member by its dotted path - or ``KeyError``."""
    return ntuple[name]


def _held_as(reader: Any, name: str, kind: Any) -> Any:
    """The type a view hands its values out as: the one it was made with, else the file's.

    ``GetView<T>(name)`` names the type, and a view of ``GetView`` of a collection's
    items names theirs; a view made only by name reads the type the file keeps, so that
    a record is still an object of its class rather than the members' values alone.
    """
    if kind is not None:
        try:
            return field_type(kind)
        except UnsupportedFeatureError:
            return None
    try:
        return field_type(reader._ntuple[name].cxx_type)
    except (AttributeError, KeyError, UnsupportedFeatureError):
        return None


#: The letter ROOT names a number type by in a column cast's refusal, by NumPy type.
TYPE_LETTERS = {
    "bool": "O", "int8": "B", "uint8": "b", "int16": "S", "uint16": "s",
    "int32": "i", "uint32": "I", "int64": "L", "uint64": "l", "float32": "f",
    "float64": "d",
}  # fmt: skip

#: ``ROOT::Experimental::RNTupleView<void>``, spelled the ways a program may name it.
VOID_TYPES = frozenset({"void", "None", "NoneType", ""})

#: The column a view reads has not been asked for yet; what it answers stands in its place.
_UNREAD = object()


class RFieldValue:
    """``ROOT::RFieldBase::RValue``: the value a void view has read, and its type."""

    def __init__(self, view: RNTupleView) -> None:
        self._view = view

    @typed
    def GetRef(self, kind: Any, *rest: Any) -> Any:
        """``GetRef<T>()``: the value, read as that type."""
        return self._view._value


class _ViewField:
    """``ROOT::RFieldBase``, as far as a view of one shows it: its name and its type."""

    def __init__(self, name: str, type_name: str) -> None:
        self._name, self._type = name, type_name

    def GetFieldName(self) -> str:
        return self._name

    def GetQualifiedFieldName(self) -> str:
        return self._name

    def GetTypeName(self) -> str:
        return self._type

    def __repr__(self) -> str:
        return f"<RField {self._name}: {self._type}>"


class _FieldRange:
    """The numbers of a view's elements, in the words the view takes them in.

    ROOT hands a range of local indices back, which a program walks to read a
    field cluster by cluster; here the numbers are the ones the view takes.
    """

    def __init__(self, numbers: list[Any]) -> None:
        self._numbers = numbers

    def size(self) -> int:
        return len(self._numbers)

    def __len__(self) -> int:
        return len(self._numbers)

    def __iter__(self) -> Any:
        return iter(self._numbers)


class RNTupleView:
    """``RNTupleView<T>``: a field's values by number - T's, or a vector's items'.

    A view made with a type hands each value out as that type, converting what the
    file keeps where ROOT allows it - a ``double`` view of a ``float`` field, a
    ``char`` of an ``int16`` - and refusing a value the target cannot hold. A view
    made as ``void`` reads into memory the program lends it, and ``GetValue`` then
    shows what it last read.
    """

    def __init__(
        self,
        reader: RNTupleReader,
        name: str,
        kind: Any = None,
        local: bool = False,
        bound: Any = None,
        type_name: str | None = None,
        target: FieldType | None = None,
    ) -> None:
        self._reader, self._name = reader, name
        #: A view is what makes a field's columns active, so the metrics count its pages.
        reader._metrics.attach(name)
        self._void = type_name is not None or _is_void(kind)
        self._disk = _disk_type(reader, name, None)
        if (
            target is not None
            and self._disk is not None
            and bool(target.record) != bool(self._disk.record)
        ):
            raise RException(
                f"Field {name} has type {self._disk.cxx}, incompatible with {target.cxx}."
            )
        self._kind = (
            target if target is not None else (None if self._void else _held_as(reader, name, kind))
        )
        #: The name a view is asked for by, which a cast may differ from the file's.
        self._cast_name = type_name
        #: Whether the numbers handed in are local to a cluster, as a collection's are.
        self._local = local
        self._bound = bound
        #: The value the view holds once ``EmplaceNew`` has given it one of its own.
        self._owned: Any = None
        #: What was read last, which ``GetValue`` hands back.
        self._value: Any = None
        #: The NumPy scalar type of a number this view hands out as it is, or ``None``.
        self._plain = _plain_type(self._kind)
        #: The column's own ``item``, once a read of this view is one call into it;
        #: ``None`` where a read needs the whole of :meth:`__call__`'s work, and
        #: ``_UNREAD`` until the column has been asked for once.
        self._number: Any = _UNREAD

    def __repr__(self) -> str:
        return f"<RNTupleView of {self._name!r}>"

    def _destruct(self) -> None:
        """A view destroyed at its scope's end: its field's column is let go, as the scope
        of a macro is how it tells the reader it is no longer interested in the field -
        ntpl005's own words - so the pages the pool says it holds are the fields' that
        are still read."""
        self._reader._metrics.detach(self._name)

    def value_at(self, entry: Any) -> Any:
        """``entry``'s value, for a bulk read: what this view hands out at that number."""
        return self(entry)

    def __class_getitem__(cls, kind: Any) -> Any:
        """``RNTupleView<T>(view)``: a view of the same values - the view itself."""
        return _same_view

    def __call__(self, index: Any) -> Any:
        number = self._number
        if number is _UNREAD:
            number = self._number = self._number_reader()
        if number is not None and type(index) is int and self._bound is None \
                and self._owned is None and not self._reader._metrics.metrics._enabled:  # fmt: skip
            return self._number_at(number, index)
        entry = self._global(index)
        self._reader._metrics.reach(self._name, entry)
        raw = self._raw(entry)
        return self._deliver(raw, self._converted(raw))

    def _deliver(self, raw: Any, found: Any) -> Any:
        """Store a converted value into bound or owned memory and return the view's result."""
        if self._bound is not None:
            self._store(self._bound, found)
            self._reader._evolve(self._name, self._kind, raw, self._bound)
            self._value = found if not hasattr(self._bound, "assign") else self._bound
            if self._kind is not None and self._kind.record and hasattr(self._bound, "__dict__"):
                return self._bound
        elif self._owned is not None:
            self._store(self._owned, found)
            self._reader._evolve(self._name, self._kind, raw, self._owned)
            self._value = found
        else:
            self._value = found
        return None if self._void else found

    def _number_reader(self) -> Any:
        """The column's own ``item``, when a read of this view is one call into it.

        A view of a plain number used to hand out ``column[entry].item()``: a NumPy
        scalar made and a method called on it, where ``column.item(entry)`` is one
        call. A bulk read walks ten million entries through a view, so that call is
        the difference between a test fitting its cap and one that does not. Only a
        column that keeps exactly the type this view hands out is read that way, which
        is the one case a read hands the value out unchanged (see :meth:`_converted`);
        a value ROOT converts - a ``double`` view of a ``float`` field - keeps the
        whole of :meth:`__call__`, and so does a read the metrics count or one into
        memory the program lent, which ``__call__`` checks before it comes here.
        """
        column = self._reader.column(self._name)
        dtype = getattr(column, "dtype", None)
        item = getattr(column, "item", None)
        if dtype is None or item is None:
            return None
        if self._void:
            return item
        if dtype.type is not self._plain:
            return None
        return item

    def _number_at(self, item: Any, index: int) -> Any:
        """``index``'s value, read from the column by the column's own ``item``."""
        if index < 0:
            self._out_of_bounds(index)
        try:
            found = item(index)
        except IndexError:
            self._out_of_bounds(index)
        self._value = found
        return None if self._void else found

    def _out_of_bounds(self, entry: int) -> NoReturn:
        """The refusal :meth:`_raw` makes, which a column read by ``item`` makes here."""
        column = self._reader.column(self._name)
        raise RException(
            f"index {entry} is out of bounds for field '{self._name}', which has "
            f"{len(column)} entries"
        )

    def _raw(self, entry: int) -> Any:
        column = self._reader.column(self._name)
        if not 0 <= entry < len(column):
            self._out_of_bounds(entry)
        return column[entry]

    def _converted(self, found: Any) -> Any:
        """The file's value as this view's type, refusing what the type cannot hold.

        A view of a nullable field hands out the ``std::optional`` C++ holds its memory
        in - the value it kept, or an empty one - which is what a program asks
        ``has_value()`` and ``value()`` of. Every other type is the value itself.
        """
        value = self._converted_value(found)
        kind = self._kind
        if kind is None or not kind.nullable:
            return value
        return std.optional() if value is None else std.optional(value)

    def _converted_value(self, found: Any) -> Any:
        """The file's value as the view's type, before a nullable one is wrapped again."""
        kind = self._kind
        if kind is None:
            return _plain(found)
        if type(found) is self._plain:  # a number the file keeps as the view's type
            return found.item()
        if self._disk is not None and kind.cxx == self._disk.cxx:
            value = kind.value(found)
            self._reader._evolve(self._name, kind, found, value)
            return _plain(value)
        return _cast(kind, found, self._disk)

    def _store(self, target: Any, value: Any) -> None:
        """The value in the memory a program bound, or in the view's own."""
        if hasattr(target, "assign"):
            target.assign(value)
        elif hasattr(target, "value"):
            target.value = value
        elif hasattr(target, "__dict__") and hasattr(value, "__dict__"):
            target.__dict__.update(value.__dict__)
        else:
            raise RException(f"cannot read '{self._name}' into {target!r}")

    def _global(self, index: Any) -> int:
        """The element's number from the start of the column, local index or not."""
        from .views import RNTupleLocalIndex, _cluster_of

        if not isinstance(index, RNTupleLocalIndex):
            return int(index)
        ntuple = self._reader._ntuple
        _, first_entry, _ = _cluster_of(index.GetClusterId(), ntuple)
        if not self._local:
            return first_entry + index.GetIndexInCluster()
        head = self._name.rpartition(".")[0]
        from .views import RNTupleCollectionView

        items = {number: (start, count) for number, _, _, start, count
                 in RNTupleCollectionView(self._reader, head)._items()}  # fmt: skip
        start, count = items[_cluster_of(index.GetClusterId(), ntuple)[0]]
        local = index.GetIndexInCluster()
        if not 0 <= local < count:
            raise RException(
                f"index {local} is out of bounds for cluster {index.GetClusterId()}, which "
                f"holds {count} items"
            )
        return start + local

    # -- what a void view offers -------------------------------------------------------

    def GetValue(self) -> RFieldValue:
        """``GetValue()``: the value read last, which ``GetRef<T>`` hands out as a type."""
        return RFieldValue(self)

    def GetField(self) -> _ViewField:
        """``GetField()``: the field this view reads, under the name it was asked for."""
        disk = self._reader._ntuple[self._name].cxx_type
        return _ViewField(self._name, self._cast_name or str(disk))

    def Bind(self, pointer: Any) -> None:
        """``Bind(ptr)``: read into the program's memory from now on."""
        self._bound, self._owned = pointer, None

    def BindRawPtr(self, pointer: Any) -> None:
        """``BindRawPtr(&value)``: the same, for a pointer the program owns."""
        self._bound, self._owned = pointer, None

    def EmplaceNew(self) -> None:
        """``EmplaceNew()``: a value of the view's own, which the next read fills."""
        self._owned, self._bound = RFieldPtr(self._kind) if self._kind is not None else None, None

    def CreateBulk(self) -> Any:
        """``CreateBulk()``: this view's values read a range at a time."""
        from .views import RNTupleBulkRead

        return RNTupleBulkRead(self)

    def GetFieldRange(self) -> _FieldRange:
        """``GetFieldRange()``: every element's number - the entries, or a collection's items.

        A field with no column of its own or under it - a class with no members, or one
        whose members the file keeps nowhere - has no element to number, which is the
        emptiness ROOT refuses to iterate.
        """
        if _is_empty(self._reader._ntuple, self._name):
            raise RException(
                f"field iteration over empty fields is unsupported: {self._name.rpartition('.')[2]}"
            )
        if "._0" not in self._name:
            count = self._reader.GetNEntries()
            if not count:
                raise RException(
                    "field iteration over empty fields is unsupported: this RNTuple has no "
                    f"entries, so field '{self._name}' has no element to name"
                )
            return _FieldRange(list(range(count)))
        return _FieldRange(self._item_numbers())

    def _item_numbers(self) -> list[Any]:
        """Every item of a collection, by the number this view takes - a local index where
        the view counts within clusters, and the item's own number from the column's start
        otherwise."""
        from .views import RNTupleCollectionView, RNTupleLocalIndex

        head = self._name.rpartition(".")[0]
        numbers: list[Any] = []
        for number, _, _, start, count in RNTupleCollectionView(self._reader, head)._items():
            numbers.extend(
                RNTupleLocalIndex(number, at) if self._local else start + at for at in range(count)
            )
        if not numbers:
            raise RException(
                f"field iteration over empty fields is unsupported: field '{self._name}' has "
                "no element to name"
            )
        return numbers


def _is_empty(ntuple: Any, name: str) -> bool:
    """Whether a field, and everything under it, keeps no column at all.

    ROOT's view refuses to number the elements of such a field, because there is no
    column to number them from: a class of no members is written as a field and
    nothing more, and its values are the nothing it holds.
    """
    try:
        field = ntuple[name].node.field
    except (KeyError, AttributeError):
        return False
    schema = getattr(getattr(ntuple, "_store", None), "schema", None)
    if schema is None:
        return not field.columns and not field.children
    pending = [field.id]
    while pending:
        at = schema.fields[pending.pop()]
        if at.columns:
            return False
        pending.extend(at.children)
    return True


def _is_collection(ntuple: Any, name: str) -> bool:
    """Whether a field of an RNTuple holds items that are fields of their own."""
    try:
        kind = field_type(ntuple[name].cxx_type)
    except (KeyError, UnsupportedFeatureError, AttributeError):
        return False
    return bool(kind.vector or kind.item is not None)


def _named_type(given: Any) -> FieldType:
    """The field type a program named: its spelling, or the ``std::type_info`` of one."""
    spelled = given if isinstance(given, str) else getattr(given, "_spelled", str(given))
    try:
        return field_type(spelled)
    except UnsupportedFeatureError:
        raise RException(
            f"cannot read a field as {spelled}: it is not a field type an RNTuple holds"
        ) from None


def _is_void(kind: Any) -> bool:
    """Whether a view was asked for as ``void``: no type of its own to hand values out as."""
    if kind is None:
        return False
    return isinstance(kind, str) and kind in VOID_TYPES


def _is_plain_scalar(kind: FieldType) -> bool:
    """Whether ``kind`` is a single scalar rather than a vector, collection, record or product."""
    return not (kind.vector or kind.item is not None or kind.members is not None or kind.product)


def _same_type(held: Any, kind: FieldType | None, disk: FieldType | None) -> Any:
    """The conversion of a value the file keeps as the model holds it, or ``None``.

    A number of the field's own type has nothing to be converted from: what ``_cast`` does to
    one is ``dtype.type(value).item()``, its range check passing by construction and a real
    number's class being the class it already has. Any other kind keeps the whole of
    :meth:`_cast`, which refuses what ROOT refuses.
    """
    if not isinstance(held, RFieldPtr) or kind is None or disk is None:
        return None
    mine = held.kind
    if (mine.cxx != disk.cxx or kind.dtype is None or kind.dtype != mine.dtype
            or disk.dtype is None or not _is_plain_scalar(kind)):  # fmt: skip
        return None
    dtype = kind.dtype

    def same(value: Any) -> Any:
        return dtype.type(value).item()

    return same


def _disk_type(reader: RNTupleReader, name: str, kind: Any) -> FieldType | None:
    """The type the file keeps a field as, which a cast view converts from."""
    try:
        return field_type(reader._ntuple[name].cxx_type)
    except (AttributeError, KeyError, UnsupportedFeatureError):
        return None


def _plain(found: Any) -> Any:
    """A value as C++ hands it out: a NumPy number as the Python one it holds."""
    return found.item() if isinstance(found, np.generic) else found


def _cast(kind: FieldType, found: Any, disk: FieldType | None) -> Any:
    """A value of one type read as another, as ROOT converts it - or a refusal.

    ROOT converts within a family: an integer to any integer, with the value's range
    checked, and a ``float`` to a ``double`` - and a collection item by item. A
    number read as a different family's is refused, since the file holds no value of
    the asked-for shape.
    """
    if disk is not None and kind.cxx == disk.cxx:
        #: The file keeps the field as the model holds it, so there is nothing to convert:
        #: the value is only built into the model's own type - the same shortcut a view's
        #: read makes, and the one an optional, a record or a vector of them needs, none of
        #: which has a number of its own to be cast by.
        return _plain(kind.value(found))
    if _collection_like(kind) or (disk is not None and _collection_like(disk)):
        return _cast_collection(kind, found, disk)
    if kind.dtype is None or (disk is not None and disk.dtype is None):
        return _cast_non_numeric(kind, found, disk)
    return _cast_numeric(kind, found, disk)


def _cast_non_numeric(kind: FieldType, found: Any, disk: FieldType | None) -> Any:
    """Return an uncast non-numeric value when disk type is unknown, else refuse a mismatch."""
    if disk is None:
        return _plain(found)
    raise RException(
        f"unexpected on-disk type {disk.cxx} for a view of <{kind.cxx}>: the file's field is "
        "not of the shape asked for"
    )


def _cast_numeric(kind: FieldType, found: Any, disk: FieldType | None) -> Any:
    """Convert a scalar numeric value between ROOT's integer and floating-point families."""
    assert kind.dtype is not None
    value = int(found) if isinstance(found, (int, np.integer)) else float(found)
    real = disk is not None and disk.dtype is not None and disk.dtype.kind == "f"
    if kind.dtype.kind in "iu":
        _check_integer_cast(kind, value, disk, real)
    elif kind.dtype.kind == "f" and real:
        _require_same_class(kind, disk, value)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        return kind.dtype.type(value).item()


def _check_integer_cast(
    kind: FieldType, value: int | float, disk: FieldType | None, real: bool
) -> None:
    """Refuse a real-to-integer read or an integer value outside the target width."""
    assert kind.dtype is not None
    if real and disk is not None:
        raise RException(
            f"unexpected on-disk type {disk.cxx} for a view of <{kind.cxx}>: a real number is "
            "not read as an integer"
        )
    info = np.iinfo(kind.dtype)
    if not info.min <= value <= info.max:
        letter = TYPE_LETTERS.get(kind.dtype.name, "?")
        raise RException(f"value out of range: {value} for type {letter}")


def _require_same_class(kind: FieldType, disk: FieldType | None, value: float) -> None:
    """Refuse a real number whose floating-point class the field's type would change.

    A ``double`` narrowed to a ``float`` overflows to an infinity, or underflows to zero,
    where C++ gives the same - so the reading is refused rather than handing back a number
    the file does not hold: ROOT's ``RError`` for a narrowing cast is a class mismatch.
    """
    assert disk is not None and disk.dtype is not None
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        narrowed = float(np.asarray(value, kind.dtype))
    if _class_name(narrowed) != _class_name(value):
        raise RException(
            f"floating point class mismatch: {value!r} of a {disk.cxx} is "
            f"{_class_name(value)}, and a {kind.cxx} holding it would be "
            f"{_class_name(narrowed)}"
        )


def _class_name(value: float) -> str:
    """The class of a real number, as C++'s ``std::fpclassify`` names it."""
    if np.isnan(value):
        return "not a number"
    if np.isinf(value):
        return "an infinity"
    return "finite"


def _collection_like(kind: FieldType) -> bool:
    """Whether a type holds items a column is read for: a vector, a set or a map."""
    return bool(kind.vector or (kind.item is not None and not kind.nullable))


def _items_of(kind: FieldType) -> FieldType:
    """The type of a collection's items: the field under it, or a vector's number type."""
    if kind.item is not None:
        return kind.item
    assert kind.dtype is not None
    return FieldType(CXX[kind.dtype.name], kind.dtype, False)


def _cast_collection(kind: FieldType, found: Any, disk: FieldType | None) -> Any:
    """A collection read as a collection of another container or item type, item by item."""
    if disk is None or not _collection_like(kind) or not _collection_like(disk):
        raise RException(
            f"unexpected on-disk type {disk.cxx if disk is not None else '?'} for a view of "
            f"<{kind.cxx}>: a collection and a single value do not cast"
        )
    mine, theirs = _items_of(kind), _items_of(disk)
    items = [_cast(mine, value, theirs) for value in found]
    held = kind.holder()
    if hasattr(held, "assign"):
        held.assign(items)
        return held
    return items


def _same_view(view: RNTupleView) -> RNTupleView:
    return view


def _plain_type(kind: FieldType | None) -> Any:
    """The NumPy type of a plain number field's values - what :meth:`FieldType.value` would
    hand back unchanged, but for ``item()`` - or ``None`` for every other kind."""
    if kind is None or kind.dtype is None or kind.vector or kind.bits:
        return None
    return None if kind.record or kind.collection or kind.atomic else kind.dtype.type
