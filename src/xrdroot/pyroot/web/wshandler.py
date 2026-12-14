"""``THttpWSHandler``: the program's end of the web sockets its pages hold open.

A class made from it says in ``ProcessWS`` what is done when a browser asks to connect, has
connected, sends something and goes; ``SendWS`` and its like send to a connection by its
number. Registered with a ``THttpServer``, it is found at its path in the hierarchy: its page
at ``<path>/``, and its socket at ``<path>/root.websocket``.

``ProcessWS`` is called in the thread of the connection it is about, one call at a time with
the server's other work - or, where ``AllowMTProcess`` says it may be, whenever there is
something to tell it.
"""

from __future__ import annotations

import itertools
import re
import socket
import threading
from collections.abc import Callable
from typing import Any

from ...errors import UnsupportedFeatureError
from ...websocket import WebSocket
from ..core.net import _bytes_of
from ..core.objects import TNamed
from .callarg import THttpCallArg

__all__ = ["THttpWSHandler"]

#: The numbers connections are known by, every handler's: 0 is none.
NUMBERS = itertools.count(1)

#: Where a page asks for the names JSROOT's modules are imported by.
IMPORTMAP = "<!--jsroot_importmap-->"
#: Those names, and the file of JSROOT's each stands for, as ROOT writes them.
MODULES = {
    "jsroot": "modules/main.mjs",
    "jsroot/core": "modules/core.mjs",
    "jsroot/d3": "modules/d3.mjs",
    "jsroot/draw": "modules/draw.mjs",
    "jsroot/geom": "modules/geom/TGeoPainter.mjs",
    "jsroot/gui": "modules/gui.mjs",
    "jsroot/hpainter": "modules/gui/HierarchyPainter.mjs",
    "jsroot/io": "modules/io.mjs",
    "jsroot/three": "modules/three.mjs",
    "jsroot/three_addons": "modules/three_addons.mjs",
    "jsroot/tree": "modules/tree.mjs",
    "jsroot/webwindow": "modules/webwindow.mjs",
    "jsrootsys/": "",
}


def with_imports(page: str, jsroot: str) -> str:
    """``page`` with JSROOT's names written in, indented as ROOT does, where it asks for them."""

    def written(asked: re.Match[str]) -> str:
        margin = asked.group(1)
        names = ",\n".join(
            f'{margin}    "{name}": "{jsroot}/{file}"' for name, file in MODULES.items()
        )
        return (
            f'{margin}<script type="importmap">\n{margin}{{\n{margin}  "imports": {{\n{names}\n'
            f"{margin}  }}\n{margin}}}\n{margin}</script>\n"
        )

    return re.sub(rf"([ \t]*){re.escape(IMPORTMAP)}", written, page)


class _Connection:
    """One web socket: its number, and the connection under it to end."""

    def __init__(self, number: int, messages: WebSocket, under: socket.socket) -> None:
        self.number, self.messages, self._under = number, messages, under

    def send(self, *messages: str | bytes) -> bool:
        """Send, and end a connection that takes no more, so that its reader hears of it."""
        sent = self.messages.send(*messages)
        if not sent:
            self._shut(socket.SHUT_RDWR)
        return sent

    def end(self) -> None:
        """Say goodbye, and that nothing follows it; the client hangs up."""
        self.messages.close()
        self._shut(socket.SHUT_WR)

    def _shut(self, how: int) -> None:
        try:
            self._under.shutdown(how)
        except OSError:  # it has gone already
            return


