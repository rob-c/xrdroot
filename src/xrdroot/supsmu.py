"""Friedman's super smoother - R's ``supsmu`` and ``smooth``, as ``TGraphSmooth::BDRsupsmu`` is.

The implementation lives in the standalone :mod:`pyinterp` project; this module re-exports its
public names and aliases itself to :mod:`pyinterp.supsmu`.
"""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyinterp.supsmu import (
    SPANS as SPANS,
)
from pyinterp.supsmu import (
    smooth as smooth,
)
from pyinterp.supsmu import (
    supsmu as supsmu,
)

__all__ = ["SPANS", "smooth", "supsmu"]

_sys.modules[__name__] = _importlib.import_module("pyinterp.supsmu")
