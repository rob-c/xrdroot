"""Where a frame's entries come from: a tree, a chain, an RNTuple, or nothing at all.

Every source answers the same few questions - how many entries, which
columns, a column's values for a range of entries, where one file ends and
the next begins - so the event loop never asks which kind it has. A range is
read with the branch's own ``array``, which reads the baskets (or pages) that
hold it and keeps the last one, so consecutive batches never read a basket
twice. A source also pickles, so that a worker process can open it again:
a tree or a chain by where its files are, an RNTuple the same way.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

import numpy as np

from ..chain import Chain, _expanded
from ..errors import UnsupportedFeatureError
from ..file import ROOTFile, open_root
from ..formula.select import TreeNames
from ..rntuple import RNTuple
from ..tree import TTree, concatenate
from .values import Objects, objects_column

__all__ = ["Source", "Table", "Empty", "Joined", "SampleInfo", "open_named", "wrap"]


#: ROOT's ``std::logic_error`` for a sample's name or metadata asked of data without samples.
NO_SAMPLE = "RSampleInfo: sample data was requested but no samples are available."


class SampleInfo:
    """``rdfsampleinfo_``: which file of the data a batch of entries is from.

    What a ``DefinePerSample`` callable is given: ``id`` is the file and the
    tree, ``"file.root/Events"``, as ROOT spells it, and ``entries`` the range
    of entry numbers the file holds in the data as a whole. ``sample`` is the
    named sample the file is part of, when the data was made from a
    specification of samples (:attr:`Source.samples`): whatever says its
    name, its number and its metadata as ROOT's ``RSample`` does.
    """

    __slots__ = ("id", "entries", "sample")

    def __init__(self, id: str, entries: tuple[int, int], sample: Any = None) -> None:
        self.id = id
        self.entries = entries
        self.sample = sample

    def __repr__(self) -> str:
        return f"<SampleInfo {self.id!r} entries {self.entries[0]} to {self.entries[1]}>"

    def __eq__(self, other: object) -> bool:
        """Two are the same when they are of the same file and tree, as ROOT compares them."""
        return isinstance(other, SampleInfo) and other.id == self.id

    def __hash__(self) -> int:
        return hash(self.id)

    def AsString(self) -> str:
        return self.id

    def Contains(self, text: Any) -> bool:
        """Is ``text`` part of the file's and tree's name? Whatever spells a string is
        taken - a translated C++ program's ``std::string`` is not Python's ``str``."""
        return str(text) in self.id

    def Empty(self) -> bool:
        return not self.id

    def EntryRange(self) -> tuple[int, int]:
        return self.entries

    def NEntries(self) -> int:
        return self.entries[1] - self.entries[0]

    def _sampled(self) -> Any:
        if self.sample is None:
            raise RuntimeError(NO_SAMPLE)
        return self.sample

    def GetSampleName(self) -> str:
        return str(self._sampled().GetSampleName())

    def GetSampleId(self) -> int:
        return int(self._sampled().GetSampleId())

    def GetI(self, key: Any) -> int:
        return int(self._sampled().GetMetaData().GetI(key))

    def GetD(self, key: Any) -> float:
        return float(self._sampled().GetMetaData().GetD(key))

    def GetS(self, key: Any) -> str:
        return str(self._sampled().GetMetaData().GetS(key))

    as_string = AsString
    contains = Contains
    entry_range = EntryRange


class Source:
    """What an event loop reads from."""

    #: Whether closing the frame closes this: true for files the frame opened.
    owned = False

    #: The named sample each file of the data is part of, in the files' order, when the
    #: data was made from a specification of samples; none when it was not.
    samples: Sequence[Any] = ()

    def __len__(self) -> int:
        raise NotImplementedError

    def names(self) -> list[str]:
        """Every column a frame over this can use, by name."""
        raise NotImplementedError

    def readable(self) -> list[str]:
        """The columns read when nobody says which: ``AsNumpy()``, ``Snapshot``."""
        return self.names()

    def read(self, name: str, start: int, stop: int) -> Any:
        """One column's values for the entries from ``start`` up to ``stop``."""
        raise NotImplementedError

    def available(self, name: str, start: int, stop: int) -> Any:
        """Which of entries ``start`` to ``stop`` have a value of ``name``, as truths - or
        ``None``, as for every source but a patchwork of trees, when every entry has one."""
        return None

    def boundaries(self) -> list[int]:
        """Where each file's entries start, and where the last one's stop."""
        return [0, len(self)]

    def sample(self, index: int) -> SampleInfo:
        """What the file at ``index`` of :meth:`boundaries` is: nothing, when there is none."""
        bounds = self.boundaries()
        return SampleInfo("", (bounds[index], bounds[index + 1]))

    def told(self, index: int) -> SampleInfo:
        """:meth:`sample` with the named sample the file is part of, which a loop hands a
        ``DefinePerSample`` callable for its metadata."""
        found = self.sample(index)
        if index < len(self.samples):
            found.sample = self.samples[index]
        return found

    def cxx_type(self, name: str) -> str | None:
        """The C++ type the data declares a column as, when it says so itself."""
        raise NotImplementedError

    def describe(self) -> str:
        """What the data is, in words, for ``Describe`` and a frame's ``repr``."""
        raise NotImplementedError

    def root_description(self) -> str:
        """``Describe``'s first line, ROOT's ``GetDataSourceDescription``."""
        return f"Dataframe from {self.describe()}"

    def close(self) -> None:
        """Close what this opened; asked only of a source that is :attr:`owned`."""
        raise NotImplementedError


