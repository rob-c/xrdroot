"""Files named by ``http://`` and ``https://`` URLs, read whole or a range at a time.

ROOT reads such a file through Davix, a range at a time; :func:`fetch` takes the
whole of one in a single request, which suits the tutorials' files, a few
megabytes each, and :class:`WebFile` reads ranges of one, which is what ROOT's
``TWebFile`` needs of a file it reads a record at a time.
"""

from __future__ import annotations

import importlib
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

from .errors import UnsupportedFeatureError

__all__ = ["FULL_CACHE_LIMIT", "REMOTE", "WebFile", "fetch", "is_remote"]

#: What a URL names, rather than a file on this machine.
REMOTE = ("http://", "https://")

#: How long a fetch waits for the other end, in seconds.
FETCH_TIMEOUT = 120

#: The largest file whose whole content may be held in memory because the server would not give
#: ranges of it, in bytes - ROOT's ``TWebFile::fgMaxFullCacheSize``, 500 MB.
FULL_CACHE_LIMIT = 500_000_000

#: The file's total length at the end of a ``Content-Range`` header: ``bytes 0-0/7425`` says 7425.
_TOTAL = re.compile(r"/\s*(\d+)\s*$")

#: The boundary between the parts of a ``multipart/byteranges`` answer.
_BOUNDARY = re.compile(r'boundary="?([^";]+)')

#: Where a part says its bytes begin: ``Content-Range: bytes 0-9/7425`` holds the file from 0.
_PART = re.compile(rb"Content-Range:\s*bytes\s+(\d+)-", re.IGNORECASE)


def is_remote(name: str) -> bool:
    """Is ``name`` a URL this fetches, rather than a path?"""
    return str(name).startswith(REMOTE)


def _context() -> ssl.SSLContext:
    """What an ``https://`` fetch trusts: certifi's authorities where it is installed, since a
    Python built without the system's often has none; else the system's own."""
    try:
        certifi = importlib.import_module("certifi")
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def fetch(name: str) -> bytes:
    """The bytes of a file, or of what a URL names."""
    if is_remote(name):
        with urllib.request.urlopen(name, timeout=FETCH_TIMEOUT, context=_context()) as response:
            return bytes(response.read())
    with open(name, "rb") as stream:
        return stream.read()


def _total(header: str) -> int | None:
    """How many bytes the file holds, as a ``Content-Range`` header says, or ``None``."""
    found = _TOTAL.search(header)
    return int(found.group(1)) if found else None


def _boundary(content_type: str) -> bytes | None:
    """Where a multipart answer's next part begins, or ``None`` when it has only one."""
    found = _BOUNDARY.search(content_type)
    return found.group(1).encode() if found else None


def _parts(body: bytes, boundary: bytes) -> list[tuple[int, bytes]]:
    """Each part of a ``multipart/byteranges`` body: the offset it holds, and its bytes.

    A part says which bytes it is in its own ``Content-Range``, so each is put where
    that header says rather than where it arrived: RFC 9110 lets a server answer the
    ranges of one request in any order, and parts taken by arrival would be the wrong
    bytes of a ROOT file. A part without its headers, or without the one that says
    which range it holds, is refused rather than guessed at.
    """
    parts: list[tuple[int, bytes]] = []
    for chunk in body.split(b"--" + boundary)[1:]:
        if chunk.startswith(b"--"):  # the closing boundary, and nothing after it
            break
        head, sep, rest = chunk.partition(b"\r\n\r\n")
        if not sep:
            raise OSError("the server's multipart answer has a part without its headers")
        found = _PART.search(head)
        if found is None:
            raise OSError(
                "the server's multipart answer has a part that does not say which bytes it holds"
            )
        parts.append((int(found.group(1)), rest[:-2] if rest.endswith(b"\r\n") else rest))
    return parts


def _gathered(parts: list[tuple[int, bytes]], spans: list[tuple[int, int]]) -> bytes | None:
    """The bytes of each span in ``spans`` from the parts, or ``None`` where they answer them not.

    ``None`` is what sends the caller back for the spans one at a time, which every
    server that ranges at all can do: a part that is missing, short, or of another
    span is not something to join into a file.
    """
    found = dict(parts)
    got: list[bytes] = []
    for offset, size in spans:
        data = found.get(offset)
        if data is None or len(data) < size:
            return None
        got.append(data[:size])
    return b"".join(got)


def _body(response: Any, status: int, limit: int | None) -> bytes:
    """At most ``limit`` bytes of an answer, a whole file that stopped short of its length refused:
    ``read(limit)`` hands back what came before a connection ended as if it were everything."""
    body: bytes = response.read() if limit is None else response.read(limit)
    if status == 200 and limit and len(body) < limit and response.length:
        raise OSError(f"the connection ended {response.length} bytes short")
    return body


