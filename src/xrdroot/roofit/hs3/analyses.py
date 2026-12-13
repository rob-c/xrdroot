"""Compatibility shim backed by standalone ``pyroofit.hs3.analyses``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.analyses import (
    combine_densities,
    export_model,
    import_analysis,
)

__all__ = [
    "combine_densities",
    "export_model",
    "import_analysis",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.analyses")
