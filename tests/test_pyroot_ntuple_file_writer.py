"""The bytes of an RNTuple in a file: ``RNTupleFileWriter``, and the reader that finds it.

ROOT keeps an RNTuple in a ROOT file or in a bare file that is an RNTuple and nothing else,
and its own ``tree/ntuple/test/ntuple_minifile.cxx`` writes 'h', 'b' and 'f' through the
class that does it and reads them back with the reader - which is what these tests do, in
Python, so that every refusal and every path of the container is walked here too.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.cppstd.cells import Cell
from xrdroot.pyroot.ntuple import writing


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _written(name: str, path: str, container: str, options=None):
    """A writer at ``path`` with the header, a blob and the footer written, then committed."""
    writer = writing.RNTupleFileWriter.Recreate(
        name, path, getattr(writing.RNTupleFileWriter.EContainerFormat, container), options
    )
    header, blob, footer = Cell(ord("h"), "char"), Cell(ord("b"), "char"), Cell(ord("f"), "char")
    offsets = (
        writer.WriteNTupleHeader(header, 1, 1),
        writer.WriteBlob(blob, 1, 1),
        writer.WriteNTupleFooter(footer, 1, 1),
    )
    writer.Commit()
    return writer, offsets


def _anchor(path: str, name: str = "MyNTuple"):
    """The anchor of the RNTuple called ``name`` in the file at ``path``, as ROOT finds it."""
    return writing.RMiniFileReader(writing.RRawFile.Create(path).get()).GetNTuple(name).Inspect()


def _byte_at(reader, offset: int) -> int:
    """One byte of the file, read the way a translated macro reads it: into a cell."""
    cell = Cell(0, "char")
    reader.ReadBuffer(cell, 1, offset)
    return int(cell.value)


def test_a_bare_file_keeps_one_ntuple_and_the_three_blocks_written_into_it() -> None:
    """A bare file is an RNTuple and nothing else: its header, its blobs and its footer are
    the file, and the anchor at the front says where the first and the last of them are."""
    writer, (header, blob, footer) = _written("MyNTuple", "bare.ntuple", "kBare")
    expect((writer.GetNTupleName(), "MyNTuple"), (writer.get() is writer, True))
    reader = writing.RMiniFileReader(writing.RRawFile.Create("bare.ntuple").get())
    anchor = reader.GetNTuple("MyNTuple").Unwrap()
    expect(
        (anchor.GetSeekHeader(), header),
        (anchor.GetSeekFooter(), footer),
        (anchor.GetVersionEpoch(), 1),
        (anchor.GetVersionMajor(), 0),
        (anchor.GetVersionMinor(), 2),
        (anchor.GetVersionPatch(), 0),
        (anchor.GetMaxKeySize(), writing.DEFAULT_MAX_KEY_SIZE),
        (_byte_at(reader, header), ord("h")),
        (_byte_at(reader, blob), ord("b")),
        (_byte_at(reader, footer), ord("f")),
    )


def test_a_bare_file_holding_another_ntuple_refuses_the_name_it_was_asked_for() -> None:
    """A bare file holds one RNTuple, and asks for another one it says which it found."""
    _written("MyNTuple", "bare.ntuple", "kBare")[0]._destruct()
    reader = writing.RMiniFileReader(writing.RRawFile.Create("bare.ntuple").get())
    result = reader.GetNTuple("Other")
    expect((bool(result), False), (result.IsValid(), False))
    with pytest.raises(writing.RException, match="expected RNTuple named 'Other'"):
        result.Unwrap()


def test_a_root_file_keeps_the_ntuple_where_the_key_list_names_it() -> None:
    """A ROOT file's anchor is a key a reader walks the key list for, and the file is a ROOT
    file besides: ``TFile`` opens it and lists the RNTuple it holds."""
    writer, (header, _blob, footer) = _written("MyNTuple", "proper.root", "kTFile")
    writer._destruct()
    anchor = _anchor("proper.root")
    expect((anchor.GetSeekHeader(), header), (anchor.GetSeekFooter(), footer))
    with ROOT.TFile.Open("proper.root") as file:
        expect(([key.GetName() for key in file.GetListOfKeys()], ["MyNTuple"]))


def test_an_ntuple_in_a_directory_is_found_by_the_path_it_was_written_under() -> None:
    """``foo/MyNTuple`` and ``/foo/MyNTuple`` are the same RNTuple, and a directory that is
    not there, or a name that is not, says so in ROOT's words."""
    with ROOT.TFile.Open("directory.root", "RECREATE") as file:
        directory = file.mkdir("foo")
        writer = writing.RNTupleFileWriter.Append(
            "MyNTuple", directory, writing.DEFAULT_MAX_KEY_SIZE, False
        )
        header = writer.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
        writer.WriteNTupleFooter(Cell(ord("f"), "char"), 1, 1)
        writer.Commit()
        file.Write()
    reader = writing.RMiniFileReader(writing.RRawFile.Create("directory.root").get())
    expect(
        (reader.GetNTuple("foo/MyNTuple").Inspect().GetSeekHeader(), header),
        (reader.GetNTuple("/foo/MyNTuple").Inspect().GetSeekHeader(), header),
        (bool(reader.GetNTuple("MyNTuple")), False),
    )
    with pytest.raises(writing.RException, match="no directory named 'bar'"):
        reader.GetNTuple("bar/MyNTuple").Unwrap()
    with pytest.raises(writing.RException, match="no RNTuple named 'Other' in file"):
        reader.GetNTuple("foo/Other").Unwrap()


