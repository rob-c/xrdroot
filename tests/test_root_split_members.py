"""Members and bases a split object's branches hold whole, or as many of as another says.

``data/split-members-6.40.root`` is what ROOT 6.40.04 wrote for ``data/split_members.C``, with
its classes compiled, and ``data/split-members-6.40.txt`` what it printed reading that back.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from xrdroot.file import open_root
from xrdroot.interp import Refused, build
from xrdroot.objects import BranchRecord, LeafRecord
from xrdroot.pyroot import ROOT
from xrdroot.wdeclared import Catalogue, Declaration, Field
from xrdroot.wdobjects import Instance, write_instance
from xrdroot.writer import WBuffer
from xrdroot.wsplit import SplitDeclared, unrolled

DATA = Path(__file__).parent / "data"
MACRO = DATA / "split_members.C"
ROOTS = DATA / "split-members-6.40.root"


@pytest.fixture(scope="module")
def written(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The same macro's file, written here."""
    path = tmp_path_factory.mktemp("split") / "split_members.root"
    ROOT.gROOT.ProcessLine(f".L {MACRO}")
    ROOT.split_members(str(path))
    return path


def _branches(path: Path) -> list[tuple[Any, ...]]:
    """Each branch as its record says it, the length of its baskets included - but for the
    version of the classes with no ``ClassDef``, which ROOT numbers 1 where they are compiled,
    as the file's were, and -1 where they are interpreted, as these are."""
    found = []

    def walk(record: Any, depth: int) -> None:
        leaves = [(leaf.name, leaf.title, leaf.length, leaf.ltype, leaf.count and leaf.count.name)
                  for leaf in record.leaves]  # fmt: skip
        element = list(record.element)
        if record.classname in ("Plain", "Bare"):
            assert element.pop(3) in (1, 0xFFFF)
        found.append((depth, record.name, record.title, record.classname, record.split,
                      element, record.tot_bytes, leaves))  # fmt: skip
        for child in record.branches:
            walk(child, depth + 1)

    for top in open_root(str(path))["t"].records:
        walk(top, 0)
    return found


def test_every_branch_is_recorded_as_root_records_it(written: Path) -> None:
    """Its name, title, class, split level, element, most rows, bytes, leaves and counter."""
    ours, roots = _branches(written), _branches(ROOTS)
    assert len(ours) == 63
    assert ours == roots


@pytest.mark.parametrize("whose", ["ours", "roots"])
def test_the_objects_come_back_as_root_prints_them(whose: str, written: Path, capsys: Any) -> None:
    capsys.readouterr()
    ROOT.split_members_read(str(written if whose == "ours" else ROOTS))
    assert capsys.readouterr().out == (DATA / "split-members-6.40.txt").read_text()


def test_a_base_of_an_object_named_with_a_dot_is_found_beside_it() -> None:
    """ROOT names its branch ``a.b`` as it names the object's, and the object is ``a.b``."""
    tree = open_root(str(ROOTS))["t"]
    last = tree["a.b"].array()[3]
    assert (last["Based"]["c"], last["x"]) == (3, 63)
    assert tree["a.b.a.b"].array()[3] == last["Based"]


def _holder(*bases: str, tobject: bool) -> dict[str, int]:
    """The bits of each branch of a class of those bases with a member of every kind."""
    part = Declaration("Part", 1, False, (), (Field("k", "int", "", ()),), False)
    derived = Declaration("Root", 1, True, ("TObject",), (Field("k", "int", "", ()),), True)
    fields = [("p", "Part", ()), ("q", "Root", ()), ("n", "TNamed", ()), ("o", "TObject", ()),
              ("pp", "Part", (2,)), ("qq", "Root", (2,)), ("nn", "TNamed", (2,)),
              ("s", "TString", ()), ("x", "int", ())]  # fmt: skip
    made = tuple(Field(name, kind, "", dims) for name, kind, dims in fields)
    holder = Declaration("Holder", 1, True, bases, made, tobject)
    catalogue = Catalogue({"Part": part, "Root": derived, "Holder": holder})
    nodes = unrolled(catalogue, Instance("Holder", {}), "h.", 1)
    built = SplitDeclared("Holder", 0, 1, nodes, catalogue, split=1).build("h.", 8000)
    return {"": built.bits} | {child.name[2:]: child.bits for child in built.children}


def test_a_branch_holding_its_member_whole_has_the_bits_roots_first_fill_leaves() -> None:
    """The words ROOT 6.40 put on file for classes of both sorts, compiled, at split level 1:
    ``kBranchObject`` of an owner that is a ``TObject``, ``kBranchAny`` of a type past
    ``kObject``, and no ``kDoNotUseBufferMap`` where either put the object in the map."""
    assert _holder("TObject", "Part", tobject=True) == {
        "": 0x501000, "TObject": 0x121000, "Part": 0x101000, "p": 0x120000, "q": 0x101000,
        "n": 0x121000, "o": 0x121000, "pp[2]": 0x120000, "qq[2]": 0x120000, "nn[2]": 0x120000,
        "s": 0x500000, "x": 0x500000,
    }  # fmt: skip
    assert _holder("Part", tobject=False) == {
        "": 0x520000, "Part": 0x500000, "p": 0x120000, "q": 0x500000, "n": 0x120000,
        "o": 0x120000, "pp[2]": 0x120000, "qq[2]": 0x120000, "nn[2]": 0x120000,
        "s": 0x500000, "x": 0x500000,
    }  # fmt: skip


def test_arrays_of_tobjects_and_tnameds_are_one_record_each() -> None:
    """The bytes of ROOT 6.40's ``TNamed m[2]; TObject p[2]``, the second name ``c``."""
    fields = (Field("m", "TNamed", "", (2,)), Field("p", "TObject", "", (2,)))
    catalogue = Catalogue({"H": Declaration("H", 1, False, (), fields, False)})
    bare = {"fBits": 0, "fUniqueID": 0}
    named = [{"fName": name, "fTitle": "", **bare} for name in ("", "c")]
    buf = WBuffer()
    write_instance(buf, Instance("H", {"m": named, "p": [bare, bare]}), catalogue)
    assert bytes(buf.data).hex().endswith(
        "40000027000a4000000e00010001000000000000000000004000000f0001000100000000000000000163"
        "00" "40000016000a0001000000000000000000010000000000000000"
    )


def _base_of(described: dict[str, Any], fid: int) -> Any:
    """What the branch of a class's element ``fid``, a base held whole, reads as."""
    record, leaf = BranchRecord(), LeafRecord("TLeafElement")
    record.classname, leaf.ltype = "Derived", 0
    record.element = ("", "", 0, 1, fid, 0, 0, 0)

    class Source:
        name = "fixture.root"

        def streamers(self) -> dict[str, Any]:
            return described

    return build(record, leaf, Source())


def test_a_base_the_file_does_not_describe_is_refused() -> None:
    nothing = _base_of({}, 0)
    assert isinstance(nothing, Refused) and "a base class of Derived" in nothing.reason
    unread = _base_of({"Derived": {"Base": None}}, 0)
    assert isinstance(unread, Refused) and unread.reason.startswith("Base, which holds")
