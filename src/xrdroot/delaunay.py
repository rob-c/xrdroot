"""``ROOT::Math::Delaunay2D``: the triangles through scattered points, and a surface over them.

The implementation lives in the standalone :mod:`pymaths.interp` project; this module installs
xrdroot's refusal type, re-exports :class:`Delaunay`, and aliases itself to
:mod:`pymaths.interp.delaunay`.
"""

from __future__ import annotations

import sys as _sys

from pymaths.interp import delaunay as _engine
from pymaths.interp.delaunay import (
    Delaunay as Delaunay,
)

from .errors import UnsupportedFeatureError

_engine.use_error_type(UnsupportedFeatureError)

__all__ = ["Delaunay"]

_sys.modules[__name__] = _engine
