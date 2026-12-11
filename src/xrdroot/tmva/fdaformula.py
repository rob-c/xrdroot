"""Compatibility alias to standalone ``pytmva.fdaformula``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.fdaformula import (
    FormulaError as FormulaError,
)
from pytmva.fdaformula import (
    compile_fda as compile_fda,
)
from pytmva.fdaformula import (
    tformula_text as tformula_text,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["FormulaError", "compile_fda", "tformula_text"]

_sys.modules[__name__] = _importlib.import_module("pytmva.fdaformula")
