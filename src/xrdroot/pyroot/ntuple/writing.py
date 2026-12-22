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
from .model import REntry, RException, RNTupleModel, _location, _RValueError, _valid_name

__all__ = ["RNTupleWriteOptions", "RNTupleWriter", "RNTupleParallelWriter", "RNTupleFillContext",
           "RNTupleFillStatus"]

#: How many entries a writer gathers before it hands them to the file.
BATCH = 8192


class RNTupleWriteOptions:
    """``RNTupleWriteOptions``: compression, and how large clusters and pages grow."""

    class EImplicitMT:
        """Implicit multi-threading setting for buffered RNTuple writing."""

        kOff = 0
        kDefault = 1
        kOn = 2

    def __init__(self) -> None:
        self._compression = 505
        self._cluster = 128 << 20
        self._page = 1 << 20
        self._initial_page = 256
        self._page_buffer_budget = 0
        self._buffered_write = True
        self._imt = self.EImplicitMT.kDefault
        self._checksums = True
        self._merge_pages = True

    def SetCompression(self, setting: Any, level: Any = None) -> None:
        self._compression = int(setting) if level is None else 100 * int(setting) + int(level)

    def GetCompression(self) -> int:
        return self._compression

    def SetApproxZippedClusterSize(self, size: Any) -> None:
        self._cluster = int(size)

    def GetApproxZippedClusterSize(self) -> int:
        return self._cluster

    def SetMaxUnzippedPageSize(self, size: Any) -> None:
        self._page = int(size)

    def GetMaxUnzippedPageSize(self) -> int:
        return self._page

    def SetInitialUnzippedPageSize(self, size: Any) -> None:
        self._initial_page = int(size)

    def GetInitialUnzippedPageSize(self) -> int:
        return self._initial_page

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
    if kind is not None and kind.atomic:
        return held.load()
    if kind is not None and (kind.choices or kind.nullable):
        return _selected_value(held, kind)
    if isinstance(held, RFieldPtr):
        return _pointed_value(held)
    if isinstance(held, (Cell, AttrRef, ItemRef)):
        return _snapshot(held.value, kind)
    return _aggregate(held, kind)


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
    value = held.value if isinstance(held, RFieldPtr) else held
    if value is None:
        return None
    if kind.item is not None:
        return _member(value, kind.item)
    index, item = value
    if not 0 <= index < len(kind.choices):
        raise ValueError(f"Invalid alternative {index!r} for {kind.cxx}.")
    return index, _member(item, kind.choices[index])


def _items(held: Any, kind: FieldType | None) -> list[Any]:
    """A container's items as the collection field's writer takes them: a map's each a key
    with its value, a vector of a class's each the members of its object."""
    if isinstance(held, _Map):
        return [(_item(pair.first), _item(pair.second)) for pair in cast(Any, held)]
    if kind is not None and kind.item is not None:
        return [_member(each, kind.item) for each in cast(Any, held)]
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
    return value if kind.bits else kind.value(value)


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


class _Batch:
    """Entries gathered, a list of values per field, until they go to the file."""

    def __init__(self, names: list[str], kinds: dict[str, FieldType]) -> None:
        self._names, self._kinds = names, kinds
        self.columns: dict[str, list[Any]] = {name: [] for name in names}
        self.size = 0

    def add(self, entry: REntry) -> int:
        """One entry's values; the bytes they take, as ``Fill`` reports them."""
        values = entry.values()
        taken = 0
        for name in self._names:
            kind = self._kinds[name]
            value = _snapshot(values[name], kind)
            self.columns[name].append(value)
            taken += _bytes(value, kind)
        self.size += 1
        return taken

    def take(self) -> tuple[dict[str, list[Any]], int]:
        """The entries gathered, and how many; the batch is empty again."""
        taken = self.columns, self.size
        self.columns, self.size = {name: [] for name in self._names}, 0
        return taken


