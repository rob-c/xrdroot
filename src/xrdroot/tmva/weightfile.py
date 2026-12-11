"""Compatibility alias to standalone ``pytmva.weightfile``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.weightfile import (
    method_class as method_class,
)
from pytmva.weightfile import (
    options_text as options_text,
)
from pytmva.weightfile import (
    read_method as read_method,
)
from pytmva.weightfile import (
    read_method_node as read_method_node,
)
from pytmva.weightfile import (
    read_variables as read_variables,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["method_class", "options_text", "read_method", "read_method_node", "read_variables"]

_sys.modules[__name__] = _importlib.import_module("pytmva.weightfile")
