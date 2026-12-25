"""Chains: one tree, written as many files, read as though it were one.

A dataset is rarely one file. It is a tree of the same name and the same
branches in each of a few hundred, and what analysis wants is the entries of
all of them end to end - which is what ROOT's ``TChain`` is, and what this
is. Entry numbers run on from one file into the next, a range crossing a
boundary reads from both sides of it, and ``iterate`` walks the lot in
batches that do not care where one file stops.

Files are opened when they are first needed, and each is opened once. The
one thing that needs every file is the number of entries - ``len``, a range
counted from the end, or an entry number in the second file, all need to
know how long the ones before it are - and that costs one small read of the
header, the key list and the tree's record per file, and no baskets.
"""

from __future__ import annotations

import glob
import os
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .drawable import Drawable
from .errors import UnsupportedFeatureError
from .transport import parse
from .tree import DEFAULT_STEP, _bounds, concatenate, scattered

if TYPE_CHECKING:
    from xrdclient.config import Config

    from .file import ROOTFile
    from .tree import TTree

__all__ = ["Chain", "ChainedBranch", "chain"]


def _expanded(source: Any) -> list[Any]:
    """One source as the files it stands for: a glob of local paths, or itself."""
    from .file import ROOTFile

    if isinstance(source, ROOTFile):
        return [source]
    text = os.fspath(source)
    url = parse(text)
    if not url.is_local or not any(mark in url.path for mark in "*?["):
        return [text]
    # A path given plainly is globbed as given: one with a folder in it matches names with
    # that folder, as ROOT's ``TChain::Add`` keeps them; a ``file:`` URL is globbed by its path.
    found = sorted(glob.glob(url.path if ":" in text.split("/")[0] else text))
    if not found:
        raise FileNotFoundError(f"{text!r} matches no file, and a chain of it would be empty")
    if "/" not in text:
        # A bare name is looked for in the working folder, and ROOT names what it finds
        # there in full: ``sp0*.root`` is ``/where/it/ran/sp0.root``.
        return [os.path.join(os.getcwd(), each) for each in found]
    return found


class _Link:
    """One file of a chain: where it is, and the file and tree once opened."""

    __slots__ = ("target", "file", "tree", "owned", "tree_name")

    def __init__(self, target: Any, tree_name: str | None = None) -> None:
        from .file import ROOTFile

        #: A path or URL, or a file somebody else opened.
        self.target = target
        self.owned = not isinstance(target, ROOTFile)
        self.file: ROOTFile | None = None if self.owned else target
        self.tree: TTree | None = None
        self.tree_name = tree_name

    @property
    def name(self) -> str:
        return str(self.target) if self.owned else str(self.target.name)

    def portable(self) -> str:
        """What another process opens this file from."""
        if not self.owned:
            reopen = self.target._source._reopen
            if reopen is None:
                raise UnsupportedFeatureError(
                    f"{self.target.name} was opened from a file object, which cannot be "
                    f"sent to another process; build the chain from its URL to read it in one"
                )
            return str(reopen.target)
        return str(self.target)


