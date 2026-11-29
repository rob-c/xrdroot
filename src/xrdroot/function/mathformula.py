"""``xrdroot.function.mathformula``: ROOT's spelling of :mod:`xrdroot.function.mathsformula`.

The names are the same objects: this module imports :mod:`mathsformula` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import mathsformula as _module
from .mathsformula import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
