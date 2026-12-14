"""``THttpServer``: ROOT's little HTTP server, over the objects this kit holds.

ROOT's ``THttpServer`` publishes histograms and canvases to a browser: JSROOT in
the page asks a handful of URLs and paints what comes back. This is that server
in plain Python - :mod:`http.server` in a background thread, no ROOT and no
third-party HTTP library - answering ROOT's own endpoints for the objects
registered with it:

===================  ==============================================================
``/h.json``          the hierarchy, which is what the browser's tree is drawn from
``/<path>/root.json`` an object, as :func:`~.rootjson.object_json` writes it
``/<path>/root.bin``  the object streamed, as ROOT's ``TBufferFile`` holds it
``/<path>/exe.json``  the value one of the object's methods returns
``/<path>/cmd.json``  a command, which is how a read-only server is driven
``/<path>/item.json`` the fields of one item of the hierarchy, without its children
``/<path>/``          the page of a ``THttpWSHandler``, whose web socket is
                      ``/<path>/root.websocket`` (:mod:`.sockets`)
===================  ==============================================================

A server is reachable from anywhere on the machine, so it listens on the loopback
interface unless its URL names another one, and it hands out only what
:meth:`THttpServer.Register` put in it: no file of the disk is served but those a
program names - its page, those beside it where its handler says they may be, the
directories it gives to ``AddLocation`` and the scripts it gives to ``SetAutoLoad``.
ROOT's serves the whole directory the program runs in too, as ``currentdir/``, with
the accounts of its login if they are there. Who may ask at all, and for what, is
:mod:`.access`'s. Requests are answered one
thread each, and :meth:`THttpServer.SetTerminate` - or the server being garbage
collected, or the interpreter exiting, which stops every live server before it
takes its modules apart - closes the socket and joins the thread.

A port that is already taken is not an error that ends the program: ROOT writes
its two lines about it and the server goes on with no engine, so a demo that
publishes its histograms still runs its fill loop and still exits.

Only a browser needs JSROOT, so the page is the one file served from elsewhere:
it names the JavaScript CDN :meth:`THttpServer.SetJSROOT` holds, and a server
whose location is empty refuses the page in a sentence naming that method.
"""

from __future__ import annotations

import atexit
import json
import mimetypes
import re
import socket
import sys
import threading
import weakref
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from urllib.parse import unquote

from ...errors import UnsupportedFeatureError
from ...plugins import lookup as provider
from ...winfo import INFOS
from ...writer import WBuffer, _record
from ..core.objects import TNamed, TObject
from ..core.strings import TString
from .access import Digest, Restrictions, login
from .callarg import NO_CACHE, THttpCallArg
from .commands import METHOD_COMMAND, argument, asked_for, filled, written_arguments
from .rootjson import object_json
from .sockets import SOCKET, SocketServing, file_answer, seen_through

__all__ = ["THttpServer"]

#: ROOT's version code, which ``/h.json`` reports: ``major << 16 | minor << 8 | patch``,
#: as ``ROOT_VERSION_CODE`` is built, for the ROOT whose endpoints these are.
ROOT_VERSION = (6 << 16) | (40 << 8) | 4

#: The kind and title ROOT gives the hierarchy's own root, and its name unless
#: ``?top=`` or ``SetTopName`` says otherwise.
SESSION_KIND = "ROOT.Session"
SESSION_TITLE = "ROOT http server"
TOP_NAME = "ROOT"

#: The kind of an item registered as a command, and the title ROOT writes for one.
COMMAND_KIND = "Command"

#: The kind an item ``CreateItem`` makes, which is a ``TFolder`` until a ``_kind``
#: field says otherwise - ``httpcontrol.C`` sets one to ``Text``.
ITEM_KIND = "ROOT.TFolder"

#: The CDN the browser page loads JSROOT from until :meth:`THttpServer.SetJSROOT` says
#: where a newer copy is: ROOT's own, which is what the tutorials' comments point at.
JSROOT_DEFAULT = "https://root.cern/js/latest"

#: The URL endings the server answers. Anything else is an object of the hierarchy,
#: so a name with a dot in it is still a name.
ENDPOINTS = ("h.json", "item.json", "root.json", "root.bin", "exe.json", "cmd.json",
             "exe.bin")  # fmt: skip

#: The schemes this can listen on. ``fastcgi:`` and ``https:`` are refused by name:
#: one needs a FastCGI socket and a web server in front of it, the other a certificate.
SCHEMES = ("http",)

#: The answer to a path nothing is registered at, which ROOT also sends empty.
NOT_FOUND = (404, "text/plain", b"Nothing is registered at that path")

#: The browser page, with the CDN JSROOT is loaded from and the hierarchy the tree is
#: drawn from filled in. ROOT's own page is the same shape; it holds the hierarchy so
#: that opening the page is one request, not two.
PAGE = """<!DOCTYPE html>
<html lang="en">
   <head>
      <meta charset="utf-8">
      <title>Online server</title>
      <script type="importmap">
      {{
        "imports": {{
          "jsroot": "{jsroot}/modules/main.mjs",
          "jsroot/core": "{jsroot}/modules/core.mjs",
          "jsroot/draw": "{jsroot}/modules/draw.mjs",
          "jsroot/gui": "{jsroot}/modules/gui.mjs",
          "jsroot/hpainter": "{jsroot}/modules/gui/HierarchyPainter.mjs",
          "jsroot/io": "{jsroot}/modules/io.mjs",
          "jsroot/tree": "{jsroot}/modules/tree.mjs"
        }}
      }}
      </script>
   </head>
   <body>
      <div id="onlineGUI">
         loading ...
      </div>
   </body>
   <script type="module">
      import {{ buildGUI, internals }} from 'jsroot/gui';
      internals.getCachedHierarchy = function() {{ return {hierarchy}; }};
      buildGUI('onlineGUI', 'online');
   </script>
</html>
"""


