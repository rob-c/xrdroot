"""``ROOT.RDF.Experimental``: a dataset described sample by sample, and distributed RDF.

``RDatasetSpec`` says what a frame reads: samples, each trees in files with
a name and metadata of its own, friends read beside them, and the range of
entries to go through. ``RDataFrame(spec)`` reads it as a chain of the
samples' trees. ``Distributed`` is ``ROOT.RDF.Distributed`` under the name
ROOT 6.36 gave up, warning as ROOT does when it is used.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable
from typing import Any

import numpy as np

from ...cppstd.containers import string as StdString
from .treeutils import RFriendInfo, chain_of, file_names, tree_names

__all__ = [
    "RMetaData",
    "RSample",
    "REntryRange",
    "RDatasetSpec",
    "RetrieveSpecFromJson",
    "MoveOutSamples",
    "Experimental",
]


#: What ``RMetaData::GetI``, ``GetD`` and ``GetS`` each take a value to be: the Python type
#: ROOT's JSON holds it as, and the name ROOT's error gives the type.
KINDS = {"I": (int, "int"), "D": (float, "double"), "S": (str, "string")}

#: A getter given no default: ROOT's overload of one argument, which refuses a missing key.
_REQUIRED: Any = object()


class RMetaData:
    """``RMetaData``: a sample's metadata, a value for each key.

    ROOT keeps the values as JSON, so each is an integer, a floating-point number or a
    string - whichever it was added as - and is read back only as what it is: ``GetD`` of
    an integer is ROOT's ``std::logic_error``, as is any key that is not there when no
    default was given.
    """

    def __init__(self) -> None:
        self._values: dict[str, Any] = {}

    def Add(self, key: Any, value: Any) -> None:
        """``Add(key, value)``: the value under ``key``, in place of any other there."""
        self._values[str(key)] = _json_value(value)

    def _get(self, key: Any, default: Any, letter: str) -> Any:
        kind, named = KINDS[letter]
        if str(key) not in self._values:
            if default is _REQUIRED:
                raise RuntimeError(f"No key with name {key} in the metadata object.")
            return kind(default)
        found = self._values[str(key)]
        if type(found) is not kind:
            raise RuntimeError(f"Metadata value found at key '{key}' is not of type {named}.")
        return found

    def GetI(self, key: Any, defaultVal: Any = _REQUIRED) -> int:
        return int(self._get(key, defaultVal, "I"))

    def GetD(self, key: Any, defaultVal: Any = _REQUIRED) -> float:
        return float(self._get(key, defaultVal, "D"))

    def GetS(self, key: Any, defaultVal: Any = _REQUIRED) -> str:
        return str(self._get(key, defaultVal, "S"))

    def Dump(self, key: Any) -> str:
        """``Dump(key)``: the value as JSON spells it - a string in its quotes - and
        ``null`` for a key that is not there, which ROOT's JSON then has, as nothing."""
        return json.dumps(self._values.setdefault(str(key), None), ensure_ascii=False)


