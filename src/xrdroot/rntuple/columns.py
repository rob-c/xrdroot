"""The bytes-to-values decoding, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from
xrdroot.rntuple.columns import encoding`` - finds every name the engine's own
``__all__`` does not list, exactly as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import columns
from pyntuple.columns import ENCODINGS as ENCODINGS
from pyntuple.columns import decode as decode
from pyntuple.columns import encode as encode

sys.modules[__name__] = columns
