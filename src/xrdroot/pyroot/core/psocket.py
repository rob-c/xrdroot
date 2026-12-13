"""``TPSocket`` and ``TPServerSocket``: one connection made of several, as ROOT makes it.

A connection over a long, fat line is held back by the one window TCP gives it, so ROOT
opens several to the same place and shares a transfer out among them. The client says how
many: it opens a port of its own, tells the server over the connection it made which port
that is and how many are wanted, and the server connects back that many times, after which
the first connection is given up. A client that wants one alone sends two noughts, and the
connection it made is the one that is kept.

What crosses is what a ``TSocket`` sends, shared out by ROOT's rule - fewer than 4096 bytes
go down the first connection, and more are cut into as many equal pieces as there are
connections, the last taking what is left over - and a message's length word is a transfer
of its own. So ROOT can be at either end.
"""

from __future__ import annotations

import select as _select
import socket as _socket
from collections.abc import Callable
from typing import Any

from .net import TServerSocket, TSocket

__all__ = ["TPServerSocket", "TPSocket"]

#: The shortest transfer ROOT shares out among the connections: 4 kilobytes.
SHARED = 4096
#: The port and the count a client sends to keep the one connection it has.
SINGLE = (0, 0)


def shares(length: int, connections: int) -> list[tuple[int, int]]:
    """Where each connection's piece of a transfer begins and ends, as ROOT cuts it."""
    if length < SHARED or connections < 2:
        return [(0, length)]
    piece = length // connections
    starts = [index * piece for index in range(connections)]
    return list(zip(starts, [*starts[1:], length], strict=True))


def _moved(move: Callable[[Any, memoryview], int], connected: Any, part: memoryview) -> int:
    """How much of a piece went: ``-1`` for a connection that has ended."""
    try:
        return move(connected, part) or -1
    except BlockingIOError:  # ready when asked, and not after all
        return 0
    except OSError:
        return -1


def _exchange(
    moving: dict[Any, memoryview],
    ready: Callable[[list[Any]], list[Any]],
    move: Callable[[Any, memoryview], int],
) -> bool:
    """Move every connection's piece, each as fast as it will go; *false* once one has ended.

    The pieces go together, since the end reading them reads them together: to send one
    whole before the next would wait on a reader that is waiting for another.
    """
    while moving:
        for connected in ready(list(moving)):
            count = _moved(move, connected, moving[connected])
            if count < 0:
                return False
            left = moving[connected][count:]
            if left:
                moving[connected] = left
            else:
                del moving[connected]
    return True


def _sendable(connections: list[Any]) -> list[Any]:
    return _select.select([], connections, [])[1]


def _readable(connections: list[Any]) -> list[Any]:
    return _select.select(connections, [], [])[0]


