"""Compatibility shim backed by standalone ``pyroofit.fitting.hfinterpolation``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.hfinterpolation")
