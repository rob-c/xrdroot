"""Compatibility shim backed by standalone ``pyroofit.roostats.asimovcount``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asimovcount import counting_asimov_data

__all__ = [
    "counting_asimov_data",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asimovcount")
