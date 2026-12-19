"""``TBasket``: one of a branch's baskets, as a reader has it in hand.

A basket is where a tree keeps a run of entries of one branch - compressed, with
a key of its own - and ROOT hands the one a read brought back out through
``TBranch::GetBasket``. What a test of the kit asks of it is how many entries it
holds, where each of them begins in it, and which IO features its writer used:
``kIOBitCount`` bits of ``fIOBits``, which is ``TBufferFile::EIOBits``'s subject
and the whole of ``TBasket`` that matters here. Anything else of the class is
refused by the namespace's own sentence.
"""

from __future__ import annotations

from typing import Any

from ..core.tiofeatures import IO_BIT_COUNT
from ._base import _TObjectLike

__all__ = ["TBasket"]


class TBasket(_TObjectLike):
    """``TBasket``: a branch's basket of entries, read or about to be written."""

    _classname = "TBasket"

    #: How many IO-feature bits a basket has room for: one in ROOT 6.40.
    kIOBitCount = IO_BIT_COUNT

    class EIOBits:
        """``TBasket::EIOBits``: the bits a basket of this release sets, being all of them."""

        kGenerateOffsetMap = 1 << 0
        kSupported = (1 << IO_BIT_COUNT) - 1

    class EUnsupportedIOBits:
        """``TBasket::EUnsupportedIOBits``: the bits a reader must refuse; none in 6.40."""

        kUnsupported = 0

    def __init__(self, basket: Any = None, branch: Any = None) -> None:
        super().__init__(branch.GetName() if branch is not None else "", "TBasket")
        self._basket = basket
        self._branch = branch
        #: ``fIOBits``: which IO features wrote it - the map of where each entry begins,
        #: where the file's writer generated one and did not just record it.
        self.fIOBits = 0

    def GetBranch(self) -> Any:
        return self._branch

    def GetNevBuf(self) -> int:
        """``GetNevBuf``: how many entries of the branch the basket holds."""
        return int(self._basket.nevbuf) if self._basket is not None else 0

    def GetNevBufSize(self) -> int:
        """``GetNevBufSize``: the length of the offset table, or of a fixed-size entry."""
        return int(self._basket.nevsize) if self._basket is not None else 0

    def GetLast(self) -> int:
        """``GetLast``: one past the last byte the entries take, the basket's key included."""
        return int(self._basket.last) if self._basket is not None else 0

    def GetBufferSize(self) -> int:
        """``GetBufferSize``: the bytes the basket was built to hold."""
        return self.GetLast()

    def GetEntryOffset(self) -> Any:
        """``GetEntryOffset``: where each entry begins, or ``None`` for entries all one size.

        ROOT generates the table at write time for a branch whose entries differ in length -
        ``fIOBits``'s ``kGenerateOffsetMap`` says so - and reads one a file recorded.
        """
        if self._basket is None or not len(self._basket.offsets):
            return None
        return self._basket.offsets
