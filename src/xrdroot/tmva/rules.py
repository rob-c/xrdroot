"""Compatibility alias to standalone ``pytmva.rules``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.rules import (
    Forest as Forest,
)
from pytmva.rules import (
    Rule as Rule,
)
from pytmva.rules import (
    distance as distance,
)
from pytmva.rules import (
    distinct as distinct,
)
from pytmva.rules import (
    make_forest as make_forest,
)
from pytmva.rules import (
    rule_matrix as rule_matrix,
)
from pytmva.rules import (
    tree_rules as tree_rules,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Forest", "Rule", "distance", "distinct", "make_forest", "rule_matrix", "tree_rules"]

_sys.modules[__name__] = _importlib.import_module("pytmva.rules")
