"""A server's end of a web socket: RFC 6455's handshake, its frames and its goodbye.

A web socket starts as an HTTP request that asks to be something else. :func:`accepted` reads
that request's headers and says what to answer; from then on the connection is a
:class:`WebSocket`'s, which hands over whole messages - text as ``str``, anything else as
``bytes`` - however many frames they came in, answers the pings, and says goodbye. It knows no
HTTP server and nothing of ROOT: it is given the two ends of a connection to read and write.

What a client may not do ends the connection with the code the RFC has for it rather than being
put up with, since a frame misread is every frame after it misread.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import struct
import threading
from typing import Any, Protocol

from .errors import FormatError

__all__ = ["LIMIT", "Headers", "WebSocket", "accepted", "same_origin"]

#: What a key is put before to be digested, the same for every server there is (RFC 6455, 1.3).
SALT = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
#: The one version of the protocol there is.
VERSION = "13"
#: The length in bytes of the number a client's key is.
KEY = 16
#: The longest message taken, in bytes: a client may say a frame is 2^63 bytes long, and a
#: server that made the room for it would be out of memory before the first one came.
LIMIT = 64 * 1024 * 1024

#: What a frame holds: a piece of the message begun before it, text, bytes, or a word about
#: the connection itself.
MORE, TEXT, BINARY, CLOSE, PING, PONG = 0, 1, 2, 8, 9, 10
#: The first bit of a frame's first byte, set in the last frame of a message, and the three
#: after it, which mean something only to extensions, of which none is offered here.
LAST, RESERVED = 0x80, 0x70
#: The first bit of the second byte: a client hides what it sends under a mask, always.
MASKED = 0x80
#: The longest a frame's length is in its second byte, and the two values there that say it
#: follows, in two bytes or in eight.
SHORT, IN_TWO, IN_EIGHT = 125, 126, 127

#: Why a connection ends: its work is done, its other end broke the rules, sent text that is
#: not UTF-8, or sent a message longer than is taken.
DONE, BROKEN, NOT_TEXT, TOO_LONG = 1000, 1002, 1007, 1009
#: The codes a goodbye may carry: the RFC's own but for the three nothing may send, and those
#: left to libraries and programs.
SPOKEN = frozenset({1000, 1001, 1002, 1003, *range(1007, 1015), *range(3000, 5000)})


class Headers(Protocol):
    """A request's headers, whatever holds them: each found by its name, in any case."""

    def get(self, name: str, /) -> str | None: ...


class _Ended(Exception):
    """The connection is to end with this code, for this reason."""

    def __init__(self, code: int, reason: str) -> None:
        super().__init__(reason)
        self.code, self.reason = code, reason


def _words(headers: Headers, name: str) -> list[str]:
    """A header that lists words, in lower case."""
    return [word.strip().lower() for word in (headers.get(name) or "").split(",")]


def accepted(headers: Headers) -> str | None:
    """What a request's ``Sec-WebSocket-Accept`` is answered with, or ``None`` for a request
    that does not ask for a web socket. One that asks wrongly is a ``FormatError``."""
    if "websocket" not in _words(headers, "Upgrade") or "upgrade" not in _words(
        headers, "Connection"
    ):
        return None
    version = headers.get("Sec-WebSocket-Version")
    if version != VERSION:
        raise FormatError(
            f"a web socket of version {version} was asked for, and {VERSION} is the one there is"
        )
    key = (headers.get("Sec-WebSocket-Key") or "").strip()
    try:
        length = len(base64.b64decode(key, validate=True))
    except binascii.Error:
        length = 0
    if length != KEY:
        raise FormatError(f"a web socket's key is {KEY} bytes in base64, and {key!r} is not")
    return base64.b64encode(hashlib.sha1(key.encode() + SALT).digest()).decode()


def same_origin(headers: Headers) -> bool:
    """Does a request come from a page of this server's own, or from no page at all?

    A browser lets any page open a web socket to anywhere - to the loopback address too - and
    says only whose page it is, in ``Origin``. A server that does not look lets every page its
    user visits talk to the program.
    """
    origin = headers.get("Origin")
    if origin is None:  # a program, which could have written anything there
        return True
    return origin.partition("://")[2].lower() == (headers.get("Host") or "").lower()


