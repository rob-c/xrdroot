"""``xrdroot.remote.WebFile``: a file at an ``http`` URL, read a range at a time.

Every server here is the one in :mod:`websupport`: a free port of ``127.0.0.1``,
stopped when the test ends, told how to answer ranges so that each of the
reader's paths - parts, single ranges, the whole file, a part count it did not
ask for - is reached by a real request rather than by a stub. A test reads its
file while its server is still up: nothing here waits on a socket that has gone.
"""

from __future__ import annotations

import socket
import urllib.request

import pytest

import websupport
from xrdroot import remote
from xrdroot.errors import UnsupportedFeatureError

#: What the tests read: 64 bytes, sixteen characters four times over.
DATA = b"0123456789abcdef" * 4

#: The four bytes at the end of it, which only a seek from the end finds.
LAST = b"cdef"


@pytest.fixture(autouse=True)
def _no_proxy_environment(monkeypatch):
    """No proxy from the environment or the system: these tests talk to 127.0.0.1 alone."""
    for name in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(urllib.request, "getproxies", dict)


@pytest.fixture
def served(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path) as server:
        yield server


def test_a_range_of_the_file_is_read_where_it_is_asked_for(served):
    web = remote.WebFile(served.url("data.bin"))
    assert (web.size, web.read_at(0, 4), web.read_at(10, 6)) == (64, b"0123", b"abcdef")
    assert web.read_at(60, 4) == LAST


def test_the_file_object_seeks_reads_and_tells_as_a_local_file_does(served):
    web = remote.WebFile(served.url("data.bin"))
    web.seek(0, 2)
    assert (web.tell(), web.seek(-4, 2)) == (64, 60)
    assert web.read(4) == LAST
    assert web.seek(0) == 0
    assert (web.seek(4, 1), web.read(2)) == (4, b"45")
    assert web.seek(0) == 0
    assert web.read() == DATA
    assert web.tell() == 64
    assert web.read(0) == b""


def test_a_server_with_no_head_is_asked_for_the_first_byte_instead(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, head=False) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert (web.size, web.read_at(0, 2)) == (64, b"01")
    assert served.asked == ["bytes=0-0", "bytes=0-1"]


def test_a_server_that_names_no_length_leaves_the_file_s_end_out_of_reach(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, head=False, total=False) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert web.size == -1
        assert web.read_at(0, 2) == b"01"
    with pytest.raises(OSError, match="did not say how large it is"):
        web.seek(0, 2)


def test_a_head_that_names_no_length_leaves_the_size_to_the_first_range(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, length=False) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert (web.size, web.read_at(0, 2), web.size) == (-1, b"01", 64)


def test_a_server_that_ignores_ranges_is_read_whole_into_memory(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.WHOLE) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert (web.size, web.read_at(0, 4), web.read_at(62, 2)) == (64, b"0123", b"ef")
        assert web.read_many([(0, 2), (4, 2)]) == b"0145"
    assert served.asked == ["bytes=0-0"]


def test_a_whole_file_too_large_to_keep_is_refused_rather_than_guessed_at(tmp_path, monkeypatch):
    (tmp_path / "data.bin").write_bytes(DATA)
    monkeypatch.setattr(remote, "FULL_CACHE_LIMIT", 8)
    with websupport.serving(tmp_path, mode=websupport.WHOLE) as served:
        with pytest.raises(UnsupportedFeatureError, match="does not answer range requests"):
            remote.WebFile(served.url("data.bin"))


def test_a_server_that_answers_neither_a_range_nor_the_file_is_refused(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.ODD) as served:
        with pytest.raises(OSError, match="answered HTTP 201"):
            remote.WebFile(served.url("data.bin"))


def test_a_server_that_answers_with_an_error_says_which(tmp_path):
    with websupport.serving(tmp_path, mode=websupport.BROKEN) as served:
        with pytest.raises(OSError, match="answered HTTP 500"):
            remote.WebFile(served.url("data.bin"))


def test_a_file_that_is_not_there_is_a_filenotfounderror(tmp_path):
    with websupport.serving(tmp_path) as served:
        with pytest.raises(FileNotFoundError, match="does not exist"):
            remote.WebFile(served.url("missing.root"))
    with websupport.serving(tmp_path, head=False) as served:
        with pytest.raises(FileNotFoundError, match="does not exist"):
            remote.WebFile(served.url("missing.root"))


def test_a_server_nothing_is_listening_on_says_so():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    with pytest.raises(OSError, match="cannot be reached"):
        remote.WebFile(f"http://127.0.0.1:{port}/data.bin")


def test_several_ranges_are_asked_for_in_one_request_and_answered_in_parts(served):
    web = remote.WebFile(served.url("data.bin"))
    assert web.read_many([(0, 4), (16, 4), (32, 2)]) == b"0123" + b"0123" + b"01"
    assert served.asked[-1] == "bytes=0-3,16-19,32-33"
    assert web.read_many([(0, 4)]) == b"0123"