def _tree_file(tree: TTree) -> str:
    return str(tree._source.name)


class Table(Source):
    """A tree, a chain of them, or an RNTuple: anything read a column at a time by name."""

    def __init__(self, table: Any, owned: bool = False, file: ROOTFile | None = None) -> None:
        self.table = table
        self.owned = owned
        #: The file this opened to find the table in, closed with it.
        self.file = file
        #: Each column that is a collection of objects, and how ROOT's layer reads it.
        self._objects: dict[str, Any] = {}

    def __len__(self) -> int:
        return len(self.table)

    def names(self) -> list[str]:
        if isinstance(self.table, RNTuple):
            return list(self.table.keys())
        return TreeNames(self.table).names

    def readable(self) -> list[str]:
        return list(self.table.readable())

    def read(self, name: str, start: int, stop: int) -> Any:
        objects = self.objects(name)
        if objects is None:
            return self.table[name].array(start, stop)
        return Objects(objects, objects.read(self.table[name].array(start, stop)))

    def objects(self, name: str) -> Any:
        """How ROOT's layer reads the column ``name`` as a collection of objects, if it is
        one; asked once per column."""
        if isinstance(self.table, RNTuple):
            return None
        if name not in self._objects:
            self._objects[name] = objects_column(self.table, name)
        return self._objects[name]

    def boundaries(self) -> list[int]:
        if isinstance(self.table, Chain):
            return list(self.table.starts())
        return [0, len(self.table)]

    def sample(self, index: int) -> SampleInfo:
        bounds = self.boundaries()
        where = self.table.files[index] if isinstance(self.table, Chain) else self._file()
        return SampleInfo(f"{where}/{self.table.name}", (bounds[index], bounds[index + 1]))

    def _file(self) -> str:
        if isinstance(self.table, TTree):
            return _tree_file(self.table)
        return str(self.table._store.source.name)

    def cxx_type(self, name: str) -> str | None:
        if isinstance(self.table, RNTuple):
            return self.table.cxx_types().get(name)
        objects = self.objects(name)
        return None if objects is None else objects.column_type()

    def describe(self) -> str:
        kind = type(self.table).__name__
        if isinstance(self.table, Chain):
            return f"{kind} {self.table.name!r} of " + ", ".join(self.table.files)
        return f"{kind} {self.table.name!r} in {self._file()}"

    def root_description(self) -> str:
        """``Dataframe from TChain Events in file f.root`` - or ``in files``, each on a line
        of its own - as ROOT says it of a tree, which a frame of a name and files reads as
        a ``TChain``."""
        if isinstance(self.table, RNTuple):
            return super().root_description()
        chain = isinstance(self.table, Chain)
        files = list(self.table.files) if chain else [self._file()]
        where = f" in file {files[0]}" if len(files) == 1 else " in files\n" + "\n".join(
            f"  {name}" for name in files
        )
        return f"Dataframe from {'TChain' if chain else 'TTree'} {self.table.name}{where}"

    def close(self) -> None:
        if isinstance(self.table, Chain):
            self.table.close()
        if self.file is not None:
            self.file.close()


