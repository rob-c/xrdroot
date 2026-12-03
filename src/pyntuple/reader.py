"""An RNTuple, read: fields you can ask for, a range of entries at a time.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import reader as _engine
from pyrntuple.reader import (
    DEFAULT_STEP as DEFAULT_STEP,
)
from pyrntuple.reader import (
    DEFERRED as DEFERRED,
)
from pyrntuple.reader import (
    FOOTER as FOOTER,
)
from pyrntuple.reader import (
    HEADER as HEADER,
)
from pyrntuple.reader import (
    PAGE_CACHE as PAGE_CACHE,
)
from pyrntuple.reader import (
    PAGE_LIST as PAGE_LIST,
)
from pyrntuple.reader import (
    RECORD as RECORD,
)
from pyrntuple.reader import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrntuple.reader import (
    Anchor as Anchor,
)
from pyrntuple.reader import (
    Cluster as Cluster,
)
from pyrntuple.reader import (
    Group as Group,
)
from pyrntuple.reader import (
    Node as Node,
)
from pyrntuple.reader import (
    OrderedDict as OrderedDict,
)
from pyrntuple.reader import (
    Pages as Pages,
)
from pyrntuple.reader import (
    Refused as Refused,
)
from pyrntuple.reader import (
    RField as RField,
)
from pyrntuple.reader import (
    RNTuple as RNTuple,
)
from pyrntuple.reader import (
    Store as Store,
)
from pyrntuple.reader import (
    _bounds as _bounds,
)
from pyrntuple.reader import (
    build as build,
)
from pyrntuple.reader import (
    checksum as checksum,
)
from pyrntuple.reader import (
    decode as decode,
)
from pyrntuple.reader import (
    decompress as decompress,
)
from pyrntuple.reader import (
    encoding as encoding,
)
from pyrntuple.reader import (
    join as join,
)
from pyrntuple.reader import (
    open_envelope as open_envelope,
)
from pyrntuple.reader import (
    read_blob as read_blob,
)
from pyrntuple.reader import (
    read_block as read_block,
)
from pyrntuple.reader import (
    read_footer as read_footer,
)
from pyrntuple.reader import (
    read_header as read_header,
)
from pyrntuple.reader import (
    read_page_list as read_page_list,
)
from pyrntuple.reader import (
    stored_size as stored_size,
)
from pyrntuple.reader import (
    verifying as verifying,
)

__all__ = [
    "Anchor",
    "Cluster",
    "DEFAULT_STEP",
    "DEFERRED",
    "FOOTER",
    "Group",
    "HEADER",
    "Node",
    "OrderedDict",
    "PAGE_CACHE",
    "PAGE_LIST",
    "Pages",
    "RECORD",
    "RField",
    "RNTuple",
    "Refused",
    "Store",
    "TYPE_CHECKING",
    "build",
    "checksum",
    "decode",
    "decompress",
    "encoding",
    "join",
    "open_envelope",
    "read_blob",
    "read_block",
    "read_footer",
    "read_header",
    "read_page_list",
    "stored_size",
    "verifying",
]

import sys as _sys

_sys.modules[__name__] = _engine
