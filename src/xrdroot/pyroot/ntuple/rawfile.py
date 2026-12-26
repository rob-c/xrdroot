"""``ROOT::Internal::RRawFile``: random access and lines over local and remote files.

ROOT's raw-file interface is the transport underneath RNTuple and the non-ROOT
data sources: bytes at an offset, a line at a time, buffered in blocks, and a
vector read of several ranges. HTTP(S) goes through :class:`xrdroot.remote.WebFile`
and ``root://`` through :mod:`xrdclient`; local files are opened lazily with
:func:`open`.
"""

from __future__ import annotations

import os
from enum import IntEnum
from typing import Any

from ...errors import RException
from ...remote import WebFile
from .buffers import _buffer_filled

__all__ = [
    "RCurlConnection",
    "RRawFile",
    "RRawFileCurl",
    "RRawFileDavix",
    "RRawFileNetXNG",
    "RRawFileUnix",
]

#: ROOT's ``static constexpr std::size_t(-1)``: no limit, or the protocol's default block.
_NO_LIMIT = (1 << 64) - 1

#: How many bytes of a line ``Readln`` asks for at a time.
_LINE_BUFFER = 128

#: The largest number of ranges a single HTTP request keeps when ROOT learns the server wants fewer.
_DEFAULT_MAX_RANGES = 256

#: ``RRawFileCurl::kDefaultBlockSize`` and the other remote readers' 128k blocks.
_REMOTE_BLOCK_SIZE = 128 * 1024

#: ``RRawFileUnix::kDefaultBlockSize``: one page at a time.
_LOCAL_BLOCK_SIZE = 4096

#: The XRootD client's vector-read limits, as ``RRawFileNetXNG::GetReadVLimits`` starts them.
_NETXNG_MAX_REQS = 1024
_NETXNG_MAX_SINGLE_SIZE = 2097136

#: The system's own line ending, as ``ELineBreaks::kSystem`` picks it.
_SYSTEM_BREAK = os.linesep.encode()


def _split_url(url: Any) -> tuple[str, str]:
    """The lower-case transport and the location of a URL, or ``file`` and the path."""
    text = str(url)
    protocol, separator, location = text.partition("://")
    if not separator:
        return "file", text
    return protocol.lower(), location


