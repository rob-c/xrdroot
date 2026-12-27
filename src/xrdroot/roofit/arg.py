"""Compatibility shim backed by standalone ``pyroofit.arg``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.arg import (
    Proxy,
    RooAbsArg,
    RooCategoryProxy,
    RooRealProxy,
    RooTemplateProxy,
    _observable_names,
    graph_changed,
)

__all__ = [
    "Proxy",
    "RooAbsArg",
    "RooCategoryProxy",
    "RooRealProxy",
    "RooTemplateProxy",
    "_observable_names",
    "graph_changed",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.arg")
