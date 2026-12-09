"""Compatibility shim backed by standalone ``pyroofit.io.wworkspace``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.wworkspace import (
    Payload,
    workspace,
    write_workspace,
)

__all__ = [
    "Payload",
    "workspace",
    "write_workspace",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.wworkspace")
