"""Compatibility alias to standalone ``pytmva.cvresults``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.cvresults import (
    CrossValidationFoldResult as CrossValidationFoldResult,
)
from pytmva.cvresults import (
    CrossValidationResult as CrossValidationResult,
)
from pytmva.cvresults import (
    MethodInfo as MethodInfo,
)
from pytmva.cvresults import (
    split_folds as split_folds,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["CrossValidationFoldResult", "CrossValidationResult", "MethodInfo", "split_folds"]

_sys.modules[__name__] = _importlib.import_module("pytmva.cvresults")
