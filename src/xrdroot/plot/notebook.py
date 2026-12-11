"""Compatibility alias to standalone ``pymultiplot.notebook``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.notebook import (
    STYLE as STYLE,
)
from pymultiplot.notebook import (
    chain_table as chain_table,
)
from pymultiplot.notebook import (
    directory_table as directory_table,
)
from pymultiplot.notebook import (
    figure as figure,
)
from pymultiplot.notebook import (
    table as table,
)
from pymultiplot.notebook import (
    tree_table as tree_table,
)
from pymultiplot.tables import _preformatted as _preformatted

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["chain_table", "directory_table", "figure", "table", "tree_table"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.notebook")
