"""ROOT 7's web windows, which nobody opens here, and a server's answers of the program's own."""

from __future__ import annotations

import socket
import urllib.error
import urllib.request

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.web import THttpCallArg, THttpServer


@pytest.fixture
def port():
    """One of the loopback's that nothing is bound to."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_a_web_window_keeps_what_it_is_told_and_is_not_shown():
    """ROOT ignores ``Show()`` in batch mode without a word, and returns no connection."""
    window = ROOT.RWebWindow.Create()
    window.SetDefaultPage("file:page.html")
    window.SetGeometry(300, 500)
    window.SetPosition(10, 20)
    window.SetConnLimit(3)
    window.SetClientVersion("1.2")
    window.SetUserArgs("{}")
    window.SetCallBacks(print, print)
    assert window.Show() == 0
    assert (window.GetWidth(), window.GetHeight(), window.GetX(), window.GetY()) == (
        300, 500, 10, 20)  # fmt: skip
    assert (window.GetConnLimit(), window.GetClientVersion(), window.GetUserArgs()) == (
        3, "1.2", "{}")  # fmt: skip
    assert not (window.IsShown() or window.HasConnection() or window.CanSend(1))
    assert window.NumConnections() == 0


def test_what_is_sent_to_nobody_is_sent_nowhere():
    window = ROOT.RWebWindow()
    window.SetPanelName("localapp.view.Panel")
    ROOT.RWebWindowsManager.SetSingleConnMode(False)
    assert window.Send(1, "text") is None
    assert window.SendBinary(1, b"\0", 1) is None
    assert (window.Sync(), window.CloseConnections(), window.StartThread()) == (None, None, None)


def test_a_browser_without_a_screen_is_refused_and_so_is_waiting_for_one():
    window = ROOT.RWebWindow.Create()
    with pytest.raises(UnsupportedFeatureError, match="xrdroot runs no browser"):
        window.Show("headless")
    with pytest.raises(UnsupportedFeatureError, match="there would never be one"):
        window.WaitForTimed(lambda waited: 0, 5.0)


def test_a_file_dialogue_is_told_its_filters_and_nobody_chooses():
    dialogue = ROOT.RFileDialog(ROOT.RFileDialog.kSaveAs, "Save")
    dialogue.SetNameFilters(["ROOT files (*.root)"])
    dialogue.SetSelectedFilter("ROOT files")
    dialogue.SetCanChangePath(False)
    dialogue.SetCallback(print)
    dialogue.Show()
    dialogue.Hide()
    assert dialogue.GetType() == 1
    assert dialogue.GetNameFilters() == ["ROOT files (*.root)"]
    assert (dialogue.GetSelectedFilter(), dialogue.GetCanChangePath()) == ("ROOT files", False)
    assert (dialogue.IsCompleted(), dialogue.GetFileName()) == (False, "")
    with pytest.raises(UnsupportedFeatureError, match="as an argument"):
        ROOT.RFileDialog.OpenFile("Which?")


@pytest.mark.parametrize(("name", "said"), [
    ("RBrowser", "cannot run in web batch mode"),
    ("RGeomDescription", "JSROOT draws it from"),
    ("RGeomViewer", "TGeoVolume::Draw draws it in a canvas"),
    ("THttpWSHandler", "answers a web socket"),
])  # fmt: skip
def test_what_only_a_browser_does_is_refused_in_a_sentence(name, said):
    """Made, or asked for a static function; a class made from it may be declared."""
    refused = getattr(ROOT, name)
    with pytest.raises(UnsupportedFeatureError, match=said):
        type("Own", (refused,), {})("name")
    with pytest.raises(UnsupportedFeatureError, match=said):
        refused.Create()
    assert not hasattr(refused, "_repr_html_")


def test_a_request_is_read_and_answered_through_its_argument():
    arg = THttpCallArg()
    arg.SetMethod("POST")
    arg.SetPathAndFileName("/folder/sub/file.txt")
    arg.SetQuery("a=1")
    assert (arg.GetMethod(), arg.IsPostMethod(), arg.GetQuery()) == ("POST", True, "a=1")
    assert (arg.GetPathName(), arg.GetFileName()) == ("folder/sub", "file.txt")
    arg.SetJsonContent("{}")
    arg.SetExtraHeader("X-Own", "yes")
    assert (arg.GetContentType(), arg.GetContent(), arg.GetContentLength()) == (
        "application/json", b"{}", 2)  # fmt: skip
    assert (arg.GetHeader("X-Own"), arg.GetHeader("X-Other")) == ("yes", "")
    arg.SetBinary()
    arg.SetContent(b"\x00")
    assert (arg.IsContentType("application/x-binary"), arg.GetContent()) == (True, b"\x00")
    with pytest.raises(UnsupportedFeatureError, match="a thread of its own"):
        arg.SetPostponed()
    with pytest.raises(UnsupportedFeatureError, match="hands out none"):
        arg.SetFile("/etc/hosts")


class _Own(THttpServer):
    """Answers ``chunked.txt`` in three pieces and ``own.txt`` whole, and nothing else."""

    asked = 0

    def MissedRequest(self, arg):
        if arg.GetFileName() == "own.txt":
            arg.SetTextContent(f"{arg.GetPathName()} {arg.GetQuery()}")
        elif arg.GetFileName() == "chunked.txt":
            self.asked += 1
            arg.SetChunked(self.asked < 3)
            arg.SetTextContent(f"line{self.asked}\n")
        else:
            super().MissedRequest(arg)


def test_a_program_answers_what_the_server_does_not(port):
    """As ``httpchunked.C`` does: whole, or a piece at a time until one is the last."""
    with _Own(f"http:127.0.0.1:{port}") as server:
        server.SetTimer(1)
        at = f"http://127.0.0.1:{server.GetPort()}"
        with urllib.request.urlopen(f"{at}/a/own.txt?b=2") as answer:
            assert (answer.read(), answer.headers["Content-Type"]) == (b"a b=2", "text/plain")
        with urllib.request.urlopen(f"{at}/chunked.txt") as answer:
            assert answer.read() == b"line1\nline2\nline3\n"
            assert answer.headers["Content-Length"] is None
        with pytest.raises(urllib.error.HTTPError) as missing:
            urllib.request.urlopen(f"{at}/nothing.txt")
        missing.value.close()
        assert missing.value.code == 404


def test_the_pieces_of_an_answer_end_at_an_empty_one():
    arg = THttpCallArg()
    arg.SetChunked()
    arg.SetContent("one")
    assert list(arg.pieces(lambda asked: None)) == [b"one", b""]
