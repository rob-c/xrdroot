"""Compatibility shim backed by standalone ``pydatabrowse.bench.jobs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.jobs import (
    NOTHING,
    PENDING,
    STEP,
    Comparing,
    Counting,
    Exploring,
    Frozen,
    Job,
    Making,
    Paging,
    Showing,
)

__all__ = [
    "Comparing",
    "Counting",
    "Exploring",
    "Frozen",
    "Job",
    "Making",
    "NOTHING",
    "PENDING",
    "Paging",
    "STEP",
    "Showing",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.jobs")
