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

from collections.abc import Iterator
from typing import Any

import numpy as np

from ...cppstd.cells import AttrRef, Cell, ItemRef
from ...cppstd.streams import cout, ostream
from ...errors import UnsupportedFeatureError
from ..core.objects import typed
from .context import Guarded
from .details import print_details
from .fields import FieldType, RFieldPtr, data_key, field_type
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
    field_of,
)
from .printing import info_text, json_text
from .views import kInvalidDescriptorId

__all__ = ["RNTupleReader", "RNTupleView", "ENTupleInfo", "RNTupleDescriptor", "RActiveEntryToken",
           "RClusterDescriptor", "RColumnRange", "RPageRange", "RPageInfo",
           "RClusterPool", "ROnDiskPage"]


class ENTupleInfo:
    """``ENTupleInfo``: what ``PrintInfo`` prints."""

    kSummary = 0
    kStorageDetails = 1
    kMetrics = 2


def _opened(args: tuple[Any, ...]) -> tuple[RNTupleModel | None, Any, Any]:
    """The model, the RNTuple's name and where it is, from ``Open``'s arguments."""
    model = args[0] if args and isinstance(args[0], RNTupleModel) else None
    rest = args[1:] if model is not None else args
    if rest and hasattr(rest[0], "num_entries"):  # file->Get<ROOT::RNTuple>(name)
        return model, rest[0], None
    if len(rest) < 2:
        raise TypeError("RNTupleReader::Open takes a model or not, then the RNTuple's name and "
                        "the file it is in - or an RNTuple a file gave")  # fmt: skip
    return model, rest[0], rest[1]


def _ntuple(name: Any, place: Any) -> tuple[Any, Any]:
    """The RNTuple, and the file opened to read it if this opened one."""
    if place is None:
        return name, None
    _location(name, place)
    name = str(name).lstrip("/")
    reading = getattr(place, "_reading", None)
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


class RColumnDescriptor:
    """``ROOT::RColumnDescriptor``: physical and logical identifiers for one RNTuple column."""

    def __init__(self, column: Any) -> None:
        self._col = column

    def GetLogicalId(self) -> int:
        return int(self._col.id)

    def GetPhysicalId(self) -> int:
        return int(self._col.id)


class RFieldDescriptor:
    """``ROOT::RFieldDescriptor``: metadata of one field inside an :class:`RNTupleDescriptor`."""

    def __init__(self, field: Any) -> None:
        self._field = field

    def GetFieldName(self) -> str:
        return str(self._field.name)

    def GetTypeName(self) -> str:
        return str(self._field.type)

    def GetFieldDescription(self) -> str:
        return str(self._field.description)

    def GetLogicalId(self) -> int:
        return int(self._field.id)


