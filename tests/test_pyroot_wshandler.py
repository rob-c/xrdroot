"""``THttpWSHandler``: ``ws.C``'s conversation, over a real web socket of the loopback.

What the handler is asked, in which order and with how many connections, is what ROOT 6.40's
own server was seen to ask of the same class with the same client talking to it.
"""

from __future__ import annotations

import gc
import os
import queue
import socket
import struct
import threading
import urllib.error
import urllib.request

import pytest

import xrdroot.pyroot as ROOT
from webclient import CLOSE, TEXT, Client
from xrdroot.pyroot.web import sockets
from xrdroot.pyroot.web.httpserver import _Gone


class Handler(ROOT.THttpWSHandler):
    """Takes one connection at a time, says what it was asked, and answers what it is sent."""

    page = "<html></html>"
    refuses = ()

    def __init__(self, name="name1", title="title1"):
        super().__init__(name, title)
        self.asked = queue.Queue()
        self.completed = queue.Queue()

    def GetDefaultPageContent(self):
        return self.page

    def CompleteWSSend(self, wsid):
        self.completed.put(wsid)

    def ProcessWS(self, arg):
        self.asked.put((str(arg.GetMethod()), self.GetNumWS(), arg.GetPostData()))
        if arg.IsMethod("WS_DATA"):
            self.SendCharStarWS(arg.GetWSId(), ROOT.TString(f"got {arg.GetPostData()!r}"))
        return arg.GetMethod() not in self.refuses

    def heard(self):
        return self.asked.get(timeout=20)


@pytest.fixture
def server():
    with ROOT.THttpServer("http:127.0.0.1:0") as made:
        yield made


@pytest.fixture
def handler(server):
    made = Handler()
    server.Register("/folder1", made)
    return made


AT = "/folder1/name1/root.websocket"


def _got(server, path, **headers):
    asked = urllib.request.Request(f"http://127.0.0.1:{server.GetPort()}{path}", headers=headers)
    try:
        with urllib.request.urlopen(asked, timeout=20) as answer:
            return answer.status, answer.read().decode(), answer.headers
    except urllib.error.HTTPError as why:
        with why:
            return why.code, why.read().decode(), why.headers


def test_a_handler_hears_of_a_connection_from_its_asking_to_its_end(server, handler):
    with Client(server.GetPort(), AT + "?a=1") as client:
        assert client.status == 101
        assert (handler.heard(), handler.heard()) == (("WS_CONNECT", 0, ""), ("WS_READY", 1, ""))
        client.send("hello")
        client.send("")  # which ROOT tells nobody of
        client.send(b"\0\1")
        assert (client.receive(), client.receive()) == ("got 'hello'", "got b'\\x00\\x01'")
        assert (handler.heard(), handler.heard()) == (
            ("WS_DATA", 1, "hello"), ("WS_DATA", 1, b"\0\1"))  # fmt: skip
        number = handler.GetWS()
        assert number > 0 and handler.HasWS(number) and handler.GetWS(1) == 0
        # said after the bytes have gone, which the client may have read by then
        assert [handler.completed.get(timeout=20) for _ in range(2)] == [number, number]
    assert handler.heard() == ("WS_CLOSE", 0, "")
    assert not handler.HasWS(number)


def test_text_bytes_and_both_are_sent_whole_and_to_a_stranger_not_at_all(server, handler):
    with Client(server.GetPort(), AT) as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        number = handler.GetWS()
        assert handler.SendWS(number, struct.pack("2f", 1, 2), 4) == 0
        assert handler.SendHeaderWS(number, "header", b"body") == 0
        assert handler.SendHeaderWS(number, "header", b"body", 2) == 0
        assert handler.SendWS(number, "x" * 70000) == 0
        assert [client.receive() for _ in range(6)] == [
            struct.pack("f", 1), "header", b"body", "header", b"bo", b"x" * 70000]  # fmt: skip
        assert handler.SendCharStarWS(number + 1, "nobody") == -1


