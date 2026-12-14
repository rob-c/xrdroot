"""A ``THttpServer``'s web sockets: where a handler is found, its page, and who may connect.

A ``THttpWSHandler`` is found by the name it was given to ``RegisterWS`` under, or at its path
in the hierarchy. Its page is at ``<path>/`` and its socket at ``<path>/root.websocket``; the
files beside the page are served too where the handler's ``CanServeFiles`` says so, and no
other file of the disk is.
"""

from __future__ import annotations

import mimetypes
import os
import socket
import struct
import threading
from http.server import BaseHTTPRequestHandler
from typing import Any, Protocol
from urllib.parse import unquote

from ...errors import FormatError, UnsupportedFeatureError
from ...websocket import VERSION, Headers, WebSocket, accepted, same_origin
from .callarg import THttpCallArg
from .wshandler import IMPORTMAP, THttpWSHandler, _Asked, with_imports

__all__ = ["SOCKET", "SocketServing", "file_answer", "seen_through"]

#: What a handler's socket is called, below its path.
SOCKET = "root.websocket"
#: What a page's content begins with where it is the name of a file that holds the page.
FILE = "file:"
#: How many seconds a browser may take nothing of what it is sent before it counts as gone:
#: a laptop put to sleep does not say so, and the program would wait for it for ever.
PATIENCE = 30


class _Server(Protocol):
    """What is asked of the listening socket: whose it is, and which connections it has."""

    stopping: threading.Event
    sockets: set[socket.socket]

    @property
    def owner(self) -> Any: ...


class SocketServing:
    """The part of a ``THttpServer`` that is about web sockets."""

    _lock: threading.RLock
    _sniffer: Any
    _jsroot: str
    _terminated: bool

    def _without_sockets(self) -> None:
        self._handlers: list[THttpWSHandler] = []
        self._only, self._cors, self._credentials = False, "", ""

    # -- who answers -------------------------------------------------------------------

    def RegisterWS(self, handler: THttpWSHandler) -> None:
        """``RegisterWS``: answer at the handler's own name, with nothing in the hierarchy."""
        with self._lock:
            self._handlers.append(handler)

    def UnregisterWS(self, handler: THttpWSHandler) -> None:
        with self._lock:
            self._handlers = [one for one in self._handlers if one is not handler]

    def FindWS(self, name: Any) -> THttpWSHandler | None:
        """``FindWS``: the handler registered by that name with ``RegisterWS``, or null."""
        with self._lock:
            return next((one for one in self._handlers if one.GetName() == str(name)), None)

    def handler_at(self, path: str, user: str = "") -> THttpWSHandler | None:
        """The handler whose path this is, by its name or in the hierarchy, if it is not
        hidden from whoever is asking."""
        parts = [part for part in path.split("/") if part]
        if self._sniffer.restrictions.hidden(parts, user):
            return None
        found = self.FindWS(path.strip("/"))
        if found is not None:
            return found
        with self._lock:
            item = self._sniffer.find(path)
        return item.obj if item is not None and isinstance(item.obj, THttpWSHandler) else None

    def process_ws(self, handler: THttpWSHandler, arg: THttpCallArg) -> bool:
        """Ask a handler's ``ProcessWS``, between the server's other work unless it allows
        otherwise; nothing is asked once the server has been stopped."""
        if self._terminated:
            return False
        if handler.AllowMTProcess():
            return bool(handler.ProcessWS(arg))
        with self._lock:
            return bool(handler.ProcessWS(arg))

    def SetWSOnly(self, on: bool = True) -> None:
        """``SetWSOnly``: answer for the web sockets and their pages, and for nothing else."""
        self._only = bool(on)

    def IsWSOnly(self) -> bool:
        return self._only

    # -- who may ask -------------------------------------------------------------------

    def SetCors(self, domain: Any = "*") -> None:
        """``SetCors``: let a page of this origin read the answers and open the sockets; any
        page's with ``*``, and only the server's own with an empty one."""
        self._cors = str(domain)

    def IsCors(self) -> bool:
        return bool(self._cors)

    def GetCors(self) -> str:
        return self._cors

    def SetCorsCredentials(self, value: Any = "true") -> None:
        self._credentials = str(value)

    def IsCorsCredentials(self) -> bool:
        return bool(self._credentials)

    def GetCorsCredentials(self) -> str:
        return self._credentials

    def _cors_headers(self) -> tuple[tuple[str, str], ...]:
        """What tells a browser that another page may read an answer."""
        given = (("Access-Control-Allow-Origin", self._cors),
                 ("Access-Control-Allow-Credentials", self._credentials))  # fmt: skip
        return tuple(one for one in given if one[1])

    def welcomes(self, headers: Headers) -> bool:
        """May the page this request comes from open a socket here?"""
        return self._cors in ("*", headers.get("Origin") or "*") or same_origin(headers)

    # -- the page ----------------------------------------------------------------------

    def _handler_answer(self, address: str, query: str, user: str) -> THttpCallArg | None:
        """A handler's page, or a file beside it, or ``None`` where no handler has one."""
        path, _, name = unquote(address).rpartition("/")
        if name not in ("", "index.htm"):
            return self._beside(f"{path}/{name}", user)
        handler = self.handler_at(path, user)
        if handler is None:
            return None
        with self._lock:
            content = str(handler.GetDefaultPageContent())
            if not content:
                return None
            arg = THttpCallArg()
            arg.SetMethod("GET")
            arg.SetPathAndFileName(f"{path}/{name}")
            arg.SetQuery(query)
            arg.SetUserName(user)
            arg.SetContentType("text/html")
            arg.SetContent(self._imported(_page(content)))
            handler.VerifyDefaultPageContent(arg)
        return None if arg.Is404() else arg

    def _imported(self, page: str) -> str:
        if IMPORTMAP in page and not self._jsroot:
            raise UnsupportedFeatureError(
                "THttpServer has no JSROOT for this page to import: the page asks for it, and "
                "this server ships none. Call THttpServer::SetJSROOT with a URL a browser can "
                "fetch it from, such as 'https://root.cern/js/latest'"
            )
        return with_imports(page, self._jsroot)

    def _beside(self, path: str, user: str) -> THttpCallArg | None:
        """A file beside a handler's page, or below it, if the handler serves them."""
        above = path
        handler = None
        while handler is None and above:
            above = above.rpartition("/")[0]
            handler = self.handler_at(above, user)
        if handler is None or not handler.CanServeFiles():
            return None
        with self._lock:
            content = str(handler.GetDefaultPageContent())
        if not content.startswith(FILE):
            return None
        return file_answer(os.path.dirname(content[len(FILE) :]), path[len(above) + 1 :])


