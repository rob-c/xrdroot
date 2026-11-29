"""``xrdroot.pyroot.mathfit``: ROOT's spelling of :mod:`xrdroot.pyroot.mathsfit`.

The names are the same objects: this module imports :mod:`mathsfit` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import mathsfit as _module
from .mathsfit import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