class RNTupleDescriptor:
    """``RNTupleDescriptor``: the RNTuple's name, description and size, as its header says."""

    def __init__(self, ntuple: Any, reader: Any = None) -> None:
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
        """Choose whether a reconstructed schema allocates its own default entry."""

        bare = False

        def SetCreateBare(self, bare: bool) -> None:
            self.bare = bool(bare)

    def CreateModel(self, options: RCreateModelOptions | None = None) -> RNTupleModel:
        model = _model_of(self._ntuple, bare=options is not None and options.bare)
        model.Freeze()
        return model

    def GetNClusters(self) -> int:
        return int(self._ntuple.num_clusters)

    def GetAttrSetIterable(self) -> list[Any]:
        """The attribute sets the RNTuple's footer links, as ``RNTupleAttrSetDescriptor``\\ s."""
        from .attributes import RNTupleAttrSetDescriptor

        linked = self._ntuple._store.schema.attributes
        return [RNTupleAttrSetDescriptor(each) for each in linked]

    def GetNAttributeSets(self) -> int:
        return len(self._ntuple._store.schema.attributes)

    def GetNFields(self) -> int:
        """Every field, the hidden top one ROOT counts included."""
        return len(self._ntuple._store.schema.fields) + 1

    def FindFieldId(self, name: Any, parent: int = kInvalidDescriptorId) -> int:
        """Look up a dotted path relative to its record, or to the top-level fields."""
        for key in str(name).split("."):
            parent = self._child_id(key, int(parent))
            if parent == kInvalidDescriptorId:
                break
        return parent

    def _child_id(self, name: str, parent: int) -> int:
        for field in self._ntuple._store.schema.fields:
            owner = kInvalidDescriptorId if field.top else field.parent
            if owner == parent and field.name == name:
                return int(field.id)
        return kInvalidDescriptorId

    def GetFieldDescriptor(self, index: int) -> RFieldDescriptor:
        fields = self._ntuple._store.schema.fields
        if not 0 <= int(index) < len(fields):
            raise IndexError(f"There is no field with logical id {index}.")
        return RFieldDescriptor(fields[int(index)])

    def GetTopLevelFields(self) -> Any:
        """A C++ range over the fields, in schema order."""
        from ..stl import std

        return std.vector["ROOT::RFieldDescriptor"]([
            RFieldDescriptor(field)
            for field in self._ntuple._store.schema.fields
            if getattr(field, "top", True)
        ])

    def GetClusterDescriptor(self, index: int) -> RClusterDescriptor:
        """The ``index``-th cluster, in the order the groups list them."""
        cluster = self._cluster(int(index))
        return RClusterDescriptor(cluster, _columns(self._ntuple._store.schema), int(index))

    def GetClusterIterable(self) -> list[RClusterDescriptor]:
        """Every cluster descriptor of this RNTuple in storage order."""
        cols = _columns(self._ntuple._store.schema)
        store = self._ntuple._store
        found: list[RClusterDescriptor] = []
        for group in range(len(store.groups)):
            for cluster in store.clusters(group):
                found.append(RClusterDescriptor(cluster, cols, len(found)))
        return found

    def GetColumnIterable(self) -> list[RColumnDescriptor]:
        """Every physical column descriptor of this RNTuple in schema order."""
        return [RColumnDescriptor(col) for col in self._ntuple._store.schema.columns]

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


class RClusterDescriptor:
    """``RNTupleDescriptor::RClusterDescriptor``: one cluster's pages, column by column."""

    def __init__(self, cluster: Any, columns: list[str], cluster_id: int = 0) -> None:
        self._cluster = cluster
        self._columns = columns
        self._id = int(cluster_id)

    def GetId(self) -> int:
        return self._id

    def GetFirstEntryIndex(self) -> int:
        return int(self._cluster.first_entry)

    def GetNEntries(self) -> int:
        return int(self._cluster.entries)

    def GetColumnRange(self, column: int | str) -> RColumnRange:
        index = self._column_id(column)
        if not 0 <= index < len(self._cluster.columns):
            raise IndexError(f"No physical column {index} is present in this cluster.")
        return RColumnRange(index, self._cluster.columns[index])

    def GetPageRange(self, column: int | str) -> RPageRange:
        """The pages of one column in this cluster, by the column's name as well as its number."""
        return RPageRange(self._cluster, self._column_id(column))

    def _column_id(self, column: Any) -> int:
        if isinstance(column, str):
            if column not in self._columns:
                raise KeyError(f"this RNTuple has no column called {column!r}")
            return self._columns.index(column)
        return int(column)


class RColumnRange:
    """A physical column's element interval and compression in one cluster."""

    def __init__(self, column: int, pages: Any) -> None:
        self._column = column
        self._pages = pages

    def GetPhysicalColumnId(self) -> int:
        return self._column

    def GetFirstElementIndex(self) -> int:
        return int(self._pages.first)

    def GetNElements(self) -> int:
        return int(self._pages.total)

    def GetCompressionSettings(self) -> _OptionalInt | None:
        return None if self.IsSuppressed() else _OptionalInt(int(self._pages.compression))

    def IsSuppressed(self) -> bool:
        return bool(self._pages.suppressed)


class RPageRange:
    """``RPageRange``: the pages a column has in one cluster, and where each starts."""

    def __init__(self, cluster: Any, column: int) -> None:
        self._column = column
        self._pages = cluster.columns[column] if 0 <= column < len(cluster.columns) else None

    def GetPhysicalColumnId(self) -> int:
        return self._column

    def GetNPages(self) -> int:
        return 0 if self._pages is None else len(self._pages.counts)

    def GetPageInfos(self) -> Any:
        """The pages as ROOT's ``std::vector<RPageInfo>``, which the macro indexes with ``at``."""
        from ..stl import std

        pages = self._pages
        found = [] if pages is None or pages.suppressed else [
            RPageInfo(pages, index) for index in range(len(pages.counts))
        ]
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

    def GetLocator(self) -> tuple[int, int]:
        """Where the page lies: its byte offset in the file and its size."""
        return int(self._pages.offsets[self._index]), self.GetSize()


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
            continue  # a nested collection or a variant: read through views of its parts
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


