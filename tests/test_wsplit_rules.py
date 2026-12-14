"""The rules ``TBranchElement::Unroll`` splits an object by, one at a time, on classes made here.

:mod:`test_root_wsplit` holds the whole of a split to the bytes ROOT wrote; these are the
corners no donor reaches - a top branch named with a dot, a base with nothing in it, a member
ROOT writes whole, and each member this writer refuses to split, which leaves the object to be
written whole as it was before - and the pieces around the split: ``fBits`` read back with the
process's index after them, and a fixed array as ``Show`` prints one.
"""

from __future__ import annotations

import struct
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from xrdroot import UnsupportedFeatureError
from xrdroot.interp import _bit_words
from xrdroot.pyroot.trees.printing import _arrays
from xrdroot.wbranch import Described
from xrdroot.wcolumns import HeldCount
from xrdroot.wdeclared import Catalogue, Declaration, Field
from xrdroot.wdobjects import Clones, Instance
from xrdroot.writer import Record
from xrdroot.wsplit import SplitDeclared, _bare, _flat, _top_name, unrolled

TOBJECT = {"fBits": 0, "fUniqueID": 0}


def _class(name: str, *fields: tuple[Any, ...], bases: tuple[str, ...] = ("TObject",),
           comment: str = "") -> Declaration:  # fmt: skip
    """A class of the program's: each field its name, its type and any array lengths."""
    made = tuple(Field(field[0], field[1], comment, tuple(field[2:])) for field in fields)
    return Declaration(name, 1, False, bases, made, "TObject" in bases)


def _nodes(classes: list[Declaration], members: dict[str, Any], split: int = 99,
           name: str = "e") -> list[Any]:  # fmt: skip
    catalogue = Catalogue({one.name: one for one in classes})
    sample = Instance(classes[-1].name, {"TObject": TOBJECT, **members})
    found = unrolled(catalogue, sample, name, split)
    return [(node.name, node.btype, node.split) for node in _walked(found)]


def _walked(nodes: Any) -> list[Any]:
    return [one for node in nodes for one in (node, *_walked(node.children))]


@pytest.mark.parametrize(("top", "base", "member"), [
    ("e", "Base", "fX"),
    ("e.", "e.Base", "e.fX"),
    ("a.b", "a.b", "a.b.fX"),
])  # fmt: skip
def test_a_top_branch_names_its_members_as_unroll_does(top: str, base: str, member: str) -> None:
    base_element = ("TStreamerBase", "Base", "", 0, 0, 0, 0, (0,) * 5, "BASE", (1,))
    member_element = ("TStreamerBasicType", "fX", "", 3, 4, 0, 0, (0,) * 5, "int", ())
    assert (_top_name(top, base_element), _top_name(top, member_element)) == (base, member)


def test_a_base_holding_nothing_has_no_branch() -> None:
    empty = Declaration("Empty", 1, False, (), ())
    found = _nodes([empty, _class("Full", ("fX", "int"), bases=("Empty",))], {"fX": 1})
    assert found == [("fX", 0, 98)]


def test_an_object_member_under_the_top_is_a_branch_holding_its_members() -> None:
    inner = _class("Inner", ("fA", "int"), bases=())
    outer = _class("Outer", ("fIn", "Inner"), bases=())
    assert _nodes([inner, outer], {"fIn": Instance("Inner", {"fA": 1})}) == [
        ("fIn", 2, 98), ("fIn.fA", 0, 0)]


def test_members_root_writes_whole_are_one_branch_each() -> None:
    held = _class("Held", ("fV", "TVector3"), ("fArr", "int", 2), bases=())
    whole = _class("Whole", ("fH", "Held"), ("fS", "TString"), bases=())
    found = _nodes([held, whole, _class("Top", ("fW", "Whole"), bases=())], {}, split=3)
    assert found == [("fW", 2, 2), ("fW.fH.fV", 0, 0), ("fW.fH.fArr[2]", 0, 0),
                     ("fW.fS", 0, 0)]  # fmt: skip


def test_a_container_of_anything_but_objects_is_one_branch_of_split_level_nought() -> None:
    """As ``TBranchElement::Init`` leaves one whose value class is none, a string or another
    container, and one of pointers: measured on ROOT 6.40, at the top and in a member."""
    kinds = ("std::vector<int>", "std::vector<std::string>", "std::set<std::vector<int>>",
             "std::vector<TObject*>", "std::bitset<8>", "std::string")  # fmt: skip
    held = _class("Held", *((f"f{n}", kind) for n, kind in enumerate(kinds)), bases=())
    assert _nodes([held], {}) == [(f"f{n}", 0, 0) for n in range(len(kinds))]
    outer = _class("Outer", ("fIn", "Held"), bases=())
    assert _nodes([held, outer], {}) == [
        ("fIn", 2, 98), *((f"fIn.f{n}", 0, 0) for n in range(len(kinds)))]  # fmt: skip


def test_a_member_marked_unsplittable_is_written_whole() -> None:
    marked = _class("Marked", ("fS", "TString"), bases=(), comment="|| kept whole")
    assert _nodes([marked], {}) == [("fS", 0, 0)]


#: A class whose own member counts its array, which a branch per object would count twice over.
COUNTED = Declaration("Q", 1, False, ("TObject",), (
    Field("fN", "int", "", ()), Field("fX", "float*", "[fN]", ())), True)  # fmt: skip


