"""The container: a ROOT file, its keys, and the directories they sit in.

A ROOT file is a header, then a chain of records each introduced by a key
saying what class it holds, how long it is, and where its payload starts. A
directory is nothing more than a list of those keys. That is all this module
knows, and it is enough to find a tree in a file on the other side of the
world for the cost of three reads.
"""

from __future__ import annotations

import atexit
import contextlib
import datetime
import itertools
import os
import struct
import weakref
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, cast

from .buffer import Buffer, as_datetime
from .compression import HEADER, decompress
from .errors import FormatError, UnsupportedFeatureError
from .streaming import Stream, vector_read
from .transport import mirrored, parse

if TYPE_CHECKING:
    from collections.abc import Callable

    from xrdclient.config import Config

__all__ = ["Key", "Directory", "ROOTFile", "open_root"]

MAGIC = b"root"
#: Enough for a header and the longest sensible class, name and title.
KEY_WINDOW = 1024
#: Every file opened in this process and not yet collected, by the order it
#: was opened in: what ``gROOT.files`` lists beside the files it opened itself.
#: Weakly, so that a file nobody holds is still closed by being forgotten.
OPENED: weakref.WeakValueDictionary[int, ROOTFile] = weakref.WeakValueDictionary()
#: Where the next file opened goes in :data:`OPENED`.
_ORDER = itertools.count()


#: How many bytes of a remote file one mirror copy may hold: a dataset file is
#: worth a copy however big it is, and whatever opens the file reads the remote
#: one rather than refuse to open a bigger file at all.
MIRROR_LIMIT = 1 << 32

#: How much of a remote file is read at a time while its copy is being made.
MIRROR_STEP = 1 << 20


class Reopener:
    """How to get another handle on the same file, in another process.

    A plain function would do but for pickling: a dataset handed to a worker
    started with ``spawn`` travels as bytes, and a closure does not.
    """

    __slots__ = ("target", "config")

    def __init__(self, target: Any, config: Config | None) -> None:
        self.target = target
        self.config = config

    def __call__(self) -> IO[bytes]:
        mirror = mirrored(self.target)
        if mirror is not None and mirror.is_file():
            return open(mirror, "rb")
        url = parse(self.target)
        if url.is_local:
            return open(url.path, "rb")
        from xrdclient.io import open_url

        handle = open_url(url, "rb", config=self.config)
        return handle if mirror is None else _kept(handle, mirror)


def _kept(handle: IO[bytes], mirror: Path) -> IO[bytes]:
    """``handle``'s file copied into the mirror and opened there - or ``handle``
    itself, where the copy cannot be made: the mirror is a convenience, and a
    file it cannot hand over locally is still read remotely.

    The copy is made beside its own place and moved over it whole, so a reader
    that comes while another is copying finds either no file or all of one.
    """
    made: Path | None = None
    try:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(0)
        if size > MIRROR_LIMIT:
            return handle
        mirror.parent.mkdir(parents=True, exist_ok=True)
        made = mirror.with_name(f"{mirror.name}.{os.getpid()}.tmp")
        with open(made, "wb") as kept:
            while True:
                chunk = handle.read(MIRROR_STEP)
                if not chunk:
                    break
                kept.write(chunk)
        made.replace(mirror)
        made = None
    except OSError:
        if made is not None:
            with contextlib.suppress(OSError):
                made.unlink(missing_ok=True)
        return handle
    handle.close()
    return open(mirror, "rb")


#: How many read-ahead windows one source keeps: 16 MB of a file at a time.
WINDOWS_KEPT = 4


#: The remote files open now that nobody else will close.
_REMOTE: weakref.WeakSet[Source] = weakref.WeakSet()


