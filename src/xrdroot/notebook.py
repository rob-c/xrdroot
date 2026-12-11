"""Compatibility alias to standalone ``pymultiplot.tables``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.tables import (
    STYLE as STYLE,
)
from pymultiplot.tables import (
    _preformatted as _preformatted,
)
from pymultiplot.tables import (
    chain_table as chain_table,
)
from pymultiplot.tables import (
    directory_table as directory_table,
)
from pymultiplot.tables import (
    table as table,
)
from pymultiplot.tables import (
    tree_table as tree_table,
)

__all__ = ["chain_table", "directory_table", "table", "tree_table"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.tables")
