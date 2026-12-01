"""The envelope framing, in :mod:`pyntuple`; this module *is* that one.

Aliased rather than re-exported, so a deep import - ``from
xrdroot.rntuple.envelope import FOOTER`` - finds every name the engine's own
``__all__`` does not list, exactly as it did before the reader moved.
"""

from __future__ import annotations

import sys

from pyntuple import envelope

sys.modules[__name__] = envelope
