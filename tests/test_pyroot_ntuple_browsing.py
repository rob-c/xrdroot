"""The RNTuple a file hands out, and the summary box ``PrintInfo`` writes of its fields.

``TFile::Get<ROOT::RNTuple>`` answers the anchor a file keeps the RNTuple under, and what a
program asks of that anchor is where its header and its footer are, how long each is stored
and how long it is unpacked - which is what ``RNTuple``'s accessors answer. A field with no
C++ type of its own - ROOT's untyped vector of a record - is shown by its name alone.
"""

from __future__ import annotations

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.printing import _shown_type


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_the_anchor_of_a_file_says_where_its_header_and_footer_are() -> None:
    """The seek and size accessors are the anchor's own six numbers, in ROOT's spelling."""
    with xrdroot.create("anchor.root") as out:
        ntuple = out.rntuple("ntpl", {"x": "std::int32_t"})
        ntuple.extend({"x": [1, 2, 3]})
    anchor = ROOT.TFile.Open("anchor.root").Get("ntpl")
    assert (anchor.GetVersionEpoch(), anchor.GetVersionMajor()) == (1, 0)
    assert (anchor.GetVersionMinor(), anchor.GetVersionPatch()) == (0, 0)
    assert anchor.GetMaxKeySize() == 1 << 30
    #: The header comes first and its stored form is no longer than the unpacked one; the
    #: footer starts after it and is stored the same way round.
    assert 0 < anchor.GetSeekHeader() < anchor.GetSeekFooter()
    assert 0 < anchor.GetNBytesHeader() <= anchor.GetLenHeader()
    assert 0 < anchor.GetNBytesFooter() <= anchor.GetLenFooter()
    assert anchor.GetSeekFooter() == anchor._anchor().footer.offset
    #: A file of three entries and one column is a small one: the checksum of the footer's
    #: bytes, which is what a test patching a footer rewrites, sits just past its length.
    with open("anchor.root", "rb") as handle:
        handle.seek(anchor.GetSeekFooter())
        assert len(handle.read(anchor.GetNBytesFooter())) == anchor.GetNBytesFooter()


def test_a_summary_box_names_a_field_of_no_type_by_its_name_alone() -> None:
    """An untyped collection - ``RVectorField::CreateUntyped`` over a record - has no C++
    type name, and ROOT writes the field's name and nothing in brackets."""
    assert _shown_type("") == ""
    assert _shown_type("std::vector<>") == ""
    assert _shown_type("std::vector<float>") == " (std::vector<float>)"
    model = ROOT.RNTupleModel.Create()
    leaves = ROOT.std.vector["std::unique_ptr<ROOT::RFieldBase>"]()
    leaves.emplace_back(ROOT.RField["short"]("myShort"))
    record = ROOT.RRecordField("_0", ROOT.std.move(leaves))
    model.AddField(ROOT.RVectorField.CreateUntyped("myCollection", ROOT.std.move(record)))
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", "untyped.root")
    writer.Fill()
    del writer
    reader = ROOT.RNTupleReader.Open("ntpl", "untyped.root")
    stream = ROOT.std.ostringstream()
    reader.PrintInfo(ROOT.ENTupleInfo.kSummary, stream)
    box = stream.str()
    # The collection's own line names it and no type, and the record under it no type either.
    assert "* Field 1           : myCollection" in box
    assert "*   Field 1.1       : _0" in box
    assert "*     Field 1.1.1   : myShort (std::int16_t)" in box


def test_a_file_hands_out_the_rntuple_it_lists_and_its_name() -> None:
    """``Get`` answers the ``RNTuple`` itself, which is what a macro's ``get()`` holds."""
    with xrdroot.create("named.root") as out:
        ntuple = out.rntuple("ntpl", {"x": "std::int32_t"})
        ntuple.extend({"x": [1, 2]})
    anchor = ROOT.TFile.Open("named.root").Get("ntpl")
    assert anchor.get() is anchor
    assert (anchor.GetName(), anchor.GetNEntries()) == ("ntpl", 2)
