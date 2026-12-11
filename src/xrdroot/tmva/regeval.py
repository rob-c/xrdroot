"""Compatibility alias to standalone ``pytmva.regeval``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.regeval import (
    RegressionStats as RegressionStats,
)
from pytmva.regeval import (
    deviation_histograms as deviation_histograms,
)
from pytmva.regeval import (
    mutual_information as mutual_information,
)
from pytmva.regeval import (
    test_regression as test_regression,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["RegressionStats", "deviation_histograms", "mutual_information", "test_regression"]

_sys.modules[__name__] = _importlib.import_module("pytmva.regeval")
