"""``xrdroot.graphmath``: ROOT's spelling of :mod:`xrdroot.graphmaths`.

The names are the same objects: this module imports :mod:`graphmaths` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import graphmaths as _module
from .graphmaths import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