@pytest.mark.parametrize(("classes", "members", "says"), [
    ([_class("I", ("fI", "int"), bases=()), _class("V", ("fV", "std::vector<I>"), bases=())],
     {}, "container of objects"),
    ([_class("W", ("fW", "std::map<int,double>"), bases=())], {}, "container of objects"),
    ([_class("A", ("fA", "TAttLine"), bases=())], {}, "TAttLine"),
    ([_class("C", ("fC", "TClonesArray*"), bases=())], {}, "holds no array"),
    ([_class("S", ("fS", "TString", 2)), _class("R", ("fR", "TClonesArray*"))],
     {"fR": Clones("S", "rs", [])}, "does not write"),
    ([_class("I", ("fI", "int"), bases=()), _class("D", ("fV", "std::list<I>"), bases=()),
      _class("E", ("fD", "D"), bases=())], {}, "container of objects"),
    ([_class("H", ("fV", "std::vector<int>")), _class("J", ("fH", "TClonesArray*"))],
     {"fH": Clones("H", "hs", [])}, "does not write"),
    ([_class("T", ("fX", "int"), bases=("TVector3",)), _class("U", ("fT", "TClonesArray*"))],
     {"fT": Clones("T", "ts", [])}, "does not write"),
    ([_class("K", ("fC", "TClonesArray"), bases=()), _class("L", ("fK", "K"), bases=())],
     {}, "holds no array"),
])  # fmt: skip
def test_a_member_this_writer_does_not_split_leaves_the_object_whole(
    classes: list[Declaration], members: dict[str, Any], says: str
) -> None:
    with pytest.raises(UnsupportedFeatureError, match=says):
        _nodes(classes, members)


def test_a_pointer_to_an_object_is_one_branch_and_an_array_counted_in_clones_another() -> None:
    """``split_event.C``'s ``fH`` and ``fHits.fValues``, as ROOT 6.40 wrote them."""
    assert _nodes([_class("P", ("fP", "TNamed*"), bases=())], {}) == [("fP", 0, 0)]
    found = _nodes([COUNTED, _class("Y", ("fQ", "TClonesArray*"))], {"fQ": Clones("Q", "qs", [])})
    assert found[-5:] == [("fQ", 3, 98), *((f"fQ.{one}", 31, 0) for one in
                                          ("fUniqueID", "fBits", "fN", "fX"))]  # fmt: skip


@pytest.mark.parametrize(("split", "title"), [(1, "tracks"), (2, "tracks (Q)"), (99, "tracks (Q)")])
def test_a_split_array_of_objects_is_described_with_the_class_it_holds(split, title) -> None:
    """``->array with all tracks (Track)``, as ROOT's ``Event.root`` says it: without it ROOT,
    reading with no dictionary, makes an array of no class and crashes on the first entry."""
    classes = [_class("Q", ("fX", "float")),
               _class("Y", ("fQ", "TClonesArray*"), comment="tracks"),
               _class("Z", ("fQ", "TClonesArray*"), comment="holds (Q) already")]  # fmt: skip
    catalogue = Catalogue({one.name: one for one in classes})
    described = []
    for name in ("Y", "Z"):
        checksum, version, elements = catalogue.info(name)
        sample = Instance(name, {"TObject": TOBJECT, "fQ": Clones("Q", "qs", [])})
        nodes = unrolled(catalogue, sample, "e", split)
        one = Described(name, version, checksum, elements)
        described += SplitDeclared(name, checksum, version, nodes, catalogue, (one,)).declared()
    assert [one.described[1][2] for one in described] == [title, "holds (Q) already"]
    assert [one.described[0][2] for one in described] == ["Basic ROOT object"] * 2


def test_a_record_of_roots_streams_its_tobject_without_the_memory_bits() -> None:
    held = Record("TRefArray", {"TObject": {"fBits": 0x03000010, "fUniqueID": 0}, "fUIDs": []})
    assert _bare(held).members["TObject"]["fBits"] == 0x10
    assert _bare({"fX": 1}) == {"fX": 1} and _flat(None) == []


def test_a_referenced_objects_bits_name_process_nought_with_nothing_to_ask() -> None:
    spec = SplitDeclared("C", 0, 1, (), Catalogue({}))
    assert spec.bits({"fBits": 0x10, "fUniqueID": 4}) == struct.pack(">IH", 0x10, 0)


@pytest.mark.parametrize("words", [[0, 8], [0x10, 0x18], [0x10, 0, 0x10]])
def test_split_bits_are_read_with_and_without_a_process_index(words: list[int]) -> None:
    raw = b"".join(struct.pack(">IH", word, 0) if word & 0x10 else struct.pack(">I", word)
                   for word in words)  # fmt: skip
    assert _bit_words(raw).tolist() == words


def test_a_count_held_in_a_class_packs_one_number_with_no_table() -> None:
    column = HeldCount("n", 32000)
    assert column.pack(3) == b"\x00\x00\x00\x03" and column.entry_offset_len == 0


def test_a_long_fixed_array_breaks_its_line_as_printcr_does() -> None:
    leaf = SimpleNamespace(typename="Short_t", size=12)
    text = _arrays(leaf, np.arange(12))
    assert text.startswith("0 , 1 , ") and "9 , \n" + " " * 20 + "10 , 11 \n" in text


def test_a_base_holding_nothing_under_a_base_has_no_branch_either() -> None:
    empty = Declaration("Hollow", 1, False, (), ())
    middle = _class("Middle", ("fX", "int"), bases=("Hollow",))
    found = _nodes([empty, middle, _class("Over", ("fY", "int"), bases=("Middle",))], {})
    assert found == [("Middle", 1, 98), ("fX", 0, 0), ("fY", 0, 98)]


def test_an_object_root_cannot_split_deep_down_is_written_whole() -> None:
    held = _class("Deeper", ("fV", "TVector3"), bases=())
    found = _nodes([held, _class("Shell", ("fD", "Deeper"), bases=())], {})
    assert found == [("fD", 2, 98), ("fD.fV", 0, 0)]
