"""``ROOT::Math::Delaunay2D``: the triangles through scattered points, and a surface over them.

The implementation lives in the standalone :mod:`pyinterp` project; this module installs
xrdroot's refusal type, re-exports :class:`Delaunay`, and aliases itself to
:mod:`pyinterp.delaunay`.
"""

from __future__ import annotations

import sys as _sys

from pyinterp import delaunay as _engine
from pyinterp.delaunay import (
    Delaunay as Delaunay,
)

from .errors import UnsupportedFeatureError

_engine.use_error_type(UnsupportedFeatureError)

__all__ = ["Delaunay"]

_sys.modules[__name__] = _engine
