"""``RFileDialog``, ``RFitPanel``, and the classes of ROOT 7's whose work is all a web browser's.

In batch mode - which is how a macro is run here - ROOT ignores ``Show()`` of a dialogue without
a word, and so it is here: it keeps what it is given, and nobody chooses a file. Waiting for
somebody to is refused, and so is the browser, which is nothing but a page.
A window of the program's own is :mod:`.rwebwindow`'s.
"""

from __future__ import annotations

from typing import Any, NoReturn

from ...errors import UnsupportedFeatureError
from .rwebwindow import _shown

__all__ = ["RBrowser", "RFileDialog", "RFitPanel"]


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


class RFitPanel:
    """``RFitPanel``: what is to be fitted from a page, which in batch mode nobody opens."""

    def __init__(self, title: Any = "Fit panel") -> None:
        self._title = str(title)
        #: The histograms given, which the panel holds on to, and the name of the one chosen.
        self._objects: list[Any] = []
        self._chosen = ""
        self._canvas: Any = None
        self._kept: Any = None

    def AssignHistogram(self, histogram: Any) -> None:
        """``AssignHistogram``: what is fitted - a histogram, or the name of one of the open
        file's or the session's."""
        if isinstance(histogram, str):
            self._chosen = f"gdir::{histogram}"
            return
        self._objects.append(histogram)
        self._chosen = f"panel::{histogram.GetName()}"

    def AssignCanvas(self, canvas: Any) -> None:
        """``AssignCanvas``: where the fit is drawn - a ``TCanvas``'s name, or an ``RCanvas``."""
        self._canvas = canvas

    def Show(self, args: Any = "") -> None:
        """``Show``: nothing, as of a window."""
        _shown("RFitPanel", args)

    def Hide(self) -> None:
        """``Hide``: it was not shown."""

    def ClearOnClose(self, handle: Any) -> None:
        """``ClearOnClose``: what is let go of when the page closes - the panel itself, mostly."""
        self._kept = handle

    def GetWindow(self) -> NoReturn:
        """Refused: the page's whole work is to ask for fits, and be sent them."""
        _unanswered("RFitPanel", "TH1::Fit, TGraph::Fit and TTree::Fit do what its button does")


#: What is in ``ROOT::Experimental`` of these.
EXPERIMENTAL = {"RFitPanel": RFitPanel}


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
