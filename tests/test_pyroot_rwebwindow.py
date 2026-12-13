"""``RWebWindow`` with a browser's end of the connection, in the place of JSROOT's.

The packets, their credits and their hashes are what ROOT 6.40's own window was seen to send the
same client, and JSROOT's ``webwindow.mjs`` was run against both servers by hand.
"""

from __future__ import annotations

import gc
import hashlib
import hmac
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

import xrdroot.pyroot as ROOT
from webclient import Client
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import events
from xrdroot.pyroot.web import rwebwindow
from xrdroot.pyroot.web.windowconn import WindowConnection, new_key

URL = re.compile(r"http://localhost:(\d+)(/win\d+/)(?:\?key=([^&#]*))?(?:&?\??token=(\w+))?(?:#(.*))?")


class Browser:
    """What ``connectWebWindow`` does: sign, number, count and send."""

    def __init__(self, url, ntry=1, key=None):
        port, self.path, made, token, session = URL.fullmatch(url).groups()
        self.port, self.session, self.key = int(port), session or "", key or made or ""
        self.number, self.seen, self.credits = 1, 10, 10
        proof = f"key={self.signed(f'attempt_{ntry}'.encode())}&ntry={ntry}&token={token}"
        self.client = Client(self.port, f"{self.path}root.websocket?{proof}")

    @property
    def status(self):
        return self.client.status

    def signed(self, message):
        secret = hashlib.sha256((self.session + self.key).encode()).digest()
        return hmac.new(secret, message, "sha256").hexdigest() if self.key else "none"

    def send(self, text, channel=1, proof=None, number=None):
        rest = f"{number or self.number}:{self.seen}:{self.credits}:{channel}:{text}"
        self.number += 1
        self.seen = 0
        self.credits -= 1
        self.client.send(f"{proof or self.signed(rest.encode())}:{rest}")

    def ready(self, renew=""):
        self.send(f"READY={renew}{self.key}", 0)

    def read(self):
        """The next packet's channel and text, its hash and its number checked."""
        message = self.client.receive()
        if message is None:
            return None
        proof, rest = message.split(":", 1)
        assert proof == self.signed(rest.encode())
        _number, seen, _credits, channel, text = rest.split(":", 4)
        self.seen += 1
        self.credits += int(seen)
        return int(channel), text

    def close(self):
        self.client.close()


class Heard:
    """What a window's callbacks were told."""

    def __init__(self, window):
        self.window, self.told = window, []
        window.SetCallBacks(
            lambda number: self.told.append(("connect", number)),
            lambda number, text: self.told.append((number, text)),
            lambda number: self.told.append(("disconnect", number)),
        )

    def wait(self, count):
        """Have the window deal with events until so much has been told, and take it."""
        assert self.window.WaitForTimed(lambda spent: len(self.told) >= count, 20.0) is True
        told, self.told = self.told, []
        return told


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setattr(events, "ROUND", {})
    monkeypatch.setattr(ROOT.RWebWindowsManager, "_single", False)
    made = ROOT.RWebWindowsManager.Instance().CreateWindow()
    made.SetDefaultPage("<html><script>connectWebWindow({ a: 1 })</script></html>")
    made.SetConnLimit(0)
    return made


@pytest.fixture
def heard(window):
    return Heard(window)


@pytest.fixture
def opened():
    """Opens browsers, and closes them when the test is over."""
    held = []

    def at(url, *given, **named):
        held.append(Browser(url, *given, **named))
        return held[-1]

    yield at
    for one in held:
        one.close()


def _page(url, path="", key=True):
    port, at, made = URL.fullmatch(url).groups()[:3]
    asked = f"http://127.0.0.1:{port}{at}{path}" + (f"?key={made}" if key else "")
    try:
        with urllib.request.urlopen(asked, timeout=20) as answer:
            return answer.status, answer.read().decode()
    except urllib.error.HTTPError as why:
        why.close()
        return why.code, ""


