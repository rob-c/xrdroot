"""``TSocket``, ``TServerSocket`` and ``TMonitor``: ROOT's messages over a real connection.

Every connection here is a loopback one the test makes for itself and gives back, and
every wait is bounded - ``Accept(timeout=...)`` and ``Select(milliseconds)`` excepted
only where the answer is already waiting in the socket's own buffer. Nothing is left
open: each test closes what it opened, and the addresses it uses are the system's
free ones, so two of these can run at once.
"""

from __future__ import annotations

import os
import random
import socket
import struct
import tempfile
import time
from collections.abc import Iterator

import pytest
from pycxx.std.cells import Cell, pointer_at

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.buffer import BYTE_COUNT_MASK, NEW_CLASS_TAG
from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.pycint.execute import run_source
from xrdroot.pyroot.core.net import (
    ESendRecvOptions,
    ESocketBindOption,
    ESockOptions,
    TInetAddress,
    TMessage,
    TMonitor,
    TSocket,
    kMESS_ACK,
    kMESS_ANY,
    kMESS_OBJECT,
    kMESS_PROCESSID,
    kMESS_STREAMERINFO,
    kMESS_STRING,
    kNoSocket,
)


def _listening() -> TSocket:
    """A server socket on a free loopback port, whose caller is connected to it.

    The connection is made before ``Accept``, so the accept never waits: a loopback
    connect that has returned is already in the listener's queue.
    """
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    client = TSocket("127.0.0.1", server.GetLocalPort())
    accepted = server.Accept()
    server.Close()  # the listener is no longer wanted; the connection is
    return client, accepted


@pytest.fixture
def connected() -> Iterator[tuple[TSocket, TSocket]]:
    """Both ends of one loopback connection, closed when the test is done with them."""
    client, server = _listening()
    try:
        yield client, server
    finally:
        client.Close()
        server.Close()


@pytest.fixture
def splittable() -> Iterator[tuple[TSocket, socket.socket]]:
    """A throttled end, whose plain end the test writes to by hand.

    A plain socket lets a test put on the wire exactly the bytes it wants - a message
    that asks for an acknowledgement, one whose length lies, a closed connection - with
    no second thread and so nothing to wait for.
    """
    plain, other = socket.socketpair()
    wrapped = TSocket._adopt(plain)
    try:
        yield wrapped, other
    finally:
        wrapped.Close()
        other.close()


def _histogram() -> ROOT.TH1F:
    histogram = ROOT.TH1F("h", "t", 10, 0, 1)
    histogram.Fill(0.25)
    return histogram


def _message(kind: int, payload: bytes) -> bytes:
    """The wire form of a message of ``kind`` holding ``payload``."""
    return struct.pack(">II", 4 + len(payload), kind) + payload


# -- a string, an object, and raw bytes ---------------------------------------


def test_a_string_sent_over_a_socket_comes_back_as_a_message_of_that_kind(connected):
    """C3: the sender's kind is the receiver's, and the string is the string."""
    client, server = connected
    sent = client.Send("go 1")
    back = server.Recv()
    expect(
        (sent, 5),  # ROOT counts a string's characters and its NUL, and neither word before them
        (back.What(), kMESS_STRING),
        (back.ReadString(), "go 1"),
        (client.GetBytesSent(), sent + 8),
        (server.GetBytesRecv(), sent + 8),
    )


def test_a_string_read_with_a_maximum_is_cut_to_the_length_root_cuts_it(connected):
    """``Recv(char *mess, Int_t max)``: the string, and ``None`` for any other message."""
    client, server = connected
    client.Send("hello world")
    expect((server.Recv(6), "hello"))
    client.SendObject(_histogram())
    expect((server.Recv(6), None))


def test_a_histogram_sent_over_a_socket_is_received_as_the_histogram_it_was(connected):
    """C1: the same class, name, title, bins and contents, having crossed a real socket."""
    client, server = connected
    sent = _histogram()
    client.SendObject(sent)
    received = server.Recv()
    back = received.ReadObject(received.GetClass())
    expect(
        (received.What(), kMESS_OBJECT),
        (back.ClassName(), "TH1F"),
        (back.GetName(), "h"),
        (back.GetTitle(), "t"),
        (back.GetNbinsX(), 10),
        (list(back.values()), [0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]),
        (back.GetEntries(), 1.0),
        (back.GetBinContent(3), sent.GetBinContent(3)),
    )


