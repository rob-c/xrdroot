"""Writing an RNTuple from a model: ``RNTupleWriter``, its options, and filling from threads.

A writer takes a model, makes the RNTuple in a file - a new one,
``Recreate``, or an open ``TFile``, ``Append`` - and each ``Fill`` copies
the entry's values, the default entry's unless another is given, into a
batch that goes to :class:`xrdroot.rntuple.WritableRNTuple` a cluster's
worth at a time. When the writer is let go - ``reset()``, the end of the
function that made it, or the end of the program - what is left is
written, and a file the writer opened is closed, as ROOT's destructor does.

``RNTupleParallelWriter`` hands each thread a fill context of its own,
whose entries gather apart and join the RNTuple a cluster at a time,
under the writer's lock; a context that stages its clusters joins them
only when told to commit, which is how a program decides their order.
"""

from __future__ import annotations

import atexit
import struct
import threading
import weakref
from collections.abc import Mapping
from typing import Any, cast

import numpy as np

from ...compression import compress, spelled
from ...cppstd.cells import AttrRef, Cell, ItemRef
from ...errors import UnsupportedFeatureError
from ..stl import _Container, _Map, string
from .context import Guarded
from .fields import FieldType, RFieldPtr, part
from .metrics import RNTupleMetrics, WriterMetrics
from .model import (
    REntry,
    RException,
    RFieldBase,
    RNTupleModel,
    _location,
    _RValueError,
    _valid_name,
)
from .zip import RNTupleDecompressor

__all__ = ["RNTupleWriteOptions", "RNTupleWriter", "RNTupleParallelWriter", "RNTupleFillContext",
           "RNTupleFillStatus", "RNTupleFileWriter", "RNTupleWriteOptionsManip", "RMiniFileReader",
           "RRawFile", "RNTupleAnchor", "DEFAULT_MAX_KEY_SIZE"]

#: How many entries a writer gathers before it hands them to the file.
BATCH = 8192

#: ``RNTupleWriteOptions::kDefaultMaxKeySize``: the largest blob ROOT puts in one key, 1 GiB.
DEFAULT_MAX_KEY_SIZE = 1 << 30

#: ``RNTupleFileWriter::kBlobKeyLen``: the key in front of an opaque blob, always a wide one.
BLOB_KEY_LEN = 42

#: The four numbers of the format version ROOT 6.40 writes into a file's anchor.
MINIFILE_VERSION = (1, 0, 2, 0)

#: A ``RTFString`` costs a length byte, and a length of 255 has a long form this never needs.
LONG_STRING = 255

#: ``ROOT::RNTuple``'s class version, which the anchor's streamed record begins with.
ANCHOR_CLASS_VERSION = 2

#: The anchor's fields as it records them: four versions of two bytes, seven sizes of eight.
ANCHOR_FIELDS = struct.Struct(">4H7Q")


class RNTupleWriteOptions:
    """``RNTupleWriteOptions``: compression, and how large clusters and pages grow."""

    #: ``kDefaultMaxKeySize``: 1 GiB, the largest blob a writer puts in one key.
    kDefaultMaxKeySize = DEFAULT_MAX_KEY_SIZE

    class EImplicitMT:
        """Implicit multi-threading setting for buffered RNTuple writing."""

        kOff = 0
        kDefault = 1
        kOn = 2

    def __init__(self) -> None:
        self._compression = 505
        self._cluster = 128 << 20
        self._max_cluster = 10 * self._cluster
        self._page = 1 << 20
        self._initial_page = 256
        self._page_buffer_budget = 0
        self._buffered_write = True
        self._imt = self.EImplicitMT.kDefault
        self._checksums = True
        self._merge_pages = True
        self._direct_io = False
        self._max_key_size = DEFAULT_MAX_KEY_SIZE

    def SetCompression(self, setting: Any, level: Any = None) -> None:
        self._compression = int(setting) if level is None else 100 * int(setting) + int(level)

    def GetCompression(self) -> int:
        return self._compression

    def GetMaxKeySize(self) -> int:
        """``GetMaxKeySize``: the largest blob this writer puts in one key.

        ROOT keeps the setter private, so that no program makes a file ROOT's readers
        cannot open; a test that has to split a blob sets it through
        :class:`RNTupleWriteOptionsManip`, as ROOT's own tests do.
        """
        return self._max_key_size

    def SetMaxKeySize(self, size: Any) -> None:
        """``SetMaxKeySize``: the largest blob a key may hold, in bytes."""
        self._max_key_size = int(size)

    def Clone(self) -> RNTupleWriteOptions:
        """``Clone()``: a copy of these options, which a program is given as its own."""
        return self._copied()

    def SetApproxZippedClusterSize(self, size: Any) -> None:
        self._tunables(int(size), self._max_cluster, self._initial_page, self._page)
        self._cluster = int(size)

    def GetApproxZippedClusterSize(self) -> int:
        return self._cluster

    def SetMaxUnzippedClusterSize(self, size: Any) -> None:
        self._tunables(self._cluster, int(size), self._initial_page, self._page)
        self._max_cluster = int(size)

    def GetMaxUnzippedClusterSize(self) -> int:
        return self._max_cluster

    def SetMaxUnzippedPageSize(self, size: Any) -> None:
        self._tunables(self._cluster, self._max_cluster, self._initial_page, int(size))
        self._page = int(size)

    def GetMaxUnzippedPageSize(self) -> int:
        return self._page

    def SetInitialUnzippedPageSize(self, size: Any) -> None:
        self._tunables(self._cluster, self._max_cluster, int(size), self._page)
        self._initial_page = int(size)

    def GetInitialUnzippedPageSize(self) -> int:
        return self._initial_page

    @staticmethod
    def _tunables(zipped: int, unzipped: int, initial: int, largest: int) -> None:
        """``EnsureValidTunables``: the sizes four settings must keep among themselves.

        ROOT refuses a cluster or a page of no size at all, and any order of them that would
        have a cluster smaller than a page or a page smaller than the one it grows from -
        which is what a program gets from setting one of the four in the wrong order.
        """
        if zipped == 0:
            raise RException("invalid target cluster size: 0")
        if initial == 0:
            raise RException("invalid initial page size: 0")
        if largest == 0:
            raise RException("invalid maximum page size: 0")
        if zipped > unzipped:
            raise RException(
                "compressed target cluster size must not be larger than maximum "
                "uncompressed cluster size"
            )
        if initial > largest:
            raise RException("initial page size must not be larger than maximum page size")
        if largest > unzipped:
            raise RException(
                "maximum page size must not be larger than maximum uncompressed cluster size"
            )

    def SetPageBufferBudget(self, size: Any) -> None:
        self._page_buffer_budget = int(size)

    def GetPageBufferBudget(self) -> int:
        return self._page_buffer_budget

    def SetUseBufferedWrite(self, used: Any) -> None:
        """``SetUseBufferedWrite``: toggle buffered cluster writing."""
        self._buffered_write = bool(used)

    def GetUseBufferedWrite(self) -> bool:
        return self._buffered_write

    def SetUseImplicitMT(self, mode: Any) -> None:
        self._imt = int(mode)

    def GetUseImplicitMT(self) -> int:
        return self._imt

    def SetUseDirectIO(self, direct: Any) -> None:
        """``SetUseDirectIO``: read and write the pages without the operating system's cache.

        Python's own file objects have no such switch, so the setting is kept and
        reported back - a writer that asked for it writes the same bytes either way,
        which is what the macro reading the file back sees.
        """
        self._direct_io = bool(direct)

    def GetUseDirectIO(self) -> bool:
        return self._direct_io

    def SetEnablePageChecksums(self, enabled: Any) -> None:
        """The writer can only compare identical pages when it has checksums."""
        self._checksums = bool(enabled)
        if not self._checksums:
            self._merge_pages = False

    def GetEnablePageChecksums(self) -> bool:
        return self._checksums

    def SetEnableSamePageMerging(self, enabled: Any) -> None:
        if enabled and not self._checksums:
            raise RException("Enabling same-page merging requires page checksums.")
        self._merge_pages = bool(enabled)

    def GetEnableSamePageMerging(self) -> bool:
        return self._merge_pages

    def _copied(self) -> RNTupleWriteOptions:
        """A copy of these options, as C++ copies them when a writer or a sink is made.

        ROOT's page sink holds its options by value, so a program that changes the options
        it made a sink with - as ``ntuple_merger``'s ``ChangeCompression`` does, four sinks
        from one object - leaves the sink writing what it was made with.
        """
        copy = RNTupleWriteOptions()
        copy.__dict__.update(self.__dict__)
        return copy

    def file_options(self) -> dict[str, Any]:
        """What :func:`xrdroot.create` makes the file with: nothing compressed for a setting of
        0, else the setting's algorithm at its level - ROOT's default, 505, is zstd at level 5,
        whose pages are ROOT's own byte for byte. zstd needs Python 3.14 or the zstandard
        extra; without it the pages are zlib's, and the values read back are the same."""
        algorithm, level = spelled(self._compression)
        if algorithm == "zstd" and not _packs_zstd():
            algorithm = "zlib"
        return {"compression": algorithm, "level": level}


def _packs_zstd() -> bool:
    """Whether this installation can write zstd: Python 3.14's own, or the zstandard extra."""
    try:
        compress(b"", "zstd")
    except UnsupportedFeatureError:
        return False
    return True


def _array_snapshot(held: Any, kind: FieldType) -> list[Any]:
    """Copy a fixed-size ``std::array<T, N>`` holder into plain element snapshots."""
    assert kind.item is not None
    return [
        _record(each, kind.item) if kind.item.record else _item(each)
        for each in cast(Any, held)
    ]


def _pointed_value(held: RFieldPtr) -> Any:
    return _record(held.value, held.kind) if held.kind.product else held.value


def _snapshot(held: Any, kind: FieldType | None = None) -> Any:
    """A holder's value as it is now, copied so that refilling the holder leaves it be."""
    if kind is not None:
        return _special_snapshot(held, kind)
    return _holder_snapshot(held, kind)


def _special_snapshot(held: Any, kind: FieldType) -> Any:
    """Snapshot an atomic, variant/optional or bitset holder, else unwrap the holder."""
    if kind.atomic:
        return held.load()
    if kind.choices or kind.nullable:
        return _selected_value(held, kind)
    if kind.bits:
        # A bitset is copied as the bits it holds now, so that flipping the bitset a macro
        # holds afterwards - `p->flip()` between two fills - does not change the entry the
        # batch already gathered: the batch outlives the fill, and a number per entry is
        # what the bitset's column is written from.
        return _bits_held(held.value if isinstance(held, RFieldPtr) else held)
    return _holder_snapshot(held, kind)


def _holder_snapshot(held: Any, kind: FieldType | None) -> Any:
    """Unwrap pointer or cell holders before snapshotting an aggregate or scalar value."""
    if isinstance(held, RFieldPtr):
        return _pointed_value(held)
    if isinstance(held, (Cell, AttrRef, ItemRef)):
        return _snapshot(held.value, kind)
    return _aggregate(held, kind)


def _bits_held(value: Any) -> Any:
    """The bits a bitset holds, as the number they make - what a batch keeps in place of the
    bitset itself, which a macro may go on flipping; a bitset already copied is given back."""
    return int(value.to_ulong()) if hasattr(value, "to_ulong") else value


