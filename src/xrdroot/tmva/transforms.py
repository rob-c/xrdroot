"""Compatibility alias to standalone ``pytmva.transforms``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.transforms import (
    PCA as PCA,
)
from pytmva.transforms import (
    Decorrelate as Decorrelate,
)
from pytmva.transforms import (
    Identity as Identity,
)
from pytmva.transforms import (
    Normalize as Normalize,
)
from pytmva.transforms import (
    Transform as Transform,
)
from pytmva.transforms import (
    make_transform as make_transform,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Decorrelate", "Identity", "Normalize", "PCA", "Transform", "make_transform"]

_sys.modules[__name__] = _importlib.import_module("pytmva.transforms")