def test_an_object_sent_with_a_kind_of_its_own_keeps_that_kind(connected):
    """``SendObject(obj, kind)`` and ``Send(TMessage)``: ROOT's own send of a whole message."""
    client, server = connected
    client.SendObject(_histogram(), kMESS_OBJECT)
    back = server.Recv()
    expect((back.What(), kMESS_OBJECT), (back.ReadObjectAny().GetName(), "h"))


def test_a_message_sent_as_it_stands_is_read_back_as_it_stands(connected):
    whole = TMessage(kMESS_STRING)
    whole.WriteString("ready")
    client, server = connected
    expect((client.Send(whole), whole.Length() - 4), (server.Recv().ReadString(), "ready"))


def test_raw_bytes_go_out_and_come_back_with_no_framing_at_all(connected):
    client, server = connected
    expect(
        (client.SendRaw(b"abcdef", 4), 4),
        (server.RecvRaw(4), b"abcd"),
        (client.GetBytesSent(), 4),
        (server.GetBytesRecv(), 4),
    )
    client.SendRaw(b"xyz")
    into = bytearray(3)
    expect((server.RecvRaw(into, 3), 3), (bytes(into), b"xyz"))  # the count, as ROOT answers


def test_recv_raw_fills_a_character_cell_a_translated_macro_hands_it(connected):
    """A macro's ``char c`` is a cell passed by address; one raw byte lands in its value."""
    client, server = connected
    client.SendRaw(b"A", 1)
    c = Cell(0, "char")
    expect((server.RecvRaw(c, 1), 1), (c.value, ord("A")))


def test_a_number_is_the_kind_of_an_empty_message_or_the_status_inside_one(connected):
    client, server = connected
    expect((client.Send(kMESS_STRING), 4), (server.Recv().What(), kMESS_STRING))
    expect((client.Send(7, kMESS_STRING), 8), (server.Recv().ReadInt(), 7))
    with pytest.raises(UnsupportedFeatureError) as raised:
        client.Send(1.5)
    assert "not something TSocket.Send sends" in str(raised.value)


def test_a_raw_transfer_out_of_band_or_without_waiting_is_refused_by_name(connected):
    client, _server = connected
    for option in (ESendRecvOptions.kOob, ESendRecvOptions.kNoBlock):
        with pytest.raises(UnsupportedFeatureError) as raised:
            client.SendRaw(b"x", 1, option)
        assert "out-of-band or non-blocking SendRaw" in str(raised.value)


# -- what a socket is ----------------------------------------------------------


def test_a_socket_that_cannot_connect_is_invalid_and_says_so_quietly():
    """ROOT's own answer to a port nobody holds: an invalid socket, and no raised error."""
    went = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    port = went.GetLocalPort()
    went.Close()
    sock = TSocket("127.0.0.1", port)
    expect(
        (sock.IsValid(), False),
        (sock.GetDescriptor(), -1),
        # the address asked for is one, if not one anybody answered at: ROOT's port of -1
        (sock.GetInetAddress().IsValid(), True),
        (sock.GetInetAddress().GetPort(), -1),
        (sock.GetLocalInetAddress().IsValid(), False),
        (sock.Send("nobody"), -1),
        (sock.Recv(), None),
        (sock.RecvRaw(4), b""),
        (sock.SetOption(ESockOptions.kNoDelay, 1), False),
        (sock.GetOption(ESockOptions.kNoDelay), 0),
        (sock.GetOption(ESockOptions.kNoDelay, [0]), False),
        ("closed" in repr(sock), True),
    )
    sock.Close()
    sock._destruct()
    expect((sock.IsValid(), False))


def test_a_socket_names_a_port_or_a_path_and_refuses_a_name_that_is_neither():
    with pytest.raises(UnsupportedFeatureError) as raised:
        TSocket("localhost")
    assert "neither a port to connect to nor a path" in str(raised.value)


