"""Compatibility alias to standalone ``pytmva.building``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.building import (
    correlation_matrix as correlation_matrix,
)
from pytmva.building import (
    create_dataset as create_dataset,
)
from pytmva.building import (
    formatted_matrix as formatted_matrix,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["correlation_matrix", "create_dataset", "formatted_matrix"]

_sys.modules[__name__] = _importlib.import_module("pytmva.building")