def test_parts_answered_in_another_order_are_put_where_their_own_headers_say(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.REVERSED) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert web.read_many([(0, 4), (16, 4), (32, 2)]) == b"0123" + b"0123" + b"01"
        assert web.read_many([(56, 2), (0, 2)]) == b"89" + b"01"
        assert served.asked == [
            "bytes=0-3,16-19,32-33",
            "bytes=56-57,0-1",
        ]  # one request each: the parts were put by their Content-Range, not by arrival


def test_a_part_that_does_not_say_which_bytes_it_holds_is_refused():
    body = b"--x\r\nContent-Type: text/plain\r\n\r\n01\r\n--x--\r\n"
    with pytest.raises(OSError, match="does not say which bytes it holds"):
        remote._parts(body, b"x")


def test_the_bytes_of_spans_a_part_answer_does_not_cover_are_read_one_at_a_time():
    assert remote._gathered([(0, b"abcd")], [(0, 4), (8, 4)]) is None
    assert remote._gathered([(0, b"ab")], [(0, 4)]) is None  # a part shorter than its span
    assert remote._gathered([(8, b"efgh"), (0, b"abcd")], [(0, 4), (8, 4)]) == b"abcdefgh"
    assert remote._gathered([(8, b"efghij")], [(8, 4)]) == b"efgh"


def test_a_server_that_answers_only_the_first_range_is_read_one_at_a_time(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.SINGLE) as served:
        web = remote.WebFile(served.url("data.bin"))
        got = web.read_many([(0, 4), (16, 4)])
        assert got == b"01230123"
        assert served.asked == ["bytes=0-3,16-19", "bytes=0-3", "bytes=16-19"]


def test_a_multipart_answer_with_fewer_parts_than_ranges_asks_again(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.PARTS_ONE) as served:
        web = remote.WebFile(served.url("data.bin"))
        assert web.read_many([(0, 4), (16, 4)]) == b"01230123"
        assert served.asked[-1] == "bytes=16-19"


def test_a_part_without_its_headers_is_refused_not_guessed_at():
    body = b"--x\r\n0123\r\n--x--\r\n"
    with pytest.raises(OSError, match="without its headers"):
        remote._parts(body, b"x")


def test_a_part_that_does_not_end_in_a_line_break_keeps_every_byte():
    body = b"--x\r\nContent-Range: bytes 0-1/4\r\n\r\n01--x--\r\n"
    assert remote._parts(body, b"x") == [(0, b"01")]


def test_a_multipart_body_that_ends_without_its_closing_boundary_keeps_what_it_has():
    body = b"--x\r\nContent-Range: bytes 0-1/4\r\n\r\n01\r\n"
    assert remote._parts(body, b"x") == [(0, b"01")]


def test_a_server_that_answers_a_later_range_with_the_whole_file_is_kept(served):
    web = remote.WebFile(served.url("data.bin"))
    served.mode = websupport.WHOLE
    assert (web.read_at(32, 2), web.read_at(0, 2)) == (b"01", b"01")


def test_a_status_that_is_neither_a_range_nor_the_file_is_refused_when_reading(served):
    web = remote.WebFile(served.url("data.bin"))
    served.mode = websupport.ODD
    with pytest.raises(OSError, match="answered HTTP 201"):
        web.read_at(0, 4)


def test_a_proxy_is_where_the_requests_are_sent_when_one_is_named(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    with websupport.serving(tmp_path) as served:
        assert remote.WebFile(served.url("data.bin"), proxy="").read_at(0, 2) == b"01"
        assert remote.WebFile(served.url("data.bin")).read_at(0, 2) == b"01"
        with pytest.raises(OSError, match="cannot be reached"):
            remote.WebFile(served.url("data.bin"), proxy=f"http://127.0.0.1:{port}/")


def test_a_file_that_is_closed_says_so(served):
    web = remote.WebFile(served.url("data.bin"))
    assert web.closed is False
    web.close()
    assert web.closed is True


# -- the whole-file fetch, which the tutorials' files and TFile::Cp are read with ---------------


def test_a_url_is_fetched_whole_in_one_request_without_a_range(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path) as served:
        assert remote.fetch(served.url("data.bin")) == DATA
    assert served.asked == [""]


def test_a_path_is_fetched_from_the_disk_where_it_is(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    assert remote.fetch(str(tmp_path / "data.bin")) == DATA


def test_a_range_cut_short_is_continued_from_where_it_stopped(served):
    web = remote.WebFile(served.url("data.bin"))
    served.cut = [20, 5]
    assert web.read_at(8, 40) == DATA[8:48]
    assert served.asked == ["bytes=8-47", "bytes=28-47", "bytes=33-47"]
    assert web.read_at(60, 10) == LAST  # the file's end is no cut
    assert len(served.asked) == 4


def test_a_server_that_sends_no_more_of_a_range_leaves_the_read_short(served):
    web = remote.WebFile(served.url("data.bin"))
    served.cut = [20, 0]
    assert web.read_at(8, 40) == DATA[8:28]
    served.cut = [0]
    assert web.read_at(0, 4) == b""


def test_a_whole_file_cut_short_is_refused_rather_than_kept(tmp_path):
    (tmp_path / "data.bin").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.WHOLE) as served:
        served.cut = [10]
        with pytest.raises(OSError, match="ended 54 bytes short"):
            remote.WebFile(served.url("data.bin"))
