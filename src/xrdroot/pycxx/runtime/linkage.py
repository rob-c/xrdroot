"""Compatibility alias to standalone ``pycxx.runtime.linkage``."""

from __future__ import annotations

import sys as _sys

import pycxx.runtime.linkage as _engine
from pycxx.runtime.linkage import (
    completed as completed,
)
from pycxx.runtime.linkage import (
    one_class_each as one_class_each,
)
from pycxx.runtime.linkage import (
    same_class as same_class,
)

__all__ = ["completed", "one_class_each", "same_class"]

_sys.modules[__name__] = _engine