def _model_of(ntuple: Any, *, bare: bool = False) -> RNTupleModel:
    """A model of every field this layer can hold an entry's value of.

    A class type is held as an object of the class a macro or a script declared, as
    ROOT's own model of the file holds it - ``ntpl017_shared_reader`` loads its
    ``Point2D`` entry by entry. A class nothing here declares with those members has
    no object to load into, and is left to the views of its members.
    """
    model = RNTupleModel(bare=bare)
    for name, kind in _readable(ntuple).items():
        if _undeclared(kind) or (kind.item is not None and _undeclared(kind.item)):
            continue
        field = field_of(name, kind)
        field._column_reps = _representations(ntuple, name)
        model.AddField(field)
    return model


def _representations(ntuple: Any, name: str) -> list[list[int]]:
    """Column codes on disk are distinct from the public C++ enumeration."""
    from ...rntuple.columns import ENCODINGS

    if not hasattr(ntuple, "_store"):
        return []
    columns = ntuple._store.schema.columns
    return [
        [getattr(ENTupleColumnType, "k" + ENCODINGS[columns[index].type].name,
                 ENTupleColumnType.kUnknown) for index in rep]
        for rep in ntuple[name].node.reps
    ]


def _undeclared(kind: FieldType) -> bool:
    """Whether a record's class is one nothing here declared, so that no object holds it."""
    return kind.record and isinstance(kind.holder(), dict)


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


def _load(held: Any, value: Any, kind: FieldType | None = None) -> None:
    """Put one entry's value in its holder: a number or string, a vector's items, or - for a
    record, whose field type ``kind`` names its members - each member's value."""
    if kind is not None and kind.atomic:
        held.store(value)
    elif kind is not None and kind.product:
        from .model import _put_product

        _put_product(held, kind.value(value))
    elif isinstance(held, RFieldPtr):
        held.value = held.kind.value(value)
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


class RNTupleReader(Guarded):
    """``ROOT::RNTupleReader``: an RNTuple's entries, loaded one at a time into a model's entry.

    A reader is a context manager too, as ROOT's Python layer makes it: the
    end of the ``with`` block lets the file go and refuses the reader from
    then on (see :mod:`.context`).
    """

    CONTEXT_NAME = "RNTupleReader"

    def __init__(self, ntuple: Any, model: RNTupleModel | None, file: Any = None) -> None:
        self._ntuple, self._file = ntuple, file
        self._model = _model_of(ntuple) if model is None else model._handed_over()
        self._model.Freeze()
        self._columns: dict[str, Any] = {}
        self._metrics = ReaderMetrics(ntuple._store)

    @staticmethod
    def Open(*args: Any) -> RNTupleReader:
        """``Open([model,] name, path)``, or ``Open([model,] ntuple)`` of one a file gave."""
        model, name, place = _opened(args)
        ntuple, file = _ntuple(name, place)
        return RNTupleReader(ntuple, model, file)

    def __repr__(self) -> str:
        return f"<RNTupleReader of {self._ntuple.name!r}, {len(self._ntuple)} entries>"

    def __iter__(self) -> Iterator[int]:
        return iter(range(len(self._ntuple)))

    def GetEntryRange(self) -> range:
        return range(len(self._ntuple))

    def GetNEntries(self) -> int:
        return len(self._ntuple)

    def GetModel(self) -> RNTupleModel:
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
        """A field's values, every entry's, read the first time they are asked for."""
        if name not in self._columns:
            self._columns[name] = self._items(name)
        return self._columns[name]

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

    def EnableMetrics(self) -> None:
        """``EnableMetrics()``: the reader counts what it reads from now on."""
        self._metrics.metrics.Enable()

    def GetMetrics(self) -> RNTupleMetrics:
        """``GetMetrics()``: the reader's counters, ``RNTupleReader.RPageSourceFile.*``."""
        return self._metrics.metrics

    def CreateActiveEntryToken(self) -> RActiveEntryToken:
        """``CreateActiveEntryToken()``: a token saying which entry a thread is about to use."""
        return RActiveEntryToken()

    def LoadEntry(self, entry: Any, into: Any = None) -> None:
        """``LoadEntry(i)``: entry ``i``'s values put in the default entry, or in ``into``."""
        target = self._model.GetDefaultEntry() if into is None else into
        self._model._check_entry(target)
        for name, held in target.values().items():
            value = self.column(name)[int(entry)]
            kind = target.kind(name)
            _load(held, value, kind)
            self._evolve(name, kind, value, held)
            for callback in self._model.GetField(name)._callbacks:
                callback(held)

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
    def GetView(
        self, kind: Any, name: Any, target: Any = None, type_name: Any = None
    ) -> RNTupleView:
        """A bound view loads the same target object on each call."""
        if type_name is not None:
            actual = self.GetModel().GetDefaultEntry().GetTypeName(name)
            if field_type(type_name).cxx != actual:
                raise RException(f"Field {name} has type {actual}, incompatible with {type_name}.")
            kind = type_name
        return RNTupleView(self, str(name), kind, target)

    def GetCollectionView(self, name: Any) -> Any:
        """``GetCollectionView(name)``: a vector field's sizes, and views of its items."""
        from .views import RNTupleCollectionView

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
        stream.write(json_text(values, stream))