def test_a_local_path_carries_a_message_as_a_tcp_connection_does():
    path = os.path.join(tempfile.gettempdir(), f"xrdroot-net-{os.getpid()}.sock")
    server = ROOT.TServerSocket(path)
    client = TSocket(path)
    try:
        accepted = server.Accept()
    finally:
        server.Close()
        os.path.exists(path) and os.unlink(path)
    try:
        expect(
            (client.IsValid(), True),
            (accepted.GetLocalInetAddress().GetPort(), -1),  # a local socket has no address
            (accepted.GetLocalInetAddress().GetHostName(), "UnknownHost"),
            (client.Send("over unix"), 10),
            (accepted.Recv().ReadString(), "over unix"),
        )
    finally:
        client.Close()
        accepted.Close()


def test_the_addresses_a_connection_reports_are_the_two_ends_of_it(connected):
    client, server = connected
    theirs = client.GetInetAddress()
    ours = client.GetLocalInetAddress()
    expect(
        (theirs.GetHostAddress(), "127.0.0.1"),
        (theirs.GetHostName(), "localhost"),
        (theirs.GetPort(), server.GetLocalInetAddress().GetPort()),
        (bool(ours.GetPort() > 0), True),
        (client.GetTcpWindowSize(), -1),
        (client.GetDescriptor() >= 0, True),
        (f"connected to 127.0.0.1:{theirs.GetPort()}" in repr(client), True),
    )
    client.Touch()
    expect((client._selectable(), client._socket))


def test_an_address_prints_the_name_the_number_and_the_port_it_has(capsys):
    TInetAddress("127.0.0.1", 5, "localhost", valid=True).Print()
    TInetAddress("0.0.0.0", -1, "UnknownHost").Print("")
    printed = capsys.readouterr().out.splitlines()
    expect(
        (printed[0], "localhost/127.0.0.1 (port 5)"),
        (printed[1], "Address: 127.0.0.1"),
        (printed[2], "UnknownHost/0.0.0.0 (not connected)"),
        (len(printed), 3),
    )


def test_one_end_of_a_closed_socket_has_no_address_to_report():
    plain, other = socket.socketpair()
    other.close()
    plain.close()
    built = TSocket._adopt(plain)
    expect(
        (built.GetInetAddress().IsValid(), False),
        (built.GetLocalInetAddress().IsValid(), False),
    )
    built.Close()


def _nodelay(client: TSocket) -> int:
    """The number the system keeps for ``TCP_NODELAY``, which is 4 on macOS and 1 on Linux."""
    return int(client._socket.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))


def test_the_options_read_and_set_are_the_flags_the_system_keeps(connected):
    client, _server = connected
    into = [0]
    expect(
        (client.SetOption(ESockOptions.kNoDelay, 1), True),
        (client.GetOption(ESockOptions.kNoDelay, into), True),
        (into[0], _nodelay(client)),
        (client.GetOption(ESockOptions.kNoDelay), _nodelay(client)),
        (bool(client.GetOption(ESockOptions.kSendBuffer) > 0), True),
        (bool(client.GetOption(ESockOptions.kReuseAddr) >= 0), True),
        (bool(client.GetOption(ESockOptions.kKeepAlive) >= 0), True),
        (bool(client.GetOption(ESockOptions.kOobInline) >= 0), True),
        (bool(client.GetOption(ESockOptions.kRecvBuffer) > 0), True),
    )
    with pytest.raises(UnsupportedFeatureError) as raised:
        client.GetOption(ESockOptions.kBytesToRead)
    assert "not one this kit reads" in str(raised.value)
    with pytest.raises(UnsupportedFeatureError) as raised:
        client.SetOption(ESockOptions.kSendBuffer, 4096)
    assert "not one this kit sets" in str(raised.value)


# -- compression ---------------------------------------------------------------


def test_the_compression_a_socket_is_given_travels_with_the_messages_it_sends(connected):
    """``TSocket::Send`` compresses a message the socket's setting applies to."""
    client, server = connected
    client.SetCompressionLevel(1)
    expect(
        (client.GetCompressionSettings(), 1),
        (client.GetCompressionLevel(), 1),
        (client.GetCompressionAlgorithm(), 0),
    )
    text = "x" * 2000
    client.Send(text)
    expect((server.Recv().ReadString(), text))
    client.SetCompressionAlgorithm(4)  # lz4, keeping the level
    expect((client.GetCompressionSettings(), 401), (client.GetCompressionLevel(), 1))
    client.SetCompressionSettings(-1)
    expect((client.GetCompressionLevel(), -1), (client.GetCompressionAlgorithm(), -1))
    client.SetCompressionAlgorithm(0)  # a socket with no setting takes the lowest level
    expect((client.GetCompressionSettings(), 1))


