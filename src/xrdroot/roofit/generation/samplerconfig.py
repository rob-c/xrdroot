"""Compatibility shim backed by standalone ``pyroofit.generation.samplerconfig``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.samplerconfig import (
    NoObservables,
    configuration,
    foam_options,
    sampler,
)

__all__ = [
    "NoObservables",
    "configuration",
    "foam_options",
    "sampler",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.samplerconfig")
