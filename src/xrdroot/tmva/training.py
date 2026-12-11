"""Compatibility alias to standalone ``pytmva.training``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.training import (
    Training as Training,
)
from pytmva.training import (
    evaluate_sample as evaluate_sample,
)
from pytmva.training import (
    results_histograms as results_histograms,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Training", "evaluate_sample", "results_histograms"]

_sys.modules[__name__] = _importlib.import_module("pytmva.training")