def _aggregate(held: Any, kind: FieldType | None) -> Any:
    if kind is not None and kind.streamed:
        from .streaming import encode

        return encode(held)
    if isinstance(held, Mapping) or (kind is not None and kind.members is not None):
        return _record(held, kind)
    if kind is not None and kind.array_size:
        return _array_snapshot(held, kind)
    return _sequence_snapshot(held, kind)


def _sequence_snapshot(held: Any, kind: FieldType | None) -> Any:
    if isinstance(held, list) and kind is not None and kind.item is not None:
        return [_snapshot(item, kind.item) for item in held]
    if isinstance(held, _Container):
        return _items(held, kind)
    return np.array(held)


def _selected_value(held: Any, kind: FieldType) -> Any:
    """A variant's or an optional's value as the field's writer takes it: a tagged
    alternative - ``(index, value)``, or ``None`` for a variant nothing holds - or an
    optional's value with ``None`` for an empty one."""
    value = held.value if isinstance(held, RFieldPtr) else held
    if kind.item is not None:
        return None if value is None else _member(value, kind.item)
    if value is None or value.valueless_by_exception():
        return None
    index = int(value.index())
    if not 0 <= index < len(kind.choices):
        raise ValueError(f"Invalid alternative {index!r} for {kind.cxx}.")
    return index, _member(value.held, kind.choices[index])


def _items(held: Any, kind: FieldType | None) -> list[Any]:
    """A container's items as the collection field's writer takes them: a map's each a key
    with its value, a vector of a class's each the members of its object."""
    item = None if kind is None else kind.item
    if item is not None and (item.choices or item.nullable):
        return [_selected_value(each, item) for each in cast(Any, held)]
    if item is not None and item.members is not None:
        # A record's item is written from the members under their names, whether the
        # collection is a vector of a class, a set of one, or a map - whose item is the
        # ``std::pair`` record of the key and the value.
        return [_record(each, item) for each in cast(Any, held)]
    return _map_or_plain_items(held, item)


def _map_or_plain_items(held: Any, item: FieldType | None) -> list[Any]:
    """Snapshot a map's key-value pairs or a container's scalar or untyped elements."""
    if isinstance(held, _Map):
        return [(_item(pair.first), _item(pair.second)) for pair in cast(Any, held)]
    if item is not None:
        return [_member(each, item) for each in cast(Any, held)]
    return [_item(each) for each in cast(Any, held)]


def _record(held: Any, kind: FieldType | None) -> dict[str, Any]:
    """A record's members as they are now: from a mapping of member to holder, or from the
    object of its class, whose members ``kind`` names."""
    if isinstance(held, Mapping):
        return {name: _snapshot(value) for name, value in held.items()}
    assert kind is not None and kind.members is not None
    if kind.product:
        return {name: _member(item, member)
                for (name, member), item in zip(kind.members, held, strict=True)}
    return {name: _member(part(held, name), member) for name, member in kind.members}


def _member(value: Any, kind: FieldType) -> Any:
    """One member of an object a record is held as, as its own field's writer takes it.

    A member that is a class, a vector, a set or a map is copied as a holder of that
    kind is; a number or a string is the member's value as the field keeps it - a
    ``float`` member written as a float, whatever the macro assigned - and a bitset
    is the bitset itself, as a bitset field's holder gives it.
    """
    if kind.choices or kind.nullable:
        return _selected_value(value, kind)
    if kind.record or kind.vector or kind.collection or kind.array:
        return _snapshot(value, kind)
    return _bits_held(value) if kind.bits else kind.value(value)


def _item(value: Any) -> Any:
    """One item of a set or a map as the collection field's writer takes it.

    A ``std::string`` is its text, which is what a string field is written from,
    and a vector of them is the items it holds - the containers nest as they do
    in the field itself.
    """
    if isinstance(value, string):
        return str(value)
    if isinstance(value, _Container):
        return [_item(each) for each in cast(Any, value)]
    return value


def _bytes(value: Any, kind: FieldType) -> int:
    """What one value adds to its field's columns, unzipped - ROOT's measure of a fill, and
    of when a cluster is full: a number its width, a string or a vector its index and its
    items, a record its members, a set's or a map's index and its items."""
    if kind.streamed:
        return 8 + len(value)
    if kind.choices or kind.nullable:
        return _selected_bytes(value, kind)
    width = kind.width
    if width is not None:
        return width
    if kind.members is not None:
        return sum(_bytes(value[name], member) for name, member in kind.members)
    if kind.item is not None:
        return 8 + _items_bytes(value, kind.item)
    if kind.vector:
        assert kind.dtype is not None
        return 8 + len(value) * int(kind.dtype.itemsize)
    return 8 + len(str(value).encode())


def _selected_bytes(value: Any, kind: FieldType) -> int:
    if kind.item is not None:
        return 8 if value is None else 8 + _bytes(value, kind.item)
    return 12 if value is None else 12 + _bytes(value[1], kind.choices[value[0]])


def _items_bytes(items: Any, kind: FieldType) -> int:
    """What a collection's items add: each the item's width when it has one, else measured -
    a map's item a key and a value, as its ``std::pair`` record holds them."""
    width = kind.width
    if width is not None:
        return width * len(items)
    if kind.members is not None and kind.cxx.startswith("std::pair<"):
        items = [pair if isinstance(pair, Mapping) else dict(zip(("_0", "_1"), pair, strict=True))
                 for pair in items]
    return sum(_bytes(each, kind) for each in items)


class RNTupleFillStatus:
    """``ROOT::RNTupleFillStatus``: what ``FillNoFlush`` says of the cluster being filled.

    A framework fills without the writer flushing on its own and asks this whether
    the cluster has grown to the size the writer was told to make them - and then
    flushes it, when and where it likes.
    """

    def __init__(self) -> None:
        self._entries, self._unzipped, self._last, self._flush = 0, 0, 0, False

    def GetNEntries(self) -> int:
        """The entries filled since the last cluster was flushed."""
        return self._entries

    def GetUnzippedClusterSize(self) -> int:
        """The bytes those entries take, before compression."""
        return self._unzipped

    def GetLastEntrySize(self) -> int:
        """The bytes the last entry filled took, before compression."""
        return self._last

    def ShouldFlushCluster(self) -> bool:
        """Whether the cluster is as large as the writer was told to make them."""
        return self._flush


def _column_sizes(kind: FieldType) -> list[int]:
    """The element width of each column a field is stored in, as ROOT connects them.

    A page sink is asked for a page a column wide enough for at least one of its elements,
    and the pages it has out at once are what the write buffer's budget pays for - so a
    field's columns are what a program's cluster and page sizes are checked against.
    """
    if kind.members is not None:
        return [size for _, member in kind.members for size in _column_sizes(member)]
    if kind.choices:
        return [4, *(size for choice in kind.choices for size in _column_sizes(choice))]
    if kind.item is not None:
        return [1, *_column_sizes(kind.item)] if kind.nullable else [8, *_column_sizes(kind.item)]
    return [int(kind.width)] if kind.width is not None else [8]


