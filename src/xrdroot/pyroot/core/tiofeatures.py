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

from typing import Any

#: ``TIOFeatures`` and ``EIOFeatures`` are ROOT's at the top of the namespace: the two
#: experimental enums are ``ROOT::Experimental``'s alone, measured against ROOT 6.40.
__all__ = ["TIOFeatures", "EIOFeatures"]

#: How many bits a basket spends on saying how it was written: ``TBasket::kIOBitCount``.
IO_BIT_COUNT = 1


class EIOFeatures:
    """``ROOT::EIOFeatures``: the bits 6.40 declares and no longer writes."""

    kSupported = 0


class ExperimentalEIOFeatures:
    """``ROOT::Experimental::EIOFeatures``: the bits 6.40 writes, being all it has room for."""

    #: The one feature 6.40 defines: the basket's table of where each entry begins is
    #: generated as it is written rather than recorded in the basket.
    kGenerateOffsetMap = 1 << 0
    kSupported = kGenerateOffsetMap


class EIOUnsupportedFeatures:
    """``ROOT::Experimental::EIOUnsupportedFeatures``: the bits this release must refuse."""

    kUnsupported = 0


class TIOFeatures:
    """``ROOT::TIOFeatures``: the IO features a tree's baskets are written with.

    A tree's program sets the ones it wants and hands the set to ``TTree::SetIOFeatures``;
    the tree copies it, and every branch made afterwards writes its baskets with those bits,
    which a reader of a later ROOT refuses when it does not know one of them. ROOT's own
    messages come from ``Set``, ``Clear`` and ``Test`` - a bit this release does not define is
    an error reported and not raised, as ``gtest/tree/tree/testTBasket`` expects.
    """

    #: ``TIOFeatures::kIOFeatureCount``: how many features this release defines.
    kIOFeatureCount = IO_BIT_COUNT

    def __init__(self, bits: Any = 0) -> None:
        #: ``fIOBits``: the features turned on, one bit each.
        self.fIOBits = int(bits) & _known()

    def Set(self, bits: Any) -> bool:
        """``Set(bits)``: turn a feature on, answering ``False`` for one this release lacks."""
        wanted = _named(bits)
        if wanted & ~ExperimentalEIOFeatures.kSupported:
            from .messages import Error

            unknown = _as_bits(wanted & ~ExperimentalEIOFeatures.kSupported)
            Error(
                "SetFeature",
                f"An unknown feature was requested (flag={unknown}); cannot enable it.",
            )
            return False
        self.fIOBits |= wanted
        return True

    def Clear(self, bits: Any) -> None:
        """``Clear(bits)``: turn a feature off, reporting one this release does not know."""
        wanted = _named(bits)
        if wanted & ~ExperimentalEIOFeatures.kSupported:
            from .messages import Error

            Error("TestFeature", "A feature is being cleared that is not supported.")
            return
        self.fIOBits &= ~wanted

    def Test(self, bits: Any) -> bool:
        """``Test(bits)``: is a feature on - reporting one this release does not know."""
        wanted = _named(bits)
        if wanted & ~ExperimentalEIOFeatures.kSupported:
            from .messages import Error

            Error(
                "TestFeature",
                "A feature is being tested for that is not supported or known.",
            )
            return False
        return (self.fIOBits & wanted) == wanted

    def GetFeatures(self) -> int:
        """``GetFeatures``: the bits set, which a tree keeps the copy of."""
        return int(self.fIOBits)

    def Print(self, option: str = "") -> None:
        """``Print``: the features named, one per name, as ROOT prints them."""
        names = [
            name
            for name in ("kGenerateOffsetMap",)
            if getattr(ExperimentalEIOFeatures, name) & self.fIOBits
        ]
        print(f"TIOFeatures{{{', '.join(names)}}}")

    def __repr__(self) -> str:
        return f"<TIOFeatures 0x{self.fIOBits:02x}>"


def _known() -> int:
    """Every bit a basket has room for: what a set of features may hold."""
    return (1 << IO_BIT_COUNT) - 1


def _named(bits: Any) -> int:
    """The bits ``Set``/``Clear``/``Test`` was given: a number, or a feature's own name.

    ROOT has both overloads - the enum, and the ``std::string`` a command line hands it -
    and a name this release does not define is no bit at all, which ``Set`` reports.
    """
    from .messages import Error

    if isinstance(bits, str):
        known = getattr(ExperimentalEIOFeatures, bits, None)
        if known is None:
            Error("Set", "Could not locate %s in TBasket::EIOBits", bits)
            return 0
        return int(known)
    return int(bits)


def _as_bits(value: int) -> str:
    """A number as C++'s ``std::bitset<32>::to_string`` writes one, which ROOT's message
    carries: thirty-two characters, the highest bit first."""
    return "".join("1" if value & (1 << at) else "0" for at in reversed(range(32)))