class _Sink:
    """The RNTuple being written, the lock fills share, and the file opened for it, if one was."""

    def __init__(self, model: RNTupleModel, name: Any, place: Any, options: Any) -> None:
        options = options if isinstance(options, RNTupleWriteOptions) else RNTupleWriteOptions()
        _location(name, place)
        _valid_name(str(name), "RNTuple")
        if model._registered:
            raise RException(
                "cannot create an RNTupleWriter from a model with registered subfields"
            )
        directory, self.file = _directory(place, options)
        model.Freeze()
        specs = {field: made.kind().spec for field, made in model.fields().items()}
        sizes = {"cluster_size": max(options.GetApproxZippedClusterSize(), 1),
                 "page_size": max(options.GetMaxUnzippedPageSize(), 1)}  # fmt: skip
        #: How many bytes, unzipped, make a cluster full enough for a fill to say flush it.
        self.cluster_bytes = sizes["cluster_size"]
        self.ntuple = directory.rntuple(
            str(name), specs, description=model.GetDescription(), allow_empty=True,
            page_checksums=options.GetEnablePageChecksums(),
            merge_pages=options.GetEnableSamePageMerging(), **sizes,
        )
        for projected, (kind, source) in model._projected.items():
            self.ntuple.project(projected, kind, source)
        self.lock = threading.Lock()
        self.names = list(specs)
        from .streaming import descriptions

        self.infos = descriptions((key, field.kind()) for key, field in model.fields().items())
        self._closed = False
        #: What a file that is sent on somewhere does once a dataset in it is whole.
        self.committed: Any = getattr(place, "DatasetCommitted", None)

    @property
    def closed(self) -> bool:
        """Whether the RNTuple can take any more entries: the writer let it go, or the file
        it is in was closed by whoever opened it."""
        return self._closed or bool(self.ntuple.closed)

    def commit(self, taken: tuple[dict[str, list[Any]], int], cluster: bool = False) -> None:
        """Entries joining the RNTuple, whole, after those any other thread is adding - and,
        with ``cluster``, the cluster they are in ended there, as ``CommitCluster`` ends one."""
        columns, count = taken
        with self.lock:
            if count:
                self.ntuple.extend(columns or [{}] * count)
            if cluster:
                self.ntuple.commit_cluster()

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


def _directory(place: Any, options: RNTupleWriteOptions) -> tuple[Any, Any]:
    """Where the RNTuple goes, and the file to close after it if the writer made one."""
    if isinstance(place, str) or hasattr(place, "__fspath__"):
        from ...writer import create

        made = create(str(place), **options.file_options())
        return made, made
    writable = getattr(place, "_writable", None)
    found = writable() if callable(writable) else place
    if found is None or not hasattr(found, "rntuple"):
        raise _RValueError(
            f"{place!r} is not writable. The file is not open for writing. "
            "Open it with RECREATE, CREATE or UPDATE."
        )
    return found, None


#: The writers not yet let go, which the end of the program finishes as ROOT's would be.
_WRITING: weakref.WeakSet[Any] = weakref.WeakSet()


@atexit.register
def _finish_all() -> None:
    for writer in list(_WRITING):
        writer._let_go()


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

    def GetModel(self) -> RNTupleModel:
        return self._model

    def CreateEntry(self) -> REntry:
        return self._model.CreateEntry()

    def CreateRawPtrWriteEntry(self) -> REntry:
        return self._model.CreateRawPtrWriteEntry()

    def Fill(self, entry: REntry | None = None) -> int:
        """``Fill``: the entry's values - the default entry's when none is given - added."""
        return self._add(self._model.GetDefaultEntry() if entry is None else entry)

    def FillNoFlush(self, entry: REntry, status: RNTupleFillStatus) -> None:
        """``FillNoFlush(entry, status)``: the entry added, and ``status`` told how full the
        cluster is - the caller flushes it, ``FlushColumns`` then ``FlushCluster``, when it
        chooses to."""
        taken = self._add(entry)
        status._entries, status._unzipped, status._last = self._since, self._unzipped, taken
        status._flush = self._unzipped >= self._sink.cluster_bytes

    def _add(self, entry: REntry) -> int:
        """One entry gathered, counted towards its cluster, and the bytes it took; the batch is
        handed on whole when it grows large, which does not end the cluster."""
        self._model._check_entry(entry)
        from .streaming import CURRENT

        before = CURRENT.set(self._sink.infos)
        try:
            taken = self._batch.add(entry)
        finally:
            CURRENT.reset(before)
        self._since += 1
        self._unzipped += taken
        if self._batch.size >= BATCH:
            self._flush()
        return taken

    def FlushCluster(self) -> None:
        """``FlushCluster``: the entries gathered so far handed to the file, as a cluster -
        ``ntpl017_shared_reader`` commits one every hundred entries, and has ten."""
        self._flush(cluster=True)
        self._since, self._unzipped = 0, 0

    CommitCluster = FlushCluster

    def _flush(self, cluster: bool = False) -> None:
        """The flush itself, private so that letting a closed writer go still works: the batch
        handed on, and with ``cluster`` the cluster it is in ended."""
        self._sink.commit(self._batch.take(), cluster)

    def FlushColumns(self) -> None:
        """``FlushColumns``: entries are kept whole until their cluster is handed on."""


