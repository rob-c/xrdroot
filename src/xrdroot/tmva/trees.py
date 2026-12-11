"""Compatibility alias to standalone ``pytmva.trees``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.trees import (
    Packed as Packed,
)
from pytmva.trees import (
    Tree as Tree,
)
from pytmva.trees import (
    forest_responses as forest_responses,
)
from pytmva.trees import (
    from_sklearn as from_sklearn,
)
from pytmva.trees import (
    read_tree as read_tree,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Packed", "Tree", "forest_responses", "from_sklearn", "read_tree"]

_sys.modules[__name__] = _importlib.import_module("pytmva.trees")