def test_a_blob_larger_than_the_largest_key_is_written_as_several_of_them() -> None:
    """ROOT keeps no key larger than the anchor's maximum key size, so a bigger block is
    split, the first key ending in the offsets of the rest; a reader that is told the size
    follows them."""
    options = writing.RNTupleWriteOptions()
    writing.RNTupleWriteOptionsManip.SetMaxKeySize(options, 1024)
    expect((writing.RNTupleWriteOptionsManip.GetMaxKeySize(options), 1024))
    data = np.full(5000, 0x99, dtype=np.uint8)
    data[42], data[-42] = 0x42, 0x84
    writer = writing.RNTupleFileWriter.Recreate(
        "ntpl", "split.root", writing.RNTupleFileWriter.EContainerFormat.kTFile, options
    )
    offset = writer.WriteBlob(data, 5000, 5000)
    writer.Commit()
    writer._destruct()

    raw = writing.RRawFile.Create("split.root")
    reader = writing.RMiniFileReader(raw.get())
    anchor = reader.GetNTuple("ntpl").Unwrap()
    reader.SetMaxKeySize(anchor.GetMaxKeySize())
    whole = np.zeros(5000, dtype=np.uint8)
    reader.ReadBuffer(whole, 5000, offset)
    expect(
        (int(whole[42]), 0x42),
        (int(whole[-42]), 0x84),
        (int(whole[0]), 0x99),
        (int(whole[-1]), 0x99),
    )


def test_a_blob_of_exactly_the_largest_key_is_one_key_and_one_more_byte_is_two() -> None:
    """The chunking ROOT does: a payload of the maximum fits one key, and one that leaves
    less room than the offsets need takes one key more than dividing it gives."""
    expect(
        (writing._chunk_count(1024, 1024), 1),
        (writing._chunk_count(1025, 1024), 2),
        (writing._chunk_count(2 * 1024 - 8, 1024), 2),
        (writing._chunk_count(2 * 1024 - 7, 1024), 3),
    )
    with pytest.raises(writing.RException, match="cannot be split into keys of"):
        writing._chunk_count(100 * 1024, 128)


def test_a_reserved_blob_is_written_where_it_was_reserved_and_a_bare_file_seeks() -> None:
    """A page sink reserves a block, fills it page by page and commits it: the room is the
    key's payload, and the bytes land where the reservation said."""
    writer = writing.RNTupleFileWriter.Recreate(
        "ntpl", "reserved.ntuple", writing.RNTupleFileWriter.EContainerFormat.kBare
    )
    reserved = writer.ReserveBlob(4, 4)
    writer.WriteIntoReservedBlob(np.array([1, 2, 3, 4], dtype=np.uint8), 4, reserved)
    writer.Seek(reserved + 4)
    writer.WriteNTupleFooter(Cell(ord("f"), "char"), 1, 1)
    writer.Commit()
    writer._destruct()
    reader = writing.RMiniFileReader(writing.RRawFile.Create("reserved.ntuple").get())
    expect((_byte_at(reader, reserved), 1), (_byte_at(reader, reserved + 3), 4))
    with pytest.raises(writing.RException, match="cannot be reserved"):
        writing.RNTupleFileWriter.Recreate("ntpl2", "r2.ntuple", 1).ReserveBlob(2 << 30, 4)


