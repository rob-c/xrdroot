"""One browser's connection to a web window: the keys it proves itself by, and the packets.

A window's URL carries a key, which lets one browser in, once; after the ``#``, where a browser
keeps it to itself, is the session's key. Neither crosses the connection again: each end signs
what it sends - an HMAC of the packet under the two keys - so that somebody who listens can
neither join in nor repeat what was said.

A packet is ``hash:number:received:credits:channel:text``. ``received`` is how many packets have
come since the last one sent, which are so many the other end may send again; ``credits`` is how
many may still be sent to this one. Channel 0 is the connection's own - ``READY``, ``KEEPALIVE``,
``NEW_KEY``, ``CLOSE`` - and channel 1 is what the program and its page say to each other. Bytes
follow a packet that announces them. This is what JSROOT's ``webwindow.mjs`` speaks.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

__all__ = ["WindowConnection", "new_key"]

#: What a packet says in place of a hash, where no key was asked for.
UNSIGNED = "none"
#: What announces that bytes follow, and what stands for none of them.
BYTES, NO_BYTES = "$$binary$$", "$$nullbinary$$"
#: A client with fewer packets than this left to send is told of those that came, if two did.
FEW = 3
#: A count of this many digits is none.
LONGEST = 19


def new_key() -> str:
    """A key nobody could guess: 256 bits, written as ROOT writes one."""
    drawn = secrets.token_hex(32)
    return "-".join(drawn[at : at + 8] for at in range(0, len(drawn), 8))


@dataclass
class Packet:
    """What a browser sent: how many of ours it has seen, how many it may send, and what."""

    seen: int
    may_send: int
    channel: int
    text: str


@dataclass
class WindowConnection:
    """A browser that has the window open, or is yet to come with the key made for it."""

    number: int
    key: str
    session: str
    #: The web socket's number, 0 until it has come.
    socket: int = 0
    #: How far it has got: 0 new, 5 asked to show its panel, 10 the program's to talk to.
    ready: int = 0
    #: The key it may come back with, after the page has been loaded again.
    next_key: str = ""
    #: The tries it has made to connect, each of which is signed with its number.
    tries: int = 0
    #: How many packets it is still to be sent, and how many it may still send.
    credits: int = 0
    client_credits: int = 0
    #: The number of the next packet sent, of the last that came, and how many came unsaid.
    sent: int = 1
    heard: int = 0
    received: int = 0
    queue: deque[tuple[int, str | bytes]] = field(default_factory=deque)

    # -- whose it is -------------------------------------------------------------------

    def signed(self, message: bytes) -> str:
        """The hash this end and the browser's both make of a message."""
        secret = hashlib.sha256((self.session + self.key).encode()).digest()
        return hmac.new(secret, message, "sha256").hexdigest()

    def expects(self, proof: str, attempt: str, first: bool) -> bool:
        """Is this who the key was made for, at a try it has not made before?"""
        if not _number(attempt):
            return False
        if not hmac.compare_digest(self.signed(f"attempt_{attempt}".encode()), _ascii(proof)):
            return False
        if first:
            if self.tries >= int(attempt):
                return False
            self.tries = int(attempt)
        return True

    def again(self) -> None:
        """Wait for the browser to come back, with the key it was given to."""
        self.key, self.next_key = self.next_key, ""
        self.socket = self.ready = self.tries = self.credits = self.client_credits = 0
        self.sent, self.heard, self.received = 1, 0, 0
        self.queue.clear()

    # -- in ----------------------------------------------------------------------------

    def packet(self, message: str) -> Packet | None:
        """What a message says, or ``None`` for one that is not signed as it should be, that
        came before, or that is no packet."""
        proof, _, rest = message.partition(":")
        if self.key and not hmac.compare_digest(self.signed(rest.encode()), _ascii(proof)):
            return None
        head = rest.split(":", 4)
        if len(head) < 5 or not all(_number(one) for one in head[:4]):
            return None
        number, seen, may_send, channel = map(int, head[:4])
        if number <= self.heard:
            return None
        self.heard = number
        self.received += 1
        self.credits += seen
        self.client_credits = may_send
        return Packet(seen, may_send, channel, head[4])

    # -- out ---------------------------------------------------------------------------

    def _headed(self, channel: int, text: str) -> str:
        rest = f"{self.sent}:{self.received}:{self.credits}:{channel}:{text}"
        self.sent += 1
        self.received = 0
        self.credits -= 1
        return f"{self.signed(rest.encode()) if self.key else UNSIGNED}:{rest}"

    def _packed(self, channel: int, data: str | bytes) -> list[str | bytes]:
        """One message as it goes: its packet, and its bytes after that where it has any."""
        if isinstance(data, str):
            return [self._headed(channel, data)]
        if not data:
            return [self._headed(channel, NO_BYTES)]
        return [self._headed(channel, BYTES + (self.signed(data) if self.key else "")), data]

    def flush(self, send: Callable[[list[str | bytes]], None]) -> None:
        """Send what is waiting, as far as the browser takes it, and tell a browser that is
        running out that what it sent has come."""
        while self.socket and self.queue and self.credits > 0:
            send(self._packed(*self.queue.popleft()))
        if self.socket and self.credits > 0 and self.client_credits < FEW and self.received > 1:
            send(self._packed(0, "KEEPALIVE"))


def _ascii(proof: str) -> str:
    """A proof that can be compared: one that is not ASCII is of no hash."""
    return proof if proof.isascii() else ""


def _number(text: str) -> bool:
    """Is this a count, and one a C++ ``long`` holds?"""
    return text.isascii() and text.isdigit() and len(text) < LONGEST
