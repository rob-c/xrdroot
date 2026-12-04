"""A ROOT file opened for its RNTuples: the envelope a standalone read needs.

The whole of the format this module reads is what finding an RNTuple costs:
the file's header record, the top directory's record saying where its keys
live, and the keys themselves - a few hundred bytes at the front of the file,
which is the point over a network. Everything after that is the RNTuple's own
envelope, in :mod:`pyntuple.reader`.

A local path or a bytes object opens here; a URL does not, because remote
transports are a heavier machine than a standalone reader wants, and the
library this package was cut from has one already.
"""

from __future__ import annotations

import io
import struct
from pathlib import Path as Path
from typing import IO as IO
from typing import TYPE_CHECKING as TYPE_CHECKING
from typing import Any as Any

from . import errors as errors
from .buffer import Buffer as Buffer
from .compress import decompress as decompress

if TYPE_CHECKING:
    from .reader import RNTuple as RNTuple

__all__ = ["Key", "Source", "locate"]

#: What every ROOT file starts with.
MAGIC = b"root"


class Source:
    """Random access to the bytes of a file: anything with ``seek`` and ``read``.

    A path opens the file; bytes are read where they are; an open handle is
    used as it stands, and not closed - whoever opened it still owns it.
    """

    __slots__ = ("handle", "name", "owned")

    def __init__(self, whence: Any, name: str | None = None) -> None:
        if isinstance(whence, (str, Path)):
            self.handle: IO[bytes] = open(whence, "rb")
            self.name = str(whence)
            self.owned = True
        elif isinstance(whence, (bytes, bytearray)):
            self.handle = io.BytesIO(bytes(whence))
            self.name = name or "bytes"
            self.owned = True
        else:
            self.handle = whence
            self.name = name or "a file object"
            self.owned = False

    def read(self, offset: int, size: int) -> bytes:
        self.handle.seek(offset)
        data = self.handle.read(size)
        if len(data) != size:
            raise errors.FormatError(
                f"{self.name} ends at {offset + len(data)}, where {size} bytes were expected "
                f"from {offset}: the file is truncated"
            )
        return data

    def __del__(self) -> None:
        """Close the handle this object opened, so a file nobody closed is still no leak."""
        handle = getattr(self, "handle", None)
        if self.owned and handle is not None:
            handle.close()

    def close(self) -> None:
        if self.owned:
            self.handle.close()


class Key:
    """The label in front of every record in a ROOT file.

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
    def compressed(self) -> bool:
        return self.objlen != self.nbytes - self.keylen

    def payload(self, source: Source) -> bytes:
        """The object this key introduces, decompressed if it needs to be."""
        raw = source.read(self.seek_key + self.keylen, self.nbytes - self.keylen)
        return decompress(raw, self.objlen) if self.compressed else raw


def read_keys(source: Source, seek: int, nbytes: int) -> list[Key]:
    """The key list a directory keeps, at the place the directory says."""
    buf = Buffer(source.read(seek, nbytes))
    Key(buf)  # the list is itself a record, introduced by its own key
    return [Key(buf) for _ in range(buf.i32())]


def _directory_record(source: Source, seek: int) -> dict[str, int]:
    """The fixed part of a ``TDirectory``, which says where its keys live."""
    buf = Buffer(source.read(seek, 42))
    version = buf.u16()
    buf.u32(), buf.u32()  # written and modified, both in ROOT's packed form
    nbytes_keys, _nbytes_name = buf.i32(), buf.i32()
    big = version > 1000
    buf.i64() if big else buf.i32()  # this directory
    buf.i64() if big else buf.i32()  # its parent
    seek_keys = buf.i64() if big else buf.i32()
    if seek_keys <= 0 or nbytes_keys <= 0:
        raise errors.FormatError("the top directory of this file has no key list to read")
    return {"seek_keys": seek_keys, "nbytes_keys": nbytes_keys}


def locate(whence: Any, name: str | None = None) -> tuple[Source, list[Key]]:
    """A ROOT file opened, and its top-level keys - none of them read yet.

    ``whence`` is a local path, a ``bytes`` file already in hand, or an open
    binary handle. The first key whose class is ``ROOT::RNTuple`` anchors a
    readable one; every other class belongs to the wider ROOT reader this
    package was cut from.
    """
    if isinstance(whence, str) and "://" in whence:
        raise errors.UnsupportedFeatureError(
            f"{whence!r} is a URL, and this standalone reader reads local files only: "
            "open it with the wider library this package was cut from, which carries the "
            "remote transports, or download it first"
        )
    source = Source(whence, name)
    header = source.read(0, 100)
    if not header.startswith(MAGIC):
        source.close()
        raise errors.FormatError(
            f"{source.name} does not start with {MAGIC!r}: it is not a ROOT file "
            f"(a truncated download and an HTML error page both look like this)"
        )
    version, begin = struct.unpack_from(">ii", header, 4)
    form = ">qqiiiBiqi" if version >= 1000000 else ">iiiiiBiii"
    (_end, _free, _nfree_bytes, _nfree, nbytes_name, _units, _compression, _info, _ninfo) = (
        struct.unpack_from(form, header, 12)
    )
    record = _directory_record(source, begin + nbytes_name)
    keys = read_keys(source, record["seek_keys"], record["nbytes_keys"])
    return source, keys


def read(source: Source, key: Key) -> RNTuple:
    """The RNTuple one of the keys anchors: header and footer read, pages ready."""
    from .reader import RNTuple

    return RNTuple.from_key(key, source)
