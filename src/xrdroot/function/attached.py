"""Compatibility alias to standalone ``pyfit.function.attached``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.function.attached import (
    listed as listed,
)

from . import Function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['listed']

_sys.modules[__name__] = _importlib.import_module("pyfit.function.attached")
