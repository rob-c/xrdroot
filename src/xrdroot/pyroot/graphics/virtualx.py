"""``gVirtualX`` under ROOT's path: the seam itself lives in :mod:`xrdroot.canvas.virtualx`.

It is defined there because two components need it - this one, and the GUI, which is a
leaf inside graphics and may not import ``pyroot``. Nothing is re-implemented here:
every name is the canvas module's own object, so a session that sets the system through
either path sets the same one. ``gVirtualX`` itself is the one translation: the engine's
session object answers the registry name of its implementation, which
:func:`xrdroot.canvas.virtualx.set_virtual_x` round-trips, while ROOT's
``gVirtualX->GetName()`` answers the class the session runs - the base ``TVirtualX``
where there is no window, the implementation's name where there is one.
"""

from __future__ import annotations

from typing import Any

from ...canvas.virtualx import (
    IMPLEMENTATIONS,
    BatchVirtualX,
    QtVirtualX,
    TVirtualX,
    set_virtual_x,
    virtual_x,
)
from ...canvas.virtualx import gVirtualX as _session_virtual_x

__all__ = [
    "IMPLEMENTATIONS",
    "RootVirtualX",
    "BatchVirtualX",
    "QtVirtualX",
    "TVirtualX",
    "gVirtualX",
    "set_virtual_x",
    "virtual_x",
]


class RootVirtualX:
    """``gVirtualX`` as a translated program reads it: ROOT's names, the engine's answers.

    Every call reaches the engine's live session object, so a window that switches the
    system is seen by a name held earlier; only the name and the representation differ,
    which the pyunittests pin.
    """

    def GetName(self) -> str:
        """``GetName``: ``TVirtualX`` where there is no window, else the implementation's name."""
        return "TVirtualX" if _session_virtual_x.IsBatch() else _session_virtual_x.GetName()

    def __getattr__(self, name: str) -> Any:
        return getattr(_session_virtual_x, name)

    def __repr__(self) -> str:
        return f"<{self.GetName()}>"


#: ``gVirtualX``: the window system in use, in ROOT's names - one wrapper over the
#: engine's live session object, which a window switches under it.
gVirtualX = RootVirtualX()

