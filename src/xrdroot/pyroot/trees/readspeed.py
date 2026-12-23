"""``ROOT::ReadSpeed``: what reading a tree's branches costs, counted in bytes.

ROOT ships ``tree/readspeed`` as a library and a program: :func:`EvalThroughput`
reads every branch a caller names, of every tree and file it names, and answers
how many bytes it took - the bytes of the values read, which is what
``TBranch::GetEntry`` counts, and the bytes of the file's records it took to
have them, which is what ``TFile::GetBytesRead`` counts. ``tree/readspeed``'s
own test asks for both to the byte, so the numbers here are ROOT's arithmetic
rather than an approximation of it:

* the bytes of a branch's values are, for a leaf of one value, how many entries
  were read of how wide one is - and where an entry holds as many values as it
  says, the basket's own table of where each entry begins, added up;
* the bytes read from the file are the baskets' records, which are what a read
  of them asks for: a basket is fetched whole, its key and its payload, in one
  read of exactly the length the record says, so the record lengths of the
  baskets a range touches are the bytes the file served.

The baskets are really read, so the times reported are times of decompression
and not of skipping. Plain numbers are all the test needs, and everything else
- an entry holding a container, an object, a string - is counted from the
record's table of entries, which is what the file holds for it.
"""

from __future__ import annotations

import math
import os
import re
import sys
import threading
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any, NamedTuple, NoReturn

__all__ = [
    "Args",
    "ByteData",
    "Data",
    "EntryRange",
    "EvalThroughput",
    "EvalThroughputMT",
    "EvalThroughputST",
    "GetClusters",
    "GetMatchingBranchNames",
    "MergeClusters",
    "ParseArgs",
    "PrintThroughput",
    "ReadTree",
    "ReadSpeed",
    "ReadSpeedRegex",
    "Result",
]

#: ``rootreadspeed``'s help, as ROOT prints it: the words a caller may use, once. Written a
#: line at a time because ROOT's own text has a line of one space in it, which no editor
#: should be asked to keep.
USAGE = (
    "Usage:\n"
    " rootreadspeed --files fname1 [fname2 ...]\n"
    "               --trees tname1 [tname2 ...]\n"
    "               (--all-branches | --branches bname1 [bname2 ...] | --branches-regex "
    "bregex1 [bregex2 ...])\n"
    "               [--threads nthreads]\n"
    "               [--tasks-per-worker ntasks]\n"
    " rootreadspeed (--help|-h)\n"
    " \n"
    " Use -h for usage help, --help for detailed information.\n"
)

#: What ``--help`` adds: one paragraph per argument. ROOT's long description of what a
#: throughput means - a page of prose for someone reading the help - is not repeated here.
ARG_USAGE = """
Arguments:
  Specifying files and trees:
    --files fname1 [fname2...]
      The list of ROOT files to read from.

    --trees tname1 [tname2...]
      The list of TTrees to read from the files.
      If only one TTree is provided then it will be used for all files.
      If multiple TTrees are specified, each TTree is read from the respective file.

  Specifying branches:
    Branches can be specified using one of the following flags. Currently only one can be
    used at a time.

    --all-branches
      Reads every branch from the specified files and TTrees.
    --branches bname1 [bname2 ...]
      Reads the branches with matching names. Will error if any of the branches are not found.
    --branches-regex bregex1 [bregex2 ...]
      Reads any branches with a name matching the provided regex. Will error if any provided
      regex does not match at least one branch.

  Meta arguments:
    --threads nthreads
      The number of threads to use for file reading. Will automatically cap to the number of
      available threads on the machine.
    --tasks-per-worker ntasks
      The number of tasks to generate for each worker thread when using multithreading."""


