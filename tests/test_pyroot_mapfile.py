"""``TMapFile``: ``hprod.C``'s histograms in a file it maps, and ``hcons.C`` looking at them.

What is printed was read off ROOT 6.40's ``rootn.exe``, the one of its programs that has
mapped files, but for the addresses and how many bytes an object takes.
"""

from __future__ import annotations

import re
import subprocess
import sys

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError

HEADING = "Object               Class                Size      \n"
EMPTY = HEADING + "*** no objects stored in memory mapped file ***\n"


@pytest.fixture
def mapped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    made = ROOT.TMapFile.Create("a.map", "RECREATE", 1000000, "Demo")
    yield made
    made.Close()


def test_a_histogram_made_in_the_files_directory_is_shared_at_the_next_update(mapped, capfd):
    expect(
        (ROOT.gDirectory.GetName(), "a.map"),
        (ROOT.gDirectory.GetPath(), "a.map:/"),
        (ROOT.gDirectory.ClassName(), "TDirectoryFile"),
        (mapped.GetFirst(), None),
    )
    mapped.ls()
    h = ROOT.TH1F("h", "h", 10, 0, 1)
    h.Fill(0.5)
    mapped.ls()
    reader = ROOT.TMapFile.Create("a.map")
    expect((reader.Get("h"), None), (reader.Get("none"), None))
    mapped.Update()
    copy = reader.Get("h")
    h.Fill(0.5)
    expect(
        ((copy.GetEntries(), copy.GetDirectory()), (1, None)),
        (reader.Get("h", copy).GetEntries(), 1),
    )
    mapped.Update(h)
    expect((reader.Get("h").GetEntries(), 2))
    first = reader.GetFirst()
    expect(
        ((first.GetName(), first.GetClassName(), first.GetNext()), ("h", "TH1F", None)),
        (first.GetObject(), None),  # only in the process that added it
        (mapped.GetFirst().GetObject() is h, True),
    )
    reader.ls()
    size = f"{first.GetBufSize():<10}"
    reader.Close()
    out = capfd.readouterr().out
    row = "h                    (null)               0         \n"
    assert out == EMPTY + HEADING + row + HEADING + f"{'h':<20} {'TH1F':<20} {size}\n"


def test_what_is_added_takes_the_place_of_its_name_and_what_is_removed_is_given_back(mapped):
    ROOT.gROOT.cd()
    a, b = ROOT.TNamed("a", "first"), ROOT.TNamed("b", "second")
    mapped.Add(a)
    mapped.Add(b)
    mapped.Add(b, "a")
    mapped.Update()
    expect(
        ([mapped.GetFirst().GetName(), mapped.GetFirst().GetNext().GetName()], ["b", "a"]),
        (mapped.GetLast().GetName(), "a"),
        (mapped.Get("a").GetTitle(), "second"),
        (mapped.Remove("a") is b, True),
        (mapped.Remove(b) is b, True),
        (mapped.Remove(a), None),
        (mapped.GetFirst(), None),
    )
    mapped.Add(a)
    mapped.RemoveAll()
    mapped.Update()
    expect((mapped.GetFirst(), None))


def test_a_file_opened_to_be_read_takes_nothing_and_one_to_be_updated_does(mapped):
    ROOT.gROOT.cd()
    mapped.Add(ROOT.TNamed("a", "a"))
    mapped.Update()
    mapped.Close()
    reader = ROOT.TMapFile.Create("a.map", "anything")
    reader.Add(ROOT.TNamed("b", "b"))
    reader.Update()
    reader.RemoveAll()
    expect(
        ((reader.IsWritable(), reader.GetOption()), (False, "READ")),
        (reader.Remove("a"), None),
        (reader.GetLast().GetName(), "a"),
    )
    reader.Close()
    writer = ROOT.TMapFile.Create("a.map", "UPDATE")
    writer.Add(ROOT.TNamed("b", "b"))
    writer.Update()
    expect(
        ((writer.IsWritable(), writer.GetOption()), (True, "UPDATE")),
        ((writer.GetTitle(), writer.GetSize()), ("Demo", 1000000)),
        (writer.GetLast().GetName(), "b"),
        (writer.Get("a").GetTitle(), "a"),
    )
    writer._destruct()


