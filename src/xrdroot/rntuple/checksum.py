"""The page checksums, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import finds every name, exactly
as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import checksum as _checksum
from pyntuple.checksum import checksum as checksum
from pyntuple.checksum import xxh3_64 as xxh3_64

sys.modules[__name__] = _checksum
