"""Compatibility alias to standalone ``pytmva.evaluation``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.evaluation import (
    ClassifierTest as ClassifierTest,
)
from pytmva.evaluation import (
    compute_stat as compute_stat,
)
from pytmva.evaluation import (
    norm_hist as norm_hist,
)
from pytmva.evaluation import (
    roc_curve as roc_curve,
)
from pytmva.evaluation import (
    roc_integral as roc_integral,
)
from pytmva.evaluation import (
    separation as separation,
)
from pytmva.evaluation import (
    separation_of_hists as separation_of_hists,
)
from pytmva.evaluation import (
    test_classification as test_classification,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = [
    "ClassifierTest",
    "compute_stat",
    "norm_hist",
    "roc_curve",
    "roc_integral",
    "separation",
    "separation_of_hists",
    "test_classification",
]

_sys.modules[__name__] = _importlib.import_module("pytmva.evaluation")
