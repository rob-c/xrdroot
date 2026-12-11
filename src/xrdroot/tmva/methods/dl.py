"""Compatibility alias to standalone ``pytmva.methods.dl``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.dl import (
    MethodDL as MethodDL,
)
from pytmva.methods.dl import (
    MethodDNN as MethodDNN,
)
from pytmva.methods.dl import (
    parse_layout as parse_layout,
)
from pytmva.methods.dl import (
    strategy_phases as strategy_phases,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodDL", "MethodDNN", "parse_layout", "strategy_phases"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.dl")
