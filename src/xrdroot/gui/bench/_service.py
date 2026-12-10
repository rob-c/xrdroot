"""Compatibility shim backed by standalone ``pydatabrowse.bench.service``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.service import (
    CANCELLED,
    DONE,
    LANES,
    PROGRESS,
    READY,
    REFUSED,
    VERBS,
    Cancel,
    Done,
    Event,
    Loop,
    Progress,
    Request,
    Verb,
    lane_of,
)

__all__ = [
    "CANCELLED",
    "Cancel",
    "DONE",
    "Done",
    "Event",
    "LANES",
    "Loop",
    "PROGRESS",
    "Progress",
    "READY",
    "REFUSED",
    "Request",
    "VERBS",
    "Verb",
    "lane_of",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.service")
