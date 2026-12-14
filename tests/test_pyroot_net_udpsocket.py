"""``TUDPSocket``: datagrams to one address. The echo server of ``udpserver.c`` is a plain
socket here, on a loopback port the system chose, and what ROOT's own class answers it was
read off ROOT 6.40 with that server running."""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator

import pytest
from pycxx.std.buffers import CharBuffer

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot import cint
from xrdroot.errors import UnsupportedFeatureError


@pytest.fixture
def ends() -> Iterator[tuple[object, socket.socket]]:
    """A ``TUDPSocket`` and the plain socket it sends to."""
    plain = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    plain.bind(("127.0.0.1", 0))
    plain.settimeout(20)
    sock = ROOT.TUDPSocket("localhost", plain.getsockname()[1])
    yield sock, plain
    sock.Close()
    plain.close()


def test_a_datagram_goes_and_the_answer_is_waited_for_and_read(ends):
    sock, plain = ends
    expect(
        ((sock.IsValid(), sock.ClassName()), (True, "TUDPSocket")),
        (sock.SendRaw(ROOT.TString("hello"), 5), 5),
        (sock.Select(sock.kRead, 1), 0),
        (sock.Select(sock.kWrite, 1000), 1),
    )
    said, where = plain.recvfrom(100)
    plain.sendto(said, where)
    plain.sendto(b" you", where)
    plain.sendto(b"and more", where)
    buffer = CharBuffer(20)
    expect(
        (sock.Select(), 1),
        (sock.RecvRaw(buffer, 9), 9),  # two datagrams, since the first was not enough
        (str(buffer), "hello you"),
        (sock.RecvRaw(3), b"and"),  # and what is left of a datagram is gone
        ((sock.GetBytesSent(), sock.GetBytesRecv()), (5, 12)),
    )


def test_a_socket_told_not_to_wait_takes_what_is_there_and_says_it_was_not_all(ends):
    sock, plain = ends
    value = [7]
    expect(
        ((sock.GetOption(ROOT.kNoBlock, value), value), (True, [0])),
        (sock.SetOption(ROOT.kNoBlock, 1), True),
        (sock.GetOption(ROOT.kNoBlock), 4),
    )
    sock.SendRaw("hi", 2)
    said, where = plain.recvfrom(100)
    plain.sendto(said, where)
    buffer = CharBuffer(100)
    expect((sock.Select(), 1), (sock.RecvRaw(buffer, 100), -4), (str(buffer), "hi"))
    sock.SetOption(ROOT.kNoBlock, 0)
    expect((sock.GetOption(ROOT.kNoBlock), 0), (sock.GetOption(ROOT.kSendBuffer) > 0, True))


def test_a_message_goes_whole_and_is_not_read_in_the_pieces_that_would_lose_it(ends):
    sock, plain = ends
    expect((sock.Send("abc"), 4), (len(plain.recv(100)), 12))
    with pytest.raises(UnsupportedFeatureError, match="Read bytes with RecvRaw"):
        sock.Recv()


def test_a_closed_socket_and_one_no_one_is_at_read_nothing(ends):
    sock, _plain = ends
    sock.Close()
    buffer = bytearray(4)
    expect(
        ((sock.SendRaw(b"a"), sock.RecvRaw(buffer, 4), sock.Select()), (-1, -1, -1)),
        ((sock.SetOption(ROOT.kNoBlock, 1), sock.GetOption(ROOT.kNoBlock)), (False, 0)),
    )
    closed = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    closed.bind(("127.0.0.1", 0))
    nobody = ROOT.TUDPSocket("localhost", closed.getsockname()[1])
    closed.close()
    expect((nobody.IsValid(), True), (nobody.SendRaw(b"a"), 1))  # UDP cannot know
    nobody.Select(nobody.kRead, 5000)  # until the system has been told that no one is there
    nobody.SetOption(ROOT.kNoBlock, 1)
    expect((nobody.RecvRaw(buffer, 4), -1))
    nobody.Close()


def test_a_macro_reads_a_datagram_into_an_array_of_characters(ends, tmp_path, capsys):
    """As ``tutorials/legacy/net/testTUDPSocket.C`` does, against the server beside it."""
    _, plain = ends
    echo = threading.Thread(target=lambda: plain.sendto(*plain.recvfrom(100)))
    echo.start()
    macro = tmp_path / "echoed.C"
    macro.write_text(
        f'int echoed() {{\n  TUDPSocket s("localhost", {plain.getsockname()[1]});\n'
        '  TString msg = "over UDP";\n  s.SendRaw(msg.Data(), msg.Length());\n'
        "  char raw[64] = {0};\n  s.SetOption(kNoBlock, 1);\n  s.Select();\n"
        '  Int_t n = s.RecvRaw(raw, 64);\n  printf("%d %s", n, raw);\n  return 0;\n}\n'
    )
    cint.run(str(macro))
    echo.join()
    assert capsys.readouterr().out == "-4 over UDP"
