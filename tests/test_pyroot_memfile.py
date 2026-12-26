"""``TMemFile``: a ROOT file in memory; and a tree moved between directories."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


def test_a_memory_file_is_written_read_back_from_its_bytes_and_never_touches_disk(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    made = ROOT.TMemFile("scratch.root", "RECREATE")
    histogram = ROOT.TH1D("h", "h", 4, 0, 1)
    histogram.Fill(0.5)
    histogram.Write()
    made.Close()
    data = bytearray(made.GetSize())
    assert made.CopyTo(data) == len(data) > 0
    again = ROOT.TMemFile("again.root", data, len(data))
    assert not again.IsZombie() and again.Get("h").GetEntries() == 1
    assert ROOT.TMemFile("whole.root", bytes(data)).Get("h").GetEntries() == 1
    assert not list(tmp_path.iterdir())


def test_a_memory_file_is_put_in_a_message_and_opened_where_it_lies_in_one():
    """``treeClient.C`` and ``fastMergeServer.C``: the file's bytes after the words before them."""
    made = ROOT.TMemFile("sent.root", "RECREATE")
    histogram = ROOT.TH1D("h", "h", 4, 0, 1)
    histogram.Fill(0.5)
    made.Write()
    message = ROOT.TMessage(ROOT.kMESS_ANY)
    message.WriteTString(made.GetName())
    message.WriteLong64(made.GetEND())
    assert made.CopyTo(message) == made.GetEND()
    back = ROOT.TMessage._received(message.Buffer()[4:])
    assert (str(back.ReadTString()), back.ReadLong64()) == ("sent.root", made.GetEND())
    there = ROOT.TMemFile("there.root", back.Buffer() + back.Length(), made.GetEND())
    assert there.Get("h").GetEntries() == 1


def test_a_memory_file_with_nothing_to_read_is_a_zombie(capfd):
    assert ROOT.TMemFile("empty.root", "READ").IsZombie()
    assert "no buffer to read empty.root" in capfd.readouterr().err


def test_a_tree_set_to_no_directory_leaves_the_file_it_was_in_and_can_move_to_another():
    first = ROOT.TMemFile("first.root", "RECREATE")
    tree = ROOT.TTree("t", "t")
    assert tree.GetDirectory() is first and first.GetList().Contains(tree)
    tree.SetDirectory(ROOT.nullptr)
    assert tree.GetDirectory() is None and not first.GetList().Contains(tree)
    first.Close()
    second = ROOT.TMemFile("second.root", "RECREATE")
    tree.SetDirectory(second)
    assert tree.GetDirectory() is second and second.GetList().Contains(tree)
    second.Close()


def test_a_tree_given_a_directory_with_no_list_of_its_own_is_written_there_still():
    class Bare:
        """A directory to write into that keeps no list of what it holds."""

    tree = ROOT.TTree("t", "t")
    tree.SetDirectory(None)
    bare = Bare()
    tree.SetDirectory(bare)
    assert tree.GetDirectory() is bare
    tree.SetDirectory(0)
    assert tree.GetDirectory() is None


def test_a_leaf_list_over_a_macros_struct_takes_its_members_in_order_whatever_their_names(
    tmp_path,
):
    ROOT.gInterpreter.Declare("struct LeafPair { int first; int second; };")
    ROOT.gInterpreter.Declare("struct LeafOne { int only; };")
    pair, named = ROOT.LeafPair(), ROOT.LeafPair()
    path = str(tmp_path / "pairs.root")
    made = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.Branch("pair", pair, "a/I:b/I")
    tree.Branch("named", named, "first/I:second/I")
    with pytest.raises(TypeError, match="LeafOne"):
        tree.Branch("long", ROOT.LeafOne(), "x/I:y/I")
    pair.first, pair.second, named.second = 3, 4, 5
    tree.Fill()
    made.Write()
    made.Close()
    with ROOT.TFile(path) as read:
        back = read.Get("t")
        back.GetEntry(0)
        assert [back.a, back.b, back.second] == [3, 4, 5]


