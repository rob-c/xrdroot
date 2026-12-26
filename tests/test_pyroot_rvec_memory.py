"""An ``RVec`` made from a pointer and a count: that memory, until it grows past it."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.runtime import Cell
from xrdroot.pyroot import stl

ROOT.gInterpreter.Declare("""
struct RVecHeld { int x = 3; RVecHeld() = default; RVecHeld(int a) : x(a) {}
                  RVecHeld(const RVecHeld &o) : x(o.x) {} };
""")


def _pair():
    kind = ROOT.RVec(ROOT.RVecHeld)
    owner = kind(2)
    return owner, kind(owner.data(), owner.size())


def test_an_rvec_of_numbers_adopts_the_memory_it_is_pointed_at() -> None:
    owner = ROOT.RVecD([1, 2])
    lent = ROOT.RVecD(owner.data(), owner.size())
    lent[0] = 7
    assert owner[0] == 7
    lent.push_back(3)
    lent[0] = 8
    assert (owner[0], len(owner), len(lent)) == (7, 2, 3)


def test_an_rvec_of_another_number_than_the_memory_holds_is_a_copy_of_so_many() -> None:
    memory = np.array([1, 2, 3], dtype=np.int32)
    found = ROOT.RVecF(memory, 2)
    found[0] = 9
    assert list(found) == [9, 2]
    assert memory[0] == 1


def test_an_rvec_of_a_programs_own_class_adopts_until_it_grows() -> None:
    owner, lent = _pair()
    assert owner.value_type == "RVecHeld"
    assert type(owner).__cpp_name__ == "ROOT::VecOps::RVec<RVecHeld>"
    assert lent.data() is owner.data()
    assert repr(lent.data()) == repr(owner[0])
    lent[0].x = 9
    assert owner[0].x == 9
    lent.resize(3)
    assert repr(lent.data()) != repr(owner.data())
    assert [item.x for item in lent] == [9, 3, 3]
    assert len(owner) == 2


def test_an_rvec_of_objects_reports_and_keeps_its_inline_storage() -> None:
    kind = ROOT.RVec(ROOT.RVecHeld)
    small = kind([ROOT.RVecHeld(1)])
    assert (small.isSmall(), small.Owns()) == (True, True)
    grown = kind([ROOT.RVecHeld(number) for number in range(13)])
    assert grown.isSmall() is False
    assert ROOT.RVec("std::string")(["a"]).isSmall()
    assert ROOT.RVec("std::string")(["a"] * 49).isSmall() is False


def test_clearing_an_adopted_object_rvec_gives_the_memory_back() -> None:
    owner, lent = _pair()
    lent[0].x = 8
    lent.clear()
    assert (owner[0].x, len(owner)) == (8, 2)
    assert (len(lent), lent.Owns(), lent.isSmall()) == (0, True, True)
    owner.clear()
    assert len(owner) == 0
    grown = ROOT.RVec(ROOT.RVecHeld)([ROOT.RVecHeld(number) for number in range(13)])
    grown.clear()
    assert (len(grown), grown.isSmall()) == (0, False)


def test_std_swap_of_object_rvecs_moves_a_small_side_and_keeps_a_regular_one() -> None:
    kind = ROOT.RVec(ROOT.RVecHeld)
    one = kind([ROOT.RVecHeld(1)])
    other = kind([ROOT.RVecHeld(2), ROOT.RVecHeld(3)])
    one.std_swap(one)
    assert [item.x for item in one] == [1]
    one.std_swap(other)
    assert ([item.x for item in one], [item.x for item in other]) == ([2, 3], [1])
    assert one.isSmall() and other.isSmall()
    grown = kind([ROOT.RVecHeld(number) for number in range(13)])
    grown.std_swap(other)
    assert (grown.isSmall(), other.isSmall()) == (False, False)
    assert ([item.x for item in grown], len(other)) == ([1], 13)


@pytest.mark.parametrize(
    "grow",
    [lambda v: v.push_back(ROOT.RVecHeld(5)), lambda v: v.emplace_back(5),
     lambda v: v.insert(v.end(), ROOT.RVecHeld(5))],
)  # fmt: skip
def test_every_way_of_growing_leaves_the_lent_memory_as_it_was(grow) -> None:
    owner, lent = _pair()
    grow(lent)
    assert (len(owner), len(lent), lent[2].x) == (2, 3, 5)
    grow(lent)  # its own by now
    assert (len(owner), len(lent)) == (2, 4)


def test_fewer_objects_than_the_memory_holds_are_the_first_of_them() -> None:
    owner, _ = _pair()
    first = type(owner)(owner.data(), 1)
    assert len(first) == 1
    assert first[0] is owner[0]
    first.assign([ROOT.RVecHeld(4)])
    assert (first[0].x, owner[0].x) == (4, 3)


def test_the_memory_of_an_empty_rvec_of_objects_is_shown_as_no_pointer() -> None:
    kind = ROOT.RVec(ROOT.RVecHeld)
    assert repr(kind().data()) == "nullptr"
    assert [item.x for item in kind([ROOT.RVecHeld(1), ROOT.RVecHeld(2)])] == [1, 2]


def test_an_rvec_of_characters_is_numbers_not_the_text_one_shows_the_c_pointer_as() -> None:
    """``RVec<char> == RVec<char>`` compares elements.

    ``data()`` is text for a ``char`` vector, as C++'s ``char *`` is, but an ``RVec`` holds
    characters the way a vector of numbers does: ROOT compares two of them elementwise, so a
    translation of ``orig == copy`` over ``RVec<char>``s answers a vector of booleans rather
    than failing on ``np.equal(<U3, int8)``.
    """
    values, others = ROOT.RVec("char")([1, 2, 3]), ROOT.RVec("char")([1, 5, 3])
    assert [bool(one) for one in values == others] == [True, False, True]
    assert [bool(one) for one in values != others] == [False, True, False]
    assert [bool(one) for one in values == [1, 2, 3]] == [True, True, True]
    assert [bool(one) for one in values == "\x01\x02\x03"] == [True, True, True]


def test_a_vector_of_characters_is_written_as_the_numbers_it_holds(tmp_path) -> None:
    path = tmp_path / "chars.root"
    with ROOT.TFile(str(path), "RECREATE"):
        tree = ROOT.TTree("chars", "a char vector and an unsigned one")
        chars = ROOT.RVec["char"]([1, 2, 3])
        others = ROOT.RVec["unsigned char"]([4, 5, 6])
        tree.Branch("chars", chars)
        tree.Branch("others", others)
        tree.Fill()
        tree.Write()
    with ROOT.TFile.Open(str(path)) as handle:
        back = handle.Get("chars")
        chars = Cell(ROOT.RVec["char"]())
        others = Cell(ROOT.RVec["unsigned char"]())
        back.SetBranchAddress("chars", chars)
        back.SetBranchAddress("others", others)
        assert back.GetEntry(0) > 0
        assert chars.value.data() == "\x01\x02\x03"
        assert others.value.data() == "\x04\x05\x06"
        assert ROOT.VecOps.Sum(chars.value) == 6
        assert ROOT.VecOps.Sum(others.value) == 15


def test_a_character_rvec_name_does_not_turn_the_number_class_into_text() -> None:
    numeric = ROOT.RVec[np.dtype("int8")]
    characters = stl.class_for("ROOT::VecOps::RVec<char>")
    assert characters is ROOT.RVec["char"]
    assert characters is not numeric
    assert getattr(numeric, "chars", False) is False
    assert isinstance(numeric([1, 2]).data(), np.ndarray)
    assert stl.TEMPLATES["RVec"]["char"] is characters
    assert stl.TEMPLATES["RVec"][np.dtype("int8")] is numeric
    assert stl.class_for("ROOT::VecOps::RVec<double>") is ROOT.RVec["double"]


def test_a_vector_of_characters_is_shown_as_the_numbers_it_holds() -> None:
    values = ROOT.RVec("char")([65, 66, 67])
    assert str(values) == "{ 65, 66, 67 }"
    assert repr(values) == "<ROOT::VecOps::RVec<char> [65, 66, 67]>"
