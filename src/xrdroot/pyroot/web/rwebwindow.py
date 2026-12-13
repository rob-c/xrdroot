"""``RWebWindow``: ROOT 7's window in a web browser - its page, and the messages the two send.

In batch mode, which is how a macro is run here, ROOT ignores ``Show()`` without a word: no
browser is started and nobody connects. So here. But a window may also be given an address:
``GetUrl()`` starts the one server all windows share, on the loopback, and whoever opens that
address in a browser has the window. ROOT's own pages talk to it, for it speaks what JSROOT's
``connectWebWindow`` does (:mod:`.windowconn`).

What a browser sends is kept until the program has a moment - ``gSystem->ProcessEvents()``,
``Sync``, ``WaitFor``, ``Run`` - and its callbacks are called then, in the program's own thread;
or at once, in the connection's, after ``UseServerThreads`` or ``StartThread``.
"""

from __future__ import annotations

import random
import socket
import threading
import time
import weakref
from collections import deque
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

from ...errors import UnsupportedFeatureError
from ..core import events
from ..core.environ import gEnv
from ..core.messages import Error
from ..core.net import _bytes_of
from ..core.system import gSystem
from .callarg import THttpCallArg
from .httpserver import THttpServer
from .windowconn import WindowConnection, new_key
from .wshandler import THttpWSHandler

__all__ = ["RWebWindow", "RWebWindowsManager"]

#: The ports ROOT tries one of for its windows, unless ``.rootrc`` says otherwise.
PORTS = (8800, 9800)
#: How long a window waits for an answer unless told, in seconds.
PATIENCE = 50.0
#: What a wait that ran out of time comes to.
TIMED_OUT = -3
#: How long a wait sleeps between two looks for an answer, in seconds.
NAP = 0.001


def _shown(what: str, given: Any) -> int:
    """``Show``: nothing, as in ROOT's batch mode, unless a browser was asked for all the same."""
    if "headless" in str(given).lower():
        raise UnsupportedFeatureError(
            f"{what}::Show({str(given)!r}) starts a web browser without a screen and talks to the "
            "page in it, and xrdroot runs no browser; Show() with no argument is ignored, as ROOT "
            "ignores it in batch mode, RWebWindow::GetUrl() gives an address to open in a browser "
            "of your own, and TCanvas::SaveAs writes a picture without one"
        )
    return 0


class RWebWindowsManager:
    """``RWebWindowsManager``: the server of the web windows, started when one needs it."""

    _instance: RWebWindowsManager | None = None
    #: May one browser only have a window open at a time, whatever the window says?
    _single = True

    def __init__(self) -> None:
        self._server: THttpServer | None = None
        self._windows = 0
        #: What a browser keeps to itself, and signs its messages with beside the window's key.
        self.session = new_key()

    @staticmethod
    def Instance() -> RWebWindowsManager:
        if RWebWindowsManager._instance is None:
            RWebWindowsManager._instance = RWebWindowsManager()
        return RWebWindowsManager._instance

    @staticmethod
    def SetSingleConnMode(on: bool = True) -> None:
        """``SetSingleConnMode``: let only one browser have a window open, or as many as its
        ``SetConnLimit`` says."""
        RWebWindowsManager._single = bool(on)

    def CreateWindow(self) -> RWebWindow:
        return RWebWindow()

    def GetServer(self) -> THttpServer | None:
        """``GetServer``: the windows' server, null until one has been given an address."""
        return self._server

    def numbered(self) -> int:
        """The number the next window has, which names it."""
        self._windows += 1
        return self._windows

    def served(self) -> THttpServer:
        """The server, started if it is not there: for windows, and for nothing else."""
        if self._server is None or not self._server.IsAnyEngine():
            self._server = THttpServer(f"http:127.0.0.1:{_port()}")
            self._server.SetWSOnly()
        return self._server

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise UnsupportedFeatureError(
            f"RWebWindowsManager::{name} is not supported: xrdroot serves web windows on the "
            "loopback address and opens no browser for them; RWebWindow::GetUrl() gives an "
            "address to open one at"
        )


def _port() -> int:
    """The port ``WebGui.HttpPort`` names, or one of ROOT's that nobody listens on."""
    named = int(gEnv.GetValue("WebGui.HttpPort", 0))
    if named > 0:
        return named
    while True:
        port = random.SystemRandom().randrange(*PORTS)  # not a number of the macro's own seed
        with socket.socket() as tried:
            if tried.connect_ex(("127.0.0.1", port)) != 0:
                return port


