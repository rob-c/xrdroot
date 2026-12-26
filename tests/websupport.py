"""A web server on the loopback address for the tests that read a ROOT file over HTTP.

Each server binds a free port of ``127.0.0.1`` and stops when the test that made
it ends, so nothing here reaches another machine or waits on one for long. A
server is told which of the RFC's answers to give, since the reading has a path
for each: ranges answered in parts, one range at a time, the whole file whatever
was asked for, or a part count the request did not ask for.
"""

from __future__ import annotations

import functools
import http.server
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: Several ranges in one answer, each in its own part of a ``multipart/byteranges`` body.
MULTI = "multi"

#: Only the first range of a request, as one ``206`` with a single ``Content-Range``.
SINGLE = "single"

#: The whole file with ``200``, however a range was asked for.
WHOLE = "whole"

#: A multipart answer that parts only the first range of those asked for.
PARTS_ONE = "parts1"

#: A multipart answer whose parts come in the opposite order to the ranges asked for, which
#: RFC 9110 allows: each part says its own range, so the reader puts it where it belongs.
REVERSED = "reversed"

#: A status that is neither ``200`` nor ``206``, which a reader must refuse rather than guess at.
ODD = "odd"

#: A server that answers every request with an error of its own, ``500``.
BROKEN = "broken"


@dataclass
class Served:
    """One test's server: the directory it serves, how it answers, and what it was asked."""

    directory: str
    mode: str = MULTI
    #: Whether a ``HEAD`` is answered at all - a dCache door refuses one.
    head: bool = True
    #: Whether a ``206`` names the file's whole length in its ``Content-Range``.
    total: bool = True
    #: Whether a ``HEAD`` gives a ``Content-Length``; a server that streams says nothing instead.
    length: bool = True
    #: The ``Range`` headers it was sent, in the order they came, ``""`` for a request without one.
    asked: list[str] = field(default_factory=list)
    #: The ``Authorization`` headers it was sent, in the order they came, ``""`` for none.
    authorizations: list[str] = field(default_factory=list)
    port: int = 0
    #: For each answer to come, how many bytes of its body are sent before the connection ends.
    cut: list[int] = field(default_factory=list)

    def url(self, name: str) -> str:
        """Where this server serves the file called ``name``."""
        return f"http://127.0.0.1:{self.port}/{name}"


def _span(spec: str) -> tuple[int, int]:
    """The first and last byte of one ``first-last`` range of a request."""
    first, last = spec.split("-")
    return int(first), int(last)


class _Handler(http.server.SimpleHTTPRequestHandler):
    """The answers :class:`Served` is told to give; each server subclasses this with its own."""

    served: Served

    def log_message(self, *args: Any) -> None:
        """Say nothing: a test's requests are not the test's output."""

    def do_HEAD(self) -> None:
        self.served.authorizations.append(self.headers.get("Authorization", ""))
        if self.served.mode == BROKEN:
            self.send_error(500)
            return
        if not self.served.head:
            self.send_error(405)
            return
        found = self._file()
        if found is None:
            return
        self.send_response(200)
        if self.served.length:
            self.send_header("Content-Length", str(len(found)))
        if self.served.mode not in (WHOLE, ODD):  # one that ranges says so; one that does not, no
            self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self) -> None:
        self.served.authorizations.append(self.headers.get("Authorization", ""))
        if self.served.mode == BROKEN:
            self.send_error(500)
            return
        found = self._file()
        if found is None:
            return
        asked = self.headers.get("Range")
        self.served.asked.append(asked or "")
        self._answer(found, asked)

    # -- the answers ----------------------------------------------------------------------

    def _answer(self, found: bytes, asked: str | None) -> None:
        """What the mode and the request together make the answer: the file, or the ranges."""
        spans = [_span(spec) for spec in asked[6:].split(",")] if asked else []
        if not spans or self.served.mode == WHOLE:
            self._send(200, {"Content-Length": str(len(found))}, found)
        elif self.served.mode == ODD:
            self._send(201, {"Content-Length": str(len(found))}, found)
        elif len(spans) > 1 and self.served.mode != SINGLE:
            self._multipart(found, spans)
        else:
            self._range(found, *spans[0])

    def _file(self) -> bytes | None:
        """The bytes asked for, or ``None`` once a 404 has been sent for a file that is missing."""
        path = self.translate_path(self.path)
        if not Path(path).is_file():
            self.send_error(404)
            return None
        return Path(path).read_bytes()

    def _send(self, status: int, headers: dict[str, str], body: bytes) -> None:
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body[: self.served.cut.pop(0)] if self.served.cut else body)

    def _range(self, found: bytes, first: int, last: int) -> None:
        """One range of the file, ``first`` to ``last`` clamped to its end, as a ``206``."""
        last = min(last, len(found) - 1)
        body = found[first : last + 1]
        headers = {"Content-Length": str(len(body))}
        if self.served.total:
            headers["Content-Range"] = f"bytes {first}-{last}/{len(found)}"
        self._send(206, headers, body)

    def _multipart(self, found: bytes, spans: list[tuple[int, int]]) -> None:
        """The ranges asked for, each in its own part, as ROOT's own servers answer them."""
        boundary = "xrdroot-boundary"
        if self.served.mode == PARTS_ONE:
            parts = spans[:1]
        elif self.served.mode == REVERSED:
            parts = list(reversed(spans))
        else:
            parts = spans
        body = b""
        for first, last in parts:
            last = min(last, len(found) - 1)
            body += (
                f"--{boundary}\r\nContent-Type: application/octet-stream\r\n"
                f"Content-Range: bytes {first}-{last}/{len(found)}\r\n\r\n"
            ).encode() + found[first : last + 1] + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        self._send(
            206,
            {
                "Content-Type": f"multipart/byteranges; boundary={boundary}",
                "Content-Length": str(len(body)),
            },
            body,
        )


@contextmanager
def serving(
    directory: Any, *, mode: str = MULTI, head: bool = True, total: bool = True, length: bool = True
) -> Iterator[Served]:
    """Serve ``directory`` on a free port of the loopback address until the test ends."""
    served = Served(directory=str(directory), mode=mode, head=head, total=total, length=length)
    handler = type("_ServedHandler", (_Handler,), {"served": served})
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(handler, directory=served.directory)
    )
    served.port = int(server.server_address[1])
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield served
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
