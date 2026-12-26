"""The raw-file readers: local bytes, HTTP ranges and XRootD files by offset or line.

ROOT's ``ROOT::Internal::RRawFile`` sits under RNTuple and the data sources:
``ReadAt`` takes an explicit offset, ``Readln`` reads through a string cell and
``ReadV`` fills a list of ``RIOVec`` entries. The same interface is answered
here over a local file, :class:`xrdroot.remote.WebFile` and :mod:`xrdclient`,
with the CLI's own transport spellings selecting the reader.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from xrdclient.testing import FakeServer

import websupport
from pyrootsupport import expect
from xrdroot.cppstd.cells import Cell
from xrdroot.errors import RException
from xrdroot.pyroot.ntuple import buffers, rawfile

#: A short text file with Unix line endings, read over each transport.
DATA = b"one\ntwo\nthree\n"


def _line() -> Cell:
    """The string cell a translated macro hands to ``Readln(std::string &)``."""
    return Cell("")


def _iovec(buffer: Any, offset: int, size: int) -> Any:
    """One ``RIOVec`` pointing into ``buffer``."""
    entry = rawfile.RRawFile.RIOVec()
    entry.fBuffer = buffer
    entry.fOffset = offset
    entry.fSize = size
    return entry


# -- URL splitting, options and transport selection ------------------------------


def test_a_url_is_split_into_its_transport_and_location() -> None:
    """An explicit scheme is lower-cased; a plain path has the ``file`` transport."""
    expect(
        (rawfile.RRawFile.GetTransport("HTTPS://example.org/f.root"), "https"),
        (rawfile.RRawFile.GetLocation("HTTPS://example.org/f.root"), "example.org/f.root"),
        (rawfile.RRawFile.GetTransport("/tmp/a.root"), "file"),
        (rawfile.RRawFile.GetLocation("/tmp/a.root"), "/tmp/a.root"),
    )


def test_the_raw_file_options_and_limits_start_at_roots_defaults() -> None:
    """``ROptions``, ``RIOVec`` and ``RIOVecLimits`` begin at ROOT's unset values."""
    options = rawfile.RRawFile.ROptions()
    entry = rawfile.RRawFile.RIOVec()
    limits = rawfile.RRawFile.RIOVecLimits()
    expect(
        (options.fBlockSize, rawfile.RRawFile.ROptions.kUseDefaultBlockSize),
        (options.fLineBreak, rawfile.RRawFile.ELineBreaks.kAuto),
        (entry.fBuffer, None),
        (entry.fOffset, 0),
        (entry.fSize, 0),
        (entry.fOutBytes, 0),
        (limits.HasReqsLimit(), False),
        (limits.HasSizeLimit(), False),
    )
    limits.fMaxReqs = 2
    limits.fMaxSingleSize = 3
    expect((limits.HasReqsLimit(), True), (limits.HasSizeLimit(), True))
    total_only = rawfile.RRawFile.RIOVecLimits()
    total_only.fMaxTotalSize = 4
    expect((total_only.HasSizeLimit(), True))
    defaults = rawfile.RRawFile("/tmp/not-opened.root").GetReadVLimits()
    expect(
        (defaults.fMaxReqs, rawfile._NO_LIMIT),
        (defaults.fMaxSingleSize, rawfile._NO_LIMIT),
        (defaults.fMaxTotalSize, rawfile._NO_LIMIT),
        (defaults.HasReqsLimit(), False),
        (defaults.HasSizeLimit(), False),
    )


@pytest.mark.parametrize(
    ("url", "kind"),
    [
        ("/tmp/a.root", rawfile.RRawFileUnix),
        ("http://example.org/a.root", rawfile.RRawFileCurl),
        ("HTTPS://example.org/a.root", rawfile.RRawFileCurl),
        ("root://example.org//a.root", rawfile.RRawFileNetXNG),
        ("roots://example.org//a.root", rawfile.RRawFileNetXNG),
    ],
)
def test_create_picks_the_reader_that_matches_the_transport(url: str, kind: type) -> None:
    """``RRawFile::Create`` maps each URL scheme onto ROOT's concrete reader."""
    reader = rawfile.RRawFile.Create(url)
    expect((isinstance(reader, kind), True), (reader.GetUrl(), url))


