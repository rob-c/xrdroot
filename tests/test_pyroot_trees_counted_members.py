"""Arrays a class's own members count - ``Float_t *fX; //[fN]`` - split into branches as ROOT
splits them.

``tests/data/counted-members-6.40.root`` is what ROOT 6.40.04 wrote with the macro beside it.
The same macro run here must leave the same branches and leaves, and the same bytes in every
basket; and ROOT's file must read back as ROOT's own ``Scan`` printed it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.wcolumns import CounterColumn
from xrdroot.writer import HAS_RANGE, _element_bits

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