class RRawFile:
    """``ROOT::Internal::RRawFile``: the bytes of a local or remote file, by offset or line.

    The base object is also the local-file reader, so ``RRawFile::Create`` of a plain path
    works through the same interface as the HTTP and XRootD readers.
    """

    class ELineBreaks(IntEnum):
        """How :meth:`Readln` ends a line; ``kAuto`` detects it from the first line."""

        kAuto = 0
        kSystem = 1
        kUnix = 2
        kWindows = 3

    class ROptions:
        """Construction options: the line-break mode and the block size.

        The block size starts at ``kUseDefaultBlockSize``, which the reader replaces with its
        own default when it opens.
        """

        #: ``std::size_t(-1)``: the protocol-dependent default block size.
        kUseDefaultBlockSize: int = _NO_LIMIT

        def __init__(self) -> None:
            self.fLineBreak: RRawFile.ELineBreaks = RRawFile.ELineBreaks.kAuto
            self.fBlockSize: int = RRawFile.ROptions.kUseDefaultBlockSize

    class RIOVec:
        """One range of a :meth:`ReadV`: buffer, offset, size and bytes actually read."""

        def __init__(self) -> None:
            self.fBuffer: Any = None
            self.fOffset: int = 0
            self.fSize: int = 0
            self.fOutBytes: int = 0

    class RIOVecLimits:
        """What a reader enforces on one :meth:`ReadV`; ``std::size_t(-1)`` means no limit."""

        def __init__(self) -> None:
            self.fMaxReqs: int = _NO_LIMIT
            self.fMaxSingleSize: int = _NO_LIMIT
            self.fMaxTotalSize: int = _NO_LIMIT

        def HasReqsLimit(self) -> bool:
            """Whether this reader caps how many ranges one request may carry."""
            return self.fMaxReqs != _NO_LIMIT

        def HasSizeLimit(self) -> bool:
            """Whether this reader caps a request's single range or its total bytes."""
            return self.fMaxSingleSize != _NO_LIMIT or self.fMaxTotalSize != _NO_LIMIT

    def __init__(self, url: Any, options: Any = None) -> None:
        self._url = str(url)
        self._options: Any = RRawFile.ROptions() if options is None else options
        self._handle: Any = None
        self._raw_io: Any = None
        self._is_open = False
        self._is_buffering = True
        self._file_size: int | None = None
        self._file_pos = 0
        self._block_start = 0
        self._block_data = b""

    @classmethod
    def Create(cls, url: Any, options: Any = None) -> RRawFile:
        """``RRawFile::Create``: the reader that fits the URL's transport; it opens on first use."""
        transport, _location = _split_url(url)
        maker = _TRANSPORTS.get(transport)
        if maker is None:
            raise RException(f"Unsupported transport protocol: {transport}")
        return maker(str(url), options)

    @staticmethod
    def GetLocation(url: Any) -> str:
        """The part after ``://``, or the whole string when there is no transport."""
        return _split_url(url)[1]

    @staticmethod
    def GetTransport(url: Any) -> str:
        """The lower-case transport before ``://``, or ``file`` for a plain path."""
        return _split_url(url)[0]

    def EnsureOpen(self) -> None:
        """Open the file once, the first time its size or bytes are asked for."""
        if self._is_open:
            return
        self.OpenImpl()
        self._is_open = True
        self.SetDiscourageReadAheadImpl(not self._is_buffering)

    def OpenImpl(self) -> None:
        """Open the local file this base object reads."""
        self._resolve_block_size(_LOCAL_BLOCK_SIZE)
        location = RRawFile.GetLocation(self._url)
        try:
            self._handle = open(location, "rb")
        except OSError as why:
            raise RException(
                f'open failed for file "{location}": {why.strerror or why}'
            ) from why

    def _resolve_block_size(self, default: int) -> None:
        """Replace ROOT's ``kUseDefaultBlockSize`` with the reader's own default once open."""
        if int(self._options.fBlockSize) == self.ROptions.kUseDefaultBlockSize:
            self._options.fBlockSize = default

    def _read_at(self, nbytes: int, offset: int) -> bytes:
        """``nbytes`` bytes of the local file from ``offset``, with no buffering."""
        self._handle.seek(int(offset))
        data: bytes = self._handle.read(int(nbytes))
        return data

    def GetSizeImpl(self) -> int:
        """The local file's size, asked of the handle."""
        self._handle.seek(0, 2)
        return int(self._handle.tell())

    def GetSize(self) -> int:
        """``GetSize``: the file's size, opened and asked once and remembered."""
        if self._file_size is not None:
            return self._file_size
        self.EnsureOpen()
        self._file_size = int(self.GetSizeImpl())
        return self._file_size

    def GetFileSize(self) -> int:
        """The old RNTuple writer's spelling of :meth:`GetSize`."""
        return self.GetSize()

    def GetUrl(self) -> str:
        """The URL this reader was made with."""
        return self._url

    def IsOpen(self) -> bool:
        """Whether a read or a size has opened the file yet."""
        return self._is_open

    def IsBuffering(self) -> bool:
        """Whether scalar reads go through the block buffers."""
        return self._is_buffering

    def SetBuffering(self, value: Any) -> None:
        """Turn block buffering on or off, letting go of what a switched-off buffer held."""
        self._is_buffering = bool(value)
        if not self._is_buffering:
            self._block_start, self._block_data = 0, b""
        if self._is_open:
            self.SetDiscourageReadAheadImpl(not self._is_buffering)

    def SetDiscourageReadAheadImpl(self, value: bool) -> None:
        """A no-op: the local and HTTP handles own their read-ahead policy."""
        del value

    def Seek(self, offset: Any) -> None:
        """Move the cursor :meth:`Read` and :meth:`Readln` start from."""
        self._file_pos = int(offset)

    def GetFilePos(self) -> int:
        """The offset the next :meth:`Read` or :meth:`Readln` starts from."""
        return self._file_pos

    def ReadAt(self, buffer: Any, nbytes: Any, offset: Any) -> int:
        """``ReadAt``: up to ``nbytes`` into ``buffer`` from ``offset``, through blocks."""
        self.EnsureOpen()
        count = int(nbytes)
        if count == 0 or buffer is None:
            return 0
        if not self._is_buffering:
            return self._direct(buffer, count, int(offset))
        size = int(self._options.fBlockSize)
        if count > size:
            return self._direct(buffer, count, int(offset))
        return self._buffered(buffer, count, int(offset))

    def _direct(self, buffer: Any, nbytes: int, offset: int) -> int:
        """Read straight from the implementation into ``buffer``."""
        data = self._read_at(nbytes, offset)
        _buffer_filled(buffer, data)
        return len(data)

    def _buffered(self, buffer: Any, nbytes: int, offset: int) -> int:
        """Serve ``nbytes`` from a cached block, fetching the next when a read runs past it."""
        pieces: list[bytes] = []
        at, remaining = offset, nbytes
        block = int(self._options.fBlockSize)
        while remaining > 0:
            start, data = self._block_start, self._block_data
            if not (start <= at < start + len(data)):
                data = self._read_at(block, at)
                self._block_start, self._block_data = at, data
                start = at
                if not data:
                    break
            begin = at - start
            take = min(remaining, len(data) - begin)
            pieces.append(data[begin : begin + take])
            at += take
            remaining -= take
            if len(data) < block and at >= start + len(data):
                break  # the short block was the end of the file
        got = b"".join(pieces)
        if got:
            _buffer_filled(buffer, got)
        return len(got)

    def Read(self, buffer: Any, nbytes: Any) -> int:
        """Read from the cursor, moving it by what was read."""
        count = self.ReadAt(buffer, nbytes, self._file_pos)
        self._file_pos += count
        return count

    def ReadV(self, io_vec: Any, n_req: Any, offsets: Any = None) -> Any:
        """``ReadV``: a range per :class:`RIOVec`, or the old writer's gathered offsets.

        The three-argument form ``ReadV(buffer, nbytes, offsets)`` is the RNTuple writer's own:
        it gathers ``nbytes`` from each offset into one buffer and answers how many bytes it read.
        """
        self.EnsureOpen()
        if offsets is not None:
            return self._gathered(io_vec, int(n_req), offsets)
        self.ReadVImpl(io_vec, int(n_req))
        return None

    def ReadVImpl(self, io_vec: Any, n_req: int) -> None:
        """The default vector read: one :meth:`ReadAt` per range, in the order given."""
        for i in range(int(n_req)):
            entry = io_vec[i]
            entry.fOutBytes = self.ReadAt(entry.fBuffer, entry.fSize, entry.fOffset)

    def _gathered(self, buffer: Any, nbytes: int, offsets: Any) -> int:
        """Gather ``nbytes`` from each of ``offsets`` into ``buffer``, as the old writer asked."""
        pieces = [self._read_at(nbytes, int(offset)) for offset in offsets]
        whole = b"".join(pieces)
        _buffer_filled(buffer, whole)
        return len(whole)

    def GetReadVLimits(self) -> RRawFile.RIOVecLimits:
        """The default limits: no cap on requests, a single range or a request's total size."""
        return RRawFile.RIOVecLimits()

    def Readln(self, line: Any) -> bool:
        """``Readln``: the next line, without its line break, through the ``std::string`` cell."""
        if self._options.fLineBreak == self.ELineBreaks.kAuto:
            self._options.fLineBreak = self.ELineBreaks.kUnix
            found = self.Readln(line)
            current = str(line.value)
            if len(current) > 0 and current.endswith("\r"):
                self._options.fLineBreak = self.ELineBreaks.kWindows
                line.value = current[:-1]
            return found
        token, skip = _LINE_BREAKS[int(self._options.fLineBreak)]
        chunks: list[bytes] = []
        while True:
            buffer = bytearray(_LINE_BUFFER)
            nbytes = self.Read(buffer, _LINE_BUFFER)
            data = bytes(buffer[:nbytes])
            at = data.find(token)
            if at != -1:
                chunks.append(data[:at])
                self._file_pos -= nbytes - at
                self._file_pos += skip
                line.value = b"".join(chunks).decode("utf-8", "surrogateescape")
                return True
            chunks.append(data)
            if nbytes == 0:
                break
        line.value = b"".join(chunks).decode("utf-8", "surrogateescape")
        return bool(line.value)

    def Clone(self) -> RRawFile:
        """``Clone``: a second local reader of the same URL, its cursor back at the start."""
        return RRawFileUnix(self._url, self._options)

    def Close(self) -> None:
        """Let go of the handle this reader opened, if it opened one."""
        if self._handle is not None:
            self._handle.close()
            self._handle = None
        self._raw_io = None

    _destruct = Close

    def __del__(self) -> None:
        """Close a handle still open when the reader is let go."""
        if getattr(self, "_handle", None) is not None:
            self.Close()

    def get(self) -> RRawFile:
        """The old writer's spelling: a reader is its own handle."""
        return self