# -- the handshake and the messages ROOT steps over ----------------------------


def test_a_message_that_asks_for_an_acknowledgement_is_given_its_ok(splittable):
    sock, plain = splittable
    plain.sendall(b"ok")  # the answer a peer would give, already waiting
    asking = TMessage(kMESS_STRING | kMESS_ACK)
    asking.WriteString("ack me")
    expect(
        (sock.Send(asking), asking.Length() - 4),
        (plain.recv(4096)[4:8], struct.pack(">I", kMESS_STRING | kMESS_ACK)),
        (sock.GetBytesRecv(), 2),
    )


def test_an_acknowledgement_that_is_not_ok_is_refused_by_what_it_was(splittable):
    sock, plain = splittable
    plain.sendall(b"no")
    asking = TMessage(kMESS_STRING | kMESS_ACK)
    asking.WriteString("ack me")
    with pytest.raises(FormatError) as raised:
        sock.Send(asking)
    assert "answered b'no'" in str(raised.value)


def test_a_message_asking_to_be_acknowledged_is_answered_where_it_is_read(splittable):
    sock, plain = splittable
    asking = TMessage(kMESS_STRING | kMESS_ACK)
    asking.WriteString("confirmed")
    plain.sendall(asking._wire())
    back = sock.Recv()
    expect((back.What(), kMESS_STRING), (back.ReadString(), "confirmed"), (plain.recv(2), b"ok"))


def test_the_messages_root_sends_before_an_object_are_stepped_over(splittable):
    """A ``TStreamerInfo`` record and a process id carry nothing this kit needs."""
    sock, plain = splittable
    plain.sendall(_message(kMESS_STREAMERINFO, b"\x00\x01"))
    plain.sendall(_message(kMESS_PROCESSID, struct.pack(">I", os.getpid())))
    plain.sendall(_message(kMESS_STRING, b"after both\x00"))
    expect((sock.Recv().ReadString(), "after both"))


def test_a_connection_that_closes_part_way_through_a_message_is_no_message(splittable):
    sock, plain = splittable
    plain.sendall(struct.pack(">I", 64))
    plain.close()
    expect((sock.Recv(), None))


def test_a_length_word_that_never_arrives_is_no_message(splittable):
    sock, plain = splittable
    plain.sendall(b"\x00\x00")
    plain.close()
    expect((sock.Recv(), None))


# -- the server socket ---------------------------------------------------------


def test_accept_answers_the_next_connection_and_nothing_when_none_comes():
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    try:
        expect((server.Accept(0, 0.01), None))  # a wait that runs out, not an error
        client = TSocket("127.0.0.1", server.GetLocalPort())
        accepted = server.Accept()
    finally:
        server.Close()
    try:
        expect(
            (accepted.IsValid(), True),
            (accepted.GetInetAddress().GetHostAddress(), "127.0.0.1"),
            (client.Send("in"), 3),
            (accepted.Recv().ReadString(), "in"),
            (server.Accept(), None),  # a listener given up accepts no one
            (server._selectable(), None),
        )
    finally:
        client.Close()
        accepted.Close()


def test_a_listener_is_ready_once_someone_is_waiting_to_be_accepted():
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    monitor = TMonitor()
    monitor.Add(server)
    try:
        expect((monitor.Select(1), kNoSocket))  # nobody has called yet
        client = TSocket("127.0.0.1", server.GetLocalPort())
        expect((monitor.Select(2000) is server, True))
        accepted = server.Accept()
    finally:
        server.Close()
    try:
        expect((client.IsValid(), True), (accepted.IsValid(), True))
    finally:
        client.Close()
        accepted.Close()


# -- the monitor ---------------------------------------------------------------


def test_select_answers_the_socket_that_has_something_waiting(connected):
    """C3: of two sockets watched, the one that has data is the one ``Select`` gives."""
    client, server = connected
    monitor = TMonitor()
    monitor.Add(client)
    monitor.Add(server)
    expect(
        (repr(monitor), "<TMonitor of 2 sockets>"),
        (monitor.Select(1), kNoSocket),  # nothing written yet
    )
    client.Send("here")
    expect((monitor.Select(-1) is server, True))  # ROOT's wait with no end, answered at once
    # a wait says a socket has something waiting; it does not take it off the socket
    expect((monitor.Select(1) is server, True))
    expect((server.Recv().ReadString(), "here"))


