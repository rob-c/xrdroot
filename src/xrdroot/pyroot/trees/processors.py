"""``ROOT::TTreeProcessorMT`` and ``ROOT::TTreeProcessorMP``: a function over a dataset in pieces.

Both hand each piece of a dataset - a file of it, or a range of a tree's
entries - to a function that takes a ``TTreeReader`` set to that piece.
``TTreeProcessorMT`` runs the pieces on the threads of a pool, and the
function fills ``TThreadedObject``\\ s that are merged afterwards;
``TTreeProcessorMP`` runs them in worker processes, and the object the
function returns for each piece is merged with the others' into the one
``Process`` returns.

Here the pieces run one after another in this thread, a file at a time and
in the order the files were given. Which piece ROOT runs first is up to its
scheduler, so what either class promises is the merged result - the sum
over every entry - and that is the same.
"""

from __future__ import annotations

import copy
import itertools
import os
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from ...errors import UnsupportedFeatureError
from ..core.directories import current_directory, set_current
from ..core.fileinfos import TFileCollection
from ..core.files import TFile
from ..core.messages import message
from .reader import TTreeReader
from .selector import TSelector, TSelectorList, one_entry

__all__ = ["TTreeProcessorMT", "TTreeProcessorMP"]

#: ``std::numeric_limits<Long64_t>::max()``: the end of a range that runs to the last entry.
NO_END = 2**63 - 1


def _is_tree(source: Any) -> bool:
    return hasattr(source, "InheritsFrom") and bool(source.InheritsFrom("TTree"))


def _is_chain(source: Any) -> bool:
    return _is_tree(source) and bool(source.InheritsFrom("TChain"))


def _is_entry_list(value: Any) -> bool:
    return hasattr(value, "InheritsFrom") and bool(value.InheritsFrom("TEntryList"))


def _file_names(source: Any) -> list[str]:
    """The files a dataset is: one name, several, a collection of them by its ``TFileInfo``s'
    first URLs, or a chain's, each element's title."""
    if isinstance(source, str):
        return [source]
    if isinstance(source, TFileCollection):
        return [_opened_by(info.GetCurrentUrl()) for info in source.GetList()]
    if hasattr(source, "GetListOfFiles"):
        return [str(element.GetTitle()) for element in source.GetListOfFiles()]
    return [str(name) for name in source]


def _opened_by(url: Any) -> str:
    """The name a file is opened by: its path where it is local, and its whole URL elsewhere."""
    return str(url.GetFile() if url.GetProtocol() == "file" else url.GetUrl())


def _tree_in(opened: TFile, name: str, owner: str) -> Any:
    """The tree called ``name`` in a file, or - with no name - the first tree it holds."""
    if name:
        found = opened.Get(name)
        if found is None:
            raise RuntimeError(f"{owner}: cannot find a tree called {name!r} in "
                               f"{opened.GetName()}; name a tree the file holds")
        return found
    for key in opened.GetListOfKeys():
        if key.GetClassName() in ("TTree", "TNtuple", "TNtupleD", "TChain"):
            return opened.Get(key.GetName())
    raise RuntimeError(f"{owner}: cannot find any tree in {opened.GetName()}; name the tree, "
                       f"or give a file that holds one")


@contextmanager
def _visited(name: str, owner: str) -> Iterator[TFile]:
    """A file of the dataset, open while its piece runs, the current directory left as it was:
    what the function makes is the caller's directory's, as in ROOT's workers and tasks."""
    here = current_directory()
    opened = TFile.Open(name)
    set_current(here)
    if opened is None:
        raise OSError(f"{owner}: cannot open {name}; give a file this machine can read")
    try:
        yield opened
    finally:
        opened.Close()
        set_current(here)


def _overlap(start: int, size: int, span: tuple[int, int]) -> tuple[int, int]:
    """The part of a file's entries ``[start, start + size)`` the dataset's range takes, its
    own numbering: an empty range where the two do not meet."""
    low = max(span[0] - start, 0)
    high = min(span[1] - start, size)
    return low, max(high, low)


