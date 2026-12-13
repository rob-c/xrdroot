"""``TFileInfo`` and ``TFileCollection``, each answer as ROOT 6.40.04 gave it."""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT


@pytest.fixture
def two(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("s0.root", "s1.root"):
        Path(name).write_bytes(b"")
    return tmp_path


def test_a_file_is_known_by_the_urls_of_its_copies():
    info = ROOT.TFileInfo("s0.root", 7)
    assert info.GetTitle() == "TFileInfo" and len(info.GetName()) == 36
    assert info.GetUUID().AsString() == info.GetName() and info.GetSize() == 7
    assert info.GetCurrentUrl().GetUrl() == "file:s0.root"
    assert info.AddUrl("root://x//s0.root") and not info.AddUrl("s0.root")
    assert info.AddUrl("root://y//s0.root", True) and info.GetNUrls() == 3
    assert info.GetFirstUrl().GetUrl() == "root://y//s0.root"
    assert info.FindByUrl("root://x//s0.root") is not None


def test_the_copy_in_use_moves_on_and_stays_itself_when_one_is_put_in_front():
    info = ROOT.TFileInfo("s0.root")
    info.AddUrl("root://y//s0.root", True)
    assert info.NextUrl().GetUrl() == "file:s0.root"
    assert info.NextUrl() is None and info.GetCurrentUrl() is None
    info.ResetUrl()
    assert info.RemoveUrl("s0.root") and not info.RemoveUrl("s0.root")
    assert info.GetNUrls() == 1
    empty = ROOT.TFileInfo()
    assert empty.AddUrl("a.root", True) and empty.GetCurrentUrl().GetFile() == "a.root"


def test_a_file_keeps_its_checksum_its_size_and_what_is_said_of_it(capsys):
    checksum = "00112233445566778899aabbccddeeff"
    info = ROOT.TFileInfo("x.root", 5, None, checksum, ROOT.TNamed("m", ""))
    info.Print()
    assert capsys.readouterr().out == "file:x.root -|-|- 00112233445566778899aabbccddeeff\n"
    assert info.GetMD5() is not None and info.GetMetaDataList().GetSize() == 1
    bare = ROOT.TFileInfo()
    bare.SetSize(9)
    assert bare.GetSize() == 9 and bare.GetMetaDataList() is None and bare.GetFirstUrl() is None
    bare.Print()
    assert capsys.readouterr().out == "undef -|-|- md5-undef\n"


def test_a_file_printed_in_full_lists_its_copies(capsys):
    info = ROOT.TFileInfo("s0.root")
    info.Print("L")
    assert capsys.readouterr().out == (
        f"UUID: {info.GetName()}\nMD5:  undef\nSize: -1\nIndex: -1\n"
        " === URLs ===\n URL:  file:s0.root\n"
    )


def test_a_collection_takes_files_by_path_by_wildcard_and_from_another(two):
    files = ROOT.TFileCollection("cc", "tt")
    assert (files.GetName(), files.GetTitle(), files.GetNFiles()) == ("cc", "tt", 0)
    assert files.GetStagedPercentage() == 0.0
    assert files.Add("s*.root") == 2 and files.Add("./s0*.root") == 1
    assert [each.GetCurrentUrl().GetUrl() for each in files.GetList()] == [
        "file:./s0.root", "file:./s1.root", "file:./s0.root",
    ]  # fmt: skip
    assert files.Add("s?.root") == files.Add("no*.root") == files.Add("no.root") == 0
    assert files.Add(None) == 0
    other = ROOT.TFileCollection()
    assert other.Add(files) == 1 and other.GetNFiles() == 3
    assert other.GetList().ClassName() == "THashList"


def test_a_collection_counts_what_is_staged_and_how_large_it_is(two, capsys):
    files = ROOT.TFileCollection("cc", "tt")
    files.Add("s0.root")
    files.Add(ROOT.TFileInfo("s1.root", 5))
    assert files.Update() == 1 and files.GetTotalSize() == 5 and files.GetNStagedFiles() == 1
    line = ("TFileCollection cc - tt contains: 2 files with a size of 5 bytes, 50.0 % staged - "
            "default tree name: '(null)'\n")  # fmt: skip
    files.Print()
    assert capsys.readouterr().out == line
    files.Print("F")
    assert capsys.readouterr().out == (
        f"{line}The collection contains the following files:\n"
        "Collection name='THashList', class='THashList', size=2\n"
        " file:s0.root -|-|- md5-undef\n file:s1.root -|-|- md5-undef\n"
    )


def test_a_collection_drops_a_file_put_in_twice(two):
    files, info = ROOT.TFileCollection(), ROOT.TFileInfo("s0.root")
    for each in (info, ROOT.TFileInfo("s0.root"), info):  # two of that path, told apart by UUID
        files.Add(each)
    assert files.RemoveDuplicates() == 1 and files.GetNFiles() == 2
    assert next(iter(files.GetList())) is info


def test_a_collection_is_read_from_a_text_of_names(two):
    Path("list.txt").write_text("a.root\n\n b.root\nc.root\n")
    files = ROOT.TFileCollection("t", "", "list.txt")
    assert [each.GetCurrentUrl().GetFile() for each in files.GetList()] == [
        "a.root", "b.root", "c.root",
    ]  # fmt: skip
    assert ROOT.TFileCollection().AddFromFile("list.txt", 1, 2) == 1


@pytest.mark.parametrize(
    "given, url, whole",
    [
        ("./a/s0.root", "file:./a/s0.root", "file:./a/s0.root"),
        ("/x/y.root", "file:///x/y.root", "file:///x/y.root"),
        ("file:z.root", "file:z.root", "file:z.root"),
        ("root://h//a/b.root", "root://h//a/b.root", "root://h:1094//a/b.root"),
    ],
)
def test_a_url_is_spelled_as_root_spells_it(given, url, whole):
    assert ROOT.TUrl(given, True).GetUrl() == url
    assert ROOT.TUrl(given, True).GetUrl(True) == whole


def test_a_collection_says_the_tree_its_files_are_read_for_by_default(capsys):
    files = ROOT.TFileCollection("n", "t")
    assert files.GetDefaultTreeName() is None
    files.Print()
    files.SetDefaultTreeName("/T")
    assert files.GetDefaultTreeName() == "/T"
    files.Print()
    said = "TFileCollection n - t contains: 0 files with a size of 0 bytes, 0.0 % staged"
    assert capsys.readouterr().out.splitlines() == [
        f"{said} - default tree name: '(null)'", f"{said} - default tree name: '/T'"
    ]  # fmt: skip