def _closed_at_exit(source: Source) -> None:
    """Have a remote file closed as the program ends, if it is still open then.

    Left to its finaliser it is closed once the client has hung up on every server, and
    connects again only to say so - on a thread an interpreter that is going can no longer
    start, which is waited for for ever. The hook is registered at the first remote file, so
    after the client's own, and hooks run last first.
    """
    if not _REMOTE:
        atexit.unregister(_close_remote)
        atexit.register(_close_remote)
    _REMOTE.add(source)


def _close_remote() -> None:
    for source in list(_REMOTE):
        if source._pid == os.getpid():  # a process forked off leaves its parent's files open
            # Each on its own: one whose server has gone raises, and the rest would be left
            # to their finalisers, which is what this is here to prevent. The program is over,
            # and nobody is left to be told.
            with contextlib.suppress(Exception):
                source.close()


class Source:
    """Random access to the bytes of a file, wherever they are.

    Anything with ``seek`` and ``read`` will do, which is what makes a remote
    tree the same code as a local one: the XRootD, HTTP and S3 file objects
    all have both.

    A file opened from a URL knows how to open itself again, which is what
    makes a tree readable from several processes: see :meth:`_adopt`.
    """

    __slots__ = (
        "handle",
        "name",
        "owned",
        "info",
        "companions",
        "_streamers",
        "_wholes",
        "_layouts",
        "_pid",
        "_reopen",
        "_inherited",
        "_windows",
        "_window_order",
        "_stream",
        "__weakref__",
    )

    def __init__(
        self, handle: IO[bytes], name: str, owned: bool, reopen: Reopener | None = None
    ) -> None:
        self.handle = handle
        self.name = name
        self.owned = owned
        #: Where the file keeps the description of its own classes.
        self.info: tuple[int, int] = (0, 0)
        #: Windows of the file kept for the branches that share this source, oldest first.
        self._windows: dict[int, bytes] = {}
        self._window_order: list[int] = []
        #: Other files opened on this one's behalf - the files its trees'
        #: friends are in - which close when it does.
        self.companions: list[Any] = []
        self._streamers: dict[str, Any] | None = None
        #: How an object of each class standing alone in a key reads, worked out once.
        self._wholes: dict[tuple[str, int | None], Any] = {}
        #: Every description of every class the file records, read once: a merged file can give
        #: one class several, and only the record itself says which of them its bytes follow.
        self._layouts: dict[str, Any] | None = None
        self._pid = os.getpid()
        self._reopen = reopen
        self._inherited: IO[bytes] | None = None
        #: The baskets being fetched ahead of a loop, once one has been asked for.
        self._stream: Stream | None = None
        if owned and "://" in name:
            _closed_at_exit(self)

    @classmethod
    def opening(
        cls, opener: Callable[[], IO[bytes]], name: str, reopen: Reopener | None = None
    ) -> Source:
        """Open ``name`` through ``opener``, with this source older than the handle it wraps.

        Python finalises the objects of a cyclic garbage collection in allocation order.
        A source made around a handle that already exists is asked to close after the
        handle's own finaliser has run, which warns ``unclosed file`` in whichever test
        triggers the collection; a source allocated first closes its handle first.
        """
        made = cls.__new__(cls)
        cls.__init__(made, cast(IO[bytes], None), name, True, reopen)
        made.handle = opener()
        return made

    def __del__(self) -> None:
        """Close the handle this object opened, so a file nobody closed is still no leak.

        A frame reads the files it was built from long after the test that built one has ended, and
        nothing closes them: Python's finaliser of an open file is a ``ResourceWarning``, which a
        suite that turns warnings into errors reports in whichever test happens to be running when
        the collection answers - Python 3.13 finalises in a different order, so it showed there
        first. A handle inherited across a fork is the parent's and is left alone, as ``_adopt``
        says.
        """
        handle = getattr(self, "handle", None)
        self._stop_streaming()
        if self.owned and handle is not None and handle is not self._inherited:
            handle.close()

    def streamers(self) -> dict[str, Any]:
        """What the file says its classes look like, read once and kept.

        Only a branch of split C++ members ever asks, so a tree of plain
        numbers never pays for this read.
        """
        if self._streamers is None:
            from .streamers import read_streamers

            self._streamers = read_streamers(self)
        return self._streamers

    def layouts(self) -> dict[str, Any]:
        """Every description the file records of each class, read once and kept.

        A file ROOT's ``hadd`` wrote can describe one class several ways - each input's own
        streamer information is copied across - so how a record's bytes are laid out is a
        question only the record's own version word answers, and a class with one description
        has nothing to answer.
        """
        if self._layouts is None:
            from .streamers import read_layouts

            self._layouts = read_layouts(self)
        return self._layouts

    def whole(self, classname: str, version: int | None = None) -> Any:
        """How an object of ``classname`` standing alone in a key reads: worked out from the
        file's description of the class once, and kept with that description.

        Working the plan out costs several times what reading one object by it does, and
        a file of ten thousand histograms asks for the same plan ten thousand times.

        ``version`` is the one the record says it was written by, which a merged file needs:
        ROOT's ``hadd`` copies every input's streamer information, so one file can describe a
        class several ways and only the record itself says which of them its bytes follow.
        """
        found = self._wholes.get((classname, version))
        if found is None:
            from .interp import whole_object

            found = self._wholes[(classname, version)] = whole_object(
                classname, weakref.proxy(self), version
            )
        return found

    def _adopt(self) -> None:
        """Open the file again, because this process is not the one that did.

        A PyTorch worker is a fork of the process that opened the file, and
        two processes seeking and reading one handle read over each other's
        shoulders: whoever seeks last decides where the other one's ``read``
        lands. So the first read in a child opens its own handle, and leaves
        the inherited one alone rather than closing it - the descriptor is
        the parent's, and closing this copy of a session would write a
        ``kXR_endsess`` the parent never asked for.
        """
        if self._reopen is None:
            raise UnsupportedFeatureError(
                f"{self.name} was opened from a file object, and this process inherited it by "
                f"forking rather than opening it: reads from both would land in the wrong "
                f"places. Open the file from its URL, or inside the worker, or read with "
                f"workers=0"
            )
        self._inherited = self.handle
        self._stream = None  # its threads are the parent's, and did not come across
        self.handle = self._reopen()
        self._pid = os.getpid()

    def __getstate__(self) -> dict[str, Any]:
        """Everything but the handle, which belongs to the process that opened it."""
        if self._reopen is None:
            raise UnsupportedFeatureError(
                f"{self.name} was opened from a file object, which cannot be sent to another "
                f"process; open it from its URL to read it in one"
            )
        return {"name": self.name, "reopen": self._reopen, "info": self.info}

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Arrive in the other process with the file already open."""
        reopen = state["reopen"]
        self.__init__(reopen(), state["name"], owned=True, reopen=reopen)  # type: ignore[misc]
        self.info = state["info"]

    def window(self, offset: int, size: int, span: int) -> bytes:
        """``size`` bytes from ``offset``, out of an aligned window of ``span`` bytes kept here.

        Every branch of a tree reads a window of its own today, and a tree's flushes interleave
        the branches' baskets - so forty branches read the same megabytes forty times: 41 MB out
        of a 3 MB file, measured. One window, aligned so that every branch's request falls inside
        it, turns that into one read of the file's neighbourhood per window.
        """
        start = (offset // span) * span
        stop = min(start + span, self._length())
        if offset + size > stop:  # it straddles two windows: read the bytes it asks for
            return self.read(offset, size)
        kept = self._windows.get(start)
        if kept is None:
            kept = self.read(start, stop - start)
            self._keep(start, kept)
        return kept[offset - start : offset - start + size]

    def _length(self) -> int:
        """How many bytes the file holds, as its own end says."""
        here = self.handle.tell()
        self.handle.seek(0, 2)
        total = self.handle.tell()
        self.handle.seek(here)
        return int(total)

    def _keep(self, start: int, data: bytes) -> None:
        """Keep one window, forgetting the oldest once a few are held."""
        self._windows[start] = data
        self._window_order.append(start)
        while len(self._window_order) > WINDOWS_KEPT:
            self._windows.pop(self._window_order.pop(0), None)

    def read(self, offset: int, size: int) -> bytes:
        if self._pid != os.getpid():
            self._adopt()
        self.handle.seek(offset)
        data = self.handle.read(size)
        if len(data) != size:
            raise FormatError(
                f"{self.name} ends at {offset + len(data)}, where {size} bytes were expected "
                f"from {offset}: the file is truncated"
            )
        return data

    def stream(self) -> Stream | None:
        """What fetches this file's baskets ahead of a loop over them, for a file on a
        network that can be opened again and read in vectors; ``None`` for any other."""
        if self._stream is None and self._pid == os.getpid() and "://" in str(self.name):
            from .tree import Basket

            self._stream = Stream.over(self.handle, self._reopen, Basket.parsed)
        return self._stream

    def vector(self) -> Callable[[list[tuple[int, int]]], list[bytes]] | None:
        """How several places of this file are read in one request, for a file on a network
        that can be: an RNTuple asks for a column's next pages with it. ``None`` for a file
        on a disk, whose reads are not worth gathering."""
        if self._pid != os.getpid():
            self._adopt()
        return vector_read(self.handle) if "://" in str(self.name) else None

    def _stop_streaming(self) -> None:
        stream, self._stream = getattr(self, "_stream", None), None
        if stream is not None:
            stream.close()

    def close(self) -> None:
        """Close this file and what was opened for it - its own handle even if one of those
        will not close, since nothing else would come back for it but the finaliser."""
        try:
            self._stop_streaming()
            for companion in self.companions:
                companion.close()
            self.companions.clear()
        finally:
            if self.owned:
                self.handle.close()


def _known_block(tag: bytes, method: int) -> bool:
    """Whether ROOT knows this block tag with this method."""
    return (
        (tag in (b"ZL", b"CS") and method == 8)
        or (tag == b"XZ" and method == 0)
        or tag == b"L4"
        or (tag == b"ZS" and method == 1)
    )


def _block_lengths(head: bytes) -> tuple[int, int]:
    """The source and target lengths a nine-byte block header carries."""
    source = HEADER + (head[3] | head[4] << 8 | head[5] << 16)
    target = head[6] | head[7] << 8 | head[8] << 16
    return source, target


def _check_block_header(head: bytes, remaining: int, left: int) -> tuple[int, int]:
    """One ROOT block header's ``(source length, target length)``, refused if it cannot fit."""
    if len(head) < HEADER:
        raise FormatError("a compressed key ends before its block header is whole")
    tag = head[:2]
    method = head[2]
    if not _known_block(tag, method):
        raise FormatError(f"the compressed key's block header names {tag!r} with method {method}")
    source, target = _block_lengths(head)
    if source > remaining or target > left:
        raise FormatError("the compressed key's block header says more bytes than the key holds")
    return source, target


