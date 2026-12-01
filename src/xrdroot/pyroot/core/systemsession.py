"""``gSystem``, ``TRint`` and ``TPluginManager``: what a library can honestly offer of each.

A macro asks ``gSystem->AccessPathName(f)``, ``r.ProcessLine(line)`` and
``gPluginMgr->FindHandler("TFile", "root")`` and branches on the answer. The filesystem and the
environment are real here; a shell command, a terminal and a ``dlopen`` are not, so those calls
record what was asked and answer as though it had succeeded.
"""

from __future__ import annotations

import os
from typing import Any

__all__ = ["TApplication", "TPluginHandler", "TPluginManager", "TRint", "TSystem"]

#: ``gSystem`` is *not* exported from here. :mod:`.system` declares the single system object a
#: process has, and this module's stub ``TSystem`` is the one a test constructs for itself; two
#: modules exporting ``gSystem`` put whichever the gather reaches last into ``ROOT``, and a
#: factory that answers a stub would shadow the real one - `ROOT.gSystem.Load(...)`,
#: `GetPathInfo` and `Exec` would all silently become the stub's.


class TSystem:
    """ROOT's operating-system interface, as far as a Python library may go.

    Paths, directories and environment variables are answered for real; ``Exec`` records the
    command instead of spawning a shell, because a library that runs commands behind its caller's
    back is a hazard and no tutorial needs the side effect.
    """

    ClassName = "TSystem"

    def __init__(self, name: str = "Unix") -> None:
        #: The concrete name ROOT would give, and every command ``Exec`` was asked to run.
        self._name = name
        self._commands: list[str] = []

    def AccessPath(self, path: str) -> int:
        """0 when the path is readable, 1 when it is not — ROOT's return, not an exception."""
        return 0 if os.access(self.ExpandPathName(path), os.R_OK) else 1

    def IsDirectory(self, path: str) -> bool:
        """True when ``path`` names a directory."""
        return os.path.isdir(self.ExpandPathName(path))

    def IsFile(self, path: str) -> bool:
        """True when ``path`` names a regular file."""
        return os.path.isfile(self.ExpandPathName(path))

    def ExpandPathName(self, path: str) -> str:
        """``~`` and ``$VARS`` expanded, as ``TSystem::ExpandPathName`` does."""
        return os.path.expandvars(os.path.expanduser(path))

    def Getenv(self, name: str) -> str:
        """The environment variable, or an empty string when unset, which is ROOT's answer."""
        return os.environ.get(name, "")

    def Setenv(self, name: str, value: str) -> None:
        """Set an environment variable for this process."""
        os.environ[name] = value

    def MakeDirectory(self, path: str) -> int:
        """Create a directory and its parents; 0 when it exists afterwards."""
        try:
            os.makedirs(self.ExpandPathName(path), exist_ok=True)
        except OSError:
            return 1
        return 0

    def Unlink(self, path: str) -> int:
        """Remove a file; 0 when it is gone, 1 when it could not be removed."""
        try:
            os.unlink(self.ExpandPathName(path))
        except OSError:
            return 1
        return 0

    def Exec(self, command: str, *_args: Any) -> int:
        """Record a shell command rather than run it: a library does not spawn shells."""
        self._commands.append(command)
        return 0

    def GetExecutedCommands(self) -> list[str]:
        """Every command ``Exec`` was given, so a caller can see what was only recorded."""
        return list(self._commands)


class TPluginHandler:
    """One entry of ROOT's plugin table: the class it serves and the library it would load."""

    ClassName = "TPluginHandler"

    def __init__(self, cls: str, lib: str) -> None:
        #: The class name this handler serves, and the library ROOT would resolve it in.
        self._class, self._lib = cls, lib

    def GetClass(self) -> str:
        """The class name this handler serves."""
        return self._class

    def GetPlugin(self) -> str:
        """The library ROOT would ``dlopen``; nothing is loaded here, so it is only remembered."""
        return self._lib


class TPluginManager:
    """ROOT's class-name-to-handler table, answered from what was added to it."""

    ClassName = "TPluginManager"

    def __init__(self) -> None:
        #: ``class name`` -> handler, as ``AddHandler`` was told.
        self._handlers: dict[str, TPluginHandler] = {}

    def AddHandler(self, cls: str, lib: str, *_rest: Any) -> None:
        """Record that ``cls`` is served by ``lib``."""
        self._handlers[cls] = TPluginHandler(cls, lib)

    def FindHandler(self, cls: str, *_args: Any) -> TPluginHandler | None:
        """The handler for ``cls``, or ``None`` as ROOT answers for a class it does not know."""
        return self._handlers.get(cls)


class TRint:
    """ROOT's interactive session: the command history, and the lines that were run.

    A macro drives another script through ``r.ProcessLine(line)`` and reads back what ran. There
    is no terminal here, so the history is the whole state and the line is handed to the same
    interpreter ``.x`` and ``gROOT.ProcessLine`` use.
    """

    ClassName = "TRint"

    def __init__(self, app: Any = None, prompt: str = "root [0] ") -> None:
        #: The application the session belongs to, the prompt text, and every line run.
        self._app = app
        self._prompt = prompt
        self._history: list[str] = []
        self._interpreter: Any = None

    def SetInterpreter(self, interpreter: Any) -> None:
        """Hand the session the object whose ``process_line`` runs a line."""
        self._interpreter = interpreter

    def ProcessLine(self, line: str, *_args: Any) -> int:
        """Run one line through the interpreter and remember it; 0 when it ran."""
        self._history.append(line)
        if self._interpreter is not None:
            self._interpreter.process_line(line)
        return 0

    def Run(self, line: str, *_args: Any) -> int:
        """ROOT's ``Run`` is ``ProcessLine`` without the history entry."""
        if self._interpreter is not None:
            self._interpreter.process_line(line)
        return 0

    def GetPrompt(self) -> str:
        """The prompt text, as ROOT's ``TRint`` shows it."""
        return self._prompt

    def SetPrompt(self, prompt: str) -> None:
        """Change the prompt; nothing draws it, so it is only remembered."""
        self._prompt = prompt

    def GetHistory(self) -> list[str]:
        """Every line run through this session, oldest first."""
        return list(self._history)

    def Clear(self, *_args: Any) -> None:
        """Forget the history, as ``TRint::Clear`` clears the buffer."""
        self._history.clear()

    def GetApp(self) -> Any:
        """The application this session belongs to."""
        return self._app


#: ``gSystem``: one per process, as ROOT has one - :mod:`.system`'s, which is the object
#: gathered into ``ROOT``. A stub of its own here would shadow it, which is what made
#: ``ROOT.gSystem.Load(...)`` answer the stub; ``pytest tests/test_pyroot_session.py`` pins it.
#:
#: ``TApplication``: ROOT has ``TRint`` derive from it, and a program translated here has no
#: application but the session it runs in - so the two are one class, and a macro that says
#: ``gApplication`` or ``TApplication`` gets the interpreter either way. ``plumbing`` records a
#: stub for the name earlier in the gather, and this one, later, is the class a caller gets.
TApplication = TRint
