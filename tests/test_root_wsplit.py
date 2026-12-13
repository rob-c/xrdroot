"""Objects of a macro's classes split as ROOT 6.40 splits them, held to ``split-objects-6.40.root``.

``split_objects.C`` - the macro ROOT ran to write the donor - is run again here, translated,
and what it writes is held to ROOT's file branch by branch: every record's names, titles,
classes, element fields, split levels and leaves, and every basket's bytes. Its ``Print`` of
the tree it is filling - baskets still in memory, a collection's count streamed twice and its
basket once - is held to what ROOT printed, line for line.

``split_event.C`` is the same for a class with a member of every kind ``TTree::Branch`` splits
in a way of its own - counted arrays, references, histograms, ``TBits``, a ``TClonesArray`` of
objects holding them - in one branch split and one whole, and ``split-event-6.40.txt`` what
ROOT printed of the file it had written.
"""

from __future__ import annotations

import contextlib
import io
import pathlib
import re
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.runtime.namespace import DECLARED

DATA = pathlib.Path(__file__).parent / "data"
DONOR = DATA / "split-objects-6.40.root"
MACRO = DATA / "split_objects.C"
#: What ROOT 6.40.04 printed running the macro: ``Show`` of the tree split at level 99 while it
#: is filled, and ``Print`` of the one split at level 2.
PRINTED = DATA / "split-objects-6.40.txt"
WRITTEN = "split-objects-6.40.root"
EVENT_DONOR = DATA / "split-event-6.40.root"
EVENT_MACRO = DATA / "split_event.C"
EVENT_PRINTED = DATA / "split-event-6.40.txt"


@pytest.fixture(scope="module")
def written(tmp_path_factory: Any) -> tuple[pathlib.Path, str]:
    """``split_objects.C`` run here: the file it wrote, and what it printed."""
    where = tmp_path_factory.mktemp("split")
    return where / WRITTEN, _ran(where, MACRO)


@pytest.fixture(scope="module")
def event(tmp_path_factory: Any) -> pathlib.Path:
    """The file ``split_event.C`` wrote, run here."""
    where = tmp_path_factory.mktemp("event")
    _ran(where, EVENT_MACRO, ("event.root",))
    return where / "event.root"


def _ran(where: pathlib.Path, macro: pathlib.Path, words: tuple[Any, ...] = (), then: str = ""):
    """``macro`` run in the directory ``where``, and what it printed; ``then`` is a line run
    after it, in place of the function it is named after.

    Objects a reference names are numbered from the session's count, which the donor's
    session started at nought: the run here starts there too.
    """
    declared = dict(DECLARED)
    counted = ROOT.TProcessID.GetObjectCount()
    printed = io.StringIO()
    runs = fresh(where)
    next(runs)
    try:
        ROOT.TProcessID.SetObjectCount(0)
        with contextlib.redirect_stdout(printed):
            run_source(macro.read_text(), macro.name, words, call=not then)
            if then:
                ROOT.gROOT.ProcessLine(then)
    finally:
        ROOT.TProcessID.SetObjectCount(counted)
        DECLARED.clear()
        DECLARED.update(declared)
        with contextlib.suppress(StopIteration):
            next(runs)
    return printed.getvalue()


def _records(path: pathlib.Path, name: str) -> list[Any]:
    with open_root(str(path)) as file:
        tree = file[name]
        return [record for top in tree.records for record in top.walk()]


def _leaf(leaf: Any) -> tuple[Any, ...]:
    count = leaf.count.name if leaf.count is not None else None
    return (leaf.classname, leaf.name, leaf.title, leaf.length, leaf.etype, leaf.ltype,
            leaf.unsigned, count)  # fmt: skip


def _record(record: Any) -> tuple[Any, ...]:
    """Everything a branch's record says but where its baskets are in the file."""
    return (record.name, record.title, record.classname, record.split, record.element,
            record.basket_size, record.entry_offset_len, record.entries, record.tot_bytes,
            len(record.basket_seek), [_leaf(leaf) for leaf in record.leaves])  # fmt: skip


