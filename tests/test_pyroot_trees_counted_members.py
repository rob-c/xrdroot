"""Arrays a class's own members count - ``Float_t *fX; //[fN]`` - split into branches as ROOT
splits them.

``tests/data/counted-members-6.40.root`` is what ROOT 6.40.04 wrote with the macro beside it.
The same macro run here must leave the same branches and leaves, and the same bytes in every
basket; and ROOT's file must read back as ROOT's own ``Scan`` printed it.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.wcolumns import CounterColumn
from xrdroot.wdeclared import Catalogue, Declaration, Field
from xrdroot.wdobjects import _Writer
from xrdroot.writer import HAS_RANGE, WBuffer, _element_bits

DATA = Path(__file__).parent / "data"
DONOR = DATA / "counted-members-6.40.root"


@pytest.fixture
def written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    run_source((DATA / "counted_members.C").read_text(), "counted_members.C", ("ours.root",))
    return tmp_path / "ours.root"


def _told(source: Any, record: Any) -> list[Any]:
    """Everything a branch's record says, its baskets' bytes, and the same of those under it."""
    leaves = [(leaf.classname, leaf.name, leaf.title, leaf.length, leaf.etype, leaf.unsigned,
               leaf.ltype, leaf.count and leaf.count.name) for leaf in record.leaves]  # fmt: skip
    baskets = [source.read(seek, size) for seek, size in
               zip(record.basket_seek, record.basket_bytes, strict=True) if seek]  # fmt: skip
    own = (record.name, record.title, record.classname, record.split, record.element, leaves,
           [_unkeyed(basket) for basket in baskets])  # fmt: skip
    return [own, *(told for child in record.branches for told in _told(source, child))]


def _unkeyed(basket: bytes) -> bytes:
    """A basket without its key, which says when it was written."""
    return basket[int.from_bytes(basket[14:16], "big") :]


def _trees(path: Path) -> list[list[Any]]:
    with xrdroot.open_root(path) as file:
        return [[told for record in file[name].records for told in _told(file._source, record)]
                for name in ("t0", "t1", "t2")]  # fmt: skip


def test_counted_members_are_split_into_the_branches_root_makes(written: Path) -> None:
    for ours, roots in zip(_trees(written), _trees(DONOR), strict=True):
        assert [told[0] for told in ours] == [told[0] for told in roots]
        assert ours == roots


def test_a_counted_array_is_read_from_roots_file_as_root_reads_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    file = ROOT.TFile.Open(str(DONOR))
    file.Get("t0").Scan("n:s:p:in.dd:w", "", "", 3)
    lines = [line.replace(" ", "") for line in capsys.readouterr().out.splitlines()]
    assert lines[3:8] == [
        "*0*0*0****1.0009765*",
        "*0*1*0****2.5*",
        "*1*0*1*10*1.0009765*0*1.0009765*",
        "*1*1*1***0.125*2.5*",
        "*2*0*2*20*1.9995117*0*1.0009765*",
    ]
    leaves = {leaf.GetName(): leaf for leaf in file.Get("t0").GetListOfLeaves()}
    assert leaves["p"].GetTypeName() == "Double32_t"
    assert leaves["de.e[c]"].GetTypeName() == "UInt_t"
    assert leaves["s"].GetLeafCount().GetName() == "n"
    assert leaves["de.e[c]"].GetLenStatic() == -1, "ROOT never finds the counter of its name"


def test_a_tree_being_filled_types_a_counted_leaf_and_names_its_counter(written: Path) -> None:
    tree = ROOT.TTree("filling", "")
    tree.Branch("o", DECLARED["Outer"]())
    leaves = {leaf.GetName(): leaf for leaf in tree.GetListOfLeaves()}
    assert leaves["s"].GetTypeName() == "Short_t"
    assert leaves["s"].GetLeafCount().GetName() == "n"
    assert leaves["last"].GetLeafCount() is None


def test_a_packed_arrays_range_is_flagged_for_root_to_read() -> None:
    assert _element_bits("TStreamerBasicPointer", 49, "[n][0,10,12]", ()) == HAS_RANGE
    assert _element_bits("TStreamerBasicType", 29, "[0,10,12]", ()) == HAS_RANGE
    assert _element_bits("TStreamerBasicPointer", 49, "[n]", ()) == 0
    assert _element_bits("TStreamerBasicPointer", 48, "[n][0,10,12]", ()) == 0


def test_a_counter_keeps_the_most_it_counted() -> None:
    column = CounterColumn("fN", 6, "", 32000)
    column.keep(*column.pack_many([2, 5, 1]))
    column.keep(*column.pack_many([4]))
    assert column.maximum == 5


#: An array counted by a member of its class's base, in an object split under a bare name,
#: under one with a dot, to its first level alone, and not at all.
BASED = r"""
#include "TFile.h"
#include "TTree.h"
class N { public: Int_t fN = 0; };
class X : public N { public: Float_t *fX = nullptr; //[fN]
 Int_t after = 4; };
