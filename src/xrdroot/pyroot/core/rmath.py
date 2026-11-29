"""``xrdroot.pyroot.core.rmath``: ROOT's spelling of :mod:`xrdroot.pyroot.core.maths`.

The names are the same objects: this module imports :mod:`maths` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import maths as _module
from .maths import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
