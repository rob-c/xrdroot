"""``xrdroot.pyroot.core.mathtools``: ROOT's spelling of :mod:`xrdroot.pyroot.core.mathstools`.

The names are the same objects: this module imports :mod:`mathstools` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import mathstools as _module
from .mathstools import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
