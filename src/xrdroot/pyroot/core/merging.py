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
import os
from typing import Any

from ...file import open_root
from ...merging.files import merge as _merge
from ...merging.ntuples import FILTER, STRICT, UNION
from .directories import TDirectory
from .files import _OPEN, TFile, TMemFile
from .messages import message
from .troot import gROOT

__all__ = ["DEFAULT_COMPRESSION", "TFileMerger"]


#: The compression a merged file keeps when nothing says which to write: ROOT's
#: compiled-in default, which for this build is zstd at level 5 - the ``505`` a
#: ``DefaultCompression`` merge option names, as ROOT's own enum spells it.
DEFAULT_COMPRESSION = 505

#: The RNTuple merging modes ROOT's options may name, as ROOT spells them.
MERGING_MODES = ("Filter", "Strict", "Union")

#: The number the merging layer reads a mode by, by ROOT's name for it.
MODE_NUMBERS = {"Filter": FILTER, "Strict": STRICT, "Union": UNION}


def _merging_mode(name: str) -> str:
    """ROOT's name for an RNTuple merging mode, or a refusal for one it does not have."""
    wanted = name.strip().lower()
    for mode in MERGING_MODES:
        if mode.lower() == wanted:
            return mode
    raise ValueError(
        f"the RNTuple merging mode {name!r} is not one ROOT has: give Filter, Strict or Union"
    )


def _opened(name: str) -> TFile:
    """The output, open to be looked through and to have keys taken out of it between one merge
    and the next; whatever directory was current still is."""
    with TDirectory.TContext():
        return TFile(name, "UPDATE")


def _reopened(output: TFile) -> None:
    """The output closed for a merge to add to, the same object open again upon the result."""
    output._keys, output._subdirs, output._read = [], {}, {}
    output._open(output.GetName())
    gROOT.GetListOfFiles().Add(output)
    _OPEN[id(output)] = output