class THttpWSHandler(TNamed):
    """``THttpWSHandler(name, title)``: made from, with a ``ProcessWS`` of the program's own."""

    def __init__(self, name: Any = "", title: Any = "", syncmode: bool = True) -> None:
        super().__init__(name, title)
        self._sync, self._disabled = bool(syncmode), False
        self._held = threading.Lock()
        self._connections: list[_Connection] = []

    # -- the program's own -------------------------------------------------------------

    def ProcessWS(self, arg: THttpCallArg) -> bool:
        """``ProcessWS``: what is done about a connection; ROOT declares it and no more."""
        raise UnsupportedFeatureError(
            f"THttpWSHandler::ProcessWS is for a class made from THttpWSHandler to write, and "
            f"{type(self).__name__} has none: return true for a WS_CONNECT it accepts, and "
            "read GetPostData() of a WS_DATA"
        )

    def GetDefaultPageContent(self) -> Any:
        """``GetDefaultPageContent``: the page at the handler's path, or ``file:`` and the name
        of a file that holds it. With none there is nothing at the path but the socket."""
        return ""

    def VerifyDefaultPageContent(self, arg: THttpCallArg) -> None:
        """``VerifyDefaultPageContent``: a last look at the page as it is sent."""
        arg.AddNoCacheHeader()

    def CanServeFiles(self) -> bool:
        """``CanServeFiles``: may the files beside the page be asked for too?"""
        return False

    def AllowMTProcess(self) -> bool:
        return False

    def AllowMTSend(self) -> bool:
        return False

    def CompleteWSSend(self, wsid: int) -> None:
        """``CompleteWSSend``: what was sent to a connection has gone."""

    def IsSyncMode(self) -> bool:
        return self._sync

    def IsDisabled(self) -> bool:
        return self._disabled

    def SetDisabled(self) -> None:
        """``SetDisabled``: do nothing more about any connection."""
        self._disabled = True

    # -- its connections ---------------------------------------------------------------

    def _connection(self, wsid: int) -> _Connection | None:
        with self._held:
            return next((one for one in self._connections if one.number == int(wsid)), None)

    def _left(self, connection: _Connection | None) -> None:
        """Forget a connection, if it has not been."""
        with self._held:
            self._connections = [one for one in self._connections if one is not connection]

    def HasWS(self, wsid: int) -> bool:
        return self._connection(wsid) is not None

    def GetNumWS(self) -> int:
        """``GetNumWS``: how many connections there are."""
        with self._held:
            return len(self._connections)

    def GetWS(self, num: int = 0) -> int:
        """``GetWS``: the number of the connection so many along, 0 where there is none."""
        with self._held:
            held = self._connections[int(num) : int(num) + 1]
        return held[0].number if held else 0

    def CloseWS(self, wsid: int) -> None:
        """``CloseWS``: end a connection. ``WS_CLOSE`` follows once the browser has hung up."""
        connection = self._connection(wsid)
        self._left(connection)
        if connection is not None:
            connection.end()

    def _sent(self, wsid: int, *messages: str | bytes) -> int:
        """Send to a connection: 0 when that is done, -1 where it is not there to send to."""
        connection = self._connection(wsid)
        if connection is None or not connection.send(*messages):
            self._left(connection)
            return -1
        self.CompleteWSSend(connection.number)
        return 0

    def SendWS(self, wsid: int, buf: Any, length: int | None = None) -> int:
        """``SendWS``: the first ``length`` bytes of something, as a binary message."""
        return self._sent(wsid, _bytes_of(buf, None if length is None else int(length)))

    def SendHeaderWS(self, wsid: int, hdr: Any, buf: Any, length: int | None = None) -> int:
        """``SendHeaderWS``: text, and the bytes it is about straight after it."""
        return self._sent(wsid, str(hdr), _bytes_of(buf, None if length is None else int(length)))

    def SendCharStarWS(self, wsid: int, text: Any) -> int:
        """``SendCharStarWS``: text, as a text message."""
        return self._sent(wsid, str(text))

    # -- what the server does with it --------------------------------------------------

    def attend(
        self, asked: _Asked, upgrade: Callable[[], tuple[WebSocket, socket.socket]]
    ) -> bool:
        """See a connection through, from ``WS_CONNECT`` to ``WS_CLOSE``: ``upgrade`` makes the
        request a web socket once ``ProcessWS`` has accepted it. ``False`` if it did not."""
        number = next(NUMBERS)
        if self._disabled or not asked.process(self, "WS_CONNECT", number):
            return False
        connection = _Connection(number, *upgrade())
        with self._held:
            self._connections.append(connection)
        try:
            if asked.process(self, "WS_READY", number):
                self._listen(asked, connection)
        finally:
            self._left(connection)
            connection.end()
            asked.process(self, "WS_CLOSE", number)
        return True

    def _listen(self, asked: _Asked, connection: _Connection) -> None:
        """Hand on each message until there is no other, or nobody to read it: an empty one
        says nothing, and one that came after ``CloseWS`` is of a connection that is over."""
        while (message := connection.messages.receive()) is not None:
            if message and self.HasWS(connection.number):
                asked.process(self, "WS_DATA", connection.number, message)


class _Asked:
    """The request a web socket began as, which every word about it repeats."""

    def __init__(
        self, path: str, query: str, header: str, run: Callable[[Any, THttpCallArg], bool],
        user: str = "",
    ) -> None:  # fmt: skip
        self._path, self._query, self._header, self._run = path, query, header, run
        self._user = user

    def process(self, handler: Any, method: str, number: int, data: Any = "") -> bool:
        """Ask the handler's ``ProcessWS``, as the server has it asked."""
        arg = THttpCallArg()
        arg.SetMethod(method)
        arg.SetPathAndFileName(self._path)
        arg.SetQuery(self._query)
        arg.SetRequestHeader(self._header)
        arg.SetUserName(self._user)
        arg.SetWSId(number)
        arg.SetPostData(data)
        return self._run(handler, arg)
