"""``TFile::WalkTKeys``: a file's records read out of its own bytes, not out of its key list.

A ROOT file is walked from its first record to its last, which is how a test finds what no
key list names - an RNTuple's unlisted ``RBlob``s - and the room a deleted record left,
which a walk reports as a gap. ``TFile::Map`` prints this walk, so the nodes have to agree
with ROOT's field by field.
"""

from __future__ import annotations

import os
import pathlib
import struct

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.errors import UnsupportedFeatureError


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _an_ntuple_with_attributes(path: str = "walked.root") -> None:
    """A file of one RNTuple, one field, and an attribute set whose anchor no list names."""
    model = ROOT.RNTupleModel.Create()
    x = model.MakeField["double"]("x")
    file = ROOT.TFile(path, "RECREATE")
    writer = ROOT.RNTupleWriter.Append(model, "ntpl", file)
    runs = ROOT.RNTupleModel.Create()
    run = runs.MakeField["std::int32_t"]("run")
    attributes = writer.CreateAttributeSet(runs, "Runs")
    pending = attributes.BeginRange()
    for number in range(3):
        x[0] = float(number)
        writer.Fill()
    run[0] = 7
    attributes.CommitRange(pending)
    writer._destruct()
    file.Close()


def _walked(path: str = "walked.root") -> list:
    file = ROOT.TFile.Open(path)
    return list(file.WalkTKeys())


def _patched(path: str, at: int, data: bytes) -> None:
    """``data`` written over the file at ``at``.

    A walk is syntax, not semantics: changing a record's own length is what makes a gap or
    an unreadable place out of a record, and the bytes of a written file are the only way
    to have either without a writer that deletes records.
    """
    with open(path, "r+b") as handle:
        handle.seek(at)
        handle.write(data)


def _first_key_at(path: str, classname: str) -> int:
    """Where the first record of ``classname`` starts, as the walk finds it."""
    return int(next(node for node in _walked(path) if node.fClassName == classname).fAddr)


def test_a_walk_reads_every_record_of_a_file_key_list_or_not() -> None:
    _an_ntuple_with_attributes()
    nodes = _walked()
    listed = {key.GetName() for key in ROOT.TFile.Open("walked.root").GetListOfKeys()}
    assert listed == {"ntpl"}
    classes = [node.fClassName for node in nodes]
    assert classes[0] == "TFile"
    assert "RBlob" in classes
    assert "ROOT::RNTuple" in classes
    names = {node.fKeyName for node in nodes if node.fClassName == "ROOT::RNTuple"}
    assert names == {"ntpl", "Runs"}


def test_a_walks_gaps_streamer_info_and_key_list_are_named_as_root_names_them() -> None:
    _an_ntuple_with_attributes()
    classes = [node.fClassName for node in _walked()]
    for named in ("StreamerInfo", "KeysList", "FreeSegments"):
        assert named in classes


def test_every_record_of_a_walk_steps_on_by_its_own_length() -> None:
    _an_ntuple_with_attributes()
    nodes = _walked()
    for node in nodes:
        assert node.fType == ROOT.Detail.TKeyMapNode.kKey
        assert node.fKeyLen < node.fLen
        assert node.fSeekKey == node.fAddr


def test_a_walk_names_a_type_of_its_own_as_root_does() -> None:
    assert ROOT.Detail.TKeyMapNode.EType.kGap == 2 - 1
    assert ROOT.Detail.TKeyMapNode.kKey == 2
    _an_ntuple_with_attributes()
    assert {node.fType for node in _walked()} == {ROOT.Detail.TKeyMapNode.kKey}


def test_the_negative_length_a_deleted_record_leaves_is_walked_as_a_gap() -> None:
    _an_ntuple_with_attributes()
    at = _first_key_at("walked.root", "RBlob")
    length = int(next(node for node in _walked() if node.fAddr == at).fLen)
    _patched("walked.root", at, struct.pack(">i", -length))
    gap = next(node for node in _walked() if node.fAddr == at)
    assert gap.fType == ROOT.Detail.TKeyMapNode.kGap
    assert gap.fLen == length
    assert (gap.fClassName, gap.fKeyName) == ("", "")


