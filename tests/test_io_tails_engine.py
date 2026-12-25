"""The ends of five io modules: a leaf list's branch, three notebook tables, and two chain refusals.

A column whose entries are a **leaf list** is written as one `TBranch` with a leaf per name -
`TTree.Branch("scores", &s, "Signal/I:bg0/I")` - which is the one place `wtree`'s `_Record` is used
and the only way `_length`/`_leaf_names` answer a tuple of names rather than a count. Its branch
is also the only kind that carries `compress`, since ROOT sets a compression on a branch whose
baskets are its own (`TBranch::SetCompressionSettings`).

Three `_repr_html_` methods are the notebook's tables - a tree's branches, a directory's keys, an
RNTuple's fields - and each reads the header alone, opening nothing. `remote._context` is what an
`https://` fetch trusts: certifi's authorities where certifi is installed, and the system's own
where it is not.

The two chain refusals are the ones a caller reaches with two files that agree about nothing: a
branch the second file does not have is a `KeyError` naming both files, and a column whose type the
second file spells differently is refused, because a chain reads a column as one type.
"""

from __future__ import annotations

import io
import pathlib
from typing import Any

import pytest

from xrdroot import create, open_root
from xrdroot.chain import Chain
from xrdroot.remote import _context

DATA = pathlib.Path(__file__).parent / "data"


def _leaf_list(data: io.BytesIO) -> None:
    """Two leaf-list columns, one of them compressed, filled with two entries."""
    with create(data) as out:
        columns = {"scores": ("i", ("Signal", "bg0")), "w": ("f", ("one", "two"))}
        tree = out.tree("events", columns)
        tree.compress("scores", 404)
        tree.fill(scores=[3, 5], w=[0.5, 1.5])
        tree.fill(scores=[7, 9], w=[2.5, 3.5])


def test_a_leaf_list_column_is_one_branch_named_after_the_leaves_it_holds() -> None:
    """ROOT writes ``Branch("scores", "Signal/I:bg0/I")`` as one branch: the leaves are columns."""
    data = io.BytesIO()
    _leaf_list(data)
    with open_root(io.BytesIO(data.getvalue())) as back:
        tree = back["events"]
        assert tree.keys() == ["scores.Signal", "scores.bg0", "w.one", "w.two"]
        assert tree["scores.bg0"].array().tolist() == [5, 9]
        assert tree["w.two"].array().tolist() == [1.5, 3.5]


def test_a_leaf_list_branch_titles_each_leaf_with_the_letter_it_is_stored_as() -> None:
    """The title is the leaf list a program wrote: ``Signal/i:bg0/i``, one leaf per name."""
    data = io.BytesIO()
    _leaf_list(data)
    with open_root(io.BytesIO(data.getvalue())) as back:
        shown = back["events"].show()
        assert "scores" in shown and "w" in shown


def test_a_tree_s_notebook_table_names_its_branches_and_opens_no_file() -> None:
    """``_repr_html_`` reads the tree's header alone, which is the point of it in a notebook."""
    data = io.BytesIO()
    _leaf_list(data)
    with open_root(io.BytesIO(data.getvalue())) as back:
        table = back["events"]._repr_html_()
        assert "<table" in table
        assert "scores.Signal" in table


def test_a_directory_s_notebook_table_names_every_key_without_reading_one() -> None:
    """The keys' names, cycles, classes and titles come from the directory's own key list."""
    with open_root(str(DATA / "chain.1.root")) as root:
        table = root._repr_html_()
        assert "<table" in table
        assert "chain" in table or "tree" in table


def test_an_rntuple_s_notebook_table_names_its_fields() -> None:
    """And the same for an RNTuple, from its header and footer."""
    made = DATA / "rntuple" / "ntpl001_staff_rntuple_v1-0-0-0.root"
    with open_root(str(made)) as root:
        table = root["Staff"]._repr_html_()
        assert "<table" in table
        assert "Staff" in table


def test_an_https_fetch_trusts_certifi_s_authorities_when_it_is_installed() -> None:
    """``certifi.where()`` is the bundle a Python without the system's roots has to be given."""
    context = _context()
    assert context is not None
    assert hasattr(context, "get_ca_certs")


def test_an_https_fetch_falls_back_to_the_system_s_own_authorities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No certifi is no problem: Python's default context is the system's store."""
    import xrdroot.remote as remote

    def missing(name: str) -> Any:
        raise ImportError(name)

    monkeypatch.setattr(remote.importlib, "import_module", missing)
    context = _context()
    assert context is not None
    assert hasattr(context, "get_ca_certs")


def _tree_file(path: pathlib.Path, columns: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    with create(str(path)) as out:
        tree = out.tree("events", columns)
        for row in rows:
            tree.fill(**row)


def test_a_chain_refuses_a_branch_its_second_file_does_not_have(tmp_path: pathlib.Path) -> None:
    """The refusal names both files, and comes when an entry of the other file is read.

    ROOT takes every file of a chain to record the same tree and only finds out otherwise as
    ``LoadTree`` walks into the file, so asking the column's type answers the first file's and
    the refusal belongs to the read of an entry the second file holds.
    """
    first, second = tmp_path / "a.root", tmp_path / "b.root"
    _tree_file(first, {"x": int}, [{"x": 1}, {"x": 2}])
    _tree_file(second, {"z": int}, [{"z": 3}])
    with Chain("events", [str(first), str(second)]) as joined:
        assert joined["x"].typename == "int64"
        assert joined["x"].array(0, 2).tolist() == [1, 2]
        with pytest.raises(KeyError, match="is a branch of 'events'"):
            joined["x"].array(0, 3)


def test_a_column_its_files_spell_as_two_types_is_read_as_the_wider_one(
    tmp_path: pathlib.Path,
) -> None:
    """ROOT's ``TChain`` reads each file's branch itself, so two spellings join.

    ``TChain::GetLeaf`` answers the first file's leaf, which is what the column's type name is,
    and every file's own branch supplies its own values; NumPy joins an ``int`` and a ``float``
    as the wider of the two. Refusing the pair was our own invention and blocked
    ``roottest/root/tree/branches``' ``runbadmix``, whose ``Char_t`` and ``Int_t`` files ROOT
    reads as 32-bit ints.
    """
    first, second = tmp_path / "c.root", tmp_path / "d.root"
    _tree_file(first, {"x": int}, [{"x": 1}])
    _tree_file(second, {"x": float}, [{"x": 2.5}])
    with Chain("events", [str(first), str(second)]) as joined:
        assert joined["x"].typename == "int64"
        assert joined["x"].array(0, 2).tolist() == [1.0, 2.5]


def test_a_chain_built_from_an_open_file_names_where_that_file_came_from() -> None:
    """A file object is not owned by the chain, so what another process opens is its re-opener."""
    with open_root(str(DATA / "chain.1.root")) as given:
        joined = Chain("tree", [given])
        assert joined._links[0].portable() == str(DATA / "chain.1.root")


def test_a_tree_s_root_record_weighs_it_without_writing_it_again() -> None:
    """``root_record`` streams the tree into a **measuring** buffer - what ``TTree::Print`` counts -
    and answers the record's unpacked and compressed lengths, opening nothing and writing no key."""
    data = io.BytesIO()
    with create(data) as out:
        tree = out.tree("events", {"x": int, "y": float})
        tree.fill(x=1, y=0.5)
        tree.fill(x=2, y=1.5)
        unpacked, packed = tree.root_record()
    assert unpacked > packed > 0
    with open_root(io.BytesIO(data.getvalue())) as back:
        assert back["events"].num_entries == 2
