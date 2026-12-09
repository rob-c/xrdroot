"""Compatibility shim backed by standalone ``pyroofit.pdf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdf import (
    CAN_BE_EXTENDED,
    CAN_NOT_BE_EXTENDED,
    MUST_BE_EXTENDED,
    RooAbsPdf,
    as_array,
    check_range,
    names,
    normalized,
)

__all__ = [
    "CAN_BE_EXTENDED",
    "CAN_NOT_BE_EXTENDED",
    "MUST_BE_EXTENDED",
    "RooAbsPdf",
    "as_array",
    "check_range",
    "names",
    "normalized",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdf")
