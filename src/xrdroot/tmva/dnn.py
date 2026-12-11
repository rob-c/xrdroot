"""Compatibility alias to standalone ``pytmva.dnn``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.dnn import (
    LOSS_GRADIENTS as LOSS_GRADIENTS,
)
from pytmva.dnn import (
    LOSSES as LOSSES,
)
from pytmva.dnn import (
    Matrix as Matrix,
)
from pytmva.dnn import (
    matrix_type as matrix_type,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["LOSSES", "LOSS_GRADIENTS", "Matrix", "matrix_type"]

_sys.modules[__name__] = _importlib.import_module("pytmva.dnn")