class Data:
    """``ReadSpeed::Data``: which trees, of which files, and which of their branches.

    A C++ caller builds it as an aggregate - ``{{"t"}, {"f.root"}, {"x"}}`` - which the
    translation hands over as the lists in that order, so :func:`EvalThroughput` accepts
    either.
    """

    __slots__ = ("fTreeNames", "fFileNames", "fBranchNames", "fUseRegex")

    def __init__(
        self,
        fTreeNames: Iterable[Any] = (),
        fFileNames: Iterable[Any] = (),
        fBranchNames: Iterable[Any] = (),
        fUseRegex: bool = False,
    ) -> None:
        #: Either a single tree name common to all files, or one tree name per file.
        self.fTreeNames = [str(name) for name in fTreeNames]
        self.fFileNames = [str(name) for name in fFileNames]
        self.fBranchNames = [str(name) for name in fBranchNames]
        #: Are the branch names regular expressions rather than names?
        self.fUseRegex = bool(fUseRegex)

    def __repr__(self) -> str:
        return (
            f"<Data {self.fTreeNames} of {self.fFileNames} "
            f"branches {self.fBranchNames}{' as regexes' if self.fUseRegex else ''}>"
        )


class Result:
    """``ReadSpeed::Result``: what one run of :func:`EvalThroughput` measured."""

    __slots__ = (
        "fRealTime",
        "fCpuTime",
        "fMTSetupRealTime",
        "fMTSetupCpuTime",
        "fUncompressedBytesRead",
        "fCompressedBytesRead",
        "fThreadPoolSize",
    )

    def __init__(
        self,
        fRealTime: float = 0.0,
        fCpuTime: float = 0.0,
        fMTSetupRealTime: float = 0.0,
        fMTSetupCpuTime: float = 0.0,
        fUncompressedBytesRead: int = 0,
        fCompressedBytesRead: int = 0,
        fThreadPoolSize: int = 0,
    ) -> None:
        #: Real and CPU time spent reading and decompressing, in seconds.
        self.fRealTime = fRealTime
        self.fCpuTime = fCpuTime
        #: Real and CPU time spent preparing the multi-thread workload.
        self.fMTSetupRealTime = fMTSetupRealTime
        self.fMTSetupCpuTime = fMTSetupCpuTime
        #: How many bytes of values were read, and how many bytes of the file it took.
        self.fUncompressedBytesRead = fUncompressedBytesRead
        self.fCompressedBytesRead = fCompressedBytesRead
        #: Zero for a single-threaded run, which has no pool.
        self.fThreadPoolSize = fThreadPoolSize

    def __repr__(self) -> str:
        return (
            f"<Result {self.fUncompressedBytesRead} bytes uncompressed, "
            f"{self.fCompressedBytesRead} compressed, {self.fThreadPoolSize} threads>"
        )


class EntryRange:
    """``ReadSpeed::EntryRange``: the entries ``[fStart, fEnd)``, and ``-1`` for all of them."""

    __slots__ = ("fStart", "fEnd")

    def __init__(self, fStart: int = -1, fEnd: int = -1) -> None:
        self.fStart = int(fStart)
        self.fEnd = int(fEnd)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, EntryRange):
            return NotImplemented
        return (self.fStart, self.fEnd) == (other.fStart, other.fEnd)

    def __repr__(self) -> str:
        return f"<EntryRange {self.fStart} to {self.fEnd}>"


class ByteData(NamedTuple):
    """``ReadSpeed::ByteData``: the two sums a read of one range of a tree adds up."""

    fUncompressedBytesRead: int
    fCompressedBytesRead: int


class ReadSpeedRegex(NamedTuple):
    """``ReadSpeed::ReadSpeedRegex``: a branch pattern as given, and as compiled."""

    text: str
    regex: re.Pattern[str]


class Args:
    """``ReadSpeed::Args``: what ``rootreadspeed`` was told, and whether it should run at all."""

    __slots__ = ("fData", "fNThreads", "fAllBranches", "fShouldRun")

    def __init__(
        self,
        fData: Data | None = None,
        fNThreads: int = 0,
        fAllBranches: bool = False,
        fShouldRun: bool = False,
    ) -> None:
        self.fData = Data() if fData is None else fData
        self.fNThreads = int(fNThreads)
        self.fAllBranches = bool(fAllBranches)
        #: False for help, for no arguments, and for arguments that make no sense.
        self.fShouldRun = bool(fShouldRun)

    def __repr__(self) -> str:
        return f"<Args {self.fData} {self.fNThreads} threads, running: {self.fShouldRun}>"


