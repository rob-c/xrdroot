"""Binomial efficiencies and intervals backed by standalone ``pyhist.efficiency``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.efficiency import (
    BIN_PRIOR,
    EFFICIENCIES,
    METHODS,
    POSTERIOR_MODE,
    SHORTEST_INTERVAL,
    USE_WEIGHTS,
    Efficiency,
    beta_quantile,
    regularized_beta,
)
from pyhist.errors import use_error_types as _use_error_types

from . import display as _display  # noqa: F401 - installs display hooks
from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "BIN_PRIOR",
    "EFFICIENCIES",
    "METHODS",
    "POSTERIOR_MODE",
    "SHORTEST_INTERVAL",
    "USE_WEIGHTS",
    "Efficiency",
    "beta_quantile",
    "regularized_beta",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.efficiency")
