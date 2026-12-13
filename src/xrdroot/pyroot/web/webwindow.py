"""``RFileDialog``, and the classes of ROOT 7's whose work is all a web browser's.

In batch mode - which is how a macro is run here - ROOT ignores ``Show()`` of a dialogue without
a word, and so it is here: it keeps what it is given, and nobody chooses a file. Waiting for
somebody to is refused, and so are the browser and the viewer, which are nothing but pages.
A window of the program's own is :mod:`.rwebwindow`'s.
"""

from __future__ import annotations

from typing import Any, NoReturn

from ...errors import UnsupportedFeatureError
from .rwebwindow import _shown

__all__ = ["RBrowser", "RFileDialog", "RGeomDescription", "RGeomViewer"]


def _unanswered(what: str, instead: str) -> NoReturn:
    raise UnsupportedFeatureError(
        f"{what} waits for an answer from a page in a web browser, and xrdroot opens none, so "
        f"there would never be one; {instead}"
    )


class RFileDialog:
    """``RFileDialog``: the dialogue a browser shows to choose a file in, which nobody does."""

    kOpenFile, kSaveAs, kNewFile = range(3)
    EDialogTypes = int

    def __init__(self, kind: int = 0, title: Any = "", name: Any = "") -> None:
        self._kind, self._title, self._name = int(kind), str(title), str(name)
        self._filters: list[str] = []
        self._filter, self._movable, self._callback = "", True, None

    def GetType(self) -> int:
        return self._kind

    def SetCallback(self, called: Any) -> None:
        """``SetCallback``: what is called with the name once one is chosen."""
        self._callback = called

    def SetNameFilters(self, filters: Any) -> None:
        self._filters = [str(one) for one in filters]

    def GetNameFilters(self) -> list[str]:
        return self._filters

    def SetSelectedFilter(self, name: Any) -> None:
        self._filter = str(name)

    def GetSelectedFilter(self) -> str:
        return self._filter

    def SetCanChangePath(self, on: bool = True) -> None:
        self._movable = bool(on)

    def GetCanChangePath(self) -> bool:
        return self._movable

    def Show(self, args: Any = "") -> None:
        """``Show``: nothing, as of a window."""
        _shown("RFileDialog", args)

    def Hide(self) -> None:
        """``Hide``: it was not shown."""

    def IsCompleted(self) -> bool:
        """``IsCompleted``: has a name been chosen? Never, with no one to choose it."""
        return False

    def GetFileName(self) -> str:
        """``GetFileName``: the name chosen, empty until one is."""
        return ""

    @staticmethod
    def OpenFile(title: Any = "", name: Any = "") -> NoReturn:
        """Refused: it returns only when a file has been chosen."""
        del title, name
        _unanswered("RFileDialog", "give the file's name to the macro as an argument")

    SaveAs = NewFile = OpenFile


class _Refused(type):
    """A class that is in ROOT and all of whose work is a browser's: named, and refused where
    anything is asked of it or it is made. A class may be made from it, as a macro's are."""

    why: str

    def __call__(cls, *given: Any, **named: Any) -> NoReturn:
        raise UnsupportedFeatureError(cls.why)

    def __getattr__(cls, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise UnsupportedFeatureError(cls.why)


class RBrowser(metaclass=_Refused):
    """``RBrowser``: ROOT 7's object browser, a page in a web browser."""

    why = (
        "RBrowser is a page in a web browser, and xrdroot opens none, as ROOT's own 'cannot run "
        "in web batch mode'; TBrowser lists a file's objects here, and TFile::ls prints them"
    )


class RGeomDescription(metaclass=_Refused):
    """``RGeomDescription``: a geometry written out for JSROOT to draw in a web browser."""

    why = (
        "RGeomDescription writes a geometry in the form JSROOT draws it from in a web browser, "
        "which xrdroot does not write; TGeoVolume::Draw draws it in a canvas, and "
        "TGeoManager::Export writes it to a ROOT or a GDML file"
    )


class RGeomViewer(metaclass=_Refused):
    """``RGeomViewer``: the web browser's page that draws a geometry."""

    why = (
        "RGeomViewer draws a geometry in a web browser, and xrdroot opens none; "
        "TGeoVolume::Draw draws it in a canvas, which SaveAs writes to a picture"
    )