@dataclass(frozen=True)
class _Reply:
    """What the server answers one request with: a status, a type and the bytes."""

    status: int
    content_type: str
    body: bytes
    headers: tuple[tuple[str, str], ...] = ()
    #: The answer in pieces instead, each made as it is sent.
    pieces: Iterator[bytes] | None = None


@dataclass
class _Item:
    """One object of the hierarchy: ROOT's ``TFolder`` and what it holds."""

    name: str
    kind: str
    title: str = ""
    obj: Any = None
    method: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    childs: dict[str, _Item] = field(default_factory=dict)

    def kind_of(self) -> str:
        """The kind a client is told, which a ``_kind`` field may override."""
        return self.fields.get("_kind", self.kind)


def _split(path: str) -> list[str]:
    """The names a path walks through, its slashes and empty parts dropped."""
    return [part for part in unquote(path).split("/") if part]


def _object_name(obj: Any) -> str:
    """What an item is called: the object's own name, or its class's where it has none."""
    named = getattr(obj, "GetName", None)
    name = str(named()) if callable(named) else ""
    return name or type(obj).__name__


def _kind_of(obj: Any) -> str:
    """The kind an object is listed as, which is ``ROOT.`` and the class ROOT knows it by."""
    named = getattr(obj, "ClassName", None)
    return "ROOT." + (str(named()) if callable(named) else type(obj).__name__)


def _title_of(obj: Any) -> str:
    title = getattr(obj, "GetTitle", None)
    return str(title()) if callable(title) else ""


def _quoted(value: Any) -> str:
    """``value`` as a JSON string, with the solidus escaped as ROOT escapes it."""
    return json.dumps(value).replace("/", "\\/")


def _write(doc: Any, compact: int) -> str:
    """A JSON document at one of ROOT's four levels: two-space indented, unindented but
    one member to a line, and the two single-line forms."""
    level = abs(compact) % 10
    if level == 0:
        text = json.dumps(doc, indent=2, separators=(",", " : "))
    elif level == 1:
        text = json.dumps(doc, indent=0, separators=(",", " : "))
    elif level == 2:
        text = json.dumps(doc, separators=(",", " : "))
    else:
        text = json.dumps(doc, separators=(",", ":"))
    return text.replace("/", "\\/")


def _options(query: str) -> dict[str, str]:
    """The ``&``-separated options of a request, in the order they were given, which is
    the order a method's arguments are handed over in."""
    found: dict[str, str] = {}
    for part in re.split(r"[&;]", query):
        if not part:
            continue
        name, _, value = part.partition("=")
        found[name] = unquote(value)
    return found


def _compact(options: dict[str, str]) -> int:
    """The compact level a request asked for, which ROOT defaults to the indented one."""
    given = options.get("compact", "0")
    try:
        return int(given)
    except ValueError:
        return 0


