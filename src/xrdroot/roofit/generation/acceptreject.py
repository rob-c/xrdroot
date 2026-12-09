"""Compatibility shim backed by standalone ``pyroofit.generation.acceptreject``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.acceptreject import AcceptRejectContext

__all__ = [
    "AcceptRejectContext",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.acceptreject")