def _check_page_sizes(options: RNTupleWriteOptions, fields: Mapping[str, Any]) -> None:
    """The page sizes a writer is given, before a file is made with them.

    ROOT asks this of every column it connects: a page wide enough for an element, and the
    pages the columns hold at once paid for out of the write buffer's budget - which is a
    refusal rather than a writer that gathers less than it was told to.
    """
    initial = max(options.GetInitialUnzippedPageSize(), 1)
    budget = options.GetPageBufferBudget()
    taken = 0
    for made in fields.values():
        for size in _column_sizes(made.kind()):
            if initial // size < 1:
                raise RException("initial page size is too small for at least one element")
            taken += (initial // size) * size
    if budget and taken > budget:
        raise RException("page buffer memory budget too small")


def _plain_number(kind: FieldType) -> bool:
    """Is every value of ``kind`` one number, which its own column holds as it is?"""
    if kind.members is not None or kind.item is not None or kind.vector:
        return False
    if kind.array_size or kind.bits or kind.choices or kind.nullable:
        return False
    return kind.dtype is not None


class _Batch:
    """Entries gathered, a list of values per field, until they go to the file."""

    def __init__(self, names: list[str], kinds: dict[str, FieldType]) -> None:
        self._names, self._kinds = names, kinds
        #: The plain numbers, by name, with the width their value takes: a fill of those - the
        #: commonest fill there is - copies the number its holder holds and adds its width,
        #: where a record, a collection, a bitset or a string is copied and measured field by
        #: field.  A number is what ``_field_width`` measures as its dtype's width.
        self._numbers = {
            name: kind.width for name, kind in kinds.items()
            if kind.width is not None and _plain_number(kind)
        }  # fmt: skip
        self.columns: dict[str, list[Any]] = {name: [] for name in names}
        #: The columns a batch fills, by field, each with the number it adds: what a fill
        #: walks instead of asking three dictionaries for the same three answers a field.
        self._plan: list[tuple[list[Any], str, FieldType, int | None]] = []
        self.size = 0
        self._start()

    def _start(self) -> None:
        """The columns a batch that was just handed on gathers into, and the plan for them."""
        self.columns = {name: [] for name in self._names}
        self._plan = [
            (self.columns[name], name, self._kinds[name], self._numbers.get(name))
            for name in self._names
        ]
        self.size = 0

    def add(self, entry: REntry) -> int:
        """One entry's values; the bytes they take, as ``Fill`` reports them."""
        values = entry.values()
        taken = 0
        for column, name, kind, width in self._plan:
            held = values[name]
            if width is not None and isinstance(held, RFieldPtr):
                #: The pointed-at value itself: a fill reads it once a field, and the
                #: property that answers it is a call the fill loop does not need.
                column.append(held._value)
                taken += width
                continue
            value = _snapshot(held, kind)
            column.append(value)
            taken += _bytes(value, kind)
        self.size += 1
        return taken

    def take(self) -> tuple[dict[str, list[Any]], int]:
        """The entries gathered, and how many; the batch is empty again."""
        taken = self.columns, self.size
        self._start()
        return taken


#: The name a writer gives itself in a refusal - ``RNTupleWriter``, or the parallel one.
_WRITER_NAME = "RNTupleWriter"


#: The name a writer gives itself in a refusal - ``RNTupleWriter``, or the parallel one.
_WRITER_NAME = "RNTupleWriter"


class _Sink:
    """The RNTuple being written, the lock fills share, and the file opened for it, if one was."""

    def __init__(
        self, model: RNTupleModel, name: Any, place: Any, options: Any,
        writer: str = _WRITER_NAME,
    ) -> None:
        options = options if isinstance(options, RNTupleWriteOptions) else RNTupleWriteOptions()
        _location(name, place)
        _valid_name(str(name), "RNTuple")
        if model._registered:
            raise RException(
                f"cannot create an {writer} from a model with registered subfields"
            )
        #: What the writer was told about itself: the metric set, and the settings a
        #: fill context's counters and a parallel writer's refusals are worked out from.
        self.options = options
        model.Freeze()
        fields = model.fields()
        _check_no_emulated_fields(fields)
        _check_page_sizes(options, fields)
        directory, self.file, self.owner = _directory(place, options)
        #: How many bytes, unzipped, make a cluster full enough for a fill to say flush it.
        self.cluster_bytes = max(options.GetApproxZippedClusterSize(), 1)
        self.ntuple, self.names = self._create_ntuple(directory, str(name), model, fields, options)
        self._register_schema(model)
        self.lock = threading.Lock()
        from .streaming import descriptions

        self.infos = descriptions((key, field.kind()) for key, field in fields.items())
        #: What this RNTuple's writer counts, joined to nothing until asked to count - the
        #: buffering sink's own set among it, which says whether the pages are compressed
        #: by several threads at once.
        self.writer_metrics = WriterMetrics()
        self.writer_metrics.metrics.ObserveMetrics(self._zipping_metrics())
        self._closed = False
        #: What a file that is sent on somewhere does once a dataset in it is whole.
        self.committed: Any = (
            getattr(place, "DatasetCommitted", None)
            if hasattr(type(place), "DatasetCommitted")
            else None
        )

    def _create_ntuple(
        self,
        directory: Any,
        name: str,
        model: RNTupleModel,
        fields: Mapping[str, Any],
        options: RNTupleWriteOptions,
    ) -> tuple[Any, list[str]]:
        """Initialise the underlying RNTuple with its field specs and column representations."""
        specs = {field: made.kind().spec for field, made in fields.items()}
        #: The fields told to be stored in more than one column representation, as the engine
        #: names the columns - ``{"px": ["Real32", "Real16"]}`` - which the file records one
        #: column a representation for, and writes the live one of in each cluster.
        representatives = {
            key: _representation_columns(key, made.kind()) for key, made in fields.items()
            if made.kind().column_reps
        }
        sizes = {
            "cluster_size": self.cluster_bytes,
            "page_size": max(options.GetMaxUnzippedPageSize(), 1),
        }
        ntuple = directory.rntuple(
            name, specs, description=model.GetDescription(), allow_empty=True,
            page_checksums=options.GetEnablePageChecksums(),
            merge_pages=options.GetEnableSamePageMerging(),
            representatives=representatives or None, **sizes,
        )
        return ntuple, list(specs)

    def _register_schema(self, model: RNTupleModel) -> None:
        """Record field aliases, descriptions and projected fields on the new RNTuple."""
        #: The type alias a macro wrote and the description the model gave each field: ROOT
        #: keeps both with the field, and the file records them, so that a reader is told
        #: ``SG::sgkey_t`` where the field is a ``std::uint32_t``. One call, since a model
        #: of a hundred thousand fields would otherwise be walked a hundred thousand times.
        self.ntuple.declare_metadata(
            {
                key: (field.GetTypeAlias(), field.GetDescription())
                for key, field in model.fields().items()
            }
        )
        #: The fields that are another field's values; the file records which one each reads.
        for projected, projection in model.projected().items():
            self.ntuple.project(
                projected, projection.field.GetTypeName(), projection.source_of_top()
            )

    def _zipping_metrics(self) -> RNTupleMetrics:
        """The buffering sink's own counters, which the writer observes under its name.

        ROOT's buffering sink counts one thing a writer's metrics stack does not otherwise
        hold - whether the pages of a cluster are compressed by several threads at once -
        and names it ``RNTupleWriter.RPageSinkBuf.ParallelZip``.
        """
        from .metrics import RNTuplePerfCounter

        zipped = RNTuplePerfCounter(
            "ParallelZip", "", "perform cluster compression in parallel", self._zips_in_parallel
        )  # fmt: skip
        return RNTupleMetrics("RPageSinkBuf", [zipped], [])

    def _zips_in_parallel(self) -> int:
        """``1`` when this file's pages are compressed by several threads at once.

        Only an implicit multi-threading pool zips them so, and a writer has one when its
        options ask for it or when the process enabled implicit multi-threading for all.
        """
        if self.options.GetUseImplicitMT() == RNTupleWriteOptions.EImplicitMT.kOn:
            return 1
        from ...rdf import frame

        return 1 if frame.IsImplicitMTEnabled() else 0

    @property
    def closed(self) -> bool:
        """Whether the RNTuple can take any more entries: the writer let it go, or the file
        it is in was closed by whoever opened it."""
        return self._closed or bool(self.ntuple.closed)

    def add_field(self, name: str, kind: FieldType) -> None:
        """A field added to the model after the RNTuple was made: ROOT's late extension.

        The file's schema grows, and the field joins every entry filled from now on -
        nothing of it is written for the entries before it, which read as its zeros.
        """
        with self.lock:
            self.ntuple.add_fields({name: kind.spec})
            self.names.append(name)

    def add_projection(self, name: str, field: Any, source: Any) -> None:
        """A projected field added during an update: it reads another field's columns."""
        with self.lock:
            self.ntuple.project(name, field.GetTypeName(), source)

    def extend(self, columns: dict[str, Any], count: int,
               primaries: dict[str, int] | None = None) -> None:
        """``count`` entries at once: a column of values per field, after those before them.

        ROOT has no such call - a write is one entry at a time - and this is what a fused
        fill loop hands its arrays to (see :meth:`_Filling._fill_bulk`): the values join the
        RNTuple as the entries they are, and the clusters break where they fill up.
        """
        if not count:
            return
        with self.lock:
            self.ntuple.extend(columns, primaries)

    def commit(self, taken: tuple[dict[str, list[Any]], int], cluster: bool = False,
               group: bool = False, columns: bool = False,
               primaries: dict[str, int] | None = None) -> None:
        """Entries joining the RNTuple, whole, after those any other thread is adding - and,
        with ``cluster``, the cluster they are in ended there, as ``CommitCluster`` ends one -
        and with ``group``, the cluster group it is in ended with it. ``columns`` seals
        every column's page where the entries so far end, keeping the cluster open."""
        values, count = taken
        with self.lock:
            if count:
                self.ntuple.extend(values or [{}] * count, primaries)
            if columns:
                self.ntuple.commit_columns()
            if cluster:
                self.ntuple.commit_cluster(group)
                self.writer_metrics.committed(len(self.ntuple._schema.columns))

    def close(self) -> None:
        if self.infos:
            from .streaming import metadata

            self.ntuple.extra_type_info.append((0, 0, "", metadata(self.infos)))
        self._closed = True
        if self.file is not None:
            self.file.close()
            self.file = None
        if self.committed is not None:
            self.committed()
        elif self.owner is not None and not self.owner.closed:
            # ``RNTupleFileWriter::Commit`` ends with ``TFile::Write``: the RNTuple is in a
            # file someone else opened and will close, and that file is written as far as it
            # goes there and then - which is what a program reading the file back in the same
            # run sees, before the ``TFile`` it wrote into is closed.
            self.owner.checkpoint()


def _check_no_emulated_fields(fields: Mapping[str, Any]) -> None:
    """ROOT's refusal of a model holding a class no dictionary declares.

    Such a field was rebuilt from a file's own description of it, and nothing here holds a
    value of the class it stands in for, so a model of one writes no page at all
    (``RNTupleWriter::Create``).
    """
    for field in fields.values():
        if field.GetTraits() & RFieldBase.kTraitEmulatedField:
            raise RException(
                "creating a RNTupleWriter from a model containing emulated fields is "
                "currently unsupported: "
                f"the field {field.GetFieldName()!r} is a type no dictionary declares, "
                "which a reader rebuilt from the file. Read the file with a class the "
                "program declares, or write the field from one"
            )


def _directory(place: Any, options: RNTupleWriteOptions) -> tuple[Any, Any, Any]:
    """Where the RNTuple goes, the file to close after it if the writer made one, and the
    file it is part of when someone else opened that one."""
    if isinstance(place, str) or hasattr(place, "__fspath__"):
        from ...writer import create

        made = create(str(place), **options.file_options())
        return made, made, None
    writable = getattr(place, "_writable", None)
    found = writable() if callable(writable) else place
    if found is None or not hasattr(found, "rntuple"):
        raise _RValueError(
            f"{place!r} is not writable. The file is not open for writing. "
            "Open it with RECREATE, CREATE or UPDATE."
        )
    return found, None, found._file


#: The writers not yet let go, which the end of the program finishes as ROOT's would be.
_WRITING: weakref.WeakSet[Any] = weakref.WeakSet()


@atexit.register
def _finish_all() -> None:
    for writer in list(_WRITING):
        writer._let_go()


def _representation_columns(name: str, kind: FieldType) -> list[list[str]]:
    """The engine's name for every column of every representation a field was told to be
    stored in.

    ``{kReal32}, {kReal16}`` on a ``float`` is one column per representation, and the
    engine's encodings carry ROOT's enumerator names without the ``k`` - so a representation
    is their names. A field whose representation is more than one column - a
    ``std::string``'s index and characters - keeps the groups as the program gave them: a
    representation is all of the field's own columns, and each is written once per
    representation, the other representations being suppressed in a cluster.
    """
    from .importer import COLUMN_TYPE_NAMES

    groups = []
    for group in kind.column_reps:
        names = []
        for given in group:
            code = int(given)
            if code not in COLUMN_TYPE_NAMES:
                raise UnsupportedFeatureError(
                    f"the field {name!r} is told to be stored as column type {code}, which "
                    f"is not one of ROOT's encodings; its representations are "
                    f"{kind.column_reps!r}, and each is one of kBit, kReal32 and the rest"
                )
            names.append(COLUMN_TYPE_NAMES[code])
        groups.append(names)
    return groups


def _given_model(model: Any) -> RNTupleModel:
    """The model a writer is handed: one itself, or - as ROOT's Python layer also takes -
    a list of ``std::pair`` of a field's type and its name, ``{make_pair("int", "f")}``."""
    if not isinstance(model, list):
        kept: RNTupleModel = model
        return kept
    made = RNTupleModel.CreateBare()
    for pair in model:
        kind, name = pair
        made.MakeField[str(kind)](str(name))
    return made


class _Filling:
    """What a writer and a fill context share: a model, and a batch of entries to hand on."""

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        self._model, self._sink = model, sink
        fields = model.fields()
        self._batch = _Batch(sink.names, {name: fields[name].kind() for name in sink.names})
        #: The entries filled since a cluster was last flushed, and the bytes they take.
        self._since, self._unzipped = 0, 0
        #: How many entries this writer has filled, and how many of them a cluster took:
        #: ``GetNEntries`` and ``GetLastFlushed``, which a parallel fill context reports.
        self._filled, self._last_flushed = 0, 0
        #: What the last committed cluster group held: ``GetLastCommitted``, and how many
        #: groups there have been; zero until a writer commits the dataset.
        self._last_committed, self._last_group = 0, 0
        #: Whether the dataset was committed, after which it takes no more entries.
        self._committed = False
        self._metrics: Any = None

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CreateEntry(self) -> REntry:
        self._check_not_committed("CreateEntry")
        return self._model.CreateEntry()

    def _rebuild_batch(self) -> None:
        """The batch remade for the fields the model has now, an update having added some.

        The entries gathered so far are handed on before the update begins, since a batch
        is one width: a ``_Batch`` takes a value per field of the model it was made from.
        """
        fields = self._model.fields()
        self._batch = _Batch(self._sink.names, {name: fields[name].kind()
                                              for name in self._sink.names})  # fmt: skip

    def CreateRawPtrWriteEntry(self) -> REntry:
        return self._model.CreateRawPtrWriteEntry()

    def Fill(self, entry: REntry | None = None) -> int:
        """``Fill``: the entry's values - the default entry's when none is given - added."""
        if self._committed:
            self._check_not_committed("Fill")
        model = self._model
        if model._updating:
            raise RException(
                "invalid attempt to fill an RNTuple whose model is being extended: the "
                "fields added by CommitUpdate() are not in the entry a fill reads, so the "
                "update is committed before the next fill"
            )
        if entry is None:
            # The model's own default entry is a fill's commonest, and the one a written
            # model of a million fills reads: it is the model's by construction, so the
            # check that refuses another model's entry has nothing to answer, and no field
            # of it can be unbound - a bind refuses a null pointer.
            entry = model._entry
            if entry is not None:
                return self._add(entry, trusted=True)
            entry = model.GetDefaultEntry()
        return self._add(entry)

    def _check_not_committed(self, what: str) -> None:
        """ROOT's refusal to add to a dataset it has already committed."""
        if self._committed:
            raise RException(
                f"cannot {what} after the dataset was committed: a committed RNTuple takes "
                f"no more entries, and the next one goes in a file of its own"
            )

    def FillNoFlush(self, entry: REntry, status: RNTupleFillStatus) -> None:
        """``FillNoFlush(entry, status)``: the entry added, and ``status`` told how full the
        cluster is - the caller flushes it, ``FlushColumns`` then ``FlushCluster``, when it
        chooses to."""
        taken = self._add(entry)
        status._entries, status._unzipped, status._last = self._since, self._unzipped, taken
        status._flush = self._unzipped >= self._sink.cluster_bytes

    def _fill_bulk(self, columns: dict[str, Any], count: int) -> None:
        """``count`` entries at once, a column of values per field - a fused fill loop's write.

        A loop that assigns one field and fills it, millions of turns, is written here as
        the values of every turn at once (:mod:`xrdroot.pycint.runtime.ntuplefill`); what the
        entries gathered before it are is handed to the file first, so that the arrays join
        the RNTuple after them and the cluster breaks where a fill of each would break it.
        """
        if self._committed:
            self._check_not_committed("Fill")
        self._flush()
        self._sink.extend(columns, count, self._primaries())
        self._filled += count
        self._since += count
        self._unzipped += count * self._widths(columns)

    def _widths(self, columns: dict[str, Any]) -> int:
        """The bytes one entry of ``columns`` takes unzipped, as the fields' own widths say."""
        fields = self._model.fields()
        return sum(fields[name].kind().width or 0 for name in columns)

    def _add(self, entry: REntry, trusted: bool = False) -> int:
        """One entry gathered, counted towards its cluster, and the bytes it took; the batch is
        handed on whole when it grows large, which does not end the cluster. ``trusted``
        says the entry is the model's own default one, which needs no checking."""
        if not trusted:
            self._model._check_entry(entry)
        from .streaming import CURRENT

        before = CURRENT.set(self._sink.infos)
        try:
            taken = self._batch.add(entry)
        finally:
            CURRENT.reset(before)
        self._since += 1
        self._filled += 1
        self._unzipped += taken
        if self._batch.size >= BATCH:
            self._flush()
        return taken

    def FlushCluster(self, commit_cluster_group: Any = False) -> None:
        """``FlushCluster``: the entries gathered so far handed to the file, as a cluster -
        ``ntpl017_shared_reader`` commits one every hundred entries, and has ten.

        ``commitClusterGroup`` ends the cluster group the cluster is in with it, so the
        next cluster starts a group of its own; a writer here makes one group of every
        cluster it is asked to end a group at, and one of all the rest. A cluster
        flushed after the dataset was committed changes nothing, as ROOT's does not.
        """
        if self._committed:
            return
        self._flush(cluster=True, group=bool(commit_cluster_group))
        self._last_flushed = self._filled
        self._last_committed, self._last_group = self._filled, self._last_group + 1
        self._since, self._unzipped = 0, 0

    CommitCluster = FlushCluster

    def GetNEntries(self) -> int:
        """The entries filled so far, those still waiting to be handed on included."""
        return self._filled

    def GetLastFlushed(self) -> int:
        """The entry number that was last flushed in a cluster, as ROOT counts them: how
        many entries the clusters handed on so far hold."""
        return self._last_flushed

    def _flush(self, cluster: bool = False, group: bool = False,
               columns: bool = False) -> None:
        """The flush itself, private so that letting a closed writer go still works: the batch
        handed on, and with ``cluster`` the cluster it is in ended - and with ``group``, the
        cluster group that cluster was in, and with ``columns`` every column's page sealed
        where this batch ends."""
        self._sink.commit(self._batch.take(), cluster, group, columns, self._primaries())

    def _primaries(self) -> dict[str, int]:
        """Which column representation of each field is live now, as the entries being
        handed on were filled: ``SetPrimaryColumnRepresentation`` changes it between
        clusters, so it is read where the cluster is handed on and not once for the file."""
        live = {}
        for name, made in self._model.fields().items():
            kind = made.kind()
            if kind.column_reps:
                live[name] = kind.primary_rep
        return live

    def FlushColumns(self) -> None:
        """``FlushColumns``: every column's page sealed where the entries so far end, and the
        cluster kept open - so that the entries after it start pages of their own in it."""
        self._check_not_committed("FlushColumns")
        self._flush(columns=True)


class RNTupleWriter(Guarded, _Filling):
    """``ROOT::RNTupleWriter``: entries filled into an RNTuple of a new file or an open one.

    It is also a context manager, as ROOT's Python layer makes it: the end of
    the ``with`` block writes the rest and closes the file, and the writer is
    refused from then on (see :mod:`.context`).
    """

    CONTEXT_NAME = "RNTupleWriter"

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        super().__init__(model, sink)
        #: The attribute sets this writer made, which its footer links - and which it warns of
        #: when it writes them, as ROOT's serializer does (`RNTupleSerializer::SerializeFooter`).
        self._attributes: list[Any] = []
        _WRITING.add(self)

    @staticmethod
    def Recreate(model: Any, name: Any, path: Any, options: Any = None) -> RNTupleWriter:
        """``Recreate(model, name, path)``: a new file at ``path`` holding the RNTuple - or,
        given ``{std::make_pair("int", "f")}``, a model of the fields the pairs name."""
        kept = _given_model(model)._handed_over()
        return RNTupleWriter(kept, _Sink(kept, name, str(path), options))

    @staticmethod
    def Append(model: Any, name: Any, file: Any, options: Any = None) -> RNTupleWriter:
        """``Append(model, name, file)``: the RNTuple in a ``TFile`` open for writing."""
        kept = _given_model(model)._handed_over()
        return RNTupleWriter(kept, _Sink(kept, name, file, options))

    def GetNEntries(self) -> int:
        return len(self._sink.ntuple) + self._batch.size

    def GetMetrics(self) -> RNTupleMetrics:
        """``GetMetrics()``: this writer's counters - the buffering sink's over the file sink's."""
        return self._sink.writer_metrics.metrics

    def EnableMetrics(self) -> None:
        """``EnableMetrics()``: start counting what writing costs."""
        self._sink.writer_metrics.metrics.Enable()

    def CreateAttributeSet(self, model: Any, name: Any, options: Any = None) -> Any:
        """``CreateAttributeSet(model, name[, options])``: an attribute set of this RNTuple, its
        values those of ``model``'s fields, given to ranges of entries (see :mod:`.attributes`).

        ROOT asks three things of the name before it makes anything: that no name starting with
        two underscores is taken - those belong to ROOT's own sets - that it is not empty, and,
        after the set is made, that no set of this writer already has it.
        """
        from .attributes import RNTupleAttrSetWriter

        asked = str(name)
        if asked.startswith("__"):
            raise RException(f'Cannot create Attribute Set named "{asked}": names starting with '
                             f"'__' are reserved for internal use.")  # fmt: skip
        if not asked:
            raise RException("cannot create an Attribute Set with an empty name")
        for existing in self._attributes:
            if existing._ntuple.name == asked:
                raise RException(f"attempted to create an Attribute Set named '{asked}', but one "
                                 f"already exists with that name")  # fmt: skip
        made = RNTupleAttrSetWriter(self, model, asked, options)
        self._attributes.append(made)
        return made

    def CloseAttributeSet(self, attributes: Any) -> None:
        """``CloseAttributeSet(set)``: no more ranges; the set is written with the RNTuple."""
        attributes._closed = True

    def CommitDataset(self) -> None:
        """``CommitDataset()``: finalise all clusters and close the dataset.

        What was filled is written and the file closed, once: a second commit finds
        nothing left to write, and the writer's model - which a macro still holds - is
        what it was.
        """
        if self._committed:
            return
        self._last_committed = self._last_flushed = self._filled
        if self._last_committed:
            self._last_group += 1
        self._committed = True
        self._let_go()

    def GetLastCommitted(self) -> int:
        """``GetLastCommitted()``: how many entries the last committed cluster holds."""
        return self._last_committed

    def GetLastCommittedClusterGroup(self) -> int:
        """``GetLastCommittedClusterGroup()``: the number of the last committed group."""
        return self._last_group

    def CreateModelUpdater(self) -> Any:
        """``CreateModelUpdater()``: add fields to a written RNTuple, as a header extension."""
        self._check_not_committed("CreateModelUpdater")
        from .modelext import RNTupleModelUpdater

        return RNTupleModelUpdater(self)

    def get(self) -> RNTupleWriter:
        """``unique_ptr::get()``: the writer itself, as every pointer is here."""
        return self

    def reset(self) -> None:
        """``reset()``: the writer let go - the rest written, its file closed."""
        self._let_go()

    def _close(self) -> None:
        """The end of a ``with`` block: the rest written, the file closed, as the pointer's
        ``reset`` does in ROOT's wrapper."""
        self._let_go()

    def _destruct(self) -> None:
        """``~unique_ptr``, which C++ runs as the writer's scope ends: the same letting go.

        ROOT's ``RNTupleWriter::Recreate`` gives a ``std::unique_ptr`` back, so a macro that
        fills a local writer in a block writes its file at the block's end - and the reader
        it opens afterwards sees what was filled.
        """
        self._let_go()

    def _let_go(self) -> None:
        if not self._sink.closed:
            self._flush()
            self._announce_attributes()
            self._sink.close()
            for attributes in self._attributes:
                attributes._closed = True
                attributes._warn_pending()

    def _announce_attributes(self) -> None:
        """The warning ROOT prints of the footer it is about to write, when that footer
        links attribute sets, and the end of every set: the feature is experimental."""
        from .attributes import announce

        announce(len(self._attributes))

    def __del__(self) -> None:
        if hasattr(self, "_sink"):
            self._let_go()


class RPageSinkFile:
    """Initialise a file from a model, including a schema with no rows."""

    def __init__(self, name: str, path: str, options: Any = None, hidden: bool = False) -> None:
        self._name, self._path = name, path
        self._options = None if options is None else _options_copied(options)
        self._writer: RNTupleWriter | None = None
        #: Whether this RNTuple's anchor is a key no directory lists - an attribute set's,
        #: or one a test writes beside a listed RNTuple to find with ``WalkTKeys``.
        self._hidden = bool(hidden)

    def Init(self, model: RNTupleModel) -> None:
        if self._writer is not None:
            raise RException("This RNTuple page sink is already initialised.")
        self._writer = (
            RNTupleWriter.Recreate(model, self._name, self._path, self._options)
            if isinstance(self._path, (str, bytes)) or hasattr(self._path, "__fspath__")
            else RNTupleWriter.Append(model, self._name, self._path, self._options)
        )
        if self._hidden:
            self._writer._sink.ntuple._listed = False  # a key no key list names

    def CloneAsHidden(self, name: Any, options: Any = None) -> RPageSinkFile:
        """``CloneAsHidden(name, options)``: a second RNTuple in this sink's file, unlisted.

        ROOT makes one per attribute set, and its own test makes two to check that both
        are in the file - one in the directory's key list, one only in the bytes that
        ``TFile::WalkTKeys`` walks the file for.
        """
        if self._writer is None:
            raise RException(
                "cannot clone an RPageSinkFile that was not initialised: the sink a clone "
                "writes into the file of has to be writing there first"
            )
        return RPageSinkFile(str(name), self._path, options, hidden=True)

    def GetWriteOptions(self) -> Any:
        """``GetWriteOptions()``: the options the sink writes with, or ROOT's own when it was
        given none - which is what a merger asks a destination to know whether a page it
        copies lies at the compression this file keeps."""
        return self._options if self._options is not None else RNTupleWriteOptions()

    def CommitSealedPage(self, columnId: Any, sealedPage: Any) -> None:
        """``CommitSealedPage(columnId, sealed)``: a page's bytes, as they lie on disk."""
        self._ntuple_of("commit a sealed page").commit_sealed(
            int(columnId),
            _sealed_bytes(sealedPage),
            int(sealedPage.GetNElements()),
            bool(sealedPage.GetHasChecksum()),
        )

    def CommitCluster(self, nEntries: Any) -> None:
        """``CommitCluster(nEntries)``: the pages given since the last cluster are its."""
        self._ntuple_of("commit a cluster").commit_sealed_cluster(int(nEntries))

    def CommitClusterGroup(self) -> None:
        if self._writer is None:
            raise RException("Initialise this page sink before committing a cluster group.")
        self._ntuple_of("commit a cluster group").commit_group()

    def CommitDataset(self) -> None:
        if self._writer is not None:
            self._writer.CommitDataset()
            self._writer = None

    _destruct = CommitDataset

    def _ntuple_of(self, what: str) -> Any:
        """The RNTuple being written, or the refusal that nothing has been made yet."""
        if self._writer is None:
            raise RException(f"Initialise this page sink before you {what}.")
        return self._writer._sink.ntuple


class RPagePersistentSink:
    """``ROOT::Internal::RPagePersistentSink``: a page sink that takes pages already sealed.

    A program copying pages between files - a merger, or a test that rewrites one page of a
    file - reads them from a page source sealed and hands them here as they are, so that a
    page's bytes reach the new file unchanged, checksum and all. What the sink is told is a
    column's page and, once a cluster's pages are all given, how many entries they hold.
    """

    def __init__(self, name: Any, place: Any, options: Any = None) -> None:
        self._name, self._place = str(name), place
        self._options = (
            options if isinstance(options, RNTupleWriteOptions) else RNTupleWriteOptions()
        )
        self._sink: _Sink | None = None
        self._committed = False

    @staticmethod
    def Create(name: Any, place: Any, options: Any = None) -> RPagePersistentSink:
        """``Create(ntupleName, path, options)``: a sink for a file not made yet."""
        return RPagePersistentSink(name, place, options)

    def Init(self, model: RNTupleModel) -> None:
        """``Init(model)``: make the file, with the model's schema and no entries yet."""
        if self._sink is not None:
            raise RException("This RNTuple page sink is already initialised.")
        self._sink = _Sink(model, self._name, self._place, self._options, writer="RPageSinkFile")

    def CommitSealedPage(self, columnId: Any, sealedPage: Any) -> None:
        """``CommitSealedPage(columnId, sealed)``: one page's bytes, as it lies on disk."""
        ntuple = self._ntuple_of("commit a sealed page")
        ntuple.commit_sealed(
            int(columnId),
            _sealed_bytes(sealedPage),
            int(sealedPage.GetNElements()),
            bool(sealedPage.GetHasChecksum()),
        )

    def CommitCluster(self, nEntries: Any) -> None:
        """``CommitCluster(nEntries)``: the pages given since the last cluster are its."""
        self._ntuple_of("commit a cluster").commit_sealed_cluster(int(nEntries))

    def CommitClusterGroup(self) -> None:
        """``CommitClusterGroup()``: the cluster group the clusters written so far are in ends."""
        self._ntuple_of("commit a cluster group").commit_group()

    def CommitDataset(self) -> None:
        """``CommitDataset()``: the dataset is finished and its file closed, once."""
        if self._committed or self._sink is None:
            return
        self._committed = True
        self._sink.close()

    _destruct = CommitDataset

    def _ntuple_of(self, what: str) -> Any:
        """The RNTuple being written, or the refusal that nothing has been made yet."""
        if self._sink is None:
            raise RException(f"Initialise this page sink before you {what}.")
        return self._sink.ntuple


def _options_copied(options: Any) -> Any:
    """A sink's own copy of the options it was made with, as ROOT's sinks hold one."""
    copy = getattr(options, "_copied", None)
    return copy() if copy is not None else options


def _sealed_bytes(sealedPage: Any) -> bytes:
    """The bytes a sealed page's buffer holds, as many as the page takes on disk."""
    buffer = sealedPage.GetBuffer()
    if buffer is None:
        raise RException(
            "a sealed page given to a page sink holds no bytes: the page source that read "
            "it was asked for its size only, so there is nothing to write"
        )
    if isinstance(buffer, (bytes, bytearray, memoryview)):
        return bytes(buffer)[: sealedPage.GetBufferSize()]  # a page a sink sealed itself
    return bytes(np.asarray(buffer).astype(np.uint8).tobytes()[: sealedPage.GetBufferSize()])


class RNTupleFillContext(_Filling):
    """One thread's filling of a parallel writer's RNTuple, its clusters joined whole."""

    #: The counters ROOT's fill context sets: what its buffered page sink counts.  Of those,
    #: the one a macro asks about is whether the pages are compressed in parallel, which
    #: only a writer told to use implicit multi-threading for itself does.
    COUNTED = (("ParallelZip", "", "perform cluster compression in parallel"),)

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        super().__init__(model, sink)
        self._staging = False
        self._staged: list[tuple[dict[str, list[Any]], int, dict[str, int]]] = []
        self._released = False

    def EnableMetrics(self) -> None:
        """``EnableMetrics``: count what this context's page sink does, as a reader counts."""
        from .metrics import RNTupleMetrics, RNTuplePerfCounter

        counters = [
            RNTuplePerfCounter(name, unit, text, self._parallel_zip)
            for name, unit, text in self.COUNTED
        ]
        self._metrics = RNTupleMetrics("RNTupleFillContext.RPageSinkBuf", counters, [])
        self._metrics.Enable()

    def _parallel_zip(self) -> int:
        """``1`` when the pages are zipped by several threads at once.  Only a writer asked
        for implicit multi-threading explicitly has a scheduler to zip them with."""
        asked = self._sink.options.GetUseImplicitMT() == RNTupleWriteOptions.EImplicitMT.kOn
        return 1 if asked else 0

    def GetMetrics(self) -> Any:
        """``GetMetrics``: the counters, which are none at all until ``EnableMetrics``."""
        from .metrics import RNTupleMetrics

        if self._metrics is None:
            self._metrics = RNTupleMetrics("RNTupleFillContext.RPageSinkBuf", [], [])
        return self._metrics

    def EnableStagedClusterCommitting(self, enabled: Any = True) -> None:
        """Clusters are kept back, once flushed, until :meth:`CommitStagedClusters`."""
        if not enabled and self._staged:
            raise RException("cannot disable staged committing with pending clusters")
        self._staging = bool(enabled)

    def IsStagedClusterCommittingEnabled(self) -> bool:
        return self._staging

    def _destruct(self) -> None:
        """``~RNTupleFillContext``: what is still gathered is flushed and appended, so that a
        context that is let go loses nothing - and staged clusters join in the order the
        contexts that hold them are let go in, which is the order ROOT gives them."""
        if self._released or self._sink.closed:
            return
        self._released = True
        self.FlushCluster()
        self.CommitStagedClusters()

    def reset(self) -> None:
        """``shared_ptr::reset()``: the context let go, as letting its last pointer go is -
        the entries it gathered join the RNTuple now, before anything filled later."""
        self._destruct()

    def _flush(self, cluster: bool = False, group: bool = False,
               columns: bool = False) -> None:
        """A staging context keeps its entries until a cluster is flushed, and then keeps the
        cluster back: what it gathers goes to the file only when it commits. Columns sealed
        before a cluster ends are sealed in the cluster it ends, whose pages are cut by the
        sink that takes them."""
        if not self._staging:
            super()._flush(cluster, group, columns)
        elif cluster and self._batch.size:
            values, count = self._batch.take()
            #: The representations live now, kept with the entries: a staged cluster is
            #: committed later, and which one is live is a thing of the cluster, not of
            #: the moment the file takes it.
            self._staged.append((values, count, self._primaries()))

    def CommitStagedClusters(self) -> None:
        """The clusters kept back joining the RNTuple, each a cluster, in the order they were
        flushed."""
        for values, count, primaries in self._staged:
            self._sink.commit((values, count), cluster=True, primaries=primaries)
        self._staged.clear()


def _require_buffering(options: Any) -> None:
    """A parallel writer hands whole clusters to one shared page sink, which only a buffered
    write has: an unbuffered one writes each page as it is filled, in no particular order
    across the contexts, and the clusters it made could no longer be told apart."""
    settled = options if isinstance(options, RNTupleWriteOptions) else RNTupleWriteOptions()
    if not settled.GetUseBufferedWrite():
        raise RException(
            "parallel writing requires buffering: a fill context hands whole clusters to the "
            "writer's one page sink, which an unbuffered write cannot do. Leave the write "
            "options buffered, or fill the RNTuple with a single RNTupleWriter instead."
        )


class RNTupleParallelWriter:
    """``ROOT::RNTupleParallelWriter``: an RNTuple filled from several threads at once.

    Each thread asks for a fill context, :meth:`CreateFillContext`, and fills
    through it; what the contexts gather joins the RNTuple a cluster at a
    time, under one lock, so entries of one thread stay together.
    """

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        self._model, self._sink = model, sink
        self._contexts: list[RNTupleFillContext] = []
        self._lock = threading.Lock()
        _WRITING.add(self)

    #: ``ROOT::RNTupleParallelWriter`` names itself in its refusals, not as a sequential writer.
    WRITER_NAME = "RNTupleParallelWriter"

    @staticmethod
    def Recreate(
        model: RNTupleModel, name: Any, path: Any, options: Any = None
    ) -> RNTupleParallelWriter:
        _require_buffering(options)
        return RNTupleParallelWriter(
            model, _Sink(model, name, str(path), options, RNTupleParallelWriter.WRITER_NAME)
        )

    @staticmethod
    def Append(
        model: RNTupleModel, name: Any, file: Any, options: Any = None
    ) -> RNTupleParallelWriter:
        _require_buffering(options)
        return RNTupleParallelWriter(
            model, _Sink(model, name, file, options, RNTupleParallelWriter.WRITER_NAME)
        )

    def CreateFillContext(self) -> RNTupleFillContext:
        """A fill context for one thread: its own entries, its own clusters."""
        made = RNTupleFillContext(self._model, self._sink)
        with self._lock:
            self._contexts.append(made)
        return made

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CommitDataset(self) -> None:
        """``CommitDataset``: the dataset finalised, its file written and closed.

        Nothing may still be filling when it is called: a context alive here would have
        entries to add to a dataset that is closed, so it is refused rather than lose them.
        """
        alive = [each for each in self._contexts if not each._released]
        if alive:
            raise RException(
                "all fill contexts must be destroyed before the dataset is committed; "
                f"{len(alive)} of them still hold entries"
            )
        self._let_go()

    def _destruct(self) -> None:
        """``~RNTupleParallelWriter``: every context's entries written and the file closed."""
        self._let_go()

    def get(self) -> RNTupleParallelWriter:
        return self

    def reset(self) -> None:
        """The writer let go: every context's entries written, staged ones too, the file closed."""
        self._let_go()

    def _let_go(self) -> None:
        if self._sink.closed:
            return
        for context in self._contexts:
            context._destruct()
        self._sink.close()

    def __del__(self) -> None:
        if hasattr(self, "_sink"):
            self._let_go()


# ``ROOT::Internal::RMiniFileReader`` and ``RNTupleFileWriter``: the container a test writes.

class RNTupleWriteOptionsManip:
    """``ROOT::Internal::RNTupleWriteOptionsManip``: the settings ROOT's own tests make.

    A writer keeps the largest key it may write private, since no program should be able to
    make a file ROOT's readers cannot open; ROOT's tests set it through this friend class to
    write blobs that have to be split, and so does a test here.
    """

    @staticmethod
    def SetMaxKeySize(options: Any, size: Any) -> None:
        """``SetMaxKeySize``: no blob written from ``options`` is larger than ``size``."""
        options._max_key_size = int(size)

    @staticmethod
    def GetMaxKeySize(options: Any) -> int:
        """``GetMaxKeySize``: the largest blob ``options`` will put in one key."""
        return int(options.GetMaxKeySize())


class _MiniResult:
    """``ROOT::RResult<T>`` as the file reader hands one back: the anchor, or why none.

    ``Inspect`` and ``Unwrap`` give the value and throw where there is none, as ROOT's do -
    which is what a test that expects a bad name to throw catches.
    """

    def __init__(self, value: Any = None, error: str | None = None) -> None:
        self._value, self._error = value, error

    def Inspect(self) -> Any:
        """``Inspect()``: the value, having thrown if there is none."""
        return self.Unwrap()

    def Unwrap(self) -> Any:
        """``Unwrap()``: the value, having thrown if there is none."""
        if self._error is not None:
            raise RException(self._error)
        return self._value

    ThrowOnError = Unwrap

    def IsValid(self) -> bool:
        return self._error is None

    def GetError(self) -> str | None:
        return self._error

    def __bool__(self) -> bool:
        return self._error is None

    def __repr__(self) -> str:
        return f"<RResult {self._value!r}>" if self._error is None else f"<RResult {self._error!r}>"


class _Place:
    """Where a block of an RNTuple is, and how big it is either way: an envelope's link."""

    __slots__ = ("offset", "size", "length")

    def __init__(self, offset: Any, size: Any, length: Any) -> None:
        self.offset, self.size, self.length = int(offset), int(size), int(length)


class RNTupleAnchor:
    """``ROOT::RNTuple`` as a file keeps it: where the header and the footer lie.

    Reading an RNTuple's pages is a reader's work; what a file's anchor asks of a program is
    where the two envelopes are, how big they are either way, and the largest key the file
    keeps - which is all this answers.
    """

    #: How many bytes the anchor's own record takes, without its checksum.
    SIZE = 70

    def __init__(self, version: Any, header: Any, footer: Any, max_key_size: int) -> None:
        self._version = tuple(version)
        self._header, self._footer = header, footer
        self._max_key_size = int(max_key_size)

    @classmethod
    def parse(cls, payload: bytes, name: str) -> RNTupleAnchor:
        """Read one out of a key's payload: a counted record, then its checksum."""
        if len(payload) < 6 + ANCHOR_FIELDS.size + 8:
            raise RException(f"{name!r} is too short to be an RNTuple anchor")
        count = int.from_bytes(payload[:4], "big")
        version = int.from_bytes(payload[4:6], "big")
        end = 4 + (count & ~0x40000000)
        if version != ANCHOR_CLASS_VERSION or end + 8 > len(payload):
            raise RException(
                f"{name!r} is an RNTuple anchor of class version {version} and {end - 6} "
                f"bytes, where version {ANCHOR_CLASS_VERSION} of {ANCHOR_FIELDS.size} is "
                f"what this reads"
            )
        fields = ANCHOR_FIELDS.unpack_from(payload, 6)
        stored = int.from_bytes(payload[end : end + 8], "big")
        if _checksum(payload[6:end]) != stored:
            raise RException(f"{name!r} is an RNTuple anchor that does not match its checksum")
        header = _Place(fields[4], fields[5], fields[6])
        footer = _Place(fields[7], fields[8], fields[9])
        return cls(fields[:4], header, footer, fields[10])

    def GetVersionEpoch(self) -> int:
        return int(self._version[0])

    def GetVersionMajor(self) -> int:
        return int(self._version[1])

    def GetVersionMinor(self) -> int:
        return int(self._version[2])

    def GetVersionPatch(self) -> int:
        return int(self._version[3])

    def GetSeekHeader(self) -> int:
        return int(self._header.offset)

    def GetNBytesHeader(self) -> int:
        return int(self._header.size)

    def GetLenHeader(self) -> int:
        return int(self._header.length)

    def GetSeekFooter(self) -> int:
        return int(self._footer.offset)

    def GetNBytesFooter(self) -> int:
        return int(self._footer.size)

    def GetLenFooter(self) -> int:
        return int(self._footer.length)

    def GetMaxKeySize(self) -> int:
        return self._max_key_size

    def __repr__(self) -> str:
        return (
            f"<RNTuple anchor {self.GetVersionEpoch()}.{self.GetVersionMajor()}."
            f"{self.GetVersionMinor()}.{self.GetVersionPatch()} at header "
            f"{self.GetSeekHeader()} and footer {self.GetSeekFooter()}>"
        )


def _buffer_bytes(held: Any, nbytes: int) -> bytes:
    """``nbytes`` bytes of a C buffer a translated macro hands over: a cell, an array, a view.

    A ``char`` cell is how a macro passes one byte - ``WriteBlob(&blob, 1, 1)`` - and an
    ``std::make_unique<unsigned char[]>`` is an array; both are read here as the bytes they
    are, without copying more than the call says was written.
    """
    if isinstance(held, Cell):
        return bytes([int(held.value) & 0xFF]) * nbytes if nbytes == 1 else bytes(nbytes)
    if isinstance(held, (bytes, bytearray, memoryview)):
        return bytes(held[:nbytes])
    whole = getattr(held, "tobytes", None)
    if whole is not None:
        return bytes(whole())[:nbytes]
    try:
        return memoryview(held)[:nbytes].tobytes()
    except TypeError:
        # A list of numbers a program built: the bytes its values stand for, as C reads them.
        return bytes(int(value) & 0xFF for value in list(held)[:nbytes])


def _buffer_filled(held: Any, data: bytes) -> None:
    """Put ``data`` into a C buffer a macro hands over for reading into."""
    if isinstance(held, Cell):
        if data:
            held.value = int(data[0])
        return
    if isinstance(held, (bytearray, memoryview)):
        held[: len(data)] = data
        return
    view = memoryview(held)
    try:
        view[: len(data)] = data
    except (TypeError, ValueError):
        # A signed-char view of bytes written over: the numbers are the same.
        held[: len(data)] = np.frombuffer(data, dtype=np.uint8).view(np.int8).tolist()


def _rtf(buffer: bytearray, text: str) -> None:
    """A ``RTFString``: its length, then its bytes - ROOT's short form only."""
    encoded = text.encode()
    if len(encoded) >= LONG_STRING:
        raise RException(
            f"{text!r} is {len(encoded)} bytes, and a name this format writes is at most "
            f"{LONG_STRING - 1}: give it a shorter one"
        )
    buffer.append(len(encoded))
    buffer += encoded


def _checksum(data: bytes) -> int:
    """The XXH3 a key's payload carries, as ROOT's files hold one."""
    from ...rntuple.checksum import checksum

    return int(checksum(data))


def _anchor_record(
    version: Any, header: tuple[int, int, int], footer: tuple[int, int, int], max_key_size: int
) -> bytes:
    """An anchor as ROOT's own streamed record holds it: big-endian, then its checksum."""
    fields = ANCHOR_FIELDS.pack(*version, *header, *footer, int(max_key_size))
    record = (
        int(0x40000000 | (len(fields) + 2)).to_bytes(4, "big")
        + int(ANCHOR_CLASS_VERSION).to_bytes(2, "big")
        + fields
    )
    return record + _checksum(fields).to_bytes(8, "big")


def _chunk_count(nbytes: int, max_key: int) -> int:
    """How many keys ROOT splits a blob of ``nbytes`` across: ``ComputeNumChunks``.

    The first chunk keeps room at its end for the offsets of the rest, which may be one
    chunk more than a plain division gives when the payload's tail leaves too little.
    """
    count = -(-nbytes // max_key)
    spare = (max_key - nbytes % max_key) % max_key
    if (count - 1) * 8 > spare:
        count += 1
    if (count - 1) * 8 > max_key:
        raise RException(
            f"a blob of {nbytes} bytes cannot be split into keys of {max_key} bytes: the "
            f"offsets of {count - 1} further chunks do not fit in the first one"
        )
    return count


class RNTupleFileWriter:
    """``ROOT::Internal::RNTupleFileWriter``: the bytes of an RNTuple in a file.

    A page sink writes an RNTuple's header, footer and pages through this, which knows the
    two containers ROOT reads: a ROOT file - a header, a key list and a free list, made here
    by the file writer or given as an open ``TFile`` - and a bare file, which is an
    RNTuple and nothing else. What it does not know is what the blobs mean, which is why a
    test can write 'h', 'b' and 'f' and read them back.
    """

    class EContainerFormat:
        """Whether the file is a ROOT file or an RNTuple bare file."""

        kTFile = 0
        kBare = 1

    kBlobKeyLen = BLOB_KEY_LEN

    def __init__(self, name: Any, max_key_size: int, hidden: bool = False) -> None:
        self._name = str(name)
        self._max_key_size = int(max_key_size)
        self._hidden = bool(hidden)
        #: The file writer, for a ROOT container; the handle is then its own.
        self._out: Any = None
        self._owns_out = False
        self._handle: Any = None
        self._bear = False
        self._pos = 0
        self._seek_ntuple = 0
        self._committed = False
        self._streamers: dict[str, Any] = {}
        self._seek_header = self._nbytes_header = self._len_header = 0
        self._seek_footer = self._nbytes_footer = self._len_footer = 0

    # -- making one ---------------------------------------------------------------

    @classmethod
    def Recreate(
        cls, name: Any, path: Any, container: Any, options: Any = None
    ) -> RNTupleFileWriter:
        """``Recreate``: a new, empty file at ``path`` holding one RNTuple called ``name``."""
        options = options if isinstance(options, RNTupleWriteOptions) else RNTupleWriteOptions()
        made = cls(name, options.GetMaxKeySize(), hidden=False)
        if int(container) == cls.EContainerFormat.kBare:
            made._bear = True
            made._handle = _opened(path)
            made._write_bare_skeleton(options)
        else:
            made._out = _container_at(path, options)
            made._owns_out = True
        return made

    @classmethod
    def Append(
        cls, name: Any, place: Any, max_key_size: Any, hidden: Any = False
    ) -> RNTupleFileWriter:
        """``Append``: an RNTuple added to a file, or a directory of one, already open."""
        writable = _writable_of(place)
        if writable is None:
            raise RException(
                "invalid attempt to add an RNTuple to a directory that is not backed by a "
                "file: open one with RECREATE, CREATE or UPDATE first"
            )
        made = cls(name, int(max_key_size), hidden=bool(hidden))
        made._out = writable
        return made

    @classmethod
    def PrepareBlobKey(cls, offset: Any, nbytes: Any, length: Any) -> bytes:
        """``PrepareBlobKey``: the key in front of a blob, as ``kBlobKeyLen`` bytes."""
        return _blob_key(int(offset), int(nbytes), int(length))

    def CloneAsHidden(self, name: Any) -> RNTupleFileWriter:
        """``CloneAsHidden``: another RNTuple in this one's file, under a key no list names."""
        if self._out is None or self._bear:
            raise RException("cannot clone a non-TFile-based RNTupleFileWriter.")
        return RNTupleFileWriter.Append(name, self._out, self._max_key_size, hidden=True)

    def Seek(self, offset: Any) -> None:
        """``Seek``: where a bare file's next blob starts, as a page sink resuming does."""
        if not self._bear:
            raise RException("invalid attempt to seek non-simple writer")
        self._pos = int(offset)

    # -- writing the blobs ---------------------------------------------------------

    def WriteNTupleHeader(self, data: Any, nbytes: Any, length: Any) -> int:
        """``WriteNTupleHeader``: the compressed header, and where it went."""
        offset = self.WriteBlob(data, nbytes, length)
        self._seek_header, self._nbytes_header, self._len_header = (
            offset, int(nbytes), int(length))  # fmt: skip
        return offset

    def WriteNTupleFooter(self, data: Any, nbytes: Any, length: Any) -> int:
        """``WriteNTupleFooter``: the compressed footer, and where it went."""
        offset = self.WriteBlob(data, nbytes, length)
        self._seek_footer, self._nbytes_footer, self._len_footer = (
            offset, int(nbytes), int(length))  # fmt: skip
        return offset

    def WriteBlob(self, data: Any, nbytes: Any, length: Any) -> int:
        """``WriteBlob``: ``nbytes`` of bytes as one key, or as several when it is too big.

        ROOT keeps no key larger than the anchor's maximum key size, so a bigger blob is
        split: the first key holds as much as fits with, at its end, the offsets of the keys
        holding the rest. A reader that only knows the largest key follows them.
        """
        payload = _buffer_bytes(data, int(nbytes))
        return self._stored(payload, int(length))

    def ReserveBlob(self, nbytes: Any, length: Any) -> int:
        """``ReserveBlob``: room for a blob, to be written with ``WriteIntoReservedBlob``."""
        count = int(nbytes)
        if count > self._max_key_size:
            raise RException(
                f"a blob of {count} bytes cannot be reserved: the largest key here is "
                f"{self._max_key_size} bytes, and a reserved blob is one key"
            )
        if self._bear:
            offset = self._pos
            self._pos += count
            return offset
        seek, taken = self._out._put(
            "RBlob", "", "", bytes(count), 1, listed=False, packed=False
        )
        return int(seek) + int(taken) - count

    def WriteIntoReservedBlob(self, buffer: Any, nbytes: Any, offset: Any) -> None:
        """``WriteIntoReservedBlob``: bytes for room ``ReserveBlob`` set aside."""
        self._write_at(int(offset), _buffer_bytes(buffer, int(nbytes)))

    def UpdateStreamerInfos(self, infos: Any) -> None:
        """``UpdateStreamerInfos``: classes whose description the file should hold as well."""
        for key, info in dict(infos or {}).items():
            self._streamers[str(key)] = info

    # -- finishing ----------------------------------------------------------------

    def Commit(self) -> None:
        """``Commit``: the anchor, then what a reader needs to find it, then the file."""
        if self._committed:
            return
        self._committed = True
        record = _anchor_record(
            MINIFILE_VERSION,
            (self._seek_header, self._nbytes_header, self._len_header),
            (self._seek_footer, self._nbytes_footer, self._len_footer),
            self._max_key_size,
        )
        if self._bear:
            self._write_at(self._seek_ntuple, record)
            self._handle.flush()
            return
        file = self._file()
        file._used["ROOT::RNTuple"] = None
        for info in self._streamers.values():
            name = _streamer_name(info)
            if name:
                file._used[name] = None
        self._out._put(
            "ROOT::RNTuple", self._name, "", record, 1, listed=not self._hidden, packed=False
        )
        _assemble_in_roots_order(self._file())

    def GetNTupleName(self) -> str:
        return self._name

    def _file(self) -> Any:
        """The ROOT file this writes into, whether it was given the file or a directory of it."""
        return getattr(self._out, "_file", self._out)

    def get(self) -> RNTupleFileWriter:
        return self

    def _destruct(self) -> None:
        """``~RNTupleFileWriter``: what was not committed is lost, and the file let go."""
        if self._handle is not None:
            self._handle.close()
            self._handle = None
        if self._owns_out:
            self._out._handle.close()
            self._out = None
            self._owns_out = False

    reset = _destruct

    def __del__(self) -> None:
        if getattr(self, "_handle", None) is not None or getattr(self, "_owns_out", False):
            self._destruct()

    def _stored(self, payload: bytes, length: int) -> int:
        """``payload`` as the keys ROOT writes for a blob of that many bytes."""
        if len(payload) <= self._max_key_size:
            offset = self.ReserveBlob(len(payload), length)
            self._write_at(offset, payload)
            return offset
        count = _chunk_count(len(payload), self._max_key_size)
        offsets = (count - 1) * 8
        head = self._max_key_size - offsets
        rest = payload[head:]
        places = []
        for start in range(0, len(rest), self._max_key_size):
            piece = rest[start : start + self._max_key_size]
            offset = self.ReserveBlob(len(piece), len(piece))
            self._write_at(offset, piece)
            places.append(offset)
        first = self.ReserveBlob(self._max_key_size, self._max_key_size)
        self._write_at(first, payload[:head])
        self._write_at(first + head, np.array(places, dtype="<u8").tobytes())
        return first

    def _write_at(self, offset: int, data: bytes) -> None:
        """``data`` at ``offset``, wherever the file has got to."""
        if not data:
            return
        if self._bear:
            self._handle.seek(offset)
            self._handle.write(data)
            self._pos = max(self._pos, offset + len(data))
            return
        self._file()._out.patch(offset, data)

    def _write_bare_skeleton(self, options: RNTupleWriteOptions) -> None:
        """``WriteBareFileSkeleton``: the magic, the version, the name, and room for the anchor."""
        head = (
            b"rntuple"
            + int(ROOT_VERSION).to_bytes(4, "big")
            + (1).to_bytes(4, "big")
            + int(options.GetCompression()).to_bytes(4, "big")
            + bytes(RNTupleAnchor.SIZE)
        )
        name = bytearray()
        _rtf(name, self._name)
        self._handle.seek(0)
        self._handle.write(head + bytes(name))
        self._seek_ntuple = len(head) + len(name)
        self._handle.write(bytes(RNTupleAnchor.SIZE + 8))
        self._pos = self._seek_ntuple + RNTupleAnchor.SIZE + 8


#: The version of ROOT whose files this writer says it writes, as its header records it.
ROOT_VERSION = 60404


def _streamer_name(info: Any) -> str:
    """The class a streamer info describes, which the file's record lists by that name."""
    name = getattr(info, "GetName", None)
    return str(name()) if callable(name) else ""


def _opened(path: Any) -> Any:
    """A file opened for writing at ``path``, or ROOT's own refusal when it cannot be."""
    try:
        return open(str(path), "w+b")
    except OSError as why:
        raise RException(
            f'open failed for file "{path}": {why.strerror or why}'
        ) from why


def _container_at(path: Any, options: RNTupleWriteOptions) -> Any:
    """A new ROOT file at ``path``, as ``TFile::Open(path, "RECREATE")`` makes one."""
    from ...writer import create

    try:
        return create(str(path), **options.file_options())
    except OSError as why:
        raise RException(
            f'open failed for file "{path}": {why.strerror or why}'
        ) from why


def _writable_of(place: Any) -> Any:
    """The file writer behind a ``TFile`` or a ``TDirectory``, if there is one."""
    writable = getattr(place, "_writable", None)
    found = writable() if callable(writable) else place
    return found if found is not None and hasattr(found, "_put") else None


def _assemble_in_roots_order(file: Any) -> None:
    """Write a file's bookkeeping as ``TFile::Write`` does: keys, then info, then the free list.

    ROOT states a directory's key list first, then the streamer info, then the free list, and
    a test that walks a file's keys with ROOT's own ``TKey`` finds them in that order - so a
    file the RNTuple writer commits is laid out here as ROOT lays one out, rather than by
    :meth:`WritableFile._assemble`, which states the streamer info first.
    """
    file._finish_containers()
    for directory in file._walk():
        if directory._dirty:
            directory._write_keys()
    file.write_streamers()
    assert file._streamer_record is not None  # write_streamers made it, just now
    file._write_header(*file._write_free(), file._streamer_record)
    file._out.finish()


def _blob_key(offset: int, nbytes: int, length: int) -> bytes:
    """The key in front of an opaque blob: a wide one, classed ``RBlob``, ``kBlobKeyLen`` long."""
    from ...writer import WBuffer, _key_fields

    key = WBuffer()
    keylen = BLOB_KEY_LEN
    _key_fields(key, offset, 100, (keylen + nbytes, length, keylen), 1, _packed_now(), wide=True)
    raw = bytearray(bytes(key.data))
    _rtf(raw, "RBlob")
    _rtf(raw, "")
    _rtf(raw, "")
    return bytes(raw)


def _packed_now() -> int:
    """The timestamp a key carries, in ROOT's packed form."""
    from ...writer import packed_now

    return int(packed_now())


class RRawFile:
    """``ROOT::Internal::RRawFile``: the bytes of a file, reached by offset and nothing else.

    ROOT's RNTuple code reads a file through this rather than through ``TFile`` - finding an
    RNTuple costs the header, the top directory's key list and a few keys, and reading them
    is all this does.
    """

    def __init__(self, handle: Any, url: str) -> None:
        self._handle, self._url = handle, url
        self._size: int | None = None

    @classmethod
    def Create(cls, url: Any, options: Any = None) -> RRawFile:
        """``RRawFile::Create``: a local path opened for reading."""
        del options
        try:
            return cls(open(str(url), "rb"), str(url))
        except OSError as why:
            raise RException(f'open failed for file "{url}": {why.strerror or why}') from why

    def get(self) -> RRawFile:
        return self

    def GetUrl(self) -> str:
        return self._url

    def GetFileSize(self) -> int:
        if self._size is None:
            self._handle.seek(0, 2)
            self._size = int(self._handle.tell())
        return self._size

    def ReadAt(self, buffer: Any, nbytes: Any, offset: Any) -> int:
        """``ReadAt``: up to ``nbytes`` bytes into ``buffer``, and how many there were."""
        count = int(nbytes)
        self._handle.seek(int(offset))
        data = self._handle.read(count)
        _buffer_filled(buffer, data)
        return len(data)

    def ReadV(self, buffer: Any, nbytes: Any, offsets: Any) -> int:
        """``ReadV``: the bytes at each offset in turn, gathered into one buffer."""
        pieces = []
        for offset in offsets:
            self._handle.seek(int(offset))
            pieces.append(self._handle.read(int(nbytes)))
        whole = b"".join(pieces)
        _buffer_filled(buffer, whole)
        return len(whole)

    def Close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    _destruct = Close

    def __del__(self) -> None:
        if getattr(self, "_handle", None) is not None:
            self.Close()


#: The class names ROOT gives the key of a subdirectory, whichever wrote it.
DIRECTORY_CLASSES = ("TDirectory", "TDirectoryFile")


def _file_header(source: Any) -> tuple[int, int, int, int]:
    """A ROOT file's own header: where records begin, and where its info record is.

    The four numbers are ``fBEGIN``, ``fNbytesName``, ``fSeekInfo`` and ``fNbytesInfo``,
    which is all an RNTuple's reader asks of a file: where the first key is, how far past it
    the top directory's record lies, and where the classes it describes are kept.
    """
    head = _read(source, 0, 100)
    if not head.startswith(b"root"):
        raise RException(f"{source.GetUrl()} is not a ROOT file: it does not start with 'root'")
    version, begin = struct.unpack_from(">ii", head, 4)
    wide = version >= 1000000
    form = ">qqiiiBiqi" if wide else ">iiiiiBiii"
    fields = struct.unpack_from(form, head, 12)
    nbytes_name = fields[4]
    seek_info, nbytes_info = (fields[7], fields[8])
    return int(begin), int(nbytes_name), int(seek_info), int(nbytes_info)


class _MiniKey:
    """The label in front of a record, as a file's reader walks past them.

    A ROOT key is what says where a record's payload begins and what class it holds, so a
    reader looking for an RNTuple walks the key lists of the directories it opens and stops
    at the one whose class is ``ROOT::RNTuple`` and whose name is the one it was asked for.
    """

    __slots__ = ("nbytes", "version", "objlen", "keylen", "cycle", "seek_key", "seek_pdir",
                 "classname", "name", "title")

    def __init__(self, raw: bytes) -> None:
        self.nbytes, self.version, self.objlen = struct.unpack_from(">ihi", raw, 0)
        self.keylen, self.cycle = struct.unpack_from(">hh", raw, 14)
        wide = self.version > 1000
        self.seek_key, self.seek_pdir = struct.unpack_from(">qq" if wide else ">ii", raw, 18)
        at = 34 if wide else 26
        names = []
        for _ in range(3):
            length = raw[at]
            names.append(raw[at + 1 : at + 1 + length].decode("utf-8", "surrogateescape"))
            at += 1 + length
        self.classname, self.name, self.title = names

    def __repr__(self) -> str:
        return f"<key {self.name!r};{self.cycle} of class {self.classname}>"


#: How many bytes of a key are enough to read its class name, name and title of.
KEY_BYTES = 26 + 3 * (1 + LONG_STRING)


def _read(source: Any, offset: int, size: int) -> bytes:
    """``size`` bytes of a raw file at ``offset``, or ROOT's refusal that there are none."""
    whole = bytearray(size)
    if source.ReadAt(whole, size, offset) != size:
        raise RException(
            f"invalid read (expected bytes: {size}, read: fewer) at {offset} of "
            f"{source.GetUrl()}"
        )
    return bytes(whole)


def _keys(source: Any, seek: int, nbytes: int) -> list[_MiniKey]:
    """The keys of the list a directory keeps at ``seek``, introduced by a key of its own."""
    whole = _read(source, seek, nbytes)
    first = _MiniKey(whole)
    at = first.keylen
    count = struct.unpack_from(">i", whole, at)[0]
    at += 4
    keys = []
    for _ in range(count):
        key = _MiniKey(whole[at:])
        keys.append(key)
        at += key.keylen
    return keys


def _directory_record(source: Any, seek: int) -> tuple[int, int] | None:
    """Where a ``TDirectory``'s key list is, and how long it is, if it says where."""
    raw = _read(source, seek, 42)
    version = struct.unpack_from(">h", raw)[0]
    nbytes_keys, _nbytes_name = struct.unpack_from(">ii", raw, 10)
    wide = version > 1000
    seek_keys = struct.unpack_from(">q" if wide else ">i", raw, 34 if wide else 26)[0]
    if seek_keys <= 0 or nbytes_keys <= 0:
        return None
    return int(seek_keys), int(nbytes_keys)


class RMiniFileReader:
    """``ROOT::Internal::RMiniFileReader``: an RNTuple found in a file, read byte ranges out.

    A program that writes an RNTuple with the file writer - a page sink, or a test - reads
    it back with this: the anchor by name, and the blobs the anchor points at, following a
    blob across the keys it was split into when it was written.
    """

    def __init__(self, raw: Any = None) -> None:
        self._raw = raw
        self._max_key = 0
        self._bear = False

    def GetMaxKeySize(self) -> int:
        return self._max_key

    def SetMaxKeySize(self, size: Any) -> None:
        """``SetMaxKeySize``: the largest key to expect, when this reader found no anchor."""
        self._max_key = int(size)

    def ReadBuffer(self, buffer: Any, nbytes: Any, offset: Any) -> None:
        """``ReadBuffer``: ``nbytes`` from ``offset``, following chunks when it was split.

        A short read is a damaged file or an offset past its end, and ROOT throws rather than
        leave the buffer part filled - which is what a macro's next line reads.
        """
        count = int(nbytes)
        if self._max_key == 0 or count <= self._max_key:
            if self._raw.ReadAt(buffer, count, offset) != count:
                raise RException(f"invalid read (expected bytes: {count}, read: fewer)")
            return
        got = self._chunked(count, int(offset))
        _buffer_filled(buffer, got)

    def TryReadBuffer(self, buffer: Any, nbytes: Any, offset: Any) -> _MiniResult:
        """``TryReadBuffer``: as ``ReadBuffer``, but a short read is the answer, not a throw."""
        try:
            self.ReadBuffer(buffer, nbytes, offset)
        except RException as why:
            return _MiniResult(error=str(why))
        return _MiniResult(True)

    def _chunked(self, nbytes: int, offset: int) -> bytes:
        """A blob that was split across keys, gathered in order."""
        count = _chunk_count(nbytes, self._max_key)
        offsets = (count - 1) * 8
        head = self._max_key - offsets
        first = self._read(offset, self._max_key)
        places = np.frombuffer(first[head:], dtype="<u8")
        pieces, got = [first[:head]], head
        for place in places:
            take = min(self._max_key, nbytes - got)
            pieces.append(self._read(int(place), take))
            got += take
        return b"".join(pieces)[:nbytes]

    def _read(self, offset: int, size: int) -> bytes:
        return _read(self._raw, offset, size)

    def GetNTuple(self, name: Any) -> _MiniResult:
        """``GetNTuple``: the anchor of the RNTuple called ``name``, or why there is none."""
        whole = self._read(0, 4)
        self._bear = whole != b"root"
        try:
            return self._bare_ntuple(str(name)) if self._bear else self._proper_ntuple(str(name))
        except RException as why:
            return _MiniResult(error=str(why))

    def GetNTupleProperAtOffset(self, offset: Any, compSize: Any, uncompLen: Any) -> _MiniResult:
        """``GetNTupleProperAtOffset``: the anchor stored at a place a key told of."""
        try:
            return self._anchor_at(int(offset), int(compSize), int(uncompLen))
        except RException as why:
            return _MiniResult(error=str(why))

    def LoadStreamerInfo(self) -> None:
        """``LoadStreamerInfo``: the descriptions the file holds, read into the registry.

        The classes a file describes are the ones a program needs before it can read what the
        file holds, and a file written here describes them from :data:`~xrdroot.winfo.INFOS`
        in the first place - so there is nothing to load that is not already known, and a
        file from elsewhere is described by the reader that opens it.
        """
        return

    def _bare_ntuple(self, name: str) -> _MiniResult:
        """The anchor of a bare file, after the name it says it holds."""
        head = self._raw.GetFileSize()
        begin = 19 + RNTupleAnchor.SIZE
        text = self._read(begin, 1)
        length = text[0]
        found = self._read(begin + 1, length).decode()
        if found != name:
            return _MiniResult(error=(
                f"expected RNTuple named '{name}' but instead found '{found}' in file "
                f"'{self._raw.GetUrl()}'"))
        offset = begin + 1 + length
        if offset + RNTupleAnchor.SIZE + 8 > head:
            raise RException(f"{self._raw.GetUrl()} ends before its anchor does")
        record = self._read(offset, RNTupleAnchor.SIZE + 8)
        return _MiniResult(RNTupleAnchor.parse(record, name))

    def _proper_ntuple(self, path: str) -> _MiniResult:
        """The anchor of an RNTuple in a ROOT file, by its path inside the file."""
        wanted = path[1:] if path.startswith("/") else path
        tail, _, leaf = wanted.rpartition("/")
        begin, nbytes_name, _, _ = _file_header(self._raw)
        found = _directory_record(self._raw, begin + nbytes_name)
        if found is None:
            raise RException(f"{self._raw.GetUrl()} has no key list to read")
        return self._walk(self._raw, *found, tail, leaf)

    def _walk(self, source: Any, seek: int, nbytes: int, tail: str, leaf: str) -> _MiniResult:
        """``tail`` of directories down from the top, then the RNTuple called ``leaf``."""
        for directory in [each for each in tail.split("/") if each]:
            key = self._find(source, seek, nbytes, directory, DIRECTORY_CLASSES)
            if key is None:
                return _MiniResult(error=(
                    f"no directory named '{directory}' in file '{self._raw.GetUrl()}'"))
            record = _directory_record(source, key.seek_key + key.keylen)
            if record is None:
                return _MiniResult(error=(
                    f"the directory '{directory}' in file '{self._raw.GetUrl()}' has no keys"))
            seek, nbytes = record
        key = self._find(source, seek, nbytes, leaf, ("ROOT::RNTuple",))
        if key is None:
            return _MiniResult(error=(
                f"no RNTuple named '{leaf}' in file '{self._raw.GetUrl()}'"))
        return self._anchor_at(key.seek_key + key.keylen, key.nbytes - key.keylen, key.objlen)

    def _find(
        self, source: Any, seek: int, nbytes: int, name: str, classes: tuple[str, ...]
    ) -> _MiniKey | None:
        """The key of a directory's list that is called ``name``, of one of ``classes``."""
        for key in _keys(source, seek, nbytes):
            if key.name == name and key.classname in classes:
                return key
        return None

    def _anchor_at(self, offset: int, comp_size: int, uncomp_len: int) -> _MiniResult:
        """The anchor in the bytes at ``offset``, decompressed when the key squeezed it."""
        raw = _read(self._raw, offset, comp_size)
        if comp_size == uncomp_len:
            whole = raw
        else:
            filled = bytearray(uncomp_len)
            RNTupleDecompressor.Unzip(raw, comp_size, uncomp_len, filled)
            whole = bytes(filled)
        if len(whole) < RNTupleAnchor.SIZE + 8:
            return _MiniResult(
                error=f"invalid anchor size: {uncomp_len} < {RNTupleAnchor.SIZE + 8}"
            )
        anchor = RNTupleAnchor.parse(whole, "RNTuple")
        self._max_key = anchor.GetMaxKeySize()
        return _MiniResult(anchor)