def _value_json(value: Any) -> str:
    """What ``exe.json`` answers for the value a method returned, as ROOT prints it: a
    whole number as one, a real number in ``%e``, text quoted, and nothing as ``null``."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:e}"
    if isinstance(value, (str, TString)):
        return _quoted(str(value))
    raise UnsupportedFeatureError(
        f"THttpServer cannot answer exe.json with a {type(value).__name__}: ROOT writes "
        "a number, a piece of text or nothing, and this kit has no JSON for another "
        "return type. Call a method that returns one of those"
    )


def _json_reply(body: str) -> _Reply:
    return _Reply(200, "application/json", body.encode(), (("Cache-Control", NO_CACHE),))


def _refused(error: UnsupportedFeatureError) -> _Reply:
    return _Reply(501, "text/plain; charset=utf-8", str(error).encode(),
                  (("Cache-Control", NO_CACHE),))


def _forbidden(error: UnsupportedFeatureError) -> _Reply:
    return _Reply(403, "text/plain; charset=utf-8", str(error).encode(),
                  (("Cache-Control", NO_CACHE),))


class _Sniffer:
    """ROOT's ``TRootSniffer``: the tree of what a server publishes.

    Every item is a folder's or an object's, under one root, and every change is made
    with the server's lock held, since a browser may be reading the tree while the
    program behind it registers another histogram.
    """

    def __init__(self, top: str = TOP_NAME) -> None:
        self.top = _Item(top, SESSION_KIND, SESSION_TITLE)
        #: ROOT's default: a server publishes, and only a ``SetReadOnly(kFALSE)`` lets a
        #: browser call a method of an object, which would let anyone change it.
        self.readonly = True
        #: Who the request being answered comes from, if the server asked.
        self.user = ""
        self.restrictions = Restrictions()
        self._autoload = ""

    def SetAutoLoad(self, scripts: Any = "") -> None:
        """``SetAutoLoad``: the scripts, with a ``;`` between them, a browser loads with the
        tree. Those said to be in ``/currentdir/`` are served from the program's directory."""
        self._autoload = str(scripts)

    def GetAutoLoad(self) -> str:
        return self._autoload

    def Restrict(self, path: Any, options: Any) -> None:
        """``Restrict``: say whom an item, or all a folder holds, is ``visible=`` to or
        ``hidden=`` from, who may read it only (``readonly=``) or do anything with it
        (``allow=``), and which of its methods (``allow_method=``) anyone may call."""
        self.restrictions.add(_split(str(path)), _options(str(options)))

    def HasRestriction(self, path: Any) -> bool:
        return self.restrictions.covers(_split(str(path)))

    def CheckRestriction(self, path: Any) -> int:
        """``CheckRestriction``: 1 for an item that may only be read, 2 for one anything may be
        done with, and 0 for one no restriction says so much of."""
        return self.restrictions.access(_split(str(path)), self.user)

    # -- the tree ---------------------------------------------------------------------

    def find(self, path: str) -> _Item | None:
        """The item at ``path``, or ``None`` where nothing is."""
        item = self.top
        for name in _split(path):
            if name not in item.childs:
                return None
            item = item.childs[name]
        return item

    def _folder(self, names: list[str]) -> _Item:
        """The folder a registration goes in, its parents made on the way."""
        item = self.top
        for name in names:
            child = item.childs.get(name)
            if child is None:
                child = _Item(name, ITEM_KIND, f"{name}-folder")
                item.childs[name] = child
            item = child
        return item

    def register(self, subfolder: str, obj: Any) -> bool:
        """Put ``obj`` in ``subfolder``, under the name it carries."""
        folder = self._folder(_split(subfolder))
        name = _object_name(obj)
        folder.childs.pop(name, None)
        folder.childs[name] = _Item(name, _kind_of(obj), _title_of(obj), obj=obj)
        # ROOT's sniffer adds an object to a folder's list, which sets this bit, and ROOT
        # writes it in the JSON and in the streamed record alike.
        set_bit = getattr(obj, "SetBit", None)
        if callable(set_bit):
            set_bit(TObject.kMustCleanup)
        return True

    def unregister(self, obj: Any) -> bool:
        """Take ``obj`` out of the tree, wherever it is."""
        for item in self._walk(self.top):
            for name, child in list(item.childs.items()):
                if child.obj is obj:
                    del item.childs[name]
                    return True
        return False

    def _walk(self, item: _Item) -> Any:
        yield item
        for child in list(item.childs.values()):
            yield from self._walk(child)

    def command(self, cmdname: str, method: str, icon: str | None) -> bool:
        """Publish ``method`` as a command under ``cmdname``.

        An icon written ``button;path`` marks the command *fast*, which is what makes a
        browser draw it on the toolbar rather than in the tree, and gives it that icon;
        a plain ``button`` is only the icon ROOT's own tutorials pass. A command with
        ``%arg1%`` in it has the browser ask for that argument first.
        """
        names = _split(cmdname)
        if not names:
            return False
        folder = self._folder(names[:-1])
        item = _Item(names[-1], COMMAND_KIND, f"command {method}", method=method)
        icon = icon or ""
        if icon.startswith("button;"):
            item.fields["_fastcmd"] = "true"
            icon = icon[len("button;"):]
        if icon:
            item.fields["_icon"] = icon
        if asked_for(method):
            item.fields["_numargs"] = str(asked_for(method))
        folder.childs[names[-1]] = item
        return True

    def create(self, fullname: str, title: str) -> bool:
        """Make an item for a program to fill with fields, which has no object behind it."""
        names = _split(fullname)
        if not names:
            return False
        folder = self._folder(names[:-1])
        folder.childs[names[-1]] = _Item(names[-1], ITEM_KIND, title)
        return True

    def hide(self, fullname: str, hide: bool = True) -> bool:
        """Mark an item hidden, which browsers leave out of the tree they draw."""
        item = self.find(fullname)
        if item is None:
            return False
        if hide:
            item.fields["_hidden"] = "true"
        else:
            item.fields.pop("_hidden", None)
        return True

    def set_field(self, fullname: str, name: str, value: str) -> bool:
        """Set one field of an item, which is what a browser reads beside an object -
        ``_monitoring``, ``_drawopt``, the text of a ``Text`` item."""
        item = self.find(fullname)
        if item is None:
            return False
        item.fields[name] = str(value)
        return True

    def field(self, fullname: str, name: str) -> str | None:
        """One field of an item, or ``None`` where it has not been set."""
        item = self.find(fullname)
        return None if item is None else item.fields.get(name)

    # -- what the endpoints ask for -----------------------------------------------------

    def doc(self, parts: list[str], childs: bool) -> dict[str, Any]:
        """The item at a path as JSON, with ROOT's version, the scripts to load with the tree
        and who is asking: those are one session's, and said only of the item asked for."""
        item = self.find("/".join(parts)) or self.top
        told = self._told(item, parts, childs)
        held = {"_name": told.pop("_name"), "_root_version": ROOT_VERSION}
        if self._autoload:
            held["_autoload"] = self._autoload
        if childs and self.user:
            held["_username"] = self.user
        return {**held, **told}

    def _told(self, item: _Item, parts: list[str], childs: bool) -> dict[str, Any]:
        """An item's name, its kind, the fields that say how to draw it, and - for a folder -
        its children, but for those hidden from whoever is asking.

        ROOT tells a browser drawing the tree only the fields that decide how an item looks -
        the ones it spells with a leading ``_`` - and gives the item's own value, the text of
        a ``Text`` item say, only to a client that asks for that item alone.
        """
        held: dict[str, Any] = {"_name": item.name, "_kind": item.kind_of(), "_title": item.title}
        for name, value in item.fields.items():
            if not childs or name.startswith("_"):
                held[name] = value
        if childs and item.childs:
            below = [([*parts, name], child) for name, child in item.childs.items()]
            held["_childs"] = [self._told(child, path, True) for path, child in below
                               if not self.restrictions.hidden(path, self.user)]  # fmt: skip
        return held


