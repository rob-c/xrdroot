"""Compatibility shim backed by standalone ``pyroofit.cmdargs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.cmdargs import (
    DEFAULTS,
    FLAGS,
    Commands,
    RooCmdArg,
    RooLinkedList,
    commands,
    make,
)

__all__ = [
    "Commands",
    "DEFAULTS",
    "FLAGS",
    "RooCmdArg",
    "RooLinkedList",
    "commands",
    "make",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.cmdargs")
