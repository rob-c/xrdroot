"""The page checksums, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import finds every name, exactly
as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import checksum

sys.modules[__name__] = checksum