class _Gone:
    """What a request finds when the server that answered for it has been dropped: a
    socket can hand over one last request between the close and the thread's end."""

    def admitted(self, method: str, address: str, header: str | None) -> str:
        """Anyone: there is nothing here to keep from them."""
        return ""

    def answer(self, path: str, options: str = "", user: str = "") -> _Reply:
        return _Reply(503, "text/plain; charset=utf-8",
                      b"The server that answered here has stopped")  # fmt: skip

    def handler_at(self, path: str, user: str = "") -> None:
        """No web socket is here any more."""

    def process_ws(self, handler: Any, arg: THttpCallArg) -> bool:
        """Nothing more is asked of a handler whose server has gone."""
        return False


class _Handler(BaseHTTPRequestHandler):
    """One request: routed by the server it belongs to, and answered with what it says."""

    server_version = "xrdroot"
    sys_version = ""
    #: One request per connection: a browser that keeps the connection open would
    #: otherwise hold a thread of the pool with nothing to do.
    protocol_version = "HTTP/1.0"

    def do_GET(self) -> None:
        if self.path.partition("?")[0].endswith("/" + SOCKET):
            self._socket()
        else:
            self._serve(body=True)

    def do_HEAD(self) -> None:
        self._serve(body=False)

    def do_POST(self) -> None:
        self._serve(body=False, status=405)

    def log_message(self, fmt: str, *args: Any) -> None:
        """Silence: ROOT's server logs at its own level, and a test run's stderr is not
        the place for a browser's requests."""

    def _socket(self) -> None:
        """Be a web socket for as long as the browser holds it open, if it may."""
        user = self._admitted()
        if user is None:
            return
        try:
            refused = seen_through(self, cast(_Server, self.server), user)
        except UnsupportedFeatureError as why:
            refused = 501, str(why)
        if refused is not None:
            self._send(_Reply(refused[0], "text/plain; charset=utf-8", refused[1].encode(),
                              (("Sec-WebSocket-Version", "13"),)))  # fmt: skip

    def _serve(self, body: bool, status: int = 0) -> None:
        if status:
            self._send(_Reply(status, "text/plain", b"Only GET is served by this server"))
            return
        user = self._admitted()
        if user is not None:
            self._send(cast(_Server, self.server).owner.answer(self.path, user=user), body)

    def _admitted(self) -> str | None:
        """Whose request this is, empty where the server does not ask; a request that does not
        show whose it is is told to, and gets nothing else."""
        owner = cast(_Server, self.server).owner
        said = self.headers.get("Authorization")
        user = owner.admitted(self.command, self.path, said)
        if user is None:
            self._send(_Reply(401, "text/plain; charset=utf-8", b"This server asks for a login",
                              (("WWW-Authenticate", owner.challenge(said)),
                               ("Cache-Control", NO_CACHE))))  # fmt: skip
        return cast("str | None", user)

    def _send(self, reply: _Reply, body: bool = True) -> None:
        self.send_response(reply.status)
        self.send_header("Content-Type", reply.content_type)
        if reply.pieces is None:  # else the closing of the connection says it is all there
            self.send_header("Content-Length", str(len(reply.body)))
        for name, value in reply.headers:
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.writelines([reply.body] if reply.pieces is None else reply.pieces)


class _Server(ThreadingHTTPServer):
    """The socket and the threads, holding the server whose tree they answer for - and
    holding it weakly, so that a program which drops its server takes the socket with
    it: a strong field here would keep the server alive for as long as the thread runs."""

    daemon_threads = True

    #: How long one turn of the loop waits for a request before it looks at ``stopping``.
    #: ROOT's engine wakes on its own queue; a socket has to be asked, and a tenth of a
    #: second is short enough that stopping a server is not something a test waits for.
    timeout = 0.1

    def __init__(self, address: tuple[str, int], owner: THttpServer) -> None:
        self._owner = weakref.ref(owner)
        #: Set to end the loop, which is how a server is stopped from another thread -
        #: or from the interpreter, which cannot wait for a daemon thread to notice.
        self.stopping = threading.Event()
        #: The connections that are web sockets, each with a thread waiting to hear from it.
        self.sockets: set[socket.socket] = set()
        super().__init__(address, _Handler)
        self.thread = threading.Thread(target=self.serve, daemon=True,
                                       name=f"THttpServer:{self.server_address[1]}")  # fmt: skip

    @property
    def owner(self) -> Any:
        """The server answering a request, or the stand-in once one has been dropped."""
        return self._owner() or _Gone()

    def start(self) -> None:
        """Answer from a thread of the server's own, so that the caller goes on filling
        the histograms a browser is reading."""
        self.thread.start()

    def serve(self) -> None:
        """Answer requests until the server is stopped, one turn of the loop at a time.

        A turn that fails is the socket going away under the loop, which is the stop it
        was waiting for, so the loop ends rather than asking a closed socket for more.
        """
        while not self.stopping.is_set():
            try:
                self.handle_request()
            except (OSError, ValueError):
                return

    def stop(self) -> None:
        """End the loop and close the socket, so that nothing holds the port.

        The loop looks at ``stopping`` every tenth of a second, so the join ends at once
        rather than waiting for a request that may never come - and it is skipped where
        the loop has already ended, and where the interpreter is going, since a daemon
        thread cannot be waited for by then.
        """
        self.stopping.set()
        if self.thread.is_alive() and not sys.is_finalizing():
            self.thread.join(timeout=5)
        self.server_close()
        for held in list(self.sockets):
            try:
                held.shutdown(socket.SHUT_RDWR)
            except OSError:  # the browser hung up first
                continue


