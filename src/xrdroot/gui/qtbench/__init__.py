"""``xrdroot.gui.qtbench``: the workbench's window, in Qt.

The toolkit-free half of the workbench - what is open, what is plotted, which cuts are kept,
what a study found - is :mod:`xrdroot.gui.bench`, and it returns plain data. This half is the
window that shows it and turns the mouse into workbench calls, and nothing else: the Files dock,
the plot pane with its welcome page, the Selection dock, the Study dock, the bottom tabs, and the
``QMainWindow`` that holds them.

See ``docs/architecture/the-workbench-is-the-window-a-new-root-user-starts-in.md``. Qt is
imported where a widget is made rather than here, so importing this package costs nothing and
needs no display; :func:`xrdroot.gui.window.qt_modules` is the one place it is reached from,
and its refusal names the extra to install when PySide6 is missing.
"""

from __future__ import annotations

from .bottom import BottomDock
from .files import FilesDock
from .plot import PlotWidget
from .plotpane import PlotPane
from .selection import SelectionDock
from .study import StudyDock
from .window import BenchWindow, open_window

__all__ = [
    "BenchWindow",
    "BottomDock",
    "FilesDock",
    "PlotPane",
    "PlotWidget",
    "SelectionDock",
    "StudyDock",
    "open_window",
]
