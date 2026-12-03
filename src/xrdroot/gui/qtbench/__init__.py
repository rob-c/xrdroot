"""``xrdroot.gui.qtbench``: the workbench's window, in Qt.

The toolkit-free half of the workbench - what is open, what is plotted, which cuts are kept, what
a study found - is :mod:`xrdroot.gui.bench`, and it returns plain data. This half is the window
that shows it and turns the mouse into workbench calls, and nothing else: the shell's six panels -
a header, the Branches column, the pad with its axis wells, the gallery, the inspector and the
drawer - and the ``QMainWindow`` that holds them, with a footer and no docks.

See ``docs/architecture/the-workbench-looks-like-root-and-moves-like-a-modern-tool.md``. Qt is
imported where a widget is made rather than here, so importing this package costs nothing and
needs no display; :func:`xrdroot.gui.window.qt_modules` is the one place it is reached from,
and its refusal names the extra to install when PySide6 is missing.
"""

from __future__ import annotations

from .branches import Branches
from .drawer import Drawer
from .explorer import Comparison, Explorer
from .gallery import Gallery
from .header import Header
from .inspector import Inspector
from .padpane import PadPane
from .plot import PlotWidget
from .regionline import RegionLine
from .welcome import Welcome
from .window import BenchWindow, open_window

__all__ = [
    "BenchWindow",
    "Branches",
    "Comparison",
    "Drawer",
    "Explorer",
    "Gallery",
    "Header",
    "Inspector",
    "PadPane",
    "PlotWidget",
    "RegionLine",
    "Welcome",
    "open_window",
]
