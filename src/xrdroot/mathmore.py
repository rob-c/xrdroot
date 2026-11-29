"""``xrdroot.mathsmore``: ROOT's spelling of :mod:`xrdroot.mathsmore`, kept for its callers.

The seven functions are the same objects as ``xrdroot.mathsmore``'s, and ``xrdroot.maths``
carries both spellings - ``MathsMore`` and ``MathMore``.
"""

from __future__ import annotations

from . import mathsmore as _mathsmore
from .mathsmore import *  # noqa: F403 - the same names, for ROOT's spelling

__all__ = list(_mathsmore.__all__)
