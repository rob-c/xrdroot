"""The framing RNTuple wraps its metadata in: envelopes, frames and locators.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import envelope as _engine
from pyrootfile.rntuple.envelope import (
    ANCHOR_FIELDS as ANCHOR_FIELDS,
)
from pyrootfile.rntuple.envelope import (
    ANCHOR_VERSION as ANCHOR_VERSION,
)
from pyrootfile.rntuple.envelope import (
    CHUNK_OFFSET as CHUNK_OFFSET,
)
from pyrootfile.rntuple.envelope import (
    ENVELOPE_OVERHEAD as ENVELOPE_OVERHEAD,
)
from pyrootfile.rntuple.envelope import (
    FEATURES as FEATURES,
)
from pyrootfile.rntuple.envelope import (
    FOOTER as FOOTER,
)
from pyrootfile.rntuple.envelope import (
    HEADER as HEADER,
)
from pyrootfile.rntuple.envelope import (
    KINDS as KINDS,
)
from pyrootfile.rntuple.envelope import (
    PAGE_LIST as PAGE_LIST,
)
from pyrootfile.rntuple.envelope import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrootfile.rntuple.envelope import (
    Anchor as Anchor,
)
from pyrootfile.rntuple.envelope import (
    Builder as Builder,
)
from pyrootfile.rntuple.envelope import (
    Cursor as Cursor,
)
from pyrootfile.rntuple.envelope import (
    Link as Link,
)
from pyrootfile.rntuple.envelope import (
    _chunks as _chunks,
)
from pyrootfile.rntuple.envelope import (
    _refuse_features as _refuse_features,
)
from pyrootfile.rntuple.envelope import (
    checksum as checksum,
)
from pyrootfile.rntuple.envelope import (
    decompress as decompress,
)
from pyrootfile.rntuple.envelope import (
    envelope as envelope,
)
from pyrootfile.rntuple.envelope import (
    open_envelope as open_envelope,
)
from pyrootfile.rntuple.envelope import (
    read_blob as read_blob,
)
from pyrootfile.rntuple.envelope import (
    read_block as read_block,
)
from pyrootfile.rntuple.envelope import (
    verifying as verifying,
)

__all__ = [
    "ANCHOR_FIELDS",
    "ANCHOR_VERSION",
    "Anchor",
    "Builder",
    "CHUNK_OFFSET",
    "Cursor",
    "ENVELOPE_OVERHEAD",
    "FEATURES",
    "FOOTER",
    "HEADER",
    "KINDS",
    "Link",
    "PAGE_LIST",
    "TYPE_CHECKING",
    "checksum",
    "decompress",
    "envelope",
    "open_envelope",
    "read_blob",
    "read_block",
    "verifying",
]

import sys as _sys

_sys.modules[__name__] = _engine
