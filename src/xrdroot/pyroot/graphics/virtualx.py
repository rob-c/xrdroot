"""``gVirtualX`` under ROOT's path: the seam itself lives in :mod:`xrdroot.canvas.virtualx`.

It is defined there because two components need it - this one, and the GUI, which is a
leaf inside graphics and may not import ``pyroot``. Nothing is re-implemented here:
every name is the canvas module's own object, so a session that sets the system through
either path sets the same one.
"""

from __future__ import annotations

from ...canvas.virtualx import (
    IMPLEMENTATIONS,
    BatchVirtualX,
    QtVirtualX,
    TVirtualX,
    gVirtualX,
    set_virtual_x,
    virtual_x,
)

__all__ = [
    "BatchVirtualX",
    "IMPLEMENTATIONS",
    "QtVirtualX",
    "TVirtualX",
    "gVirtualX",
    "set_virtual_x",
    "virtual_x",
]
