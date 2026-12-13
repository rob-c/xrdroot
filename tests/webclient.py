"""A client's end of a web socket, for the tests of the server's: RFC 6455 written again, by
itself, so that the two would have to be wrong in the same way to agree."""

from __future__ import annotations

import base64
import os
import socket
import struct
from typing import Any

#: The kinds of frame, as a client names them.
MORE, TEXT, BINARY, CLOSE, PING, PONG = 0, 1, 2, 8, 9, 10


def frame(data: str | bytes, kind: int | None = None, last: bool = True, mask: Any = None) -> bytes:
    """One frame as a client sends it, under a mask of its own."""
    payload = data.encode() if isinstance(data, str) else data
    if kind is None:
        kind = TEXT if isinstance(data, str) else BINARY
    hide = os.urandom(4) if mask is None else mask
    if len(payload) < 126:
        head = bytes([last << 7 | kind, 128 | len(payload)])
    elif len(payload) < 65536:
        head = bytes([last << 7 | kind, 254]) + struct.pack(">H", len(payload))
    else:
        head = bytes([last << 7 | kind, 255]) + struct.pack(">Q", len(payload))
    return head + hide + bytes(byte ^ hide[at % 4] for at, byte in enumerate(payload))


class Client:
    """A web socket opened on the loopback address, and what its server answered."""

    def __init__(self, port: int, path: str, **headers: str) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=20)
        self.file = self.sock.makefile("rb")
        asked = {
            "Host": f"127.0.0.1:{port}",
            "Upgrade": "websocket",
            "Connection": "keep-alive, Upgrade",
            "Sec-WebSocket-Version": "13",
            "Sec-WebSocket-Key": base64.b64encode(os.urandom(16)).decode(),
            **{name.replace("_", "-"): value for name, value in headers.items()},
        }
        lines = [f"GET {path} HTTP/1.1", *(f"{name}: {asked[name]}" for name in asked), "", ""]
        self.sock.sendall("\r\n".join(lines).encode())
        self.status = int(self.file.readline().split()[1])
        self.headers = dict(
            line.decode().rstrip().split(": ", 1) for line in iter(self.file.readline, b"\r\n")
        )

    def send(self, data: str | bytes, kind: int | None = None, last: bool = True) -> None:
        self.sock.sendall(frame(data, kind, last))

    def read(self) -> tuple[int, bytes] | None:
        """The next frame's kind and what it holds, or ``None`` at the connection's end."""
        head = self.file.read(2)
        if len(head) < 2:
            return None
        assert head[0] & 0x80 and not head[1] & 0x80  # whole, and not masked
        length = head[1]
        if length > 125:
            length = int.from_bytes(self.file.read(2 if length == 126 else 8), "big")
        return head[0] & 15, self.file.read(length)

    def receive(self) -> Any:
        """The next message: text as ``str``, bytes as they are, and ``None`` at the end."""
        found = self.read()
        if found is None or found[0] == CLOSE:
            return None
        return found[1].decode() if found[0] == TEXT else found[1]

    def rest(self) -> bytes:
        """What is left to read, to the connection's end."""
        return self.file.read()

    def close(self) -> None:
        self.file.close()
        self.sock.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