class TTreeProcessorMT:
    """``ROOT::TTreeProcessorMT``: ``Process(f)`` calls ``f`` with a reader over each piece.

    Made of a file, several files, or a tree (with a ``TEntryList``, or the
    first and last-but-one entries of a range), and a tree's name, which,
    left out, is the first tree in each file. ``nThreads`` is how many
    threads ROOT would use; the pieces are run here in turn, whatever it is.
    """

    #: ``fgTasksPerWorkerHint``: how many pieces ROOT cuts the work into for every thread.
    _tasks_per_worker = 10

    def __init__(self, source: Any, *arguments: Any) -> None:
        self._tree: Any = None
        self._entries: Any = None
        self._files: list[str] = []
        self._tree_name = ""
        self._span = (0, NO_END)
        if _is_tree(source):
            self._of_tree(source, list(arguments))
        else:
            self._of_files(source, list(arguments))

    def _of_tree(self, tree: Any, rest: list[Any]) -> None:
        self._tree = tree
        if _is_chain(tree) and not tree.GetNtrees():
            # ROOT's own refusal: there is no tree to give any task.
            raise RuntimeError("Cannot process a chain with no trees")
        if rest and _is_entry_list(rest[0]):
            self._entries = rest.pop(0)
        if len(rest) > 1 and self._entries is None:
            self._span = (int(rest[1][0]), int(rest[1][1]))

    def _of_files(self, source: Any, rest: list[Any]) -> None:
        self._files = _file_names(source)
        self._tree_name = str(rest[0]) if rest else ""
        if len(rest) > 2:
            self._span = (int(rest[2][0]), int(rest[2][1]))

    def Process(self, func: Callable[[TTreeReader], Any]) -> None:
        """``Process``: ``func`` over every piece, each with a reader set to its entries."""
        if self._tree is not None:
            if _is_chain(self._tree) and self._entries is None:
                self._per_tree(func)
                return
            reader = TTreeReader(self._tree, None, self._entries)
            if self._span != (0, NO_END):
                reader.SetEntriesRange(self._span[0], self._span[1])
            func(reader)
            return
        start = 0
        for name in self._files:
            start += self._process_file(name, start, func)

    def _per_tree(self, func: Callable[[TTreeReader], Any]) -> None:
        """A chain, a tree of it at a time: ROOT gives each task one tree's entries, so a
        reader's loop ends where its tree does - two trees in one file are two tasks."""
        starts = [int(start) for start in self._tree._backing().starts()]
        total = starts[-1]
        for low, high in itertools.pairwise(starts):
            low, high = max(low, self._span[0]), min(high, self._span[1], total)
            if high > low:
                reader = TTreeReader(self._tree)
                reader.SetEntriesRange(low, high)
                func(reader)

    def _process_file(self, name: str, start: int, func: Callable[[TTreeReader], Any]) -> int:
        """One file's part of the range given to ``func``; how many entries the file has."""
        with _visited(name, "TTreeProcessorMT") as opened:
            tree = _tree_in(opened, self._tree_name, "TTreeProcessorMT")
            size = int(tree.GetEntries())
            low, high = _overlap(start, size, self._span)
            if high > low:
                reader = TTreeReader(tree)
                reader.SetEntriesRange(low, high)
                func(reader)
        return size

    @staticmethod
    def SetTasksPerWorkerHint(m: int) -> None:
        """``SetTasksPerWorkerHint``: how finely ROOT would cut the work - kept, and read back."""
        TTreeProcessorMT._tasks_per_worker = int(m)

    @staticmethod
    def GetTasksPerWorkerHint() -> int:
        return TTreeProcessorMT._tasks_per_worker

    def __repr__(self) -> str:
        what = self._tree.GetName() if self._tree is not None else f"{len(self._files)} file(s)"
        return f"<TTreeProcessorMT over {what}>"


def _merged(results: Sequence[Any]) -> Any:
    """``ReduceObjects<TObject *>``: the first result with the others merged into it."""
    if not results:
        return None
    first, rest = results[0], list(results[1:])
    if rest:
        first.Merge(rest)
    return first


def _detached(result: Any) -> Any:
    """ROOT's ``DetachRes``: a histogram or tree returned is taken out of its directory."""
    if hasattr(result, "SetDirectory"):
        result.SetDirectory(0)
    return result


