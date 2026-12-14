"""ROOT 7's web windows while nobody has one open, and a server's answers of the program's own."""

from __future__ import annotations

import socket
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from xrdroot import cint
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.web import THttpCallArg, THttpServer


@pytest.fixture
def port():
    """One of the loopback's that nothing is bound to."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_a_web_window_keeps_what_it_is_told_and_is_not_shown(monkeypatch):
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
    assert (window.GetClientVersion(), window.GetUserArgs()) == ("1.2", "{}")
    assert window.GetConnLimit() == 1  # until ROOT is told that one browser is not the most
    monkeypatch.setattr(ROOT.RWebWindowsManager, "_single", False)
    assert window.GetConnLimit() == 3
    assert not (window.IsShown() or window.HasConnection() or window.CanSend(1))
    assert window.NumConnections() == 0


def test_what_is_sent_to_nobody_is_sent_nowhere():
    window = ROOT.RWebWindow()
    window.SetPanelName("localapp.view.Panel")
    assert window.Send(1, "text") is None
    assert window.SendBinary(1, b"\0", 1) is None
    assert (window.Sync(), window.CloseConnections(), window.StartThread()) == (None, None, None)


def test_a_browser_without_a_screen_is_refused_and_so_is_waiting_for_one():
    window = ROOT.RWebWindow.Create()
    with pytest.raises(UnsupportedFeatureError, match="xrdroot runs no browser"):
        window.Show("headless")
    with pytest.raises(UnsupportedFeatureError, match="there would never be one"):
        window.WaitFor(lambda waited: 0)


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


def test_a_fit_panel_holds_what_it_is_given_and_shows_nothing():
    """As ``fitpanel6.cxx`` uses it, which in batch mode prints nothing and opens nothing."""
    panel = ROOT.Experimental.RFitPanel("FitPanel")
    histogram = ROOT.TH1F("fitted", "", 10, -4, 4)
    panel.AssignHistogram(histogram)
    assert (panel._objects, panel._chosen) == ([histogram], "panel::fitted")
    panel.AssignHistogram("hpx")
    panel.AssignCanvas("c1")
    assert (panel._objects, panel._chosen, panel._canvas) == ([histogram], "gdir::hpx", "c1")
    panel.ClearOnClose(panel)
    assert panel.Show() is None and panel.Hide() is None and panel._kept is panel
    with pytest.raises(UnsupportedFeatureError, match="TH1::Fit"):
        panel.GetWindow()
    with pytest.raises(UnsupportedFeatureError, match="runs no browser"):
        panel.Show("headless")


@pytest.mark.parametrize(("name", "said"), [
    ("RBrowser", "cannot run in web batch mode"),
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
    arg.AddNoCacheHeader()
    assert "no-store" in str(arg.GetHeader("Cache-Control"))
    with pytest.raises(UnsupportedFeatureError, match="a thread of its own"):
        arg.SetPostponed()
    with pytest.raises(UnsupportedFeatureError, match="hands out none"):
        arg.SetFile("/etc/hosts")


def test_the_rest_of_a_request_is_read_from_its_argument_too():
    arg = THttpCallArg()
    assert (arg.GetUserName(), arg.GetTopName(), arg.GetWSId()) == (None, "", 0)
    arg.SetPathName("folder")
    arg.SetFileName("file.txt")
    arg.SetTopName("top")
    arg.SetUserName("who")
    arg.SetWSId(7)
    assert (arg.GetPathName(), arg.GetFileName()) == ("folder", "file.txt")
    assert (arg.GetUserName(), arg.GetTopName(), arg.GetWSId()) == ("who", "top", 7)
    assert (arg.GetWSKind(), arg.GetWSPlatform()) == ("websocket", "http")
    arg.SetRequestHeader("Host: localhost:80\r\nAccept: */*\r\nnot a field\r\n")
    assert arg.NumRequestHeader() == 2
    assert [str(arg.GetRequestHeaderName(at)) for at in range(3)] == ["Host", "Accept", ""]
    assert (arg.GetRequestHeader("Host"), arg.GetRequestHeader("Other")) == ("localhost:80", "")


def test_what_came_with_a_request_is_text_or_bytes_and_so_many_of_them():
    arg = THttpCallArg()
    assert (arg.GetPostData(), arg.GetPostDataLength()) == ("", 0)
    arg.SetPostData("grün")
    assert (arg.GetPostData(), arg.GetPostDataLength()) == ("grün", 5)
    arg.SetPostData(bytearray(b"\0\1\2"), 2)
    assert (arg.GetPostData(), arg.GetPostDataLength()) == (b"\0\1", 2)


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


def test_what_a_window_is_to_be_shown_in_is_what_root_makes_of_it(capsys):
    """Every way of naming a browser, its size and its address, against what ROOT printed."""
    data = Path(__file__).parent / "data"
    cint.run(str(data / "webargs.C"))
    printed = capsys.readouterr().out.splitlines()
    assert printed == (data / "webargs-6.40.txt").read_text().splitlines()


def test_a_window_shown_with_arguments_is_shown_to_nobody():
    window = ROOT.ROOT.RWebWindow.Create()
    args = ROOT.ROOT.RWebDisplayArgs("chrome").SetUrlOpt("Single=View").SetWidgetKind("Eve")
    assert (args.GetWidgetKind(), args.GetHttpServer(), str(args)) == ("Eve", None, "chrome")
    assert window.Show(args) == 0
    args.SetHeadless()
    with pytest.raises(UnsupportedFeatureError, match="xrdroot runs no browser"):
        window.Show(args)
