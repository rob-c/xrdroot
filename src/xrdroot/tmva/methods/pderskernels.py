"""Compatibility alias to standalone ``pytmva.methods.pderskernels``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.pderskernels import (
    KERNELS as KERNELS,
)
from pytmva.methods.pderskernels import (
    kernel_values as kernel_values,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["KERNELS", "kernel_values"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.pderskernels")
