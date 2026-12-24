"""The mirror of remote files: a copy kept locally, read instead of the network.

Every remote file here is served by the suite's own :class:`~xrdclient.testing.FakeServer`,
so a test that reads its file after its server has stopped is reading the mirror's copy
of it - the one thing that makes that possible - and nothing waits on a socket that has
gone.
"""

from __future__ import annotations

import pathlib

import pytest
from xrdclient.testing import FakeServer

from xrdroot import file as rootfile
from xrdroot.file import open_root
from xrdroot.transport import MIRROR_ENV, mirrored

DATA = pathlib.Path(__file__).parent / "data"


@pytest.fixture
def mirror(tmp_path, monkeypatch):
    """The mirror on, kept in the run's own directory."""
    monkeypatch.setenv(MIRROR_ENV, str(tmp_path / "mirror"))
    return tmp_path / "mirror"


def test_a_remote_file_is_copied_to_the_mirror_and_read_from_there(mirror, config):
    """The first opening of a remote file pays for it once: the copy the mirror
    keeps is what every opening after that reads."""
    data = (DATA / "small-flat-tree.root").read_bytes()
    with FakeServer(files={"/data/flat.root": data}) as server:
        url = server.url.with_path("/data/flat.root")
        with open_root(url, config=config) as root:
            assert root["tree"].num_entries == 100
        kept = mirror / str(url.host) / "data/flat.root"
        assert kept.is_file() and kept.read_bytes() == data
        with open_root(url, config=config) as again:  # and again, from the copy
            assert again["tree"].num_entries == 100


def test_a_mirrored_file_is_read_with_its_server_gone(mirror, config):
    """A file the mirror already has is opened without the network at all: the
    server that served it the first time can be stopped, and the file still reads."""
    data = (DATA / "small-flat-tree.root").read_bytes()
    with FakeServer(files={"/data/flat.root": data}) as server:
        url = server.url.with_path("/data/flat.root")
        with open_root(url, config=config) as root:
            assert root["tree"].num_entries == 100
    with open_root(url, config=config) as again:
        assert again["tree"]["Int32"].array(90, 95).tolist() == [90, 91, 92, 93, 94]


def test_a_file_bigger_than_a_mirror_copy_may_be_is_read_remotely(mirror, config, monkeypatch):
    """A file too big to be worth a copy is read as the file it is, and nothing of
    it is kept."""
    monkeypatch.setattr(rootfile, "MIRROR_LIMIT", 4)
    data = (DATA / "small-flat-tree.root").read_bytes()
    with FakeServer(files={"/data/flat.root": data}) as server:
        with open_root(server.url.with_path("/data/flat.root"), config=config) as root:
            assert root["tree"].num_entries == 100  # read to the end, over the network
    assert not mirror.exists()


def test_a_copy_that_cannot_be_made_still_reads_the_file(mirror, config, monkeypatch):
    """A mirror that cannot be written to is a inconvenience, not a failure: the
    file is read remotely, as it would have been with no mirror at all."""

    unwritable = mirror / "kept"
    unwritable.mkdir(parents=True)
    unwritable.chmod(0o500)
    monkeypatch.setenv(MIRROR_ENV, str(unwritable))
    data = (DATA / "small-flat-tree.root").read_bytes()
    try:
        with FakeServer(files={"/data/flat.root": data}) as server:
            with open_root(server.url.with_path("/data/flat.root"), config=config) as root:
                assert root["tree"].num_entries == 100
        assert list(unwritable.iterdir()) == []  # nothing half-made was left behind
    finally:
        unwritable.chmod(0o700)


def test_without_a_mirror_a_file_reads_as_it_always_did(config, monkeypatch):
    """No mirror asked for: the file is read over the network, and a file the
    server does not have says so, as it did before mirrors were."""
    monkeypatch.delenv(MIRROR_ENV, raising=False)
    with FakeServer(files={}) as server:
        from xrdclient.errors import XRootDError

        with pytest.raises(XRootDError):
            open_root(server.url.with_path("/data/flat.root"), config=config)


def test_a_local_target_is_never_mirrored(mirror, tmp_path):
    """A file on this machine is its own copy: neither a plain path nor a
    ``file://`` URL is anything to mirror."""
    (tmp_path / "f.root").write_bytes(b"root here")
    assert mirrored(str(tmp_path / "f.root")) is None
    assert mirrored(f"file://{tmp_path}/f.root") is None


def test_nothing_is_mirrored_until_a_directory_is_named(monkeypatch):
    """Without the environment saying where a mirror is kept, a remote target is
    not mirrored - the reader is no slower for a mirror nobody asked for."""
    monkeypatch.delenv(MIRROR_ENV, raising=False)
    assert mirrored("root://eos.example.org//eos/data/f.root") is None


class _Dying:
    """A handle that reads a little of its file and then fails, as a link that dropped
    in the middle of a copy does."""

    def __init__(self, data: bytes) -> None:
        self._data, self._at = data, 0

    def seek(self, where: int, whence: int = 0) -> None:
        self._at = len(self._data) if whence == 2 else where

    def tell(self) -> int:
        return self._at

    def read(self, size: int = -1) -> bytes:
        if self._at > 10:
            raise OSError("the link dropped")
        self._at += 10
        return self._data[self._at - 10:self._at]


def test_a_copy_that_fails_halfway_leaves_nothing_and_reads_the_file(mirror, monkeypatch):
    """A handle that dies in the middle of a copy is handed back as it was, and the
    half-made copy beside it is cleared away."""
    import xrdclient.io

    dying = _Dying((DATA / "small-flat-tree.root").read_bytes())
    monkeypatch.setattr(xrdclient.io, "open_url", lambda *a, **k: dying)
    from xrdroot.file import Reopener

    handle = Reopener("root://eos.example.org//data/flat.root", None)()
    assert handle is dying  # the file is still read, over the network as it was
    assert not any(kept.is_file() for kept in mirror.rglob("*"))
