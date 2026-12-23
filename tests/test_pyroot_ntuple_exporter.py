"""``RNTupleExporter``: an RNTuple's pages written out a file apiece, as ROOT's dumps them.

ROOT's ``ntuple_exporter`` test reads every written file back and compares it with the
bytes ROOT itself would have dumped, so what is asserted here is the same two things: the
name a page's file is given, and the bytes inside it.
"""

from __future__ import annotations

import os
import struct

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _ints(path: str, entries: int = 5, compression: int = 0, checksums: bool = False) -> None:
    """An RNTuple of one ``std::int32_t`` field, written with ROOT's own settings."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField["std::int32_t"]("int")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(compression)
    options.SetEnablePageChecksums(checksums)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", path, options)
    for entry in range(entries):
        held.value = entry
        writer.Fill()
    del writer


def _bytes(path: str, entries: int, compression: int = 0) -> None:
    """An RNTuple of one ``std::int8_t`` field: a byte an element, which no encoding splits."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField["std::int8_t"]("byte")
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(compression)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntuple", path, options)
    for entry in range(entries):
        held.value = entry % 128
        writer.Fill()
    del writer


def _options():
    return ROOT.Experimental.Internal.RNTupleExporter.RPagesOptions()


def _pages(path: str, options=None, name: str = "ntuple") -> list[str]:
    exporter = ROOT.Experimental.Internal.RNTupleExporter
    source = ROOT.Internal.RPageSource.Create(name, path)
    result = exporter.ExportPages(source) if options is None else \
        exporter.ExportPages(source, options)  # fmt: skip
    return [str(name) for name in result.fExportedFileNames]


def _read(path: str) -> bytes:
    with open(path, "rb") as page:
        return page.read()


def test_a_page_is_written_as_it_lies_on_disk_and_named_as_root_names_it() -> None:
    _ints("d.root", entries=3)
    names = _pages("d.root")
    assert names == ["./cluster_0_int-0_page_0_elems_3_comp_0.page"]
    assert _read(names[0]) == struct.pack("<3i", 0, 1, 2)


def test_the_checksum_a_page_ends_with_is_kept_only_when_it_is_asked_for() -> None:
    from xrdroot.rntuple.checksum import checksum

    _ints("c.root", entries=2, checksums=True)
    plain = _read(_pages("c.root")[0])
    options = _options()
    options.fFlags |= options.kIncludeChecksums
    whole = _read(_pages("c.root", options)[0])
    assert len(plain) == 8  # two 32-bit integers, and the checksum dropped
    assert whole[: len(plain)] == plain
    assert int.from_bytes(whole[len(plain):], "little") == checksum(plain)  # fmt: skip


def test_a_page_whose_checksum_is_kept_cannot_be_decompressed_as_well() -> None:
    _ints("r.root", entries=1)
    options = _options()
    options.fFlags |= options.kIncludeChecksums | options.kDecompress
    source = ROOT.Internal.RPageSource.Create("ntuple", "r.root")
    with pytest.raises(ROOT.RException):
        ROOT.Experimental.Internal.RNTupleExporter.ExportPages(source, options)


def test_a_page_stored_compressed_is_unzipped_when_it_is_asked_for() -> None:
    """Unzipped but not unpacked, as ROOT's flag says: a byte a element, as it was written."""
    _bytes("u.root", entries=1000, compression=505)
    stored = _read(_pages("u.root")[0])
    options = _options()
    options.fFlags |= options.kDecompress
    names = _pages("u.root", options)
    assert names[0].endswith("_comp_505.page")  # the setting the file stored it with
    assert len(stored) < len(_read(names[0]))
    assert _read(names[0]) == bytes(entry % 128 for entry in range(1000))


def test_a_whitelist_keeps_only_the_column_types_it_names() -> None:
    _ints("w.root", entries=2)
    exporter = ROOT.Experimental.Internal.RNTupleExporter
    options = _options()
    options.fColumnTypeFilter.fType = exporter.EFilterType.kWhitelist
    options.fColumnTypeFilter.fSet.insert(ROOT.ENTupleColumnType.kReal64)
    assert _pages("w.root", options) == []
    options.fColumnTypeFilter.fSet.insert(ROOT.ENTupleColumnType.kInt32)
    assert len(_pages("w.root", options)) == 1


def test_a_blacklist_drops_only_the_column_types_it_names() -> None:
    _ints("b.root", entries=2)
    dropped = _options()
    dropped.fColumnTypeFilter.fSet.insert(ROOT.ENTupleColumnType.kInt32)
    assert _pages("b.root", dropped) == []
    kept = _options()  # a type the set names that the file does not hold
    kept.fColumnTypeFilter.fSet.insert(ROOT.ENTupleColumnType.kReal64)
    assert len(_pages("b.root", kept)) == 1


def test_an_empty_rntuple_writes_no_page_at_all() -> None:
    writer = ROOT.RNTupleWriter.Recreate(
        ROOT.std.move(ROOT.RNTupleModel.Create()), "ntuple", "e.root"
    )
    del writer
    assert _pages("e.root") == []


def test_the_pages_go_to_the_directory_the_options_name() -> None:
    _ints("p.root", entries=2)
    options = _options()
    options.fOutputPath = "dumped"
    os.mkdir("dumped")
    names = _pages("p.root", options)
    assert names == ["dumped/cluster_0_int-0_page_0_elems_2_comp_0.page"]
    assert os.path.exists(names[0])


def _two_ways(path: str = "two.root") -> None:
    """A ``float`` written three times, its live representation moved on: 1 and 3 as a
    ``kReal32`` and 2 as a ``kReal16``, each its own cluster."""
    model = ROOT.RNTupleModel.Create()
    field = ROOT.RFieldBase.Create("px", "float").Unwrap()
    field.SetColumnRepresentatives(
        [[ROOT.ENTupleColumnType.kReal32], [ROOT.ENTupleColumnType.kReal16]]
    )
    model.AddField(field)
    px = model.GetDefaultEntry().GetPtr["float"]("px")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", path)
    for value, live in ((1.0, 0), (2.0, 1), (3.0, 0)):
        ROOT.Internal.RFieldRepresentationModifier.SetPrimaryColumnRepresentation(
            writer.GetModel().GetConstField("px"), live
        )
        px._value = value
        writer.Fill()
        writer.CommitCluster()
    del writer


def test_a_representation_a_cluster_did_not_write_gets_no_page_and_no_file() -> None:
    """A suppressed column range is another representation's cluster, so there is nothing of
    it to dump: two of the three pages are the ``kReal32`` column's and one is the
    ``kReal16`` column's, and the dump is three files rather than six."""
    _two_ways()
    names = _pages("two.root", name="ntpl")
    assert names == [
        "./cluster_0_px-0_page_0_elems_1_comp_505.page",
        "./cluster_1_px-0_page_0_elems_1_comp_505.page",
        "./cluster_2_px-0_page_0_elems_1_comp_505.page",
    ]
