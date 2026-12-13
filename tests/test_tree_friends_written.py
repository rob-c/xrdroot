"""Trees with no branches, and trees with friends, written as ROOT 6.40.04 writes them.

``friends-6.40.root`` is what ROOT wrote from ``friends_donor.C``; the same macro run here has
to leave the same bytes, since a ``TFriendElement`` a byte short is one ROOT complains of, and
reads past.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cint import run

DATA = Path(__file__).parent / "data"


def _payload(path: Path, name: str) -> bytes:
    with xrdroot.open_root(str(path)) as file:
        return bytes(file.key(name).payload(file._source))


def _described(path: Path, classname: str) -> list[str]:
    """The members of a class, and what each is, as the file describes it."""
    with xrdroot.open_root(str(path)) as file:
        members = file._source.streamers()[classname]
        return [f"{name} {member.typename}" for name, member in members.items()]


@pytest.fixture
def written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Where ROOT's macro was run here."""
    monkeypatch.chdir(tmp_path)
    run(str(DATA / "friends_donor.C"))
    return tmp_path


@pytest.mark.parametrize("name", ["empty", "filled", "parent"])
def test_the_tree_is_written_byte_for_byte_as_root_writes_it(written: Path, name: str) -> None:
    ours = _payload(written / "friends-6.40.root", name)
    assert ours == _payload(DATA / "friends-6.40.root", name)


def test_a_file_describes_what_a_friend_is_as_soon_as_a_tree_in_it_has_one(written: Path) -> None:
    ours, roots = (
        _described(each / "friends-6.40.root", "TFriendElement") for each in (written, DATA)
    )
    assert ours == roots == ["TNamed BASE", "fTreeName TString", "fOwnFile bool"]
    with xrdroot.open_root(str(written / "friends-weights.root")) as file:
        assert "TFriendElement" not in file._source.streamers()


def test_a_friend_s_columns_are_found_again_from_what_was_written(written: Path) -> None:
    with xrdroot.open_root(str(written / "friends-6.40.root")) as file:
        tree = file["parent"]
        assert list(tree.friends) == ["beside", "ext", "al", "given"]
        assert tree["beside.x"].array().tolist() == [42, 42]
        assert tree["given.w"].array().tolist() == [7, 7]


def test_a_tree_of_no_branches_is_written_by_itself_and_with_its_file(tmp_path: Path) -> None:
    file = ROOT.TFile(str(tmp_path / "empty.root"), "RECREATE")
    tree = ROOT.TTree("empty", "nothing in it")
    tree.Fill()
    assert (tree.Write() > 0, tree.Write("other") > 0, file.Write() > 0) == (True, True, True)
    file.Close()
    file = ROOT.TFile(str(tmp_path / "empty.root"))
    assert [(key.GetName(), key.GetCycle()) for key in file.GetListOfKeys()] == [
        ("empty", 2), ("empty", 1), ("other", 1),
    ]  # fmt: skip
    assert file.Get("empty").GetEntries() == 1
    file.Close()


def test_a_tree_of_no_branches_and_no_file_is_written_where_the_program_is(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ROOT.gROOT.cd()
    tree = ROOT.TTree("mem", "in memory")
    assert tree.Write() == 0
    assert "is not associated with a file. The object (mem) has not" in capsys.readouterr().err
    file = ROOT.TFile(str(tmp_path / "there.root"), "RECREATE")
    assert tree.Write() > 0
    assert [key.GetName() for key in file.GetListOfKeys()] == ["mem"]
    file.Close()
