"""``gSystem``, ``TRint`` and ``TPluginManager``: the one system, and the session objects.

``gSystem`` is the **object** - ``system.TSystem``'s one process-wide instance, which
answers the libraries (``Load``, the dynamic path, ``Exec`` as ``system()`` answers it)
and the files (``AccessPathName`` backwards, a directory made, a file removed) - as ROOT
exposes it and as every other ``g*`` here is: a name a program and a test read attributes
of, never a factory to call.

``gSystem`` is *not* exported from here: :mod:`.system` declares the single system object
already, and two modules exporting ``gSystem`` put whichever the namespace's gather
reaches last into ``ROOT`` - a second name for the same object today and a stub waiting to
shadow the real one tomorrow. ``ROOT.gSystem`` is ``system.gSystem`` by the gather.

``TRint`` and ``TApplication`` are the class the session runs in - the host's
``TApplication``, named both ways - but they are not exported from here: the provider
that answers them imports the interpreter, and the namespace's gather walks this
module's exports while it is still importing, which is not a moment to be loading
anything. :mod:`xrdroot.pyroot` answers both names from its own ``__getattr__``, as it
answers ``gInterpreter``, the first time a program reads them - one class, not a second
``TRint`` where a program needs the one it runs in. ``TPluginManager`` resolves the
class-name table it was told about.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ... import plugins
from .system import TSystem

if TYPE_CHECKING:
    #: Answered by :func:`__getattr__` as the host's ``TApplication``, one class, not a second -
    #: under both of ROOT's names for the one session class.
    TRint: Any
    TApplication: Any

__all__ = ["TPluginHandler", "TPluginManager", "TSystem"]


def __getattr__(name: str) -> Any:
    """``TRint`` and ``TApplication`` are the host's ``TApplication`` - one class, not two."""
    if name in ("TRint", "TApplication"):
        return plugins.require("interpreter.application_class")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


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

    def LoadPlugin(self) -> int:
        """``LoadPlugin``: -1, as ROOT answers when a plugin's library cannot be loaded.

        No plugin library is loaded by this kit, so a caller asking whether a handler for a
        remote transport could be loaded is told it could not and takes its own road.
        """
        return -1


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
