"""``xrdroot.gui.qtbench``: the workbench's window, in Qt.

The toolkit-free half of the workbench - what is open, what is plotted, which cuts are kept,
what a study found - is :mod:`xrdroot.gui.bench`, and it returns plain data. This half is the
window that shows it and turns the mouse into workbench calls, and nothing else.

See ``docs/architecture/the-workbench-is-the-window-a-new-root-user-starts-in.md``. Qt is
imported where a widget is made rather than here, so importing this package costs nothing and
needs no display; :func:`xrdroot.gui.window.qt_modules` is the one place it is reached from,
and its refusal names the extra to install when PySide6 is missing.
"""

from __future__ import annotations

from .plot import PlotWidget

__all__ = ["PlotWidget"]