def _check_key_blocks(raw: bytes, objlen: int) -> None:
    """Refuse a compressed key whose block headers cannot add up, as ``TKey::UnzipBuffer`` does."""
    pos = 0
    left = objlen
    while len(raw) - pos >= HEADER:
        source, target = _check_block_header(raw[pos : pos + HEADER], len(raw) - pos, left)
        pos += source
        left -= target
        if left == 0:
            return
    raise FormatError("the compressed key's blocks end before the object is whole")


class Key:
    """The label in front of every record in a ROOT file.

        >>> key.classname, key.name, key.nbytes    # doctest: +SKIP
        ('TTree', 'events', 4711)

    The payload begins ``keylen`` bytes after :attr:`seek_key` and is
    compressed exactly when it is shorter than :attr:`objlen`.
    """

    __slots__ = (
        "nbytes",
        "version",
        "objlen",
        "datime",
        "keylen",
        "cycle",
        "seek_key",
        "seek_pdir",
        "classname",
        "name",
        "title",
    )

    def __init__(self, buf: Buffer) -> None:
        self.nbytes = buf.i32()
        self.version = buf.u16()
        self.objlen = buf.i32()
        self.datime = buf.u32()
        self.keylen = buf.i16()
        self.cycle = buf.i16()
        big = self.version > 1000
        self.seek_key = buf.i64() if big else buf.i32()
        self.seek_pdir = buf.i64() if big else buf.i32()
        self.classname = buf.string()
        self.name = buf.string()
        self.title = buf.string()

    def __repr__(self) -> str:
        return f"<Key {self.name!r};{self.cycle} of class {self.classname}>"

    @property
    def time(self) -> datetime.datetime:
        """When this record was written, out of ROOT's packed date word."""
        return as_datetime(self.datime)

    @property
    def compressed(self) -> bool:
        return self.objlen != self.nbytes - self.keylen

    def payload(self, source: Source) -> bytes:
        """The object this key introduces, decompressed if it needs to be."""
        raw = source.read(self.seek_key + self.keylen, self.nbytes - self.keylen)
        if not self.compressed:
            return raw
        _check_key_blocks(raw, self.objlen)
        return decompress(raw, self.objlen)

    def buffer(self, source: Source) -> Buffer:
        """The payload as a cursor, counting from where ROOT counts from."""
        return Buffer(self.payload(source), self.keylen)


