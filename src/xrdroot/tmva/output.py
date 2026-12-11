"""Compatibility alias to standalone ``pytmva.output``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.output import (
    LeafList as LeafList,
)
from pytmva.output import (
    Output as Output,
)
from pytmva.output import (
    event_tree as event_tree,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["LeafList", "Output", "event_tree"]

_sys.modules[__name__] = _importlib.import_module("pytmva.output")
