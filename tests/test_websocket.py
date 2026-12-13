"""``xrdroot.websocket``: the frames, the handshake and the goodbye of RFC 6455."""

from __future__ import annotations

import io
import struct

import pytest

from webclient import BINARY, CLOSE, MORE, PING, PONG, TEXT, frame
from xrdroot.errors import FormatError
from xrdroot.websocket import WebSocket, accepted, same_origin

ASKED = {
    "Upgrade": "websocket",
    "Connection": "keep-alive, Upgrade",
    "Sec-WebSocket-Version": "13",
    "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==",
}


def _received(*frames: bytes, **options: int) -> tuple[list[str | bytes], bytes]:
    """What is made of these frames, and what is sent back."""
    out = io.BytesIO()
    made = WebSocket(io.BytesIO(b"".join(frames)), out, **options)
    found = list(iter(made.receive, None))
    assert made.receive() is None and not made.send("after the end")
    return found, out.getvalue()


def _closing(code: int, reason: str = "") -> bytes:
    return bytes([0x88, 2 + len(reason)]) + struct.pack(">H", code) + reason.encode()


def test_the_handshake_is_the_one_the_rfc_works_out():
    assert accepted(ASKED) == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="
    assert accepted({}) is None
    assert accepted({**ASKED, "Upgrade": "h2c"}) is None
    assert accepted({**ASKED, "Connection": "keep-alive"}) is None


@pytest.mark.parametrize(
    ("name", "given", "said"),
    [
        ("Sec-WebSocket-Version", "8", "of version 8 was asked for, and 13"),
        ("Sec-WebSocket-Key", "c2hvcnQ=", "16 bytes in base64"),
        ("Sec-WebSocket-Key", "not base64!", "16 bytes in base64"),
        ("Sec-WebSocket-Key", "", "16 bytes in base64"),
    ],
)
def test_a_handshake_asked_for_wrongly_says_what_is_wrong(name, given, said):
    with pytest.raises(FormatError, match=said):
        accepted({**ASKED, name: given})


def test_a_page_of_another_server_is_told_from_this_ones():
    assert same_origin({"Host": "localhost:8080"})
    assert same_origin({"Host": "LocalHost:8080", "Origin": "http://localhost:8080"})
    assert not same_origin({"Host": "localhost:8080", "Origin": "http://localhost:9090"})
    assert not same_origin({"Host": "localhost:8080", "Origin": "null"})
    assert not same_origin({"Origin": "http://elsewhere.example"})


def test_the_rfcs_own_masked_hello_is_read():
    assert _received(bytes.fromhex("818537fa213d7f9f4d5158"))[0] == ["Hello"]


@pytest.mark.parametrize("length", [0, 125, 126, 65535, 65536])
def test_a_message_of_any_length_comes_and_goes(length):
    """Each side of the two lengths at which the frame's head grows."""
    found, _sent = _received(frame("x" * length), frame(b"\xff" * length))
    assert found == ["x" * length, b"\xff" * length]
    out = io.BytesIO()
    assert WebSocket(io.BytesIO(), out).send(b"\xff" * length)
    head = 2 if length < 126 else 4 if length < 65536 else 10
    data = out.getvalue()
    assert (data[0], data[head:]) == (0x82, b"\xff" * length)
    assert (data[1] if head == 2 else int.from_bytes(data[2:head], "big")) == length


def test_a_message_in_pieces_is_one_and_a_ping_between_them_is_answered():
    found, sent = _received(
        frame("gr", TEXT, last=False),
        frame(b"are you there", PING),
        frame("ü".encode()[:1], MORE, last=False),
        frame(b"unasked", PONG),
        frame("ü".encode()[1:] + b"n", MORE),
        frame("bye", TEXT),
    )
    assert found == ["grün", "bye"]
    assert sent == b"\x8a\x0dare you there"


@pytest.mark.parametrize(
    ("sent", "code"),
    [
        (frame("x", TEXT | 0x40), 1002),  # a bit an extension would have
        (frame("x", 3), 1002),
        (b"\x81\x01x", 1002),  # no mask
        (frame("x", PING, last=False), 1002),
        (frame("x" * 126, PING), 1002),
        (frame("x", MORE), 1002),
        (frame("x", TEXT, last=False) + frame("y", TEXT), 1002),
        (frame(b"\xff", TEXT), 1007),
        (frame(b"1", CLOSE), 1002),
        (frame(struct.pack(">H", 1005), CLOSE), 1002),
        (frame(struct.pack(">H", 1000) + b"\xff", CLOSE), 1007),
    ],
    ids=["extension", "no kind", "no mask", "ping in pieces", "long ping", "nothing begun",
         "another begun", "not text", "half a code", "unspoken code", "reason not text"],
)
def test_what_a_client_may_not_do_ends_the_connection_with_its_code(sent, code):
    found, answered = _received(sent, frame("never read"))
    assert found == []
    assert (answered[0], int.from_bytes(answered[2:4], "big")) == (0x88, code)
    assert answered[4:].decode()  # and a reason


def test_a_message_longer_than_is_taken_is_not_waited_for():
    """The length is enough to say so, whether it is one frame's or what several add up to."""
    for sent in (b"\x82\xff" + struct.pack(">Q", 1 << 62),
                 frame(b"1" * 6, BINARY, last=False) + frame(b"2" * 6, MORE)):  # fmt: skip
        found, answered = _received(sent, limit=10)
        assert found == []
        assert int.from_bytes(answered[2:4], "big") == 1009


def test_a_goodbye_is_answered_once_with_its_own_code_and_ends_a_message_unfinished():
    assert _received(frame(b"", CLOSE)) == ([], _closing(1000))
    assert _received(frame(struct.pack(">H", 4001) + b"why", CLOSE)) == ([], _closing(4001))
    assert _received(frame("half", TEXT, last=False), frame(b"", CLOSE)) == ([], _closing(1000))
    out = io.BytesIO()
    made = WebSocket(io.BytesIO(frame("one more") + frame(b"", CLOSE)), out)
    made.close(1001, "é" * 100)
    assert (made.receive(), made.receive()) == ("one more", None)
    assert out.getvalue() == bytes([0x88, 124]) + struct.pack(">H", 1001) + ("é" * 61).encode()


def test_a_connection_that_goes_without_a_word_is_the_end_and_no_error():
    assert _received() == ([], b"")
    assert _received(frame("whole"), frame("cut short")[:-3]) == (["whole"], b"")

    class Gone(io.BytesIO):
        def write(self, data):
            raise BrokenPipeError

    assert WebSocket(io.BytesIO(), Gone()).send("text", b"bytes") is False
