"""``TFileMerger``: the merging ``hadd`` does, from ROOT's API.

A merger collects input files and one output file, and ``Merge`` writes every
object of every input into the output. ``PartialMerge`` merges what has been
added so far - into an output that is already there, which is what ``hadd -a``
does and what the merging tutorial asks for with ``kIncremental`` - and
``Reset`` forgets the inputs so the same merger can be given the next batch.

The work itself is :func:`xrdroot.merge`, so a merged file is the file ``hadd``
would have written: the same cycles, the same basket layout, the same
compression.
"""

from __future__ import annotations

import io
from typing import Any

from ...file import open_root
from ...merging.files import merge as _merge
from .messages import message

__all__ = ["TFileMerger", "TFileMergerOutput"]


class TFileMergerOutput:
    """The merger's output, as ROOT's ``GetOutputFile`` hands it over: a file by name."""

    def __init__(self, name: str) -> None:
        self._name = name

    def GetName(self) -> str:
        return self._name

    def GetTitle(self) -> str:
        return self._name

    def __repr__(self) -> str:
        return f"<TFileMergerFile {self._name!r}>"


class TFileMerger:
    """``TFileMerger``: inputs merged into one output file, as ``hadd`` merges them.

    The flags are ROOT's own ``EPartialMergeType`` bits and combine with ``|``:
    ``kAll`` merges everything, ``kIncremental`` merges into an output already
    there, and ``kOnlyListed``/``kSkipListed`` take or leave the names a run of
    ``AddObjectNames`` listed - a listed directory going whole. ``kNoTrees`` is
    this library's own bit (ROOT's enum leaves ``BIT(0)`` unused), and the
    fast tree merge is the only one this library has - so asking for it changes
    nothing. ``kResetable``/``kNonResetable`` make no difference: everything
    mergeable is merged either way, as ``kAll`` says.
    """

    kRegular = 0
    kNoTrees = 1  # this library's own: BIT(0) is the one ROOT's enum leaves unused
    kIncremental = 2
    kResetable = 4
    kNonResetable = 8
    kDelayWrite = 16
    kAll = 12  # kResetable | kNonResetable, as ROOT's enum spells it
    kAllIncremental = 14
    kOnlyListed = 32
    kSkipListed = 64
    kKeepCompression = 128

    def __init__(self, is_local: bool = True, histo_one_go: bool = True) -> None:
        """ROOT's two flags: local copies of remote inputs, and histograms merged in one go.

        Neither changes what is written here - an input is read where it is and
        a histogram is merged as any other object is - so both are kept and
        nothing reads them back.
        """
        self._is_local = bool(is_local)
        self._histo_one_go = bool(histo_one_go)
        self._inputs: list[Any] = []
        self._names: list[str] = []
        self._output: str | None = None
        self._fast = True
        self._notrees = False
        self._max_opened = 500
        self._options = TFileMerger.kAll
        self._said: int | str = self._options

    # --- what to merge -------------------------------------------------------

    def OutputFile(
        self, name: Any, xrootd: Any = False, compression: Any = None
    ) -> bool:
        """``OutputFile``: where the merged file goes (2- or 3-argument ROOT overloads)."""
        self._output = str(name)
        return True

    def GetOutputFile(self) -> TFileMergerOutput | None:
        """``GetOutputFile``: the output's own object, or nothing before one is named."""
        return None if self._output is None else TFileMergerOutput(self._output)

    def AddFile(self, source: Any, adopt: bool = True) -> bool:
        """``AddFile``: one more input, named, open ``TFile``, or in-memory ``TMemFile``."""
        memory = getattr(source, "_memory", None)
        if memory is not None:
            self._inputs.append(open_root(io.BytesIO(memory.getvalue())))
            return True
        opened = getattr(source, "GetName", None)
        self._inputs.append(str(opened() if callable(opened) else source))
        return True

    def AddFileImpl(self, source: Any) -> bool:
        """``AddFileImpl``: what a Python-side caller adds, as ``AddFile`` takes it."""
        return self.AddFile(source)

    def AddObjectNames(self, names: Any) -> None:
        """``AddObjectNames``: names to merge only, or to skip - blank-separated in one
        string, or one call at a time, as the tutorial does both. A directory's name
        takes its whole content, which the merge's ``only``/``skip`` lists give."""
        self._names.extend(str(names).split())

    def ClearObjectNames(self) -> None:
        """``ClearObjectNames``: forget the list, as ROOT's merger forgets it."""
        self._names.clear()

    def SetFastMethod(self, fast: bool = True) -> None:
        """``SetFastMethod``: this library merges trees the fast way only, so the flag is kept."""
        self._fast = bool(fast)

    def GetFastMethod(self) -> bool:
        """``GetFastMethod``: whether fast tree merging is enabled."""
        return self._fast

    def SetNotrees(self, notrees: bool = True) -> None:
        """``SetNotrees``: toggle skipping trees during :meth:`Merge`."""
        self._notrees = bool(notrees)

    def GetNotrees(self) -> bool:
        """``GetNotrees``: whether trees are excluded from merging."""
        return self._notrees

    def SetMaxOpenedFiles(self, newmax: int) -> None:
        """``SetMaxOpenedFiles``: record the maximum number of simultaneously open files."""
        self._max_opened = max(int(newmax), 2)

    def GetMaxOpenedFiles(self) -> int:
        """``GetMaxOpenedFiles``: configured file-descriptor cap."""
        return self._max_opened

    def AddAdoptFile(self, source: Any) -> bool:
        """``AddAdoptFile``: add an already-open file to the merger."""
        return self.AddFile(source, adopt=True)

    def Cp(self, src: Any, dst: Any, progressbar: bool = False) -> bool:
        """``Cp(src, dst)``: copy ``src`` to ``dst`` via :meth:`TFile.Cp`."""
        from .files import TFile

        return bool(TFile.Cp(src, dst, progressbar=progressbar))

    def SetCompressionAlgorithm(self, algorithm: Any = 0) -> None:
        """``SetCompressionAlgorithm``: kept; the merged file keeps its inputs' compression."""

    def SetMsgLevel(self, level: Any = 0) -> None:
        """``SetMsgLevel``: how much ROOT reports while merging - nothing, here."""

    def SetPrintLevel(self, level: Any = 0) -> None:
        """``SetPrintLevel``: what the merger prints as it goes - nothing, as ROOT's 0."""

    def SetMsgPrefix(self, prefix: Any = "TFileMerger") -> None:
        """``SetMsgPrefix``: the name ROOT's merger's own messages carry - it says none."""

    def SetMergeOptions(self, options: Any) -> None:
        """``SetMergeOptions``: what a later ``Merge`` merges with - the flags of
        ``PartialMerge``, or ROOT's words for how RNTuples whose fields differ are merged
        (``"rntuple.MergingMode=Union"``), which are kept: those merged here are alike."""
        self._said = options if isinstance(options, int) else str(options)
        if isinstance(options, int):
            self._options = options

    def GetMergeOptions(self) -> Any:
        """``GetMergeOptions``: what ``SetMergeOptions`` was given."""
        return self._said

    # --- merging -------------------------------------------------------------

    def PartialMerge(self, mode: int = kAll) -> bool:
        """``PartialMerge``: merge what has been added so far, leaving the merger usable.

        A ``mode`` of ``kAll`` or with ``kIncremental`` set merges into an output
        that is already there - each name in the place of what it was merged from,
        as ``hadd -a`` writes it - and ``kNoTrees`` leaves the trees out. What has
        been merged is forgotten, so that the next call merges only what is added after it.
        """
        if self._output is None or not self._inputs:
            return False
        flags = int(mode)
        trees = not flags & TFileMerger.kNoTrees
        only = self._names if flags & TFileMerger.kOnlyListed else None
        skip = self._names if flags & TFileMerger.kSkipListed else None
        done = _merge(self._output, list(self._inputs), append=True, trees=trees,
                      only_keys=only, skip_keys=skip)  # fmt: skip
        if "rntuple" in done.objects.values():
            message("Warning", "TFileMerger::MergeRecursive", "Merging RNTuples is experimental")
        self._inputs.clear()
        return True

    def Merge(self) -> bool:
        """``Merge``: everything added, into the output file."""
        mode = self._options | (TFileMerger.kNoTrees if self._notrees else 0)
        return self.PartialMerge(mode)

    def Reset(self) -> None:
        """``Reset``: forget the inputs, keeping the output, as the tutorial's loop does."""
        self._inputs.clear()

    def __enter__(self) -> TFileMerger:
        return self

    def __exit__(self, *why: Any) -> None:
        """Leaving the ``with`` merges whatever the block left unmerged."""
        if self._inputs:
            self.Merge()

    def __repr__(self) -> str:
        return f"<TFileMerger {len(self._inputs)} input(s) -> {self._output!r}>"
