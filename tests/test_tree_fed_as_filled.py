"""A tree written as it is filled goes to its file when ROOT's would, and no sooner is asked.

ROOT looks at the bytes on file after every ``Fill``; they change only when a basket goes
out. So the tree in the file is handed its entries when there are enough to send one out, and
what the file holds after every entry has to be what it held when it was handed each.
"""

from __future__ import annotations

import io
from array import array

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.pyroot.trees.store import Store

COLUMNS = {
    "fixed": {"x": "f8", "pair": ("i4", 2)},
    "rows": {"x": "f8", "hits": ("f4", None)},
    "text": {"x": "f8", "name": str},
}


def _entries(kind: str, count: int) -> dict[str, object]:
    numbers = np.arange(count)
    others = {
        "fixed": {"pair": np.stack([numbers, numbers], axis=1).astype("i4")},
        "rows": {"hits": [np.arange(n % 11, dtype="f4") for n in numbers]},
        "text": {"name": ["a" * (n % 40) for n in numbers]},
    }
    return {"x": np.sin(numbers), **others[kind]}


def _tree(kind: str, watched: int):
    file = xrdroot.create(io.BytesIO())
    tree = file.tree("t", COLUMNS[kind], basket_size=500)
    tree.watched = watched
    return tree


def _state(tree) -> list[tuple[int, int, bytes]]:
    return [(c.pending, c.zip_bytes, bytes(c.buffer)) for c in tree._branches]


@pytest.mark.parametrize("kind", COLUMNS)
@pytest.mark.parametrize("watched", [1, 2500, 10**9])
def test_entries_are_added_up_to_the_one_that_passes_the_watched_bytes(kind, watched) -> None:
    columns, together, singly = _entries(kind, 600), _tree(kind, watched), _tree(kind, watched)
    for at in range(600):
        singly.fill(**{name: values[at] for name, values in columns.items()})
        if singly.crossed is not None:
            break
    added = together.extend_watched(columns)
    assert added == at + 1
    assert together.crossed == singly.crossed == (added if watched < 10**9 else None)
    assert _state(together) == _state(singly)
    if together.crossed is not None:
        assert together.extend_watched(columns) == 0  # found already: none is added


def test_the_next_basket_is_foretold_where_every_entry_is_one_size() -> None:
    tree = _tree("fixed", 0)
    sent = []
    for at in range(300):
        foretold = tree.next_basket()
        before = sum(column.zip_bytes for column in tree._branches)
        tree.fill(x=1.0, pair=[at, at])
        if sum(column.zip_bytes for column in tree._branches) != before:
            sent.append(at)
            assert foretold == 1
        else:
            assert tree.next_basket() == foretold - 1
    assert len(sent) > 5
    assert _tree("rows", 0).next_basket() == 1  # the very next might be a long one


@pytest.mark.parametrize("flush", [-20000, 700])
def test_the_file_says_after_every_fill_what_it_said_handed_every_entry(
    tmp_path, monkeypatch, flush: int
) -> None:
    def ends(name: str) -> list[tuple[int, int, int]]:
        file = ROOT.TFile(str(tmp_path / name), "recreate")
        tree = ROOT.TTree("t", "t")
        tree.SetAutoFlush(flush)
        x, n = array("d", [0.0]), array("i", [0])
        tree.Branch("x", x, "x/D", 1000)
        tree.Branch("n", n, "n/I", 1000)
        said = []
        for at in range(3000):
            x[0], n[0] = np.sin(at), at
            tree.Fill()
            said.append((file.GetEND(), tree.GetAutoFlush(), tree.GetAutoSave()))
        tree.Write()
        said.append((file.GetEND(), tree.GetAutoFlush(), tree.GetAutoSave()))
        file.Close()
        return said

    seldom = ends("seldom.root")
    monkeypatch.setattr(Store, "_live_quiet", lambda self: 1)
    assert ends("always.root") == seldom
    assert len({end for end, _flush, _save in seldom}) > 5  # baskets did go out as it filled


def test_a_long_fill_hands_its_tree_the_entries_a_basket_at_a_time(tmp_path, monkeypatch) -> None:
    fed = []
    feed = Store._live_feed
    monkeypatch.setattr(Store, "_live_feed", lambda self: (fed.append(self.entries), feed(self)))
    file = ROOT.TFile(str(tmp_path / "long.root"), "recreate")
    tree = ROOT.TTree("t", "t")
    tree.SetAutoFlush(1000)
    x = array("d", [0.0])
    tree.Branch("x", x, "x/D", 4000)
    for at in range(10000):
        x[0] = at
        tree.Fill()
    assert len(fed) < 60
    assert set(range(1000, 10001, 1000)) <= set(fed)
    file.Close()