def test_a_socket_can_be_watched_for_writing_instead_of_reading(connected):
    client, server = connected
    monitor = TMonitor()
    monitor.SetInterest(client, TSocket.kWrite)
    monitor.SetInterest(server, TSocket.kRead)
    expect(
        (monitor.GetInterest(client), TSocket.kWrite),
        (monitor.GetInterest(server), TSocket.kRead),
        (monitor.GetInterest(TInetAddress()), 0),
        (monitor.Select(2000) is client, True),
    )
    monitor.SetInterest(client, 0)  # no interest of its own reads, as ROOT's does
    expect((monitor.GetInterest(client), TSocket.kRead))


def test_a_monitor_with_nothing_to_watch_waits_the_timeout_before_answering(connected):
    """ROOT's wait with no descriptor to watch sleeps for the timeout it was given."""
    client, _server = connected
    monitor = TMonitor()
    started = time.time()
    expect((monitor.Select(60), kNoSocket))
    waited = time.time() - started
    expect((waited >= 0.05, True), (waited < 5.0, True))
    monitor.Add(client)
    client.Close()
    started = time.time()
    expect((monitor.Select(60), kNoSocket))  # a closed socket is not watched
    expect((time.time() - started >= 0.05, True))
    expect((monitor.GetListOfActives(), [client]))


def test_a_caller_that_left_before_its_connection_was_accepted_is_passed_over():
    """A connection nobody is at the other end of is dropped, and the wait goes on."""
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    port = server.GetLocalPort()
    gone = socket.create_connection(("127.0.0.1", port), timeout=5)
    gone.close()  # a probe that says hello with the connection and leaves
    try:
        client = TSocket("127.0.0.1", port)
        accepted = server.Accept(0, 10.0)
    finally:
        server.Close()
    try:
        expect(
            (accepted.IsValid(), True),
            (accepted.GetLocalInetAddress().GetPort(), port),
            (client.Send("hello"), 6),
            (accepted.Recv().ReadString(), "hello"),
        )
    finally:
        client.Close()
        accepted.Close()


def test_a_caller_that_spoke_and_left_is_still_a_connection_to_serve():
    """What a caller sent before it went is queued, so its end is one to hand over."""
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    port = server.GetLocalPort()
    plain = socket.create_connection(("127.0.0.1", port), timeout=5)
    mess = TMessage(kMESS_STRING)
    mess.WriteString("said and went")
    plain.sendall(mess._wire())
    plain.close()
    try:
        accepted = server.Accept(0, 10.0)
    finally:
        server.Close()
    try:
        expect((accepted.Recv().ReadString(), "said and went"))
    finally:
        accepted.Close()


def test_a_connection_that_reset_before_it_was_accepted_is_passed_over():
    """A reset is as gone as a goodbye, and a peek at one raises rather than answering."""
    from xrdroot.pyroot.core import net

    class Reset:
        """A connection the far end reset. A real one resets once in a while, not always."""

        def setblocking(self, flag: bool) -> None:
            self.blocking = flag

        def recv(self, size: int, flags: int) -> bytes:
            raise ConnectionResetError(54, "Connection reset by peer")

    expect((net._still_there(Reset()), False))


def test_a_socket_taken_out_of_the_watch_is_put_back_by_activate(connected):
    client, server = connected
    monitor = TMonitor()
    monitor.Add(client)
    monitor.Add(server)
    monitor.DeActivateAll()
    expect(
        (monitor.IsActive(client), False),
        (monitor.GetActive(), 0),
        (monitor.GetListOfActives(), []),
        (monitor.GetListOfDeActives(), [client, server]),
    )
    monitor.Activate(server)
    expect((monitor.GetActive(), 1), (monitor.GetListOfActives(), [server]))
    monitor.ActivateAll()
    expect((monitor.GetActive(), 2))
    monitor.Remove(server)
    expect((monitor.GetActive(), 1), (monitor.GetListOfDeActives(), []))
    monitor.DeActivateAll()
    monitor.Remove(client)
    expect((monitor.GetListOfActives(), []), (monitor.GetListOfDeActives(), []))
    monitor.Add(client)
    monitor.RemoveAll()
    expect((monitor.GetActive(), 0))


