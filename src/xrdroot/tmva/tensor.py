"""Compatibility alias to standalone ``pytmva.tensor``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.tensor import (
    AsRTensor as AsRTensor,
)
from pytmva.tensor import (
    AsTensor as AsTensor,
)
from pytmva.tensor import (
    MemoryLayout as MemoryLayout,
)
from pytmva.tensor import (
    RTensor as RTensor,
)
from pytmva.tensor import (
    tensor_type as tensor_type,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["AsRTensor", "AsTensor", "MemoryLayout", "RTensor", "tensor_type"]

_sys.modules[__name__] = _importlib.import_module("pytmva.tensor")
