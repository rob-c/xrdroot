"""A branch's file: ``TBranch::SetFile``/``GetFile``, a tree moving with its file, and ``Save``.

ROOT keeps two pieces of state on a branch: ``fDirectory``, the file it was handed, and
``fFileName``, a name beside the tree's. ``SetFile(TFile*)`` empties the name when the file
*is* the tree's own, ``SetFile(const char*)`` keeps only the name, and ``GetFile(mode)``
finds the file in ``gROOT``'s list or opens it - ``mode`` 1 creating it, which is how a
branch's first basket makes its file appear. A tree moved with ``SetDirectory`` hands every
branch its new file, and ``TDirectoryFile::Save`` makes what a file holds part of it, which
is what lets ``runseparate.C`` save the file a single branch was written apart into.
"""

from __future__ import annotations

import pathlib
from typing import Any

import numpy as np
import pytest

from xrdroot.pyroot import ROOT


def _filled(*, apart: str | None = None) -> tuple[Any, Any, Any]:
    """A tree of two entries in ``tree.root``, one branch's baskets in ``apart`` if given."""
    file = ROOT.TFile("tree.root", "RECREATE")
    tree = ROOT.TTree("T", "T")
    i = np.zeros(1, "i")
    f = np.zeros(1, "f")
    tree.Branch("i", i, "i/I")
    branch = tree.Branch("f", f, "f/F")
    if apart is not None:
        branch.SetFile(apart)
    for value in (3, 7):
        i[0], f[0] = value, value * 2.0
        tree.Fill()
    return file, tree, branch


def test_a_branch_finds_its_file_in_the_list_or_opens_the_name_it_was_given(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """ROOT's ``GetFile(0)`` on a name whose file is not there prints the error ``TFile``
    prints and answers nothing; ``GetFile(1)`` makes the file, which then joins ``gROOT``."""
    monkeypatch.chdir(tmp_path)
    file, _, branch = _filled()
    assert branch.GetFile() is file  # no name of its own: the tree's file
    branch.SetFile("side.root")
    assert branch.GetFile(0) is None
    assert "file %s does not exist" % (tmp_path / "side.root") in capsys.readouterr().err
    opened = branch.GetFile(1)
    assert opened.GetName() == "side.root"
    assert ROOT.gROOT.GetListOfFiles().FindObject("side.root") is opened
    assert branch.GetFile() is opened  # found in the list rather than opened again
    file.Close()


def test_a_tree_moved_to_a_file_hands_its_branches_that_one_and_empties_the_name_it_was(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``TTree::SetDirectory`` is ROOT's last word on where a branch's baskets go: a branch
    whose own file *was* the tree's loses the name, and one handed another keeps the file."""
    monkeypatch.chdir(tmp_path)
    file, tree, branch = _filled()
    branch.SetFile("tree.root")  # the name of the tree's own file, which is still a name
    assert branch.GetFileName() == "tree.root"
    tree.SetDirectory(file)  # handed the file that *is* the tree's, so the name goes
    assert (branch.GetFileName(), branch.GetFile() is file) == ("", True)
    there = ROOT.TFile("there.root", "RECREATE")
    tree.SetDirectory(there)
    assert (branch.GetFileName(), branch.GetFile() is there) == ("", True)
    assert ROOT.gROOT.GetListOfFiles().FindObject("there.root") is there
    for held in (file, there):
        held.Close()


def test_a_tree_moved_into_a_memory_directory_hands_its_branches_that_directory(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory in memory is no file, so the branch keeps its name and is handed the
    directory itself - ROOT's ``SetFile`` of the tree's own, which for memory is not a file."""
    monkeypatch.chdir(tmp_path)
    file, tree, branch = _filled()
    inside = ROOT.TDirectory("sub", "sub")
    assert inside.GetFile() is None
    tree.SetDirectory(inside)
    assert tree.GetDirectory() is inside
    assert (branch.GetFileName(), branch.GetFile() is inside) == ("", True)
    file.Close()


def test_a_written_tree_leaves_the_file_of_a_branch_apart_open_and_in_the_list(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``runseparate.C`` writes a tree whose ``f`` branch goes to ``branch.root``, then finds
    that file in ``gROOT``'s list and saves it: the writer closes it, so ``Write`` puts it
    back the way ``TBranch::GetFile(1)`` would have left it."""
    monkeypatch.chdir(tmp_path)
    file, tree, branch = _filled(apart="branch.root")
    tree.Write()
    found = ROOT.gROOT.GetListOfFiles().FindObject("branch.root")
    assert found is not None and found.GetName() == "branch.root"
    assert branch.GetFile() is found
    found.Save()  # what runseparate.C does: nothing to add, and nothing said
    found.Close()
    file.Close()
    assert not found.IsOpen()
    assert sorted(one.name for one in pathlib.Path().iterdir()) == ["branch.root", "tree.root"]


def test_a_writable_file_saved_holds_what_was_written_to_it_and_says_nothing(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``TDirectoryFile::Save`` writes the directory's key list and header - a file whose
    header is not yet written is readable once saved - and a file opened to read is not
    written at all. Nothing is made twice: ROOT's ``SaveSelf`` writes keys, not the list of
    objects in memory, so a tree never ``Write``n is not one."""
    monkeypatch.chdir(tmp_path)
    file = ROOT.TFile("saved.root", "RECREATE")
    tree = ROOT.TTree("T", "T")
    n = np.zeros(1, "i")
    tree.Branch("n", n, "n/I")
    n[0] = 1
    tree.Fill()
    tree.Write()
    file.Save()
    assert capsys.readouterr().err == ""
    with ROOT.TFile("saved.root", "READ") as read:
        assert read.Get("T").GetEntries() == 1
        read.Save()  # a file opened to read is not written
        assert read.GetListOfKeys().FindObject("T") is not None
    file.Close()


def test_a_clone_of_a_tree_with_a_reference_table_carries_one_too() -> None:
    """ROOT's clone takes the source's ``fBranchRef``, so a clone of a tree made with
    ``BranchRef`` has a ``TBranchRef`` whose file follows the clone's own."""
    source = ROOT.TTree("S", "S")
    n = np.zeros(1, "i")
    source.Branch("n", n, "n/I")
    source.BranchRef()
    clone = source.CloneTree(0)
    ref = clone.GetBranchRef()
    assert ref is not None and ref.GetName() == "TRefTable"
    plain = ROOT.TTree("P", "P").CloneTree(0)
    assert plain.GetBranchRef() is None