def test_create_refuses_a_transport_it_has_no_reader_for() -> None:
    """An unknown scheme is refused with ROOT's own sentence, before opening anything."""
    with pytest.raises(RException, match="Unsupported transport protocol: ftp"):
        rawfile.RRawFile.Create("ftp://example.org/a.root")


def test_create_keeps_the_options_it_was_given() -> None:
    """An explicit ``ROptions`` object is the reader's own, not copied."""
    options = rawfile.RRawFile.ROptions()
    options.fBlockSize = 7
    reader = rawfile.RRawFile.Create("/tmp/not-opened.root", options)
    expect((reader._options is options, True), (reader.IsOpen(), False))


# -- local files ---------------------------------------------------------------


def test_a_local_raw_file_reads_lines_bytes_and_sizes(tmp_path: Path) -> None:
    """A plain path is read lazily, then by line, offset and cursor."""
    path = tmp_path / "local.dat"
    path.write_bytes(DATA)
    reader = rawfile.RRawFile.Create(str(path))
    line = _line()
    sentinel = bytearray(2)
    expect(
        (reader.GetUrl(), str(path)),
        (reader.IsOpen(), False),
        (reader.IsBuffering(), True),
        (reader.get() is reader, True),
        (reader.GetFilePos(), 0),
        (reader.Readln(line), True),
        (line.value, "one"),
        (reader.IsOpen(), True),
        (reader._options.fBlockSize, rawfile._LOCAL_BLOCK_SIZE),
        (reader.GetSize(), len(DATA)),
        (reader.GetFileSize(), len(DATA)),
        (reader.GetSizeImpl(), len(DATA)),
        (reader.Readln(line), True),
        (line.value, "two"),
        (reader.Readln(line), True),
        (line.value, "three"),
        (reader.Readln(line), False),
        (line.value, ""),
        (reader.ReadAt(sentinel, 0, 0), 0),
        (reader.ReadAt(None, 2, 0), 0),
    )
    reader.Seek(0)
    first = bytearray(5)
    expect(
        (reader.GetFilePos(), 0),
        (reader.Read(first, 5), 5),
        (bytes(first), b"one\nt"),
        (reader.GetFilePos(), 5),
    )
    tail = bytearray(4)
    expect(
        (reader.ReadAt(tail, 4, 4), 4),
        (bytes(tail), b"two\n"),
        (reader.ReadAt(bytearray(4), 4, len(DATA) - 2), 2),
        (reader.ReadAt(bytearray(2), 2, 100), 0),
    )
    handle = reader._handle
    reader.Close()
    expect((handle.closed, True), (reader._handle, None))
    reader.Close()
    expect((reader.Close(), None))
    expect((reader.__del__(), None))


def test_a_buffered_read_spans_blocks_and_stops_at_the_end(tmp_path: Path) -> None:
    """A small explicit block exercises a cache hit, a second block, a short block and EOF."""
    path = tmp_path / "ten.dat"
    path.write_bytes(b"0123456789")
    options = rawfile.RRawFile.ROptions()
    options.fBlockSize = 4
    reader = rawfile.RRawFile(str(path), options)
    first = bytearray(4)
    second = bytearray(4)
    short = bytearray(4)
    direct = bytearray(6)
    expect(
        (reader.GetSize(), 10),
        (options.fBlockSize, 4),
        (reader.ReadAt(first, 4, 0), 4),
        (bytes(first), b"0123"),
        (reader.ReadAt(second, 4, 2), 4),
        (bytes(second), b"2345"),
        (reader.ReadAt(short, 4, 8), 2),
        (bytes(short[:2]), b"89"),
        (reader.ReadAt(bytearray(2), 2, 20), 0),
        (reader.ReadAt(direct, 6, 0), 6),
        (bytes(direct), b"012345"),
    )
    reader.Close()