def test_the_hashes_are_the_ones_root_and_jsroot_make():
    """Packets of one connection to ROOT's own window, as they came."""
    one = WindowConnection(
        2,
        "2994ad65-abf8e129-9f47a919-fc8a6b1d-0774022c-aff51d65-183c6e26-3cf200dc",
        "f1b27569-4c7deb84-f46e924d-49f4ff73-bfb22914-a343689a-b11d2ed3-7d3b21cb",
    )
    proof = "3fb54415f85e8411826e601e820382fa14493d6fa65604e10da06e428b424947"
    assert one.expects(proof, "1", True) and one.expects(proof, "1", False)
    assert not one.expects(proof, "1", True)  # the same try again is somebody else's
    for other in ("2", "", "x", "9" * 30):
        assert not one.expects(proof, other, True)
    assert not one.expects("é", "1", False)
    one.socket, one.credits, one.received = 7, 10, 1
    one.client_credits = 10
    one.queue.append((1, "welcome"))
    sent = []
    one.flush(sent.extend)
    one.received, one.credits = 1, 9
    one.queue.append((1, b"\x00\x00\x80?\x00\x00\x00@"))
    one.flush(sent.extend)
    assert sent == [
        "63d988e4a160796e96729afeed9b772a4d9ed888bc5204a52eb8cc810ffdba61:1:1:10:1:welcome",
        "43f868515df97d3fee8321c7b9ff4ed6f26c0ba7039587ecd80374f38680a988:2:1:9:1:$$binary$$"
        "b152020b88df67ed17e67e37a277613e990279159d7de57965831f0ce8ed9419",
        b"\x00\x00\x80?\x00\x00\x00@",
    ]


def test_a_packet_that_says_no_numbers_is_none():
    one = WindowConnection(1, "", "")
    for message in ("", "none", "none:1:2:3", "none:1:x:3:1:text", "none:-1:2:3:1:text"):
        assert one.packet(message) is None
    assert one.packet("none:1:2:3:1:a:b").text == "a:b"
    assert len(set(new_key().split("-"))) == 8


def test_a_window_says_who_has_it_open(window, heard, opened):
    url = window.GetUrl()
    assert (window.NumConnections(), window.NumConnections(True)) == (0, 1)
    assert window.HasConnection(0, False) and not window.HasConnection()
    opened(url).ready()
    ((what, number),) = heard.wait(1)
    assert what == "connect"
    assert (window.GetConnectionId(), window.GetConnections()) == (number, [number])
    assert (window.GetConnectionId(1), window.GetConnections(number)) == (0, [])
    assert window.HasConnection(number) and window.CanSend(number) and window.CanSend(0, False)


def test_a_browser_opens_the_address_and_the_two_talk(window, heard, opened):
    browser = opened(window.GetUrl())
    assert browser.status == 101
    browser.ready()
    ((_what, number),) = heard.wait(1)
    browser.send("hello: grün")
    assert heard.wait(1) == [(number, "hello: grün")]
    browser.send("to a window inside this one, of which there is none", 2)
    window.Send(number, "grüß: dich")
    window.SendBinary(0, b"\x01\x02\x03", 2)
    window.SendBinary(number, b"")
    assert browser.read() == (1, "grüß: dich")
    assert browser.read() == (1, "$$binary$$" + browser.signed(b"\x01\x02"))
    assert browser.client.receive() == b"\x01\x02"
    assert browser.read() == (1, "$$nullbinary$$")
    browser.close()
    assert heard.wait(1) == [("disconnect", number)]
    assert window.NumConnections(True) == 0


def test_a_key_lets_one_browser_in_once(window, opened):
    url = window.GetUrl()
    assert opened(url, key="another").status == 403
    assert opened(url).status == 101
    assert opened(url).status == 403


