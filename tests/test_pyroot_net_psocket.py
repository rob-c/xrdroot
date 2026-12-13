"""``TPSocket`` and ``TPServerSocket``: one connection made of several, as ROOT makes it.

Every connection is a loopback one on a port the system chose. The server's end is taken
in a thread, since a client asking for several connections waits for them to be made. What
crosses is checked against ROOT's own wire, spoken by hand over plain sockets, besides being
read back by this kit's other end; ``pserv.C`` and ``pclient.C`` were run against ROOT 6.40
in both directions to settle it.
"""

from __future__ import annotations

import errno
import socket
import struct
import threading
from collections.abc import Callable, Iterator
from contextlib import closing
from typing import Any

import pytest
from pycxx.std.buffers import CharBuffer

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core.net import (
    ESocketBindOption,
    ESockOptions,
    TMessage,
    TServerSocket,
    TSocket,
    kMESS_STRING,
)
from xrdroot.pyroot.core.psocket import TPServerSocket, TPSocket, _called_back, _moved, shares


@pytest.fixture
def listening() -> Iterator[TPServerSocket]:
    server = TPServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    yield server
    server.Close()


def _together(first: Callable[[], Any], second: Callable[[], Any]) -> tuple[Any, Any]:
    """What two calls that wait for one another answer."""
    answers: list[Any] = []
    thread = threading.Thread(target=lambda: answers.append(first()), daemon=True)
    thread.start()
    answer = second()
    thread.join(20)
    return answers[0], answer


def _pair(server: TPServerSocket, size: int) -> tuple[TPSocket, TPSocket]:
    """A client of so many connections, and the server's end of them."""
    accepted, client = _together(
        lambda: server.Accept(timeout=20),
        lambda: TPSocket("127.0.0.1", server.GetLocalPort(), size),
    )
    return client, accepted


def test_a_transfer_is_cut_into_equal_pieces_with_what_is_left_over_in_the_last():
    expect(
        (shares(4095, 3), [(0, 4095)]),
        (shares(4096, 1), [(0, 4096)]),
        (shares(4096, 3), [(0, 1365), (1365, 2730), (2730, 4096)]),
        (shares(0, 3), [(0, 0)]),
    )


@pytest.mark.parametrize("size", [1, 3])
def test_a_message_and_raw_bytes_cross_however_many_connections_there_are(listening, size):
    client, server = _pair(listening, size)
    h = ROOT.TH1F("h", "h", 10000, 0, 1)  # past 4096 bytes, so it is shared out
    h.Fill(0.5)
    raw = CharBuffer(10007)
    raw[:] = 7
    got = CharBuffer(10007)
    with closing(_Closing(client)), closing(_Closing(server)):
        expect(
            ((client.GetSize(), server.GetSize()), (size, size)),
            ((client.ClassName(), server.ClassName()), ("TPSocket", "TPSocket")),
            ((client.IsValid(), server.IsValid()), (True, True)),
            (client.Send("hello"), 6),
            (server.Recv().ReadString(), "hello"),
        )
        read, sent = _together(server.Recv, lambda: client.SendObject(h))
        expect((sent > 40000, True), (read.ReadObject().GetBinContent(5001), 1))
        count, sent = _together(
            lambda: server.RecvRaw(got, 10007), lambda: client.SendRaw(raw, 10007)
        )
        expect(((count, sent), (10007, 10007)), (bool((got == raw).all()), True))


class _Closing:
    """A socket whose ``Close`` is ``close``, for :func:`contextlib.closing`."""

    def __init__(self, sock: Any) -> None:
        self.close = sock.Close


def test_a_transfer_larger_than_the_system_takes_at_once_goes_as_fast_as_it_is_read(listening):
    client, server = _pair(listening, 2)
    whole = bytes(range(256)) * 40000
    got, sent = _together(lambda: server.RecvRaw(len(whole)), lambda: client.SendRaw(whole))
    expect((got == whole, True), (sent, len(whole)))
    client.Close()
    server.Close()