def test_a_file_that_can_not_be_opened_is_refused_in_roots_own_words() -> None:
    """ROOT says which file it could not open and why, and a writer says the same, for a
    path nothing can be written to."""
    with pytest.raises(writing.RException, match='open failed for file "/can/not/open"'):
        writing.RNTupleFileWriter.Recreate(
            "MyNTuple", "/can/not/open", writing.RNTupleFileWriter.EContainerFormat.kTFile
        )
    raw = writing.RRawFile.Create("/can/not/open")
    assert not raw.IsOpen()  # ROOT opens a raw file the first time it is read, not when made
    with pytest.raises(writing.RException, match='open failed for file "/can/not/open"'):
        raw.GetFileSize()


def test_an_anchor_that_does_not_match_its_checksum_is_a_damaged_file() -> None:
    """The anchor carries an XXH3 of its own record, so a byte changed in it is refused
    rather than read as a place the header is not."""
    writer, _ = _written("MyNTuple", "checksum.root", "kTFile")
    writer._destruct()
    raw = writing.RRawFile.Create("checksum.root")
    begin, nbytes_name, _, _ = writing._file_header(raw)
    found = writing._directory_record(raw, begin + nbytes_name)
    assert found is not None
    anchor = next(key for key in writing._keys(raw, *found) if key.classname == "ROOT::RNTuple")
    with open("checksum.root", "rb") as handle:
        payload = bytearray(handle.read())
    payload[anchor.seek_key + anchor.keylen + 16] ^= 0xFF  # a link inside the anchor
    with open("checksum.root", "wb") as handle:
        handle.write(bytes(payload))
    with pytest.raises(writing.RException, match="does not match its checksum"):
        _anchor("checksum.root")


def test_the_reader_streams_the_classes_the_file_describes_and_reads_ranges() -> None:
    """``LoadStreamerInfo`` has nothing to add to a file this library wrote - it describes
    its classes from the registry - and ``TryReadBuffer`` reports a short read rather than
    throwing, with ``ReadV`` gathering the bytes of several offsets."""
    writer, _ = _written("MyNTuple", "info.root", "kTFile")
    writer._destruct()
    raw = writing.RRawFile.Create("info.root")
    reader = writing.RMiniFileReader(raw.get())
    expect((reader.LoadStreamerInfo(), None), (raw.GetUrl(), "info.root"))
    expect((raw.GetFileSize() > 0, True))
    buffer = bytearray(4)
    expect((raw.ReadAt(buffer, 4, 0), 4), (bytes(buffer), b"root"))
    gathered = bytearray(8)
    expect((raw.ReadV(gathered, 4, [0, 4]), 8), (bytes(gathered)[:4], b"root"))
    with pytest.raises(writing.RException, match="invalid read"):
        reader.TryReadBuffer(bytearray(1 << 20), 1 << 20, raw.GetFileSize() - 4).Unwrap()
    expect((bool(reader.TryReadBuffer(bytearray(4), 4, 0)), True))
    with pytest.raises(writing.RException, match="invalid anchor size"):
        reader.GetNTupleProperAtOffset(4, 8, 8).Unwrap()


def test_a_second_ntuple_of_one_writer_is_a_key_no_directory_names() -> None:
    """``CloneAsHidden`` writes another RNTuple into the same file under a key the key list
    leaves out, which is how ROOT keeps an attribute set of an RNTuple."""
    with ROOT.TFile.Open("hidden.root", "RECREATE") as file:
        writer = writing.RNTupleFileWriter.Append(
            "ntuple1", file, writing.DEFAULT_MAX_KEY_SIZE, False
        )
        hidden = writer.CloneAsHidden("ntuple2")
        expect((hidden.GetNTupleName(), "ntuple2"))
        for each in (writer, hidden):
            each.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
            each.WriteNTupleFooter(Cell(ord("f"), "char"), 1, 1)
            each.Commit()
        file.Write()
    with ROOT.TFile.Open("hidden.root") as file:
        expect(([key.GetName() for key in file.GetListOfKeys()], ["ntuple1"]))
    reader = writing.RMiniFileReader(writing.RRawFile.Create("hidden.root").get())
    expect((bool(reader.GetNTuple("ntuple1")), True), (bool(reader.GetNTuple("ntuple2")), False))
    with pytest.raises(writing.RException, match="cannot clone a non-TFile-based"):
        writing.RNTupleFileWriter.Recreate("ntpl", "bare.ntuple", 1).CloneAsHidden("x")