def test_switching_buffering_clears_the_block_and_tells_the_handle(tmp_path: Path) -> None:
    """``SetBuffering`` works before and after opening, and a switched-off read is direct."""
    path = tmp_path / "buf.dat"
    path.write_bytes(b"0123456789")
    reader = rawfile.RRawFile(str(path))
    reader.SetBuffering(False)
    expect((reader.IsBuffering(), False))
    reader.SetBuffering(True)
    expect((reader.IsBuffering(), True))
    reader.GetSize()
    warmed = bytearray(3)
    expect((reader.ReadAt(warmed, 3, 0), 3), (bytes(warmed), b"012"))
    reader.SetBuffering(False)
    expect((reader.IsBuffering(), False), (reader._block_data, b""))
    direct = bytearray(3)
    expect((reader.ReadAt(direct, 3, 0), 3), (bytes(direct), b"012"))
    reader.SetBuffering(True)
    expect((reader.IsBuffering(), True))
    reader.Close()


def test_a_local_raw_file_that_cannot_be_opened_reports_it(tmp_path: Path) -> None:
    """A missing local path becomes ROOT's ``open failed for file`` ``RException`` on first use."""
    missing = tmp_path / "missing.dat"
    reader = rawfile.RRawFile(str(missing))
    expect((reader.IsOpen(), False))
    with pytest.raises(RException, match=r'open failed for file ".*missing.dat"'):
        reader.GetSize()
    expect((reader.IsOpen(), False))


def test_the_base_clone_is_a_unix_reader(tmp_path: Path) -> None:
    """``Clone`` starts a second local reader on the same URL and options."""
    path = tmp_path / "clone.dat"
    path.write_bytes(b"0123456789")
    options = rawfile.RRawFile.ROptions()
    options.fBlockSize = 4
    reader = rawfile.RRawFile(str(path), options)
    clone = reader.Clone()
    expect(
        (type(clone), rawfile.RRawFileUnix),
        (clone.GetUrl(), str(path)),
        (clone.GetSize(), 10),
        (clone._options is options, True),
    )
    clone.Close()
    reader.Close()


def test_the_old_writers_gathered_readv_fills_one_buffer(tmp_path: Path) -> None:
    """``ReadV(buffer, nbytes, offsets)`` gathers each requested offset into one buffer."""
    path = tmp_path / "gather.dat"
    path.write_bytes(b"0123456789")
    reader = rawfile.RRawFile(str(path))
    buffer = bytearray(4)
    expect(
        (reader.ReadV(buffer, 2, [0, 2]), 4),
        (bytes(buffer), b"0123"),
        (reader.ReadV(bytearray(4), 2, []), 0),
    )
    reader.Close()


def test_readv_fills_each_iovec_entry_and_a_zero_request_does_nothing(tmp_path: Path) -> None:
    """The ``RIOVec`` form writes each range where its entry points and counts its bytes."""
    path = tmp_path / "vec.dat"
    path.write_bytes(b"0123456789")
    reader = rawfile.RRawFile(str(path))
    first_buffer = bytearray(2)
    second_buffer = bytearray(3)
    entries = [
        _iovec(first_buffer, 0, 2),
        _iovec(second_buffer, 4, 3),
    ]
    expect(
        (reader.ReadV(entries, 0), None),
        (entries[0].fOutBytes, 0),
        (reader.ReadV(entries, 2), None),
        (entries[0].fOutBytes, 2),
        (bytes(first_buffer), b"01"),
        (entries[1].fOutBytes, 3),
        (bytes(second_buffer), b"456"),
    )
    reader.Close()


@pytest.mark.parametrize(
    ("ending", "data", "lines"),
    [
        ("unix", b"one\ntwo\n", ["one", "two"]),
        ("windows", b"one\r\ntwo\r\n", ["one", "two"]),
        ("empty", b"", []),
    ],
)
def test_readln_detects_the_line_ending_from_the_first_line(
    tmp_path: Path, ending: str, data: bytes, lines: list[str]
) -> None:
    """Auto-detection picks Unix from the first ``\\n``, Windows from a trailing ``\\r`` or EOF."""
    path = tmp_path / f"{ending}.dat"
    path.write_bytes(data)
    reader = rawfile.RRawFile(str(path))
    line = _line()
    for wanted in lines:
        expect((reader.Readln(line), True), (line.value, wanted))
    expect((reader.Readln(line), False), (line.value, ""))
    expected_mode = (
        rawfile.RRawFile.ELineBreaks.kWindows
        if ending == "windows"
        else rawfile.RRawFile.ELineBreaks.kUnix
    )
    expect((reader._options.fLineBreak, expected_mode))
    reader.Close()


