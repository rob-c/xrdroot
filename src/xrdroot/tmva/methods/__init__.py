"""Compatibility re-exports from standalone ``pytmva.methods``."""

from __future__ import annotations

from pytmva.methods import (
    REGISTRY as REGISTRY,
)
from pytmva.methods import (
    Method as Method,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Method", "REGISTRY"]