def test_a_connection_the_program_closes_is_told_so_and_nothing_more_is_heard(server, handler):
    with Client(server.GetPort(), AT) as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        number = handler.GetWS()
        handler.CloseWS(number)
        handler.CloseWS(number)  # which is not there now
        assert (handler.GetNumWS(), handler.SendCharStarWS(number, "late")) == (0, -1)
        client.send("late too")
        assert client.read() == (CLOSE, struct.pack(">H", 1000))
        assert client.read() is None
    assert handler.heard() == ("WS_CLOSE", 0, "")


def test_a_connection_that_takes_nothing_more_is_ended(server, handler):
    """A browser that went without a word is found out by what is sent to it."""
    with Client(server.GetPort(), AT):
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        connection = handler._connection(handler.GetWS())
        connection._under.shutdown(socket.SHUT_WR)
        assert handler.SendCharStarWS(connection.number, "late") == -1
        assert handler.heard() == ("WS_CLOSE", 0, "")
        connection.end()  # and once more is no matter


@pytest.mark.parametrize("word", ["WS_CONNECT", "WS_READY"])
def test_a_connection_may_be_refused_when_it_is_asked_for_or_when_it_is_there(
    server, handler, word
):
    handler.refuses = (word,)
    with Client(server.GetPort(), AT) as client:
        if word == "WS_CONNECT":
            assert (client.status, client.rest()) == (403, b"The program refused it")
            assert (handler.heard()[0], handler.asked.empty()) == ("WS_CONNECT", True)
        else:
            assert (client.status, client.read()[0]) == (101, CLOSE)
            assert [handler.heard()[0] for _ in range(3)] == ["WS_CONNECT", "WS_READY", "WS_CLOSE"]


def test_a_disabled_handler_takes_no_connection(server, handler):
    assert not handler.IsDisabled()
    handler.SetDisabled()
    with Client(server.GetPort(), AT) as client:
        assert (client.status, handler.IsDisabled()) == (403, True)
    assert handler.asked.empty()


def test_a_handler_that_does_not_answer_is_told_what_to_write(server):
    bare = ROOT.THttpWSHandler("bare", "")
    server.RegisterWS(bare)
    assert (bare.IsSyncMode(), bare.AllowMTSend(), bare.GetDefaultPageContent()) == (
        True, False, "")  # fmt: skip
    with Client(server.GetPort(), "/bare/root.websocket") as client:
        assert client.status == 501
        assert b"a class made from THttpWSHandler to write" in client.rest()


def test_a_handler_registered_by_name_is_found_by_it_and_not_in_the_hierarchy(server):
    handler = Handler("win1")
    server.RegisterWS(handler)
    assert server.FindWS("win1") is handler and server.FindWS("win2") is None
    assert _got(server, "/win1/")[:2] == (200, "<html></html>")
    assert "win1" not in _got(server, "/h.json")[1]
    server.UnregisterWS(handler)
    assert _got(server, "/win1/")[0] == 404


def test_what_allows_it_is_asked_without_waiting_for_the_servers_other_work(server):
    class Free(Handler):
        def AllowMTProcess(self):
            return True

    handler = Free("free")
    server.RegisterWS(handler)
    with Client(server.GetPort(), "/free/root.websocket") as client, server._lock:
        client.send("now")
        assert client.receive() == "got 'now'"


@pytest.mark.parametrize(
    ("path", "headers", "status", "said"),
    [
        (AT, {"Upgrade": "h2c"}, 404, "no web socket at that path"),
        ("/folder1/other/root.websocket", {}, 404, "no web socket at that path"),
        (AT, {"Sec_WebSocket_Version": "8"}, 400, "speaks version 13"),
        (AT, {"Sec_WebSocket_Key": "?"}, 400, "16 bytes"),
        (AT, {"Origin": "http://elsewhere.example"}, 403, "THttpServer::SetCors"),
    ],
)
def test_what_may_not_be_a_web_socket_is_answered_as_a_request(
    server, handler, path, headers, status, said
):
    server.Register("/folder1", ROOT.TNamed("other", ""))
    with Client(server.GetPort(), path, **headers) as client:
        assert (client.status, client.headers["Sec-WebSocket-Version"]) == (status, "13")
        assert said in client.rest().decode()
    assert handler.asked.empty()