def test_the_address_of_a_member_is_a_place_a_tree_reads_it_from(tmp_path):
    ROOT.gInterpreter.Declare("struct AddressedPair { int first; int second; };")
    pair = ROOT.AddressedPair()
    assert ROOT.addressof(pair) == id(pair)
    place = ROOT.addressof(pair, "second")
    place.value = 9
    assert pair.second == 9
    path = str(tmp_path / "addressed.root")
    made = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("t", "t")
    tree.Branch("second", place, "second/I")
    tree.Fill()
    made.Write()
    made.Close()
    with ROOT.TFile(path) as read:
        back = read.Get("t")
        back.GetEntry(0)
        assert back.second == 9


def test_a_memory_files_nested_directories_report_the_seek_positions_root_writes():
    """Oracle ``TMemFile("subdirTest10352.root")``: the top directory is at 100, ``dir-1``
    at 239 with parent 100, and ``dir-11`` at 348 with parent 239 - on the way out and on
    the way back in."""
    made = ROOT.TMemFile("subdirTest10352.root", "RECREATE")
    first = made.mkdir("dir-1")
    first.cd()
    second = first.mkdir("dir-11")
    second.cd()
    made.Write()
    assert (made.GetSeekDir(), made.GetSeekParent()) == (100, 0)
    assert (first.GetSeekDir(), first.GetSeekParent()) == (239, 100)
    assert (second.GetSeekDir(), second.GetSeekParent()) == (348, 239)
    made.Close()
    data = bytearray(made.GetSize())
    assert made.CopyTo(data) == len(data)
    again = ROOT.TMemFile("again.root", data, len(data))
    assert (again.GetSeekDir(), again.GetSeekParent()) == (100, 0)
    back_first = again.Get("dir-1")
    back_second = back_first.Get("dir-11")
    assert (back_first.GetSeekDir(), back_first.GetSeekParent()) == (239, 100)
    assert (back_second.GetSeekDir(), back_second.GetSeekParent()) == (348, 239)
    again.Close()


def test_a_directory_missing_from_its_mothers_keys_reports_no_seek_position():
    made = ROOT.TMemFile("two_dirs.root", "RECREATE")
    made.mkdir("a")
    made.mkdir("b")
    made.Write()
    made.Close()
    data = bytearray(made.GetSize())
    assert made.CopyTo(data) == len(data)
    again = ROOT.TMemFile("again.root", data, len(data))
    read = again.Get("b")
    seeks = {key.GetName(): key.GetSeekKey() for key in again.GetListOfKeys()}
    assert (read.GetSeekDir(), read.GetSeekParent()) == (seeks["b"], 100)
    orphan = ROOT.TDirectoryFile("orphan", "orphan")
    assert (orphan.GetSeekDir(), orphan.GetSeekParent()) == (0, 0)
    ghost = ROOT.TDirectoryFile("ghost", "", "", again)
    assert (ghost.GetSeekDir(), ghost.GetSeekParent()) == (0, 0)
    again.Close()


def test_a_memory_files_top_key_says_TMemFile_and_is_named_for_the_file():
    """Oracle bytes of the same ``TMemFile``: its own key is class ``TMemFile`` with the
    file's name and an empty title, where a disk ``TFile`` says ``TFile`` and ``<file>``."""
    from xrdroot.buffer import Buffer
    from xrdroot.file import Key
    from xrdroot.writer import BEGIN

    made = ROOT.TMemFile("subdirTest10352.root", "RECREATE")
    first = made.mkdir("dir-1")
    first.cd()
    first.mkdir("dir-11")
    made.Write()
    made.Close()
    data = bytearray(made.GetSize())
    assert made.CopyTo(data) == len(data)
    top = Key(Buffer(bytes(data[BEGIN:])))
    assert (top.classname, top.name, top.title) == (
        "TMemFile",
        "subdirTest10352.root",
        "",
    )