def test_the_file_is_printed_as_root_prints_it_and_when_it_is_closed_too(mapped, capfd):
    ROOT.gROOT.cd()
    mapped.Print()
    printed = capfd.readouterr().out
    assert re.fullmatch(
        "Memory mapped file:   a.map\nTitle:                Demo\nOption:               CREATE\n"
        r"Mapped Memory region: 0x[0-9a-f]+ - 0x[0-9a-f]+ \(0\.9[67] MB\)" + "\n"
        "Current breakval:     0x[0-9a-f]+\n",
        printed,
    )
    expect(
        (hex(mapped.GetBaseAddr()) in printed, True),
        (hex(mapped.GetBreakval()) in printed, True),
        (mapped.GetFd() > 0, True),
        (mapped in list(ROOT.gROOT.GetListOfMappedFiles()), True),
        (mapped.IsFolder(), True),
    )
    mapped.Close()
    mapped.Close()
    mapped.ls()
    mapped.Print()
    expect(
        (capfd.readouterr().out, "Memory mapped file:   a.map\nTitle:                Demo\n"
                                 "Option:               file closed\n"),
        ((mapped.GetBaseAddr(), mapped.GetBreakval(), mapped.GetFd()), (0, 0, -1)),
        (mapped in list(ROOT.gROOT.GetListOfMappedFiles()), False),
        ((mapped.IsFolder(), mapped.GetFirst(), mapped.Get("a")), (False, None, None)),
    )  # fmt: skip


def test_closing_the_file_whose_directory_is_current_goes_back_to_memory(mapped):
    assert mapped.cd() is True and ROOT.gDirectory.GetName() == "a.map"
    assert mapped.GetDirectory().GetName() == "a.map"
    mapped.Close()
    assert ROOT.gDirectory.GetName() != "a.map"


def test_a_file_that_cannot_be_had_is_roots_error_and_a_closed_one(tmp_path, monkeypatch, capfd):
    """``hcons.C`` with no ``hprod.C`` running: the error, and a file that has nothing in it."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "there.map").write_bytes(b"something else" * 10)
    cases = {
        ("none.map", "READ"): "Error in <TMapFile::TMapFile>: file none.map does not exist",
        ("there.map", "NEW"): "Error in <TMapFile::TMapFile>: file there.map already exists",
        ("there.map", "READ"): "ROOT's own are its C++ heap, which only ROOT can map",
        ("no/where.map", "CREATE"): "SysError in <TMapFile::TMapFile>: file no/where.map can not "
        "be opened No such file or directory",
    }
    for (name, option), said in cases.items():
        none = ROOT.TMapFile.Create(name, option)
        expect(
            ((none.IsZombie(), none.IsWritable(), none.cd()), (True, False, False)),
            (none.GetSize(), 0x80000),
            (said in capfd.readouterr().err, True),
        )


def test_objects_that_no_longer_fit_end_the_program_as_roots_storage_exhausted_does(
    mapped, capfd
):
    small = ROOT.TMapFile.Create("small.map", "NEW", 1000)
    ROOT.TH1D("h", "h", 10000, 0, 1)
    with pytest.raises(SystemExit):
        small.Update()
    assert "Fatal in <TMapFile::Update>: storage exhausted: small.map" in capfd.readouterr().err
    small.Close()


def test_a_browser_is_given_each_object_and_the_heap_that_is_not_there_is_refused(mapped):
    ROOT.gROOT.cd()
    mapped.Add(ROOT.TNamed("a", "a"))
    mapped.Update()

    given = []

    class Browser:
        def Add(self, obj, name):
            given.append((obj.GetTitle(), name))

    mapped.Browse(Browser())
    assert given == [("a", "a")]
    for call in (
        mapped.GetMmallocDesc,
        lambda: mapped.OrgAddress(0),
        lambda: ROOT.TMapFile.WhichMapFile(0),
        lambda: ROOT.TMapFile.SetMapAddress(0),
    ):
        with pytest.raises(UnsupportedFeatureError, match="share objects with Add and Update"):
            call()


def test_a_producer_and_a_consumer_are_two_processes(mapped):
    """The tutorials' pair: one updates, and the other sees it, with no word between them."""
    h = ROOT.TH2F("h", "h", 4, 0, 1, 4, 0, 1)
    h.Fill(0.5, 0.5)
    mapped.Update()
    consume = (
        "import xrdroot.pyroot as ROOT; m = ROOT.TMapFile.Create('a.map'); m.ls();"
        "h = m.Get('h'); print(h.ClassName(), h.GetEntries(), h.GetBinContent(3, 3))"
    )
    found = subprocess.run(
        [sys.executable, "-c", consume], capture_output=True, text=True, timeout=100, check=True
    )
    assert found.stdout.splitlines()[-1] == "TH2F 1.0 1.0"
