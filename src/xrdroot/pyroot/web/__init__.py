"""``THttpServer``: ROOT's HTTP server over the objects registered with it, and web windows.

Its endpoints answer a browser - the hierarchy, one object's JSON, one object's
streamed record, the value of a method, a command - and nothing of the machine's
filesystem, which ROOT's ``AddLocation`` would also publish and this refuses. What it has no
answer for is the program's own to give (:mod:`.callarg`), and what a page holds a web socket
open for is a handler's (:mod:`.wshandler`). The windows ROOT 7 opens in a web
browser are :mod:`.webwindow`'s, and are never opened.
"""

from __future__ import annotations

from .callarg import THttpCallArg
from .httpserver import THttpServer
from .rwebwindow import RWebWindow, RWebWindowsManager
from .webwindow import (
    RBrowser,
    RFileDialog,
    RGeomDescription,
    RGeomViewer,
)
from .wshandler import THttpWSHandler

__all__ = [
    "RBrowser",
    "RFileDialog",
    "RGeomDescription",
    "RGeomViewer",
    "RWebWindow",
    "RWebWindowsManager",
    "THttpCallArg",
    "THttpServer",
    "THttpWSHandler",
]
