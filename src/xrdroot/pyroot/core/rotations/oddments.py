"""What GenVector has beside its rotations: its exceptions, its tags and its bit-for-bit storage."""

from __future__ import annotations

from typing import Any

__all__ = [
    "BitReproducible", "BitReproducibleException", "DefaultCoordinateSystemTag",
    "GenVector_detail", "GenVector_exception", "GlobalCoordinateSystemTag",
    "LocalCoordinateSystemTag", "gv_detail", "throw",
]  # fmt: skip


class ERROR_This_Rotation_Conversion_is_NOT_Supported:
    """``gv_detail::ERROR_This_Rotation_Conversion_is_NOT_Supported``: the type ROOT uses
    to fail a conversion at compile time, which a Python conversion cannot express."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class gv_detail:
    """``ROOT::Math::gv_detail``: what GenVector's implementation details are called."""

    ERROR_This_Rotation_Conversion_is_NOT_Supported = (
        ERROR_This_Rotation_Conversion_is_NOT_Supported)


class _Tag:
    """GenVector's coordinate-system tags: types only, with nothing to hold."""

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class DefaultCoordinateSystemTag(_Tag):
    """``DefaultCoordinateSystemTag``: coordinates with no frame of their own."""


class GlobalCoordinateSystemTag(_Tag):
    """``GlobalCoordinateSystemTag``: coordinates in the detector's global frame."""


class LocalCoordinateSystemTag(_Tag):
    """``LocalCoordinateSystemTag``: coordinates in a volume's own frame."""


class GenVector_exception(RuntimeError):
    """``GenVector_exception``: what GenVector raises where it is asked for what cannot be, but
    only once ``EnableThrow()`` has been called; until then it does nothing and says nothing."""

    #: Whether anything is raised at all.
    ENABLED = False

    def what(self) -> str:
        return str(self)

    @staticmethod
    def EnableThrow() -> bool:
        """``EnableThrow()``: raise from now on; whether it did before is handed back."""
        return _switched(True)

    @staticmethod
    def DisableThrow() -> bool:
        """``DisableThrow()``: say nothing from now on; whether it raised before is handed back."""
        return _switched(False)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


def _switched(to: bool) -> bool:
    before = GenVector_exception.ENABLED
    GenVector_exception.ENABLED = to
    return before


def throw(message: str) -> None:
    """``GenVector_Throw(message)``: raised if the user has asked for that."""
    if GenVector_exception.ENABLED:
        raise GenVector_exception(message)


class BitReproducibleException(RuntimeError):
    """``BitReproducibleException``: raised when a stored value is not the one written."""

    def what(self) -> str:
        return str(self)

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class BitReproducible:
    """``BitReproducible``: a double as the two 32-bit words ROOT stores, bit for bit."""

    @staticmethod
    def D2x(value: float) -> int:
        """``D2x``: the double's 64 bits, as a signed integer."""
        import struct

        return int(struct.unpack("<q", struct.pack("<d", float(value)))[0])

    @staticmethod
    def Dto2longs(value: float) -> tuple[int, int]:
        """``Dto2longs``: the low and high 32-bit words, in the order ROOT stores them."""
        import struct

        low, high = struct.unpack("<II", struct.pack("<d", float(value)))
        return low, high

    @staticmethod
    def Longs2double(words: Any) -> float:
        """``Longs2double``: the double those two words are."""
        import struct

        low, high = (int(value) for value in words)
        packed = struct.pack("<II", low & 0xFFFFFFFF, high & 0xFFFFFFFF)
        return float(struct.unpack("<d", packed)[0])

    @staticmethod
    def Output(value: float, dest: Any = None) -> Any:
        """``Output``: the exponent of ten and the two halves, as ROOT writes them to a stream."""
        words = BitReproducible.Dto2longs(value)
        written = [0, *words]
        if dest is not None:
            dest.extend(written)
        return written

    @staticmethod
    def Input(words: Any) -> float:
        """``Input``: the double those three words are."""
        return BitReproducible.Longs2double(words[1:3])

    def _assign(self, other: Any) -> Any:
        return self

    def _destruct(self) -> None:
        """ROOT's destructor, which has nothing to free here."""


class GenVector_detail:
    """``ROOT::Math::GenVector_detail``: the bit-for-bit storage helpers."""

    BitReproducible = BitReproducible
    BitReproducibleException = BitReproducibleException
