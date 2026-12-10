"""``a * b + c`` as the translation calls it: fused where the machine's compiler fuses it.

The implementation is the pycxx project's runtime, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.runtime.contraction import fmuladd as fmuladd
from pycxx.runtime.contraction import fmuladd_any as fmuladd_any
from pycxx.runtime.contraction import fmuladdf as fmuladdf

from pycxx import runtime as _engine

__all__ = ["fmuladd", "fmuladd_any", "fmuladdf"]

import sys as _sys

_sys.modules[__name__] = _engine.contraction
