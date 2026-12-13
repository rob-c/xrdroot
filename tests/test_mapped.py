"""``xrdroot.mapped``: named records shared between processes through a file they map."""

from __future__ import annotations

import mmap
import os
import subprocess
import sys
from pathlib import Path

import pytest

from xrdroot.errors import FormatError, UnsupportedFeatureError
from xrdroot.mapped import HEADER, LENGTHS, MAGIC, MappedFile, Record


@pytest.fixture
def shared(tmp_path):
    with_records = MappedFile.create(str(tmp_path / "a.map"), 1000, "a titlé")
    yield with_records
    with_records.close()


def test_what_one_process_writes_another_reads_in_the_order_it_was_added(shared):
    with shared.changing() as records:
        records["b"] = Record("TH1F", b"\0bytes")
        records["a"] = Record()
    read = (
        "import sys; from xrdroot.mapped import MappedFile;"
        "f = MappedFile(sys.argv[1]); print(f.title, f.size, list(f.records().items()))"
    )
    found = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", read, shared.path],
        capture_output=True, encoding="utf-8", timeout=60, check=True,
    )  # fmt: skip
    assert found.stdout == f"a titlé 1000 {list(shared.records().items())}\n"
    assert list(shared.records()) == ["b", "a"]


def test_a_reader_sees_each_change_as_it_is_made_and_can_make_none(shared):
    reader = MappedFile(shared.path)
    assert reader.records() == {}
    with shared.changing() as records:
        records["n"] = Record("int", b"1")
    assert reader.records() == {"n": Record("int", b"1")}
    with shared.changing() as records:
        del records["n"]
    assert reader.records() == {}
    with pytest.raises(ValueError, match="mapped to be read"), reader.changing():
        pass
    reader.close()


def test_a_file_is_whole_pages_and_says_where_it_is_and_how_much_is_taken(shared):
    assert (shared.size, shared.length) == (1000, mmap.PAGESIZE)
    assert shared.address > 0 and shared.used == HEADER.size + len("a titlé".encode())
    before = shared.used
    with shared.changing() as records:
        records["n"] = Record("int", b"1234")
    assert shared.used == before + LENGTHS.size + len("n" + "int" + "1234")
    assert not shared.closed
    shared.close()
    shared.close()
    assert shared.closed


def test_records_that_do_not_fit_and_a_block_that_raises_change_nothing(shared):
    with shared.changing() as records:
        records["n"] = Record("int", b"1")
    with pytest.raises(OverflowError, match="its objects take"), shared.changing() as records:
        records["big"] = Record("char", bytes(shared.length))
    with pytest.raises(KeyError), shared.changing() as records:
        records.clear()
        raise KeyError("n")
    assert list(shared.records()) == ["n"]


def test_a_file_made_again_is_a_new_one_and_the_old_is_still_there_for_who_has_it(shared):
    with shared.changing() as records:
        records["n"] = Record("int", b"1")
    again = MappedFile.create(shared.path, 10)
    assert (list(shared.records()), list(again.records())) == (["n"], [])
    assert os.listdir(Path(shared.path).parent) == ["a.map"]  # and nothing half made is left
    again.close()


@pytest.mark.parametrize("held", [b"", b"short", b"mmalloc" + bytes(100)])
def test_a_file_of_another_layout_is_refused_and_let_go(tmp_path, held):
    (tmp_path / "other.map").write_bytes(held)
    with pytest.raises(FormatError, match="not a mapped file of the layout made here"):
        MappedFile(str(tmp_path / "other.map"))


@pytest.mark.parametrize(
    ("end", "body", "why"),
    [
        (10**6, b"", "outside the file"),
        (1, b"", "outside the file"),
        (HEADER.size + 4, b"\0\0\0\1", "cut short"),
        (HEADER.size + LENGTHS.size, LENGTHS.pack(0, 0, 9), "longer than the file"),
    ],
)
def test_a_damaged_file_is_refused_rather_than_read_past_its_end(tmp_path, end, body, why):
    path = tmp_path / "bad.map"
    path.write_bytes((HEADER.pack(MAGIC, 100, end, 0) + body).ljust(200, b"\0"))
    with_damage = MappedFile(str(path))
    with pytest.raises(FormatError, match=why):
        with_damage.records()
    with_damage.close()


def test_a_system_with_no_locks_is_refused_in_words(shared, monkeypatch):
    monkeypatch.setitem(sys.modules, "fcntl", None)
    with pytest.raises(UnsupportedFeatureError, match="use a file, or a socket"):
        shared.records()
