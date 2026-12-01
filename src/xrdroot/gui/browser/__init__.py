"""``xrdroot.gui.browser``: ROOT's object browser window, built from Qt widgets.

ROOT's ``TBrowser`` opens a ``TRootBrowser``: a menu bar, a *Files* panel with a
tree of what there is to look at, a stack of closable tabs holding a canvas and
a text editor, a *Command* tab underneath, and a status bar in four parts. This
package is that window and its parts, as widgets and nothing more: what a tree
item *means* - a key to read, a directory to list, a histogram to draw - is
ROOT's knowledge and lives with ``TBrowser`` in :mod:`xrdroot.pyroot`, which
drives these widgets through the callbacks they hold. So the window knows no
ROOT class, and a test can click it without a file open.

Qt is imported inside the functions that build a widget, never at import time,
so importing this package - all of it, at once - costs nothing and needs no display.
"""

from __future__ import annotations

from .canvastab import CanvasTab
from .command import CommandTab
from .editor import EditorTab
from .filepanel import FilePanel
from .icons import icon
from .listtree import ListTree
from .mainframe import BrowserWindow
from .qt import application, has_display, process_events

__all__ = ["BrowserWindow", "CanvasTab", "CommandTab", "EditorTab", "FilePanel", "ListTree",
           "application", "has_display", "icon", "process_events"]  # fmt: skip
