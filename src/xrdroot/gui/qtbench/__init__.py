"""``xrdroot.gui.qtbench``: the workbench's window in Qt, backed by ``pydatabrowse.qt``."""

from __future__ import annotations

from .. import bench as _bench  # noqa: F401 - installs pydatabrowse backend and Qt hooks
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
