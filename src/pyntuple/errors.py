"""What reading an RNTuple can go wrong with, and how a host gives the reader its own.

They are two rather than one because the answers differ: a :class:`FormatError`
means the bytes are wrong, and an :class:`UnsupportedFeatureError` means they
are right and this reader is the one that is missing something. A host with
richer errors of its own - a library whose every error derives from one base,
so a caller can catch them all - subclasses these and hands the subclasses to
:func:`use` once at import; from then on the reader raises the host's classes,
so the same catches work on both sides. Unregistered, the reader raises these,
and needs nothing but the standard library beneath them.
"""

from __future__ import annotations

__all__ = ["FormatError", "UnsupportedFeatureError", "use"]


class FormatError(ValueError):
    """The bytes are not the RNTuple (or ROOT file) format they claim to be."""


class UnsupportedFeatureError(NotImplementedError):
    """A valid file using something this reader does not do.

    Raised by name, with the class or algorithm in the message, rather than
    guessed at: a plausible misreading of physics data is worse than a
    refusal.
    """


def use(format: type[Exception], unsupported: type[Exception]) -> None:
    """Give the reader a host's own error classes to raise instead of these.

    The classes handed in should subclass these two, so a catch of either name
    keeps working wherever it is written; the reader looks the class up when
    it raises, so one call at import covers every read after it.
    """
    globals()["FormatError"] = format
    globals()["UnsupportedFeatureError"] = unsupported