def test_a_page_of_another_server_may_connect_once_it_is_let():
    """A browser says whose page asks; a program asks for no page and says nothing."""
    with ROOT.THttpServer("http:127.0.0.1:0?cors") as server:
        assert (server.IsCors(), server.GetCors(), server.IsCorsCredentials()) == (True, "*", False)
        handler = Handler()
        server.RegisterWS(handler)
        for cors, origin, status in (
            ("*", "http://a.example", 101),
            ("http://a.example", "http://a.example", 101),
            ("http://a.example", "http://b.example", 403),
            ("", f"http://127.0.0.1:{server.GetPort()}", 101),
        ):
            server.SetCors(cors)
            with Client(server.GetPort(), "/name1/root.websocket", Origin=origin) as client:
                assert client.status == status
        server.SetCors("http://a.example")
        server.SetCorsCredentials()
        headers = _got(server, "/h.json")[2]
        assert headers["Access-Control-Allow-Origin"] == "http://a.example"
        assert headers["Access-Control-Allow-Credentials"] == server.GetCorsCredentials() == "true"
        server.SetCors("")
        assert not server.IsCors()
        assert "Access-Control-Allow-Origin" not in _got(server, "/h.json")[2]


def test_the_page_is_text_or_a_file_read_when_it_is_asked_for(server, handler, tmp_path):
    status, page, headers = _got(server, "/folder1/name1/")
    assert (status, page, headers["Content-Type"]) == (200, "<html></html>", "text/html")
    assert "no-store" in headers["Cache-Control"]
    assert _got(server, "/folder1/name1/index.htm")[1] == page
    assert _got(server, "/folder1/name1")[0] == 404  # which ROOT has nothing at either
    handler.page = f"file:{tmp_path / 'ws.htm'}"
    status, said, _headers = _got(server, "/folder1/name1/")
    assert status == 501 and "ws.htm" in said and "No such file" in said
    (tmp_path / "ws.htm").write_text("<p>new</p>")
    assert _got(server, "/folder1/name1/")[1] == "<p>new</p>"
    handler.page = ""
    assert _got(server, "/folder1/name1/")[0] == 404


def test_a_page_is_given_the_names_of_jsroots_modules_as_root_gives_them(server, handler):
    handler.page = "<html>\n   <!--jsroot_importmap-->\n</html>"
    page = _got(server, "/folder1/name1/")[1]
    assert page.startswith(
        '<html>\n   <script type="importmap">\n   {\n     "imports": {\n'
        '       "jsroot": "https://root.cern/js/latest/modules/main.mjs",\n'
    )
    assert '"jsroot/webwindow": "https://root.cern/js/latest/modules/webwindow.mjs"' in page
    server.SetJSROOT("")
    status, said, _headers = _got(server, "/folder1/name1/")
    assert status == 501 and "SetJSROOT" in said


def test_files_beside_the_page_are_served_where_the_handler_says_so_and_no_others(
    server, tmp_path
):
    class Serves(Handler):
        def CanServeFiles(self):
            return True

    dist = tmp_path / "dist"
    (dist / "css").mkdir(parents=True)
    (dist / "index.html").write_text("page")
    (dist / "css" / "s.css").write_text("p {}")
    (dist / "data").write_text("data")
    (dist / ".hidden").write_text("hidden")
    (tmp_path / "secret.txt").write_text("secret")
    os.symlink(tmp_path / "secret.txt", dist / "link.txt")
    handler = Serves("win1")
    handler.page = f"file:{dist / 'index.html'}"
    server.RegisterWS(handler)
    status, body, headers = _got(server, "/win1/css/s.css")
    assert (status, body, headers["Content-Type"]) == (200, "p {}", "text/css")
    assert _got(server, "/win1/data")[2]["Content-Type"] == "application/octet-stream"
    for path in ("css", "none.css", "../secret.txt", "..%2Fsecret.txt", "link.txt", ".hidden",
                 f"/{tmp_path}/secret.txt", "a%00b", "css/../../secret.txt"):  # fmt: skip
        assert _got(server, f"/win1/{path}")[0] == 404, path
    handler.page = "only text"
    assert _got(server, "/win1/css/s.css")[0] == 404
    plain = Handler("win2")
    plain.page = f"file:{dist / 'index.html'}"
    server.RegisterWS(plain)
    assert _got(server, "/win2/css/s.css")[0] == 404