class RPageSourceFile:
    """Access a file's descriptor and restrict reads to an entry range."""

    def __init__(self, name: str, path: str, options: Any = None) -> None:
        self._name, self._path = name, path
        self._reader: RNTupleReader | None = None
        self._range = range(0)

    def Attach(self) -> None:
        if self._reader is None:
            self._reader = RNTupleReader.Open(self._name, self._path)
            self._range = self._reader.GetEntryRange()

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

    def GetEntryRange(self) -> range:
        return self._range

    def GetSharedDescriptorGuard(self) -> RNTupleDescriptor:
        return self._attached().GetDescriptor()

    def Close(self) -> None:
        if self._reader is not None:
            self._reader._close()
            self._reader = None

    _destruct = Close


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

    ROOT pins that entry's cluster in its cache, so that two threads reading different
    entries do not evict each other's pages; the reading here holds a field's whole
    column once read, so there is nothing to pin, and the token keeps only the number.
    """

    def __init__(self) -> None:
        self._entry: int | None = None

    def SetEntryNumber(self, entry: Any) -> None:
        self._entry = int(entry)

    def GetEntryNumber(self) -> int:
        """The entry set, or ``kInvalidNTupleIndex`` before one is."""
        return 2**64 - 1 if self._entry is None else self._entry

    def Reset(self) -> None:
        self._entry = None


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


class RNTupleView:
    """``RNTupleView<T>``: a field's values by entry number, or a vector's items by theirs."""

    def __init__(
        self, reader: RNTupleReader, name: str, kind: Any = None, target: Any = None
    ) -> None:
        self._reader, self._name = reader, name
        self._target = target
        self._kind = _held_as(reader, name, kind)
        #: The NumPy scalar type of a number this view hands out as it is, or ``None``.
        self._plain = _plain_type(self._kind)

    def __class_getitem__(cls, kind: Any) -> Any:
        """``RNTupleView<T>(view)``: a view of the same values - the view itself."""
        return _same_view

    def __call__(self, index: Any) -> Any:
        found = self._reader.column(self._name)[int(index)]
        if self._target is not None:
            _load(self._target, found, self._kind)
            self._reader._evolve(self._name, self._kind, found, self._target)
            return self._target
        if type(found) is self._plain:  # a number the file keeps as the view's type
            return found.item()
        if self._kind is not None:
            raw = found
            found = self._kind.value(raw)
            self._reader._evolve(self._name, self._kind, raw, found)
        return found.item() if isinstance(found, np.generic) else found

    def GetFieldRange(self) -> range:
        """Every value's number: the entries, or a vector's items, all of them."""
        return range(len(self._reader.column(self._name)))


def _same_view(view: RNTupleView) -> RNTupleView:
    return view


def _plain_type(kind: FieldType | None) -> Any:
    """The NumPy type of a plain number field's values - what :meth:`FieldType.value` would
    hand back unchanged, but for ``item()`` - or ``None`` for every other kind."""
    if kind is None or kind.dtype is None or kind.vector or kind.bits:
        return None
    return None if kind.record or kind.collection or kind.atomic else kind.dtype.type
