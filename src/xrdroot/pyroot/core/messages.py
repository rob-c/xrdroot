"""``Info``, ``Warning``, ``Error``: ROOT's messages, to standard error, as ROOT words them.

``Warning in <TROOT::Append>: Replacing existing TH1: h (Potential memory leak).``
is one line, of a level, a place and ``printf``-formatted text, and a level
below ``gErrorIgnoreLevel`` is not printed at all. ``ROOT.gErrorIgnoreLevel``
is read where the message is made, so a script setting it is obeyed; a
``Fatal`` message ends the program, as ROOT's aborts it.

Run as PyROOT runs a script (:data:`PYROOT_SCRIPT`), a ``Warning`` is
instead Python's ``RuntimeWarning``, its place the warning's file name and 0
its line - as PyROOT's error handler raises it - so ``assertWarns`` and
``-W error`` see it; and :func:`from_script` tells a class whether Python
called it there, to answer as PyROOT's pythonizations do (``TFile`` raising
``OSError``) rather than as C++ sees it (a zombie).
"""

from __future__ import annotations

import os
import sys
import warnings
from typing import Any

from .cformat import c_format

__all__ = [
    "Info",
    "Warning",
    "Error",
    "SysError",
    "errno_number",
    "MINIMAL_ERROR_HANDLER",
    "Break",
    "Fatal",
    "kUnset",
    "kPrint",
    "kInfo",
    "kWarning",
    "kError",
    "kBreak",
    "kSysError",
    "kFatal",
    "gErrorIgnoreLevel",
    "DefaultErrorHandler",
    "print_message",
    "SetErrorHandler",
    "GetErrorHandler",
]

kUnset = -1
kPrint = 0
kInfo = 1000
kWarning = 2000
kError = 3000
kBreak = 4000
kSysError = 5000
kFatal = 6000

#: ``gErrorIgnoreLevel``: messages below this level are not printed; a script
#: sets it on ``ROOT`` - or on the namespace, as the tests do - and
#: :func:`ignore_level` reads it from whichever of the two it is on.
gErrorIgnoreLevel = kUnset

#: Whether ``TROOT`` is being destroyed. ROOT's minimal error handler answers messages while it
#: is, and ``SysError`` then names ``errno`` by its number rather than asking the C library what
#: it means - the library's own state is not trusted once the session is coming down.
MINIMAL_ERROR_HANDLER = False

#: Whether code runs as PyROOT runs a script - ``xrdroot run script.py``, the suite's
#: shim - where a ``Warning`` is Python's ``RuntimeWarning``.
PYROOT_SCRIPT = False

#: What the code translated from C++ is filed under, which no Python script is.
TRANSLATED = "<translation of "

#: Each message's level, by the word it starts with.
LEVELS = {
    "Info": kInfo,
    "Warning": kWarning,
    "Error": kError,
    "Break": kBreak,
    "SysError": kSysError,
    "Fatal": kFatal,
}


def ignore_level() -> int:
    """``gErrorIgnoreLevel`` as the script left it, or ROOT's default.

    A script writes ``ROOT.gErrorIgnoreLevel = ROOT.kError``, on the module it
    imported rather than on the namespace under it, so that module is asked
    first - it answers with the namespace's own value when the script has not
    written one there.
    """
    script = sys.modules.get("ROOT")
    if script is not None and "gErrorIgnoreLevel" in getattr(script, "__dict__", {}):
        return int(script.gErrorIgnoreLevel)
    namespace = sys.modules.get("xrdroot.pyroot")
    return int(getattr(namespace, "__dict__", {}).get("gErrorIgnoreLevel", kUnset))


#: Active error handler callable: ``handler(level, abort, location, message)``.
_ERROR_HANDLER: Any = None


def DefaultErrorHandler(level: int, abort: bool, location: Any, text: Any) -> None:
    """``DefaultErrorHandler``: ROOT's standard error message sink to ``stderr``.

    This is where ``gErrorIgnoreLevel`` is read, as ROOT reads it inside its handler rather
    than before calling one: every message is given to the handler in place, and it is this
    one - the default - that leaves out those below the level. A test's handler in its place
    is therefore given them too (see :func:`muffled`).
    """
    if level < ignore_level():
        return
    print_message(level, abort, location, text)


def print_message(level: int, abort: bool, location: Any, text: Any) -> None:
    """A message printed as ROOT's default handler prints it, whatever the ignore level.

    Not one of ROOT's names: a check of the diagnostics a statement prints stands in the
    default handler's place and is given the messages that one would not print, so it prints
    them with this, which asks no level.
    """
    kind = next((name for name, value in LEVELS.items() if value == level), "Error")
    if level == kWarning and PYROOT_SCRIPT:
        warnings.warn_explicit(str(text), RuntimeWarning, str(location or ""), 0)
        return
    where = f" in <{location}>" if location else ""
    sys.stdout.flush()  # what was printed before comes before, as ROOT's own does
    print(f"{kind}{where}: {text}", file=sys.stderr)
    if abort:
        raise SystemExit(1)


