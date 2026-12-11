"""Compatibility alias to standalone ``pytmva.hists``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.hists import (
    auto_axis as auto_axis,
)
from pytmva.hists import (
    bins as bins,
)
from pytmva.hists import (
    book as book,
)
from pytmva.hists import (
    book_edges as book_edges,
)
from pytmva.hists import (
    centers as centers,
)
from pytmva.hists import (
    filled as filled,
)
from pytmva.hists import (
    find_bin as find_bin,
)
from pytmva.hists import (
    renamed as renamed,
)
from pytmva.hists import (
    set_bins as set_bins,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "auto_axis",
    "bins",
    "book",
    "book_edges",
    "centers",
    "filled",
    "find_bin",
    "renamed",
    "set_bins",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.hists")
