"""Compatibility alias to standalone ``pytmva.nettrain``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.nettrain import (
    Descent as Descent,
)
from pytmva.nettrain import (
    initial_network as initial_network,
)
from pytmva.nettrain import (
    loss_and_gradient as loss_and_gradient,
)
from pytmva.nettrain import (
    train_bfgs as train_bfgs,
)
from pytmva.nettrain import (
    train_descent as train_descent,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Descent", "initial_network", "loss_and_gradient", "train_bfgs", "train_descent"]

_sys.modules[__name__] = _importlib.import_module("pytmva.nettrain")
