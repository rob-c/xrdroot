"""Histogram comparison tests backed by standalone ``pyhist.compare``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.compare import Chi2Result, chi2_test, chi2_test_full, kolmogorov_test
from pyhist.errors import use_error_types as _use_error_types

from . import hist as _hist  # noqa: F401 - installs random/error hooks
from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["Chi2Result", "chi2_test", "chi2_test_full", "kolmogorov_test"]

_sys.modules[__name__] = _importlib.import_module("pyhist.compare")
