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

from typing import Any

from ...merging.files import merge as _merge
from ...merging.ntuples import FILTER, STRICT, UNION
from .messages import message

__all__ = ["DEFAULT_COMPRESSION", "TFileMerger", "TFileMergerOutput"]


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
        self._inputs: list[str] = []
        self._staged: list[str] = []
        self._names: list[str] = []
        self._output: str | None = None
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

    # --- what to merge -------------------------------------------------------

    def OutputFile(
        self, name: Any, xrootd: Any = False, compression: Any = None
    ) -> bool:
        """``OutputFile``: where the merged file goes, and at what compression.

        ROOT has two overloads - ``OutputFile(name, xrootd, compression)`` and
        ``OutputFile(name, mode, compression)`` - and the second argument is a
        mode rather than a flag when it is a name such as ``"RECREATE"``, which
        this library opens the file itself by and so has nothing to do with.
        The compression is kept for the merge to write at, since a file merged
        into another compression has its pages re-encoded; left out it is the
        first input's, which is what ``hadd`` without a ``-f`` flag does.
        """
        self._output = str(name)
        if compression is not None:
            self._compression = int(compression)
        if isinstance(xrootd, str) and xrootd.strip():
            self._mode = xrootd.strip().upper()
        return True

    def GetOutputFile(self) -> TFileMergerOutput | None:
        """``GetOutputFile``: the output's own object, or nothing before one is named."""
        return None if self._output is None else TFileMergerOutput(self._output)

    def AddFile(self, source: Any, adopt: bool = True) -> bool:
        """``AddFile``: one more input, named, open ``TFile``, or in-memory ``TMemFile``."""
        memory = getattr(source, "_memory", None)
        if memory is not None:
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".root", delete=False) as tmp:
                tmp.write(memory.getvalue())
                self._staged.append(tmp.name)
                self._inputs.append(tmp.name)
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
        """``SetMergeOptions``: what a later ``PartialMerge`` merges with.

        ROOT takes either the ``EPartialMergeType`` flags as a number or ROOT's own
        configuration words as a string: ``DefaultCompression`` writes the merged
        file at ROOT's compiled-in default rather than at its first input's, and
        ``rntuple.MergingMode=Filter|Strict|Union`` says how RNTuples whose models
        differ are reconciled. A word this library has no use for is kept and
        changes nothing, as ROOT's configuration system keeps it.
        """
        if isinstance(options, (str, bytes)) or hasattr(options, "Data"):
            self._named_options(str(options))
            return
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

    def GetMergeOptions(self) -> int:
        return self._options

    # --- merging -------------------------------------------------------------

    def PartialMerge(self, mode: int = kAll) -> bool:
        """``PartialMerge``: merge what has been added so far, leaving the merger usable.

        A ``mode`` of ``kAll`` or with ``kIncremental`` set merges into an output
        that is already there - a second cycle of each name, as ``hadd -a``
        writes it - and ``kNoTrees`` leaves the trees out. What the merge will
        not take in is ROOT's own report of it, printed as ROOT prints it, and
        the answer is ``False``, which is what ROOT's ``kFALSE`` is.
        """
        if self._output is None or not self._inputs:
            return False
        flags = int(mode)
        trees = not flags & TFileMerger.kNoTrees
        only = self._names if flags & TFileMerger.kOnlyListed else None
        skip = self._names if flags & TFileMerger.kSkipListed else None
        notices: list[tuple[str, str, str]] = []
        failed = False
        append = self._appending()
        try:
            _merge(self._output, list(self._inputs), append=append, force=not append,
                   trees=trees, only_keys=only, skip_keys=skip,
                   compression=self._compression,
                   ntuple_mode=MODE_NUMBERS[self._rntuple_mode], notices=notices)
            self._merged = True
        except ValueError:
            failed = True
        for kind, where, text in notices:
            message(kind, where, text)
        if failed:
            # ROOT's merger answers ``kFALSE`` rather than throwing, and says so where the
            # word of it is the one a program - or a test - reads.
            message("Error", "TFileMerger::Merge", "error during merge of your ROOT files")
        return not failed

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

    def Merge(self) -> bool:
        """``Merge``: everything added, into the output file."""
        mode = self._options | (TFileMerger.kNoTrees if self._notrees else 0)
        return self.PartialMerge(mode)

    def Reset(self) -> None:
        """``Reset``: forget the inputs, keeping the output, as the tutorial's loop does."""
        self._inputs.clear()
        self._cleanup_staged()

    def _cleanup_staged(self) -> None:
        import os

        for path in self._staged:
            if os.path.exists(path):
                os.unlink(path)
        self._staged.clear()

    def __del__(self) -> None:
        self._cleanup_staged()

    def __enter__(self) -> TFileMerger:
        return self

    def __exit__(self, *why: Any) -> None:
        """Leaving the ``with`` merges whatever the block left unmerged."""
        if self._inputs:
            self.Merge()

    def __repr__(self) -> str:
        return f"<TFileMerger {len(self._inputs)} input(s) -> {self._output!r}>"
