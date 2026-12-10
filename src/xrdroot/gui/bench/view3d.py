"""Compatibility shim backed by standalone ``pydatabrowse.bench.view3d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.view3d import (
    AZIMUTH_PER_PIXEL,
    BOX_HEIGHT,
    DEFAULT,
    DEFAULT_PHI,
    DEFAULT_THETA,
    ELEVATION_PER_PIXEL,
    THETA_HIGH,
    THETA_LOW,
    View,
    Walls,
)

__all__ = [
    "AZIMUTH_PER_PIXEL",
    "BOX_HEIGHT",
    "DEFAULT",
    "DEFAULT_PHI",
    "DEFAULT_THETA",
    "ELEVATION_PER_PIXEL",
    "THETA_HIGH",
    "THETA_LOW",
    "View",
    "Walls",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.view3d")