class _Clock:
    """``TStopwatch``: real and CPU seconds, added up over several starts."""

    __slots__ = ("real", "cpu", "_began")

    def __init__(self) -> None:
        self.real = 0.0
        self.cpu = 0.0
        self._began = (0.0, 0.0)

    def start(self) -> _Clock:
        self._began = (time.perf_counter(), time.process_time())
        return self

    def stop(self) -> _Clock:
        began_real, began_cpu = self._began
        self.real += time.perf_counter() - began_real
        self.cpu += time.process_time() - began_cpu
        return self

    def __enter__(self) -> _Clock:
        return self.start()

    def __exit__(self, *why: Any) -> None:
        self.stop()


def _terminate() -> NoReturn:
    """ROOT's ``std::terminate()``, after the message it prints: nothing is unwound.

    A Python process has no ``abort`` that leaves a readable message, so the program ends
    with ``SystemExit`` - the one thing a caller cannot catch as the error a test expects.
    """
    raise SystemExit(1)


def _data(given: Any) -> Data:
    """``Data`` as a C++ caller builds it: the aggregate ``{{"t"}, {"f"}, {"x"}}``, or a Data."""
    if isinstance(given, Data):
        return given
    trees, files, branches, *rest = list(given)
    return Data(trees, files, branches, bool(rest[0]) if rest else False)


def _opened(file_name: str) -> Any:
    """``TFile::Open(name)``, or ROOT's own words for a file that is not there."""
    from ..core.files import TFile

    handle = TFile.Open(file_name)
    if handle is None:
        raise RuntimeError(f"Could not open file '{file_name}'")
    return handle


def _tree_in(handle: Any, tree_name: str, file_name: str) -> Any:
    """``file->Get<TTree>(name)``, or the ``std::runtime_error`` ROOT throws for none."""
    tree = handle.Get(tree_name)
    if tree is None:
        raise RuntimeError(f"Could not retrieve tree '{tree_name}' from file '{file_name}'")
    return tree


def GetMatchingBranchNames(
    file_name: str, tree_name: str, regexes: Iterable[ReadSpeedRegex]
) -> list[str]:
    """The branches of a tree whose names the patterns match, all of them having matched one.

    ROOT refuses two things here rather than read less than it was asked for: a tree no
    pattern matched any branch of, and a pattern that matched no branch of a tree another one
    did - which is nearly always a mistyped name, so the program ends saying which.
    """
    wanted = list(regexes)
    with _close_after(_opened(file_name)) as handle:
        tree = _tree_in(handle, tree_name, file_name)
        unfiltered = [str(branch.GetName()) for branch in tree.GetListOfBranches()]
    used: set[str] = set()
    matched = [name for name in unfiltered if _matches(name, wanted, used)]
    if not matched:
        print(
            f"Provided branch regexes didn't match any branches in tree '{tree_name}' "
            f"from file '{file_name}.",
            file=sys.stderr,
        )
        return _terminate()
    if len(used) != len(wanted):
        _unused_patterns(tree_name, file_name, wanted, used)
        return _terminate()
    return matched


def _matches(name: str, wanted: list[ReadSpeedRegex], used: set[str]) -> bool:
    """Does one of the patterns match this branch, remembering the first that does?"""
    for pattern in wanted:
        if pattern.regex.fullmatch(name):
            used.add(pattern.text)
            return True
    return False


def _unused_patterns(
    tree_name: str, file_name: str, wanted: list[ReadSpeedRegex], used: set[str]
) -> None:
    """ROOT's warning that a pattern matched nothing, naming each that did not."""
    said = (
        f"The following regexes didn't match any branches in tree '{tree_name}' from file "
        f"'{file_name}', this is probably unintended:"
    )
    for pattern in wanted:
        if pattern.text not in used:
            said += f"\n\t{pattern.text}"
    print(said, file=sys.stderr)


class _close_after:
    """``std::unique_ptr<TFile>``: the file shut again however the block ends."""

    __slots__ = ("_handle",)

    def __init__(self, handle: Any) -> None:
        self._handle = handle

    def __enter__(self) -> Any:
        return self._handle

    def __exit__(self, *why: Any) -> None:
        self._handle.Close()


def _per_file_branch_names(d: Data) -> list[list[str]]:
    """``GetPerFileBranchNames``: the branches to read of each file, patterns resolved.

    A pattern is resolved against each file's own tree, since a file may hold branches
    another does not; a name is the name.
    """
    if not d.fUseRegex:
        return [list(d.fBranchNames) for _ in d.fFileNames]
    wanted = [ReadSpeedRegex(text, re.compile(text)) for text in d.fBranchNames]
    return [
        GetMatchingBranchNames(name, _tree_name(d, index), wanted)
        for index, name in enumerate(d.fFileNames)
    ]