class RRawFileUnix(RRawFile):
    """``ROOT::Internal::RRawFileUnix``: the local reader, which is the base class here."""


class _RemoteWebFile(RRawFile):
    """The HTTP(S) readers: a :class:`WebFile` that answers byte ranges."""

    kDefaultBlockSize = _REMOTE_BLOCK_SIZE

    def OpenImpl(self) -> None:
        """Open the URL and let the HTTP layer find its size and range support."""
        self._resolve_block_size(self.kDefaultBlockSize)
        try:
            self._handle = WebFile(self._url)
        except OSError as why:
            raise RException(f"cannot open {self._url}: {why}") from why

    def _read_at(self, nbytes: int, offset: int) -> bytes:
        """Ask the web file for one range, clamped to the size the server reported."""
        size = int(self._handle.size)
        if offset >= size:
            return b""
        nbytes = min(int(nbytes), size - offset)
        try:
            return bytes(self._handle.read_at(int(offset), nbytes))
        except OSError as why:
            raise RException(f"cannot read {self._url}: {why}") from why

    def GetSizeImpl(self) -> int:
        """The size the HTTP server reported."""
        return int(self._handle.size)


class RCurlConnection:
    """``ROOT::Internal::RCurlConnection``: what an HTTP reader remembers about its server."""

    def __init__(self, url: Any = "", options: Any = None) -> None:
        self._url = str(url)
        self._options = options
        self._max_n_ranges = 0

    def GetMaxNRangesPerRequest(self) -> int:
        """How many ranges the server is known to serve in one request, or zero while unknown."""
        return int(self._max_n_ranges)

    def SetMaxNRangesPerRequest(self, value: Any) -> None:
        """Remember the largest number of ranges to put in one request."""
        self._max_n_ranges = int(value)


