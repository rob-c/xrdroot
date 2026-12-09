"""Compatibility shim backed by standalone ``pyroofit.roostats.workspaceio``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.workspaceio import make_model_config

__all__ = [
    "make_model_config",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.workspaceio")