@pytest.mark.parametrize("tree", ["deep", "scene"])
def test_every_branch_record_is_the_one_root_wrote(written: Any, tree: str) -> None:
    path, _printed = written
    assert [_record(one) for one in _records(path, tree)] == [
        _record(one) for one in _records(DONOR, tree)]


@pytest.mark.parametrize("tree", ["deep", "scene"])
def test_every_basket_holds_the_bytes_root_wrote(written: Any, tree: str) -> None:
    path, _printed = written
    assert _compared(path, DONOR, tree) >= 13  # a basket for every branch holding entries


def _compared(path: pathlib.Path, donor: pathlib.Path, tree: str) -> int:
    """How many baskets of ``tree`` are in both files, each found to hold the same bytes."""
    compared = 0
    with open_root(str(path)) as one, open_root(str(donor)) as two:
        ours, roots = one[tree], two[tree]
        for name, branch in roots.branches.items():
            mine = ours.branches[name]
            for at in range(branch.num_baskets):
                theirs, made = branch.basket(at), mine.basket(at)
                assert made.data[made.keylen :] == theirs.data[theirs.keylen :], (name, at)
                assert made.offsets.tolist() == theirs.offsets.tolist(), (name, at)
                compared += 1
    return compared


def test_an_event_of_every_kind_of_member_is_written_as_root_writes_it(event: Any) -> None:
    assert [_record(one) for one in _records(event, "t")] == [
        _record(one) for one in _records(EVENT_DONOR, "t")]  # fmt: skip
    assert _compared(event, EVENT_DONOR, "t") == 33


def test_print_and_show_of_roots_split_event_are_roots(tmp_path: pathlib.Path) -> None:
    """The types, sizes and values ``Print`` and ``Show`` say of every kind of member, read
    from ROOT's own file - the length of each branch's record among the sizes."""
    printed = _ran(tmp_path, EVENT_MACRO, then=f'split_show("{EVENT_DONOR}")')
    assert _numbered(_unplaced(printed)) == _numbered(_unplaced(EVENT_PRINTED.read_text()))


def _numbered(lines: list[str]) -> list[str]:
    """The lines with the number this session gave the donor's process - its second in ROOT's,
    and here whichever the tests run before left next - taken off each object's identifier."""
    return [re.sub(r"\b\d{8,}\b", lambda found: str(int(found[0]) & 0xFFFFFF), line)
            if line.startswith(" fHits.fUniqueID") else line for line in lines]  # fmt: skip


def _unplaced(text: str) -> list[str]:
    """Printed lines, the objects' addresses - which no two runs share - masked."""
    return re.sub(r"0x[0-9a-f]+|(?<=\*\))[0-9a-f]{8,}", "0x<addr>", text).splitlines()


def test_show_and_print_of_the_trees_being_filled_are_roots(written: Any) -> None:
    """``Show`` of the tree being filled reads the entry back into the objects filled: an object
    built again in a slot of its collection is not on the heap, one in a fresh slot is."""
    _path, printed = written
    assert _unplaced(printed) == _unplaced(PRINTED.read_text())


def test_the_split_objects_read_back_through_their_branch_address(written: Any, capsys) -> None:
    path, _printed = written
    declared = dict(DECLARED)
    runs = fresh(path.parent)
    next(runs)
    try:
        run_source(MACRO.read_text(), "split_objects.C", call=False)
        tree = ROOT.TFile(str(path)).Get("deep")
        tree.Show(2)
    finally:
        DECLARED.clear()
        DECLARED.update(declared)
        with contextlib.suppress(StopIteration):
            next(runs)
    shown = capsys.readouterr().out.splitlines()
    assert shown[1].startswith(" d               = (Deep*)0x")
    assert " fPocket.fMarks.fN = 20, 21, 22" in shown
    assert " fPocket.fMarks.fT[3] = 2 , 3 , 4 " in shown
    assert ", 3 , 4 , 5 " in shown and " fName           = deep-2" in shown
    # The second object's branches have the first's names, and are its own all the same.
    assert " fPocket.fMarks.fN = 1020, 1021, 1022" in shown
    assert " fName           = deep-1002" in shown
    assert " fPocket.fMarks.fBits = 50331648, 50331648, 50331648" in shown  # read: on the heap