def _tree_name(d: Data, index: int) -> str:
    """The tree to read of file ``index``: the one name given, or that file's own."""
    return d.fTreeNames[index] if len(d.fTreeNames) > 1 else d.fTreeNames[0]


def _entries_bytes(basket: Any, first: int, count: int) -> int:
    """The bytes ``count`` entries of a basket take from ``first``, as ``GetEntry`` counts them.

    A basket whose entries are of their own sizes carries the table the file wrote of where
    each begins, counted from the record's start - so the run is the distance from the first
    of them to the entry after the last, ``fLast`` where the last is the basket's own. One
    whose entries are all one size carries no table, and an entry is ``fNevSize`` bytes.
    """
    if not count or not basket.nevbuf:
        return 0
    offsets = basket.offsets
    if not len(offsets):
        return count * int(basket.nevsize)
    after = int(basket.last) if first + count >= int(basket.nevbuf) else int(offsets[first + count])
    return after - int(offsets[first])


def _branch_bytes(tree: Any, name: str, span: EntryRange) -> ByteData:
    """One branch's share of a range: its values' bytes, and the records it took to have them.

    Every basket the range touches is read, which is the work ROOT's per-entry loop pays for
    once per basket - the baskets are what costs, so a range read basket by basket measures
    the same thing.
    """
    held, record = tree._reader_branch(name), tree._reader_record(name)
    if held is None or record is None:
        return ByteData(0, 0)
    bounds, uncompressed, compressed = record.basket_entry, 0, 0
    for index in range(len(record.basket_bytes)):
        low, high = int(bounds[index]), int(bounds[index + 1])
        if high <= span.fStart or low >= span.fEnd:
            continue
        first, last = max(span.fStart, low), min(span.fEnd, high)
        compressed += int(record.basket_bytes[index])
        uncompressed += _entries_bytes(held.basket(index), first - low, last - first)
    return ByteData(uncompressed, compressed)


def _range_of(tree: Any, span: EntryRange, file_name: str) -> EntryRange:
    """The entries a read asked for, refused as ROOT refuses a range past the tree's end."""
    entries = int(tree.GetEntries())
    if span.fStart == -1:
        return EntryRange(0, entries)
    if span.fEnd > entries:
        raise RuntimeError(
            f"Range end ({span.fEnd}) is beyond the end of tree '{tree.GetName()}' in file "
            f"'{file_name}' with {entries} entries."
        )
    return span


def ReadTree(
    handle: Any, tree_name: str, branch_names: Iterable[str], span: EntryRange | None = None
) -> ByteData:
    """``ReadTree``: the bytes of the named branches of a range of entries, read now.

    The tree is asked for the branches by name - none it does not hold, which ROOT refuses -
    and every branch but those is switched off first, as ROOT's own reader does.
    """
    file_name = str(handle.GetName())
    tree = _tree_in(handle, tree_name, file_name)
    tree.SetBranchStatus("*", 0)
    branches = []
    for name in branch_names:
        branch = tree.GetBranch(name)
        if branch is None:
            raise RuntimeError(
                f"Could not retrieve branch '{name}' from tree '{tree.GetName()}' in file "
                f"'{file_name}'"
            )
        branch.SetStatus(1)
        branches.append(branch)
    wanted = _range_of(tree, span or EntryRange(), file_name)
    uncompressed, compressed = 0, 0
    for branch in branches:
        one, two = _branch_bytes(tree, str(branch.GetName()), wanted)
        uncompressed += one
        compressed += two
    return ByteData(uncompressed, compressed)


def EvalThroughputST(d: Any) -> Result:
    """``EvalThroughputST``: every file read in turn, on this thread."""
    data = _data(d)
    clock = _Clock()
    names = _per_file_branch_names(data)
    uncompressed, compressed = 0, 0
    for index, file_name in enumerate(data.fFileNames):
        handle = _opened(file_name)
        try:
            clock.start()
            one, two = ReadTree(handle, _tree_name(data, index), names[index])
            clock.stop()
        finally:
            handle.Close()
        uncompressed += one
        compressed += two
    return Result(clock.real, clock.cpu, 0.0, 0.0, uncompressed, compressed, 0)


