"""Compatibility alias to standalone ``pyfit.fit.result``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.result import (
    FitResult as FitResult,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ['FitResult']

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.result")
