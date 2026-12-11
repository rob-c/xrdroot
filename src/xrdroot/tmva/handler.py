"""Compatibility alias to standalone ``pytmva.handler``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.handler import (
    TransformationHandler as TransformationHandler,
)
from pytmva.handler import (
    parse_definition as parse_definition,
)
from pytmva.handler import (
    stats_table as stats_table,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["TransformationHandler", "parse_definition", "stats_table"]

_sys.modules[__name__] = _importlib.import_module("pytmva.handler")