def read_keys(source: Source, seek: int, nbytes: int) -> list[Key]:
    """The key list a directory keeps, at the place the directory says."""
    buf = Buffer(source.read(seek, nbytes))
    Key(buf)  # the list is itself a record, introduced by its own key
    return [Key(buf) for _ in range(buf.i32())]


class Directory:
    """A mapping from name to whatever that name holds.

        >>> list(directory)                        # doctest: +SKIP
        ['events', 'histograms']
        >>> directory["events"]                    # doctest: +SKIP
        <TTree 'events' with 100 entries and 4 branches>

    Names are the plain ones. A file that has kept several cycles of the same
    name gives up the newest, and an older one is still reachable by asking
    for ``"events;1"`` outright.
    """

    __slots__ = ("_source", "_keys", "path", "_index")

    def __init__(self, source: Source, keys: list[Key], path: str = "") -> None:
        self._source = source
        self._keys = keys
        self.path = path
        #: The keys by name - see :meth:`_named` - with the list they index and its length.
        self._index: tuple[list[Key], int, dict[str, list[Key]]] | None = None

    def __repr__(self) -> str:
        return f"<Directory {self.path or '/'} with {len(self._keys)} keys>"

    def _repr_html_(self) -> str:
        """A notebook's table of every key: name, cycle, class and title, none read."""
        from .notebook import directory_table

        return directory_table(repr(self).strip("<>"), self._keys)

    def _key(self, name: str) -> Key:
        wanted, _, cycle = name.partition(";")
        found = None
        for key in self._named(wanted):
            if cycle:
                if str(key.cycle) == cycle:
                    return key
            elif found is None or key.cycle > found.cycle:
                found = key
        if found is None:
            raise KeyError(f"{name!r} is not in {self.path or '/'}; there is {', '.join(self)}")
        return found

    def _named(self, name: str) -> list[Key]:
        """Every key of ``name``, in the order written.

        A file of ten thousand histograms read a name at a time took a pass over all of
        its keys for each, a time growing with the square of the keys. The index is made
        again whenever the list was replaced or grew - an update appends to it.
        """
        index = self._index
        if index is None or index[0] is not self._keys or index[1] != len(self._keys):
            made: dict[str, list[Key]] = {}
            for key in self._keys:
                made.setdefault(key.name, []).append(key)
            index = self._index = (self._keys, len(self._keys), made)
        return index[2].get(name, [])

    def key(self, name: str) -> Key:
        """The key ``name`` is read through - the newest cycle, or ``"name;2"``'s.

        What a listing wants: the class, title, cycle and sizes of a record,
        without reading the record itself.
        """
        head, slash, rest = name.partition("/")
        if slash:
            directory = self[head]
            if not isinstance(directory, Directory):
                raise KeyError(f"{head!r} is not a directory")
            found: Key = directory.key(rest)
            return found
        return self._key(name)

    def all_keys(self) -> list[Key]:
        """Every key here, every cycle of every name, in the order written."""
        return list(self._keys)

    def keys(self) -> list[str]:
        """Every name here, newest cycle only, in the order they were written."""
        seen: dict[str, None] = {}
        for key in self._keys:
            seen[key.name] = None
        return list(seen)

    def classnames(self) -> dict[str, str]:
        """What each name is, without reading any of them.

        The first thing to try when something will not open: it says whether
        a name is a ``TTree`` this reader knows or an object it does not.
        """
        return {key.name: key.classname for key in self._keys}

    def __iter__(self) -> Any:
        return iter(self.keys())

    def __len__(self) -> int:
        return len(self.keys())

    def __contains__(self, name: object) -> bool:
        try:
            self.key(str(name))
        except KeyError:
            return False
        return True

    def __getitem__(self, name: str) -> Any:
        head, slash, rest = name.partition("/")
        if slash:
            return self[head][rest]
        return self._read(self._key(head))

    def get(self, name: str, default: Any = None) -> Any:
        try:
            return self[name]
        except KeyError:
            return default

    def _read(self, key: Key) -> Any:
        if key.classname in ("TDirectory", "TDirectoryFile", "ROOT::RNTuple"):
            return self._container(key)
        from .objects import TREE_CLASSES, read_tree

        if key.classname in TREE_CLASSES:
            tree = read_tree(key.buffer(self._source), self._source, key.name, key.classname)
            tree.path = f"{self.path}/{key.name}".lstrip("/")  # where a window opens it again
            return tree
        if key.classname == "RooWorkspace":  # a whole model graph, by RooFit's own streamers
            from .plugins import require

            return require("io.workspace", "RooWorkspace")(
                key.buffer(self._source), self._source.streamers()
            )
        if key.classname in ("RooArgSet", "RooArgList", "RooDataSet", "RooDataHist", "RooCategory"):
            from .plugins import require

            return require("io.roofit_object", "default")(
                key.buffer(self._source), self._source.streamers(), key.classname
            )
        return self._record(key)

    def record(self, name: str) -> Any:
        """The key's streamer record as a dictionary, before any class dresses it.

        RooFit datasets are read as live objects, so their member layout is gone:
        ``xrdroot diff`` asks for the record the streamer information describes
        when it compares two files key by key.
        """
        return self._record(self._key(name))

    def _record(self, key: Key) -> Any:
        """The key's streamer record as a dictionary, dressed if a Python class claims it."""
        from .interp import Refused

        column = self._source.whole(key.classname, _recorded_version(key, self._source))
        if isinstance(column, Refused):
            raise UnsupportedFeatureError(
                f"{key.name!r} is a {key.classname}, and this reader will not guess at "
                f"one: {column.reason}; ask the file what it holds with .classnames()"
            )
        buf = key.buffer(self._source)
        try:
            value = column.value(buf, buf.pos)
            over = buf.remaining
        except FormatError as why:
            raise UnsupportedFeatureError(
                f"{key.name!r} is a {key.classname} whose bytes are not laid out the way "
                f"this file describes the class ({why}), which a class that streams "
                f"itself its own way looks exactly like"
            ) from why
        if over:
            raise UnsupportedFeatureError(
                f"{key.name!r} is a {key.classname} that left {over} bytes over when it "
                f"was read the way this file describes the class, so it streams itself "
                f"its own way and reading it would be a guess"
            )
        from .kinds import dress

        return dress(key.classname, value)

    def _container(self, key: Key) -> Any:
        """A directory, or an RNTuple - ROOT 7's columnar format, in :mod:`.rntuple`."""
        if key.classname == "ROOT::RNTuple":
            from .rntuple import RNTuple

            return RNTuple.from_key(key, self._source)
        return self._subdirectory(key)

    def _subdirectory(self, key: Key) -> Directory:
        record = _directory_record(self._source, key.seek_key + key.keylen, empty=True)
        keys = read_keys(self._source, record["seek_keys"], record["nbytes_keys"]) if record else []
        return Directory(self._source, keys, f"{self.path}/{key.name}".lstrip("/"))

    def trees(self) -> list[str]:
        """The names here that are trees, which is usually the one you want."""
        from .objects import TREE_CLASSES

        return [key.name for key in self._keys if key.classname in TREE_CLASSES]

    def tree(self, name: str | None = None) -> Any:
        """The named tree, or the only one, so that a file with one just opens.

        >>> events = xrdroot.open_root(url).tree()   # doctest: +SKIP
        """
        if name is not None:
            return self[name]
        found = self.trees()
        if len(found) != 1:
            raise KeyError(
                f"{self.path or 'this file'} holds {len(found)} trees "
                f"({', '.join(found) or 'none'}): name the one you want"
            )
        return self[found[0]]


