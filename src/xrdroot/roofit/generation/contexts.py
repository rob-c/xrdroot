"""Compatibility shim backed by standalone ``pyroofit.generation.contexts``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.contexts import (
    Context,
    DirectContext,
    MixedContext,
    NumericContext,
    context_for,
)

__all__ = [
    "Context",
    "DirectContext",
    "MixedContext",
    "NumericContext",
    "context_for",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.contexts")
