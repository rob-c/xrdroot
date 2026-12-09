"""Polygonal 2-D bin geometry backed by standalone ``pyhist.polybins``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.polybins import REGIONS, PolyBins, inside

__all__ = ["REGIONS", "PolyBins", "inside"]

_sys.modules[__name__] = _importlib.import_module("pyhist.polybins")
