"""``TWebFile``: the ROOT file a web server serves, read over HTTP and never written.

Every server here is the one in :mod:`websupport` - a free port of ``127.0.0.1``,
stopped when the test ends, told how to answer a range - so each of the file's
paths is reached by a real request. The file read is a real ROOT file, written
once by :func:`written` and compared with the same file opened from disk, which
is what "read back identical" means: the same bins and the same entries.
"""

from __future__ import annotations

import array
import socket
import urllib.request

import pytest

import websupport
import xrdroot.pyroot as ROOT
from xrdroot import remote
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core.files import TCurlFile, TWebFile

#: The values the file's histogram is filled with, and its tree's branch too.
VALUES = [0.5, 1.5, 2.5, 3.5, 1.5]

#: A file of sixteen known bytes, so that a read at a position can be checked byte for byte.
DATA = b"0123456789abcdef"


@pytest.fixture(autouse=True)
def _no_proxy_environment(monkeypatch):
    """No proxy from the environment or the system: these tests talk to 127.0.0.1 alone."""
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(urllib.request, "getproxies", dict)


@pytest.fixture(scope="module")
def written(tmp_path_factory):
    """A ROOT file with a filled histogram and a five-entry tree, and the directory it is in."""
    directory = tmp_path_factory.mktemp("webfile")
    made = ROOT.TFile(str(directory / "remote.root"), "RECREATE")
    histogram = ROOT.TH1D("hpx", "demo", 4, 0, 4)
    tree = ROOT.TTree("tree", "five entries")
    x = array.array("d", [0.0])
    tree.Branch("x", x, "x/D")
    for value in VALUES:
        histogram.Fill(value)
        x[0] = value
        tree.Fill()
    histogram.Write()
    tree.Write()
    made.Close()
    (directory / "data.bin").write_bytes(DATA)
    return directory


@pytest.fixture
def served(written):
    """The written files, served on a free port of the loopback address until the test ends."""
    with websupport.serving(written) as server:
        yield server


@pytest.fixture
def payload(written):
    """The ROOT file's own bytes, which a read at a position must give back exactly."""
    return (written / "remote.root").read_bytes()


def _bins(histogram):
    """What a histogram holds bin by bin, which is what "the same histogram" means here."""
    return [histogram.GetBinContent(at) for at in range(1, 5)]


def _values(tree):
    """The ``x`` branch of each entry of ``tree``."""
    found = []
    for at in range(int(tree.GetEntries())):
        tree.GetEntry(at)
        found.append(tree.x)
    return found


def _local(written):
    """The same file opened from disk: its histogram's bins and its tree's entries."""
    with ROOT.TFile(str(written / "remote.root")) as local:
        return _bins(local.Get("hpx")), _values(local.Get("tree"))


# -- the file, read over HTTP as it is read from disk --------------------------------------


def test_a_web_file_reads_the_histogram_and_the_tree_the_local_file_holds(written, served):
    bins, values = _local(written)
    web = ROOT.TWebFile(served.url("remote.root"))
    assert web.IsOpen() and not web.IsZombie()
    assert web.GetSize() == (written / "remote.root").stat().st_size
    assert _bins(web.Get("hpx")) == bins == [1.0, 2.0, 1.0, 1.0]
    assert _values(web.Get("tree")) == values == VALUES
    web.Close()


def test_a_curl_file_reads_the_histogram_and_tree_and_says_it_is_a_curl_file(written, served):
    bins, values = _local(written)
    curl = ROOT.TCurlFile(served.url("remote.root"))
    assert isinstance(curl, TCurlFile)
    assert curl.ClassName() == "TCurlFile"
    assert curl.IsOpen() and not curl.IsZombie()
    assert curl.GetSize() == (written / "remote.root").stat().st_size
    assert _bins(curl.Get("hpx")) == bins
    assert _values(curl.Get("tree")) == values
    curl.Close()


def test_a_curl_file_refuses_a_name_that_is_not_a_url(tmp_path, capfd):
    curl = ROOT.TCurlFile(str(tmp_path / "local.root"))
    assert curl.IsZombie() and not curl.IsOpen()
    err = capfd.readouterr().err
    assert "TCurlFile::TCurlFile" in err
    assert "is not a URL a curl file reads" in err


