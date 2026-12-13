"""Objects shared between processes through a file they all have mapped into memory.

One process makes the file and writes named records into it, others map it and read the
records as they stand, and the file stays on disk when the first has gone. A record is a
name, the class of what is in it, and bytes; what they mean is the caller's affair.

The layout is this library's own. ROOT's ``TMapFile`` puts a heap of C++ objects in the
file - ``mmalloc``'s, each pointer good only where that process mapped it - which no other
program can read or write, a ROOT of another version or machine among them. So the file a
ROOT process maps and the one made here are not each other's, and either says so of the
other's.

Every reading and writing is done under a lock on the file, so a reader never sees a
record half written, however many processes have it mapped.
"""

from __future__ import annotations

import mmap
import os
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from typing import NamedTuple

import numpy as np

from .errors import FormatError, UnsupportedFeatureError

__all__ = ["MappedFile", "Record"]

#: What the file begins with: that it is one of these, and of which version.
MAGIC = b"xrdroot mapped 1"
#: The header: the magic, the size asked for, where the records end, and the title's length.
HEADER = struct.Struct(">16sQQI")
#: What is before each record: the lengths of its name, its class and its bytes.
LENGTHS = struct.Struct(">III")


class Record(NamedTuple):
    """What is kept under a name: its class, empty while nothing has been written, and bytes."""

    classname: str = ""
    payload: bytes = b""


class MappedFile:
    """A file mapped into this process's memory, and the records every process sees in it."""

    def __init__(self, path: str, writable: bool = False) -> None:
        """Map a file that is there; :meth:`create` makes one.

        One of some other layout is a :class:`~xrdroot.errors.FormatError`, and a file that
        cannot be opened the system's own error.
        """
        self.path = path
        self.writable = writable
        self._file = open(path, "r+b" if writable else "rb")
        try:
            length = os.fstat(self._file.fileno()).st_size
            if length < HEADER.size or self._file.read(len(MAGIC)) != MAGIC:
                raise FormatError(f"{path} is not a mapped file of the layout made here")
            access = mmap.ACCESS_WRITE if writable else mmap.ACCESS_READ
            self._map = mmap.mmap(self._file.fileno(), length, access=access)
        except BaseException:
            self._file.close()
            raise
        _, self.size, _, title = HEADER.unpack_from(self._map)
        #: Where the records begin, after the title.
        self._start = HEADER.size + title
        self.title = self._map[HEADER.size : self._start].decode("utf-8", "surrogateescape")

    @classmethod
    def create(cls, path: str, size: int, title: str = "") -> MappedFile:
        """Make a file of ``size`` bytes, rounded up to whole pages, and map it.

        It takes the place of any file of that name, which a process that has it mapped
        goes on seeing as it was; no process ever finds one half made.
        """
        said = title.encode("utf-8", "surrogateescape")
        start = HEADER.size + len(said)
        page = mmap.PAGESIZE
        length = -(-max(size, start) // page) * page
        making = f"{path}.{os.getpid()}"
        with open(making, "wb") as file:
            file.write(HEADER.pack(MAGIC, size, start, len(said)) + said)
            file.truncate(length)
        os.replace(making, path)
        return cls(path, writable=True)

    # -- where it is ---------------------------------------------------------

    @property
    def closed(self) -> bool:
        return self._map.closed

    @property
    def address(self) -> int:
        """Where in this process's memory the file is mapped."""
        return int(np.frombuffer(self._map, dtype=np.uint8).__array_interface__["data"][0])

    @property
    def length(self) -> int:
        """How many bytes are mapped: whole pages."""
        return len(self._map)

    @property
    def used(self) -> int:
        """How many bytes of them are taken, from the beginning."""
        end = int(HEADER.unpack_from(self._map)[2])
        if not self._start <= end <= len(self._map):
            raise FormatError(f"{self.path} says its records end at {end}, outside the file")
        return end

    # -- what is in it -------------------------------------------------------

    def records(self) -> dict[str, Record]:
        """Every record as it stands now, by name, in the order they were added."""
        with self._locked(exclusive=False):
            return self._read()

    @contextmanager
    def changing(self) -> Iterator[dict[str, Record]]:
        """The records, to be changed in a ``with`` block and written as it ends.

        No other process reads or writes them meanwhile. A block that raises writes
        nothing, and neither do records that no longer fit, which is an ``OverflowError``.
        """
        if not self.writable:
            raise ValueError(f"{self.path} is mapped to be read, and nothing can be changed in it")
        with self._locked(exclusive=True):
            records = self._read()
            yield records
            self._write(records)

    def close(self) -> None:
        """Let the file go from this process's memory; it stays on disk."""
        if not self._map.closed:
            self._map.close()
            self._file.close()

    @contextmanager
    def _locked(self, exclusive: bool) -> Iterator[None]:
        try:
            import fcntl
        except ImportError as missing:
            raise UnsupportedFeatureError(
                "records in a mapped file are read and written under a lock that this system "
                "has no call for; use a file, or a socket, to hand objects between processes "
                "on it."
            ) from missing
        fcntl.flock(self._file, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(self._file, fcntl.LOCK_UN)

    def _read(self) -> dict[str, Record]:
        held = self._map[self._start : self.used]
        found: dict[str, Record] = {}
        at = 0
        while at < len(held):
            if at + LENGTHS.size > len(held):
                raise FormatError(f"{self.path} has a record cut short at its end")
            parts = []
            lengths = LENGTHS.unpack_from(held, at)
            at += LENGTHS.size
            for length in lengths:
                parts.append(held[at : at + length])
                at += length
            name, classname, payload = parts
            found[_text(name)] = Record(_text(classname), payload)
        if at > len(held):
            raise FormatError(f"{self.path} has a record longer than the file")
        return found

    def _write(self, records: dict[str, Record]) -> None:
        body = bytearray()
        for name, record in records.items():
            parts = [_bytes(name), _bytes(record.classname), record.payload]
            body += LENGTHS.pack(*map(len, parts)) + b"".join(parts)
        end = self._start + len(body)
        if end > len(self._map):
            raise OverflowError(
                f"{self.path} has room for {len(self._map)} bytes and its objects take {end}"
            )
        self._map[self._start : end] = bytes(body)
        HEADER.pack_into(self._map, 0, MAGIC, self.size, end, self._start - HEADER.size)


def _text(held: bytes) -> str:
    return held.decode("utf-8", "surrogateescape")


def _bytes(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")