def GetClusters(d: Any) -> list[list[EntryRange]]:
    """``GetClusters``: each file's clusters of entries, as the file itself cut them."""
    data = _data(d)
    per_file = []
    for index, file_name in enumerate(data.fFileNames):
        per_file.append(_clusters_of(file_name, _tree_name(data, index)))
    return per_file


def _clusters_of(file_name: str, tree_name: str) -> list[EntryRange]:
    """One file's clusters: where each begins and where the next begins, up to its end."""
    try:
        handle = _opened(file_name)
    except RuntimeError as why:
        raise RuntimeError(f"There was a problem opening file '{file_name}'") from why
    with _close_after(handle) as opened:
        tree = _tree_in(opened, tree_name, file_name)
    entries, walker, spans = int(tree.GetEntries()), tree.GetClusterIterator(0), []
    start = walker.Next()
    while start < entries:
        spans.append(EntryRange(start, walker.GetNextEntry()))
        start = walker.Next()
    return spans


def MergeClusters(clusters: list[list[EntryRange]], max_tasks: int) -> list[list[EntryRange]]:
    """``MergeClusters``: each file's clusters lumped together, a task each.

    ROOT aims at ``max_tasks`` tasks a file and spreads what is left over the first of them,
    so that a file cut into more clusters than it needs is read as few large ranges.
    """
    merged = []
    for spans in clusters:
        count = len(spans)
        folds = count // max_tasks
        if folds == 0:
            merged.append(list(spans))
            continue
        reminder, lumped, at = count % max_tasks, [], 0
        while at < count:
            start = spans[at].fStart
            at += folds - 1
            if reminder > 0:
                at += 1
                reminder -= 1
            lumped.append(EntryRange(start, spans[at].fEnd))
            at += 1
        merged.append(lumped)
    return merged


def _pool_size(n_threads: int) -> int:
    """How many threads a run really gets: ROOT caps the request at the machine's own."""
    return max(1, min(int(n_threads), _MACHINE_THREADS))


def _tasks_per_file(data: Data, threads: int) -> int:
    """``ceil(hint * threads / files)``: the tasks a file is cut into, as ROOT works it out."""
    from .processors import TTreeProcessorMT

    hint = int(TTreeProcessorMT.GetTasksPerWorkerHint())
    return max(1, math.ceil(float(hint * threads) / float(len(data.fFileNames))))


class _Handles:
    """One open file per thread, as ROOT's slot stack keeps one per worker.

    A range belonging to the file already open on this thread is read from it; another
    file is opened in that file's place, and every handle is shut when the run ends.
    """

    __slots__ = ("_local", "_opened")

    def __init__(self) -> None:
        self._local = threading.local()
        self._opened: list[Any] = []

    def for_file(self, file_name: str) -> Any:
        held = getattr(self._local, "handle", None)
        if held is None or str(held.GetName()) != file_name:
            held = _opened(file_name)
            self._local.handle = held
            self._opened.append(held)
        return held

    def __enter__(self) -> _Handles:
        return self

    def __exit__(self, *why: Any) -> None:
        for handle in self._opened:
            handle.Close()


def _read_spans(
    data: Data, ranges: list[list[EntryRange]], names: list[list[str]], threads: int
) -> ByteData:
    """Every task of every file, read on ``threads`` threads, its bytes added up."""
    where = [(index, span) for index, spans in enumerate(ranges) for span in spans]
    if not where:
        return ByteData(0, 0)
    with _Handles() as opened, ThreadPoolExecutor(max_workers=threads) as pool:

        def one(task: tuple[int, EntryRange]) -> ByteData:
            index, span = task
            handle = opened.for_file(data.fFileNames[index])
            return ReadTree(handle, _tree_name(data, index), names[index], span)

        return _summed(pool.map(one, where))


def _summed(each: Iterable[ByteData]) -> ByteData:
    """The two sums of a set of reads."""
    uncompressed = compressed = 0
    for one in each:
        uncompressed += one.fUncompressedBytesRead
        compressed += one.fCompressedBytesRead
    return ByteData(uncompressed, compressed)