@dataclass(frozen=True)
class _Engine:
    """Where a server listens, and the options its URL carried."""

    host: str
    port: int
    options: dict[str, str]


def _address(text: str) -> tuple[str, int]:
    """``host:port``, ``port``, or ``host:0`` for a port the system picks.

    ROOT's URLs are written both ways - ``http:8080`` and ``http://localhost:8080`` - so
    the slashes of the second, and the trailing slash of a URL copied from a browser,
    are dropped: what is left is the host and the port a socket binds.
    """
    where = text.rstrip("/")
    host, _, port = where.rpartition(":")
    if not port:
        host, port = "", where
    if not port.isdigit():
        raise UnsupportedFeatureError(
            f"THttpServer cannot listen at {text!r}: an engine's URL is "
            "'http:port' or 'http:host:port', and the port is a number. Write "
            "THttpServer('http:8080'), or 'http:127.0.0.1:8080' for the loopback only"
        )
    return host.strip("[]").strip("/") or "127.0.0.1", int(port)


def _engine(text: str) -> _Engine:
    """The engine a URL names: the scheme, where to listen, and the options after ``?``.

    Only ``http`` is served here. A ``fastcgi:`` engine needs a web server to hand it
    sockets and an ``https:`` one a certificate, and both are refused by name rather
    than started wrong.
    """
    scheme, _, rest = text.partition(":")
    if scheme.lower() not in SCHEMES:
        raise UnsupportedFeatureError(
            f"THttpServer cannot run a {scheme!r} engine: this server speaks plain HTTP "
            "from Python's own http.server. Use 'http:port', and put the web server or "
            "the TLS terminator in front of it"
        )
    where, _, query = rest.partition("?")
    host, port = _address(where)
    return _Engine(host, port, _options(query))


#: The servers listening now, held weakly so that a program dropping one is not the
#: thing keeping it alive. The interpreter stops them all through this before it takes
#: its modules apart: by then a daemon thread can no longer be waited for, and a socket
#: that nobody closed still holds its port.
LIVE: weakref.WeakSet[THttpServer] = weakref.WeakSet()


def _stop_live_servers() -> None:
    """Stop every server still listening, so that the interpreter goes with no port
    held open behind it."""
    for server in list(LIVE):
        server.SetTerminate()


atexit.register(_stop_live_servers)


