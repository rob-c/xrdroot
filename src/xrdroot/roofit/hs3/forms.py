"""Compatibility shim backed by standalone ``pyroofit.hs3.forms``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.forms import (
    EXPRESSIONS,
    FORMS,
    expression_of,
)

__all__ = [
    "EXPRESSIONS",
    "FORMS",
    "expression_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.forms")
