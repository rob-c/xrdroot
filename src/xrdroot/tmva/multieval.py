"""Compatibility alias to standalone ``pytmva.multieval``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.multieval import (
    confusion as confusion,
)
from pytmva.multieval import (
    eff_s_for_eff_b as eff_s_for_eff_b,
)
from pytmva.multieval import (
    performance_graphs as performance_graphs,
)
from pytmva.multieval import (
    response_histograms as response_histograms,
)
from pytmva.multieval import (
    roc_summary as roc_summary,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "confusion",
    "eff_s_for_eff_b",
    "performance_graphs",
    "response_histograms",
    "roc_summary",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.multieval")
