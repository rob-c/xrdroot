"""Compatibility alias to standalone ``pytmva.methods.mlp``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.mlp import (
    MethodMLP as MethodMLP,
)
from pytmva.methods.mlp import (
    layer_sizes as layer_sizes,
)
from pytmva.methods.mlp import (
    targets_of as targets_of,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodMLP", "layer_sizes", "targets_of"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.mlp")