def test_a_curl_file_reports_root_diagnostics_when_the_url_is_missing(served, capfd):
    curl = ROOT.TCurlFile(served.url("gone.root"))
    assert curl.IsZombie()
    err = capfd.readouterr().err
    assert "Error in <TCurlFile::TCurlFile>: can not read data" in err
    assert "Error in <TCurlFile::Init>: failed to read the file" in err


def test_a_curl_file_reports_root_diagnostics_when_the_bytes_are_not_a_root_file(served, capfd):
    curl = ROOT.TCurlFile(served.url("data.bin"))
    assert curl.IsZombie()
    assert curl._transport is None
    err = capfd.readouterr().err
    assert "Error in <TCurlFile::TCurlFile>: can not read data" in err
    assert "Error in <TCurlFile::Init>: failed to read the file" in err


def test_a_curl_file_copies_its_url_to_a_local_file(written, served, tmp_path):
    curl = ROOT.TCurlFile(served.url("remote.root"))
    destination = tmp_path / "copy.root"
    assert curl.Cp(str(destination), False) is True
    assert destination.read_bytes() == (written / "remote.root").read_bytes()
    curl.Close()


def test_tfile_open_hands_back_a_web_file_for_an_http_url(written, served):
    bins, values = _local(written)
    opened = ROOT.TFile.Open(served.url("remote.root"))
    assert isinstance(opened, TWebFile)
    assert opened.ClassName() == "TWebFile" and opened.GetName() == served.url("remote.root")
    assert _bins(opened.Get("hpx")) == bins
    assert _values(opened.Get("tree")) == values
    opened.Close()


def test_a_url_given_as_a_turl_is_read_by_its_url(served):
    web = ROOT.TWebFile(ROOT.TUrl(served.url("remote.root")))
    assert web.IsOpen() and web.GetSize() > 0
    web.Close()


def test_a_server_that_ignores_ranges_gives_the_whole_file_instead(written, served):
    served.mode = websupport.WHOLE
    bins, values = _local(written)
    web = ROOT.TWebFile(served.url("remote.root"))
    assert _bins(web.Get("hpx")) == bins
    assert _values(web.Get("tree")) == values
    web.Close()
    assert served.asked == ["bytes=0-0"]  # the whole file, sent where a byte was asked for


def test_a_whole_file_too_large_to_keep_is_refused_in_a_full_sentence(served, monkeypatch, capfd):
    monkeypatch.setattr(remote, "FULL_CACHE_LIMIT", 8)
    served.mode = websupport.WHOLE
    web = ROOT.TWebFile(served.url("remote.root"))
    assert web.IsZombie() and not web.IsOpen()
    said = capfd.readouterr().err
    assert "does not answer range requests" in said and "read the local copy" in said
    assert ROOT.TFile.Open(served.url("remote.root")) is None


# -- writing, which a web file never does --------------------------------------------------


@pytest.mark.parametrize("mode", ["RECREATE", "UPDATE", "CREATE", "NEW"])
def test_a_writing_mode_over_http_is_refused_in_a_full_sentence(served, mode):
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TWebFile(served.url("remote.root"), mode)
    said = str(refused.value)
    assert said.startswith(f"the file at {served.url('remote.root')} is read over HTTP")
    assert mode in said and "can never be written there" in said
    assert said.endswith("copy to the server instead.")
    with pytest.raises(UnsupportedFeatureError):
        ROOT.TFile.Open(served.url("remote.root"), mode)


@pytest.mark.parametrize("mode", ["RECREATE", "UPDATE", "CREATE", "NEW", "recreate"])
def test_the_tfile_constructor_refuses_to_write_a_url_as_root_does(served, mode):
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TFile(served.url("remote.root"), mode)
    said = str(refused.value)
    assert said.startswith(f"the file at {served.url('remote.root')} is read over HTTP")
    assert mode in said and "write a local file to copy to the server instead." in said


