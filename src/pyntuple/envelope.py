"""The framing RNTuple wraps its metadata in: envelopes, frames and locators.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import envelope as _engine
from pyrntuple.envelope import (
    ANCHOR_FIELDS as ANCHOR_FIELDS,
)
from pyrntuple.envelope import (
    ANCHOR_VERSION as ANCHOR_VERSION,
)
from pyrntuple.envelope import (
    CHUNK_OFFSET as CHUNK_OFFSET,
)
from pyrntuple.envelope import (
    ENVELOPE_OVERHEAD as ENVELOPE_OVERHEAD,
)
from pyrntuple.envelope import (
    FEATURES as FEATURES,
)
from pyrntuple.envelope import (
    FOOTER as FOOTER,
)
from pyrntuple.envelope import (
    HEADER as HEADER,
)
from pyrntuple.envelope import (
    KINDS as KINDS,
)
from pyrntuple.envelope import (
    PAGE_LIST as PAGE_LIST,
)
from pyrntuple.envelope import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrntuple.envelope import (
    Anchor as Anchor,
)
from pyrntuple.envelope import (
    Builder as Builder,
)
from pyrntuple.envelope import (
    Cursor as Cursor,
)
from pyrntuple.envelope import (
    Link as Link,
)
from pyrntuple.envelope import (
    _chunks as _chunks,
)
from pyrntuple.envelope import (
    _refuse_features as _refuse_features,
)
from pyrntuple.envelope import (
    checksum as checksum,
)
from pyrntuple.envelope import (
    decompress as decompress,
)
from pyrntuple.envelope import (
    envelope as envelope,
)
from pyrntuple.envelope import (
    open_envelope as open_envelope,
)
from pyrntuple.envelope import (
    read_blob as read_blob,
)
from pyrntuple.envelope import (
    read_block as read_block,
)
from pyrntuple.envelope import (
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