class Chain(Drawable):
    """Trees of one name across many files, read as one tree.

        >>> events = xrdroot.chain("Events", ["a.root", "b.root"])   # doctest: +SKIP
        >>> len(events), events["pt"].array(95, 105)
        >>> for batch in events.iterate(["pt", "eta"], step=100_000): ...

    Everything a :class:`~.tree.TTree` reads with, it reads with - ``[]``,
    ``arrays``, ``iterate``, ``keys``, ``typenames``, ``show`` - and entry
    numbers count across every file in the order they were given. A column
    whose type differs from one file to another is refused by name rather
    than read as two things. It closes the files it opened itself, and can
    be sent to a worker process, which opens them again there.
    """

    # ``__weakref__`` so that what formulas learn of a chain's whole objects can be
    # kept against the chain itself, and let go with it.
    __slots__ = ("tree_name", "config", "_links", "_counts", "_beside", "__weakref__")

    def __init__(
        self,
        tree_name: str,
        sources: Iterable[Any],
        config: Config | None = None,
        tree_names: Sequence[str] | None = None,
    ) -> None:
        #: The name of the tree in every file (unless overridden per link).
        self.tree_name = tree_name
        #: How remote files are opened.
        self.config = config
        # One path or URL on its own is one source, not a run of characters.
        if isinstance(sources, (str, os.PathLike)) or not isinstance(sources, Iterable):
            sources = [sources]
        raw_sources = list(sources)
        if tree_names is not None and len(tree_names) == len(raw_sources):
            self._links = [
                _Link(target, tname)
                for source, tname in zip(raw_sources, tree_names, strict=True)
                for target in _expanded(source)
            ]
        else:
            self._links = [_Link(target) for source in raw_sources for target in _expanded(source)]
        if not self._links:
            raise ValueError(f"a chain of {tree_name!r} needs at least one file to hold it")
        self._counts: list[int] | None = None
        #: The trees read beside this chain, by the name each is asked for under: what
        #: ``AddFriend`` of the chain itself attached, which no file records. A ``TTree`` of
        #: one file keeps them on the tree, and a chain keeps them here - its files' trees
        #: are opened one at a time and are no place for a friendship of the chain.
        self._beside: dict[str, Any] = {}

    def __repr__(self) -> str:
        return f"<Chain {self.tree_name!r} over {len(self._links)} files>"

    def _repr_html_(self) -> str:
        """A notebook's table of the files, opening none that is not open already."""
        from .notebook import chain_table

        return chain_table(self.tree_name, self.files, self._counts)

    @property
    def name(self) -> str:
        return self.tree_name

    @property
    def files(self) -> list[str]:
        """Every file of the chain, in the order its entries come in."""
        return [link.name for link in self._links]

    def tree(self, index: int) -> TTree:
        """The tree in one file of the chain, opening the file if it is not open yet."""
        link = self._links[index]
        if link.tree is None:
            if link.file is None:
                from .file import open_root

                link.file = open_root(link.target, config=self.config)
            link.tree = link.file[link.tree_name or self.tree_name]
        return link.tree

    def classname(self, index: int) -> str:
        """The class the tree in one file was written as: ``TTree``, ``TNtuple`` or another.

        A copy of the chain is of that class, as ROOT's ``CloneTree`` of a chain clones
        the tree of its first file.
        """
        self.tree(index)
        link = self._links[index]
        found = link.file
        assert found is not None  # opened by tree(), which reads the tree from it
        folder, _, name = (link.tree_name or self.tree_name).rpartition("/")
        where = found[folder] if folder else found
        return str(where.key(name).classname)

    def _schema_indices(self) -> Iterator[int]:
        """Indices of files that can supply a branch layout."""
        return iter(range(len(self._links)))

    def _first(self) -> int:
        return next(self._schema_indices(), 0)

    def _count(self, index: int) -> int:
        """A frontend can handle an unavailable file while preserving the chain's indices."""
        return len(self.tree(index))

    @property
    def counts(self) -> list[int]:
        """How many entries each file holds, which opens every file the first time."""
        if self._counts is None:
            self._counts = [self._count(index) for index in range(len(self._links))]
        return list(self._counts)

    @property
    def num_entries(self) -> int:
        return sum(self.counts)

    def __len__(self) -> int:
        return self.num_entries

    def starts(self) -> list[int]:
        """The chain's number for the first entry of each file, and one past the last."""
        starts = [0]
        for count in self.counts:
            starts.append(starts[-1] + count)
        return starts

    def spans(self, start: int, stop: int) -> Iterator[tuple[int, int, int]]:
        """Which files hold entries ``[start, stop)`` of the chain, and which of theirs."""
        starts = self.starts()
        for index in range(len(self._links)):
            low, high = max(start, starts[index]), min(stop, starts[index + 1])
            if low < high:
                yield index, low - starts[index], high - starts[index]

    def expect(self, names: Sequence[str], entry: int) -> None:
        """:meth:`~.tree.TTree.expect` of the file that holds ``entry``."""
        for index, inside, _ in self.spans(entry, entry + 1):
            self.tree(index).expect(names, inside)

    def __iter__(self) -> Iterator[str]:
        return iter(self.keys())

    @property
    def friends(self) -> dict[str, Any]:
        """The friends this chain was given, and those its first file's tree recorded."""
        found = dict(self.tree(self._first()).friends)
        found.update(self._beside)
        return found

    def __contains__(self, name: object) -> bool:
        return self._column(name) is not None

    def _column(self, name: object) -> str | None:
        """The column ``name`` is: the branch's own, or the one a ``branch.leaf`` spelling leads
        to, which is the column the first file's tree names and every file is read by."""
        first = self.tree(self._first())
        if name in first.branches:
            return str(name)
        if not isinstance(name, str):
            return None
        if self._befriended(name) is not None:
            return name
        return first.leaf_column(name)

    def __getitem__(self, name: str) -> ChainedBranch:
        column = self._column(name)
        if column is None:
            first = self._first()
            raise KeyError(
                f"{name!r} is not a branch of {self.tree_name!r} in {self._links[first].name}; "
                f"there is " + ", ".join(self.tree(first).branches)
            )
        return ChainedBranch(self, column)

    def keys(self) -> list[str]:
        """Every column of the first file's tree, which every file is taken to share."""
        return self.tree(self._first()).keys()

    def add_friend(self, other: Any, alias: str | None = None) -> None:
        """Read ``other`` beside this chain, entry for entry, as ``TChain::AddFriend`` does.

        A friend attached to the chain is read for every file of it, so it is the chain that
        holds it rather than the tree of whichever file is open: ROOT attaches it to the first
        file's tree as well, and a chain whose files are opened one at a time cannot.
        """
        self._beside[str(alias or other.name)] = other

    def _branch_beside(self, name: str) -> Any:
        """The branch of a friend this chain itself was given, when no file's tree has the name.

        A friend of a chain is one tree for every file of it, and it holds as many entries as
        the whole chain: ROOT reads it at the chain's own entry, which is why a ``TChain``
        sets the chain offset of each friend's tree as it loads a file. A name the files'
        trees have stays theirs, since a branch is read before a friend is looked into.
        """
        if not self._beside:
            return None
        if name in self.tree(self._first()).branches:
            return None
        return self._beside_friend(name)

    def _beside_friend(self, name: str) -> Any:
        """The branch of a friend this chain itself was given, or ``None``.

        A friend attached to the chain is one tree for every file of it, so its column is the
        friend's own branch - which the tree of a file, and the friends that file recorded,
        know nothing of. Only a name the files' own trees have not got comes here.
        """
        alias, dot, rest = name.partition(".")
        if dot and alias in self._beside:
            found = self._beside[alias]
            return found[rest] if rest in found.keys() else None
        holders = [tree for tree in self._beside.values() if name in tree.keys()]
        return holders[0][name] if holders else None

    def _befriended(self, name: str) -> Any:
        """A friend's column: ``alias.branch``, or a bare name only one friend has.

        The friends attached to this chain itself are read before the ones its first file
        recorded. A bare name that two friends both have is the first one's, as ROOT's own
        player reads a chain whose ``AddFriend`` was given them in that order - which is why
        no ambiguity is refused here as a single tree refuses it.
        """
        friends = self.friends
        alias, dot, rest = name.partition(".")
        if dot and alias in friends and rest in friends[alias].keys():
            return friends[alias][rest]
        holders = [alias for alias, tree in friends.items() if name in tree.keys()]
        if holders:
            return friends[holders[0]][name]
        return self.tree(self._first())._projected(name)

    def readable(self) -> list[str]:
        """The columns ``arrays`` reads when given no names: the first file's readable ones."""
        return self.tree(self._first()).readable()

    def typenames(self) -> dict[str, str]:
        """What each column of the first file's tree holds, in Python's words."""
        return self.tree(self._first()).typenames()

    def groups(self) -> list[str]:
        """The split objects of the first file's tree: branches whose members are below them.

        A chain's branches are the first file's - every file is taken to record the same tree -
        so what is split and what is not is that file's answer, which is what ``Scan``'s ``*``
        expansion and a viewer's column list ask for.
        """
        return self.tree(self._first()).groups()

    @property
    def branches(self) -> dict[str, ChainedBranch]:
        """Every column of the first file's tree, under its own name.

        The mapping is the schema a tree's own ``branches`` is asked for - a member's type, a
        split object's members, an entry's shape - and every answer is the first file's, as
        :meth:`readable` and :meth:`typenames` are. Reading one is
        :meth:`__getitem__`'s job, which reads every file of the chain.
        """
        return {name: ChainedBranch(self, name) for name in self.keys()}

    @property
    def unreadable(self) -> dict[str, str]:
        """The first file's columns this reader cannot decode, and why, as a tree reports them."""
        return dict(getattr(self.tree(self._first()), "unreadable", {}))

    def show(self) -> str:
        """The first file's one-line-per-column summary."""
        return self.tree(self._first()).show()

    def arrays(
        self,
        names: Sequence[str] | None = None,
        entry_start: int = 0,
        entry_stop: int | None = None,
        *,
        library: str = "np",
        entries: Any = None,
        cut: str | None = None,
        aliases: Mapping[str, str] | None = None,
    ) -> Any:
        """Several columns at once, over the same range of the chain's entries.

        As :meth:`~.tree.TTree.arrays`, with the entries counted across every
        file; ``entries`` is a set of those numbers, or an
        :class:`~.entries.EntryList` - one made over a chain has a list per
        file, and each file's is taken from it. Expressions, ``cut`` and
        ``aliases`` are as a tree has them, ``Entry$`` counting across the
        chain and ``LocalEntry$`` within each file.
        """
        from .formula.select import select

        return select(
            self,
            names,
            entry_start,
            entry_stop,
            library=library,
            entries=entries,
            cut=cut,
            aliases=aliases,
        )

    def _selected(self, entries: Any) -> np.ndarray[Any, Any]:
        from .entries import EntryList, selected

        if isinstance(entries, EntryList) and entries.lists:
            starts = self.starts()
            pieces = [np.zeros(0, np.int64)]
            for index, link in enumerate(self._links):
                for one in entries.lists_for(self.tree_name, link.name):
                    pieces.append(one.entries + starts[index])
            entries = np.concatenate(pieces)
        return selected(entries, self.num_entries)

    def iterate(
        self,
        names: Sequence[str] | None = None,
        *,
        step: int = DEFAULT_STEP,
        entry_start: int = 0,
        entry_stop: int | None = None,
        library: str = "np",
        cut: str | None = None,
        aliases: Mapping[str, str] | None = None,
    ) -> Iterator[Any]:
        """Walk the chain in batches of ``step`` entries, whichever files they are in.

        A batch that runs off the end of one file carries on into the next,
        so every batch but the last is ``step`` long however the files are
        cut - before ``cut``, if there is one, takes out what it does not pass.
        """
        if step <= 0:
            raise ValueError("step must be at least one entry")
        at, stop = _bounds(self.num_entries, entry_start, entry_stop)
        while at < stop:
            yield self.arrays(
                names, at, min(at + step, stop), library=library, cut=cut, aliases=aliases
            )
            at += step

    def close(self) -> None:
        """Close the files this chain opened; those it was given are left open."""
        for link in self._links:
            if link.owned and link.file is not None:
                link.file.close()
                link.file, link.tree = None, None

    def __enter__(self) -> Chain:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __getstate__(self) -> dict[str, Any]:
        """Where the files are, and how long each is if that is known yet."""
        return {
            "tree_name": self.tree_name,
            "targets": [link.portable() for link in self._links],
            "config": self.config,
            "counts": self._counts,
        }

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Arrive in another process knowing the files, and opening none of them yet."""
        self.__init__(state["tree_name"], state["targets"], state["config"])  # type: ignore[misc]
        self._counts = state["counts"]


class ChainedBranch:
    """One column of a chain: the same branch in every file, read end to end.

        >>> events["pt"].array(0, 1_000_000)          # doctest: +SKIP

    Arrays of numbers are joined as NumPy joins them, :class:`~.tree.Jagged`
    rows with each file's offsets carried on from the last, and lists of
    values as one list.
    """

    __slots__ = ("chain", "name")

    def __init__(self, chain: Chain, name: str) -> None:
        self.chain = chain
        self.name = name

    def __repr__(self) -> str:
        return f"<ChainedBranch {self.name!r} over {len(self.chain.files)} files>"

    def __len__(self) -> int:
        return len(self.chain)

    def _branch(self, index: int) -> Any:
        tree = self.chain.tree(index)
        found = tree.branches.get(self.name)
        if found is None:  # a friend the chain itself was given, which no file records
            found = self.chain._branch_beside(self.name)
        if found is None:  # and not merely empty, as a branch of no entries is
            found = tree._befriended(self.name)
        if found is None:
            raise KeyError(
                f"{self.name!r} is a branch of {self.chain.tree_name!r} in "
                f"{self.chain.files[self.chain._first()]} but not in {self.chain.files[index]}"
            )
        return found

    @property
    def typename(self) -> str | None:
        """What the column holds, as the first file's branch spells it.

        Files of one chain are taken to record the same tree, and ROOT's ``TChain::GetLeaf``
        answers the first file's leaf for a name they all have. A file that spells the column
        wider or narrower is still read - each file's own branch is asked for its values and
        NumPy joins them as the wider of the two (``Char_t`` and ``Int_t`` come back as
        ``int32``, which prints ROOT's 97 to 100 for ``runbadmix``) - so this is a name for
        the column's usual type and not a promise every basket was written in it.
        """
        return cast("str | None", self._branch(self.chain._first()).typename)

    @property
    def leaf(self) -> Any:
        """The leaf of the first file's branch, which says what counts the column's elements."""
        return self._branch(self.chain._first()).leaf

    @property
    def record(self) -> Any:
        """The record of the first file's branch, which says what the column is made of."""
        return self._branch(self.chain._first()).record

    @property
    def length(self) -> int:
        """How many values one entry holds, as the first file's branch has it."""
        return int(self._branch(self.chain._first()).length)

    @property
    def is_jagged(self) -> bool:
        """Whether each entry holds its own number of elements, as the first file has it."""
        return bool(self._branch(self.chain._first()).is_jagged)

    @property
    def whole(self) -> bool:
        """Whether it holds one whole object per entry, as the first file's branch does."""
        return bool(self._branch(self.chain._first()).whole)

    @property
    def members(self) -> dict[str, str]:
        """The members of a split object, each with the branch it is read as, as the first file
        names them - which is what ``Scan`` puts under the object's own name."""
        return dict(getattr(self._branch(self.chain._first()), "members", {}))

    def array(
        self, entry_start: int = 0, entry_stop: int | None = None, *, entries: Any = None
    ) -> Any:
        """The values of a range of the chain's entries, from whichever files hold them."""
        if entries is not None:
            return self.pick(self.chain._selected(entries))
        start, stop = _bounds(len(self.chain), entry_start, entry_stop)
        beside = self.chain._branch_beside(self.name)
        if beside is not None:  # one tree for the whole chain, read at the chain's own entries
            return beside.array(start, stop)
        pieces = [
            self._branch(index).array(low, high)
            for index, low, high in self.chain.spans(start, stop)
        ]
        return concatenate(pieces) if pieces else self._branch(self.chain._first()).array(0, 0)

    def objects(self, entry_start: int = 0, entry_stop: int | None = None) -> list[Any]:
        """The whole objects of a range of the chain's entries, as each file's branch keeps them."""
        start, stop = _bounds(len(self.chain), entry_start, entry_stop)
        beside = self.chain._branch_beside(self.name)
        if beside is not None:  # one tree for the whole chain, at the chain's own entries
            objects = getattr(beside, "objects", None)
            return list(beside.array(start, stop) if objects is None else objects(start, stop))
        out: list[Any] = []
        for index, low, high in self.chain.spans(start, stop):
            branch = self._branch(index)
            objects = getattr(branch, "objects", None)
            out.extend(branch.array(low, high) if objects is None else objects(low, high))
        return out

    def pick(self, rows: np.ndarray[Any, Any]) -> Any:
        """The values of the chain's entries numbered in ``rows``, in that order."""
        beside = self.chain._branch_beside(self.name)
        if beside is not None:  # one tree for the whole chain, numbered as the chain is
            return beside.pick(rows)
        starts = self.chain.starts()

        def read(home: int, inside: np.ndarray[Any, Any]) -> Any:
            return self._branch(home).pick(inside - starts[home])

        return scattered(rows, starts, read, lambda: self._branch(self.chain._first()).array(0, 0))


def chain(tree_name: str, sources: Iterable[Any], *, config: Config | None = None) -> Chain:
    """The tree ``tree_name`` of every file in ``sources``, read as one tree.

        >>> events = xrdroot.chain("Events", ["run1/*.root", "root://host//store/x.root"])
        ...                                                    # doctest: +SKIP

    ``sources`` are paths, URLs, or files already open - or one of those on its
    own, such as ``"run1/*.root"``; a local path with a
    ``*``, ``?`` or ``[`` in it is a glob and stands for every file it
    matches, in sorted order. Nothing is opened until something needs it,
    and ``config`` is how remote ones are opened when it does.
    """
    return Chain(tree_name, sources, config)