class _WindowHandler(THttpWSHandler):
    """A window as its server sees it: held by its number, and not kept alive by it."""

    def __init__(self, name: str, window: RWebWindow) -> None:
        super().__init__(name, "RWebWindow websockets handler")
        self._window = weakref.ref(window)

    def GetDefaultPageContent(self) -> Any:
        window = self._window()
        return "" if window is None else window._page

    def VerifyDefaultPageContent(self, arg: THttpCallArg) -> None:
        super().VerifyDefaultPageContent(arg)
        window = self._window()
        if window is not None:
            window._looked_at(arg)

    def CanServeFiles(self) -> bool:
        return True

    def AllowMTProcess(self) -> bool:
        return True

    def ProcessWS(self, arg: THttpCallArg) -> bool:
        window = self._window()
        return window is not None and window._process(arg)


class RWebWindow:
    """``RWebWindow``: a page for a browser, what it is told, and what it answers."""

    def __init__(self) -> None:
        self._page, self._panel, self._size, self._place = "", "", (0, 0), (-1, -1)
        self._limit, self._version, self._user, self._token = 1, "", "", ""
        self._longest, self._patience, self._keyed = 10, PATIENCE, True
        #: What to call when a browser connects, sends something, and goes.
        self._callbacks: dict[str, Any] = {}
        self._manager = RWebWindowsManager.Instance()
        self._id = self._manager.numbered()
        self._handler = _WindowHandler(self.GetAddr(), self)
        self._lock = threading.RLock()
        self._made = 0
        self._awaited: list[WindowConnection] = []
        self._open: list[WindowConnection] = []
        #: What the callbacks are still to be told, and whether they are told it at once.
        self._news: deque[tuple[str, tuple[Any, ...]]] = deque()
        self._at_once = self._served = False

    @staticmethod
    def Create() -> RWebWindow:
        return RWebWindow()

    # -- what it is told ---------------------------------------------------------------

    def GetId(self) -> int:
        return self._id

    def GetManager(self) -> RWebWindowsManager:
        return self._manager

    def SetDefaultPage(self, page: Any) -> None:
        """``SetDefaultPage``: the page itself, or ``file:`` and the name of it."""
        self._page = str(page)

    def SetPanelName(self, name: Any) -> None:
        """``SetPanelName``: the openui5 panel shown, on ROOT's own page for one."""
        self._panel = str(name)
        self.SetDefaultPage("file:rootui5sys/panel/panel.html")

    def SetGeometry(self, width: int, height: int) -> None:
        self._size = (int(width), int(height))

    def GetWidth(self) -> int:
        return self._size[0]

    def GetHeight(self) -> int:
        return self._size[1]

    def SetPosition(self, x: int, y: int) -> None:
        self._place = (int(x), int(y))

    def GetX(self) -> int:
        return self._place[0]

    def GetY(self) -> int:
        return self._place[1]

    def SetConnLimit(self, limit: int = 0) -> None:
        """``SetConnLimit``: how many browsers may have it open at once; 0 for any number. It is
        one until ``RWebWindowsManager::SetSingleConnMode(false)``."""
        self._limit = int(limit)

    def GetConnLimit(self) -> int:
        return 1 if RWebWindowsManager._single else self._limit

    def SetConnToken(self, token: Any = "") -> None:
        """``SetConnToken``: what a browser is to give as ``token=`` beside its key."""
        self._token = str(token)

    def SetRequireAuthKey(self, on: bool) -> None:
        """``SetRequireAuthKey``: whether a browser needs the key ``GetUrl`` gives; without,
        whoever reaches the port may have the window."""
        self._keyed = bool(on)

    def IsRequireAuthKey(self) -> bool:
        return self._keyed

    def SetMaxQueueLength(self, length: int = 10) -> None:
        """``SetMaxQueueLength``: how many messages wait for a browser that is slow."""
        self._longest = int(length)

    def GetMaxQueueLength(self) -> int:
        return self._longest

    def SetOperationTmout(self, seconds: float = PATIENCE) -> None:
        self._patience = float(seconds)

    def GetOperationTmout(self) -> float:
        return self._patience

    def SetClientVersion(self, version: Any) -> None:
        """``SetClientVersion``: kept, to be asked back. ROOT has the browser fetch its JSROOT
        anew for another one, and here it comes from where ``THttpServer::SetJSROOT`` says."""
        self._version = str(version)

    def GetClientVersion(self) -> str:
        return self._version

    def SetUserArgs(self, args: Any) -> None:
        """``SetUserArgs``: JSON the page has from ``getUserArgs()``."""
        self._user = str(args)

    def GetUserArgs(self) -> str:
        return self._user

    def SetConnectCallBack(self, called: Any) -> None:
        self._callbacks["connect"] = called

    def SetDataCallBack(self, called: Any) -> None:
        self._callbacks["data"] = called

    def SetDisconnectCallBack(self, called: Any) -> None:
        self._callbacks["disconnect"] = called

    def SetCallBacks(self, connect: Any, data: Any, disconnect: Any = None) -> None:
        """``SetCallBacks``: what is called when a browser connects, sends something and goes."""
        self.SetConnectCallBack(connect)
        self.SetDataCallBack(data)
        self.SetDisconnectCallBack(disconnect)

    def Reset(self) -> None:
        """``Reset``: call nothing any more."""
        self._callbacks.clear()

    # -- where it is -------------------------------------------------------------------

    def GetAddr(self) -> str:
        return f"win{self._id}"

    def GetServer(self) -> THttpServer:
        """``GetServer``: the server the window is on, started if it is not there."""
        server = self._manager.served()
        if not self._served:
            self._served = True
            server.RegisterWS(self._handler)
            own = weakref.ref(self)
            events.join(self._handler, lambda: _turn(own))
            weakref.finalize(self, _withdrawn, self._handler, weakref.ref(server))
        return server

    def GetUrl(self, remote: bool = True) -> str:
        """``GetUrl``: an address that opens the window in one browser, once. With ``remote``
        false, what comes after another window's ``..`` in that window's own page."""
        server = self.GetServer()
        query = []
        if self._keyed:
            with self._lock:
                self._made += 1
                made = WindowConnection(self._made, new_key(), self._manager.session)
                self._awaited.append(made)
            query.append(f"key={made.key}")
        if self._token:
            query.append(f"token={self._token}")
        address = f"/{self.GetAddr()}/" + ("?" + "&".join(query) if query else "")
        if not remote:
            return address
        signed = f"#{self._manager.session}" if self._keyed else ""
        return f"http://localhost:{server.GetPort()}{address}{signed}"

    def Show(self, args: Any = "") -> int:
        """``Show``: 0, for no connection, since in batch mode ROOT ignores it."""
        return _shown("RWebWindow", args)

    def IsShown(self) -> bool:
        """``IsShown``: did ``Show`` open a browser? None does here."""
        return False

    def GetDisplayConnection(self) -> int:
        return 0

    # -- who has it open ---------------------------------------------------------------

    def _connections(self, number: int = 0) -> list[WindowConnection]:
        """Those open, or the one of this number."""
        with self._lock:
            return [one for one in self._open if number in (0, one.number)]

    def NumConnections(self, pending: bool = False) -> int:
        """``NumConnections``: how many browsers have it open - with ``pending``, or may yet."""
        with self._lock:
            return len(self._open) + (len(self._awaited) if pending else 0)

    def GetConnectionId(self, num: int = 0) -> int:
        held = self._connections()[int(num) : int(num) + 1]
        return held[0].number if held else 0

    def GetConnections(self, excluded: int = 0) -> list[int]:
        return [one.number for one in self._connections() if one.number != int(excluded)]

    def HasConnection(self, connection: int = 0, active: bool = True) -> bool:
        """``HasConnection``: has that browser, or any, the window open - or a key to it?"""
        if self._connections(int(connection)):
            return True
        with self._lock:
            return not active and any(int(connection) in (0, one.number) for one in self._awaited)

    def CloseConnection(self, connection: int) -> None:
        """``CloseConnection``: ask a browser to close the window, which it then does."""
        self._submit(int(connection), 0, "CLOSE")

    def CloseConnections(self) -> None:
        self.CloseConnection(0)

    # -- what is said to it ------------------------------------------------------------

    def CanSend(self, connection: int, direct: bool = True) -> bool:
        """``CanSend``: would a message go - with ``direct``, this moment, else before long?"""
        held = self._connections(int(connection))
        if direct:
            return bool(held) and all(one.credits > 0 and not one.queue for one in held)
        return bool(held) and all(len(one.queue) < self._longest for one in held)

    def GetSendQueueLength(self, connection: int) -> int:
        """``GetSendQueueLength``: how many messages wait for a browser; -1 if it is not there."""
        return max((len(one.queue) for one in self._connections(int(connection))), default=-1)

    def Send(self, connection: int, data: Any) -> None:
        """``Send``: text to a browser, or to every one for 0."""
        self._submit(int(connection), 1, str(data))

    def SendBinary(self, connection: int, data: Any, length: int | None = None) -> None:
        """``SendBinary``: bytes, the first ``length`` of them where that is said."""
        count = None if length is None else int(length)
        self._submit(int(connection), 1, _bytes_of(data, count))

    def _submit(self, number: int, channel: int, data: str | bytes) -> None:
        with self._lock:
            for one in self._connections(number):
                if channel and len(one.queue) >= self._longest:
                    Error("RWebWindow::SubmitData", "Maximum queue length achieved")
                    continue
                one.queue.append((channel, data))
                self._flush(one)

    def _flush(self, one: WindowConnection) -> None:
        def send(packets: list[str | bytes]) -> None:
            connection = self._handler._connection(one.socket)
            if connection is not None:
                connection.send(*packets)

        with self._lock:
            one.flush(send)

    # -- what it says ------------------------------------------------------------------

    def _looked_at(self, arg: THttpCallArg) -> None:
        """The page is asked for: by somebody with a key to it, or it is not there."""
        given = parse_qs(str(arg.GetQuery()))
        with self._lock:
            keys = {key for one in (*self._awaited, *self._open) for key in (one.key, one.next_key)}
        if self._keyed and not keys & set(given.get("key", ())):
            arg.Set404()
        elif self._user:
            page = arg.GetContent().decode("utf-8", "surrogateescape")
            call = "connectWebWindow({"
            page = page.replace(call, f"{call}user_args: {self._user},")
            arg.SetContent(page.encode("utf-8", "surrogateescape"))

    def _process(self, arg: THttpCallArg) -> bool:
        """What is done about a connection, in its own thread."""
        what = {"WS_CONNECT": self._asked, "WS_READY": self._came, "WS_DATA": self._said}
        done = what.get(arg.GetMethod(), self._went)(arg)
        if self._at_once:
            self._tell()
        return done

    def _invited(self, arg: THttpCallArg, first: bool) -> WindowConnection | None:
        """Whose key a request shows it has."""
        given = parse_qs(str(arg.GetQuery()))
        key, attempt = (given.get(name, [""])[0] for name in ("key", "ntry"))
        return next((one for one in self._awaited if one.expects(key, attempt, first)), None)

    def _asked(self, arg: THttpCallArg) -> bool:
        with self._lock:
            limit = self.GetConnLimit()
            if limit and len(self._open) >= limit:
                return False
            if self._token and parse_qs(str(arg.GetQuery())).get("token") != [self._token]:
                return False
            return not self._keyed or self._invited(arg, True) is not None

    def _came(self, arg: THttpCallArg) -> bool:
        with self._lock:
            one = self._invited(arg, False)
            if one is not None:
                self._awaited.remove(one)
            elif self._keyed:  # it has been let in by another connection since it asked
                return False
            else:
                self._made += 1
                one = WindowConnection(self._made, "", "")
            one.socket = arg.GetWSId()
            self._open.append(one)
            return True

    def _went(self, arg: THttpCallArg) -> bool:
        with self._lock:
            one = self._of(arg)
            if one is not None:
                self._open.remove(one)
                if one.ready == READY:
                    self._news.append(("disconnect", (one.number,)))
                if one.next_key:  # the page is being loaded again
                    one.again()
                    self._awaited.append(one)
        return True

    def _of(self, arg: THttpCallArg) -> WindowConnection | None:
        return next((one for one in self._open if one.socket == arg.GetWSId()), None)

    def _said(self, arg: THttpCallArg) -> bool:
        data = arg.GetPostData()
        message = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        with self._lock:
            one = self._of(arg)
            packet = None if one is None else one.packet(message)
            if one is None or packet is None:
                Error("RWebWindow::ProcessWS", "a message that is not signed, or not new, ignored")
                return False
            if packet.channel == 0:
                self._of_the_connection(one, packet.text)
            elif self._panel and one.ready < READY:
                self._panel_is(one, packet.text)
            elif packet.channel == 1:
                self._news.append(("data", (one.number, packet.text)))
            self._flush(one)
        return True

    def _of_the_connection(self, one: WindowConnection, text: str) -> None:
        """A word about the connection itself."""
        what, equals, said = text.partition("=")
        if what == "READY" and equals and not one.ready:
            self._opened(one, said)
        elif what == "GENERATE_KEY":
            self._renewed(one)

    def _opened(self, one: WindowConnection, said: str) -> None:
        """The page is up, and says whose key it has and whether it wants one to come back by."""
        renew, _, key = said.rpartition(";")
        if key != one.key:
            Error("RWebWindow::ProcessWS", "a page with the key of another was turned away")
            self._handler.CloseWS(one.socket)
            return
        if self._panel:
            one.ready = PANEL
            self._submit(one.number, 1, f"SHOWPANEL:{self._panel}")
        else:
            self._is_ready(one)
        if renew == "generate_key":
            self._renewed(one)

    def _panel_is(self, one: WindowConnection, text: str) -> None:
        """The page has its panel up, or could not."""
        if text == "PANEL_READY":
            self._is_ready(one)
        else:
            self._handler.CloseWS(one.socket)

    def _is_ready(self, one: WindowConnection) -> None:
        one.ready = READY
        self._news.append(("connect", (one.number,)))

    def _renewed(self, one: WindowConnection) -> None:
        one.next_key = new_key()
        self._submit(one.number, 0, f"NEW_KEY={one.next_key}")

    # -- the program's moment ----------------------------------------------------------

    def _tell(self) -> None:
        """Call the callbacks about all there is to say, in the order it happened."""
        while True:
            with self._lock:
                if not self._news:
                    return
                what, about = self._news.popleft()
                called = self._callbacks.get(what)
            if called is not None:
                called(*about)

    def Sync(self) -> None:
        """``Sync``: deal with what the browsers have sent, in this thread."""
        self._tell()

    def UseServerThreads(self) -> None:
        """``UseServerThreads``: call the callbacks in the connections' own threads, at once."""
        self._at_once = True

    StartThread = UseServerThreads

    def StopThread(self) -> None:
        """``StopThread``: call them when the program has a moment again."""
        self._at_once = False

    def AssignThreadId(self) -> None:
        """``AssignThreadId``: they are called in whichever thread asks for events."""

    def WaitFor(self, check: Callable[[float], Any]) -> Any:
        """``WaitFor``: deal with events until ``check``, given the seconds waited, answers
        anything but 0, and hand that back. Refused of a window nobody has the address of."""
        if not self.NumConnections(True) and (self._keyed or not self._served):
            raise UnsupportedFeatureError(
                "RWebWindow::WaitFor waits for an answer from a page in a web browser, and "
                "nobody has been given this window's address, so there would never be one; call "
                "GetUrl() first and open the address, or use WaitForTimed"
            )
        return self._waited(check, None)

    def WaitForTimed(self, check: Callable[[float], Any], duration: float | None = None) -> Any:
        """``WaitForTimed``: wait so many seconds at most, and come to -3 when they are up."""
        return self._waited(check, self._patience if duration is None else float(duration))

    def _waited(self, check: Callable[[float], Any], limit: float | None) -> Any:
        begun, spent = time.monotonic(), 0.0
        self.Sync()
        while not (found := check(spent)):
            gSystem.ProcessEvents()
            self.Sync()
            time.sleep(NAP)
            spent = time.monotonic() - begun
            if limit is not None and spent > limit:
                return TIMED_OUT
        return found

    def Run(self, seconds: float = 0.0) -> None:
        """``Run``: deal with events for so long, or for 0 until the browsers have all gone."""
        if float(seconds) > 0:
            self.WaitForTimed(lambda spent: 0, seconds)
        else:
            self.WaitFor(lambda spent: not self.NumConnections(True))

    def TerminateROOT(self) -> None:
        """``TerminateROOT``: end the program, at its next moment for events."""
        events.join(self, _ended)


#: How far a connection is whose panel has been asked for, and one the program may talk to.
PANEL, READY = 5, 10


def _turn(own: weakref.ref[RWebWindow]) -> None:
    """A window's part of the event loop's round, if it is there still."""
    window = own()
    if window is not None and not window._at_once:
        window.Sync()


def _withdrawn(handler: THttpWSHandler, server: weakref.ref[THttpServer]) -> None:
    """A window has gone: its address with it, and whoever had it open."""
    events.leave(handler)
    handler.SetDisabled()
    there = server()
    if there is not None:
        there.UnregisterWS(handler)
    while handler.GetNumWS():
        handler.CloseWS(handler.GetWS())


def _ended() -> None:
    raise SystemExit(0)
