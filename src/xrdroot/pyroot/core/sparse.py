"""``THnSparse``: a histogram of many axes that keeps only the bins it was given.

A dense histogram of ten axes spends its memory on the empty corners of a ten-dimensional
space; ROOT's sparse one numbers the bins in the order they are first filled and keeps only
those, their coordinates packed into chunks. Underneath is an
:class:`xrdroot.sparse.SparseHistogram`, which keeps them exactly as ROOT does, so a bin's
number, its content's rounding and the file it is written to are ROOT's; this is the
interface ROOT gives it, the rest of which every histogram of many axes shares
(:mod:`.ndhists`).
"""

from __future__ import annotations

from typing import Any

from ...sparse import CHUNK_SIZE, SPARSE, SparseHistogram
from .messages import Warning
from .ndhists import THnBase, _created_from
from .wrapping import adopt, register

__all__ = [
    "THnSparse", "THnSparseC", "THnSparseS", "THnSparseI", "THnSparseL", "THnSparseF",
    "THnSparseD",
]  # fmt: skip


class THnSparse(THnBase):
    """``THnSparse``: the bins filled, in the order they were first filled, and no others."""

    CLASS_TITLE = "Interfaces of sparse n-dimensional histogram"
    _engine = SparseHistogram

    @staticmethod
    def CreateSparse(name: Any, title: Any, source: Any, chunkSize: int = CHUNK_SIZE) -> Any:
        """``THnSparse::CreateSparse(name, title, h[, chunkSize])``: this histogram made from a
        ``TH1``, a ``TH2``, a ``TH3``, a ``THn`` or a ``THnSparse``, keeping only the bins that
        hold anything and room for ``chunkSize`` of them at a time."""
        return _created_from(name, title, source, sparse=True, chunk=chunkSize)

    def _book(self, rows: list[dict[str, Any]], rest: list[Any]) -> Any:
        """The engine, with the chunk size the constructor's last number gives."""
        named = {"fName": self._name, "fTitle": ""}
        chunk = int(rest[0]) if rest else CHUNK_SIZE
        return SparseHistogram.booked(self._held, named, rows, chunk)

    def GetChunkSize(self) -> int:
        return int(self._xrd.chunk_size)

    def GetNChunks(self) -> int:
        return int(self._xrd.chunks())

    def GetSparseFractionBins(self) -> float:
        """The bins filled over every bin there could be, flow bins counted."""
        return float(self._xrd.fraction_bins())

    def GetSparseFractionMem(self) -> float:
        """The memory the bins take over what an array of them all would, as ROOT counts it -
        ``-1``, with ROOT's warning, while nothing is filled to say how big a bin is."""
        found = float(self._xrd.fraction_memory())
        if found < 0:
            where = f"{self.ClassName()}::GetSparseFractionMem"
            Warning(where, "Cannot determine type of elements!")
        return found

    def _print_memory(self) -> None:
        print(
            f"  coordinates stored in {self.GetNChunks()} chunks of {self.GetChunkSize()} "
            f"entries\n    {self.GetSparseFractionBins():g} of bins filled using "
            f"{self.GetSparseFractionMem():g} of memory compared to an array"
        )


def _sparse(letter: str, held: str) -> Any:
    made = type(f"THnSparse{letter}", (THnSparse,), {"_held": held, "__module__": __name__})
    made.__doc__ = f"``THnSparse{letter}``: ``THnSparseT<{held}>``, its contents ``{held}``."
    return made


THnSparseC = _sparse("C", "TArrayC")
THnSparseS = _sparse("S", "TArrayS")
THnSparseI = _sparse("I", "TArrayI")
THnSparseL = _sparse("L", "TArrayL64")
THnSparseF = _sparse("F", "TArrayF")
THnSparseD = _sparse("D", "TArrayD")

#: Each sparse class by the array class it keeps its contents in.
SPARSE_CLASSES = {
    kind._held: kind
    for kind in (THnSparseC, THnSparseS, THnSparseI, THnSparseL, THnSparseF, THnSparseD)
}


def _wrapped(xrd: SparseHistogram) -> Any:
    return adopt(SPARSE_CLASSES[xrd.held], xrd)


register(SPARSE, factory=_wrapped)
