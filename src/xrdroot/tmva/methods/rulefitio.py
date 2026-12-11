"""Compatibility alias to standalone ``pytmva.methods.rulefitio``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.rulefitio import (
    add_weights as add_weights,
)
from pytmva.methods.rulefitio import (
    print_model as print_model,
)
from pytmva.methods.rulefitio import (
    print_summary as print_summary,
)
from pytmva.methods.rulefitio import (
    read_weights as read_weights,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["add_weights", "print_model", "print_summary", "read_weights"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.rulefitio")