def test_a_record_of_no_length_ends_the_walk_as_an_error() -> None:
    _an_ntuple_with_attributes()
    at = _first_key_at("walked.root", "RBlob")
    _patched("walked.root", at, struct.pack(">i", 0))
    tail = [node for node in _walked() if node.fAddr == at]
    assert len(tail) == 1
    assert tail[0].fType == ROOT.Detail.TKeyMapNode.kError
    assert tail[0].fLen == 0


def test_a_key_name_past_254_bytes_is_walked_back_whole() -> None:
    name = "A" * 300
    out = ROOT.TFile("long.root", "RECREATE")
    out.WriteObject("hello", name)
    out.Close()
    nodes = ROOT.TFile.Open("long.root").WalkTKeys()
    node = next(node for node in nodes if node.fKeyName == name)
    assert (node.fClassName, node.fKeyName) == ("string", name)


def test_what_a_walk_answers_is_iterated_and_named_like_a_cpp_range() -> None:
    _an_ntuple_with_attributes()
    found = ROOT.TFile.Open("walked.root").WalkTKeys()
    assert len(found) == len(list(found))
    assert [node.fAddr for node in found.begin()] == [node.fAddr for node in found]
    it = found.begin()
    assert it.fAddr == found[0].fAddr and it.__deref__().fAddr == found[0].fAddr
    it += 1
    assert it.fAddr == found[1].fAddr and it != found.begin() and it != 0
    assert found[0].fAddr == next(iter(found)).fAddr
    assert list(found.end()) == []
    assert repr(found).startswith("<ROOT::Detail::TKeyMapIterable of ")


def test_seek_and_read_buffer_read_the_bytes_a_walk_read() -> None:
    _an_ntuple_with_attributes()
    file = ROOT.TFile.Open("walked.root")
    assert file.Seek(0) == 0
    front = bytearray(4)
    assert file.ReadBuffer(front, 4) is False
    assert bytes(front) == b"root"
    def _at_the_end() -> bytearray:
        assert file.Seek(0, 2) == file.GetSize()
        return bytearray(4)
    over = _at_the_end()
    assert file.ReadBuffer(over, 4) is True
    version = bytearray(4)
    assert file.ReadBuffer(version, 4, 4) is False
    assert int.from_bytes(version, "big") > 60000


def test_a_buffer_too_small_for_the_read_is_an_error_and_not_a_throw() -> None:
    _an_ntuple_with_attributes()
    file = ROOT.TFile.Open("walked.root")
    too_small = bytearray(2)
    assert file.ReadBuffer(too_small, 4) is True


def test_a_seek_to_a_place_that_is_not_an_origin_is_refused() -> None:
    _an_ntuple_with_attributes()
    with pytest.raises(ValueError, match="Seek takes 0 for the beginning of the file"):
        ROOT.TFile.Open("walked.root").Seek(0, 3)


def test_a_file_open_on_nothing_has_no_bytes_to_walk() -> None:
    zombie = ROOT.TFile("no-such-file.root")
    assert zombie.IsZombie()
    with pytest.raises(UnsupportedFeatureError, match="needs the file's bytes"):
        zombie.WalkTKeys()


def test_read_buffer_takes_a_buffer_and_a_length_and_nothing_else() -> None:
    _an_ntuple_with_attributes()
    file = ROOT.TFile.Open("walked.root")
    with pytest.raises(TypeError, match="ReadBuffer takes a buffer and a length"):
        file.ReadBuffer(bytearray(4), 1, 2, 3)


def test_a_file_that_is_not_a_root_file_has_no_records_to_walk() -> None:
    with open("not-a-root-file.bin", "wb") as handle:
        handle.write(b"this is not a ROOT file, however much it looks like one\n" * 2)
    zombie = ROOT.TFile("not-a-root-file.bin", "CREATE")
    assert zombie.IsZombie()
    assert list(zombie.WalkTKeys()) == []
    short = ROOT.TFile("short.bin", "CREATE")
    with open("short.bin", "wb") as handle:
        handle.write(b"root")
    assert list(short.WalkTKeys()) == []
    reading = ROOT.TFile("short.bin")
    over = bytearray(4)
    assert reading.ReadBuffer(over, 4) is False
    assert bytes(over) == b"root"