class TTreeProcessorMP:
    """``ROOT::TTreeProcessorMP(nWorkers)``: ``Process`` gives back every piece's object, merged.

    The function returns a new object - a histogram, say - for the piece it
    was given; ROOT merges each worker's with ``Merge``, then the workers'
    together, and so is it merged here. A ``TSelector`` in the function's
    place makes its output list, which is what comes back.
    """

    def __init__(self, nWorkers: int = 0) -> None:
        self._workers = int(nWorkers) or (os.cpu_count() or 1)

    def GetNWorkers(self) -> int:
        return self._workers

    def SetNWorkers(self, n: int) -> None:
        self._workers = int(n) or (os.cpu_count() or 1)

    def Process(self, source: Any, function: Any, *arguments: Any) -> Any:
        """``Process(dataset, f[, entries][, treeName], nToProcess, jFirst)``: the merged result."""
        entries, tree_name, counts = _process_arguments(source, list(arguments))
        _limits(*counts)
        selected = isinstance(function, TSelector)
        if _one_tree(source):
            if selected:
                return _selected(function, [source], entries)
            return _merged([_detached(function(TTreeReader(source, None, entries)))])
        if entries is not None and entries.GetN():
            raise UnsupportedFeatureError(
                "TTreeProcessorMP::Process with a TEntryList over files is not supported; give "
                "it the tree the entry list is of, or select the entries in the function"
            )
        if selected:
            return _selected(function, _trees(_file_names(source), tree_name), None)
        return _merged(list(self._results(_file_names(source), tree_name, function)))

    def _results(self, names: list[str], tree_name: str, function: Any) -> Iterator[Any]:
        """Each file's result, for the files that have entries, in the order given."""
        for tree in _trees(names, tree_name):
            yield _detached(function(TTreeReader(tree)))

    def __repr__(self) -> str:
        return f"<TTreeProcessorMP of {self._workers} worker(s)>"


def _trees(names: list[str], tree_name: str) -> Iterator[Any]:
    """The tree of each file that has entries, in the order given, its file open meanwhile."""
    for name in names:
        with _visited(name, "TTreeProcessorMP::Process") as opened:
            tree = _tree_in(opened, tree_name, "TTreeProcessorMP::Process")
            if tree.GetEntries() > 0:
                yield tree


def _selected(selector: TSelector, trees: Iterable[Any], entries: Any) -> Any:
    """``selector`` run over ``trees`` as ROOT's workers run it; its output list comes back.

    Each worker of ROOT's is the program forked after ``Begin``, with a selector of its own:
    what that one counts is lost with the worker, and only its output list is sent back, to
    be found by the selector's own ``Terminate``.
    """
    selector.Begin(None)
    worker = copy.copy(selector)
    worker.fOutput = TSelectorList()
    worker.SlaveBegin(None)
    for tree in trees:
        worker.Init(tree)
        worker.Notify()
        each = one_entry(worker)
        numbers = range(tree.GetEntries()) if entries is None else entries._entries()
        for number in numbers:
            each(int(number), int(number))
    worker.SlaveTerminate()
    for made in worker.fOutput:
        selector.fOutput.Add(_detached(made))
    selector.Terminate()
    return selector.fOutput


def _one_tree(source: Any) -> bool:
    """A tree that is not a chain, whose overload of ``Process`` takes no tree name."""
    return _is_tree(source) and not _is_chain(source)


def _process_arguments(source: Any, rest: list[Any]) -> tuple[Any, str, tuple[int, int]]:
    """What follows ``f``: the entry list if one is there, the tree's name, ``nToProcess`` and
    ``jFirst`` - each ROOT's default where it is left out."""
    entries = rest.pop(0) if rest and _is_entry_list(rest[0]) else None
    if _one_tree(source):
        rest.insert(0, "")
    given: list[Any] = [*rest, *["", 0, 0][len(rest):]]
    return entries, str(given[0]), (int(given[1]), int(given[2]))


def _limits(to_process: int, first: int) -> None:
    """``nToProcess`` and ``jFirst``: a cap is refused, and a first entry warned of and ignored,
    as ROOT ignores it."""
    if to_process > 0:
        raise UnsupportedFeatureError(
            "TTreeProcessorMP::Process with nToProcess is not supported, since ROOT shares that "
            "cap among its worker processes; process every entry, or stop counting in the function"
        )
    if first > 0:
        message("Warning", "TTreeProcessorMP::Process",
                "support for generic 'first entry' (jFirst > 0) not implemented yet - ignoring")
