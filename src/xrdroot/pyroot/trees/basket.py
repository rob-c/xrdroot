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

from typing import Any, ClassVar

from ..core.tiofeatures import IO_BIT_COUNT
from ._base import _TObjectLike

__all__ = ["TBasket"]


class TBasket(_TObjectLike):
    """``TBasket``: a branch's basket of entries, read or about to be written."""

    _classname = "TBasket"

    #: Where ROOT 6.40's own data members start, which ``TClass::GetDataMemberOffset``
    #: answers and a program writes a basket's bytes through: ``TObject``'s sixteen bytes,
    #: then fBufferSize, fNevBufSize, fNevBuf and fLast at 16, 20, 24 and 28, fHeaderOnly
    #: 32, fIOBits 33, fOwnsCompressedBuffer 34 and fReadEntryOffset 35.
    _cxx_offsets_: ClassVar[dict[str, int]] = {
        "fBufferSize": 16,
        "fNevBufSize": 20,
        "fNevBuf": 24,
        "fLast": 28,
        "fHeaderOnly": 32,
        "fIOBits": 33,
        "fOwnsCompressedBuffer": 34,
        "fReadEntryOffset": 35,
    }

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
        self.fIOBits = int(getattr(basket, "io_bits", 0))
        #: ``fReadEntryOffset``: whether the table of where each entry begins was read from
        #: the file, rather than generated here from the entry sizes the basket holds.
        self.fReadEntryOffset = bool(getattr(basket, "read_offsets", False))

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


def _note_enums() -> None:
    """Put ``TBasket``'s two enumerations in the interpreter's table, as its dictionary does.

    A program asks ``TClass::GetClass("TBasket")->GetListOfEnums()`` for them, and
    ``TIOFeatures`` reports an unknown bit by the name it finds there; ROOT's own
    ``TIOFeatures.IOBits`` and ``TBasket.IOBits`` tests read them back one by one.
    """
    from ..core.troot import note_enum

    note_enum("TBasket::EIOBits", [("kGenerateOffsetMap", 1), ("kSupported", 1)])
    note_enum("TBasket::EUnsupportedIOBits", [("kUnsupported", 0)])


_note_enums()
