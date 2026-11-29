"""``xrdroot.math``: the American spelling of :mod:`xrdroot.maths`, kept for callers that write it.

The names are the same objects, not copies - the shim imports the module and re-exports its
``__all__`` - so a value taken from one is a value taken from the other.
"""

from __future__ import annotations

from . import maths as _maths
from .maths import *  # noqa: F403 - the same names, for the other spelling

__all__ = list(_maths.__all__)