def SetErrorHandler(handler: Any) -> Any:
    """``SetErrorHandler(fn)``: replace the active error handler and return the previous one."""
    global _ERROR_HANDLER
    previous = _ERROR_HANDLER if _ERROR_HANDLER is not None else DefaultErrorHandler
    _ERROR_HANDLER = None if handler is None or handler is DefaultErrorHandler else handler
    return previous


def GetErrorHandler() -> Any:
    """``GetErrorHandler()``: the active error handler callable."""
    return _ERROR_HANDLER if _ERROR_HANDLER is not None else DefaultErrorHandler


def message(kind: str, location: Any, fmt: Any, *args: Any) -> None:
    """One of ROOT's messages, given to the handler in place whatever its level.

    ROOT gives every message to ``gErrorHandler`` and it is the handler that drops those
    below ``gErrorIgnoreLevel`` (see :func:`DefaultErrorHandler`), so that a handler a test
    put in its place sees them all.
    """
    level = LEVELS[kind]
    text = c_format(str(fmt), *args) if args else str(fmt)
    GetErrorHandler()(level, level >= kFatal, location, text)


def muffled(kind: str, location: Any, text: Any) -> None:
    """A message ROOT makes with ``gErrorIgnoreLevel`` raised over it, as ``RDataFrame``
    makes its own inside an ``RIgnoreErrorLevelRAII``.

    ROOT gives every message to the handler, and it is its own handler that leaves out those
    below the level: so of this one the default handler prints nothing, and a handler put in
    the default's place - a test's, checking the diagnostics a statement makes - is given it.
    """
    handler = GetErrorHandler()
    if handler is not DefaultErrorHandler:
        handler(LEVELS[kind], False, location, str(text))


def from_script(depth: int = 2) -> bool:
    """Was the caller ``depth`` frames up a PyROOT script's Python, not C++ translated?

    Frames of this package between are passed over, so a class's own helpers
    do not count as the caller.
    """
    if not PYROOT_SCRIPT:
        return False
    frame = sys._getframe(depth)
    package = __name__.split(".")[0] + "."  # xrdroot.
    while _ours(frame, package) and frame.f_back is not None:
        frame = frame.f_back
    return not frame.f_code.co_filename.startswith(TRANSLATED)


def _ours(frame: Any, package: str) -> bool:
    """Is ``frame`` this package's own code, rather than a script's or C++ translated?"""
    translated = frame.f_code.co_filename.startswith(TRANSLATED)
    return not translated and str(frame.f_globals.get("__name__", "")).startswith(package)


def Info(location: Any, fmt: Any, *args: Any) -> None:
    """``Info(location, fmt, ...)``."""
    message("Info", location, fmt, *args)


def Warning(location: Any, fmt: Any, *args: Any) -> None:
    """``Warning(location, fmt, ...)``."""
    message("Warning", location, fmt, *args)


def Error(location: Any, fmt: Any, *args: Any) -> None:
    """``Error(location, fmt, ...)``."""
    message("Error", location, fmt, *args)


def SysError(location: Any, fmt: Any, *args: Any) -> None:
    """``SysError(location, fmt, ...)``: a message about a failed call, and why it failed.

    ROOT appends ``errno``'s meaning to the caller's words - ``file not found No such file or
    directory`` - because a system call's failure is only readable with it, and reads the
    variable when the message is made, so a caller that set it is obeyed. The reason follows a
    space and no punctuation, which is what ``ErrorHandler`` writes when a system-message handler
    is installed: ``snprintf(buf + nWritten, …, " %s", sysHandler())``. While ``TROOT`` is being
    destroyed there is no handler to ask, and ROOT's own fallback is the number in parentheses:
    ``file not found (errno: 42)``.
    """
    message("SysError", location, "%s%s", _words(fmt, args), _errno_note())


def _words(fmt: Any, args: tuple[Any, ...]) -> str:
    """The caller's own words, ``printf``-formatted: the message ``SysError`` appends to."""
    return c_format(str(fmt), *args) if args else str(fmt)


def _errno_note() -> str:
    """What ``SysError`` adds: errno's meaning after a space, or its number while ``TROOT`` goes."""
    number = errno_number()
    if MINIMAL_ERROR_HANDLER:
        return f" (errno: {number})"
    return f" {os.strerror(number)}"


def errno_number() -> int:
    """``errno`` as a translated program left it - the variable its ``errno = 42`` writes."""
    from pycxx.std.cerrno import c_errno

    return int(c_errno.value)


def Break(location: Any, fmt: Any, *args: Any) -> None:
    """``Break(location, fmt, ...)``."""
    message("Break", location, fmt, *args)


def Fatal(location: Any, fmt: Any, *args: Any) -> None:
    """``Fatal(location, fmt, ...)``: the message, and the end of the program."""
    message("Fatal", location, fmt, *args)