def test_a_page_sink_writes_into_the_file_it_was_handed_and_clones_into_it() -> None:
    """``RPageSinkFile`` appends to the ``TFile`` it is given - where ROOT appends - and its
    clone writes a second, unlisted RNTuple into the same file."""
    with ROOT.TFile.Open("sinks.root", "RECREATE") as file:
        model = ROOT.RNTupleModel.Create()
        options = ROOT.RNTupleWriteOptions()
        sink = ROOT.Internal.RPageSinkFile("ntuple1", file, options)
        sink.Init(model)
        clone = sink.CloneAsHidden("ntuple2", options)
        clone.Init(model)
        expect((sink.GetWriteOptions().GetCompression(), options.GetCompression()))
        for each in (sink, clone):
            each.CommitClusterGroup()
            each.CommitDataset()
        file.Write()
    with ROOT.TFile.Open("sinks.root") as file:
        expect(([key.GetName() for key in file.GetListOfKeys()], ["ntuple1"]))
    with pytest.raises(writing.RException, match="cannot clone an RPageSinkFile"):
        ROOT.Internal.RPageSinkFile("ntuple3", "sink2.root", None).CloneAsHidden("x")
    with pytest.raises(writing.RException, match="already initialised"):
        sink = ROOT.Internal.RPageSinkFile("ntuple4", "sink3.root", None)
        sink.Init(ROOT.RNTupleModel.Create())
        sink.Init(ROOT.RNTupleModel.Create())


def test_the_options_refuse_the_sizes_root_refuses_and_are_cloned_and_compared() -> None:
    """ROOT's four sizes keep an order among themselves, and a program that sets one of them
    the wrong way round is told which order it broke."""
    options = writing.RNTupleWriteOptions()
    with pytest.raises(writing.RException, match="invalid target cluster size: 0"):
        options.SetApproxZippedClusterSize(0)
    with pytest.raises(writing.RException, match="invalid initial page size: 0"):
        options.SetInitialUnzippedPageSize(0)
    with pytest.raises(writing.RException, match="invalid maximum page size: 0"):
        options.SetMaxUnzippedPageSize(0)
    with pytest.raises(writing.RException, match="initial page size must not be larger"):
        options.SetMaxUnzippedPageSize(10)
    with pytest.raises(writing.RException, match="must not be larger than"):
        options.SetMaxUnzippedClusterSize(40)
    options.SetApproxZippedClusterSize(5)
    with pytest.raises(writing.RException, match="must not be larger than"):
        options.SetMaxUnzippedClusterSize(7)
    clone = options.Clone()
    clone.SetCompression(0)
    expect(
        (clone.GetCompression(), 0),
        (options.GetCompression(), 505),
        (clone.GetMaxUnzippedClusterSize(), 10 * 128 << 20),
        (options.GetMaxUnzippedClusterSize(), 10 * 128 << 20),
        (options.GetMaxKeySize(), writing.DEFAULT_MAX_KEY_SIZE),
    )


