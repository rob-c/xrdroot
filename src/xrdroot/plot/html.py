"""Compatibility alias to standalone ``pymultiplot.html``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.html import (
    html_of as html_of,
)
from pymultiplot.html import (
    write_html as write_html,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["html_of", "write_html"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.html")