def _recorded_version(key: Key, source: Any) -> int | None:
    """The class version the record of ``key`` says it was written by, if it says one.

    ROOT puts the version word right after the byte count when a class streams its members
    through a ``TStreamerInfo``, and ``0`` followed by a checksum for one that does not
    version itself. A merged file can describe a class several ways, and this is the only
    place a record says which of them its bytes follow - so a class the file describes only
    once is not parsed at all: its one description is that class's, and a payload that is
    not ROOT's object header at all (a ``string`` key's own bytes, say) is never misread.
    """
    if len(source.layouts().get(key.classname, ())) < 2:
        return None
    buf = key.buffer(source)
    try:
        version, _end = buf.header()
    except FormatError:
        return None
    buf.pos = 0
    return version or None


def _directory_record(source: Source, seek: int, empty: bool = False) -> dict[str, int]:
    """The fixed part of a ``TDirectory``, which says where its keys live.

    A directory that was made and never written to has no key list at all:
    with ``empty``, that is no keys - an empty record - as ROOT reads it.
    """
    buf = Buffer(source.read(seek, 42))
    version = buf.u16()
    buf.u32(), buf.u32()  # written and modified, both in ROOT's packed form
    nbytes_keys, _nbytes_name = buf.i32(), buf.i32()
    big = version > 1000
    buf.i64() if big else buf.i32()  # this directory
    buf.i64() if big else buf.i32()  # its parent
    seek_keys = buf.i64() if big else buf.i32()
    if empty and seek_keys == 0 and nbytes_keys == 0:
        return {}
    if seek_keys <= 0 or nbytes_keys <= 0:
        raise FormatError("a directory in this file has no key list to read")
    return {"seek_keys": seek_keys, "nbytes_keys": nbytes_keys}


