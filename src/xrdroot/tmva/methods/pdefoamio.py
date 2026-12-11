"""Compatibility alias to standalone ``pytmva.methods.pdefoamio``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.pdefoamio import (
    pdefoam_columns as pdefoam_columns,
)
from pytmva.methods.pdefoamio import (
    read_foams as read_foams,
)
from pytmva.methods.pdefoamio import (
    write_foams as write_foams,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["pdefoam_columns", "read_foams", "write_foams"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.pdefoamio")
