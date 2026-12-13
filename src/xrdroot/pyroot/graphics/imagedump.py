"""``TImageDump``: a picture that a pad paints itself into, written when it is closed.

``gPad->Paint()`` paints into each one that is open, and ``GetImage`` is the picture to work on
before it is written. One of type 114 is for its picture alone and is never written.
"""

from __future__ import annotations

from typing import Any

from .images import TASImage
from .postscript import OPEN, TVirtualPS

__all__ = ["TImageDump"]

#: The type of one kept in memory.
IN_MEMORY = 114


class TImageDump(TVirtualPS):
    """``TImageDump(name)``: the next pad painted, as the file its name's ending says."""

    classname = "TImageDump"

    def __init__(self, filename: Any = "", kind: int = 0) -> None:
        super().__init__(filename, kind)
        self.fName = str(filename)
        self._image = TASImage()

    def GetImage(self) -> TASImage:
        return self._image

    def GetType(self) -> int:
        return self.fOrientation

    def Close(self, option: str = "") -> None:
        """Write the picture, once, where there is a name to write it to."""
        if self.fClosed:
            return
        self.fClosed = True
        OPEN.remove(self)
        if self.fOrientation != IN_MEMORY and self.fName:
            self._image.WriteImage(self.fName)


def taken(pad: Any) -> None:
    """The pad painted into each ``TImageDump`` that is open."""
    for device in OPEN:
        if isinstance(device, TImageDump):
            device.GetImage().FromPad(pad)