def test_two_who_ask_with_one_key_at_once_do_not_both_come(window):
    """The second is let ask, and finds the key taken by the first when it has come."""
    window.GetUrl()
    arg = ROOT.THttpCallArg()
    one = window._awaited[0]
    arg.SetQuery(f"key={one.signed(b'attempt_1')}&ntry=1")
    assert window._came(arg) is True
    arg.SetWSId(99)
    assert window._came(arg) is False
    assert window._went(arg) is True and window.NumConnections() == 1


def test_messages_wait_for_a_browser_that_is_slow_and_too_many_are_lost(
    window, heard, opened, capfd
):
    browser = opened(window.GetUrl())
    browser.ready()
    ((_what, number),) = heard.wait(1)
    window.SetMaxQueueLength(3)
    for at in range(14):
        window.Send(number, f"m{at}")
    assert (window.GetSendQueueLength(number), window.GetSendQueueLength(99)) == (3, -1)
    assert not window.CanSend(number) and not window.CanSend(number, False)
    assert window.GetMaxQueueLength() == 3
    assert "Maximum queue length achieved" in capfd.readouterr().err
    assert [browser.read()[1] for _ in range(10)] == [f"m{at}" for at in range(10)]
    browser.send("READY", 0)  # which says that ten have come
    assert [browser.read()[1] for _ in range(3)] == ["m10", "m11", "m12"]


def test_a_browser_that_is_running_out_is_told_that_what_it_sent_has_come(window, heard, opened):
    browser = opened(window.GetUrl())
    browser.ready()
    for at in range(8):
        browser.send(str(at))
    assert len(heard.wait(9)) == 9
    assert browser.read() == (0, "KEEPALIVE")


def test_what_is_not_signed_or_came_before_is_ignored(window, heard, opened, capfd):
    browser = opened(window.GetUrl())
    browser.ready()
    heard.wait(1)
    browser.send("forged", proof="0" * 64)
    browser.send("again", number=1)
    browser.client.send(b"\xff\xfe")
    browser.number = 5
    browser.send("after")
    assert [text for _number, text in heard.wait(1)] == ["after"]
    assert capfd.readouterr().err.count("not signed, or not new") == 3


def test_a_page_loaded_again_comes_back_by_the_key_it_was_given(window, heard, opened):
    url = window.GetUrl()
    browser = opened(url)
    browser.ready("generate_key;")
    channel, text = browser.read()
    assert channel == 0 and text.startswith("NEW_KEY=")
    browser.send("GENERATE_KEY", 0)
    key = browser.read()[1].removeprefix("NEW_KEY=")
    ((_what, number),) = heard.wait(1)
    browser.close()
    assert heard.wait(1) == [("disconnect", number)]
    again = opened(url, key=key)
    assert again.status == 101
    again.ready()
    assert heard.wait(1) == [("connect", number)]


def test_a_page_with_another_windows_key_is_turned_away(window, heard, opened, capfd):
    browser = opened(window.GetUrl())
    browser.send("READY=another", 0)
    assert browser.read() is None
    assert "with the key of another" in capfd.readouterr().err
    browser.close()
    assert window.WaitForTimed(lambda spent: not window.NumConnections(), 20.0) is True
    assert heard.told == []


def test_a_browser_is_asked_to_close_and_does(window, heard, opened):
    first, second = opened(window.GetUrl()), opened(window.GetUrl())
    first.ready()
    [(_what, number)] = heard.wait(1)  # whose it is, before the other is ready too
    second.ready()
    heard.wait(1)
    window.CloseConnection(number)
    assert first.read() == (0, "CLOSE")
    window.CloseConnections()
    assert second.read() == (0, "CLOSE")


def test_a_window_with_a_panel_is_the_programs_once_the_panel_is_up(window, heard, opened):
    window.SetPanelName("localapp.view.Panel")
    browser = opened(window.GetUrl())
    browser.ready()
    assert browser.read() == (1, "SHOWPANEL:localapp.view.Panel")
    browser.send("PANEL_READY")
    assert heard.wait(1)[0][0] == "connect"
    browser.send("text")
    assert heard.wait(1)[0][1] == "text"
    other = opened(window.GetUrl())
    other.ready()
    other.read()
    other.send("PANEL_ERROR")
    assert other.read() is None