def test_a_title_stated_with_roots_five_byte_length_is_read_whole() -> None:
    """ROOT states a title of 255 bytes or more as ``0xFF`` and a big-endian four-byte length."""
    title = "a-title-long-enough-for-the-five-byte-form-" * 8
    assert len(title) > 254
    histogram = ROOT.TH1F("long", title, 4, 0.0, 1.0)
    file = ROOT.TFile("long-title.root", "RECREATE")
    histogram.Write()
    file.Close()
    raw = pathlib.Path("long-title.root").read_bytes()
    assert b"\xff" + len(title).to_bytes(4, "big") + title.encode() in raw
    walked = [node for node in _walked("long-title.root") if node.fKeyName == "long"]
    assert len(walked) == 1
    assert walked[0].fKeyTitle == title


def test_a_record_cut_short_by_the_end_of_the_file_is_read_as_far_as_it_goes() -> None:
    _an_ntuple_with_attributes()
    size = os.path.getsize("walked.root")
    with open("walked.root", "r+b") as handle:
        handle.truncate(size - 30)
    last = _walked()[-1]
    assert last.fClassName == "FreeSegments"
    assert last.fKeyTitle == ""


def _a_key(address: int, nbytes: int, classname: str, name: str = "", title: str = "",
           version: int = 4) -> bytes:  # fmt: skip
    """A record of ``nbytes`` bytes in all, whose key header states ``classname`` and ``name``.

    Some of what a walk meets no writer here makes: a file of ROOT's own holds keys in the
    wide layout (a version above 1000, which a file past two gigabytes needs), and the
    records of a file laid out by hand are the only way to have one to walk.
    """
    wide = version > 1000
    stated = struct.pack(">ihiihh", nbytes, version, 0, 0, 0, 1)
    stated += struct.pack(">qq" if wide else ">ii", address, 100)
    stated += bytes([len(classname)]) + classname.encode()
    stated += bytes([len(name)]) + name.encode() + bytes([len(title)]) + title.encode()
    return stated.ljust(nbytes, b"\x00")


def test_a_walk_reads_the_wide_keys_a_file_past_two_gigabytes_holds() -> None:
    begin, end = 100, 400
    front = b"root" + struct.pack(">iiiiiii", 63600, begin, end, 240, 40, 1, 37)
    front += bytes([4]) + struct.pack(">ii", 101, 180)
    front = front.ljust(begin, b"\x00")
    keyslist = _a_key(begin, 80, "TFile", "walked.root")
    info = struct.pack(">hiiiiiii", 5, 0, 0, 0, 37, begin, 0, begin)
    keyslist = keyslist[:37] + info + keyslist[37 + len(info) :]
    laid_out = front + keyslist
    laid_out += _a_key(180, 60, "RBlob", "wide", version=1004)
    laid_out += _a_key(240, 40, "RBlob", "narrow")
    laid_out += struct.pack(">i", -40) + b"\x00" * 36
    laid_out += struct.pack(">i", 0) + b"\x00" * 36
    with open("wide.root", "wb") as handle:
        handle.write(laid_out)
    nodes = list(ROOT.TFile("wide.root").WalkTKeys())
    named = {node.fAddr: node.fClassName for node in nodes}
    assert named == {100: "KeysList", 180: "StreamerInfo", 240: "FreeSegments",
                     280: "", 320: ""}  # fmt: skip
    assert nodes[1].fKeyVersion == 1004
    assert nodes[1].fKeyName == "wide"
    assert nodes[2].fKeyVersion == 4
    assert nodes[2].fKeyName == "narrow"
    assert nodes[3].fType == ROOT.Detail.TKeyMapNode.kGap
    assert nodes[3].fLen == 40
    assert nodes[4].fType == ROOT.Detail.TKeyMapNode.kError


def test_a_node_and_the_type_of_a_node_print_as_roots_own_do() -> None:
    assert repr(ROOT.Detail.TKeyMapNode.EType) == "<enum ROOT::Detail::TKeyMapNode::EType>"
    node = ROOT.Detail.TKeyMapNode(100, ROOT.Detail.TKeyMapNode.kKey, 80)
    node.fClassName, node.fKeyName = "RBlob", ""
    assert repr(node) == "<ROOT::Detail::TKeyMapNode 2 at 100 of 80 'RBlob' ''>"