def EvalThroughputMT(d: Any, n_threads: int) -> Result:
    """``EvalThroughputMT``: the files cut into tasks and read on a pool of threads."""
    data = _data(d)
    threads = _pool_size(n_threads)
    if threads != n_threads:
        print(
            f"Running with {threads} threads even though {n_threads} were requested.",
            file=sys.stderr,
        )
    setup = _Clock().start()
    ranges = MergeClusters(GetClusters(data), _tasks_per_file(data, threads))
    setup.stop()
    print(f"Total number of tasks: {sum(len(spans) for spans in ranges)}")
    names = _per_file_branch_names(data)
    with _Clock().start() as reading:
        read = _read_spans(data, ranges, names, threads)
    return Result(
        reading.real,
        reading.cpu,
        setup.real,
        setup.cpu,
        read.fUncompressedBytesRead,
        read.fCompressedBytesRead,
        threads,
    )


def EvalThroughput(d: Any, n_threads: int = 0) -> Result:
    """``EvalThroughput``: what reading these trees' branches costs, and how many bytes.

    What was asked for is checked first, as ROOT checks it: a run with no tree, no file or no
    branch name, or with a tree name per file and not one per file, is a mistake the program
    stops for rather than a run that reads nothing.
    """
    data = _data(d)
    _checked(data)
    return EvalThroughputMT(data, n_threads) if n_threads > 0 else EvalThroughputST(data)


def _checked(data: Data) -> None:
    """ROOT's four complaints about what ``EvalThroughput`` was given, in its own order."""
    if not data.fTreeNames:
        print("Please provide at least one tree name", file=sys.stderr)
        _terminate()
    if not data.fFileNames:
        print("Please provide at least one file name", file=sys.stderr)
        _terminate()
    if not data.fBranchNames:
        print("Please provide at least one branch name", file=sys.stderr)
        _terminate()
    if len(data.fTreeNames) not in (1, len(data.fFileNames)):
        print("Please provide either one tree name or as many as the file names", file=sys.stderr)
        _terminate()


def PrintThroughput(r: Result) -> None:
    """``PrintThroughput``: what ``rootreadspeed`` says about a run it finished."""
    print(f"Thread pool size:\t\t{r.fThreadPoolSize}")
    if r.fMTSetupRealTime > 0.0:
        print(f"Real time to setup MT run:\t{r.fMTSetupRealTime} s")
        print(f"CPU time to setup MT run:\t{r.fMTSetupCpuTime} s")
    print(f"Real time:\t\t\t{r.fRealTime} s")
    print(f"CPU time:\t\t\t{r.fCpuTime} s")
    print(f"Uncompressed data read:\t\t{r.fUncompressedBytesRead} bytes")
    print(f"Compressed data read:\t\t{r.fCompressedBytesRead} bytes")
    effective = max(r.fThreadPoolSize, 1)
    print(f"Uncompressed throughput:\t{r.fUncompressedBytesRead // r.fRealTime / 1024 / 1024} MB/s")
    print(f"\t\t\t\t{r.fUncompressedBytesRead / r.fRealTime / 1024 / 1024 / effective} "
          f"MB/s/thread for {effective} threads")  # fmt: skip
    print(f"Compressed throughput:\t\t{r.fCompressedBytesRead // r.fRealTime / 1024 / 1024} MB/s")
    print(f"\t\t\t\t{r.fCompressedBytesRead / r.fRealTime / 1024 / 1024 / effective} "
          f"MB/s/thread for {effective} threads\n")  # fmt: skip
    efficiency = (r.fCpuTime / effective) / r.fRealTime
    print(f"CPU Efficiency: \t\t{efficiency * 100}%")
    if efficiency > 0.80:
        print("Reading data is likely CPU bound (decompression).")
    elif efficiency < 0.50:
        print("Reading data is likely I/O bound.")
    else:
        print("Reading data is likely balanced (more threads may help though).")
    print("For details run with the --help command.")


