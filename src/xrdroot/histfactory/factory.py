"""Compatibility shim backed by standalone ``pyroofit.histfactory.factory``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.factory import HistoToWorkspaceFactoryFast

__all__ = [
    "HistoToWorkspaceFactoryFast",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.factory")
