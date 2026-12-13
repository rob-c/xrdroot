"""Compatibility shim backed by standalone ``pyroofit.hs3.stepwidths``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.stepwidths import (
    export_step_widths,
    import_step_widths,
)

__all__ = [
    "export_step_widths",
    "import_step_widths",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.stepwidths")