void based() {
   TFile f("based.root", "recreate");
   X *x = new X;
   x->fX = new Float_t[4]{1, 2, 3, 4};
   const char *names[4] = {"x", "y.", "z", "v"};
   for (int w = 0; w < 4; w++) {
      TTree t(Form("t%d", w), "t");
      t.Branch(names[w], &x, 32000, w < 2 ? 99 : 3 - w);
      for (int i = 0; i < 4; i++) { x->fN = i; t.Fill(); }
      t.Write();
   }
}
"""


def test_an_array_counted_by_a_member_of_its_base_finds_it_only_where_root_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ROOT 6.40 looks for ``fN`` beside the array's own branch, which is where the member
    of a base is only under an object whose branch has no dot in its name: elsewhere it
    writes the leaf with no counter and of length -1. These are its own file's leaves, and
    this one's records and baskets are the same as that file's."""
    monkeypatch.chdir(tmp_path)
    run_source(BASED, "based.C")
    with xrdroot.open_root("based.root") as file:
        found = [
            [(leaf.name, leaf.length, leaf.ltype, leaf.count and leaf.count.name)
             for record in _all(file[name].records) for leaf in record.leaves
             if leaf.name.partition("[")[0].endswith(("fN", "fX"))]
            for name in ("t0", "t1", "t2")
        ]  # fmt: skip
        versions = {record.element[3] for record in _all(file["t0"].records)}
        whole = file["t3"]["v"].array()[3]
    assert found == [
        [("fN", 1, 6, None), ("fX", 1, 45, "fN")],
        [("y.N.fN", 1, 6, None), ("y.fX[fN]", -1, 45, None)],
        [("fX[fN]", -1, 45, None)],
    ]
    assert versions == {1}  # a class with no ClassDef is -1 in memory, and 1 in a file
    assert list(whole["fX"]) == [1.0, 2.0, 3.0] and whole["N"] == {"fN": 3}


def test_the_values_a_base_counts_are_in_the_basket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each entry is ROOT's marker and as many floats as the base's member says: written
    without them, a file reads back with nothing in it, and says nothing of it."""
    monkeypatch.chdir(tmp_path)
    run_source(BASED, "based.C")
    with xrdroot.open_root("based.root") as file:
        record = next(each for each in _all(file["t0"].records) if each.name == "fX")
        basket = file._source.read(record.basket_seek[0], record.basket_bytes[0])
        assert int.from_bytes(_unkeyed(basket)[6:9], "little") == 52  # 4 + 4 * 6, and the offsets


def _all(records: list[Any]) -> list[Any]:
    """Every branch there is, one under another."""
    return [each for record in records for each in (record, *_all(record.branches))]


def test_a_counter_is_looked_for_in_every_base_that_the_object_has() -> None:
    """Through the bases of its bases, and past one the object was made without."""
    count, array = Field("fN", "int", "", ()), Field("fX", "float*", "[fN]", ())
    classes = [
        Declaration("O", 1, False, (), (Field("fM", "int", "", ()),)),
        Declaration("N", 1, False, (), (count,)),
        Declaration("M", 1, False, ("N",), ()),
        Declaration("X", 1, False, ("O", "M"), (array,)),
    ]
    writer = _Writer(WBuffer(), Catalogue({each.name: each for each in classes}))
    held = partial(writer._held, "fN")
    assert held({"fX": [1.0], "O": {"fM": 1}, "M": {"N": {"fN": 5}}}) == 5
    assert held({"fX": [1.0], "M": {"N": {"fN": 5}}}) == 5
    assert held({"fX": [1.0], "O": {"fM": 1}}) is None
