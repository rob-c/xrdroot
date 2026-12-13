"""ROOT's pictures of its windows, and the pool that shares them, where no window is drawn.

A picture is a pixmap of the window system and its mask. In batch mode there is no window system:
both numbers are 0, and any pixmap at all is said to be one pixel by one. What is kept of a
picture is so its name, which the pool finds it by again, and how many are using it.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .guiplaces import MADE

__all__: list[str] = []


class _Picture:
    """``TGPicture``: a pixmap and its mask, by a name with its size in it."""

    def __init__(self, name: Any = "", pixmap: Any = None, mask: int = 0) -> None:
        super().__init__()
        self._name = str(name)
        self._pixmap, self._mask = int(pixmap or 0), int(mask)
        self._side = 0 if pixmap is None else 1
        self._users = 1

    def GetWidth(self) -> int:
        """``GetWidth``: one pixel, or none of a picture that was never made."""
        return self._side

    GetHeight = GetWidth

    def GetPicture(self) -> int:
        """``GetPicture``: the pixmap."""
        return self._pixmap

    def GetMask(self) -> int:
        return self._mask

    def IsScaled(self) -> bool:
        return False

    def Print(self, option: str = "") -> None:
        del option
        print(f"TGPicture: {self._name}, ref cnt = {self._users} {self._pixmap:x}")

    @staticmethod
    def HashName(name: Any, width: int, height: int) -> str:
        """``HashName``: what the pool calls the picture of that name and size."""
        return f"{name}__{int(width)}x{int(height)}"


def _from_xpm(name: Any, lines: Any) -> Any:
    """The picture of XPM data, new every time: ROOT names it by its size, but reads the width
    for the height too, and forgets to keep it in the pool."""
    first = lines[0] if len(lines) else None
    if not first:
        return None
    width = int(str(first).split()[0])
    return MADE["TGPicture"](_Picture.HashName(name, width, width), 0, 0)


class _PicturePool:
    """``TGPicturePool``: the pictures there are, each shared by all who ask for its name."""

    def __init__(self, *given: Any) -> None:
        super().__init__(*given)
        self._pictures: dict[str, Any] = {}

    def GetPicture(self, name: Any, pixmap: Any = None, mask: int = 0) -> Any:
        """``GetPicture(name)``, ``(name, pixmap, mask)`` or ``(name, xpm)``: the one of that
        name, made of the pixmap if there is none yet. A name alone that nothing here was given
        is the null pointer, as ROOT's is for a file its ``icons`` directory has not: that is
        not here."""
        if pixmap is not None and not isinstance(pixmap, (int, np.integer)):
            return _from_xpm(name, pixmap)
        if pixmap is not None:
            name = _Picture.HashName(name, 1, 1)
        found = self._pictures.get(str(name))
        if found is not None:
            found._users += 1
        elif pixmap is not None:
            found = self._pictures[name] = MADE["TGPicture"](name, pixmap, mask)
        return found

    def GetPictureOrEmpty(self, name: Any) -> Any:
        """``GetPictureOrEmpty(name)``: one of no size, in the place of the null pointer."""
        return self.GetPicture(name) or MADE["TGPicture"]("Empty")

    def FreePicture(self, picture: Any) -> None:
        """``FreePicture``: one fewer uses it, and with the last of them it goes."""
        name = picture.GetName() if picture else ""
        held = self._pictures.get(name)
        if held is not None and held is picture:
            held._users -= 1
            if not held._users:
                del self._pictures[name]


#: What these classes do, for :data:`.guiwindows.BEHAVIOUR`.
PICTURES: dict[str, type] = {"TGPicture": _Picture, "TGPicturePool": _PicturePool}