class TPSocket(TSocket):
    """``TPSocket(host, port, size)``: ``size`` connections used as one ``TSocket`` is."""

    ROOT_CLASS = "TPSocket"
    #: What ROOT's ``TPSocket::RecvRaw`` answers once the other end has gone.
    ENDED = -1

    __slots__ = ("_connections",)

    def __init__(
        self, host: Any, port: Any, size: Any, tcpwindowsize: Any = -1
    ) -> None:
        """Connect ``size`` times to a port - or a service, by name - of a host.

        The last argument is the window's size, or a ``TSocket`` already connected to the
        server, which the others are then asked for over.
        """
        self._connections: list[Any] = []
        if isinstance(tcpwindowsize, TSocket):
            self._start(tcpwindowsize._socket)
            self._tcpwindowsize = tcpwindowsize.GetTcpWindowSize()
            tcpwindowsize._socket = None
        else:
            super().__init__(host, port, tcpwindowsize)
        if self._socket is not None:
            self._join(int(size))

    def _join(self, size: int) -> None:
        """Ask the server for the connections wanted, and take them as they come."""
        if size <= 1:
            TSocket.Send(self, *SINGLE)
            self._take([self._socket])
            return
        with _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM) as listener:
            listener.bind(("", 0))
            listener.listen(size)
            TSocket.Send(self, listener.getsockname()[1], size)
            accepted = [listener.accept()[0] for _ in range(size)]
        self._socket.close()
        self._take(accepted)

    def _take(self, connections: list[Any]) -> None:
        """Use these connections: none waits, and none holds a short piece back for more."""
        for connected in connections:
            connected.setsockopt(_socket.IPPROTO_TCP, _socket.TCP_NODELAY, 1)
            connected.setblocking(False)
        self._connections = connections
        self._socket = connections[0]

    @classmethod
    def _of(cls, connections: list[Any]) -> TPSocket:
        """The server's end of the connections made."""
        made = cls.__new__(cls)
        made._tcpwindowsize = -1
        made._start(connections[0])
        made._take(connections)
        return made

    # -- what it is ----------------------------------------------------------

    def GetSize(self) -> int:
        """``GetSize``: how many connections it is made of."""
        return max(len(self._connections), 1)

    def GetErrorCode(self) -> int:
        """``GetErrorCode``: the error waiting on the first connection that has one, else 0."""
        asked = (_socket.SOL_SOCKET, _socket.SO_ERROR)
        return next((code for each in self._connections if (code := each.getsockopt(*asked))), 0)

    def SetOption(self, option: Any, value: Any) -> bool:
        """``SetOption``: of every connection."""
        first, done = self._socket, False
        for connected in self._connections:
            self._socket = connected
            done = super().SetOption(option, value)
        self._socket = first
        return done

    def Close(self, option: Any = "") -> None:
        """``Close``: every connection given up."""
        for connected in self._connections:
            connected.close()
        self._connections = []
        super().Close(option)

    # -- what crosses --------------------------------------------------------

    def _count(self, sent: int = 0, received: int = 0) -> None:
        """ROOT counts what a lone connection carries, and of several only what asked for
        them: the pieces are the connections' own, and nothing adds those up."""
        if len(self._connections) < 2:
            super()._count(sent, received)

    def _pieces(self, data: memoryview) -> dict[Any, memoryview]:
        """Which connection carries which piece of a transfer."""
        cuts = shares(len(data), len(self._connections))
        return {each: data[start:stop] for each, (start, stop) in
                zip(self._connections, cuts, strict=False) if stop > start}  # fmt: skip

    def _write(self, data: bytes) -> int:
        if not self._connections:
            return -1 if self._socket is None else super()._write(data)
        whole = _exchange(self._pieces(memoryview(data)), _sendable, lambda to, part: to.send(part))
        return len(data) if whole else -1

    def _write_message(self, wire: bytes) -> int:
        """Write a message: its length word first, by itself, since the other end has to know
        how much is coming before it can tell how that was shared out."""
        head = self._write(wire[:4])
        rest = self._write(wire[4:]) if head == 4 else -1
        return -1 if rest < 0 else head + rest

    def _read(self, size: int) -> bytes:
        if not self._connections:
            return b""
        got = bytearray(size)
        pieces = self._pieces(memoryview(got))
        whole = _exchange(pieces, _readable, lambda of, part: of.recv_into(part))
        return bytes(got) if whole else b""


def _called_back(where: tuple[str, int], size: int) -> list[Any]:
    """The connections a caller asked to have made to it: all of them, or none."""
    made: list[Any] = []
    try:
        while len(made) < size:
            made.append(_socket.create_connection(where))
    except OSError:
        while made:
            made.pop().close()
    return made


class TPServerSocket(TServerSocket):
    """``TPServerSocket(port)``: a port whose callers each ask for several connections."""

    ROOT_CLASS = "TPServerSocket"

    __slots__ = ()

    def Accept(self, opt: Any = 0, timeout: Any = None) -> Any:
        """``Accept``: the next caller, connected to as many times as it asked, as a ``TPSocket``.

        ``timeout`` bounds the wait for a caller, as a ``TServerSocket``'s does. A caller that
        goes without saying how many it wants, or cannot be connected back to, is ``None``.
        """
        caller = super().Accept(opt, timeout)
        if caller is None:
            return None
        asked = caller._read_message()
        if asked is None:
            caller.Close()
            return None
        port, size = asked.ReadInt(), asked.What()
        if size <= 0:
            return TPSocket._of([caller._socket])
        caller.Close()
        made = _called_back((caller.GetInetAddress().GetHostAddress(), port), size)
        return TPSocket._of(made) if made else None