@pytest.mark.parametrize(
    ("mode", "ending"),
    [
        (rawfile.RRawFile.ELineBreaks.kUnix, b"\n"),
        (rawfile.RRawFile.ELineBreaks.kWindows, b"\r\n"),
        (rawfile.RRawFile.ELineBreaks.kSystem, os.linesep.encode()),
    ],
)
def test_an_explicit_line_break_mode_reads_lines(
    tmp_path: Path, mode: rawfile.RRawFile.ELineBreaks, ending: bytes
) -> None:
    """Each explicit ``ELineBreaks`` mode scans for its own token."""
    path = tmp_path / f"{mode.name}.dat"
    path.write_bytes(b"one" + ending + b"two" + ending)
    options = rawfile.RRawFile.ROptions()
    options.fLineBreak = mode
    reader = rawfile.RRawFile(str(path), options)
    line = _line()
    expect(
        (reader.Readln(line), True),
        (line.value, "one"),
        (reader.Readln(line), True),
        (line.value, "two"),
        (reader.Readln(line), False),
    )
    reader.Close()


def test_readln_reads_a_line_longer_than_its_buffer_and_one_without_a_newline(
    tmp_path: Path,
) -> None:
    """A line over 128 bytes takes several reads; a last line without a break still counts."""
    long_path = tmp_path / "long.dat"
    long_path.write_bytes(b"x" * 130 + b"\nlast")
    reader = rawfile.RRawFile(str(long_path))
    line = _line()
    expect(
        (reader.Readln(line), True),
        (line.value, "x" * 130),
        (reader.Readln(line), True),
        (line.value, "last"),
        (reader.Readln(line), False),
        (line.value, ""),
    )
    reader.Close()
    tail_path = tmp_path / "tail.dat"
    tail_path.write_bytes(b"tail")
    tail = rawfile.RRawFile(str(tail_path))
    expect(
        (tail.Readln(line), True),
        (line.value, "tail"),
        (tail.Readln(line), False),
        (line.value, ""),
    )
    tail.Close()


def test_a_reader_let_go_closes_its_handle(tmp_path: Path) -> None:
    """``__del__`` closes an opened reader and ignores one that was never opened."""
    path = tmp_path / "drop.dat"
    path.write_bytes(b"abc")
    reader = rawfile.RRawFile(str(path))
    reader.GetSize()
    handle = reader._handle
    del reader
    expect((handle.closed, True))
    unopened = rawfile.RRawFile(str(path))
    del unopened


# -- HTTP(S) and Davix -----------------------------------------------------------


