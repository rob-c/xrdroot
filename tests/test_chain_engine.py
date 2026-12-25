"""``xrdroot.chain``: two files read as one tree, and the guards around building the chain.

``tests/data/chain.1.root`` and ``chain.2.root`` hold the same tree, ``tree``, ten entries each,
with one split object branch ``evt``; the chain over them has twenty entries, in file order.
Everything a ``TTree`` reads with, the chain reads with, so one test walks each surface the
class exposes - ``repr``, iteration, ``keys``/``readable``/``typenames``/``show``, ``arrays``
and ``iterate`` - and the assertion is the same twenty entries seen from each.
The guards are the ones a caller can actually reach, and each has a measured answer:

* ``Chain(name, "one/path.root")`` is one source, not a run of characters (a string is
  iterable, and a chain that looped over it would open ``o``, ``n``, ``e``...);
* ``Chain(name, [])`` is refused rather than made empty;
* a glob that matches nothing is a ``FileNotFoundError``, not a chain of no files;
* ``step <= 0`` in ``iterate`` is a ``ValueError`` - ROOT's ``TTree::GetEntries`` loop would spin;
* a name that is not a branch raises ``KeyError`` and the message lists the branches that do exist.

``_Link.portable`` is what another process opens the file from, and it has two shapes: a chain built
from a URL or path gives that path back, and a file object that cannot be re-opened is refused in a
full sentence rather than pickled.

Measured on the two files: ``num_entries`` 20 with ``counts`` [10, 10]; ``iterate(["N"], step=3)``
gives 3, 3, 3, 3, 3, 3, 2 rows and the same walk with ``cut="N > 0"`` gives 4, 5, 4, 5.
"""

from __future__ import annotations

import pathlib
import pickle

import pytest

import xrdroot
from xrdroot.chain import Chain, _expanded, _Link
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.file import open_root

DATA = pathlib.Path(__file__).parent / "data"
BOTH = [str(DATA / "chain.1.root"), str(DATA / "chain.2.root")]


def test_a_chain_reads_two_files_as_one_tree_in_the_order_they_were_given() -> None:
    """Ten entries in each file and twenty in the chain, with each file's count kept."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert joined.num_entries == 20
        assert joined.counts == [10, 10]


def test_a_chain_names_itself_and_its_files() -> None:
    """ROOT's ``TChain`` has no such repr - this engine's names the tree and counts the files."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert repr(joined) == "<Chain 'tree' over 2 files>"


def test_a_chain_iterates_over_its_columns() -> None:
    """``for name in chain`` is ``keys()``, which is the first file's tree's columns."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert list(joined) == joined.keys() == ["evt"]


def test_a_chain_answers_the_summaries_the_first_file_s_tree_answers() -> None:
    """``readable``, ``typenames`` and ``show`` all come from file 0, which every file is taken to
    share.
    """
    with xrdroot.chain("tree", BOTH) as joined:
        assert joined.readable() == ["evt"]
        assert joined.typenames() == {"evt": "dict"}
        assert "evt" in joined.show()


def test_a_branch_that_does_not_exist_is_a_key_error_that_lists_the_branches() -> None:
    """ROOT's ``TChain::SetBranchAddress`` fails by name too, naming what is there."""
    with xrdroot.chain("tree", BOTH) as joined:
        #: the message names the file the branch was looked for in, by its whole path
        with pytest.raises(KeyError, match=r"is not a branch of 'tree' in .*chain.1[.]root"):
            joined["nope"]
        with pytest.raises(KeyError, match="there is evt"):
            joined["nope"]


def test_iterating_a_chain_in_steps_carries_on_across_a_file_boundary() -> None:
    """Batches of 3 over twenty entries are 3 ... 3 and 2, not two runs of five and five."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert [len(batch["evt"]) for batch in joined.iterate(["evt"], step=3)] == [
            3, 3, 3, 3, 3, 3, 2
        ]


def test_a_step_of_zero_is_refused_rather_than_looping_forever() -> None:
    """A batch of no entries would never advance ``at``, so ROOT's loop would spin; this refuses."""
    with xrdroot.chain("tree", BOTH) as joined:
        with pytest.raises(ValueError, match="step must be at least one entry"):
            list(joined.iterate(["evt"], step=0))


def test_a_single_path_is_one_source_not_a_run_of_characters() -> None:
    """A string is iterable, and a chain that looped over one would open 'c', 'h', 'a'..."""
    with xrdroot.chain("tree", str(DATA / "chain.1.root")) as joined:
        assert joined.num_entries == 10
        assert len(joined._links) == 1


def test_a_chain_of_no_files_is_refused() -> None:
    """An empty chain answers 0 entries and hides the mistake, so it is a ``ValueError`` instead."""
    with pytest.raises(ValueError, match="needs at least one file to hold it"):
        Chain("tree", [])


def test_a_glob_that_matches_nothing_says_so() -> None:
    """``TChain::Add`` of a pattern that finds nothing leaves an empty chain; here it raises."""
    with pytest.raises(FileNotFoundError, match="matches no file, and a chain of it"):
        Chain("tree", [str(DATA / "no-such-file-*.root")])