class TFileMerger:
    """``TFileMerger``: inputs merged into one output file, as ``hadd`` merges them.

    The flags are ROOT's own ``EPartialMergeType`` bits and combine with ``|``:
    ``kAll`` merges everything, ``kIncremental`` merges into an output already
    there, and ``kOnlyListed``/``kSkipListed`` take or leave the names a run of
    ``AddObjectNames`` listed - a listed directory going whole. ``kNoTrees`` is
    this library's own bit (ROOT's enum leaves ``BIT(0)`` unused), and the
    fast tree merge is the only one this library has - so asking for it changes
    nothing. ``kResetable`` alone merges the trees, which a client empties once
    they are merged, and ``kNonResetable`` alone everything else; both or
    neither merge everything, as ROOT's enum says of them.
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
        self._held: TFile | None = None
        #: The mode ``OutputFile`` was given, as ROOT's own file modes spell it.
        self._mode = ""
        #: Whether this merger has written its output already, since the first
        #: ``PartialMerge`` writes it afresh and the ones after it add to it.
        self._merged = False
        #: The compression a merged file is written at, or ``None`` for the first
        #: input's, which is what ``hadd`` does when no ``-f`` flag says otherwise.
        self._compression: int | None = None
        #: How RNTuples whose models differ are reconciled, as ROOT's own merge
        #: options say; anything but ``kUnion`` refuses them as before.
        self._rntuple_mode = "Filter"
        self._fast = True
        self._notrees = False
        self._max_opened = 500
        self._options = TFileMerger.kAll
        self._said: int | str = self._options

    # --- what to merge -------------------------------------------------------

    def OutputFile(self, name: Any, mode: Any = "RECREATE", compression: Any = None) -> bool:
        """``OutputFile``: where the merged file goes, and at what compression.

        ROOT has two overloads - ``OutputFile(name, xrootd, compression)`` and
        ``OutputFile(name, mode, compression)`` - and the second argument is a
        mode rather than a flag when it is a name such as ``"RECREATE"``.
        """
        self._let_go()
        self._output, path = None, str(name)
        how = mode.strip().upper() if isinstance(mode, str) and mode.strip() else (
            "RECREATE" if mode else "CREATE"
        )
        if how != "UPDATE" and os.path.exists(path):
            if how in ("CREATE", "NEW"):
                message("Error", "TFile::TFile", "file %s already exists", path)
                message("Error", "TFileMerger::OutputFile", "cannot open the MERGER output file ")
                return False
            os.remove(path)
        self._output = path
        self._mode = how
        self._merged = False
        if compression is not None:
            self._compression = int(compression)
        return True

    def GetOutputFile(self) -> TFile | None:
        """``GetOutputFile``: the output itself, open, or nothing before one is named."""
        if self._held is None and self._output is not None:
            self._held = _opened(self._output)
        return self._held

    def _let_go(self) -> None:
        """Close the output, if it was asked for, and forget it."""
        if self._held is not None:
            self._held.Close()
            self._held = None

    def AddFile(self, source: Any, adopt: bool = True) -> bool:
        """``AddFile``: one more input, named, open ``TFile``, or in-memory ``TMemFile``."""
        if isinstance(source, TMemFile):
            self._inputs.append(open_root(io.BytesIO(source._snapshot())))
            return True
        from .strings import TString

        opened = None if isinstance(source, TString) else getattr(source, "GetName", None)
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
        """``SetMergeOptions``: what a later ``PartialMerge`` merges with.

        ROOT takes either the ``EPartialMergeType`` flags as a number or ROOT's own
        configuration words as a string: ``DefaultCompression`` writes the merged
        file at ROOT's compiled-in default rather than at its first input's, and
        ``rntuple.MergingMode=Filter|Strict|Union`` says how RNTuples whose models
        differ are reconciled.
        """
        if isinstance(options, (str, bytes)) or hasattr(options, "Data"):
            self._said = str(options)
            self._named_options(self._said)
            return
        self._said = int(options)
        self._options = int(options)

    def _named_options(self, words: str) -> None:
        """One word list of options, each read as ROOT's configuration words are."""
        for word in words.split():
            lowered = word.lower()
            if lowered == "defaultcompression":
                self._compression = DEFAULT_COMPRESSION
            elif lowered == "notrees":
                self._notrees = True
            elif lowered.startswith("rntuple.mergingmode="):
                self._rntuple_mode = _merging_mode(word.split("=", 1)[1])

    def GetMergeOptions(self) -> Any:
        """``GetMergeOptions``: what ``SetMergeOptions`` was given."""
        return self._said

    # --- merging -------------------------------------------------------------

    def PartialMerge(self, mode: int = kAll) -> bool:
        """``PartialMerge``: merge what has been added so far, leaving the merger usable.

        A ``mode`` of ``kAll`` or with ``kIncremental`` set merges into an output
        that is already there - each name in the place of what it was merged from,
        as ``hadd -a`` writes it - and ``kNoTrees`` leaves the trees out. What the merge will
        not take in is ROOT's own report of it, printed as ROOT prints it, and
        the answer is ``False``, which is what ROOT's ``kFALSE`` is.
        """
        if self._output is None or not self._inputs:
            return False
        if self._held is not None:
            self._held.Close()
        notices: list[tuple[str, str, str]] = []
        failed = False
        append = self._appending()
        try:
            _merge(
                self._output,
                list(self._inputs),
                append=append,
                force=not append,
                compression=self._compression,
                ntuple_mode=MODE_NUMBERS[self._rntuple_mode],
                notices=notices,
                **self._chosen(int(mode)),
            )
            self._merged = True
        except ValueError:
            failed = True
        if self._held is not None:
            _reopened(self._held)
        for kind, where, text in notices:
            message(kind, where, text)
        if failed:
            # ROOT's merger answers ``kFALSE`` rather than throwing, and says so where the
            # word of it is the one a program - or a test - reads.
            message("Error", "TFileMerger::Merge", "error during merge of your ROOT files")
            return False
        self._inputs.clear()
        return True

    def _appending(self) -> bool:
        """Whether this merge adds to the output or writes the file afresh.

        ROOT's merger opens its output at ``OutputFile`` and keeps it, so the mode it was
        given decides what the file holds when the first ``PartialMerge`` writes it:
        ``UPDATE`` adds to what is already there, and every other mode - ``RECREATE`` by
        default - writes the file afresh, over what an earlier merge left behind. Each
        ``PartialMerge`` after the first adds to what this merger wrote itself, which is
        how ``kIncremental`` merges a batch at a time into one output.
        """
        if self._merged:
            return True
        return self._mode == "UPDATE"

    def _chosen(self, flags: int) -> dict[str, Any]:
        """What the flags of a merge leave in, as :func:`xrdroot.merge` is told it."""
        kinds = flags & TFileMerger.kAll or TFileMerger.kAll
        return {
            "trees": bool(kinds & TFileMerger.kResetable) and not flags & TFileMerger.kNoTrees,
            "others": bool(kinds & TFileMerger.kNonResetable),
            "only_keys": self._names if flags & TFileMerger.kOnlyListed else None,
            "skip_keys": self._names if flags & TFileMerger.kSkipListed else None,
        }

    def Merge(self, mergerSequentially: Any = False) -> bool:
        """``Merge``: everything added, into the output file.

        ROOT's ``mergerSequentially`` asks for the inputs to be merged into the output one file
        after another rather than in a single pass, which changes how much is held in memory and
        not what the merged file holds; this merger writes the inputs in the order they were
        added either way, so the flag is accepted and answered the same.
        """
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
