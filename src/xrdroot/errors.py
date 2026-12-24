"""What reading a ROOT file can go wrong with.

They are two rather than one because the answers differ: a :class:`FormatError`
means the bytes are wrong, and a :class:`UnsupportedFeatureError` means they are
right and this reader is the one that is missing something. Both are
:class:`ROOTError`, and :class:`ROOTError` is the library's own - the transport's
:class:`~xrdclient.errors.XRootDError` is raised by the transport, at the moment
a URL is opened and read, and is not what a reader of a local file pays for.
"""

from __future__ import annotations

from pyrootfile import errors as _pyrootfile

__all__ = [
    "ROOTError",
    "FormatError",
    "UnsupportedFeatureError",
    "MissingMacroError",
    "RError",
    "RException",
]


class ROOTError(Exception):
    """Base of everything :mod:`xrdroot` raises."""


class FormatError(ROOTError, _pyrootfile.FormatError):
    """The bytes are not the ROOT format they claim to be."""


class UnsupportedFeatureError(ROOTError, _pyrootfile.UnsupportedFeatureError):
    """A valid ROOT file using something this reader does not do.

    Raised by name, with the class or algorithm in the message, rather than
    guessed at: a plausible misreading of physics data is worse than a
    refusal.
    """


class MissingMacroError(ROOTError, FileNotFoundError):
    """The macro a ``.x`` or a ``.L`` names is not there.

    Its own type, so that ``gROOT->ProcessLine`` reports it as ROOT does and goes
    on, while a file the macro itself fails to open still ends the macro.
    """

    def __init__(self, path: str) -> None:
        super().__init__(f"there is no macro {path}")
        #: The macro's file as it was asked for, its arguments and ACLiC's ``+`` taken off.
        self.path = path


class RError:
    """``ROOT::RError``: why a maker has no value, and ROOT's report of it.

    A descriptor builder in ROOT's serializer hands back one of these instead of throwing,
    so a caller can ask what is wrong with a field it described - ``GetError()`` - and then
    say so in its own words. It lives beside the exception because a ``GetError()`` report
    and a raised ``RException`` say the same sentence.
    """

    __slots__ = ("_why",)

    def __init__(self, why: str) -> None:
        self._why = str(why)

    def GetReport(self) -> str:
        """``GetReport()``: the sentence naming what is wrong."""
        return self._why

    def __str__(self) -> str:
        return self._why

    def __repr__(self) -> str:
        return f"<RError {self._why!r}>"


class RException(RuntimeError):
    """``ROOT::RException``: what ROOT's C++ layer throws, as Python catches it.

    Every refusal ROOT makes from C++ is one of these, whatever the subsystem - so a script
    that writes ``except ROOT.RException`` catches a bad file path and a bad ntuple field
    alike, as it does in ROOT.
    """

    def what(self) -> str:
        return str(self)

    def GetError(self) -> RError:
        """``GetError()``: the error a macro reads the report of - ``ex.GetError().GetReport()``.

        The report is the message this exception was raised with, which is the sentence
        ROOT's own caller would have printed.
        """
        return RError(str(self))


#: The reader beneath this library raises these two, not its own, so a catch
#: here catches what it raises there and the other way round.
_pyrootfile.use_error_types(FormatError, UnsupportedFeatureError)
