"""A sine and cosine of one angle taken together, as a C++ compiler takes them.

The implementation is the pycxx.std project, which knows nothing of ROOT.
"""

from __future__ import annotations

from pycxx.std import sincos as _engine
from pycxx.std.sincos import paired_sine as paired_sine
from pycxx.std.sincos import sincos as sincos

__all__ = ["paired_sine", "sincos"]

import sys as _sys

_sys.modules[__name__] = _engine