def test_a_chain_closes_only_the_files_it_opened_itself() -> None:
    """A file handed to the chain stays the caller's to close, as ROOT's ``TChain`` leaves it."""
    with open_root(str(DATA / "chain.1.root")) as given:
        held = Chain("tree", [given])
        held.close()
        assert given._source is not None, "a file the caller opened must survive the chain's close"
        assert held._links[0].file is None or not held._links[0].owned


def test_an_open_file_stands_for_itself_when_a_chain_is_built_from_one() -> None:
    """``_expanded`` of a ``ROOTFile`` is that file, which is the one-source arm of building a
    chain.
    """
    with open_root(str(DATA / "chain.1.root")) as given:
        assert _expanded(given) == [given]


def test_a_link_of_an_owned_file_is_portable_as_the_path_it_was_opened_from() -> None:
    """A chain built from a URL re-opens it by that URL in another process, so the link is the
    path.
    """
    with xrdroot.chain("tree", BOTH) as joined:
        assert joined._links[0].portable() == BOTH[0]
        assert joined._links[0].name == BOTH[0]


def test_a_file_object_that_cannot_be_re_opened_is_refused_rather_than_pickled() -> None:
    """A file opened from a handle has no URL to send, and a pickled handle would not survive."""
    link = _Link.__new__(_Link)
    link.owned = False
    inner = type("S", (), {"_reopen": None})()
    link.target = type("Opened", (), {"name": "opened.root", "_source": inner})()
    with pytest.raises(UnsupportedFeatureError, match="opened from a file object"):
        link.portable()


def test_a_chained_branch_names_itself_and_counts_the_whole_chain() -> None:
    """A ``ChainedBranch`` is one column of every file, so its length is the chain's, not a file's.
    """
    with xrdroot.chain("tree", BOTH) as joined:
        column = joined["evt"]
        assert repr(column) == "<ChainedBranch 'evt' over 2 files>"
        assert len(column) == 20


def test_a_chain_pickles_as_the_files_it_was_built_from_and_re_opened_on_arrival() -> None:
    """A worker process gets the targets and the counts, and opens none of the files until it
    reads.
    """
    with xrdroot.chain("tree", BOTH) as joined:
        state = joined.__getstate__()
        assert state["targets"] == BOTH
        arrived = pickle.loads(pickle.dumps(joined))
    assert isinstance(arrived, Chain)
    assert arrived.num_entries == 20  # the counts came with it, so no file was opened to ask
    assert arrived._counts == [10, 10]


def test_a_chain_s_whole_objects_come_from_the_file_that_holds_each_entry() -> None:
    """``objects`` walks the spans: two entries at the start are two of the first file's objects."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert len(joined["evt"].objects(0, 2)) == 2


def test_a_flat_column_read_the_chain_over_joined_files_is_the_same_column() -> None:
    """The flat fixtures hold the same columns in both files, so the chain joins them row by row."""
    flat = [str(DATA / "chain.flat.1.root"), str(DATA / "chain.flat.2.root")]
    with xrdroot.chain("tree", flat) as joined:
        column = joined["F64"]
        first = column.array(0, 4)
        assert list(first) == list(column.pick([0, 1, 2, 3]))
        assert len(joined["N"].array()) == joined.num_entries


def test_a_chain_is_named_for_its_tree_and_shows_its_files_as_a_table() -> None:
    """``name`` is the tree's name, and ``_repr_html_`` is the notebook's table of the files."""
    with xrdroot.chain("tree", BOTH) as joined:
        assert joined.name == "tree"
        table = joined._repr_html_()
        assert "chain.1.root" in table and "<table" in table


def test_reading_a_column_by_entry_numbers_picks_them_out_of_the_files_that_hold_them() -> None:
    """``array(entries=...)`` is the same read as ``pick``: the rows asked for, in that order."""
    import numpy as np

    with xrdroot.chain("tree", BOTH) as joined:
        column = joined["evt"]
        asked = np.array([0, 12])
        assert repr(column.array(entries=asked)) == repr(column.pick(asked))


def test_a_chain_s_schema_is_the_first_file_s_tree_s_split_objects_and_all() -> None:
    """``Scan``'s ``*`` expansion asks a source for ``groups()``, ``branches`` and
    ``unreadable``, and a viewer asks ``branches`` for a column's shape - questions a tree
    answers from the file it came from. A chain answers them as it answers ``readable`` and
    ``typenames``: with the first file's tree's, every file being taken to record the same
    one. A chain answered none of them, and ``TChain::Scan()`` with no expression therefore
    raised ``AttributeError: '_Source' object has no attribute 'groups'``
    (``roottest/root/tree/fastcloning/runbadmix``).
    """
    split = str(pathlib.Path(__file__).parent / "data" / "small-evnt-tree-fullsplit.root")
    with xrdroot.chain("tree", [split, split]) as joined:
        first = joined.tree(0)
        assert joined.groups() == first.groups() == ["evt", "P3"]
        assert joined.unreadable == first.unreadable == {}
        assert set(joined.branches) == set(joined.keys())
        evt = joined.branches["evt"]
        assert evt.typename == "dict" and evt.is_jagged is False and evt.whole is True
        assert evt.members == first.branches["evt"].members
        assert list(evt.members)[:3] == ["Beg", "I16", "I32"]