class WebFile:
    """A read-only file at an ``http``/``https`` URL, asked for a byte range at a time.

    It is a file object as ``open()`` gives one - ``read``, ``seek``, ``tell``,
    ``close`` - so xrdroot's reader of ROOT files takes it as it takes a local
    file, and it fetches what it is short of: one ``Range`` request per read, and
    several ranges in one request for a batch where the server answers them as
    ``multipart/byteranges``. A server that ignores ``Range`` and sends the whole
    file is kept to memory and read from there, as ROOT's ``fFullCache`` is, up to
    :data:FULL_CACHE_LIMIT bytes.

    ``proxy`` is where requests go instead of straight to the host: ``None``
    leaves that to the environment's ``http_proxy`` as ROOT leaves it to its own,
    ``""`` goes straight there however the environment is set - ROOT's
    ``NOPROXY`` - and a URL names the proxy.
    """

    def __init__(
        self,
        url: str,
        *,
        proxy: str | None = None,
        timeout: int = FETCH_TIMEOUT,
        signer: Any = None,
    ) -> None:
        self.name = str(url)
        self._proxy = proxy
        self._timeout = timeout
        #: What adds a request's authentication headers, if any, before it is sent.
        self._signer = signer
        self._offset = 0
        #: The whole file, sent by a server that would not give ranges of it.
        self._cache: bytes | None = None
        self._size = -1
        self._ranges = False
        self._closed = False
        #: What sends the requests: made once, since an ``https`` one loads the authorities.
        self._http = self._opener()
        self._probe()

    # -- what it is -----------------------------------------------------------------------

    @property
    def size(self) -> int:
        """How many bytes the file holds, or -1 when the server would not say."""
        return self._size

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        """Let go of the file; there is no connection kept open between its reads."""
        self._closed = True

    # -- the requests ---------------------------------------------------------------------

    def _opener(self) -> urllib.request.OpenerDirector:
        """What sends the requests: through the proxy it was given if it was given one, and
        trusting for ``https`` the authorities :func:`_context` names."""
        secured = urllib.request.HTTPSHandler(context=_context())
        if self._proxy is None:
            return urllib.request.build_opener(secured)
        named = {} if not self._proxy else {"http": self._proxy, "https": self._proxy}
        return urllib.request.build_opener(urllib.request.ProxyHandler(named), secured)

    def _failed(self, code: int) -> OSError:
        """The error an HTTP answer that is not the file's bytes is."""
        if code == 404:
            return FileNotFoundError(f"{self.name} does not exist: the server answered 404")
        return OSError(f"{self.name} cannot be read: the server answered HTTP {code}")

    def _ask(
        self, request: urllib.request.Request, limit: int | None = None, head: bool = False
    ) -> tuple[int, Any, bytes]:
        """Send ``request``: its status, its headers, and at most ``limit`` bytes of the body.

        A server that has no ``HEAD`` answers ``(0, None, b"")``, which leaves the
        caller to ask for a byte of the file instead, as ROOT's does when a dCache
        door refuses one.
        """
        try:
            with self._http.open(request, timeout=self._timeout) as response:
                status = int(response.status)
                return status, response.headers, _body(response, status, limit)
        except OSError as why:  # a status the server sent, or a connection that would not open
            if isinstance(why, urllib.error.HTTPError) and not (head and why.code in (405, 501)):
                raise self._failed(why.code) from why
            if not isinstance(why, urllib.error.HTTPError):
                raise OSError(f"{self.name} cannot be reached: {why}") from why
            return 0, None, b""

    def _take_size(self, length: Any) -> None:
        """Remember the size a ``Content-Length`` header gives, when one does."""
        if length is not None and str(length).isdigit():
            self._size = int(length)

    def _request(
        self, method: str = "GET", headers: dict[str, str] | None = None
    ) -> urllib.request.Request:
        """A request for this file, signed first where a signer was given."""
        request = urllib.request.Request(self.name, headers=headers or {}, method=method)
        if self._signer is not None:
            self._signer(request)
        return request

    def _probe(self) -> None:
        """Find the file's size, and whether the server gives ranges of it."""
        _status, headers, _body = self._ask(self._request("HEAD"), 0, head=True)
        if headers is not None:
            self._take_size(headers.get("Content-Length"))
            if "bytes" in str(headers.get("Accept-Ranges", "")).lower():
                self._ranges = True
                return
        self._probe_range()

    def _probe_range(self) -> None:
        """Ask for the first byte: that answer says whether ranges work, and how big the file is."""
        request = self._request("GET", {"Range": "bytes=0-0"})
        status, headers, body = self._ask(request, FULL_CACHE_LIMIT + 1)
        if status == 206:
            self._ranges = True
            total = _total(str(headers.get("Content-Range", "")))
            if total is not None:
                self._size = total
            return
        if status == 200:  # the whole file, where a byte was asked for
            self._keep_whole(body)
            return
        raise OSError(f"{self.name} answered HTTP {status} to a request for its first byte")

    def _keep_whole(self, body: bytes) -> bytes:
        """Keep the whole file a server sent where a range was asked for, and read it from there."""
        if len(body) > FULL_CACHE_LIMIT:
            raise UnsupportedFeatureError(
                f"{self.name} holds more than the {FULL_CACHE_LIMIT} bytes a whole file may be "
                f"kept in memory by, and its server does not answer range requests, so it cannot "
                f"be read a range at a time: serve it from a server that does, or fetch it whole "
                f"with TFile::Cp and read the local copy."
            )
        self._cache = body
        self._size = len(body)
        return body

    # -- the bytes ------------------------------------------------------------------------

    def read_at(self, offset: int, size: int) -> bytes:
        """``size`` bytes of the file from ``offset``."""
        if size <= 0:
            return b""
        if self._cache is not None:
            return self._cache[offset : offset + size]
        return self._ranged(offset, size)

    def _ranged(self, offset: int, size: int) -> bytes:
        """``size`` bytes from ``offset``, the rest asked for again when a connection ends early.

        The client library reports an answer cut short as its end, so a range that stops before
        the bytes asked for, and before the file does, is continued from where it stopped. One
        that brings nothing at all is what a server gives that has no more to send.
        """
        got = self._answered(offset, size)
        last = min(offset + size, self._size)
        while got and offset + len(got) < last:
            more = self._answered(offset + len(got), last - offset - len(got))
            if not more:
                break
            got += more
        return got

    def _answered(self, offset: int, size: int) -> bytes:
        """What one range request for ``size`` bytes from ``offset`` brings."""
        last = offset + size - 1
        request = self._request("GET", {"Range": f"bytes={offset}-{last}"})
        status, headers, body = self._ask(request, FULL_CACHE_LIMIT + 1)
        if status == 200:  # the server sent the whole file instead: keep it
            return self._keep_whole(body)[offset : offset + size]
        if status != 206:
            raise OSError(
                f"{self.name} answered HTTP {status} to a request for bytes {offset}-{last}"
            )
        total = _total(str(headers.get("Content-Range", "")))
        if total is not None:
            self._size = total
        return body

    def read_many(self, spans: list[tuple[int, int]]) -> bytes:
        """The bytes of each ``(offset, size)`` span in order: one request for all where it can."""
        if len(spans) < 2 or self._cache is not None:
            return self._one_by_one(spans)
        header = "bytes=" + ",".join(f"{o}-{o + n - 1}" for o, n in spans)
        status, headers, body = self._ask(
            self._request("GET", {"Range": header}), FULL_CACHE_LIMIT + 1
        )
        boundary = _boundary(str(headers.get("Content-Type", "")))
        if status != 206 or boundary is None:  # not answered in parts: the single ranges will do
            return self._one_by_one(spans)
        gathered = _gathered(_parts(body, boundary), spans)
        return self._one_by_one(spans) if gathered is None else gathered

    def _one_by_one(self, spans: list[tuple[int, int]]) -> bytes:
        """The spans read one at a time, which is all a server that parts nothing can give."""
        return b"".join(self.read_at(offset, size) for offset, size in spans)

    # -- the file object the reader takes --------------------------------------------------

    def _end(self) -> int:
        """The last byte of the file, which only a server that said its size can give."""
        if self._size < 0:
            raise OSError(
                f"{self.name} did not say how large it is, so it cannot be read to its end"
            )
        return self._size

    def seek(self, offset: int, whence: int = 0) -> int:
        """Move the read position as a file's ``seek`` does, and give where it now is."""
        if whence == 0:
            self._offset = int(offset)
        elif whence == 1:
            self._offset += int(offset)
        else:
            self._offset = self._end() + int(offset)
        return self._offset

    def tell(self) -> int:
        return self._offset

    def read(self, size: int | None = None) -> bytes:
        """``size`` bytes from the read position, or the rest of the file; the position moves on."""
        want = self._end() - self._offset if size is None or size < 0 else int(size)
        data = self.read_at(self._offset, want)
        self._offset += len(data)
        return data
