"""``THttpServer``: ROOT's HTTP server over the objects registered with it, and web windows.

Its endpoints answer a browser - the hierarchy, one object's JSON, one object's
streamed record, the value of a method, a command - and of the machine's filesystem only
what the program names (:mod:`.access` says who may ask for which). What it has no
answer for is the program's own to give (:mod:`.callarg`), and what a page holds a web socket
open for is a handler's (:mod:`.wshandler`). The windows ROOT 7 opens in a web browser are
:mod:`.rwebwindow`'s, and are never opened; what one that draws a geometry would be sent is
:mod:`.geomdata`'s.
"""

from __future__ import annotations

from .callarg import THttpCallArg
from .displayargs import RWebDisplayArgs
from .geomdata import RGeomDescription
from .geomviewer import RGeomHierarchy, RGeomViewer
from .httpserver import THttpServer
from .rwebwindow import RWebWindow, RWebWindowsManager
from .webwindow import RBrowser, RFileDialog, RFitPanel
from .wshandler import THttpWSHandler

__all__ = [
    "RBrowser",
    "RFileDialog",
    "RFitPanel",
    "RGeomDescription",
    "RGeomHierarchy",
    "RGeomViewer",
    "RWebDisplayArgs",
    "RWebWindow",
    "RWebWindowsManager",
    "THttpCallArg",
    "THttpServer",
    "THttpWSHandler",
]
