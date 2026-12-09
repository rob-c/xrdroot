"""Profile histograms backed by standalone ``pyhist.profile``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.errors import use_error_types as _use_error_types
from pyhist.profile import ERROR_MODES, PROFILES, Profile

from . import hist as _hist  # noqa: F401 - installs display/fit/random hooks
from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["ERROR_MODES", "PROFILES", "Profile"]

_sys.modules[__name__] = _importlib.import_module("pyhist.profile")