class RRawFileCurl(_RemoteWebFile):
    """``ROOT::Internal::RRawFileCurl``: an HTTP(S) file read through :class:`WebFile`."""

    kDefaultBlockSize = _REMOTE_BLOCK_SIZE

    def __init__(self, url: Any, options: Any = None) -> None:
        super().__init__(url, options)
        self._connection = RCurlConnection(url, options)

    def GetConnection(self) -> RCurlConnection:
        """The connection state the reader learns this server's range limit in."""
        return self._connection

    def ReadVImpl(self, io_vec: Any, n_req: int) -> None:
        """Note how many ranges the request carries before reading each in turn."""
        count = int(n_req)
        if count and self._connection.GetMaxNRangesPerRequest() == 0:
            self._connection.SetMaxNRangesPerRequest(min(count, _DEFAULT_MAX_RANGES))
        super().ReadVImpl(io_vec, count)

    def Clone(self) -> RRawFileCurl:
        """``Clone``: another HTTP reader of the same URL."""
        return RRawFileCurl(self._url, self._options)


class RRawFileDavix(_RemoteWebFile):
    """``ROOT::Internal::RRawFileDavix``: the same HTTP(s) reader under Davix's ROOT name."""

    def Clone(self) -> RRawFileDavix:
        """``Clone``: another Davix reader of the same URL."""
        return RRawFileDavix(self._url, self._options)


class RRawFileNetXNG(RRawFile):
    """``ROOT::Internal::RRawFileNetXNG``: a ``root://`` file read through :mod:`xrdclient`."""

    kDefaultBlockSize = _REMOTE_BLOCK_SIZE

    def OpenImpl(self) -> None:
        """Open the XRootD file, letting :mod:`xrdclient` check that the server has it."""
        from xrdclient.errors import XRootDError
        from xrdclient.io import open_url

        try:
            opened = open_url(self._url, "rb", buffering=0)
            self._raw_io = opened
            self._handle = opened.file
        except (OSError, XRootDError) as why:
            raise RException(f"cannot open {self._url}: {why}") from why
        self._resolve_block_size(self.kDefaultBlockSize)

    def _read_at(self, nbytes: int, offset: int) -> bytes:
        """Read one range of the XRootD file at an explicit offset, clamped to its size."""
        from xrdclient.errors import XRootDError

        size = int(self._handle.size)
        if offset >= size:
            return b""
        nbytes = min(int(nbytes), size - offset)
        try:
            return bytes(self._handle.pread(int(nbytes), int(offset)))
        except (OSError, XRootDError) as why:
            raise RException(f"cannot read {self._url}: {why}") from why

    def GetSizeImpl(self) -> int:
        """The size the XRootD server reported when the file was opened."""
        return int(self._handle.size)

    def GetReadVLimits(self) -> RRawFile.RIOVecLimits:
        """The XRootD client's default vector-read limits: 1024 ranges, 2 MiB each."""
        limits = RRawFile.RIOVecLimits()
        limits.fMaxReqs = _NETXNG_MAX_REQS
        limits.fMaxSingleSize = _NETXNG_MAX_SINGLE_SIZE
        return limits

    def Clone(self) -> RRawFileNetXNG:
        """``Clone``: another XRootD reader of the same URL."""
        return RRawFileNetXNG(self._url, self._options)


#: The concrete reader each transport name picks in :meth:`RRawFile.Create`.
_TRANSPORTS: dict[str, type[RRawFile]] = {
    "file": RRawFileUnix,
    "http": RRawFileCurl,
    "https": RRawFileCurl,
    "root": RRawFileNetXNG,
    "roots": RRawFileNetXNG,
}

#: The bytes and the length that end a line for each explicit :class:`RRawFile.ELineBreaks`.
_LINE_BREAKS: dict[int, tuple[bytes, int]] = {
    int(RRawFile.ELineBreaks.kUnix): (b"\n", 1),
    int(RRawFile.ELineBreaks.kSystem): (_SYSTEM_BREAK, len(_SYSTEM_BREAK)),
    int(RRawFile.ELineBreaks.kWindows): (b"\r\n", 2),
}