def _json_value(value: Any) -> Any:
    """A value as ROOT's three ``Add`` overloads keep it: an ``int``, a ``double`` or a
    string - a C++ string, or a NumPy number, as Python's own."""
    if isinstance(value, (bool, int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value)
    return str(value)


#: ROOT's ``std::logic_error`` for tree names that are neither one nor one for each file.
MISMATCH = "Mismatch between number of trees and file globs."


def _is_text(given: Any) -> bool:
    """Is this one string - Python's, or the ``std::string`` a C++ program passes?"""
    return isinstance(given, (str, StdString))


def _names(given: Any) -> list[str]:
    """One name, or several - a list, a tuple or a vector of them - as a list."""
    if _is_text(given):
        return [str(given)]
    return [str(each) for each in given]


def _is_pairs(given: Any) -> bool:
    """Is this ROOT's ``vector<pair<string, string>>`` - each a tree's name with where its
    file is - rather than a name or a list of names?"""
    return not _is_text(given) and not any(_is_text(each) for each in given)


def _trees_and_files(treeNames: Any, fileNameGlobs: Any) -> tuple[list[str], list[str]]:
    """The tree to read in each file: one name for all of them, or one each."""
    trees, files = _names(treeNames), _names(fileNameGlobs)
    if len(trees) != 1 and len(trees) != len(files):
        raise RuntimeError(MISMATCH)
    return (trees * len(files) if len(trees) == 1 else trees), files


class RSample:
    """``RSample``: trees of a name, or of a name each, in files, with metadata.

    ROOT's four constructors are taken: a tree in a file, a tree in several files, pairs
    of a tree and its file, and trees with their files. A file's name may be a glob, and
    - as in ROOT, which adds each to a ``TChain`` to find out - what the sample then
    names is the files the glob matches, in a chain's order.
    """

    def __init__(
        self, sampleName: Any, treeNames: Any, fileNameGlobs: Any = None, metaData: Any = None
    ) -> None:
        self._name = str(sampleName)
        if fileNameGlobs is None or isinstance(fileNameGlobs, RMetaData):
            metaData = fileNameGlobs
            pairs = [_names(pair) for pair in treeNames]
            trees, files = [pair[0] for pair in pairs], [pair[1] for pair in pairs]
        else:
            trees, files = _trees_and_files(treeNames, fileNameGlobs)
        chain = chain_of(trees, files, None)
        self._trees, self._files = tree_names(chain), file_names(chain)
        self._meta = RMetaData() if metaData is None else metaData
        self._id = 0

    def GetSampleName(self) -> str:
        return self._name

    def GetTreeNames(self) -> list[str]:
        return list(self._trees)

    def GetFileNameGlobs(self) -> list[str]:
        return list(self._files)

    def GetMetaData(self) -> RMetaData:
        return self._meta

    def GetSampleId(self) -> int:
        """Which of its specification's samples this is, counting from zero."""
        return self._id

    def SetSampleId(self, id: int) -> None:
        self._id = int(id)

    def __eq__(self, other: object) -> bool:
        """Samples of the same name are the same sample, as ROOT compares them."""
        return isinstance(other, RSample) and other._name == self._name

    def __hash__(self) -> int:
        return hash(self._name)


#: ROOT's ``std::numeric_limits<Long64_t>::max()``: where a range with no end ends.
NO_END = 2**63 - 1


class REntryRange:
    """``RDatasetSpec::REntryRange``: the entries of the dataset as a whole that a frame goes
    through, from ``fBegin`` up to ``fEnd`` - ROOT's largest ``Long64_t`` when it has no end.

    Made of nothing it is every entry, of one number the entries before it, and of two
    those from the first up to the second, as ROOT's three constructors make it.
    """

    def __init__(self, first: Any = None, second: Any = None) -> None:
        self.fBegin = 0
        self.fEnd = NO_END
        if second is not None:
            self.fBegin, self.fEnd = int(first), int(second)
        elif first is not None:
            self.fEnd = int(first)
        if self.fBegin > self.fEnd:
            raise RuntimeError(
                "The starting entry cannot be larger than the ending entry in the "
                "creation of a dataset specification."
            )

    def __repr__(self) -> str:
        return f"<REntryRange {self.fBegin} to {'the end' if self.fEnd == NO_END else self.fEnd}>"


def _entry_range(given: Any) -> REntryRange:
    """The range a spec is given: ROOT's own, the braces C++ makes one of, or xrdroot's
    ``(begin, None)`` for one with no end."""
    if isinstance(given, REntryRange):
        return given
    bounds = [] if given is None else list(given)
    if len(bounds) == 2 and bounds[1] is None:
        return REntryRange(bounds[0], NO_END)
    return REntryRange(*bounds)


def _own(source: Any) -> None:
    """A spec's chain was made for its frame alone, which is therefore the one to close it:
    the files of the samples and, read beside them, those of every friend."""
    from ...rdf.patchwork import Befriended
    from ...rdf.sources import Table

    if isinstance(source, Befriended):
        for part in [source.main, *(friend.source for friend in source.friends)]:
            _own(part)
    if isinstance(source, (Table, Befriended)):
        source.owned = True


def _friend_lines(name: str, alias: str, paths: list[str], subnames: list[str]) -> list[str]:
    """ROOT's lines for one friend of a dataset: its name and, where that is another, the
    alias it is known by, then either its one file or a line for each file's own tree."""
    head = "  " + name
    if alias and alias != name:
        head += f" ({alias})"
    if len(paths) == 1:
        return [f"{head} {paths[0]}"]
    return [head, *(f"    {tree} {path}" for tree, path in zip(subnames, paths, strict=True))]


class RDatasetSpec:
    """``RDatasetSpec``: the samples a frame reads, their friends and the range of entries."""

    REntryRange = REntryRange

    def __init__(self) -> None:
        self._samples: list[RSample] = []
        self._friends = RFriendInfo()
        self._range: tuple[int, int | None] = (0, None)

    def AddSample(self, sample: Any) -> RDatasetSpec:
        """``AddSample(sample)``: a copy of the sample - or one made of the braces a C++
        program gives - numbered by where it is among the spec's."""
        added = copy.copy(sample) if isinstance(sample, RSample) else RSample(*sample)
        added.SetSampleId(len(self._samples))
        self._samples.append(added)
        return self

    def WithGlobalRange(self, entryRange: Any = None) -> RDatasetSpec:
        given = _entry_range(entryRange)
        self._range = (given.fBegin, None if given.fEnd == NO_END else given.fEnd)
        return self

    def WithGlobalFriends(
        self, treeNames: Any, fileNameGlobs: Any = "", alias: Any = ""
    ) -> RDatasetSpec:
        """``WithGlobalFriends``: a friend of the whole dataset, under ``alias`` - a tree in
        a file or in several, trees with their files, or pairs of a tree and its file,
        which then come with the alias alone.

        A friend whose trees are of more than one name - the pairs, or a tree for each file -
        is one chain with no name of its own, as ``TChain()`` has none: ROOT reads its
        columns as the alias alone names them, which unnamed are the columns' own.
        """
        if _is_pairs(treeNames):
            alias = fileNameGlobs
            pairs = [_names(pair) for pair in treeNames]
            trees, files = [pair[0] for pair in pairs], [pair[1] for pair in pairs]
            named = ""  # ROOT adds the pairs as one chain, which has no name to be called by
        else:
            trees, files = _trees_and_files(treeNames, fileNameGlobs)
            named = trees[0] if len(set(trees)) == 1 else ""
        self._friends.add(named, str(alias) or named, files, trees)
        return self

    def GetSampleNames(self) -> list[str]:
        return [sample.GetSampleName() for sample in self._samples]

    def GetTreeNames(self) -> list[str]:
        return [tree for sample in self._samples for tree in sample.GetTreeNames()]

    def GetFileNameGlobs(self) -> list[str]:
        return [file for sample in self._samples for file in sample.GetFileNameGlobs()]

    def GetSamples(self) -> list[RSample]:
        return list(self._samples)

    def MoveOutSamples(self) -> list[RSample]:
        """The samples, moved out as C++ moves them: the spec is left with none."""
        moved, self._samples = self._samples, []
        return moved

    def GetEntryRangeBegin(self) -> int:
        return self._range[0]

    def GetEntryRangeEnd(self) -> int:
        """Where the range ends: ROOT's largest ``Long64_t`` when it has no end."""
        return NO_END if self._range[1] is None else self._range[1]

    def GetFriendInfo(self) -> RFriendInfo:
        return self._friends

    def shown(self, **options: Any) -> tuple[Any, int, int]:
        """xrdroot's frame of all the samples' trees, chained, and the range of its entries
        the spec asks for: where it begins, and where it ends in the data there is."""
        from ...rdf.distributed import source_of
        from ...rdf.sources import Joined
        from .frame import RDataFrame

        data = self._data()
        whole = RDataFrame(data, **options)._inner
        source = source_of(whole)
        _own(source)
        # Which sample each file of the chain is of: ``rdfsampleinfo_``'s name and metadata.
        source.samples = [each for each in self._samples for _ in each.GetFileNameGlobs()]
        if not isinstance(data, Joined):
            # ``Describe`` says what the specification is: a chain in its files and its friends,
            # which the frame's own source cannot say of itself - its chain is one of the files'
            # trees by then, and a friend of the whole dataset is no tree's friend. A
            # specification of RNTuples is ROOT's ``RNTupleDS``, whose own words are right.
            target: Any = source
            target.root_description = self.root_description
        begin, end = self._range
        entries = len(source)
        return whole, begin, entries if end is None else min(end, entries)

    def root_description(self) -> str:
        """``Describe``'s lines about the data: ROOT's ``TChain`` of the samples' files, which
        has no name, and then each friend of the whole dataset as ROOT writes one."""
        files = self.GetFileNameGlobs()
        where = (
            f" in file {files[0]}"
            if len(files) == 1
            else " in files\n" + "\n".join(f"  {name}" for name in files)
        )
        lines = [f"Dataframe from TChain{where}"]
        friends = list(zip(self._friends.fFriendNames, self._friends.fFriendFileNames,
                           self._friends.fFriendChainSubNames, strict=True))
        if friends:
            lines.append("with friend" + ("" if len(friends) == 1 else "s"))
        for (name, alias), paths, subnames in friends:
            lines.extend(_friend_lines(str(name), str(alias), paths, subnames))
        return "\n".join(lines)

    def _data(self) -> Any:
        """What the samples are read from: a chain of each one's trees - or, when what the
        first file calls the first name is an RNTuple, the RNTuples of that one name in
        every file, as ``RLoopManager::ChangeSpec`` tells the two apart and refuses
        RNTuples of more names than one."""
        from ...rdf.sources import Joined, holds_ntuple

        trees, files = self.GetTreeNames(), self.GetFileNameGlobs()
        if not trees or not holds_ntuple(trees[0], files[0]):
            return chain_of(trees, files, self._friends, named=False)
        if len(set(trees)) > 1:
            raise RuntimeError(SEVERAL_NTUPLES)
        return Joined(trees[0], files)

    def frame(self, **options: Any) -> Any:
        """xrdroot's frame of the samples' trees, chained, through the range of entries."""
        from ... import rdf as _rdf
        from ...rdf.distributed import source_of
        from .entryrange import EntryRange

        whole, begin, stop = self.shown(**options)
        if self._range == (0, None):
            return whole
        window = EntryRange(
            source_of(whole), begin, stop, self._range,
            options.get("workers") is None and int(_rdf.GetThreadPoolSize()) > 1,
        )  # fmt: skip
        return _rdf.RDataFrame(window, **options)


#: ROOT's ``std::runtime_error`` for samples whose RNTuples are not all of one name.
SEVERAL_NTUPLES = (
    "More than one RNTuple name was found, please make sure to use RNTuples with the same name."
)

#: ROOT's ``std::runtime_error`` for a specification that names no sample.
NO_SAMPLES = """The input specification does not contain any samples. Please provide the \
samples in the specification like:
{
   "samples": {
      "sampleA": {
         "trees": ["tree1", "tree2"],
         "files": ["file1.root", "file2.root"],
         "metadata": {"lumi": 1.0, }
      },
      "sampleB": {
         "trees": ["tree3", "tree4"],
         "files": ["file3.root", "file4.root"],
         "metadata": {"lumi": 0.5, }
      },
      ...
   },
})"""

#: What a sample of a JSON specification must say, and ROOT's name for each in its error.
REQUIRED = {"trees": "tree names", "files": "files"}


def _json_metadata(given: dict[str, Any]) -> RMetaData:
    """A sample's ``"metadata"``: strings, integers and floating-point numbers by key."""
    made = RMetaData()
    for key, value in given.items():
        if type(value) not in (str, int, float):
            raise RuntimeError("The metadata keys can only be of type [string|int|double].")
        made.Add(key, value)
    return made


def _json_sample(name: str, given: dict[str, Any]) -> RSample:
    for key, called in REQUIRED.items():
        if key not in given:
            raise RuntimeError(f"A list of {called} must be provided for sample {name}.")
    metadata = _json_metadata(given["metadata"]) if "metadata" in given else None
    return RSample(name, list(given["trees"]), list(given["files"]), metadata)


def MoveOutSamples(spec: RDatasetSpec) -> list[RSample]:
    """``ROOT::Internal::RDF::MoveOutSamples``: the spec's samples, which it then has not."""
    return spec.MoveOutSamples()


def RetrieveSpecFromJson(jsonFile: Any) -> RDatasetSpec:
    """``ROOT::Internal::RDF::RetrieveSpecFromJson``: the specification a JSON file describes.

    ``"samples"`` gives each sample by name - its ``"trees"``, its ``"files"`` and, when it
    has any, its ``"metadata"`` - ``"friends"`` the trees and files of each friend by its
    alias, and ``"range"`` the entries to go through: where they end, or where they begin
    and end. The samples are added in the file's order, and the refusals are ROOT's.
    """
    with open(str(jsonFile), encoding="utf-8") as file:
        full = json.load(file)
    if not full.get("samples"):
        raise RuntimeError(NO_SAMPLES)
    spec = RDatasetSpec()
    for name, sample in full["samples"].items():
        spec.AddSample(_json_sample(name, sample))
    for alias, friend in full.get("friends", {}).items():
        trees, files = list(friend["trees"]), list(friend["files"])
        if len(files) != len(trees) and len(trees) > 1:
            raise RuntimeError("Mismatch between trees and files in a friend.")
        if len(files) == len(trees):
            # ROOT's own ``RetrieveSpecFromJson`` adds a friend as the pairs of a tree and
            # its file: one chain of them, which is a friend with no name of its own.
            pairs = list(zip(trees, files, strict=True))
            spec.WithGlobalFriends(pairs, alias)
        else:  # one tree, in each of several files
            spec.WithGlobalFriends(trees, files, alias)
    bounds = list(full.get("range", []))
    if len(bounds) in (1, 2):
        spec.WithGlobalRange(REntryRange(*bounds))
    return spec


#: How many partial 3-D histograms ROOT fills in parallel and merges - a setting about how
#: the filling is split, not about what is filled, so xrdroot keeps the number and fills the
#: one histogram it fills.
TH3_THREADS = 1


class _Experimental:
    """``ROOT.RDF.Experimental``."""

    RDatasetSpec = RDatasetSpec
    RSample = RSample
    RMetaData = RMetaData

    @staticmethod
    def AddProgressBar(frame: Any) -> None:
        """``Experimental::AddProgressBar``: a progress bar for a frame's event loops.

        ROOT draws a bar as the loop goes, on a terminal; a run nobody watches has one line
        of it at the end - the bar, how long the run took, the entries and their rate -
        printed on ``std::cout`` when the frame's first result is computed, which is what a
        macro capturing ``std::cout`` reads.
        """
        from .frame import progress_bar

        progress_bar(frame._inner._graph)

    @staticmethod
    def ThreadsPerTH3(threads: Any) -> None:
        """``Experimental::ThreadsPerTH3``: how many partial ``TH3``s an event loop fills and
        merges. ROOT's number says how the filling is split; what it fills - the entries, the
        means of each axis and every bin's content - is the same histogram xrdroot fills in
        one pass, so the number is kept and the one histogram is filled."""
        global TH3_THREADS
        TH3_THREADS = int(threads)

    @staticmethod
    def FromSpec(jsonFile: Any, executor: Any = None) -> Any:
        """``Experimental::FromSpec``: a frame of the dataset a JSON file specifies - its
        samples with their metadata, its friends and its range of entries. Given an
        ``executor``, as PyROOT takes one, the frame is a distributed one of that cluster."""
        if executor is not None:
            from .. import _distrdf

            return _distrdf.FromSpec(jsonFile, executor=executor)
        from .frame import RDataFrame

        return RDataFrame(RetrieveSpecFromJson(jsonFile))

    @staticmethod
    def VariationsFor(result: Any) -> Any:
        """``Experimental::VariationsFor``: a booked result with each variation of the
        columns it depends on, by key (see :mod:`.vary`)."""
        from .vary import varied

        return varied(result)

    def __getattr__(self, name: str) -> Any:
        if name == "Distributed":
            from .. import _distrdf

            return _distrdf.distributed_module(experimental=True)
        raise AttributeError(f"ROOT has RDF.Experimental.{name}; xrdroot.pyroot does not yet")

    def __repr__(self) -> str:
        return "<namespace ROOT::RDF::Experimental>"

    def __dir__(self) -> Iterable[str]:
        return [*super().__dir__(), "Distributed"]


#: ``ROOT.RDF.Experimental``.
Experimental = _Experimental()
