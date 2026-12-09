"""Compatibility shim backed by standalone ``pyroofit.fitting.hfnative``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.hfnative import _attribute, checking, instance

__all__ = ["_attribute", "checking", "instance"]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.hfnative")