def test_get_active_retires_a_socket_that_has_been_idle(connected):
    """``GetActive(ms)``: how many are still being watched, the idle ones put aside."""
    client, server = connected
    monitor = TMonitor()
    monitor.Add(client)
    monitor.Add(server)
    expect((monitor.GetActive(), 2), (monitor.GetActive(0), 2))  # 0 resets the clocks
    time.sleep(0.02)
    expect((monitor.GetActive(5), 0), (monitor.GetListOfDeActives(), [client, server]))
    client.Touch()
    monitor.ActivateAll()
    expect((monitor.GetActive(1000), 2), (monitor.GetActive(None), 2))


def test_an_interrupted_select_comes_back_at_once_with_zero(connected):
    client, _server = connected
    monitor = TMonitor()
    monitor.Add(client)
    monitor.Interrupt()
    expect((monitor.Select(10000), 0))
    expect((monitor.Select(1), kNoSocket))  # and the next wait is a real one again
    monitor.Interrupt()
    monitor.ResetInterrupt()
    expect((monitor.Select(1), kNoSocket))


def test_no_socket_is_the_cast_pointer_root_compares_a_wait_with():
    expect(
        (bool(kNoSocket == -1), True),
        (bool(kNoSocket == None), True),  # noqa: E711 - ROOT's own comparison, by value
        (bool(kNoSocket != 0), True),
        (bool(kNoSocket), False),
        (int(kNoSocket), -1),
        (hash(kNoSocket), hash(-1)),
        (repr(kNoSocket), "<no socket>"),
        (kNoSocket == kNoSocket, True),
    )


# -- a message whose bytes are made by hand ------------------------------------


def test_a_message_of_a_class_this_kit_does_not_describe_is_still_its_name(splittable):
    sock, plain = splittable
    name = b"TXyz\x00"
    record = b"\x01\x02\x03"
    count = BYTE_COUNT_MASK | (len(name) + len(record))
    plain.sendall(_message(kMESS_OBJECT, struct.pack(">II", count, NEW_CLASS_TAG) + name + record))
    back = sock.Recv()
    expect((back.GetClass().GetName(), "TXyz"), (back.ReadObject(), "TXyz"))


def test_a_message_of_no_kind_reads_an_object_as_the_members_it_has(splittable):
    """An object written without a class in front of it: read by whatever name it has."""
    sock, plain = splittable
    plain.sendall(_message(kMESS_ANY, struct.pack(">i", 7)))
    back = sock.Recv()
    expect((back.What(), kMESS_ANY), (back.ReadInt(), 7), (back.ReadObject(), None))


# -- a message whose compression saves nothing ---------------------------------


def test_a_message_compression_cannot_shrink_is_sent_as_it_stands():
    """ROOT's ``-1``: the blocks are no shorter, so the message goes out uncompressed."""
    sent = TMessage(kMESS_ANY)
    sent._data += random.Random(7).randbytes(400)  # fmt: skip - noise deflate cannot shrink
    sent.SetCompressionLevel(1)
    expect(
        (sent.Compress(), -1),
        (sent.CompLength(), 0),
        (len(sent._wire()), sent.Length()),
    )


# -- an object of a class no description names ---------------------------------


def test_a_class_word_that_names_no_class_leaves_the_message_without_one():
    """A message from a program whose class this kit has no description of."""
    body = struct.pack(">I", 7)
    back = TMessage._received(_message(kMESS_OBJECT, body)[4:])
    expect((back.GetClass(), None), (back._class, None))


# -- a connection that breaks rather than closes -------------------------------


def _reset_pair() -> tuple[TSocket, socket.socket]:
    """A wrapped socket whose peer has gone, with a reset sent rather than an end of file."""
    plain, other = socket.socketpair()
    other.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    other.close()
    return TSocket._adopt(plain), other


def test_a_socket_whose_peer_has_gone_writes_nothing_and_reads_nothing():
    sock, _gone = _reset_pair()
    try:
        expect(
            (sock._write(b"x") < 0, True),  # a connection that broke is no written bytes
            (sock.GetBytesSent(), 0),
            (sock.RecvRaw(4), b""),  # and no error raised for a read that cannot happen
        )
    finally:
        sock.Close()


def test_a_read_from_a_descriptor_closed_under_the_socket_is_no_bytes(connected):
    """A file descriptor given up behind the object's back: ROOT reads nothing, and raises none."""
    client, _server = connected
    client._socket.close()
    expect((client.RecvRaw(4), b""))


