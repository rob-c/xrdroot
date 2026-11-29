"""``xrdroot.mathcore``: ROOT's spelling of :mod:`xrdroot.mathscore`, kept for its callers.

The names are the same objects, not a copy: the shim re-exports the module's ``__all__``, which
a test pins. ``xrdroot.maths`` carries both spellings too - ``MathsCore`` and ``MathCore``.
"""

from __future__ import annotations

from . import mathscore as _mathscore
from .mathscore import *  # noqa: F403 - the same names, for ROOT's spelling

__all__ = list(_mathscore.__all__)
