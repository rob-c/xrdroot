"""An RNTuple, read: fields you can ask for, a range of entries at a time.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import reader as _engine
from pyrootfile.rntuple.reader import (
    DEFAULT_STEP as DEFAULT_STEP,
)
from pyrootfile.rntuple.reader import (
    DEFERRED as DEFERRED,
)
from pyrootfile.rntuple.reader import (
    FOOTER as FOOTER,
)
from pyrootfile.rntuple.reader import (
    HEADER as HEADER,
)
from pyrootfile.rntuple.reader import (
    PAGE_CACHE as PAGE_CACHE,
)
from pyrootfile.rntuple.reader import (
    PAGE_LIST as PAGE_LIST,
)
from pyrootfile.rntuple.reader import (
    RECORD as RECORD,
)
from pyrootfile.rntuple.reader import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrootfile.rntuple.reader import (
    Anchor as Anchor,
)
from pyrootfile.rntuple.reader import (
    Cluster as Cluster,
)
from pyrootfile.rntuple.reader import (
    Group as Group,
)
from pyrootfile.rntuple.reader import (
    Node as Node,
)
from pyrootfile.rntuple.reader import (
    OrderedDict as OrderedDict,
)
from pyrootfile.rntuple.reader import (
    Pages as Pages,
)
from pyrootfile.rntuple.reader import (
    Refused as Refused,
)
from pyrootfile.rntuple.reader import (
    RField as RField,
)
from pyrootfile.rntuple.reader import (
    RNTuple as RNTuple,
)
from pyrootfile.rntuple.reader import (
    Store as Store,
)
from pyrootfile.rntuple.reader import (
    _bounds as _bounds,
)
from pyrootfile.rntuple.reader import (
    build as build,
)
from pyrootfile.rntuple.reader import (
    checksum as checksum,
)
from pyrootfile.rntuple.reader import (
    decode as decode,
)
from pyrootfile.rntuple.reader import (
    decompress as decompress,
)
from pyrootfile.rntuple.reader import (
    encoding as encoding,
)
from pyrootfile.rntuple.reader import (
    join as join,
)
from pyrootfile.rntuple.reader import (
    open_envelope as open_envelope,
)
from pyrootfile.rntuple.reader import (
    read_blob as read_blob,
)
from pyrootfile.rntuple.reader import (
    read_block as read_block,
)
from pyrootfile.rntuple.reader import (
    read_footer as read_footer,
)
from pyrootfile.rntuple.reader import (
    read_header as read_header,
)
from pyrootfile.rntuple.reader import (
    read_page_list as read_page_list,
)
from pyrootfile.rntuple.reader import (
    stored_size as stored_size,
)
from pyrootfile.rntuple.reader import (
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
