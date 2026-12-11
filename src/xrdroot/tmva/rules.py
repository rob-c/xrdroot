"""Compatibility alias to standalone ``pytmva.rules``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.rules import (
    Rule as Rule,
)
from pytmva.rules import (
    grow_rules as grow_rules,
)
from pytmva.rules import (
    rule_matrix as rule_matrix,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Rule", "grow_rules", "rule_matrix"]

_sys.modules[__name__] = _importlib.import_module("pytmva.rules")
