"""``xrdroot.pyroot.core.mathmore``: ROOT's spelling of :mod:`xrdroot.pyroot.core.mathsmore`.

The names are the same objects: this module imports :mod:`mathsmore` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import mathsmore as _module
from .mathsmore import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
