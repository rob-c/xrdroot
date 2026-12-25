"""What reading a ROOT file can go wrong with.

They are two rather than one because the answers differ: a :class:`FormatError`
means the bytes are wrong, and a :class:`UnsupportedFeatureError` means they are
right and this reader is the one that is missing something. Both are
:class:`ROOTError`, and :class:`ROOTError` is the library's own - the transport's
:class:`~xrdclient.errors.XRootDError` is raised by the transport, at the moment
a URL is opened and read, and is not what a reader of a local file pays for.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, NamedTuple

from pyrootfile import errors as _pyrootfile

__all__ = [
    "ROOTError",
    "FormatError",
    "UnsupportedFeatureError",
    "MissingMacroError",
    "RError",
    "RException",
    "RLocation",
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


class RLocation(NamedTuple):
    """``ROOT::RError::RLocation``: one frame of the stack an error was made on.

    ROOT records the function that was running, the file it was written in and the line,
    as the ``R__FAIL`` and forwarding macros expand ``__PRETTY_FUNCTION__``, ``__FILE__``
    and ``__LINE__``, and reports each of them on a line of its own under ``At:``.
    """

    fFunction: str
    fSourceFile: str
    fSourceLine: int


class _Frames(list[RLocation]):
    """The frames an error was made on, which a macro reads with ``.at(i)`` as a vector's."""

    def at(self, index: int) -> RLocation:
        return self[index]


class RError:
    """``ROOT::RError``: why a maker has no value, and ROOT's report of it.

    A descriptor builder in ROOT's serializer hands back one of these instead of throwing,
    so a caller can ask what is wrong with a field it described - ``GetError()`` - and then
    say so in its own words. It lives beside the exception because a ``GetError()`` report
    and a raised ``RException`` say the same sentence.

    A location is added as the error travels: the innermost function first, so the report
    ROOT prints reads outwards under its ``At:`` heading, ending with a newline as ROOT's
    report does. An error with no location - every one this library makes for a file or a
    descriptor it cannot read - reports its message alone.
    """

    __slots__ = ("_message", "_frames")

    def __init__(self, message: str, location: RLocation | Sequence[Any] | None = None) -> None:
        self._message = str(message)
        self._frames: list[RLocation] = []
        if location is not None:
            self.AddFrame(location)

    def AddFrame(self, location: RLocation | Sequence[Any]) -> None:
        """``AddFrame(location)``: another function the error passed through, on its way out.

        A translated ``{__PRETTY_FUNCTION__, __FILE__, __LINE__}`` arrives as a list of those
        three; an :class:`RLocation` is the same three with their names.
        """
        if isinstance(location, RLocation):
            self._frames.append(location)
        else:
            fFunction, fSourceFile, fSourceLine = location
            self._frames.append(RLocation(str(fFunction), str(fSourceFile), int(fSourceLine)))

    def AppendToMessage(self, text: str) -> None:
        """``AppendToMessage(text)``: more to say - ``" (unchecked RResult access!)"``."""
        self._message += str(text)

    def GetStackTrace(self) -> list[RLocation]:
        """``GetStackTrace()``: the frames, innermost first, as ROOT's vector of them."""
        return _Frames(self._frames)

    def GetReport(self) -> str:
        """``GetReport()``: the message and, under ``At:``, each frame on its own line."""
        if not self._frames:
            return self._message
        report = [f"{self._message}\nAt:\n"]
        report.extend(
            f"  {frame.fFunction} [{frame.fSourceFile}:{frame.fSourceLine}]\n"
            for frame in self._frames
        )
        return "".join(report)

    def __str__(self) -> str:
        return self._message

    def __repr__(self) -> str:
        return f"<RError {self._message!r}>"


class RException(RuntimeError):
    """``ROOT::RException``: what ROOT's C++ layer throws, as Python catches it.

    Every refusal ROOT makes from C++ is one of these, whatever the subsystem - so a script
    that writes ``except ROOT.RException`` catches a bad file path and a bad ntuple field
    alike, as it does in ROOT. It holds the :class:`RError` it was thrown over, so a macro
    that reads ``ex.GetError().GetReport()`` finds the same frames in the same order, and
    what Python prints for it - ``str(ex)`` and ROOT's ``what()`` - is that report.

    A sentence is accepted where an error is: a refusal this library makes in its own voice
    has no frame to name, and reports as the sentence it is.
    """

    def __init__(self, error: RError | str) -> None:
        #: The error this was thrown over, which ``GetError()`` hands to the caller.
        self._error = error if isinstance(error, RError) else RError(str(error))
        super().__init__(self._error.GetReport())

    def what(self) -> str:
        """``what()``: ROOT's report of the error, which is also this exception's text."""
        return self._error.GetReport()

    def GetError(self) -> RError:
        """``GetError()``: the error a macro reads the report of - ``ex.GetError().GetReport()``."""
        return self._error


#: The reader beneath this library raises these two, not its own, so a catch
#: here catches what it raises there and the other way round.
_pyrootfile.use_error_types(FormatError, UnsupportedFeatureError)
