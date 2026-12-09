"""Compatibility shim backed by standalone ``pyroofit.plot.pdfplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.pdfplot import (
    NUM_EVENT,
    RAW,
    RELATIVE_EXPECTED,
    pdf_plot,
)

__all__ = [
    "NUM_EVENT",
    "RAW",
    "RELATIVE_EXPECTED",
    "pdf_plot",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.pdfplot")
