"""``gClient``: ROOT's connection to the window system, where there is none.

Every interface begins with ``gClient->GetRoot()``, the window the first frame is put in. In
batch mode - which is how ROOT runs a macro with ``-b``, and the only way one is run here -
ROOT has a client all the same, over a window system that does nothing: frames are made, laid
out and mapped, and no window opens. This is that client.
"""

from __future__ import annotations

from typing import Any

from . import guiwindows as _records
from .collections import TList
from .guirecords import _Widget
from .refs import store

__all__ = ["TGClient", "gClient"]


class _Pool(_Widget):
    """The shared pictures, fonts and graphics contexts: each made as it is first asked for."""

    ClassName = "TGResourcePool"

    def GetPicturePool(self) -> Any:
        """``GetPicturePool``: the pool of pictures, which this one has in it."""
        return self._kept_pictures

    def __init__(self, *given: Any) -> None:
        super().__init__(*given)
        self._kept_pictures = _records.TGPicturePool()  # type: ignore[attr-defined]

    def _font(self) -> Any:
        return _records.TGFont("helvetica")  # type: ignore[attr-defined]

    def _context(self) -> Any:
        return _records.TGGC()  # type: ignore[attr-defined]

    GetDefaultFont = GetMenuFont = GetMenuHiliteFont = GetStatusFont = GetIconFont = _font
    GetFrameGC = GetBckgndGC = GetHiliteGC = GetShadowGC = GetWhiteGC = GetBlackGC = _context
    GetSelectedGC = GetDocumentBckgndGC = GetTipGC = _context


class TGClient(_Widget):
    """``TGClient``: the connection to the window system; here, to none."""

    ClassName = "TGClient"

    def __init__(self, *given: Any) -> None:
        super().__init__(*given)
        self._root = _records.TGWindow()  # type: ignore[attr-defined]
        self._pool = _Pool()

    def GetRoot(self) -> Any:
        """``GetRoot``: the screen's own window, which the first frames are put in."""
        return self._root

    GetDefaultRoot = GetRoot

    def GetResourcePool(self) -> Any:
        return self._pool

    def GetPicturePool(self) -> Any:
        return self._pool.GetPicturePool()

    def GetPicture(self, name: Any) -> Any:
        """``GetPicture(name)``: the pool's, which is the null pointer for one of ROOT's icons."""
        return self.GetPicturePool().GetPicture(name)

    def FreePicture(self, picture: Any) -> None:
        self.GetPicturePool().FreePicture(picture)

    def GetFont(self, name: Any, *given: Any) -> Any:
        return _records.TGFont(str(name), *given)  # type: ignore[attr-defined]

    def GetGC(self, *given: Any) -> Any:
        return _records.TGGC(*given)  # type: ignore[attr-defined]

    def GetColorByName(self, name: Any, pixel: Any = None) -> bool:
        """``GetColorByName(name, pixel)``: the colour's pixel, 0 as every one is where there
        is no screen."""
        del name
        store(pixel, 0)
        return True

    def GetListOfWindows(self) -> TList:
        """``GetListOfWindows``: those the window system shows, which are none."""
        return TList()


#: ``gClient``: the one client of the session.
gClient = TGClient()
