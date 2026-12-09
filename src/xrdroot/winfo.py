"""Harvested ROOT 6.40 streamer schema registry backed by standalone ``pyrootfile.winfo``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrootfile.winfo import (
    ARRAY_LAYOUTS,
    INFOS,
    RULES,
    SUBVERSIONS,
    UNSTREAMED,
    WRITER,
    WRITER_VERSION,
    Element,
)

__all__ = [
    "ARRAY_LAYOUTS",
    "INFOS",
    "RULES",
    "SUBVERSIONS",
    "UNSTREAMED",
    "WRITER",
    "WRITER_VERSION",
    "Element",
]

_sys.modules[__name__] = _importlib.import_module("pyrootfile.winfo")
