"""``TFile::SetCacheFileDir`` and ``"CACHEREAD"``: a remote file kept here, and read from here."""

from __future__ import annotations

import os

import pytest

import websupport
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import filecache


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    """Each test starts with ROOT's defaults, and leaves none of its own behind."""
    monkeypatch.setattr(
        filecache, "CACHE", made := {"directory": "", "disconnected": True, "force": False}
    )
    monkeypatch.setattr(ROOT.core.files, "CACHE", made)


@pytest.fixture
def served(tmp_path):
    """A histogram's file below ``files``, behind a server of this test's own."""
    (tmp_path / "served" / "files").mkdir(parents=True)
    _histogram(tmp_path / "served" / "files" / "h.root", 3)
    with websupport.serving(tmp_path / "served") as server:
        yield server


def _histogram(path, entries):
    with ROOT.TFile(str(path), "RECREATE"):
        h = ROOT.TH1F("h", "h", 4, 0, 4)
        h.FillN(entries, [1.5] * entries, [1.0] * entries)
        h.Write()


def test_a_remote_file_is_copied_once_and_read_from_the_copy(served, tmp_path, capfd):
    assert ROOT.TFile.GetCacheFileDir() == ""
    assert ROOT.TFile.SetCacheFileDir(str(tmp_path / "cache"))
    assert ROOT.TFile.GetCacheFileDir() == f"{tmp_path}/cache/"
    url = served.url("files/h.root")
    with ROOT.TFile.Open(url, "cacheread") as f:
        assert f.Get("h").GetEntries() == 3
    copy = tmp_path / "cache" / "files" / "h.root"
    assert copy.read_bytes() == (tmp_path / "served" / "files" / "h.root").read_bytes()
    assert os.readlink(f"{copy}.ROOT.cachefile") == "h.root"
    assert f"using local cache copy of {url} [{copy}]" in capfd.readouterr().err
    _histogram(tmp_path / "served" / "files" / "h.root", 5)
    with ROOT.TFile.Open(url, "CACHEREAD") as f:  # the server is not asked again
        assert f.Get("h").GetEntries() == 3


def test_a_cache_told_to_look_at_the_server_fetches_a_file_that_changed(served, tmp_path, capfd):
    ROOT.TFile.SetCacheFileDir(f"{tmp_path}/cache/", False)
    url, copy = served.url("files/h.root"), tmp_path / "cache" / "files" / "h.root"
    for _ in range(2):  # the second finds its copy as the server has it
        ROOT.TFile.Open(url, "CACHEREAD").Close()
    assert "forcing an update" not in capfd.readouterr().err
    copy.write_bytes(b"not a ROOT file")
    with ROOT.TFile.Open(url, "CACHEREAD") as f:
        assert f.Get("h").GetEntries() == 3
    assert "the header of the cache file differs" in capfd.readouterr().err


def test_every_read_goes_through_a_cache_that_is_forced(served, tmp_path, capfd):
    ROOT.TFile.SetCacheFileDir(str(tmp_path / "cache"), True, True)
    ROOT.TFile.Open(served.url("files/h.root")).Close()
    assert (tmp_path / "cache" / "files" / "h.root").exists()
    capfd.readouterr()
    ROOT.TFile.Open(str(tmp_path / "served" / "files" / "h.root")).Close()
    assert capfd.readouterr().err == ""


def test_without_a_directory_or_a_url_the_file_is_read_where_it_is(served, tmp_path, capfd):
    with ROOT.TFile.Open(served.url("files/h.root"), "CACHEREAD") as f:
        assert f.Get("h").GetEntries() == 3
    assert "you have no valid cache directory set - reading remotely" in capfd.readouterr().err
    ROOT.TFile.SetCacheFileDir(str(tmp_path / "cache"))
    ROOT.TFile.Open(str(tmp_path / "served" / "files" / "h.root"), "CACHEREAD").Close()
    assert "reading local files - CACHEREAD disabled" in capfd.readouterr().err


def test_a_file_that_cannot_be_copied_is_a_null_pointer(served, tmp_path, capfd):
    ROOT.TFile.SetCacheFileDir(str(tmp_path / "cache"))
    assert ROOT.TFile.Open(served.url("files/none.root"), "CACHEREAD") is None
    assert "I cannot make a cache copy of" in capfd.readouterr().err


def test_a_directory_that_cannot_be_made_is_no_cache(tmp_path, capfd):
    (tmp_path / "file").write_text("")
    assert not ROOT.TFile.SetCacheFileDir(str(tmp_path / "file" / "cache"))
    assert ROOT.TFile.GetCacheFileDir() == ""
    assert "no sufficient permissions on cache directory" in capfd.readouterr().err
