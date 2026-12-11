"""Compatibility alias to standalone ``pytmva.methods.pymva``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.pymva import (
    CustomObjects as CustomObjects,
)
from pytmva.methods.pymva import (
    MethodPyAdaBoost as MethodPyAdaBoost,
)
from pytmva.methods.pymva import (
    MethodPyGTB as MethodPyGTB,
)
from pytmva.methods.pymva import (
    MethodPyKeras as MethodPyKeras,
)
from pytmva.methods.pymva import (
    MethodPyRandomForest as MethodPyRandomForest,
)
from pytmva.methods.pymva import (
    MethodPyTorch as MethodPyTorch,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "CustomObjects",
    "MethodPyAdaBoost",
    "MethodPyGTB",
    "MethodPyKeras",
    "MethodPyRandomForest",
    "MethodPyTorch",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.pymva")