def _unmasked(data: bytes, mask: bytes) -> bytes:
    """What a client hid: every byte of it with the mask's, turn about."""
    if not data:
        return data
    whole = mask * (len(data) // 4 + 1)
    hidden = int.from_bytes(data, "big") ^ int.from_bytes(whole[: len(data)], "big")
    return hidden.to_bytes(len(data), "big")


def _framed(kind: int, payload: bytes) -> bytes:
    """A message in one frame, as a server sends one: whole, and not masked."""
    length = len(payload)
    if length <= SHORT:
        head = struct.pack(">BB", LAST | kind, length)
    elif length < 1 << 16:
        head = struct.pack(">BBH", LAST | kind, IN_TWO, length)
    else:
        head = struct.pack(">BBQ", LAST | kind, IN_EIGHT, length)
    return head + payload


class WebSocket:
    """A connection whose handshake is done, read by one thread and written by any."""

    def __init__(self, reader: Any, writer: Any, limit: int = LIMIT) -> None:
        self._reader, self._writer, self._limit = reader, writer, int(limit)
        self._sending = threading.Lock()
        self._said_goodbye = self._heard_all = False

    # -- out -------------------------------------------------------------------------

    def send(self, *messages: str | bytes) -> bool:
        """Send each message, with nothing of another thread's between them; ``False`` where
        the connection is over, or ends at this."""
        framed = [
            _framed(TEXT, one.encode()) if isinstance(one, str) else _framed(BINARY, bytes(one))
            for one in messages
        ]
        return self._write(b"".join(framed))

    def close(self, code: int = DONE, reason: str = "") -> None:
        """Say goodbye, once, after which nothing is sent. What the client had still to say
        is read until it says goodbye too."""
        why = reason.encode()[: SHORT - 2].decode("utf-8", "ignore")  # no character cut in two
        self._write(_framed(CLOSE, struct.pack(">H", code) + why.encode()), last=True)

    def _write(self, data: bytes, last: bool = False) -> bool:
        with self._sending:
            if self._said_goodbye:
                return False
            self._said_goodbye = last
            try:
                self._writer.write(data)
                self._writer.flush()
            except (OSError, ValueError):  # it went, or was closed while this was waiting
                self._said_goodbye = True
            return last or not self._said_goodbye

    # -- in --------------------------------------------------------------------------

    def receive(self) -> str | bytes | None:
        """The next message, waited for, or ``None`` when there will be no other."""
        if self._heard_all:
            return None
        try:
            return self._message()
        except _Ended as ended:
            self.close(ended.code, ended.reason)
        except (OSError, ValueError):  # it went in the middle of a frame, or without a word
            self._said_goodbye = True
        self._heard_all = True
        return None

    def _message(self) -> str | bytes:
        kind, last, payload = self._part(MORE, 0)
        pieces, taken = [payload], len(payload)
        while not last:
            _more, last, payload = self._part(kind, taken)
            pieces.append(payload)
            taken += len(payload)
        whole = b"".join(pieces)
        return _text(whole, "a text message") if kind == TEXT else whole

    def _part(self, begun: int, taken: int) -> tuple[int, bool, bytes]:
        """The next frame that is not about the connection: the first of a message where none
        is ``begun``, else another of that one, of which ``taken`` bytes have come."""
        while True:
            kind, last, payload = self._frame(taken)
            if kind == CLOSE:
                raise _Ended(_goodbye(payload), "")
            if kind == PING:
                self._write(_framed(PONG, payload))
            elif kind != PONG:
                if (kind == MORE) != (begun != MORE):
                    raise _Ended(BROKEN, "a message's frames are to follow one another")
                return kind, last, payload

    def _frame(self, taken: int) -> tuple[int, bool, bytes]:
        first, second = self._exactly(2)
        kind, last = first & 0x0F, bool(first & LAST)
        _checked(first, second, kind, last)
        length = second & ~MASKED
        if length == IN_TWO:
            (length,) = struct.unpack(">H", self._exactly(2))
        elif length == IN_EIGHT:
            (length,) = struct.unpack(">Q", self._exactly(8))
        if taken + length > self._limit:
            raise _Ended(TOO_LONG, f"a message is to be at most {self._limit} bytes")
        mask = self._exactly(4)
        return kind, last, _unmasked(self._exactly(length), mask)

    def _exactly(self, count: int) -> bytes:
        data = bytes(self._reader.read(count))
        if len(data) < count:
            raise ConnectionError("the connection ended in the middle of a frame")
        return data


def _text(data: bytes, what: str) -> str:
    try:
        return data.decode()
    except UnicodeDecodeError:
        raise _Ended(NOT_TEXT, f"{what} is to be UTF-8") from None


def _goodbye(payload: bytes) -> int:
    """The code a client's goodbye is answered with: its own, where it gave one it may."""
    if not payload:
        return DONE
    code = int.from_bytes(payload[:2], "big")
    if len(payload) < 2 or code not in SPOKEN:
        raise _Ended(BROKEN, "a goodbye's code is one of those a client may send")
    _text(payload[2:], "a goodbye's reason")
    return code


def _checked(first: int, second: int, kind: int, last: bool) -> None:
    """A frame's first two bytes, or the reason the connection ends for them."""
    if first & RESERVED:
        raise _Ended(BROKEN, "no extension was agreed on, and a frame uses one")
    if kind not in (MORE, TEXT, BINARY, CLOSE, PING, PONG):
        raise _Ended(BROKEN, f"there is no frame of kind {kind}")
    if not second & MASKED:
        raise _Ended(BROKEN, "a client's frames are to be masked")
    if kind >= CLOSE and (not last or second & ~MASKED > SHORT):
        raise _Ended(BROKEN, "a frame about the connection is to be short, and whole")