def test_bytes_are_counted_of_a_lone_connection_and_of_several_only_what_asked_for_them(
    listening,
):
    """ROOT adds up nothing that its several connections carry: ``12 0`` is all it ever says."""
    client, server = _pair(listening, 2)
    client.SendRaw(b"abc", 3)
    expect(
        (server.RecvRaw(3), b"abc"),
        ((client.GetBytesSent(), client.GetBytesRecv()), (12, 0)),
        ((server.GetBytesSent(), server.GetBytesRecv()), (0, 0)),
    )
    client.Close()
    server.Close()
    client, server = _pair(listening, 1)
    client.SendRaw(b"abc", 3)
    expect(
        (server.RecvRaw(3), b"abc"),
        ((client.GetBytesSent(), client.GetBytesRecv()), (15, 0)),
        ((server.GetBytesSent(), server.GetBytesRecv()), (0, 3)),
    )
    client.Close()
    server.Close()


def test_a_socket_whose_other_end_has_gone_reads_and_writes_nothing(listening):
    client, server = _pair(listening, 2)
    client.Close()
    buffer = bytearray(4)
    expect(
        (server.RecvRaw(buffer, 4), -1),  # a plain TSocket answers nought, and ROOT's this
        (server.Recv(), None),
        ((client.IsValid(), client.GetSize(), client.GetDescriptor()), (False, 1, -1)),
        ((client.Send("gone"), client.SendRaw(b"x", 1)), (-1, -1)),
        ((client.RecvRaw(buffer, 4), client.RecvRaw(4)), (-1, b"")),
        (client.SetOption(ESockOptions.kNoDelay, 1), False),
        (client.GetErrorCode(), 0),
    )
    server.Close()


def test_an_option_is_set_on_every_connection_and_an_error_found_on_any(listening):
    client, server = _pair(listening, 3)
    first = client._socket
    expect(
        (client.SetOption(ESockOptions.kKeepAlive, 1), True),
        (client._socket is first, True),
        (
            [bool(each.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE))
             for each in client._connections],
            [True] * 3,
        ),
        (client.GetErrorCode(), 0),
    )  # fmt: skip
    with pytest.raises(UnsupportedFeatureError):
        client.SetOption(ESockOptions.kNoBlock, 1)
    client.Close()
    server.Close()


def test_a_client_says_on_roots_wire_which_port_it_waits_at_and_how_many_it_wants():
    """The setup, read by hand: a status that is the port and a kind that is the count - then
    4096 bytes in the pieces ROOT cuts them in, from the connections in the order they came."""
    with closing(socket.create_server(("127.0.0.1", 0))) as plain:
        plain.settimeout(20)

        def serve() -> list[bytes]:
            asking, _ = plain.accept()
            length, size, port = struct.unpack(">III", asking.recv(12, socket.MSG_WAITALL))
            asking.close()
            assert (length, size) == (8, 2)
            made = [socket.create_connection(("127.0.0.1", port)) for _ in range(size)]
            pieces = [each.recv(4096, socket.MSG_WAITALL) for each in made]
            for each in made:
                each.close()
            return pieces

        def ask() -> None:
            client = TPSocket("127.0.0.1", plain.getsockname()[1], 2)
            client.SendRaw(b"a" * 2048 + b"b" * 2049, 4097)
            client.Close()

        assert _together(serve, ask)[0] == [b"a" * 2048, b"b" * 2049]


def test_a_client_that_wants_one_connection_keeps_the_one_it_has():
    with closing(socket.create_server(("127.0.0.1", 0))) as plain:
        client = TPSocket("127.0.0.1", plain.getsockname()[1], 1)
        asking, _ = plain.accept()
        expect((asking.recv(12, socket.MSG_WAITALL), struct.pack(">III", 8, 0, 0)))
        client.Send("on it")
        message = struct.pack(">II", 10, kMESS_STRING) + b"on it\0"
        expect((asking.recv(14, socket.MSG_WAITALL), message))
        client.Close()
        asking.close()