def test_the_tfile_constructor_still_reads_a_url_whole(served):
    with ROOT.TFile(served.url("remote.root")) as local:
        assert _bins(local.Get("hpx")) == [1.0, 2.0, 1.0, 1.0]


# -- what will not open is a zombie with ROOT's error --------------------------------------


def test_a_name_that_is_not_a_url_says_so_and_is_a_zombie(tmp_path, capfd):
    web = ROOT.TWebFile(str(tmp_path / "local.root"))
    assert web.IsZombie() and not web.IsOpen()
    assert "is not a URL a web file reads" in capfd.readouterr().err


def test_a_url_whose_file_is_not_there_leaves_a_zombie(served, capfd):
    web = ROOT.TWebFile(served.url("gone.root"))
    assert web.IsZombie()
    assert f"{served.url('gone.root')} does not exist" in capfd.readouterr().err


def test_a_url_whose_bytes_are_not_a_root_file_leaves_a_zombie(served, capfd):
    web = ROOT.TWebFile(served.url("data.bin"))
    assert web.IsZombie()
    assert f"{served.url('data.bin')} cannot be read" in capfd.readouterr().err


# -- the buffer reads ----------------------------------------------------------------------


def test_read_buffer_fills_a_buffer_from_the_read_position_and_moves_it(served, payload):
    web = ROOT.TWebFile(served.url("remote.root"))
    into = bytearray(4)
    web.Seek(0)  # opening the file read its header; the position is where a file's own reads go
    assert web.ReadBuffer(into, 4) is False
    assert bytes(into) == payload[0:4] == b"root"
    assert web.ReadBuffer(into, 4) is False  # on from where the last read ended
    assert bytes(into) == payload[4:8]
    assert web.ReadBuffer(into, 8, 4) is False  # by position, the position moving on
    assert bytes(into) == payload[8:12]
    assert web.ReadBuffer(into, 4) is False  # the position the last ask left
    assert bytes(into) == payload[12:16]
    web.Close()


def test_read_buffer_past_the_end_reports_root_s_error(served, payload, capfd):
    web = ROOT.TWebFile(served.url("remote.root"))
    assert web.ReadBuffer(bytearray(16), len(payload) - 4, 16) is True
    assert f"ended before the 16 bytes at {len(payload) - 4}" in capfd.readouterr().err
    web.Close()


def test_read_buffer_into_a_buffer_too_small_for_the_bytes_reports_root_s_error(served, capfd):
    web = ROOT.TWebFile(served.url("remote.root"))
    assert web.ReadBuffer(bytearray(4), 0, 8) is True
    assert "the buffer cannot hold 8 bytes: it holds 4 bytes" in capfd.readouterr().err
    web.Close()


def test_read_buffer_takes_a_buffer_and_a_length_or_a_position_and_a_length(served):
    web = ROOT.TWebFile(served.url("remote.root"))
    with pytest.raises(TypeError, match="ReadBuffer takes a buffer"):
        web.ReadBuffer(bytearray(4))
    with pytest.raises(TypeError, match="ReadBuffer takes a buffer"):
        web.ReadBuffer(bytearray(4), 0, 4, 8)
    web.Close()


def test_read_buffer_into_a_buffer_that_cannot_hold_the_bytes_reports_root_s_error(
    served, payload, capfd
):
    web = ROOT.TWebFile(served.url("remote.root"))
    web.Seek(0)
    assert web.ReadBuffer(b"    ", 4) is True  # bytes are read-only: they take nothing
    assert "the buffer cannot hold 4 bytes" in capfd.readouterr().err
    words = array.array("i", [0, 0, 0, 0])  # four-byte items, cast to bytes as ROOT writes them
    assert web.ReadBuffer(words, 0, 8) is False
    assert words.tobytes()[:8] == payload[0:8]
    web.Close()


def test_read_buffers_reads_the_ranges_it_is_given_in_one_request(served, payload):
    web = ROOT.TWebFile(served.url("remote.root"))
    into = bytearray(8)
    assert web.ReadBuffers(into, array.array("q", [0, 8]), array.array("i", [4, 4])) is False
    assert bytes(into) == payload[0:4] + payload[8:12]
    assert served.asked[-1] == "bytes=0-3,8-11"
    web.Close()


