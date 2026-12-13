"""A bare name that several of a tree's friends have: whose column it is.

ROOT 6.40.04's ``GetBranch`` asks the friends in the order they were added and stops at the
first, for ``Draw``, for a data frame and for ``tree.z`` alike.
"""

from __future__ import annotations

import array
from pathlib import Path
from typing import Any

import pytest

import xrdroot
import xrdroot.pyroot as ROOT

DATA = Path(__file__).parent / "data"


def _filled(path: Path, name: str, columns: dict[str, int]) -> Any:
    """A tree of two entries read from a file of its own, every value of a column the same."""
    file = ROOT.TFile(str(path / f"{name}.root"), "RECREATE")
    tree = ROOT.TTree(name, name)
    held = {column: array.array("i", [value]) for column, value in columns.items()}
    for column, value in held.items():
        tree.Branch(column, value, f"{column}/I")
    tree.Fill()
    tree.Fill()
    tree.Write()
    file.Close()
    file = ROOT.TFile(str(path / f"{name}.root"))
    found = file.Get(name)
    found._kept = file  # open for as long as the tree is
    return found


def test_a_bare_name_two_friends_have_is_the_first_one_s_as_it_is_to_root(tmp_path: Path) -> None:
    """``GetBranch`` asks the friends in the order they were added, and so does all that reads."""
    main, first, second = (
        _filled(tmp_path, "main", {"x": 1}),
        _filled(tmp_path, "first", {"z": 4}),
        _filled(tmp_path, "second", {"z": 3, "y": 2}),
    )
    main.AddFriend(first)
    main.AddFriend(second)
    main.GetEntry(0)
    assert (main.z, main.y) == (4, 2)
    assert main.Draw("z", "", "goff") == 2 and main.GetV1()[0] == 4
    assert main.Draw("second.z", "", "goff") == 2 and main.GetV1()[0] == 3
    assert ROOT.RDataFrame(main).Max("z").GetValue() == 4
    with pytest.raises(AttributeError):
        _ = main.nowhere


def test_a_bare_name_two_friends_have_is_still_refused_where_no_root_program_reads() -> None:
    """The plain reader says the name is shared, and draws whatever does not ask for it."""
    with (
        xrdroot.open_root(str(DATA / "join1.root")) as one,
        xrdroot.open_root(str(DATA / "join2.root")) as two,
        xrdroot.open_root(str(DATA / "join4.root")) as four,
    ):
        tree = one["j1"]
        tree.add_friend(two["j2"])
        tree.add_friend(four["j42"])
        with pytest.raises(KeyError, match="'b22' is a branch of 2 friends"):
            tree["b22"]
        assert len(tree.draw("j2.b20").values()) > 0