def file_answer(directory: str, name: str) -> THttpCallArg | None:
    """A file in a directory, or below it, as an answer; ``None`` where it may not be one."""
    found = _within(directory, name)
    if found is None:
        return None
    arg = THttpCallArg()
    arg.SetContentType(mimetypes.guess_type(found)[0] or "application/octet-stream")
    with open(found, "rb") as handle:
        arg.SetContent(handle.read())
    arg.AddNoCacheHeader()
    return arg


def _page(content: str) -> str:
    """The page a handler gives: its text, or that of the file it names."""
    if not content.startswith(FILE):
        return content
    name = content[len(FILE) :]
    try:
        with open(name, encoding="utf-8", errors="surrogateescape") as handle:
            return handle.read()
    except OSError as absent:
        raise UnsupportedFeatureError(
            f"THttpServer cannot serve the page {name!r}: {absent.strerror}. A handler's "
            "GetDefaultPageContent names a file the program's own process can read, from the "
            "directory it runs in"
        ) from None


def _within(directory: str, name: str) -> str | None:
    """The file ``name`` in ``directory`` or below it, or ``None``: for one that is not there,
    one that a link or a ``..`` puts somewhere else, and one that is hidden."""
    if any(part.startswith(".") for part in name.split("/")):
        return None
    top = os.path.realpath(directory or ".")
    try:
        found = os.path.realpath(os.path.join(top, name))
        inside = os.path.commonpath([top, found]) == top
    except ValueError:  # a NUL in the name
        return None
    return found if inside and os.path.isfile(found) else None


def seen_through(
    request: BaseHTTPRequestHandler, server: _Server, user: str = ""
) -> tuple[int, str] | None:
    """Make a request of ``user``'s a web socket and serve it to its end, or say with what
    status, and why, it is refused."""
    address, _, query = request.path.partition("?")
    try:
        key = accepted(request.headers)
    except FormatError as wrong:
        return 400, f"{wrong}; this server speaks version {VERSION}"
    handler = server.owner.handler_at(unquote(address).rpartition("/")[0], user)
    if key is None or handler is None:
        return 404, "There is no web socket at that path"
    if not server.owner.welcomes(request.headers):
        return 403, (
            "A page of another server may not open a web socket here; call "
            "THttpServer::SetCors with its origin to let it"
        )
    asked = _Asked(unquote(address), query, str(request.headers),
                   lambda who, arg: server.owner.process_ws(who, arg), user)  # fmt: skip

    def upgrade() -> tuple[WebSocket, socket.socket]:
        request.wfile.write(
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {key}\r\n\r\n".encode()
        )
        _with_patience(request.connection)
        return WebSocket(request.rfile, request.wfile), request.connection

    server.sockets.add(request.connection)
    try:
        if server.stopping.is_set():  # too late to be among those the stop hung up on
            return 503, "The server that answered here has stopped"
        return None if handler.attend(asked, upgrade) else (403, "The program refused it")
    finally:
        server.sockets.discard(request.connection)


def _with_patience(connection: socket.socket) -> None:
    """Have a send give up after a while, and messages go at once rather than gathered."""
    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    if os.name == "posix":  # two C longs there, and a number of milliseconds on Windows
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", PATIENCE, 0))