def test_an_http_raw_file_reads_lines_ranges_and_vectors(tmp_path: Path) -> None:
    """The HTTP reader opens a real ``WebFile`` and remembers its connection's range limit."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path) as served:
        url = served.url("d.txt")
        reader = rawfile.RRawFile.Create(url)
        assert isinstance(reader, rawfile.RRawFileCurl)
        connection = reader.GetConnection()
        expect(
            (connection.GetMaxNRangesPerRequest(), 0),
            (reader.GetSize(), len(DATA)),
            (reader._options.fBlockSize, rawfile._REMOTE_BLOCK_SIZE),
        )
        line = _line()
        expect((reader.Readln(line), True), (line.value, "one"))
        buffer = bytearray(4)
        expect(
            (reader.ReadAt(buffer, 4, 4), 4),
            (bytes(buffer), b"two\n"),
            (reader.ReadAt(bytearray(2), 2, len(DATA)), 0),
        )
        first = bytearray(3)
        second = bytearray(5)
        entries = [_iovec(first, 0, 3), _iovec(second, 8, 5)]
        expect(
            (reader.ReadV(entries, 2), None),
            (entries[0].fOutBytes, 3),
            (bytes(first), b"one"),
            (entries[1].fOutBytes, 5),
            (bytes(second), b"three"),
            (connection.GetMaxNRangesPerRequest(), 2),
        )
        expect(
            (reader.ReadV(entries, 0), None),
            (reader.ReadV(entries, 1), None),
            (connection.GetMaxNRangesPerRequest(), 2),
        )
        clone = reader.Clone()
        expect(
            (isinstance(clone, rawfile.RRawFileCurl), True),
            (clone.GetSize(), len(DATA)),
        )
        clone.Close()
        reader.Close()


def test_a_curl_connection_remembers_its_range_limit() -> None:
    """``RCurlConnection`` reports zero while unknown and stores the learned limit."""
    connection = rawfile.RCurlConnection("http://example.org/", None)
    expect((connection.GetMaxNRangesPerRequest(), 0))
    connection.SetMaxNRangesPerRequest(7)
    expect((connection.GetMaxNRangesPerRequest(), 7))


def test_a_curl_connection_reports_and_changes_its_s3_credentials() -> None:
    """The credentials type starts none, becomes S3, and goes back to none when cleared."""
    connection = rawfile.RCurlConnection("http://example.org/")
    credentials = rawfile.RS3Credentials("a", "b", "eu-west-1")
    expect(
        (connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone),
        (connection.GetCurlVersion() > 0x078100, True),
        (credentials.fAccessKey, "a"),
        (credentials.fSecretKey, "b"),
        (credentials.fRegion, "eu-west-1"),
        (connection.SendHeadReq(), False),
    )
    connection.SetCredentials(credentials)
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kS3))
    connection.ClearCredentials()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone))


def test_s3_credentials_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    """ROOT's three S3 variables fill a connection, with its warning on a half set pair."""
    for name in ("S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_REGION"):
        monkeypatch.delenv(name, raising=False)
    connection = rawfile.RCurlConnection("http://example.org/")
    connection.SetCredentialsFromEnvironment()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone))

    monkeypatch.setenv("S3_ACCESS_KEY", "x")
    connection.SetCredentialsFromEnvironment()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone))
    warning = "found S3_ACCESS_KEY environment variable but S3_SECRET_KEY unset"
    assert warning in capfd.readouterr().err

    monkeypatch.setenv("S3_SECRET_KEY", "")
    connection.SetCredentialsFromEnvironment()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone))
    warning = "found S3_ACCESS_KEY environment variable but S3_SECRET_KEY unset"
    assert warning in capfd.readouterr().err

    monkeypatch.setenv("S3_SECRET_KEY", "y")
    connection.SetCredentialsFromEnvironment()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kS3))

    monkeypatch.setenv("S3_ACCESS_KEY", "")
    connection.SetCredentialsFromEnvironment()
    expect((connection.GetCredentialsType(), rawfile.EHTTPCredentialsType.kNone))


def test_a_head_request_carries_the_credentials_only_while_they_are_set(
    tmp_path: Path,
) -> None:
    """Signed HEAD requests get an AWS SigV4 header; clearing credentials removes it."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path) as served:
        connection = rawfile.RCurlConnection(served.url("d.txt"))
        expect((connection.SendHeadReq(), True))
        assert served.authorizations[-1] == ""
        connection.SetCredentials(rawfile.RS3Credentials("a", "b", "eu-west-1"))
        expect((connection.SendHeadReq(), True))
        authorization = served.authorizations[-1]
        assert authorization.startswith("AWS4-HMAC-SHA256 Credential=a/")
        assert "/eu-west-1/s3/aws4_request" in authorization
        connection.ClearCredentials()
        expect((connection.SendHeadReq(), True))
        assert served.authorizations[-1] == ""


def test_a_head_request_to_a_broken_server_answers_false(tmp_path: Path) -> None:
    """An HTTP answer that is not success is a false ``SendHeadReq``, not an exception."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.BROKEN) as served:
        connection = rawfile.RCurlConnection(served.url("d.txt"))
        expect((connection.SendHeadReq(), False))