def test_a_page_too_small_for_an_element_and_a_budget_too_small_are_refused() -> None:
    """A column needs a page that holds one of its elements, and the pages its columns hold
    at once are paid for out of the write buffer's budget - both asked before a file is made."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["std::int16_t"]("x")
    options = writing.RNTupleWriteOptions()
    options.SetInitialUnzippedPageSize(1)
    with pytest.raises(writing.RException, match="too small for at least one element"):
        ROOT.RNTupleWriter.Recreate(model, "ntpl", "small.root", options)
    assert not Path("small.root").exists()
    options.SetInitialUnzippedPageSize(4)
    options.SetPageBufferBudget(3)
    model = ROOT.RNTupleModel.Create()
    model.MakeField["float"]("y")
    with pytest.raises(writing.RException, match="page buffer memory budget too small"):
        ROOT.RNTupleWriter.Recreate(model, "ntpl", "budget.root", options)
    assert not Path("budget.root").exists()
    options.SetPageBufferBudget(4)
    model = ROOT.RNTupleModel.Create()
    field = model.MakeField["float"]("y")
    writer = ROOT.RNTupleWriter.Recreate(model, "ntpl", "budget.root", options)
    field.value = 137.0
    writer.Fill()
    writer._destruct()
    expect((ROOT.RNTupleReader.Open("ntpl", "budget.root").GetView["float"]("y")(0), 137.0))


def test_a_buffer_a_macro_hands_over_is_read_and_filled_as_the_bytes_it_is() -> None:
    """A ``char`` cell is one byte a macro passed by address and an array is memory it
    allocated; both are read and written here as C would, signed or not."""
    cell = Cell(ord("h"), "char")
    expect((writing._buffer_bytes(cell, 1), b"h"))
    signed = np.array([-1, 2], dtype=np.int8)
    expect((writing._buffer_bytes(signed, 2), b"\xff\x02"))
    expect((writing._buffer_bytes(b"abc", 2), b"ab"))
    writing._buffer_filled(cell, b"f")
    expect((int(cell.value), ord("f")))
    writing._buffer_filled(signed, b"\x07\x08")
    expect((list(signed), [7, 8]))
    view = memoryview(bytearray(4))
    writing._buffer_filled(view, b"xy")
    expect((bytes(view), b"xy\x00\x00"))
    signed_view = np.zeros(2, dtype=np.int8)
    writing._buffer_filled(signed_view, b"\xff\x02")
    expect((list(signed_view), [-1, 2]))
    with pytest.raises(writing.RException, match="a name this format writes is at most"):
        writing._rtf(bytearray(), "x" * 255)


def test_a_key_of_a_file_is_read_out_of_the_bytes_a_program_walks() -> None:
    """A file walked record by record reads each key's fixed part and its three names: the
    small layout under two gigabytes and the wide one past it."""
    from pycxx.std.objects import array

    writer, _ = _written("MyNTuple", "walked.root", "kTFile")
    writer._destruct()
    raw = Path("walked.root").read_bytes()
    keys = []
    at = 100
    while at < len(raw):
        key = writing._MiniKey(raw[at:])
        keys.append((key.classname, key.name))
        at = key.seek_key + key.nbytes
    expect(
        (keys[0], ("TFile", "walked.root")),
        (keys[-1][0], "TFile"),
        ("StreamerInfo" in [name for _, name in keys], True),
        ("ROOT::RNTuple" in [each for each, _ in keys], True),
    )
    expect((repr(writing._MiniKey(raw[100:])).startswith("<key 'walked.root'"), True))
    wide = np.zeros(64, dtype=np.uint8)
    wide[:4] = np.frombuffer((40).to_bytes(4, "big"), dtype=np.uint8)
    wide[4:6] = np.frombuffer((1004).to_bytes(2, "big"), dtype=np.uint8)
    wide[14:16] = np.frombuffer((42).to_bytes(2, "big"), dtype=np.uint8)
    key = writing._MiniKey(bytes(wide))
    expect((key.keylen, 42), (key.version, 1004))
    del array


def test_a_file_that_is_not_root_is_refused_before_a_key_is_looked_for() -> None:
    """The four numbers a reader takes from a file's header are only there in a ROOT file;
    anything else says so rather than reading a directory record out of a header."""
    with open("plain.bin", "wb") as handle:
        handle.write(b"not a root file at all" * 8)
    _written("MyNTuple", "bare.ntuple", "kBare")[0]._destruct()
    raw = writing.RRawFile.Create("plain.bin")
    with pytest.raises(writing.RException, match="does not start with 'root'"):
        writing._file_header(raw)
    root = writing.RNTupleFileWriter.Recreate("ntpl", "empty.root", 0)
    root.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
    root.Commit()
    root._destruct()
    expect((writing._file_header(writing.RRawFile.Create("empty.root").get())[0], 100))
    nothing = writing.RRawFile.Create("bare.ntuple")
    with pytest.raises(writing.RException, match="but instead found 'MyNTuple'"):
        writing.RMiniFileReader(nothing.get()).GetNTuple("ntpl").Unwrap()


def test_the_blob_key_is_prepared_as_the_forty_two_bytes_root_writes() -> None:
    """ROOT's ``PrepareBlobKey`` fills the key of an opaque blob itself, so that a page sink
    can reserve a key without a writer's help."""
    key = writing.RNTupleFileWriter.PrepareBlobKey(226, 1, 1)
    expect(
        (len(key), writing.RNTupleFileWriter.kBlobKeyLen),
        (key[:4], (43).to_bytes(4, "big")),
        (key[4:6], (1004).to_bytes(2, "big")),
        (key[18:26], (226).to_bytes(8, "big")),
        (key[34], 5),
        (key[35:40], b"RBlob"),
    )