def test_a_socket_already_connected_can_ask_for_the_others(listening):
    def ask() -> tuple[TSocket, TPSocket]:
        plain = TSocket("127.0.0.1", listening.GetLocalPort())
        return plain, TPSocket("127.0.0.1", listening.GetLocalPort(), 2, plain)

    server, (plain, client) = _together(lambda: listening.Accept(timeout=20), ask)
    expect(
        (client.GetSize(), 2),
        (plain.IsValid(), False),  # its connection is the other's now, and has been given up
        (client.Send("both"), 5),
        (server.Recv().ReadString(), "both"),
    )
    client.Close()
    server.Close()


def test_a_socket_no_one_answers_is_of_one_connection_and_invalid(listening):
    port = listening.GetLocalPort()
    listening.Close()
    nobody = TPSocket("127.0.0.1", port, 5)
    expect(
        ((nobody.IsValid(), nobody.GetSize(), nobody.GetDescriptor()), (False, 1, -1)),
        (nobody.Send("there?"), -1),
    )


def test_a_caller_that_asks_for_nothing_or_cannot_be_called_back_is_no_connection(listening):
    expect((listening.Accept(timeout=0.01), None))
    silent = socket.create_connection(("127.0.0.1", listening.GetLocalPort()))
    silent.sendall(b"\0")  # something, so that it is not passed over, and no message
    silent.close()
    expect((listening.Accept(timeout=20), None))
    closed = socket.create_server(("127.0.0.1", 0))
    port = closed.getsockname()[1]
    closed.close()
    asking = TSocket("127.0.0.1", listening.GetLocalPort())
    asking.Send(port, 2)
    expect((listening.Accept(timeout=20), None))
    asking.Close()


def test_connections_made_before_one_that_fails_are_given_up(monkeypatch):
    here, there = socket.socketpair()
    answers = [here]

    def connect(_where: Any) -> Any:
        if not answers:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "refused")
        return answers.pop()

    monkeypatch.setattr(socket, "create_connection", connect)
    expect((_called_back(("127.0.0.1", 1), 2), []), (there.recv(1), b""))
    there.close()


def test_a_connection_said_to_be_ready_that_is_not_is_asked_again():
    def blocked(_connected: Any, _part: memoryview) -> int:
        raise BlockingIOError

    def broken(_connected: Any, _part: memoryview) -> int:
        raise ConnectionResetError

    part = memoryview(b"x")
    expect(
        (_moved(blocked, None, part), 0),
        (_moved(broken, None, part), -1),
        (_moved(lambda _c, _p: 0, None, part), -1),
        (_moved(lambda _c, _p: 1, None, part), 1),
    )


def test_a_server_socket_of_a_held_port_is_invalid_and_says_why_as_roots_does(capfd):
    held = TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    again = TPServerSocket(held.GetLocalPort(), False, None, -1, ESocketBindOption.kInaddrLoopback)
    expect(
        ((again.IsValid(), again.ClassName()), (False, "TPServerSocket")),
        (again.GetLocalInetAddress().GetHostName(), "UnknownHost"),
        (held.ClassName(), "TServerSocket"),
        (TServerSocket("/nowhere/at/all").IsValid(), False),
    )
    error = capfd.readouterr().err
    assert "SysError in <TUnixSystem::UnixTcpService>: bind Address already in use" in error
    assert "SysError in <TUnixSystem::UnixUnixService>: bind No such file or directory" in error
    held.Close()


def test_a_message_for_nobody_is_not_compressed_so_it_has_no_compressed_length():
    """``hclient.C`` without its server prints no compression ratio, because ROOT's ``Send``
    gives up before it compresses."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]  # bound and not listening: a connection is refused
        alone = TSocket("127.0.0.1", port)
        alone.SetCompressionLevel(1)
        message = TMessage(kMESS_STRING)
        message.WriteString("x" * 4000)
        assert (alone.IsValid(), alone.Send(message), message.CompLength()) == (False, -1, 0)