class THttpServer(TNamed, SocketServing):
    """ROOT's ``THttpServer``: the objects registered with it, served over HTTP."""

    _sniffer: _Sniffer

    def __init__(self, engine: str = "http:8080") -> None:
        """Listen where the engine URL says, and answer from a thread of its own.

        The URL is ROOT's: ``http:port`` or ``http:host:port`` - ``http://host:port`` is
        the same URL written the way a browser writes it - then ``?`` and the options
        ``top=``, which names the root of the hierarchy, ``rw``, which lets a browser
        call the published objects' methods, ``cors`` or ``cors=origin``, which is
        :meth:`SetCors`, ``auth_file=`` with ``auth_domain=``, which ask for a login
        (:class:`.access.Digest`), and ``thrds=N``, which is accepted and changes nothing here
        - ROOT keeps a pool of N worker threads, and every request is already a thread of
        its own.
        """
        super().__init__("http", SESSION_TITLE)
        self._engine = _engine(engine)
        self._sniffer = _Sniffer(self._engine.options.get("top", TOP_NAME))
        self._sniffer.readonly = self._engine.options.get("rw") is None
        self._login: Digest | None = login(self._engine.options)
        self._locations: dict[str, str] = {}
        self._jsroot = JSROOT_DEFAULT
        self._default_page = ""
        self._terminated = False
        self._lock = threading.RLock()
        self._without_sockets()
        if "cors" in self._engine.options:
            self.SetCors(self._engine.options["cors"] or "*")
        self._httpd: _Server | None = None
        LIVE.add(self)
        self._listen()

    def _listen(self) -> None:
        """Open the socket and start the thread that answers from it.

        A port already in use leaves the server with no engine rather than ending the
        program: that is what ROOT does, in the same two lines, and a macro that
        publishes its histograms while it fills them is worth running even when the
        browser cannot reach it.
        """
        print(f"Info in <THttpEngine::Create>: Starting HTTP server on port "
              f"{self._engine.port}", file=sys.stderr)
        try:
            httpd = _Server((self._engine.host, self._engine.port), self)
        except OSError as refused:
            print(f"Error in <THttpEngine::Log>: cannot bind to {self._engine.port}: "
                  f"{refused.errno} ({refused.strerror})", file=sys.stderr)
            return
        self._httpd = httpd
        httpd.start()

    # -- the engine --------------------------------------------------------------------

    def IsAnyEngine(self) -> bool:
        """Is the socket listening? A server whose port was taken has no engine, and
        neither has one whose thread has been stopped."""
        return not self._terminated and self._httpd is not None

    def GetPort(self) -> int:
        """The port being listened on, which is the one the system picked when the URL
        asked for port 0 - and 0 when nothing is listening at all."""
        return 0 if self._httpd is None else int(self._httpd.server_address[1])

    def GetBindAddr(self) -> str:
        """The address being listened on, which is the loopback unless the URL named one."""
        return "" if self._httpd is None else str(self._httpd.server_address[0])

    def SetTerminate(self) -> None:
        """Stop serving, close the socket and join the thread, so that nothing is left
        running and nothing holds the port.

        The loop is never the caller of this, and it waits a tenth of a second at most
        for a request before it looks at the flag this sets, so the join ends at once
        rather than waiting for a request that may never come. The thread is a daemon
        as well, for the program that exits without stopping its server - though the
        interpreter stops every live server before it takes its modules apart, since a
        daemon thread cannot be relied on then.
        """
        if self._terminated:
            return
        self._terminated = True
        if self._httpd is not None:
            self._httpd.stop()

    def IsTerminated(self) -> bool:
        return self._terminated

    def __del__(self) -> None:
        """A server nobody holds stops: the thread is a daemon, but the socket is not."""
        try:
            self.SetTerminate()
        except Exception:
            pass

    def __enter__(self) -> THttpServer:
        return self

    def __exit__(self, *_: Any) -> None:
        self.SetTerminate()

    # -- what it publishes -------------------------------------------------------------

    def GetSniffer(self) -> _Sniffer:
        """The tree of items a request is answered from."""
        return self._sniffer

    def Register(self, subfolder: str, obj: Any) -> bool:
        """Publish ``obj`` in ``subfolder``, under the name it carries."""
        with self._lock:
            return self._sniffer.register(subfolder, obj)

    def Unregister(self, obj: Any) -> bool:
        """Withdraw ``obj``, wherever it was published."""
        with self._lock:
            return self._sniffer.unregister(obj)

    def RegisterCommand(self, cmdname: str, method: str, icon: str = "") -> bool:
        """Publish ``method`` as a button: a C++ call, or ``/path/->Method(args)`` for one
        of the published objects' own methods. The browser asks for each ``%arg1%``,
        ``%arg2%`` and on that the call has in it, and the call is made with the answers."""
        with self._lock:
            return self._sniffer.command(str(cmdname), str(method), icon or None)

    def Hide(self, fullname: str, hide: bool = True) -> bool:
        """Hide an item from the tree a browser draws, which keeps it as a button."""
        with self._lock:
            return self._sniffer.hide(fullname, hide)

    def CreateItem(self, fullname: str, title: str) -> bool:
        """Make an item a program fills with fields - a ``Text`` one, a ``Draw`` one."""
        with self._lock:
            return self._sniffer.create(fullname, title)

    def SetItemField(self, fullname: str, name: str, value: Any) -> bool:
        """Set one field of an item."""
        with self._lock:
            return self._sniffer.set_field(fullname, name, value)

    def GetItemField(self, fullname: str, name: str) -> str | None:
        """One field of an item, or ``None``."""
        with self._lock:
            return self._sniffer.field(fullname, name)

    def SetReadOnly(self, readonly: bool = True) -> None:
        """Say whether a browser may call the published objects' own methods; a command
        is run either way, since publishing one is the program's own decision."""
        self._sniffer.readonly = bool(readonly)

    def IsReadOnly(self) -> bool:
        return self._sniffer.readonly

    def SetTopName(self, top: str) -> None:
        """Rename the root of the hierarchy, which is the name a browser draws first."""
        self._sniffer.top.name = str(top)

    def GetTopName(self) -> str:
        return self._sniffer.top.name

    def SetJSROOT(self, location: str) -> None:
        """Where the browser page loads JSROOT from: a CDN, or an empty string for a
        server that refuses the page."""
        text = str(location).rstrip("/")
        if text and not text.startswith(("http://", "https://", "/")):
            raise UnsupportedFeatureError(
                f"THttpServer cannot load JSROOT from {location!r}: a page fetches its "
                "JavaScript from an http or https URL. Give one, such as "
                "'https://root.cern/js/latest', or an empty string to refuse the page"
            )
        self._jsroot = text

    def SetDefaultPage(self, filename: str = "") -> None:
        """Serve this file, rather than the built-in page, at ``/``."""
        self._default_page = str(filename)

    def Restrict(self, path: Any, options: Any) -> None:
        """``Restrict``: what the sniffer's is."""
        with self._lock:
            self._sniffer.Restrict(path, options)

    def AddLocation(self, prefix: Any, path: Any) -> None:
        """``AddLocation``: serve the files of a directory, and of those in it, below
        ``prefix`` - but none that is hidden, and none a link takes outside it."""
        with self._lock:
            self._locations[unquote(str(prefix)).strip("/")] = str(path)

    def _located(self, address: str) -> THttpCallArg | None:
        """The file an address names in one of the places the program serves files from."""
        asked = unquote(address).strip("/")
        if f"/{asked}" in self._sniffer.GetAutoLoad().split(";"):
            found = file_answer("", asked.removeprefix("currentdir/"))
            if asked.startswith("currentdir/") and found is not None:
                return found
        for prefix, directory in self._locations.items():
            if asked.startswith(f"{prefix}/" if prefix else ""):
                return file_answer(directory, asked[len(prefix) :].lstrip("/"))
        return None

    # -- who is asking -----------------------------------------------------------------

    def admitted(self, method: str, address: str, header: str | None) -> str | None:
        """Whose request this is: no one's in particular on a server with no login, and
        ``None`` for one that does not show whose it is on a server with one."""
        return "" if self._login is None else self._login.user(method, address, header)

    def challenge(self, header: str | None) -> str:
        """What a browser is sent to have it ask for a name and a password."""
        return "" if self._login is None else self._login.challenge(header)

    # -- answering a request -----------------------------------------------------------

    def SetTimer(self, ms: int = 100, mode: bool = True) -> None:
        """``SetTimer``: how often ROOT's server looks for requests between the program's own
        work. This one has a thread that waits for them, so it does not wait any longer."""

    def MissedRequest(self, arg: THttpCallArg) -> None:
        """``MissedRequest``: asked of every request nothing here answers, for a class made from
        this one to; on its own a server says that there is nothing at that path."""
        arg.Set404()

    def _ask(self, arg: THttpCallArg) -> None:
        with self._lock:
            self.MissedRequest(arg)

    def _otherwise(self, address: str, query: str, user: str) -> _Reply:
        """The answer of a web socket's handler, or else a file the program serves, or else
        what its ``MissedRequest`` says."""
        arg = self._handler_answer(address, query, user) or self._located(address)
        if arg is None:
            return self._missed(address, query, user)
        return _Reply(200, arg.GetContentType(), arg.GetContent(), arg.headers())

    def _missed(self, address: str, query: str, user: str) -> _Reply:
        """What the program's own ``MissedRequest`` answers, whole or in pieces."""
        arg = THttpCallArg()
        arg.SetPathAndFileName(unquote(address))
        arg.SetQuery(query)
        arg.SetUserName(user)
        self._ask(arg)
        if arg.Is404():
            return _Reply(*NOT_FOUND)
        headers = (*arg.headers(), ("Cache-Control", NO_CACHE))
        pieces = arg.pieces(self._ask) if arg.IsChunked() else None
        return _Reply(200, arg.GetContentType(), arg.GetContent(), headers, pieces)

    def ProcessRequests(self) -> int:
        """ROOT's own poll of its request queue. This server has a thread of its own, so
        there is never one waiting, which is what ROOT answers for a threaded engine."""
        return 0

    def ExecuteHttp(self, path: str, options: str = "") -> TString | None:
        """Answer a request without a socket, as a macro that wants to see the JSON does:
        the body for a path that is answered, and ``None`` for one nothing is at."""
        reply = self.answer(path, options)
        if reply.status == 404:
            return None
        return TString(reply.body.decode())

    def answer(self, path: str, options: str = "", user: str = "") -> _Reply:
        """The reply to one request, by the URL it asked for, the options it carried and who
        it comes from."""
        address, _, query = str(path).partition("?")
        asked = _options(f"{query}&{options}")
        parts = _split(address)
        try:
            with self._lock:
                self._sniffer.user = user
                reply = _Reply(*NOT_FOUND) if self._only else self._route(parts, asked)
            if reply.status == 404:
                reply = self._otherwise(address, query, user)
            return replace(reply, headers=(*reply.headers, *self._cors_headers()))
        except UnsupportedFeatureError as refusal:
            return _refused(refusal)

    def _route(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """Which endpoint a path asks for, and the handler for it."""
        if not parts:
            return self._page()
        if parts[-1] not in ENDPOINTS:
            return _Reply(*NOT_FOUND)
        handler = getattr(self, "_endpoint_" + parts[-1].replace(".", "_"))
        return cast(_Reply, handler(parts[:-1], options))

    def _item(self, parts: list[str]) -> _Item | None:
        """The item at a path, or ``None`` where there is none for whoever is asking."""
        sniffer = self._sniffer
        if sniffer.restrictions.hidden(parts, sniffer.user):
            return None
        return sniffer.find("/" + "/".join(parts))

    # -- the endpoints ----------------------------------------------------------------

    def _endpoint_h_json(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """The hierarchy under one folder, which is what a browser's tree is made of."""
        item = self._item(parts)
        if item is None:
            return _Reply(*NOT_FOUND)
        return _json_reply(_write(self._sniffer.doc(parts, True), _compact(options)))

    def _endpoint_item_json(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """One item's fields, and none of its children."""
        item = self._item(parts)
        if item is None:
            return _Reply(*NOT_FOUND)
        return _json_reply(_write(self._sniffer.doc(parts, False), _compact(options)))

    def _endpoint_root_json(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """One object, as ROOT's ``TBufferJSON`` writes it."""
        item = self._item(parts)
        if item is None or item.obj is None:
            return _Reply(*NOT_FOUND)
        return _json_reply(object_json(item.obj, _compact(options)))

    def _endpoint_root_bin(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """One object, streamed as ROOT's ``TBufferFile`` holds it: the byte count, the
        class's version, then its members. ``MVersion`` is the class's checksum, which a
        client compares to know whether its own description is the same one."""
        item = self._item(parts)
        if item is None or item.obj is None:
            return _Reply(*NOT_FOUND)
        classname = _kind_of(item.obj).removeprefix("ROOT.")
        members = getattr(getattr(item.obj, "_xrd", None), "members", None)
        if classname not in INFOS or not isinstance(members, dict):
            raise UnsupportedFeatureError(
                f"THttpServer cannot stream a {classname} as root.bin: the record of an "
                "object is written by xrdroot's file writer, which carries a layout for "
                "histograms, graphs, functions and strings. Ask for root.json instead"
            )
        buf = WBuffer()
        _record(buf, classname, members, {})
        return _Reply(200, "application/x-binary", bytes(buf.data),
                      (("RootClassName", classname), ("MVersion", str(INFOS[classname][0])),
                       ("Cache-Control", NO_CACHE)))  # fmt: skip

    def _may_call(self, parts: list[str], name: str) -> bool:
        """May whoever is asking call this method of the item? Where no restriction says, it
        is whether the server is read-only that does."""
        sniffer = self._sniffer
        access = sniffer.restrictions.access(parts, sniffer.user) or (1 if sniffer.readonly else 2)
        return access == 2 or sniffer.restrictions.allows(parts, name)

    def _endpoint_exe_json(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """The value one of an object's methods returns, which only a writable server
        will run, or one whose program lets this method be called with ``Restrict``: a
        method may change the object, or the file behind it."""
        item = self._item(parts)
        if item is None or item.obj is None:
            return _Reply(*NOT_FOUND)
        name = options.get("method", "")
        if not self._may_call(parts, name):
            return _forbidden(UnsupportedFeatureError(
                "THttpServer is read-only, so it does not call an object's method: the "
                "server's program decides what may run, and every published method "
                "could change it. Call THttpServer::SetReadOnly(kFALSE) to allow it, or "
                "THttpServer::Restrict(path, 'allow_method=GetTitle') to allow one method"
            ))
        if not name:
            return _Reply(*NOT_FOUND)
        arguments = [argument(value) for key, value in options.items()
                     if key not in ("method", "compact")]  # fmt: skip
        try:
            method = getattr(item.obj, name)
        except AttributeError:
            return _Reply(*NOT_FOUND)
        return _json_reply(_value_json(method(*arguments)))

    def _endpoint_exe_bin(self, parts: list[str], options: dict[str, str]) -> _Reply:
        raise UnsupportedFeatureError(
            "THttpServer cannot answer exe.bin: ROOT streams a method's return value as "
            "binary there, and this server writes the JSON of a value only. Ask for "
            "exe.json"
        )

    def _endpoint_cmd_json(self, parts: list[str], options: dict[str, str]) -> _Reply:
        """Run a command, which is how a browser drives a read-only server: the answer is
        ``0`` when it ran and ``false`` when the item is not a command, it is not for
        whoever is asking, an argument is missing or it could not run, which is what
        ROOT answers for them all."""
        item = self._item(parts)
        restrictions, user = self._sniffer.restrictions, self._sniffer.user
        if item is None or not item.method or restrictions.access(parts, user) == 1:
            return _json_reply("false")
        method = filled(item.method, options)
        return _json_reply("0" if method and self._run_command(method) else "false")

    def _run_command(self, method: str) -> bool:
        """Run a command's method: on the object a ``/path/->Method(args)`` names, or as a
        C++ statement through the interpreter, which is what ROOT's CINT does with one."""
        named = METHOD_COMMAND.match(method.strip())
        if named is not None:
            return self._call_named(named.group("path"), named.group("name"),
                                    named.group("args"))  # fmt: skip
        return self._interpret(method)

    def _call_named(self, path: str, name: str, args: str) -> bool:
        """Call one method of one published object, its arguments as they are written."""
        item = self._sniffer.find("/" + path.strip("/"))
        if item is None or item.obj is None:
            return False
        method = getattr(item.obj, name, None)
        if method is None:
            return False
        method(*written_arguments(args))
        return True

    def _interpret(self, statement: str) -> bool:
        """Run a C++ statement as the interpreter runs one, which a kit with no
        interpreter installed cannot do."""
        process = provider("interpreter.process_line")
        if process is None:
            raise UnsupportedFeatureError(
                f"THttpServer cannot run the command {statement!r}: it is a C++ statement, "
                "and nothing here has registered an interpreter to run one. Install the "
                "translator (xrdroot.pycint), or publish the work as a Python callable "
                "with THttpServer::RegisterCommand('/name', '/path/->Method()')"
            )
        process(statement, echo=False)
        return True

    # -- the page ---------------------------------------------------------------------

    def _page(self) -> _Reply:
        """The browser page: the published file when a program set one, and otherwise
        JSROOT from the CDN, with the hierarchy the tree is drawn from inside it."""
        if self._default_page:
            return self._file_page(self._default_page)
        if not self._jsroot:
            return _refused(UnsupportedFeatureError(
                "THttpServer has no JSROOT to draw the browser page with: the page is "
                "JavaScript, and this server ships none. Call "
                "THttpServer::SetJSROOT('https://root.cern/js/latest') - or any URL a "
                "browser can fetch JSROOT from - and ask again, or call "
                "SetDefaultPage('your.html') to serve a page of your own"
            ))
        hierarchy = _write(self._sniffer.doc([], True), 3)
        page = PAGE.format(jsroot=self._jsroot, hierarchy=hierarchy)
        return _Reply(200, "text/html; charset=utf-8", page.encode(),
                      (("Cache-Control", NO_CACHE),))

    def _file_page(self, filename: str) -> _Reply:
        """A page the program wrote, served as the type its suffix names."""
        try:
            with open(filename, "rb") as handle:
                body = handle.read()
        except OSError as absent:
            raise UnsupportedFeatureError(
                f"THttpServer cannot serve the default page {filename!r}: {absent.strerror}. "
                "SetDefaultPage names a file the program's own process can read"
            ) from None
        kind = mimetypes.guess_type(filename)[0] or "text/html"
        return _Reply(200, kind, body, (("Cache-Control", NO_CACHE),))
