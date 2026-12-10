"""Compatibility shim backed by standalone ``pydatabrowse.bench.formatting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.formatting")
