"""Compatibility alias to standalone ``pyfit.fit.cost``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.fit.cost import (
    TINY as TINY,
)
from pyfit.fit.cost import (
    Predictor as Predictor,
)
from pyfit.fit.cost import (
    chi2 as chi2,
)
from pyfit.fit.cost import (
    effective_chi2 as effective_chi2,
)
from pyfit.fit.cost import (
    eval_log as eval_log,
)
from pyfit.fit.cost import (
    poisson as poisson,
)
from pyfit.fit.cost import (
    threads as threads,
)

from .. import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = [
    "Predictor",
    "TINY",
    "chi2",
    "effective_chi2",
    "eval_log",
    "poisson",
    "threads",
]

_sys.modules[__name__] = _importlib.import_module("pyfit.fit.cost")
