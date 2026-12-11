"""Compatibility alias to standalone ``pytmva.renorm``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.renorm import (
    renormalise as renormalise,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["renormalise"]

_sys.modules[__name__] = _importlib.import_module("pytmva.renorm")
