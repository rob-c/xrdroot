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

from ...errors import UnsupportedFeatureError
from ..core.objects import typed
from .context import Guarded
from .fields import RFieldPtr, _default_object, field_type
from .model import REntry, RField, RNTupleModel
from .printing import info_text, json_text

__all__ = ["RNTupleReader", "RNTupleView", "ENTupleInfo", "RNTupleDescriptor",
           "RClusterDescriptor", "RPageRange", "RPageInfo"]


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
    reading = getattr(place, "_reading", None)
    if reading is not None:  # an open TFile
        return reading[str(name)], None
    from ...file import open_root

    opened = open_root(str(place))
    return opened[str(name)], opened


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

    def GetAttrSetIterable(self) -> None:
        """``GetAttrSetIterable`` is refused: RNTuple attribute sets are not supported."""
        raise UnsupportedFeatureError(
            "RNTuple attribute sets are not supported: an attribute set is a metadata "
            "ntuple ROOT 6.40 links to the main one by entry ranges in its header; read the "
            "metadata from its own RNTuple in the same file and join the ranges by hand, "
            "instead")  # fmt: skip

    def GetNEntries(self) -> int:
        return len(self._ntuple)

    def GetNClusters(self) -> int:
        return int(self._ntuple.num_clusters)

    def GetNFields(self) -> int:
        """Every field, the hidden top one ROOT counts included."""
        return len(self._ntuple._store.schema.fields) + 1

    def GetClusterDescriptor(self, index: int) -> RClusterDescriptor:
        """The ``index``-th cluster, in the order the groups list them."""
        cluster = self._cluster(int(index))
        return RClusterDescriptor(cluster, _columns(self._ntuple._store.schema))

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

    def __init__(self, cluster: Any, columns: list[str]) -> None:
        self._cluster = cluster
        self._columns = columns

    def GetFirstEntryIndex(self) -> int:
        return int(self._cluster.first_entry)

    def GetNEntries(self) -> int:
        return int(self._cluster.entries)

    def GetPageRange(self, column: int) -> RPageRange:
        """The pages of one column in this cluster, by the column's name as well as its number."""
        return RPageRange(self._cluster, self._column_id(column))

    def _column_id(self, column: Any) -> int:
        if isinstance(column, str):
            if column not in self._columns:
                raise KeyError(f"this RNTuple has no column called {column!r}")
            return self._columns.index(column)
        return int(column)


class RPageRange:
    """``RPageRange``: the pages a column has in one cluster, and where each starts."""

    def __init__(self, cluster: Any, column: int) -> None:
        self._pages = cluster.columns[column] if column < len(cluster.columns) else None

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


def _model_of(ntuple: Any) -> RNTupleModel:
    """A model of every field this layer can hold an entry's value of.

    A class type's value is the object of the class the interpreter declared -
    an entry's holder for it, whose members a ``LoadEntry`` fills - where one
    is; a class nothing declared here is read through views of its parts.
    """
    model = RNTupleModel()
    for name, cxx in ntuple.cxx_types().items():
        try:
            kind = field_type(cxx)
        except UnsupportedFeatureError:
            continue  # a record or a nested collection: read through views of its parts
        if kind.record and _default_object(cxx) is None:
            continue  # a class no dictionary here declares: its members are what a view reads
        model.AddField(RField(name, kind))
    return model


def _load(held: Any, value: Any, kind: Any = None) -> None:
    """Put one entry's value in its holder: a number or string, or a vector's items.

    A record's holder is an object of its class where one is declared, so entry
    data is stored into it member by member - as reading into the entry's own slot
    is in C++.
    """
    if isinstance(held, RFieldPtr):
        held.value = held.kind.value(value)
    elif kind is not None and kind.record:
        assert kind.members is not None
        for name, member in kind.members:
            setattr(held, name, member.value(value[name]))
    else:
        held.assign(value)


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

    def OpenAttributeSet(self, name: Any) -> None:
        """``OpenAttributeSet`` is refused: RNTuple attribute sets are not supported.

        An attribute set is a metadata ntuple ROOT 6.40 links to the main one by
        entry ranges in its header. Read the metadata from its own RNTuple in the
        same file and join the ranges by hand instead.
        """
        raise UnsupportedFeatureError(
            "RNTuple attribute sets are not supported: an attribute set is a metadata "
            "ntuple ROOT 6.40 links to the main one by entry ranges in its header; read the "
            "metadata from its own RNTuple in the same file and join the ranges by hand, "
            "instead")  # fmt: skip

    def get(self) -> RNTupleReader:
        return self

    def __del__(self) -> None:
        """The file this reader opened is closed with it, as ROOT's reader closes its own."""
        self._close()

    def _close(self) -> None:
        if getattr(self, "_file", None) is not None:
            self._file.close()

    def column(self, name: str) -> Any:
        """A field's values, every entry's, read the first time they are asked for."""
        if name not in self._columns:
            head, _, rest = name.rpartition(".")
            if rest == "_0" and head:  # a vector's items, numbered on their own
                self._columns[name] = self.column(head).flat
            else:
                self._columns[name] = self._ntuple[name].array()
        return self._columns[name]

    def LoadEntry(self, entry: Any, into: Any = None) -> None:
        """``LoadEntry(i)``: entry ``i``'s values put in the default entry, or in ``into``."""
        target = self._model.GetDefaultEntry() if into is None else into
        for name, held in target.values().items():
            _load(held, self.column(name)[int(entry)], target.field(name).kind())

    @typed
    def GetView(self, kind: Any, name: Any) -> RNTupleView:
        """``GetView<T>(name)``: one field's values by number, ``view(i)``."""
        return RNTupleView(self, str(name), kind)

    def GetCollectionView(self, name: Any) -> Any:
        """``GetCollectionView(name)``: a vector field's sizes, and views of its items."""
        from .views import RNTupleCollectionView

        return RNTupleCollectionView(self, str(name))

    def PrintInfo(self, what: Any = ENTupleInfo.kSummary) -> None:
        """``PrintInfo``: the summary box of the RNTuple's fields, as ROOT draws it."""
        if int(what) != ENTupleInfo.kSummary:
            raise UnsupportedFeatureError(
                "RNTupleReader::PrintInfo of the storage details or the metrics is not supported: "
                "they are the sizes ROOT's own writer gave the pages and the timings of its reads, "
                "which a reading here neither knows nor makes; the summary, kSummary, is printed.")
        print(info_text(self._ntuple), end="")

    def Show(self, entry: Any) -> None:
        """``Show(i)``: entry ``i`` in JSON, as ROOT writes it - every field of the RNTuple
        this layer can hold, whichever the reader's model reads."""
        names = _model_of(self._ntuple).GetFieldNames()
        values = {name: self.column(name)[int(entry)] for name in names}
        print(json_text(values), end="")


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

    def __init__(self, reader: RNTupleReader, name: str, kind: Any = None) -> None:
        self._reader, self._name = reader, name
        self._kind = _held_as(reader, name, kind)

    def __class_getitem__(cls, kind: Any) -> Any:
        """``RNTupleView<T>(view)``: a view of the same values - the view itself."""
        return _same_view

    def __call__(self, index: Any) -> Any:
        found = self._reader.column(self._name)[int(index)]
        if self._kind is not None:
            found = self._kind.value(found)
        return found.item() if isinstance(found, np.generic) else found

    def GetFieldRange(self) -> range:
        """Every value's number: the entries, or a vector's items, all of them."""
        return range(len(self._reader.column(self._name)))


def _same_view(view: RNTupleView) -> RNTupleView:
    return view
