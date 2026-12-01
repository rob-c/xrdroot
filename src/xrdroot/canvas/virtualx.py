"""``gVirtualX``: the graphics system a canvas draws through - batch by default, Qt on request.

ROOT's ``gVirtualX`` is the window system - X11, Cocoa, Qt - and on a machine with
no window it is a batch implementation that collects the primitives and draws
nothing. Tutorials ask it what it is (``gVirtualX.InheritsFrom("TGCocoa")``) and set
attributes on it; both are answered here, by whichever implementation is in use.

This module is the seam, not the window. ``QtVirtualX`` is a *name* that reports
itself as Qt and records what a window would have been asked to do; the window
itself lives in :mod:`xrdroot.gui`, which asks for this implementation when it
opens. That direction matters: graphics stays a lower component than the GUI, and
importing this module never imports Qt.
"""

from __future__ import annotations

from typing import Any

from ..errors import UnsupportedFeatureError

__all__ = [
    "BatchVirtualX",
    "IMPLEMENTATIONS",
    "QtVirtualX",
    "TVirtualX",
    "gVirtualX",
    "set_virtual_x",
    "virtual_x",
]


class TVirtualX:
    """``TVirtualX``: the window system's interface, as much of it as a batch run needs."""

    #: The class ROOT's batch system reports itself as.
    _class_name = "TVirtualX"
    #: The name this implementation answers to in :func:`set_virtual_x`.
    NAME = "batch"

    def InheritsFrom(self, name: Any) -> bool:
        """``InheritsFrom``: whether this is, or derives from, the class named."""
        return str(name) == self._class_name or str(name) == "TVirtualX"

    def IsBatch(self) -> bool:
        """``IsBatch``: whether there is no window to draw into."""
        return True

    def GetName(self) -> str:
        """``GetName``: the implementation's name, as ROOT's backends spell theirs."""
        return "batch"

    def GetTitle(self) -> str:
        """``GetTitle``: what the window would be called."""
        return "ROOT's window system, in batch"

    def GetDisplay(self) -> str:
        """``GetDisplay``: the display string, empty where there is none."""
        return ""

    def SetDoubleBuffer(self, mode: Any = 1) -> None:
        """``SetDoubleBuffer``: nothing to double buffer where nothing is shown."""

    def SetCursor(self, *arguments: Any) -> None:
        """``SetCursor``: there is no cursor to set."""

    def SetTitle(self, *arguments: Any) -> None:
        """``SetTitle``: there is no window to name."""

    def MapWindow(self, *arguments: Any) -> None:
        """``MapWindow``: there is no window to map."""

    def Flush(self, *arguments: Any) -> None:
        """``Flush``: nothing was drawn, so nothing to flush."""

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.GetName()}>"


class BatchVirtualX(TVirtualX):
    """The window system with no window: the default, and what a batch run keeps."""


class QtVirtualX(TVirtualX):
    """``TGQt``: the window system as Qt would answer it, with what a window was asked.

    ``calls`` records ``("MapWindow", ...)``, ``("Flush", ...)`` and the like, so a test
    can prove a canvas asked the window system to show itself without needing a display.
    """

    #: The class ROOT's Qt window system reports itself as.
    _class_name = "TGQt"
    NAME = "qt"

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self._title = "ROOT's window system, in Qt"

    def IsBatch(self) -> bool:
        """``IsBatch``: a Qt session has a window, so no."""
        return False

    def GetName(self) -> str:
        """``GetName``: ``qt``."""
        return "qt"

    def GetTitle(self) -> str:
        """``GetTitle``: whatever the window was last named."""
        return self._title

    def GetDisplay(self) -> str:
        """``GetDisplay``: Qt's own display name."""
        return "qt"

    def InheritsFrom(self, name: Any) -> bool:
        """``InheritsFrom``: Qt answers to ``TGQt`` as well as ``TVirtualX``."""
        return str(name) in (self._class_name, "TVirtualX")

    def SetTitle(self, title: Any = "") -> None:
        """``SetTitle``: name the window, and record that it was named."""
        self._title = str(title)
        self.calls.append(("SetTitle", (title,)))

    def MapWindow(self, *arguments: Any) -> None:
        """``MapWindow``: show the window - recorded, because there may be no display."""
        self.calls.append(("MapWindow", arguments))

    def Flush(self, *arguments: Any) -> None:
        """``Flush``: paint what was drawn - recorded, for the same reason."""
        self.calls.append(("Flush", arguments))

    def SetCursor(self, *arguments: Any) -> None:
        """``SetCursor``: recorded, since a headless session has no pointer to change."""
        self.calls.append(("SetCursor", arguments))


#: The implementations :func:`set_virtual_x` can choose between, by name.
IMPLEMENTATIONS: dict[str, type[TVirtualX]] = {
    "batch": BatchVirtualX,
    "qt": QtVirtualX,
}

class _Current:
    """``gVirtualX`` itself: one object that delegates to whichever implementation is chosen.

    The identity matters. ``pyroot.graphics`` imports ``gVirtualX`` once and a macro holds
    it as a module-level name; rebinding a module global would leave those copies pointing
    at the old object, so the choice is kept behind this proxy instead.
    """

    def __init__(self) -> None:
        self._chosen: TVirtualX = BatchVirtualX()

    def choose(self, chosen: TVirtualX) -> None:
        """Make ``chosen`` the implementation every caller of this object now sees."""
        self._chosen = chosen

    def __getattr__(self, name: str) -> Any:
        return getattr(self._chosen, name)

    def __repr__(self) -> str:
        return repr(self._chosen)


#: ``gVirtualX``: the window system in use - batch until a window asks otherwise.
gVirtualX = _Current()


def virtual_x() -> Any:
    """``gVirtualX``, read the way a function call needs it."""
    return gVirtualX


def set_virtual_x(kind: str) -> Any:
    """Choose the window system: ``"batch"`` or ``"qt"``, refused by name otherwise."""
    chosen = str(kind).lower()
    if chosen not in IMPLEMENTATIONS:
        raise UnsupportedFeatureError(
            f"{kind!r} is not a window system xrdroot has: it has {', '.join(IMPLEMENTATIONS)}. "
            "A Qt session is opened by xrdroot.gui, which asks for 'qt' itself."
        )
    gVirtualX.choose(IMPLEMENTATIONS[chosen]())
    return gVirtualX