class RNTupleWriter(Guarded, _Filling):
    """``ROOT::RNTupleWriter``: entries filled into an RNTuple of a new file or an open one.

    It is also a context manager, as ROOT's Python layer makes it: the end of
    the ``with`` block writes the rest and closes the file, and the writer is
    refused from then on (see :mod:`.context`).
    """

    CONTEXT_NAME = "RNTupleWriter"

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        super().__init__(model, sink)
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

    def CreateAttributeSet(self, model: Any, name: Any) -> Any:
        """``CreateAttributeSet(model, name)``: an attribute set of this RNTuple, its values
        those of ``model``'s fields, given to ranges of entries (see :mod:`.attributes`)."""
        from .attributes import RNTupleAttrSetWriter

        return RNTupleAttrSetWriter(self, model, str(name))

    def CloseAttributeSet(self, attributes: Any) -> None:
        """``CloseAttributeSet(set)``: no more ranges; the set is written with the RNTuple."""
        attributes._closed = True

    def CommitDataset(self) -> None:
        """``CommitDataset()``: finalise all clusters and close the dataset."""
        self._let_go()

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
            self._sink.close()

    def __del__(self) -> None:
        if hasattr(self, "_sink"):
            self._let_go()


class RPageSinkFile:
    """Initialise a file from a model, including a schema with no rows."""

    def __init__(self, name: str, path: str, options: Any = None) -> None:
        self._name, self._path, self._options = name, path, options
        self._writer: RNTupleWriter | None = None

    def Init(self, model: RNTupleModel) -> None:
        if self._writer is not None:
            raise RException("This RNTuple page sink is already initialised.")
        self._writer = RNTupleWriter.Recreate(model, self._name, self._path, self._options)

    def CommitClusterGroup(self) -> None:
        if self._writer is None:
            raise RException("Initialise this page sink before committing a cluster group.")
        self._writer.FlushCluster()

    def CommitDataset(self) -> None:
        if self._writer is not None:
            self._writer.CommitDataset()
            self._writer = None

    _destruct = CommitDataset


class RNTupleFillContext(_Filling):
    """One thread's filling of a parallel writer's RNTuple, its clusters joined whole."""

    def __init__(self, model: RNTupleModel, sink: _Sink) -> None:
        super().__init__(model, sink)
        self._staging = False
        self._staged: list[tuple[dict[str, list[Any]], int]] = []

    def EnableStagedClusterCommitting(self, enabled: Any = True) -> None:
        """Clusters are kept back, once flushed, until :meth:`CommitStagedClusters`."""
        self._staging = bool(enabled)

    def IsStagedClusterCommittingEnabled(self) -> bool:
        return self._staging

    def _flush(self, cluster: bool = False) -> None:
        """A staging context keeps its entries until a cluster is flushed, and then keeps the
        cluster back: what it gathers goes to the file only when it commits."""
        if not self._staging:
            super()._flush(cluster)
        elif cluster and self._batch.size:
            self._staged.append(self._batch.take())

    def CommitStagedClusters(self) -> None:
        """The clusters kept back joining the RNTuple, each a cluster, in the order they were
        flushed."""
        for staged in self._staged:
            self._sink.commit(staged, cluster=True)
        self._staged.clear()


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

    @staticmethod
    def Recreate(
        model: RNTupleModel, name: Any, path: Any, options: Any = None
    ) -> RNTupleParallelWriter:
        return RNTupleParallelWriter(model, _Sink(model, name, str(path), options))

    @staticmethod
    def Append(
        model: RNTupleModel, name: Any, file: Any, options: Any = None
    ) -> RNTupleParallelWriter:
        return RNTupleParallelWriter(model, _Sink(model, name, file, options))

    def CreateFillContext(self) -> RNTupleFillContext:
        """A fill context for one thread: its own entries, its own clusters."""
        made = RNTupleFillContext(self._model, self._sink)
        with self._lock:
            self._contexts.append(made)
        return made

    def GetModel(self) -> RNTupleModel:
        return self._model

    def get(self) -> RNTupleParallelWriter:
        return self

    def reset(self) -> None:
        """The writer let go: every context's entries written, staged ones too, the file closed."""
        self._let_go()

    def _let_go(self) -> None:
        if self._sink.closed:
            return
        for context in self._contexts:
            context.FlushCluster()
            context.CommitStagedClusters()
        self._sink.close()

    def __del__(self) -> None:
        if hasattr(self, "_sink"):
            self._let_go()
