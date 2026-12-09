"""Compatibility shim backed by standalone ``pyroofit.roostats.likelihoodinterval``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.likelihoodinterval import (
    LikelihoodInterval,
    floating,
)

__all__ = [
    "LikelihoodInterval",
    "floating",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.likelihoodinterval")
