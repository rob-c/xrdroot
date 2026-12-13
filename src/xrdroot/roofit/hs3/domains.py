"""Compatibility shim backed by standalone ``pyroofit.hs3.domains``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.domains import (
    Domains,
    axis_of,
    product_domain,
)

__all__ = [
    "Domains",
    "axis_of",
    "product_domain",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.domains")
