"""The schema model, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from
xrdroot.rntuple.schema import DEFERRED`` - finds every name the engine's own
``__all__`` does not list, exactly as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import schema
from pyntuple.schema import STREAMER as STREAMER

sys.modules[__name__] = schema
