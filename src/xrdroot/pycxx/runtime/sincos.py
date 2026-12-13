"""The sine joined with a cosine, as a translation calls it: :mod:`pycxx.runtime.sincos`."""

from __future__ import annotations

from pycxx.runtime.sincos import paired_sin as paired_sin

from pycxx import runtime as _engine

__all__ = ["paired_sin"]

import sys as _sys

_sys.modules[__name__] = _engine.sincos