def test_a_result_hands_over_its_value_or_says_why_it_has_none() -> None:
    """``RResult`` as ROOT's is: the value, the throw, and the answer to whether there is one."""
    found = writing._MiniResult(7)
    missing = writing._MiniResult(error="nothing here")
    expect(
        (found.Unwrap(), 7),
        (found.Inspect(), 7),
        (found.ThrowOnError(), 7),
        (found.IsValid(), True),
        (found.GetError(), None),
        (bool(found), True),
        (bool(missing), False),
        (missing.IsValid(), False),
        (missing.GetError(), "nothing here"),
        (repr(found), "<RResult 7>"),
    )
    with pytest.raises(writing.RException, match="nothing here"):
        missing.Inspect()
    expect((repr(missing), "<RResult 'nothing here'>"))


def test_an_anchor_says_the_versions_and_places_it_holds() -> None:
    """An anchor answers where the header and the footer are and how big either way, which
    is every question a macro asks of one it read from a file."""
    class Place:
        """A link as the engine keeps one: where a block is, and how big either way."""

        def __init__(self, offset: int, size: int, length: int) -> None:
            self.offset, self.size, self.length = offset, size, length

    link = writing.RNTupleAnchor((1, 0, 2, 0), Place(10, 20, 30), Place(40, 50, 60), 128)
    expect(
        (link.GetSeekHeader(), 10),
        (link.GetNBytesHeader(), 20),
        (link.GetLenHeader(), 30),
        (link.GetSeekFooter(), 40),
        (link.GetNBytesFooter(), 50),
        (link.GetLenFooter(), 60),
        (link.GetMaxKeySize(), 128),
        (repr(link).startswith("<RNTuple anchor 1.0.2.0 at header 10"), True),
    )
    with pytest.raises(writing.RException, match="too short to be an RNTuple anchor"):
        writing.RNTupleAnchor.parse(b"x" * 8, "ntpl")
    with pytest.raises(writing.RException, match="class version"):
        writing.RNTupleAnchor.parse(b"\x40\x00\x00\x48\x00\x07" + bytes(72), "ntpl")


def test_streamer_infos_named_by_a_program_are_what_a_file_describes() -> None:
    """``UpdateStreamerInfos`` adds the classes a program says the file uses, which the file
    then describes as well as the RNTuple itself."""

    class Info:
        def GetName(self) -> str:
            return "TVector2"

    writer = writing.RNTupleFileWriter.Recreate("ntpl", "infos.root", 0)
    writer.UpdateStreamerInfos({1: Info(), 2: object()})
    writer.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
    writer.Commit()
    writer._destruct()
    expect((writing._streamer_name(Info()), "TVector2"), (writing._streamer_name(object()), ""))


def test_a_writer_let_go_twice_closes_its_file_once() -> None:
    """A writer that committed and one that never did both let their file go once, and a
    second call changes nothing."""
    writer = writing.RNTupleFileWriter.Recreate(
        "ntpl", "twice.ntuple", writing.RNTupleFileWriter.EContainerFormat.kBare
    )
    writer.Commit()
    writer._destruct()
    writer.reset()
    expect((writer._handle, None))
    del writer
    with pytest.raises(writing.RException, match="invalid attempt to seek non-simple writer"):
        writing.RNTupleFileWriter.Append(
            "ntpl", ROOT.TFile.Open("twice.root", "RECREATE"), writing.DEFAULT_MAX_KEY_SIZE
        ).Seek(4)


def test_a_place_that_is_not_a_writable_file_is_refused_and_a_short_read_is_one_too() -> None:
    """``Append`` needs a file open for writing - or a directory of one - and a reader that
    is asked for bytes past the end says which read came up short."""
    with pytest.raises(writing.RException, match="not backed by a file"):
        writing.RNTupleFileWriter.Append("ntpl", object(), writing.DEFAULT_MAX_KEY_SIZE)
    _written("MyNTuple", "short.root", "kTFile")[0]._destruct()
    raw = writing.RRawFile.Create("short.root")
    with pytest.raises(writing.RException, match="invalid read"):
        writing._read(raw, raw.GetFileSize() - 4, 16)
    expect((raw.GetFileSize() > 0, True))
    raw.Close()
    raw.Close()
    expect((raw._handle, None))
    with pytest.raises(writing.RException, match="open failed for file"):
        writing.RNTupleFileWriter.Recreate("n", "/can/not/open", 1)


def test_a_writer_that_commits_twice_and_writes_nothing_writes_nothing_more() -> None:
    """A second ``Commit`` finds the anchor written, and writing no bytes leaves the file
    where it is - which is what a sink that commits an empty cluster asks of it."""
    writer = writing.RNTupleFileWriter.Recreate(
        "ntpl", "twice.ntuple", writing.RNTupleFileWriter.EContainerFormat.kBare
    )
    writer._write_at(0, b"")
    writer.Commit()
    size = writer._pos
    writer.Commit()
    writer.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
    writer.Commit()
    expect((writer._pos, size + 1))
    writer._destruct()


