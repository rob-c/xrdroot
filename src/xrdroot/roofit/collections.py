"""Compatibility shim backed by standalone ``pyroofit.collections``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.collections import (
    RooAbsCollection,
    RooArgList,
    RooArgSet,
    as_list,
    names_of,
)

__all__ = [
    "RooAbsCollection",
    "RooArgList",
    "RooArgSet",
    "as_list",
    "names_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.collections")
