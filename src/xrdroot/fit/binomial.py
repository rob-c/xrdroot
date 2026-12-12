"""Compatibility alias to standalone ``pyfit.fit.binomial``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.binomial import (
    fit_efficiency as fit_efficiency,
)
from pyfit.fit.binomial import (
    negative_log_likelihood as negative_log_likelihood,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ["fit_efficiency", "negative_log_likelihood"]

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.binomial")