def test_an_http_raw_file_signs_requests_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A raw HTTP reader with S3 credentials signs every request its ``WebFile`` makes."""
    (tmp_path / "d.txt").write_bytes(DATA)
    monkeypatch.setenv("S3_ACCESS_KEY", "key")
    monkeypatch.setenv("S3_SECRET_KEY", "secret")
    monkeypatch.delenv("S3_REGION", raising=False)
    with websupport.serving(tmp_path) as served:
        reader = rawfile.RRawFileCurl(served.url("d.txt"))
        into = bytearray(3)
        expect((reader.ReadAt(into, 3, 0), 3), (bytes(into), b"one"))
        assert served.authorizations
        assert all(
            value.startswith("AWS4-HMAC-SHA256 Credential=key/") and "/default/s3/" in value
            for value in served.authorizations
        )
        reader.Close()


def test_an_http_reader_reports_a_server_that_will_not_open(tmp_path: Path) -> None:
    """An HTTP error while opening becomes ROOT's ``cannot determine file size`` ``RException``."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.BROKEN) as served:
        reader = rawfile.RRawFileCurl(served.url("d.txt"))
        with pytest.raises(RException, match="cannot determine file size "):
            reader.GetSize()


def test_an_http_reader_reports_a_read_that_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An HTTP error while reading becomes ROOT's ``cannot read`` ``RException``."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path) as served:
        reader = rawfile.RRawFileCurl(served.url("d.txt"))
        reader.GetSize()

        def broken(offset: int, nbytes: int) -> bytes:
            raise OSError("offline")

        monkeypatch.setattr(reader._handle, "read_at", broken)
        with pytest.raises(RException, match=r"cannot read .*offline"):
            reader.ReadAt(bytearray(2), 2, 0)
        reader.Close()


def test_a_davix_reader_reports_a_server_that_will_not_open(tmp_path: Path) -> None:
    """A broken server while a Davix reader opens becomes ROOT's ``cannot open`` ``RException``."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path, mode=websupport.BROKEN) as served:
        reader = rawfile.RRawFileDavix(served.url("d.txt"))
        with pytest.raises(RException, match="cannot open "):
            reader.GetSize()


def test_a_davix_reader_is_the_same_web_reader_under_davixs_name(tmp_path: Path) -> None:
    """``RRawFileDavix`` reads HTTP ranges and clones itself as a Davix reader."""
    (tmp_path / "d.txt").write_bytes(DATA)
    with websupport.serving(tmp_path) as served:
        reader = rawfile.RRawFileDavix(served.url("d.txt"))
        expect((reader.GetSize(), len(DATA)))
        buffer = bytearray(3)
        expect((reader.ReadAt(buffer, 3, 0), 3), (bytes(buffer), b"one"))
        clone = reader.Clone()
        expect(
            (isinstance(clone, rawfile.RRawFileDavix), True),
            (clone.GetSize(), len(DATA)),
        )
        clone.Close()
        reader.Close()


# -- XRootD ----------------------------------------------------------------------


def test_an_xrootd_raw_file_reads_lines_ranges_and_vectors() -> None:
    """A ``root://`` URL opens through ``xrdclient`` and reports its vector-read limits."""
    with FakeServer(files={"/d.txt": DATA}) as server:
        url = str(server.url.with_path("/d.txt"))
        reader = rawfile.RRawFile.Create(url)
        assert isinstance(reader, rawfile.RRawFileNetXNG)
        limits = reader.GetReadVLimits()
        expect(
            (reader.GetSize(), len(DATA)),
            (reader._options.fBlockSize, rawfile._REMOTE_BLOCK_SIZE),
            (limits.fMaxReqs, rawfile._NETXNG_MAX_REQS),
            (limits.fMaxSingleSize, rawfile._NETXNG_MAX_SINGLE_SIZE),
            (limits.fMaxTotalSize, rawfile._NO_LIMIT),
            (limits.HasReqsLimit(), True),
            (limits.HasSizeLimit(), True),
        )
        line = _line()
        expect((reader.Readln(line), True), (line.value, "one"))
        buffer = bytearray(4)
        expect(
            (reader.ReadAt(buffer, 4, 4), 4),
            (bytes(buffer), b"two\n"),
            (reader.ReadAt(bytearray(2), 2, len(DATA)), 0),
        )
        first = bytearray(3)
        second = bytearray(5)
        entries = [_iovec(first, 0, 3), _iovec(second, 8, 5)]
        expect(
            (reader.ReadV(entries, 2), None),
            (entries[0].fOutBytes, 3),
            (bytes(first), b"one"),
            (entries[1].fOutBytes, 5),
            (bytes(second), b"three"),
        )
        clone = reader.Clone()
        expect(
            (isinstance(clone, rawfile.RRawFileNetXNG), True),
            (clone.GetSize(), len(DATA)),
        )
        clone.Close()
        reader.Close()


