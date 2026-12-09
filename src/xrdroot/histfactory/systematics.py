"""Compatibility shim backed by standalone ``pyroofit.histfactory.systematics``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.systematics import (
    Constraint,
    HistFactoryError,
    HistoFactor,
    HistoSys,
    NormFactor,
    OverallSys,
    _copied,
)

__all__ = [
    "Constraint",
    "HistFactoryError",
    "HistoFactor",
    "HistoSys",
    "NormFactor",
    "OverallSys",
    "_copied",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.systematics")
