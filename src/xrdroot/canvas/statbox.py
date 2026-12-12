"""Compatibility alias to standalone ``pycanvas.statbox``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.statbox import NO_STATS as NO_STATS
from pycanvas.statbox import (
    default_stats as default_stats,
)
from pycanvas.statbox import fit_lines as fit_lines
from pycanvas.statbox import fit_rows as fit_rows
from pycanvas.statbox import line_count as line_count
from pycanvas.statbox import shows_stats as shows_stats
from pycanvas.statbox import stats_lines as stats_lines
from pycanvas.statbox import (
    stats_rows as stats_rows,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["default_stats", "stats_rows"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.statbox")