def test_read_buffers_reads_only_the_ranges_it_is_told_to(served, payload):
    web = ROOT.TWebFile(served.url("remote.root"))
    into = bytearray(8)
    assert web.ReadBuffers(into, [0, 12], [4, 4], 1) is False
    assert bytes(into[:4]) == payload[0:4]
    assert web.ReadBuffers(into, [0, 12], [4, 4]) is False
    assert bytes(into) == payload[0:4] + payload[12:16]
    web.Close()


def test_read_buffers_is_answered_one_range_at_a_time_where_the_server_will_not_part_them(
    served, payload
):
    served.mode = websupport.SINGLE
    web = ROOT.TWebFile(served.url("remote.root"))
    into = bytearray(8)
    assert web.ReadBuffers(into, [0, 8], [4, 4]) is False
    assert bytes(into) == payload[0:4] + payload[8:12]
    assert served.asked[-2:] == ["bytes=0-3", "bytes=8-11"]
    web.Close()


def test_a_read_the_server_answers_oddly_reports_root_s_error(served, capfd):
    web = ROOT.TWebFile(served.url("remote.root"))
    served.mode = websupport.ODD
    assert web.ReadBuffer(bytearray(4), 4) is True
    assert "answered HTTP 201" in capfd.readouterr().err
    assert web.ReadBuffers(bytearray(8), [0, 8], [4, 4]) is True
    assert "answered HTTP 201" in capfd.readouterr().err
    web.Close()


def test_a_web_file_that_will_not_open_reads_nothing(tmp_path, capfd):
    web = ROOT.TWebFile(str(tmp_path / "local.root"))
    assert web.GetSize() == -1
    web.Seek(4)
    assert web.ReadBuffer(bytearray(4), 4) is True
    assert web.ReadBuffers(bytearray(8), [0, 8], [4, 4]) is True
    assert capfd.readouterr().err.count("is not a URL a web file reads") == 1


# -- the proxy -----------------------------------------------------------------------------


def test_set_proxy_is_where_every_web_file_sends_its_requests(served, monkeypatch, capfd):
    monkeypatch.setattr(TWebFile, "_proxy", "")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        dead = f"http://127.0.0.1:{free.getsockname()[1]}/"
    TWebFile.SetProxy(dead)
    assert TWebFile.GetProxy() == dead
    assert ROOT.TWebFile(served.url("remote.root")).IsZombie()
    assert "cannot be reached" in capfd.readouterr().err
    TWebFile.SetProxy("")  # an empty one changes nothing
    assert TWebFile.GetProxy() == dead
    TWebFile.SetProxy("ftp://127.0.0.1/")  # nor does one that is not HTTP
    assert TWebFile.GetProxy() == dead
    assert "protocol must be HTTP in proxy URL ftp://127.0.0.1/" in capfd.readouterr().err


def test_the_noproxy_option_sends_the_requests_straight_to_the_host(served, monkeypatch, capfd):
    monkeypatch.setattr(TWebFile, "_proxy", "http://127.0.0.1:1/")
    straight = ROOT.TWebFile(served.url("remote.root"), "READ,NOPROXY")  # fmt: skip
    assert straight.IsOpen() and straight.GetSize() > 0
    straight.Close()
    assert ROOT.TWebFile(served.url("remote.root")).IsZombie()
    assert "cannot be reached" in capfd.readouterr().err


# -- closing and reopening -----------------------------------------------------------------


def test_closing_a_web_file_twice_is_harmless_and_it_is_only_ever_read(served, capfd):
    web = ROOT.TWebFile(served.url("data.bin"))
    assert web.ReOpen("READ") == 1
    web.Close()
    web.Close()  # nothing is held open to let go of a second time
    assert web.IsOpen() is False and web.GetSize() == -1
    assert web.ReOpen("UPDATE") == 1
    assert "update mode not allowed for a TWebFile" in capfd.readouterr().err
    assert web.ReOpen("RECREATE") == 1
    assert "mode must be either READ or UPDATE, not RECREATE" in capfd.readouterr().err
