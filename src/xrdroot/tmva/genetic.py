"""Compatibility alias to standalone ``pytmva.genetic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.genetic import (
    FactorVector as FactorVector,
)
from pytmva.genetic import (
    GeneticAlgorithm as GeneticAlgorithm,
)
from pytmva.genetic import (
    GeneticFitter as GeneticFitter,
)
from pytmva.genetic import (
    IFitterTarget as IFitterTarget,
)
from pytmva.genetic import (
    Interval as Interval,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["FactorVector", "GeneticAlgorithm", "GeneticFitter", "IFitterTarget", "Interval"]

_sys.modules[__name__] = _importlib.import_module("pytmva.genetic")
