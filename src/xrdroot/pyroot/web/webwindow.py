"""``RWebWindow`` and ``RFileDialog``: ROOT 7's windows in a web browser, where none is opened.

A web window is a page a browser loads from ROOT and the messages the two send each other. In
batch mode - which is how a macro is run here - ROOT ignores ``Show()`` without a word: no
server is started, no browser, nobody connects, and the macro goes on. So here: a window keeps
the page, the size and the callbacks it is given, and answers that it has no connections.

A window shown ``headless`` is another matter, for ROOT then starts a browser with no screen and
talks to it. That is refused, as is waiting for an answer nobody can give.
"""

from __future__ import annotations

from secrets import token_hex
from typing import Any, NoReturn

from ... import plugins
from ...errors import UnsupportedFeatureError

__all__ = ["RBrowser", "RFileDialog", "RWebWindow", "THttpWSHandler"]

#: How many numbers a window's key is made of.
KEY_PARTS = 8


def _shown(what: str, given: Any) -> int:
    """``Show``: nothing, as in ROOT's batch mode, unless a browser was asked for all the same."""
    if "headless" in str(given).lower():
        raise UnsupportedFeatureError(
            f"{what}::Show({str(given)!r}) starts a web browser without a screen and talks to the "
            "page in it, and xrdroot runs no browser; Show() with no argument is ignored, as ROOT "
            "ignores it in batch mode, and TCanvas::SaveAs writes a picture without a browser"
        )
    return 0


def _unanswered(what: str, instead: str) -> NoReturn:
    raise UnsupportedFeatureError(
        f"{what} waits for an answer from a page in a web browser, and xrdroot opens none, so "
        f"there would never be one; {instead}"
    )


class RWebWindow:
    """``RWebWindow``: a page for a browser, what it is to be told, and nobody reading it."""

    #: How many windows there have been, which is what each is called by.
    made = 0

    def __init__(self) -> None:
        self._page, self._panel, self._size, self._place = "", "", (0, 0), (-1, -1)
        self._limit, self._version, self._user = 1, "", ""
        #: What to call when a browser connects, sends something, and goes.
        self._callbacks: dict[str, Any] = {}
        RWebWindow.made += 1
        self._address = f"win{RWebWindow.made}"

    @staticmethod
    def Create() -> RWebWindow:
        return RWebWindow()

    def SetDefaultPage(self, page: Any) -> None:
        """``SetDefaultPage``: the page itself, or ``file:`` and the name of it."""
        self._page = str(page)

    def SetPanelName(self, name: Any) -> None:
        """``SetPanelName``: the openui5 panel shown, on ROOT's own page for one."""
        self._panel = str(name)
        self.SetDefaultPage("file:rootui5sys/panel/panel.html")

    def SetGeometry(self, width: int, height: int) -> None:
        self._size = (int(width), int(height))

    def GetWidth(self) -> int:
        return self._size[0]

    def GetHeight(self) -> int:
        return self._size[1]

    def SetPosition(self, x: int, y: int) -> None:
        self._place = (int(x), int(y))

    def GetX(self) -> int:
        return self._place[0]

    def GetY(self) -> int:
        return self._place[1]

    def SetConnLimit(self, limit: int = 0) -> None:
        """``SetConnLimit``: how many browsers may have it open at once; 0 for any number."""
        self._limit = int(limit)

    def GetConnLimit(self) -> int:
        return self._limit

    def SetClientVersion(self, version: Any) -> None:
        self._version = str(version)

    def GetClientVersion(self) -> str:
        return self._version

    def SetUserArgs(self, args: Any) -> None:
        self._user = str(args)

    def GetUserArgs(self) -> str:
        return self._user

    def SetConnectCallBack(self, called: Any) -> None:
        self._callbacks["connect"] = called

    def SetDataCallBack(self, called: Any) -> None:
        self._callbacks["data"] = called

    def SetDisconnectCallBack(self, called: Any) -> None:
        self._callbacks["disconnect"] = called

    def SetCallBacks(self, connect: Any, data: Any, disconnect: Any = None) -> None:
        """``SetCallBacks``: what is called when a browser connects, sends something and goes."""
        self.SetConnectCallBack(connect)
        self.SetDataCallBack(data)
        self.SetDisconnectCallBack(disconnect)

    def Show(self, args: Any = "") -> int:
        """``Show``: 0, for no connection, since in batch mode ROOT ignores it."""
        return _shown("RWebWindow", args)

    def IsShown(self) -> bool:
        return False

    def GetAddr(self) -> str:
        return self._address

    def GetUrl(self, remote: bool = True) -> str:
        """``GetUrl``: where on the server the page would be, with the key a browser would have
        to give; in batch mode there is no server for it to be on."""
        del remote
        return f"/{self._address}/?key={'-'.join(token_hex(4) for _ in range(KEY_PARTS))}"

    def TerminateROOT(self) -> None:
        """``TerminateROOT``: end the program, as a page's Quit does."""
        application: Any = plugins.require("interpreter.application")
        application.Terminate()

    def NumConnections(self, pending: bool = False) -> int:
        del pending
        return 0

    def HasConnection(self, connection: int = 0, active: bool = True) -> bool:
        del connection, active
        return False

    def CanSend(self, connection: int, direct: bool = True) -> bool:
        del connection, direct
        return False

    def Send(self, connection: int, data: Any) -> None:
        """``Send``: to a connection there is not, which ROOT also sends nothing."""

    def SendBinary(self, connection: int, data: Any, length: int | None = None) -> None:
        """``SendBinary``: nor anything in bytes."""

    def CloseConnections(self) -> None:
        """``CloseConnections``: there are none."""

    def Sync(self) -> None:
        """``Sync``: there is no message waiting to be dealt with."""

    UseServerThreads = StartThread = StopThread = AssignThreadId = Reset = Sync

    def WaitFor(self, check: Any) -> NoReturn:
        """Refused: what it waits for is what a page would have sent."""
        del check
        _unanswered("RWebWindow::WaitFor", "call the function that deals with the answer yourself")

    def WaitForTimed(self, check: Any, duration: float = 50.0) -> NoReturn:
        """Refused, as ``WaitFor`` is: the time would only pass."""
        del duration
        self.WaitFor(check)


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


class THttpWSHandler(metaclass=_Refused):
    """``THttpWSHandler``: the program's end of a web socket a browser holds open."""

    why = (
        "THttpWSHandler answers a web socket, which a browser holds open to be sent to, and "
        "xrdroot's THttpServer answers requests one at a time and no web sockets; publish the "
        "objects with THttpServer::Register, and let the page ask again for what changes"
    )
