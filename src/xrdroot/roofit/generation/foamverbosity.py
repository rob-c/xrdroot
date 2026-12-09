"""Compatibility shim backed by standalone ``pyroofit.generation.foamverbosity``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.foamverbosity import progress

__all__ = [
    "progress",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.foamverbosity")