def test_an_xrootd_reader_reports_a_file_the_server_does_not_have() -> None:
    """A missing XRootD path becomes ROOT's ``cannot open`` ``RException``."""
    with FakeServer(files={}) as server:
        reader = rawfile.RRawFileNetXNG(str(server.url.with_path("/missing.txt")))
        with pytest.raises(RException, match="cannot open root://"):
            reader.GetSize()


def test_an_xrootd_reader_reports_a_read_that_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """An XRootD read error becomes ROOT's ``cannot read`` ``RException``."""
    with FakeServer(files={"/d.txt": DATA}) as server:
        reader = rawfile.RRawFileNetXNG(str(server.url.with_path("/d.txt")))
        reader.GetSize()

        def broken(nbytes: int, offset: int) -> bytes:
            raise OSError("link down")

        monkeypatch.setattr(reader._handle, "pread", broken)
        with pytest.raises(RException, match=r"cannot read .*link down"):
            reader.ReadAt(bytearray(2), 2, 0)
        reader.Close()


# -- the C buffer helpers shared with the RNTuple writer -------------------------


def test_bytes_of_a_c_buffer_are_read_from_each_kind_of_holder() -> None:
    """Cells, bytes-like objects, arrays, ctypes buffers and lists all give up their bytes."""
    expect(
        (buffers._buffer_bytes(Cell(ord("A"), "char"), 1), b"A"),
        (buffers._buffer_bytes(Cell(ord("A"), "char"), 3), b"\x00\x00\x00"),
        (buffers._buffer_bytes(b"abcdef", 3), b"abc"),
        (buffers._buffer_bytes(bytearray(b"abcdef"), 2), b"ab"),
        (buffers._buffer_bytes(memoryview(b"abcdef"), 2), b"ab"),
        (buffers._buffer_bytes(np.frombuffer(b"hello", dtype=np.uint8), 3), b"hel"),
        (buffers._buffer_bytes(ctypes.create_string_buffer(b"wxyz"), 2), b"wx"),
        (buffers._buffer_bytes([255, -1, 65, 999], 2), b"\xff\xff"),
    )


def test_putting_bytes_into_a_c_buffer_fills_each_kind_of_holder() -> None:
    """A cell, a bytearray, a memoryview and a NumPy view each receive the bytes in place."""
    cell = Cell(0, "char")
    bytearray_target = bytearray(4)
    memoryview_backing = bytearray(4)
    unsigned = np.zeros(4, dtype=np.uint8)
    signed = np.zeros(4, dtype=np.int8)
    buffers._buffer_filled(cell, b"Z")
    expect((cell.value, ord("Z")))
    buffers._buffer_filled(cell, b"")
    expect((cell.value, ord("Z")))
    buffers._buffer_filled(bytearray_target, b"ab")
    buffers._buffer_filled(memoryview(memoryview_backing), b"xy")
    buffers._buffer_filled(unsigned, b"ab")
    buffers._buffer_filled(signed, b"ab")
    expect(
        (bytes(bytearray_target), b"ab\x00\x00"),
        (bytes(memoryview_backing), b"xy\x00\x00"),
        (unsigned.tolist(), [97, 98, 0, 0]),
        (signed.tolist(), [97, 98, 0, 0]),
    )
