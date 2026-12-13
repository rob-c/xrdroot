"""Compatibility shim backed by standalone ``pyroofit.histfactory.configparser``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.configparser import ConfigParser

__all__ = [
    "ConfigParser",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.configparser")