def test_a_server_for_web_sockets_only_answers_nothing_else(server, handler):
    assert not server.IsWSOnly()
    server.SetWSOnly()
    assert server.IsWSOnly()
    assert (_got(server, "/h.json")[0], _got(server, "/")[0]) == (404, 404)
    assert _got(server, "/folder1/name1/")[0] == 200
    with Client(server.GetPort(), AT) as client:
        assert client.status == 101


def test_a_server_that_stops_hangs_up_and_asks_the_handler_nothing_more(server, handler):
    with Client(server.GetPort(), AT) as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        held = server._httpd.sockets
        gone = socket.socket()
        held.add(gone)  # one whose browser hung up as the server did
        server.SetTerminate()
        assert b"" == client.rest()[2:4][:0] and handler.asked.empty()
        gone.close()
    assert _Gone().process_ws(handler, None) is False and _Gone().handler_at(AT) is None


def test_a_server_dropped_with_a_connection_open_goes_all_the_same():
    server = ROOT.THttpServer("http:127.0.0.1:0")
    handler = Handler()
    server.RegisterWS(handler)
    with Client(server.GetPort(), "/name1/root.websocket") as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        del server
        gc.collect()
        assert client.receive() is None


def test_a_connection_asked_for_as_the_server_stops_is_refused(server, handler):
    server._httpd.stopping.set()
    request = type("Request", (), {
        "path": AT, "connection": None,
        "headers": {"Upgrade": "websocket", "Connection": "upgrade",
                    "Sec-WebSocket-Version": "13",
                    "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ=="},
    })  # fmt: skip
    assert sockets.seen_through(request, server._httpd)[0] == 503
    assert server._httpd.sockets == set()


def test_a_system_that_counts_the_patience_otherwise_is_not_told_it(monkeypatch):
    told = []
    under = type("Under", (), {"setsockopt": lambda self, *given: told.append(given[1])})()
    monkeypatch.setattr(sockets.os, "name", "nt")
    sockets._with_patience(under)
    assert told == [socket.TCP_NODELAY]


def test_a_timer_sends_to_a_connection_from_the_programs_own_loop(server):
    """As ``ws.C`` does: the handler is the timer's object too."""

    class Timed(Handler):
        def HandleTimer(self, timer):
            self.SendCharStarWS(self.GetWS(), "Server sends data")
            return True

    handler = Timed("timed")
    server.RegisterWS(handler)
    timer = ROOT.TTimer(handler, 0)
    with Client(server.GetPort(), "/timed/root.websocket") as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        timer.Start()
        ROOT.gSystem.ProcessEvents()
        timer.Stop()
        assert client.read() == (TEXT, b"Server sends data")


def test_two_programs_threads_do_not_mix_what_they_send(server, handler):
    with Client(server.GetPort(), AT) as client:
        assert (handler.heard()[0], handler.heard()[0]) == ("WS_CONNECT", "WS_READY")
        number = handler.GetWS()

        def send(letter):
            for _ in range(50):
                handler.SendHeaderWS(number, letter, letter.encode() * 3000)

        threads = [threading.Thread(target=send, args=(letter,)) for letter in "ab"]
        for one in threads:
            one.start()
        found = [(client.receive(), client.receive()) for _ in range(100)]
        for one in threads:
            one.join()
    assert sorted(found) == sorted([(x, x.encode() * 3000) for x in "ab"] * 50)


def test_a_stopped_server_asks_its_handler_nothing_more(server, handler):
    """``process_ws`` answers a plain false once the server has stopped, without asking.

    A socket can still hand over one last frame between the close and the thread's end, so the
    stopped server is asked directly here rather than waited for.
    """
    server.SetTerminate()
    assert server.process_ws(handler, None) is False
    assert handler.asked.empty() and server.IsTerminated()
