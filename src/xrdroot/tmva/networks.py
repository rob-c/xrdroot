"""Compatibility alias to standalone ``pytmva.networks``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.networks import (
    ACTIVATIONS as ACTIVATIONS,
)
from pytmva.networks import (
    Network as Network,
)
from pytmva.networks import (
    activate as activate,
)
from pytmva.networks import (
    dl_from_xml as dl_from_xml,
)
from pytmva.networks import (
    mlp_from_xml as mlp_from_xml,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["ACTIVATIONS", "Network", "activate", "dl_from_xml", "mlp_from_xml"]

_sys.modules[__name__] = _importlib.import_module("pytmva.networks")
