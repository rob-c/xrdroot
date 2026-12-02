"""``ROOT::TBufferMerger``: threads each writing a file in memory, merged into one on disk.

A thread asks the merger for a :class:`TBufferMergerFile` - a ``TMemFile`` -
makes its histograms and trees there, and calls ``Write``. ROOT then merges
that file into the output under a lock, as ``hadd`` would, and empties the
trees of the file in memory so the next ``Write`` carries only the entries
filled since; a histogram is not emptied, and is added again. The output is
the merge of every file written so far, in the order they were written,
which in ROOT is the order the threads reached ``Write``.

Here every ``Write`` merges the files written so far into the output afresh,
so the file on disk is whole after each one and nothing is left for a
destructor to do.
"""

from __future__ import annotations

import io
import os
import threading
from typing import Any

from ...merging.files import merge as _merge
from .files import DEFAULT_COMPRESSION, MODES, TDirectoryFile, TMemFile, _compression
from .messages import message

__all__ = ["TBufferMerger", "TBufferMergerFile"]


def _emptied(directory: TDirectoryFile) -> None:
    """``ResetAfterMerge``: the trees here and below emptied, and the keys forgotten.

    The trees keep their branches, so a thread fills them again; a directory
    below is made again in the next file, as its first object is written.
    """
    for obj in list(directory._list):
        if hasattr(obj, "InheritsFrom") and obj.InheritsFrom("TTree"):
            obj.Reset()
    directory._keys.clear()
    for below in directory._subdirs.values():
        below._writer = None
        _emptied(below)


class TBufferMergerFile(TMemFile):
    """``TBufferMergerFile``: one thread's file in memory, merged into the output by ``Write``."""

    CLASS_TITLE = "A ROOT file in memory, merged into a TBufferMerger's output"

    def __init__(self, merger: TBufferMerger) -> None:
        self._merger = merger
        super().__init__(merger._name, "RECREATE", "", merger._compress)

    def Write(self, name: Any = None, option: int = 0, bufsize: int = 0) -> int:
        """``Write``: everything here merged into the output, then the trees emptied; ``0``."""
        super().Write(name, option, bufsize)
        self._merger._push(self._memory.getvalue())
        self._memory = io.BytesIO()
        self._open(self.GetName())
        _emptied(self)
        return 0


class TBufferMerger:
    """``ROOT::TBufferMerger(name, option, compress)``: the output, and the files merged into it.

    The output is opened as ``TFile::Open`` opens it - made anew, or added to
    for ``UPDATE`` - and an output that cannot be written is ROOT's error.
    """

    def __init__(
        self, name: Any, option: Any = "RECREATE", compress: int = DEFAULT_COMPRESSION
    ) -> None:
        self._name = str(name)
        self._compress = int(compress)
        self._written: list[bytes] = []
        self._first: list[bytes] = []
        self._lock = threading.Lock()
        self._options = ""
        self._notrees = False
        self._usable = self._opened(MODES.get(str(option).upper().strip(), "READ"))
        if not self._usable:
            message("Error", "TBufferMerger", "cannot write to output file")

    def _opened(self, mode: str) -> bool:
        """The output made, or kept to be added to; whether it can be written."""
        exists = os.path.exists(self._name)
        if mode == "READ":
            return False
        if mode == "CREATE" and exists:
            message("Error", "TFile::TFile", "file %s already exists", self._name)
            return False
        if mode == "UPDATE" and exists:
            with open(self._name, "rb") as there:
                self._first.append(there.read())
            return True
        from ...writer import create

        algorithm, level = _compression(self._compress)
        create(self._name, title=self._name, compression=algorithm, level=level).close()
        return True

    def GetFile(self) -> TBufferMergerFile:
        """``GetFile``: a new file in memory for one thread, and that thread's directory now.

        ROOT leaves it out of ``gROOT``'s list of files, as it is the merger's.
        """
        if not self._usable:
            raise RuntimeError(
                f"TBufferMerger has no output to merge into, since {self._name} could not be "
                f"opened for writing; give it a file it can make or update"
            )
        from .troot import gROOT

        made = TBufferMergerFile(self)
        gROOT.GetListOfFiles().Remove(made)
        return made

    def _push(self, data: bytes) -> None:
        """One file's bytes merged in after those before it, under the merger's lock."""
        from ...file import open_root

        with self._lock:
            self._written.append(data)
            inputs = [open_root(io.BytesIO(each)) for each in [*self._first, *self._written]]
            try:
                _merge(self._name, inputs, force=True, trees=not self._notrees, title=self._name)
            finally:
                for opened in inputs:
                    opened.close()

    def GetMergeOptions(self) -> str:
        """``GetMergeOptions``: what ``SetMergeOptions`` was given - nothing, at first."""
        return self._options

    def SetMergeOptions(self, options: Any) -> None:
        """``SetMergeOptions``: kept; a file in memory has the output's compression already."""
        self._options = str(options)

    def SetNotrees(self, notrees: bool = False) -> None:
        """``SetNotrees``: whether the trees are left out of what is merged."""
        self._notrees = bool(notrees)

    def GetNotrees(self) -> bool:
        return self._notrees

    def GetQueueSize(self) -> int:
        """``GetQueueSize``: ROOT 6.32 removed the queue, and answers nothing waiting."""
        return 0

    def GetBuffered(self) -> int:
        """``GetBuffered``: ROOT 6.32 removed the queue, and answers no bytes waiting."""
        return 0

    def GetAutoSave(self) -> int:
        """``GetAutoSave``: ROOT 6.32 removed the queue, and with it the size that emptied it."""
        return 0

    def SetAutoSave(self, size: int = 0) -> None:
        """``SetAutoSave``: ROOT 6.32 removed the queue; a merge happens at every ``Write``."""

    def SetCompressTemporaryKeys(self, request: bool = True) -> None:
        """``SetCompressTemporaryKeys``: ROOT 6.32 removed the queue this applied to."""

    def GetCompressTemporaryKeys(self) -> bool:
        return False

    def __repr__(self) -> str:
        return f"<TBufferMerger {self._name!r}, {len(self._written)} file(s) merged>"
