"""Names two namespaces of one program both declare, kept apart.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.
"""

from __future__ import annotations

import sys as _sys

from pycxx.apart import apart as apart
from pycxx.apart import as_written as as_written
from pycxx.apart import quoted_as_written as quoted_as_written

from pycxx import apart as _engine

__all__ = ["apart", "as_written", "quoted_as_written"]

_sys.modules[__name__] = _engine
