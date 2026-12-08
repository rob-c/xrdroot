"""Which program a file says wrote it: ROOT names itself, and a file from here names this library.

ROOT writes ``"ROOT v6.40.04"`` into the header of every RNTuple, so a file written
here writes ``"xrdroot 0.1.0"`` - one constant, read from this release's metadata,
and installed into the RNTuple writer where the host wires that writer's slots.
"""

from __future__ import annotations

import importlib.metadata
import io

import pytest

import xrdroot
from xrdroot import create, open_root
from xrdroot.winfo import WRITER


def test_the_writer_name_is_this_library_and_the_release_it_is_installed_as():
    name, _, release = WRITER.partition(" ")
    assert name == "xrdroot" and release == importlib.metadata.version("xrdroot")


def test_a_source_tree_that_was_never_installed_still_names_its_writer(monkeypatch):
    """A caller handed the sources on ``PYTHONPATH`` has no metadata to read, and a file
    written there still says which program wrote it."""
    from xrdroot import winfo

    def missing(_name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(_name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    assert winfo._release() == "unknown"


def test_the_rntuple_header_says_whichever_name_the_host_installed(tmp_path):
    """The engine names itself alone; the host that stands in for ROOT installs its own."""
    engine = xrdroot.rntuple.writer
    installed = engine.WRITER
    try:
        engine.use_writer("another library 1.2.3")
        target = tmp_path / "named.root"
        with create(str(target), compression=None) as out:
            out.rntuple("nt", {"x": float}).fill(x=1.0)
    finally:
        engine.use_writer(installed)
    stored = target.read_bytes()
    assert b"another library 1.2.3" in stored and WRITER.encode() not in stored
    with open_root(str(target)) as read:
        assert read["nt"].writer == "another library 1.2.3"


@pytest.mark.parametrize("fields", [{"x": float}, {"s": str}])
def test_every_rntuple_in_a_file_names_the_writer_it_was_installed_with(fields):
    buf = io.BytesIO()
    with create(buf) as out:
        out.rntuple("nt", fields).fill(**{name: 1.0 if kind is float else "a"
                                          for name, kind in fields.items()})  # fmt: skip
    buf.seek(0)
    with open_root(buf) as read:
        assert read["nt"].writer == WRITER