def test_a_reader_told_a_place_that_has_no_anchor_and_one_that_is_compressed_reads_either() -> None:
    """An anchor is the bytes a key points at: decompressed when the key squeezed them, and
    refused when the place holds too few bytes or the buffer it names runs past the file."""
    from xrdroot.pyroot.ntuple.zip import RNTupleCompressor

    record = writing._anchor_record((1, 0, 2, 0), (10, 20, 30), (40, 50, 60), 128)
    room = np.zeros(2 * len(record), dtype=np.uint8)
    packed = RNTupleCompressor.Zip(record, len(record), 505, room)
    expect((packed < len(record), True))
    with open("packed.bin", "wb") as handle:
        handle.write(bytes(room[:packed]))
    raw = writing.RRawFile.Create("packed.bin")
    reader = writing.RMiniFileReader(raw.get())
    anchor = reader.GetNTupleProperAtOffset(0, packed, len(record)).Unwrap()
    expect(
        (anchor.GetSeekHeader(), 10),
        (anchor.GetMaxKeySize(), 128),
        (reader.GetMaxKeySize(), 128),
    )
    plain = writing._anchor_record((1, 0, 2, 0), (10, 20, 30), (40, 50, 60), 128)
    with open("short_anchor.bin", "wb") as handle:
        handle.write(plain[:40])
    short = writing.RMiniFileReader(writing.RRawFile.Create("short_anchor.bin").get())
    expect((bool(short.GetNTupleProperAtOffset(0, 40, 40)), False))
    with pytest.raises(writing.RException, match="invalid anchor size"):
        short.GetNTupleProperAtOffset(0, 40, 40).Unwrap()


def test_a_directory_of_a_file_that_holds_no_keys_and_a_bare_file_cut_short_are_refused() -> None:
    """A directory record that names no key list, a directory whose key list is empty, and a
    bare file that ends before its anchor each say so rather than read elsewhere."""
    writer = writing.RNTupleFileWriter.Recreate("ntpl", "cut.ntuple", 1)
    writer._handle.truncate(89 + 1 + 4 + 8)  # the name reads; the anchor does not fit
    writer._handle.flush()
    reader = writing.RMiniFileReader(writing.RRawFile.Create("cut.ntuple").get())
    with pytest.raises(writing.RException, match="ends before its anchor"):
        reader.GetNTuple("ntpl").Unwrap()

    with open("nokeys.root", "wb") as handle:
        head = bytearray(100 + 42)
        head[0:4] = b"root"
        head[4:12] = (60806).to_bytes(4, "big") + (100).to_bytes(4, "big")
        handle.write(bytes(head))
    with pytest.raises(writing.RException, match="has no key list to read"):
        writing.RMiniFileReader(writing.RRawFile.Create("nokeys.root").get()).GetNTuple("x").Unwrap()
    expect((writing._directory_record(writing.RRawFile.Create("nokeys.root").get(), 100), None))


def test_a_directory_key_whose_record_names_no_keys_is_refused() -> None:
    """A subdirectory is a key to a record of its own; a record that names no key list is a
    file this reader cannot walk, and says which directory it was in."""
    with ROOT.TFile.Open("subdir.root", "RECREATE") as file:
        directory = file.mkdir("foo")
        writer = writing.RNTupleFileWriter.Append(
            "MyNTuple", directory, writing.DEFAULT_MAX_KEY_SIZE, False
        )
        writer.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
        writer.Commit()
        file.Write()
    raw = writing.RRawFile.Create("subdir.root")
    begin, nbytes_name, _, _ = writing._file_header(raw)
    seek, nbytes = writing._directory_record(raw, begin + nbytes_name) or (0, 0)
    key = next(each for each in writing._keys(raw, seek, nbytes) if each.name == "foo")
    with open("subdir.root", "rb") as handle:
        payload = bytearray(handle.read())
    payload[key.seek_key + key.keylen + 10 : key.seek_key + key.keylen + 14] = bytes(4)
    with open("subdir.root", "wb") as handle:
        handle.write(bytes(payload))
    reader = writing.RMiniFileReader(writing.RRawFile.Create("subdir.root").get())
    with pytest.raises(writing.RException, match="has no keys"):
        reader.GetNTuple("foo/MyNTuple").Unwrap()


