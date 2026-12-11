"""Compatibility alias to standalone ``pytmva.splitting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.splitting import (
    SplitSpec as SplitSpec,
)
from pytmva.splitting import (
    mix_events as mix_events,
)
from pytmva.splitting import (
    split_spec as split_spec,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["SplitSpec", "mix_events", "split_spec"]

_sys.modules[__name__] = _importlib.import_module("pytmva.splitting")
