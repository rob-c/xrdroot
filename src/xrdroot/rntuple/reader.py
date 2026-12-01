"""The RNTuple reader, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from
xrdroot.rntuple.reader import RNTuple`` - finds the class by identity, exactly
as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import reader

sys.modules[__name__] = reader