def test_no_more_browsers_than_the_limit_have_it_open(window, opened):
    window.SetConnLimit(1)
    urls = [window.GetUrl(), window.GetUrl()]
    assert [opened(url).status for url in urls] == [101, 403]


def test_a_token_is_asked_for_beside_the_key_or_instead_of_it(window, heard, opened):
    window.SetConnToken("word")
    url = window.GetUrl()
    assert "&token=word#" in url
    assert opened(url.replace("token=word", "token=other")).status == 403
    assert opened(url).status == 101
    window.SetRequireAuthKey(False)
    assert not window.IsRequireAuthKey()
    plain = window.GetUrl()
    assert plain.endswith(f"/{window.GetAddr()}/?token=word")
    browser = opened(plain)
    browser.ready()
    heard.wait(1)
    window.SendBinary(0, b"1")
    assert browser.read() == (1, "$$binary$$")
    window.SetConnToken()
    assert window.GetUrl(False) == f"/{window.GetAddr()}/"


def test_the_page_is_for_those_with_a_key_and_is_told_the_users_arguments(window):
    url = window.GetUrl()
    assert _page(url, key=False)[0] == 404
    assert _page(url) == (200, "<html><script>connectWebWindow({ a: 1 })</script></html>")
    window.SetUserArgs('{"b": 2}')
    assert 'connectWebWindow({user_args: {"b": 2}, a: 1 })' in _page(url)[1]
    window.SetUserArgs("")
    window.SetRequireAuthKey(False)
    assert _page(url, key=False)[0] == 200
    server = window.GetServer()
    assert server is window.GetManager().GetServer() and server.GetBindAddr() == "127.0.0.1"
    assert server.IsWSOnly() and _page(url, "../h.json")[0] == 404


def test_the_files_beside_the_page_are_served_with_it(window, tmp_path):
    (tmp_path / "index.html").write_text("page")
    (tmp_path / "style.css").write_text("p {}")
    window.SetDefaultPage(f"file:{tmp_path / 'index.html'}")
    url = window.GetUrl()
    assert (_page(url), _page(url, "style.css", False)) == ((200, "page"), (200, "p {}"))


def test_callbacks_are_called_at_once_in_the_servers_threads_where_that_is_asked(
    window, opened
):
    called = threading.Event()
    window.SetConnectCallBack(lambda number: called.set())
    window.UseServerThreads()
    opened(window.GetUrl()).ready()
    assert called.wait(20)
    ROOT.gSystem.ProcessEvents()  # which then has nothing to tell
    window.StopThread()
    window.AssignThreadId()


def test_a_window_is_told_the_news_by_the_event_loop_too(window, heard, opened):
    opened(window.GetUrl()).ready()
    late = time.monotonic() + 20
    while not heard.told and time.monotonic() < late:
        ROOT.gSystem.ProcessEvents()
    assert heard.told[0][0] == "connect"
    window.Reset()
    window._news.append(("data", (1, "nobody asks")))
    window.Sync()
    assert len(heard.told) == 1


def test_a_wait_comes_to_what_its_check_does_or_runs_out_of_time(window, opened):
    assert window.WaitForTimed(lambda spent: 7 if spent > 0.02 else 0) == 7
    assert window.WaitForTimed(lambda spent: 0, 0.02) == -3
    window.SetOperationTmout(0.02)
    assert (window.GetOperationTmout(), window.WaitForTimed(lambda spent: 0)) == (0.02, -3)
    with pytest.raises(UnsupportedFeatureError, match="call GetUrl"):
        window.WaitFor(lambda spent: 1)
    browser = opened(window.GetUrl())
    assert window.WaitFor(lambda spent: 5) == 5
    window.Run(0.02)
    browser.close()
    assert window.WaitForTimed(lambda spent: not window.NumConnections(True), 20.0) is True
    assert window.NumConnections() == 0
    window._news.append(("data", (1, "said")))
    assert window.Run() is None  # ROOT's deals with what has come, and waits for nobody
    assert not window._news


