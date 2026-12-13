"""``TUDPSocket``: datagrams to and from one address, with nothing said of their arrival.

ROOT's ``TUDPSocket`` is its ``TSocket`` over UDP, and what UDP is good for is ``SendRaw``,
``RecvRaw`` and ``Select``: a datagram goes or comes whole, and ``testTUDPSocket.C`` sends
one to an echo server and reads it back. A message's length is read in a ``recv`` of its
own, which over UDP takes the whole datagram and throws the message away, so ``Recv`` is
refused here where ROOT's waits for ever.
"""

from __future__ import annotations

import socket as _socket
from typing import Any

from ...errors import UnsupportedFeatureError
from .net import ESockOptions, TSocket, _bytes_into
from .refs import store

__all__ = ["TUDPSocket"]

#: What ROOT answers a read that would have to wait, of a socket told not to.
WOULD_BLOCK = -4
#: What ROOT reads ``kNoBlock`` back as once it has been set: the system's ``O_NONBLOCK``.
NOT_BLOCKING = 4


class TUDPSocket(TSocket):
    """``TUDPSocket(host, port)``: a socket whose transfers are datagrams to that address."""

    ROOT_CLASS = "TUDPSocket"
    KIND = _socket.SOCK_DGRAM

    __slots__ = ()

    def GetOption(self, option: Any, value: Any = None) -> Any:
        """``GetOption``: as a ``TSocket``'s, and whether a read waits."""
        if int(option) != ESockOptions.kNoBlock or self._socket is None:
            return super().GetOption(option, value)
        found = 0 if self._socket.getblocking() else NOT_BLOCKING
        if value is None:
            return found
        store(value, found)
        return True

    def SetOption(self, option: Any, value: Any) -> bool:
        """``SetOption``: as a ``TSocket``'s, and whether a read waits for what it was asked."""
        if int(option) != ESockOptions.kNoBlock or self._socket is None:
            return super().SetOption(option, value)
        self._socket.setblocking(not int(value))
        return True

    def Recv(self, size: Any = None, maxlen: Any = None, kind: Any = None) -> Any:
        """Refused: a message read in pieces is lost in a datagram, which is read whole."""
        raise UnsupportedFeatureError(
            "TUDPSocket::Recv cannot read a message: its length is read first, and reading any of "
            "a datagram takes the whole of it, so ROOT's waits for ever. Read bytes with "
            "RecvRaw, or send messages over a TSocket."
        )

    def RecvRaw(self, buffer: Any, length: Any = None) -> Any:
        """``RecvRaw(buffer, length)``: datagrams until ``length`` bytes have come, and how many.

        Told not to wait, it takes what is there and answers ROOT's ``-4`` if that was not
        all that was asked for - the bytes are in the buffer all the same. ``RecvRaw(n)``
        gives Python the next datagram, no more than ``n`` bytes of it.
        """
        if isinstance(buffer, int):
            return self._datagram(buffer)[0]
        wanted, got, ended = int(length or 0), b"", 0
        while len(got) < wanted and not ended:
            part, ended = self._datagram(wanted - len(got))
            got += part
        _bytes_into(buffer, got)
        return ended or len(got)

    def _datagram(self, most: int) -> tuple[bytes, int]:
        """The next datagram, and nought; or no bytes, and what ROOT answers instead."""
        if self._socket is None:
            return b"", -1
        try:
            part = self._socket.recv(most)
        except BlockingIOError:
            return b"", WOULD_BLOCK
        except OSError:  # no one is at the port, which the system says at the next read
            return b"", -1
        self._count(received=len(part))
        return part, 0
