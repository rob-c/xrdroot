"""Compatibility alias to standalone ``pycxx.movement``."""

from __future__ import annotations

import sys as _sys

import pycxx.movement as _engine
from pycxx.movement import (
    POINTED as POINTED,
)
from pycxx.movement import (
    Movement as Movement,
)
from pycxx.movement import (
    names_in as names_in,
)

__all__ = ["POINTED", "Movement", "names_in"]

_sys.modules[__name__] = _engine