def test_a_socket_shut_for_writing_refuses_to_write_and_says_so(connected):
    client, _server = connected
    client._socket.shutdown(socket.SHUT_WR)
    expect((client.Send("nobody"), -1), (client.SendRaw(b"x"), -1))


# -- an object read where no class was named -----------------------------------


def test_an_object_read_out_of_a_message_with_no_class_is_read_without_one():
    body = struct.pack(">I", 7)
    back = TMessage._received(_message(kMESS_OBJECT, body)[4:])
    expect((back.ReadObject(), back._class))


# -- what a translated macro hands over: cells, and the class a socket is -----


def test_a_string_read_into_a_cell_lands_in_the_cell_the_macro_reads(connected):
    """``Recv(str, 32)`` where ``str`` is a cell: the bytes read, and the text in the cell."""
    client, server = connected
    cell = Cell("", "char[32]")
    client.Send("go 0")
    expect(
        (server.Recv(cell, 32), 9),  # ROOT's Int_t Recv(char *, Int_t): the bytes it read
        (cell.value, "go 0"),
    )
    client.Send("a longer message")
    expect((server.Recv(cell, 32) > 0, True), (cell.value, "a longer message"))


def test_a_message_read_into_a_cell_is_the_message_the_macro_then_uses(connected):
    """``Recv(mess)`` where ``mess`` is a cell: the message stored, and its bytes counted."""
    client, server = connected
    cell = Cell(None, "TMessage")
    client.Send("hello")
    got = server.Recv(cell)
    expect(
        (got, 10),  # its kind and "hello" and a NUL, which a macro tests with ``<= 0``
        (cell.value.ReadString(), "hello"),
        (cell.value.What(), kMESS_STRING),
    )


def test_a_read_of_no_message_into_a_buffer_or_a_cell_is_no_bytes(connected):
    client, server = connected
    server.Close()
    cell = Cell(client)
    expect((client.Recv(Cell(""), 8), -1), (client.Recv(cell), -1), (cell.value, None))


def test_a_string_read_with_a_maximum_and_no_buffer_answers_the_bytes_it_read(connected):
    """``Recv(max)`` alone is the convenience; with a maximum beside it, C++'s number."""
    client, server = connected
    client.Send("go 1")
    expect((server.Recv(32, 32), 9))


def test_a_read_of_a_message_of_another_kind_into_a_buffer_is_root_s_minus_one(connected):
    client, server = connected
    client.SendObject(_histogram())
    cell = Cell("", "char[32]")
    expect((server.Recv(cell, 32), -1), (cell.value, ""))


def test_a_string_message_read_into_a_cell_is_written_there_too(connected):
    """``mess->ReadString(str, 64)`` where ``str`` is a cell."""
    client, server = connected
    client.Send("a string message")
    message = server.Recv()
    cell = Cell("", "char[64]")
    expect((message.ReadString(cell, 64), "a string message"), (cell.value, "a string message"))


def test_a_socket_says_which_of_roots_classes_it_is(connected):
    """``s->IsA() == TServerSocket::Class()``: the answer a server loop asks for."""
    client, server = connected
    listening = ROOT.TServerSocket(-1)
    expect(
        (client.IsA().GetName(), "TSocket"),
        (ROOT.TSocket.Class(), client.IsA()),
        (server.IsA().GetName(), "TSocket"),
        (listening.IsA().GetName(), "TServerSocket"),
        (ROOT.TServerSocket.Class().GetName(), "TServerSocket"),
        (listening.IsA() == ROOT.TServerSocket.Class(), True),
        (ROOT.TSocket.Class() == ROOT.TServerSocket.Class(), False),
    )


def test_a_wait_that_ran_out_is_the_pointer_root_s_casts_minus_one_to():
    """``if ((s = mon->Select(20)) != (TSocket*)-1)``: the cast is the runtime's pointer."""
    cast = pointer_at(-1)
    # ROOT's own spelling puts the cast on the right: ``(s = mon->Select(20)) != (TSocket*)-1``
    expect((cast == -1, False), (kNoSocket == cast, True), (kNoSocket != cast, False))


