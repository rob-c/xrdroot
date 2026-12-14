"""``RWebDisplayArgs``: which browser a web window is to be shown in, and how.

xrdroot opens no browser, as ROOT opens none in batch mode, so the only part of it that is
acted on is whether it asks for a browser without a screen, which ``Show`` then refuses. The
rest is kept for the program that asks for it back.
"""

from __future__ import annotations

import re
from enum import IntEnum
from typing import Any

__all__ = ["RWebDisplayArgs"]


class EBrowserKind(IntEnum):
    """``RWebDisplayArgs::EBrowserKind``: the kinds of browser, in ROOT's order."""

    kChrome, kEdge, kSafari, kFirefox, kNative, kCEF, kQt6 = range(7)
    kLocal, kDefault, kServer, kEmbedded, kOff, kOn, kCustom = range(7, 14)


#: The name of each that ``SetBrowserKind`` takes, but for those that have none.
_NAMES = {
    EBrowserKind.kChrome: "chrome", EBrowserKind.kSafari: "safari",
    EBrowserKind.kFirefox: "firefox", EBrowserKind.kNative: "native", EBrowserKind.kCEF: "cef",
    EBrowserKind.kQt6: "qt6", EBrowserKind.kLocal: "local", EBrowserKind.kDefault: "default",
    EBrowserKind.kServer: "server", EBrowserKind.kEmbedded: "embed", EBrowserKind.kOff: "off",
    EBrowserKind.kOn: "on",
}  # fmt: skip
#: Every name one may be asked for by.
_KNOWN = {name: kind for kind, name in _NAMES.items()} | {
    "": EBrowserKind.kOn, "qt": EBrowserKind.kQt6, "dflt": EBrowserKind.kDefault,
    "browser": EBrowserKind.kDefault,
}  # fmt: skip

#: A window's size in the name of a browser's stead; ROOT takes a place after it for nothing.
_SIZE = re.compile(r"(\d+)x(\d+)(?:\+\d+\+\d+)?")


def _kept(member: str, kind: Any) -> tuple[Any, Any]:
    """The getter and the setter of something kept; the setter gives the object back."""

    def get(self: Any) -> Any:
        return getattr(self, member)

    def put(self: Any, value: Any) -> Any:
        setattr(self, member, kind(value))
        return self

    return get, put


def _switch(member: str) -> tuple[Any, Any]:
    """The same of something that is on or off, which its setter turns on."""

    def put(self: Any, on: Any = True) -> None:
        setattr(self, member, bool(on))

    return _kept(member, bool)[0], put


class RWebDisplayArgs:
    """``RWebDisplayArgs(browser)``, or ``(width, height, x, y, browser)``."""

    EBrowserKind = EBrowserKind
    (kChrome, kEdge, kSafari, kFirefox, kNative, kCEF, kQt6, kLocal, kDefault, kServer,
     kEmbedded, kOff, kOn, kCustom) = EBrowserKind  # fmt: skip

    def __init__(self, *given: Any) -> None:
        self._kind, self._exec = EBrowserKind.kNative, ""
        self._url = self._options = self._extra = self._output = ""
        self._page = self._widget = ""
        self._server: Any = None
        self._batch = self._headless = False
        self._standalone = True
        self._width = self._height = 0
        self._x = self._y = -1
        browser = given[4:] if len(given) > 1 else given
        self.SetBrowserKind(*(browser or ("",)))
        if len(given) > 1:
            self.SetSize(*given[:2])
            self.SetPos(*given[2:4])

    GetUrl, SetUrl = _kept("_url", str)
    GetUrlOpt, SetUrlOpt = _kept("_options", str)
    GetPageContent, SetPageContent = _kept("_page", str)
    GetWidgetKind, SetWidgetKind = _kept("_widget", str)
    GetExtraArgs, SetExtraArgs = _kept("_extra", str)
    GetRedirectOutput, SetRedirectOutput = _kept("_output", str)
    GetHttpServer, SetHttpServer = _kept("_server", lambda server: server)
    GetWidth, SetWidth = _kept("_width", int)
    GetHeight, SetHeight = _kept("_height", int)
    GetX, SetX = _kept("_x", int)
    GetY, SetY = _kept("_y", int)
    IsBatchMode, SetBatchMode = _switch("_batch")
    IsHeadless, SetHeadless = _switch("_headless")
    IsStandalone, SetStandalone = _switch("_standalone")

    def SetSize(self, width: Any, height: Any) -> RWebDisplayArgs:
        self._width, self._height = int(width), int(height)
        return self

    def SetPos(self, x: Any = -1, y: Any = -1) -> RWebDisplayArgs:
        self._x, self._y = int(x), int(y)
        return self

    # -- the browser

    def SetBrowserKind(self, browser: Any) -> RWebDisplayArgs:
        """``SetBrowserKind``: one of the kinds, or its name; a size for a browser of the
        machine's own; ``headless``; and anything else is a command that starts one."""
        if isinstance(browser, int):
            self._kind = EBrowserKind(browser)
            return self
        name = str(browser)
        size = _SIZE.fullmatch(name)
        if size is not None:
            self._kind = EBrowserKind.kNative
            self.SetSize(*size.groups())
        elif name == "headless":
            self._kind, self._headless = EBrowserKind.kOn, True
        elif name in _KNOWN:
            self._kind = _KNOWN[name]
        else:
            self.SetCustomExec(name)
        return self

    def GetBrowserKind(self) -> int:
        return self._kind

    def GetBrowserName(self) -> str:
        """``GetBrowserName``: the name of the kind, or the first word of the command."""
        return _NAMES.get(self._kind) or self.GetCustomExec().partition(" ")[0]

    def SetCustomExec(self, command: Any) -> None:
        self._kind, self._exec = EBrowserKind.kCustom, str(command)

    def GetCustomExec(self) -> str:
        """``GetCustomExec``: the command that starts the browser, where it is one."""
        return self._exec if self._is("kCustom") else ""

    def _is(self, *kinds: str) -> bool:
        return self._kind.name in kinds

    def IsInteractiveBrowser(self) -> bool:
        """``IsInteractiveBrowser``: is it a browser someone is to look at?"""
        return not self._headless and self._is(
            "kOn", "kNative", "kChrome", "kEdge", "kSafari", "kFirefox", "kDefault", "kCustom")

    def IsLocalDisplay(self) -> bool:
        """``IsLocalDisplay``: is it one inside the program, which needs no server?"""
        return self._is("kLocal", "kCEF", "kQt6")

    def IsSupportHeadless(self) -> bool:
        return self._is("kNative", "kDefault", "kOn", "kChrome", "kEdge", "kFirefox", "kCEF",
                        "kQt6")  # fmt: skip

    def __str__(self) -> str:
        """What ``Show`` is asked for in one word."""
        return "headless" if self._headless else self.GetBrowserName()

    # -- the address

    def AppendUrlOpt(self, option: Any) -> None:
        """``AppendUrlOpt``: one more option for the end of the address."""
        if str(option):
            self._options = "&".join(filter(None, (self._options, str(option))))

    def GetFullUrl(self) -> str:
        """``GetFullUrl``: the address with the options, before what it has after a ``#``."""
        if not self._url or not self._options:
            return str(self._url)
        address, mark, place = self._url.partition("#")
        return f"{address}{'&' if '?' in address else '?'}{self._options}{mark}{place}"