def test_the_program_ends_at_its_next_moment_once_it_is_told_to(window):
    window.TerminateROOT()
    with pytest.raises(SystemExit):
        ROOT.gSystem.ProcessEvents()


def test_a_window_nobody_holds_goes_and_hangs_up(monkeypatch, opened):
    monkeypatch.setattr(events, "ROUND", {})
    window = ROOT.RWebWindow.Create()
    handler, turn = window._handler, None
    url = window.GetUrl()
    (turn,) = events.ROUND.values()
    browser = opened(url)
    assert browser.status == 101
    server = window.GetServer()
    del window
    gc.collect()
    assert browser.client.receive() is None
    assert (events.ROUND, server.FindWS(handler.GetName()), _page(url)[0]) == ({}, None, 404)
    turn()  # as a round begun before it went would
    arg = ROOT.THttpCallArg()
    handler.VerifyDefaultPageContent(arg)
    assert (handler.GetDefaultPageContent(), handler.ProcessWS(arg)) == ("", False)
    rwebwindow._withdrawn(handler, lambda: None)  # and after its server


def test_the_manager_serves_windows_and_nothing_else(monkeypatch):
    manager = ROOT.RWebWindowsManager.Instance()
    assert ROOT.RWebWindowsManager.Instance() is manager
    monkeypatch.setattr(ROOT.RWebWindowsManager, "_instance", None)
    other = ROOT.RWebWindowsManager.Instance()
    assert other is not manager and other.GetServer() is None
    window = other.CreateWindow()
    assert (window.GetId(), window.GetAddr(), window.GetDisplayConnection()) == (1, "win1", 0)
    with pytest.raises(UnsupportedFeatureError, match="RWebWindowsManager::ShowWindow"):
        other.ShowWindow(window)
    with pytest.raises(AttributeError):
        other.__wrapped__  # noqa: B018
    ROOT.RWebWindowsManager.SetSingleConnMode(False)
    window.SetConnLimit(4)
    assert window.GetConnLimit() == 4
    ROOT.RWebWindowsManager.SetSingleConnMode()
    assert window.GetConnLimit() == 1


def test_the_port_is_the_one_named_or_a_free_one_of_roots(monkeypatch):
    monkeypatch.setattr(rwebwindow.gEnv, "GetValue", lambda name, default: 8123)
    assert rwebwindow._port() == 8123
    monkeypatch.undo()
    with socket.socket() as taken, socket.socket() as free:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        free.bind(("127.0.0.1", 0))
        ports = [taken.getsockname()[1], free.getsockname()[1]]
        offered = iter(ports)
        monkeypatch.setattr(
            rwebwindow.random.SystemRandom, "randrange", lambda self, *given: next(offered)
        )
        assert rwebwindow._port() == ports[1]


def test_a_connection_that_has_just_gone_is_sent_nothing(window, opened):
    """The window has yet to hear of it, and its handler has."""
    browser = opened(window.GetUrl())
    browser.ready()
    assert window.WaitForTimed(lambda spent: window.CanSend(0), 20.0) is True
    window._handler._left(window._handler._connection(window._open[0].socket))
    window.Send(0, "late")


def test_a_window_that_goes_hangs_up_on_whoever_is_still_connected(window, opened):
    """Whether a browser is there when the last of a window is let go is a matter of time, so
    what is done then is asked for here with one connected."""
    opened(window.GetUrl()).ready()
    assert window.WaitForTimed(lambda spent: window.CanSend(0), 20.0) is True
    handler, served = window._handler, []
    assert handler.GetNumWS() == 1
    rwebwindow._withdrawn(handler, lambda: SimpleNamespace(UnregisterWS=served.append))
    assert served == [handler]
    assert handler.GetNumWS() == 0
    assert handler.IsDisabled()
