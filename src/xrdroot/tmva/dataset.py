"""Compatibility alias to standalone ``pytmva.dataset``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.dataset import (
    MAX_TREE_TYPE as MAX_TREE_TYPE,
)
from pytmva.dataset import (
    TESTING as TESTING,
)
from pytmva.dataset import (
    TRAINING as TRAINING,
)
from pytmva.dataset import (
    DataSet as DataSet,
)
from pytmva.dataset import (
    DataSetInfo as DataSetInfo,
)
from pytmva.dataset import (
    Events as Events,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["DataSet", "DataSetInfo", "Events", "MAX_TREE_TYPE", "TESTING", "TRAINING"]

_sys.modules[__name__] = _importlib.import_module("pytmva.dataset")