class _Parsing:
    """``ParseArgs``' state: the words read so far, and where the next word belongs."""

    def __init__(self) -> None:
        self.trees: list[str] = []
        self.files: list[str] = []
        self.branches: list[str] = []
        self.use_regex = False
        self.all_branches = False
        self.threads = 0
        #: Which of ``--trees``, ``--files``, ``--branches`` the following names belong to.
        self.where = "none"
        #: Which of ``--all-branches``, ``--branches``, ``--branches-regex`` was given.
        self.branch_state = "none"
        #: Set when the arguments make no sense, which ends the reading of them.
        self.broken = False

    def flag(self, arg: str) -> None:
        """One word that is not a value: a switch, or a complaint about a word that is not."""
        if arg in _FLAGS:
            getattr(self, _FLAGS[arg])(arg)
        elif arg.startswith("-"):
            print(f"Unrecognized option '{arg}'", file=sys.stderr)
            self.broken = True
        else:
            self.value(arg)

    def value(self, arg: str) -> None:
        """One word that is a value: a name for the switch before it, or a number for one."""
        if self.where == "trees":
            self.trees.append(arg)
        elif self.where == "files":
            self.files.append(arg)
        elif self.where == "branches":
            self.branches.append(arg)
        elif self.where == "threads":
            self.threads, self.where = int(arg), "none"
        elif self.where == "tasks":
            _set_tasks_per_worker(int(arg))
            self.where = "none"
        else:
            print(f"Unrecognized option '{arg}'", file=sys.stderr)
            self.broken = True

    def _trees(self, arg: str) -> None:
        self.where = "trees"

    def _files(self, arg: str) -> None:
        self.where = "files"

    def _branches(self, arg: str) -> None:
        self.where = "branches"
        self._choose("regular")

    def _branches_regex(self, arg: str) -> None:
        self.where = "branches"
        self.use_regex = True
        self._choose("regex")

    def _all_branches(self, arg: str) -> None:
        self.where = "none"
        self.branches, self.use_regex = [".*"], True
        self._choose("all")

    def _threads(self, arg: str) -> None:
        self.where = "threads"

    def _tasks(self, arg: str) -> None:
        self.where = "tasks"

    def _choose(self, state: str) -> None:
        """One of the three branch switches, which are exclusive - and ROOT's refusal."""
        if self.branch_state not in ("none", state):
            print(
                "Options --all-branches, --branches, and --branches-regex are mutually "
                "exclusive. You can use only one.",
                file=sys.stderr,
            )
            self.broken = True
        self.branch_state, self.all_branches = state, state == "all"

    def args(self) -> Args:
        """What was read, as the run sees it."""
        data = Data(self.trees, self.files, self.branches, self.use_regex)
        return Args(data, self.threads, self.all_branches, not self.broken)


#: The switches of ``rootreadspeed``, and the reading each one does.
_FLAGS = {
    "--trees": "_trees",
    "--files": "_files",
    "--branches": "_branches",
    "--branches-regex": "_branches_regex",
    "--all-branches": "_all_branches",
    "--threads": "_threads",
    "--tasks-per-worker": "_tasks",
}


def _set_tasks_per_worker(count: int) -> None:
    """``--tasks-per-worker``: the hint ``TTreeProcessorMT`` cuts the work by."""
    from .processors import TTreeProcessorMT

    TTreeProcessorMT.SetTasksPerWorkerHint(count)


def ParseArgs(args: Any) -> Args:
    """``ParseArgs``: the words ``rootreadspeed`` was run with, read into an :class:`Args`.

    ``--help``, ``-h`` and no arguments at all print ROOT's usage and answer an ``Args`` that
    does not run; so do arguments that make no sense, which is what ``fShouldRun`` is for.
    """
    given = [str(word) for word in args]
    if len(given) < 2 or given[1] in ("--help", "-h"):
        _print_usage(given[1] == "--help" if len(given) > 1 else False)
        return Args()
    parsing = _Parsing()
    for word in given[1:]:
        parsing.flag(word)
    return parsing.args()


def _print_usage(long_help: bool) -> None:
    """ROOT's usage text, and for ``--help`` the arguments it explains."""
    said = USAGE + (ARG_USAGE if long_help else "")
    print(said)


#: How many threads this machine can run at once, which caps what a run is given.
_MACHINE_THREADS = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (
    os.cpu_count() or 1
)

#: ``ROOT::ReadSpeed``: the names a translation's ``using namespace ReadSpeed;`` looks in.
#: This module is that namespace, so ``ROOT.ReadSpeed.EvalThroughput`` is this function.
ReadSpeed = sys.modules[__name__]
