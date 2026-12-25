"""``TClonesArray::AbsorbObjects``: another array's objects taken over, as ROOT takes them.

``roottest``'s ``root/collection/execTClonesArrayAbsorb`` is the contract: twenty objects in
one array and twenty in another, absorbed all at once leaves forty in the target and none in
the source, and a target cleared and filled again from a second array holds its twenty.
ROOT declares this twice: ``AbsorbObjects(tc)`` takes every object the other array holds and
``AbsorbObjects(tc, idx1, idx2)`` the inclusive range of the two indices, the second being the
*last* object taken and not a count. A last index before the first is refused rather than read
as "to the end", which is why the range spelling of the whole of an array is ``0`` to
``GetEntriesFast()-1``.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError


def filled(prefix: str, count: int) -> ROOT.TClonesArray:
    """An array of ``count`` named objects, each named for the array and slot it came from."""
    made = ROOT.TClonesArray("TNamed", count)
    for index in range(count):
        made.ConstructedAt(index).SetName(f"{prefix}{index}")
    return made


def names(collection: ROOT.TCollection) -> list[str]:
    return [obj.GetName() for obj in collection]


def test_absorbing_an_array_takes_its_objects_and_leaves_it_empty():
    target, source = filled("a", 20), filled("b", 20)
    target.AbsorbObjects(source)
    expect = [f"a{at}" for at in range(20)] + [f"b{at}" for at in range(20)]
    assert (target.GetEntriesFast(), source.GetEntriesFast()) == (40, 0)
    assert names(target) == expect


def test_a_cleared_array_absorbing_a_whole_array_again_holds_those_objects_alone():
    """``execTClonesArrayAbsorb`` clears the target between its two absorptions; the whole of
    an array is slots ``0`` to ``GetEntriesFast()-1``, ROOT's last index included."""
    target, source = filled("a", 20), filled("b", 20)
    target.Clear()
    target.AbsorbObjects(source, 0, source.GetEntriesFast() - 1)
    assert (target.GetEntriesFast(), source.GetEntriesFast()) == (20, 0)
    assert names(target) == [f"b{at}" for at in range(20)]


def test_a_range_of_an_array_is_taken_and_the_rest_of_it_closes_up():
    target, source = filled("a", 2), filled("b", 5)
    target.AbsorbObjects(source, 1, 2)
    assert names(target) == ["a0", "a1", "b1", "b2"]
    assert names(source) == ["b0", "b3", "b4"]
    # ROOT does not give the room back, only the objects that went from it.
    assert source.GetSize() == 5


def test_the_objects_a_source_keeps_are_the_ones_its_slots_ask_for_again():
    """A cleared array hands back the objects it kept for its slots, so the ones that moved
    down have to be kept for the slots they moved to."""
    target, source = filled("a", 2), filled("b", 5)
    target.AbsorbObjects(source, 1, 2)
    source.Clear()
    assert [source.ConstructedAt(at).GetName() for at in range(3)] == ["b0", "b3", "b4"]


def test_absorbing_nothing_or_itself_leaves_both_arrays_as_they_were():
    alone = filled("a", 2)
    alone.AbsorbObjects(None)
    alone.AbsorbObjects(alone)
    assert names(alone) == ["a0", "a1"]


@pytest.mark.parametrize(
    ("idx1", "idx2", "said"),
    [
        (0, 9, "range is not valid: idx2 out of bounds"),
        (3, 2, "range is not valid: idx1>idx2"),
        (0, -1, "range is not valid: idx1>idx2"),
    ],
)
def test_a_range_that_is_not_one_of_the_slots_is_refused(capfd, idx1, idx2, said):
    """ROOT refuses a range that is not there and takes nothing, rather than reading the
    indices as Python would read them."""
    target, source = filled("a", 2), filled("b", 5)
    target.AbsorbObjects(source, idx1, idx2)
    assert f"Error in <TClonesArray::AbsorbObjects>: {said}" in capfd.readouterr().err
    assert (names(target), names(source)) == (["a0", "a1"], [f"b{at}" for at in range(5)])


def test_an_array_absorbing_an_empty_one_takes_nothing_and_says_nothing(capfd):
    """An array with no slots has no range to be wrong about, so ROOT is quiet about every
    spelling of one and takes nothing."""
    target, empty = filled("a", 2), filled("b", 0)
    target.AbsorbObjects(empty)
    target.AbsorbObjects(empty, 0, 0)
    target.AbsorbObjects(empty, 2, 1)
    assert capfd.readouterr().err == ""
    assert (names(target), names(empty)) == (["a0", "a1"], [])


def test_one_index_alone_is_refused_because_root_declares_no_such_call():
    """A range of one index would have to be read as everything from there on, which no ROOT
    call does, so the objects stay where they are rather than being taken on a guess."""
    target, source = filled("a", 2), filled("b", 5)
    with pytest.raises(UnsupportedFeatureError, match="one index alone"):
        target.AbsorbObjects(source, 1)
    assert (names(target), names(source)) == (["a0", "a1"], [f"b{at}" for at in range(5)])


def test_an_index_before_the_array_says_what_root_says_and_takes_nothing(capfd):
    """ROOT checks neither end for a first index before the array - it prints its operator[]
    error and then reads what is there - so the same error is said and nothing is taken."""
    target, source = filled("a", 2), filled("b", 5)
    target.AbsorbObjects(source, -1, 2)
    err = capfd.readouterr().err
    assert "Error in <TObjArray::operator[]>: index -1 out of bounds (size: 5)" in err
    assert (names(target), names(source)) == (["a0", "a1"], [f"b{at}" for at in range(5)])
