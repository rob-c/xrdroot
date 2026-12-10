"""Compatibility shim backed by standalone ``pyfitslite.cards``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfitslite.cards import BLOCK, Record, header, number, record, text

__all__ = ["BLOCK", "Record", "header", "number", "record", "text"]

_sys.modules[__name__] = _importlib.import_module("pyfitslite.cards")