class Empty(Source):
    """``RDataFrame(n)``: ``n`` entries with no columns, for ``Define`` to fill in."""

    def __init__(self, entries: int) -> None:
        if isinstance(entries, bool) or entries < 0:
            raise ValueError(f"an empty frame has a number of entries, and {entries!r} is not one")
        self.entries = int(entries)

    def __len__(self) -> int:
        return self.entries

    def names(self) -> list[str]:
        return []

    def describe(self) -> str:
        return f"{self.entries} empty entries"

    def root_description(self) -> str:
        return f"Empty dataframe filling {self.entries} row{'' if self.entries == 1 else 's'}"


class Joined(Source):
    """RNTuples of one name in several files, read end to end as a chain reads trees."""

    owned = True

    def __init__(self, name: str, targets: Sequence[str]) -> None:
        self.name = name
        self.targets = list(targets)
        self._parts: list[Table] = []

    def __getstate__(self) -> dict[str, Any]:
        return {"name": self.name, "targets": self.targets}

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__init__(state["name"], state["targets"])  # type: ignore[misc]

    def parts(self) -> list[Table]:
        """Every file's RNTuple, opened the first time anything is asked."""
        if not self._parts:
            for target in self.targets:
                file = open_root(target)
                self._parts.append(Table(file[self.name], owned=True, file=file))
        return self._parts

    def __len__(self) -> int:
        return sum(len(part) for part in self.parts())

    def names(self) -> list[str]:
        return self.parts()[0].names()

    def readable(self) -> list[str]:
        return self.parts()[0].readable()

    def cxx_type(self, name: str) -> str | None:
        return self.parts()[0].cxx_type(name)

    def boundaries(self) -> list[int]:
        counts = [len(part) for part in self.parts()]
        return [0, *np.cumsum(counts).tolist()]

    def read(self, name: str, start: int, stop: int) -> Any:
        bounds = self.boundaries()
        pieces = [
            part.read(name, max(start, low) - low, min(stop, high) - low)
            for part, low, high in zip(self.parts(), bounds, bounds[1:], strict=False)
            if max(start, low) < min(stop, high)
        ]
        return concatenate(pieces) if pieces else self.parts()[0].read(name, 0, 0)

    def sample(self, index: int) -> SampleInfo:
        bounds = self.boundaries()
        return SampleInfo(f"{self.targets[index]}/{self.name}", (bounds[index], bounds[index + 1]))

    def describe(self) -> str:
        return f"RNTuple {self.name!r} of " + ", ".join(self.targets)

    def close(self) -> None:
        for part in self._parts:
            part.close()
        self._parts = []


def _targets(files: Any) -> list[str]:
    if isinstance(files, (str, os.PathLike)):
        files = [files]
    found = [str(target) for source in files for target in _expanded(source)]
    if not found:
        raise ValueError("an RDataFrame of a tree by name needs at least one file to find it in")
    return found


def open_named(name: str, files: Any) -> Source:
    """The tree or RNTuple called ``name`` in ``files``: a path, a URL, a glob, or several."""
    targets = _targets(files)
    first = open_root(targets[0])
    source: Table | None = None
    try:
        kind = first.classnames().get(name.rpartition(";")[0] or name)
        if kind != "ROOT::RNTuple":
            source = _tree_source(name, targets, first)
    finally:
        if source is None:
            first.close()
    return Joined(name, targets) if source is None else source


def _tree_source(name: str, targets: list[str], first: ROOTFile) -> Table:
    chain = Chain(name, targets)
    # Preserve the original target and ownership so closing and worker reopening agree.
    chain._links[0].file = first
    return Table(chain, owned=True)


def wrap(data: Any) -> Source:
    """A tree, chain or RNTuple handed over as it is, which the frame leaves open."""
    if isinstance(data, Source):
        return data
    if isinstance(data, (TTree, Chain, RNTuple)):
        return Table(data)
    raise UnsupportedFeatureError(
        f"an RDataFrame is made from a TTree, a Chain, an RNTuple, a tree's name and its "
        f"files, or a number of empty entries, and not from a {type(data).__name__}"
    )