#: The front of every record's key: its length, version, unpacked length, date and key length.
RECORD_FRONT = struct.Struct(">ihiIh")
#: ``TFile::GetCompressionFactor`` stops this many bytes short of the file's end.
FACTOR_MARGIN = 100


def single(value: float) -> float:
    """``value`` as a ``Float_t`` holds it: ROOT sums a file's sizes in single precision."""
    return float(struct.unpack("f", struct.pack("f", value))[0])


def add_record(sizes: tuple[float, float], nbytes: int, unpacked: int) -> tuple[float, float]:
    """``sizes`` - stored and unpacked bytes - with one more record, in single precision."""
    return single(sizes[0] + nbytes), single(sizes[1] + unpacked)


def record_sizes(source: Source, begin: int, end: int) -> tuple[float, float]:
    """How many bytes the records from ``begin`` take, and would take unpacked, summed as
    ``TFile::GetCompressionFactor`` walks them: from ``begin`` itself, stepping over each
    gap by its negated length, and stopping :data:`FACTOR_MARGIN` bytes short of ``end``."""
    sizes = (single(begin), single(begin))
    at = begin
    while at < end - FACTOR_MARGIN:
        nbytes, _, objlen, _, keylen = RECORD_FRONT.unpack(source.read(at, RECORD_FRONT.size))
        if nbytes == 0:
            break
        if nbytes > 0:
            sizes = add_record(sizes, nbytes, keylen + (objlen or nbytes - keylen))
        at += abs(nbytes)
    return sizes