def test_an_object_root_reports_as_deleted_is_one_this_kit_never_reports():
    """``ROOT::Detail::HasBeenDeleted``: ROOT's own loop test, answered for a live object."""
    expect(
        (ROOT.Detail.HasBeenDeleted(_histogram()), False),
        (ROOT.Detail.HasBeenDeleted(None), True),
        (ROOT.Detail.HasBeenDeleted(object()), False),
    )


def test_a_status_and_its_kind_are_received_into_the_places_handed_for_them(connected, capfd):
    """``treeClient.C``'s handshake: ``Recv(Int_t &status, Int_t &kind)``, and the same of a
    string of any kind, with ``Recv(char *, Int_t, Int_t &kind)``."""
    client, server = connected
    server.Send(3, 1)
    server.Send("hello", 77)
    server.Send("cut short", 78)
    run_source(
        "void f(TSocket *s) { Int_t status, kind, most = 4; char text[16];"
        ' int n = s->Recv(status, kind); printf("%d %d %d\\n", n, status, kind);'
        ' n = s->Recv(text, 16, kind); printf("%d %s %d\\n", n, text, kind);'
        ' n = s->Recv(text, most, kind); printf("%d %s %d\\n", n, text, kind); }',
        "f.C",
        (client,),
    )
    ROOT.gSystem.ProcessEvents()
    assert capfd.readouterr().out == "8 3 1\n10 hello 77\n14 cut 78\n"
    server.Close()
    status, kind = Cell(5, "int"), Cell(6, "int")
    expect((client.Recv(status, kind), -1), ((status.value, kind.value), (5, 6)))


# -- what the far end is, when it is not there ---------------------------------


def test_a_service_is_connected_to_by_its_name_and_one_unknown_is_said_to_be(monkeypatch, capfd):
    server = ROOT.TServerSocket(0, False, None, -1, ESocketBindOption.kInaddrLoopback)
    port = server.GetLocalPort()
    monkeypatch.setattr(socket, "getservbyname", lambda name, kind: {("here", "tcp"): port}[
        name, kind])  # fmt: skip
    sock = TSocket(server.GetLocalInetAddress(), "here")  # and the host by its address
    expect((sock.IsValid(), True), (sock.GetInetAddress().GetPort(), port))
    sock.Close()
    server.Close()
    monkeypatch.undo()
    expect((TSocket("localhost", "nosuchservice").IsValid(), False))
    said = capfd.readouterr().err
    assert '::GetServiceByName>: no service "nosuchservice" with protocol "tcp"\n\n' in said


def test_a_host_no_one_knows_has_no_address_and_a_path_no_one_listens_at_an_empty_one(monkeypatch):
    def unknown(_name):
        raise socket.gaierror(8, "nodename nor servname provided, or not known")

    monkeypatch.setattr(socket, "gethostbyname", unknown)
    expect(
        (TSocket("localhost", 1).GetInetAddress().IsValid(), False),
        (TSocket("/nowhere/at/all").GetInetAddress().GetHostName(), "UnknownHost"),
    )


def test_raw_bytes_are_read_into_memory_and_never_into_text(connected):
    client, server = connected
    server.SendRaw(b"abcd", 4)
    with pytest.raises(UnsupportedFeatureError) as raised:
        client.RecvRaw("", 4)
    assert "pass it memory from new char[n]" in str(raised.value)


def test_a_peer_that_leaves_without_acknowledging_is_a_message_not_sent(splittable):
    sock, plain = splittable
    asking = TMessage(kMESS_STRING | kMESS_ACK)
    asking.WriteString("ack me")
    plain.shutdown(socket.SHUT_WR)
    expect((sock.Send(asking), -1))


def test_text_is_sent_raw_as_its_characters_with_its_nul_where_the_length_counts_it(connected):
    client, server = connected
    expect((client.SendRaw("abc"), 3), (client.SendRaw(ROOT.TString("de"), 3), 3))
    expect((server.RecvRaw(6), b"abcde\0"), (client.SendRaw("long", 2), 2))
    expect((server.RecvRaw(2), b"lo"))


def test_a_socket_is_waited_on_until_it_can_be_read_or_written(connected):
    client, server = connected
    expect(
        (client.Select(TSocket.kRead, 1), 0),
        (client.Select(TSocket.kWrite, 1000), 1),
        (server.SendRaw(b"x"), 1),
        (client.Select(), 1),
    )
    client.Close()
    expect((client.Select(), -1))
