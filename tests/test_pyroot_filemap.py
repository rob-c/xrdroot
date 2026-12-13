"""``TFile::Map``: a file's records as ROOT prints them, from the bytes rather than the keys.

``file-maps-6.40.txt`` is what ROOT 6.40.04 prints of ``foam-unbuilt-6.40.root`` with each of
``Map``'s options: none, ``"forcomp"`` and ``"extended"``.
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core.filemap import _header, _node, print_map

DATA = Path(__file__).parent / "data"


def test_a_file_s_map_is_the_one_root_prints_with_each_option(capsys):
    opened = ROOT.TFile(str(DATA / "foam-unbuilt-6.40.root"))
    for option in ("", "forcomp", "extended"):
        opened.Map(option)
    assert capsys.readouterr().out == (DATA / "file-maps-6.40.txt").read_text()


def _mapped(tmp_path, capsys, change, option="extended"):
    """The map of a small file after ``change`` was made to its bytes."""
    path = tmp_path / "small.root"
    with xrdroot.create(str(path)) as handle:
        handle["b"] = "text"
        handle["c"] = "text"
    raw = bytearray(path.read_bytes())
    at = _places(raw)
    change(raw, at)
    print_map(xrdroot.open_root(io.BytesIO(bytes(raw))), option)
    return at, capsys.readouterr().out.splitlines()


def _places(raw):
    """Where each record begins."""
    at, end = struct.unpack_from(">ii", raw, 8)
    found = []
    while at < end:
        found.append(at)
        at += struct.unpack_from(">i", raw, at)[0]
    return found


def test_a_gap_is_stepped_over_by_the_length_it_is_of(tmp_path, capsys):
    def freed(raw, at):
        raw[at[2] : at[2] + 4] = struct.pack(">i", at[2] - at[3])

    at, lines = _mapped(tmp_path, capsys, freed)
    assert lines[1].endswith(f" name: {'b':<16}  title: ")
    assert lines[2] == f"Address = {at[2]}\tNbytes = {at[2] - at[3]}\t=====G A P==========="
    assert lines[3].split()[1] == f"At:{at[3]}"
    at, compared = _mapped(tmp_path, capsys, freed, "forcomp")
    assert compared[2] == lines[2] and compared[3].startswith(f"At:{at[3]}")


def test_a_long_name_is_read_as_far_as_the_header_goes():
    """ROOT reads 512 bytes of each record: a name may be cut short there, and a title lost."""
    front = struct.pack(">ihiIhh", 2000, 4, 900, 0, 1100, 1) + bytes(8)
    long = b"\xff" + struct.pack(">I", 600) + b"n" * 600
    node = _node((front + b"\x05TH1D;" + long + b"\x05title")[:512], 100)
    assert (node.classname, node.keylen, node.title) == ("TH1D;", 1100, "")
    assert node.name == "n" * (512 - len(front) - 6 - 5)


def test_a_file_past_two_gigabytes_keeps_its_places_in_eight_bytes_each():
    """``TFile`` adds a million to its version, and a key and a directory a thousand to theirs."""
    far = 1 << 33
    front = b"root" + struct.pack(">ii", 1064004, 100)
    front += struct.pack(">qqiiiBiqi", far + 9, far + 1, 10, 1, 40, 8, 101, far + 2, 20)
    directory = struct.pack(">hIIiiqqq", 1005, 0, 0, 30, 40, 100, 0, far + 3)
    raw = front.ljust(140, b"\0") + directory.ljust(60, b"\0")

    class Held:
        def read(self, at, count):
            return raw[at : at + count]

    assert _header(Held()) == (
        far + 9, 100, {far + 1: "FreeSegments", far + 2: "StreamerInfo", far + 3: "KeysList"}
    )  # fmt: skip
    key = struct.pack(">ihiIhhqq", 80, 1004, 10, 0, 60, 1, far, 100) + b"\x04TH1D\x01h\x00"
    assert _node(key, far).classname == "TH1D" and _node(key, far).name == "h"


def test_a_record_of_no_length_ends_the_map_with_an_error(tmp_path, capsys):
    def broken(raw, at):
        raw[at[1] : at[1] + 4] = bytes(4)

    at, lines = _mapped(tmp_path, capsys, broken)
    assert lines[1] == f"Address = {at[1]}\tNbytes = 0\t=====E R R O R======="
    assert len(lines) == 3 and lines[2].startswith("19950000/000000  At:")


def test_a_file_still_being_written_has_no_map_yet(tmp_path):
    opened = ROOT.TFile(str(tmp_path / "open.root"), "RECREATE")
    with pytest.raises(UnsupportedFeatureError, match="close this one"):
        opened.Map()


def test_a_file_shows_the_layouts_it_describes_its_classes_by(capsys):
    ROOT.TFile(str(DATA / "foam-unbuilt-6.40.root")).ShowStreamerInfo()
    said = capsys.readouterr().out
    assert said.startswith("OBJ: TList\tTList\tDoubly linked list : 0\n")
    assert "StreamerInfo for class: TFoam, version=2, checksum=0x231190da\n" in said
    rules = said.partition("\n OBJ: TList\tlistOfRules\tDoubly linked list : 0\n")[2]
    assert rules.startswith('  OBJ: TObjString\ttype=read sourceClass="TFoam" targetClass="TFoam"')
    assert "\tCollectable string class : 0 at: 0x" in rules  # what its class is, for a title
    assert said.count("offset=  0") == said.count("offset=") > 20  # nothing is laid out yet
