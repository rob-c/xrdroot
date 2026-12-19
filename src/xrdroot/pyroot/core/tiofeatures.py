"""``EIOFeatures``: the bits a basket records what its file used to write it.

``ROOT/TIOFeatures.hxx`` declares the same enum twice: ``ROOT::EIOFeatures`` is
the 6.34 spelling, which 6.40 keeps but no longer sets a bit in, and
``ROOT::Experimental::EIOFeatures`` is the one the current release writes -
``kSupported`` is every bit that may be set, and ``EIOUnsupportedFeatures``
is the ones a reader of this release must refuse. A file's ``TBasket`` says
what it used with those bits, and ``TBasket::kIOBitCount`` is how many of them
a basket has room for: one, in 6.40, where ``EIOBits::kSupported`` is that one
bit set (measured against ROOT 6.40's own ``TIOFeatures.IOBits``).
"""

from __future__ import annotations

from .messages import Error

#: ``TIOFeatures`` is ROOT's own class and ``EIOFeatures`` its enum at the top of the
#: namespace: the other two are ``ROOT::Experimental``'s alone, measured against ROOT 6.40.
__all__ = ["EIOFeatures", "TIOFeatures"]

#: How many bits a basket spends on saying how it was written: ``TBasket::kIOBitCount``.
IO_BIT_COUNT = 1


class EIOFeatures:
    """``ROOT::EIOFeatures``: the bits 6.40 declares and no longer writes."""

    kSupported = 0


class ExperimentalEIOFeatures:
    """``ROOT::Experimental::EIOFeatures``: the bits 6.40 writes, being all it has room for.

    The one bit is ``kGenerateOffsetMap``: a basket of a branch whose entries are all the
    same size carries a table of where each begins, so that a reader can copy one entry's
    bytes without knowing the branch's layout - which is what the bulk read interfaces ask
    for (:meth:`xrdroot.pyroot.trees.branches.TBranch.GetBulkRead`).
    """

    kGenerateOffsetMap = 1
    kSupported = kGenerateOffsetMap


#: Every name ``TBasket::EIOBits`` has, which is what ``TIOFeatures::Set(string)`` finds.
#: ROOT looks the names up in the class's own dictionary; 6.40's one constant is this.
EIO_BIT_NAMES = {"kGenerateOffsetMap": ExperimentalEIOFeatures.kGenerateOffsetMap}


class TIOFeatures:
    """``ROOT::TIOFeatures``: the bits a tree's baskets are to be written with.

    ``tree.SetIOFeatures(features)`` copies the set, and every branch made afterwards
    writes its baskets with those bits - so a tree whose program asks for
    ``kGenerateOffsetMap`` and then reads the file back through ``TBranch::GetBulkRead``
    can have each entry of a variable-length branch copied out on its own. A bit outside
    ``kSupported`` is refused with ROOT's own message and leaves the set as it was, since
    an older release could not read a file written with a bit it does not know.
    """

    #: The bits this set holds, as ROOT's ``fIOBits`` - a ``UChar_t`` there.
    __slots__ = ("_bits",)

    def __init__(self, features: int = 0) -> None:
        self._bits = int(features) & 0xFF

    def Set(self, feature: int | str) -> bool:
        """``Set(bits)``: the bit set now, or ``False`` for one this release cannot write."""
        bits = self._bits_of(feature, "SetFeature")
        if bits is None:
            return False
        self._bits |= bits
        return True

    def Clear(self, feature: int | str) -> None:
        """``Clear(bits)``: the bit cleared, or nothing for one this release cannot write."""
        bits = self._bits_of(feature, "TestFeature")
        if bits is None:
            Error("TestFeature", "A feature is being cleared that is not supported.")
            return
        self._bits &= ~bits & 0xFF

    def Test(self, feature: int | str) -> bool:
        """``Test(bits)``: is every one of these bits set?"""
        bits = self._bits_of(feature, "TestFeature")
        if bits is None:
            Error("TestFeature", "A feature is being tested for that is not supported or known.")
            return False
        return self._bits & bits == bits

    def GetFeatures(self) -> int:
        """``GetFeatures()``: the bits, as they go into a basket."""
        return self._bits

    def Print(self, option: str = "") -> None:
        """``Print()``: the feature names set, in ROOT's own spelling of the set."""
        named = [name for name, bit in EIO_BIT_NAMES.items() if self._bits & bit == bit]
        from .messages import Printf

        Printf("TIOFeatures{%s}", ", ".join(named))

    def _bits_of(self, feature: int | str, where: str) -> int | None:
        """The bits ``feature`` names, or ``None`` for one this release cannot write - which
        ROOT's ``Set`` complains of itself, and its ``Clear`` and ``Test`` with a line of
        their own, so the message is left to them."""
        if isinstance(feature, str):
            found = EIO_BIT_NAMES.get(feature)
            if found is None:
                Error("Set", "Could not locate %s in TBasket::EIOBits", feature)
            return found
        bits = int(feature)
        unsupported = bits & ~ExperimentalEIOFeatures.kSupported & 0xFF
        if unsupported:
            self._complain(where, unsupported)
            return None
        return bits

    @staticmethod
    def _complain(where: str, unsupported: int) -> None:
        """ROOT's ``Set`` message for a bit outside ``kSupported``: the unsupported names
        ``EIOUnsupportedFeatures`` still has, or - for a bit it never had - the flag, spelled
        as ``std::bitset<32>`` spells it, which for such a bit is always none of the 32."""
        named = [name for name, bit in EIO_BIT_NAMES.items() if unsupported & bit]
        if named:
            Error(
                where,
                "A feature was request (%s) but this feature is no longer supported.",
                named[0],
            )
            return
        Error(
            where,
            "An unknown feature was requested (flag=%s); cannot enable it.",
            format(unsupported & EIOUnsupportedFeatures.kUnsupported, "032b"),
        )


class EIOUnsupportedFeatures:
    """``ROOT::Experimental::EIOUnsupportedFeatures``: the bits this release must refuse."""

    kUnsupported = 0
