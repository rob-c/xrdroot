"""Compatibility alias to standalone ``pytmva.methods.linear``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.linear import (
    MethodFisher as MethodFisher,
)
from pytmva.methods.linear import (
    MethodLD as MethodLD,
)
from pytmva.methods.linear import (
    coefficient_table as coefficient_table,
)
from pytmva.methods.linear import (
    formatted_values as formatted_values,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodFisher", "MethodLD", "coefficient_table", "formatted_values"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.linear")