class ROOTFile(Directory):
    """An open ROOT file.

        >>> with xrdroot.open_root("root://host//store/data.root") as f:  # doctest: +SKIP
        ...     tree = f["events"]

    It is a :class:`Directory`, so the file itself is the top of the tree of
    names, and closing it closes whatever it was opened over.
    """

    __slots__ = ("version", "compression", "uuid", "_closed", "_extent", "__weakref__")

    def __init__(self, source: Source) -> None:
        header = source.read(0, 100)
        if not header.startswith(MAGIC):
            raise FormatError(
                f"{source.name} does not start with {MAGIC!r}: it is not a ROOT file "
                f"(a truncated download and an HTML error page both look like this)"
            )
        version, begin = struct.unpack_from(">ii", header, 4)
        wide = version >= 1000000
        form = ">qqiiiBiqi" if wide else ">iiiiiBiii"
        (end, _free, _nfree_bytes, _nfree, nbytes_name, _units, compression, info, ninfo) = (
            struct.unpack_from(form, header, 12)
        )
        self._extent = (begin, end)
        self.version = version % 1000000
        self.compression = compression
        source.info = (info, ninfo)
        record = _directory_record(source, begin + nbytes_name, empty=True)
        keys = read_keys(source, record["seek_keys"], record["nbytes_keys"]) if record else []
        super().__init__(source, keys)
        self._closed = False
        OPENED[next(_ORDER)] = self

    def __repr__(self) -> str:
        return f"<ROOTFile {self._source.name!r} written by ROOT {self.version}>"

    def compression_factor(self) -> float:
        """How much larger the records would be unpacked: ``TFile::GetCompressionFactor``."""
        stored, unpacked = record_sizes(self._source, *self._extent)
        return single(unpacked / stored)

    @property
    def end(self) -> int:
        """Where the last record ends, as the header says: the size of a file that was closed."""
        return int(self._extent[1])

    @property
    def name(self) -> str:
        """Where this file came from."""
        return self._source.name

    @property
    def closed(self) -> bool:
        """Has this file been closed - by :meth:`close`, or its handle by whoever owns it?"""
        return self._closed or bool(getattr(self._source.handle, "closed", False))

    def close(self) -> None:
        """Close the underlying file, if this object opened it."""
        self._closed = True
        self._source.close()

    def __enter__(self) -> ROOTFile:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def open_root(target: Any, *, config: Config | None = None) -> ROOTFile:
    """Open a ROOT file, wherever it is.

        >>> import xrdroot                                       # doctest: +SKIP
        >>> with xrdroot.open_root("root://host//store/x.root") as f:
        ...     print(f.keys())

    ``target`` is a URL of any scheme this library speaks, a local path, or an
    already-open binary file - a file object is used as it is and left open,
    on the principle that whoever opened it closes it.
    """
    if hasattr(target, "read") and hasattr(target, "seek"):
        return ROOTFile(Source(target, getattr(target, "name", "<file>"), owned=False))

    # The opener is kept, not just called: a worker process reading this tree
    # needs a handle of its own, and this is how it gets one.
    reopen = Reopener(target, config)
    source = Source.opening(reopen, str(target), reopen)
    try:
        return ROOTFile(source)
    except BaseException:
        source.close()  # a file that will not open should not leak the handle
        raise
