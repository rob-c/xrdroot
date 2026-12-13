"""Compatibility shim backed by standalone ``pyroofit.hs3.datasets``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.datasets import (
    binned_data,
    combine,
    export_combined,
    export_data,
    load,
    plain,
    read_axes,
)

__all__ = [
    "binned_data",
    "combine",
    "export_combined",
    "export_data",
    "load",
    "plain",
    "read_axes",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.datasets")
