"""What an RNTuple says about itself: fields, columns, clusters and pages.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import schema as _engine
from pyrntuple.schema import (
    ATTRIBUTE_SCHEMA as ATTRIBUTE_SCHEMA,
)
from pyrntuple.schema import (
    COLLECTION as COLLECTION,
)
from pyrntuple.schema import (
    DEFERRED as DEFERRED,
)
from pyrntuple.schema import (
    LEAF as LEAF,
)
from pyrntuple.schema import (
    PROJECTED as PROJECTED,
)
from pyrntuple.schema import (
    RANGED as RANGED,
)
from pyrntuple.schema import (
    RECORD as RECORD,
)
from pyrntuple.schema import (
    REPETITIVE as REPETITIVE,
)
from pyrntuple.schema import (
    SHARDED as SHARDED,
)
from pyrntuple.schema import (
    STREAMER as STREAMER,
)
from pyrntuple.schema import (
    TYPE_CHECKSUM as TYPE_CHECKSUM,
)
from pyrntuple.schema import (
    VARIANT as VARIANT,
)
from pyrntuple.schema import (
    AttributeSet as AttributeSet,
)
from pyrntuple.schema import (
    Builder as Builder,
)
from pyrntuple.schema import (
    Cluster as Cluster,
)
from pyrntuple.schema import (
    Column as Column,
)
from pyrntuple.schema import (
    Cursor as Cursor,
)
from pyrntuple.schema import (
    Field as Field,
)
from pyrntuple.schema import (
    Group as Group,
)
from pyrntuple.schema import (
    Link as Link,
)
from pyrntuple.schema import (
    Pages as Pages,
)
from pyrntuple.schema import (
    Schema as Schema,
)
from pyrntuple.schema import (
    _attribute_set as _attribute_set,
)
from pyrntuple.schema import (
    _column as _column,
)
from pyrntuple.schema import (
    _each as _each,
)
from pyrntuple.schema import (
    _field as _field,
)
from pyrntuple.schema import (
    _group as _group,
)
from pyrntuple.schema import (
    _pages as _pages,
)
from pyrntuple.schema import (
    _summary as _summary,
)
from pyrntuple.schema import (
    _write_alias as _write_alias,
)
from pyrntuple.schema import (
    _write_column as _write_column,
)
from pyrntuple.schema import (
    _write_each as _write_each,
)
from pyrntuple.schema import (
    _write_field as _write_field,
)
from pyrntuple.schema import (
    read_description as read_description,
)
from pyrntuple.schema import (
    read_footer as read_footer,
)
from pyrntuple.schema import (
    read_header as read_header,
)
from pyrntuple.schema import (
    read_page_list as read_page_list,
)
from pyrntuple.schema import (
    write_attribute_sets as write_attribute_sets,
)
from pyrntuple.schema import (
    write_description as write_description,
)

__all__ = [
    "Builder",
    "COLLECTION",
    "Cluster",
    "Column",
    "Cursor",
    "DEFERRED",
    "Field",
    "Group",
    "LEAF",
    "Link",
    "PROJECTED",
    "Pages",
    "RANGED",
    "RECORD",
    "REPETITIVE",
    "SHARDED",
    "STREAMER",
    "Schema",
    "TYPE_CHECKSUM",
    "VARIANT",
    "read_description",
    "read_footer",
    "read_header",
    "read_page_list",
    "write_description",
    "ATTRIBUTE_SCHEMA",
    "AttributeSet",
    "write_attribute_sets",
]

import sys as _sys

_sys.modules[__name__] = _engine
