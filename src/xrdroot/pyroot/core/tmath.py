"""``xrdroot.pyroot.core.tmath``: ROOT's ``TMath``, kept under the name ROOT gives it.

The names are the same objects: this module imports :mod:`tmaths` and re-exports its
``__all__``, so code written against the old path keeps working unchanged.
"""

from __future__ import annotations

from . import tmaths as _module
from .tmaths import *  # noqa: F403 - the same names, under ROOT's spelling

__all__ = list(getattr(_module, "__all__", ()))
