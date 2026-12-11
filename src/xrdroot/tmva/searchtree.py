"""Compatibility alias to standalone ``pytmva.searchtree``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.searchtree import (
    TreeEvents as TreeEvents,
)
from pytmva.searchtree import (
    build as build,
)
from pytmva.searchtree import (
    read_tree_xml as read_tree_xml,
)
from pytmva.searchtree import (
    tree_xml as tree_xml,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["TreeEvents", "build", "read_tree_xml", "tree_xml"]

_sys.modules[__name__] = _importlib.import_module("pytmva.searchtree")