def test_a_buffer_that_is_neither_a_cell_nor_an_array_is_read_as_the_bytes_it_holds() -> None:
    """A buffer a macro hands over may be a plain list of characters, and an empty write
    into a cell leaves it as it is."""
    expect((writing._buffer_bytes([104, 105], 2), b"hi"))
    cell = Cell(ord("h"), "char")
    writing._buffer_filled(cell, b"")
    expect((int(cell.value), ord("h")))
    expect((writing._buffer_bytes(Cell(ord("h"), "char"), 3), bytes(3)))


def test_an_anchor_at_a_place_with_no_bytes_for_it_is_a_result_not_a_throw() -> None:
    """``GetNTupleProperAtOffset`` hands back why there is nothing there, as ROOT's
    ``RResult`` does, rather than throwing from inside a reader that was asked for it."""
    with open("empty_file.bin", "wb") as handle:
        handle.write(bytes(8))
    reader = writing.RMiniFileReader(writing.RRawFile.Create("empty_file.bin").get())
    result = reader.GetNTupleProperAtOffset(0, 79, 79)
    expect((bool(result), False))
    with pytest.raises(writing.RException, match="invalid read"):
        result.Inspect()


def test_a_directory_with_nothing_new_writes_no_key_list_when_the_file_is_laid_out() -> None:
    """A file the RNTuple writer commits lays its keys list before the streamer info, as
    ROOT does, and a directory that has held nothing new since is passed over."""
    made = writing._container_at("clean.root", writing.RNTupleWriteOptions())
    made._dirty = False
    writing._assemble_in_roots_order(made)
    expect((made._dirty, False), (made._out.size > 0, True))
    made.close()
    writer = writing.RNTupleFileWriter.Recreate("ntpl", "order.root", 0)
    writer.WriteNTupleHeader(Cell(ord("h"), "char"), 1, 1)
    writer.Commit()
    writer.Commit()  # the anchor is written once
    writer._destruct()


def test_a_writer_counts_whether_the_pages_of_a_cluster_are_zipped_by_several_threads() -> None:
    """ROOT's buffering sink counts ``ParallelZip`` in the writer's metrics stack, and its
    ``RPageSinkBuf`` tests ask for it by that name: a writer whose pages are compressed by
    an implicit multi-threading pool answers one, and one without a pool answers zero."""
    made = ROOT.RNTupleModel.Create()
    made.MakeField["float"]("pt")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(made), "ntpl", "zipping.root")
    writer.EnableMetrics()
    counted = writer.GetMetrics().GetCounter("RNTupleWriter.RPageSinkBuf.ParallelZip")
    expect((counted is not None, True), (counted.GetValueAsInt(), 0))
    writer.CommitCluster()
    expect((counted is not None, True), (counted.GetValueAsInt(), 0))
    writer._let_go()

    ROOT.EnableImplicitMT()
    try:
        made = ROOT.RNTupleModel.Create()
        made.MakeField["float"]("pt")
        pooled = ROOT.RNTupleWriter.Recreate(ROOT.std.move(made), "ntpl", "pooled.root")
        pooled.EnableMetrics()
        asked = pooled.GetMetrics().GetCounter("RNTupleWriter.RPageSinkBuf.ParallelZip")
        expect((asked is None, False), (asked.GetValueAsInt(), 1))
        pooled._let_go()
    finally:
        ROOT.DisableImplicitMT()

    asked = ROOT.RNTupleWriteOptions()
    asked.SetUseImplicitMT(writing.RNTupleWriteOptions.EImplicitMT.kOn)
    made = ROOT.RNTupleModel.Create()
    made.MakeField["float"]("pt")
    told = ROOT.RNTupleWriter.Recreate(ROOT.std.move(made), "ntpl", "told.root", asked)
    told.EnableMetrics()
    counter = told.GetMetrics().GetCounter("RNTupleWriter.RPageSinkBuf.ParallelZip")
    expect((counter is None, False), (counter.GetValueAsInt(), 1))
    told._let_go()


def test_dropping_a_file_writer_closes_the_container_it_made() -> None:
    """ROOT's ``~RNTupleFileWriter`` closes ``fFile``: one made for a path owns that file."""
    writer = writing.RNTupleFileWriter.Recreate(
        "ntpl", "dropped.root", writing.RNTupleFileWriter.EContainerFormat.kTFile
    )
    handle = writer._out._handle
    assert not handle.closed
    del writer
    assert handle.closed
