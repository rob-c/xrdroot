"""What an RNTuple says about itself: fields, columns, clusters and pages.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import schema as _engine
from pyrootfile.rntuple.schema import (
    ATTRIBUTE_SCHEMA as ATTRIBUTE_SCHEMA,
)
from pyrootfile.rntuple.schema import (
    COLLECTION as COLLECTION,
)
from pyrootfile.rntuple.schema import (
    DEFERRED as DEFERRED,
)
from pyrootfile.rntuple.schema import (
    LEAF as LEAF,
)
from pyrootfile.rntuple.schema import (
    PROJECTED as PROJECTED,
)
from pyrootfile.rntuple.schema import (
    RANGED as RANGED,
)
from pyrootfile.rntuple.schema import (
    RECORD as RECORD,
)
from pyrootfile.rntuple.schema import (
    REPETITIVE as REPETITIVE,
)
from pyrootfile.rntuple.schema import (
    SHARDED as SHARDED,
)
from pyrootfile.rntuple.schema import (
    STREAMER as STREAMER,
)
from pyrootfile.rntuple.schema import (
    TYPE_CHECKSUM as TYPE_CHECKSUM,
)
from pyrootfile.rntuple.schema import (
    VARIANT as VARIANT,
)
from pyrootfile.rntuple.schema import (
    AttributeSet as AttributeSet,
)
from pyrootfile.rntuple.schema import (
    Builder as Builder,
)
from pyrootfile.rntuple.schema import (
    Cluster as Cluster,
)
from pyrootfile.rntuple.schema import (
    Column as Column,
)
from pyrootfile.rntuple.schema import (
    Cursor as Cursor,
)
from pyrootfile.rntuple.schema import (
    Field as Field,
)
from pyrootfile.rntuple.schema import (
    Group as Group,
)
from pyrootfile.rntuple.schema import (
    Link as Link,
)
from pyrootfile.rntuple.schema import (
    Pages as Pages,
)
from pyrootfile.rntuple.schema import (
    Schema as Schema,
)
from pyrootfile.rntuple.schema import (
    _attribute_set as _attribute_set,
)
from pyrootfile.rntuple.schema import (
    _column as _column,
)
from pyrootfile.rntuple.schema import (
    _each as _each,
)
from pyrootfile.rntuple.schema import (
    _field as _field,
)
from pyrootfile.rntuple.schema import (
    _group as _group,
)
from pyrootfile.rntuple.schema import (
    _pages as _pages,
)
from pyrootfile.rntuple.schema import (
    _summary as _summary,
)
from pyrootfile.rntuple.schema import (
    _write_alias as _write_alias,
)
from pyrootfile.rntuple.schema import (
    _write_column as _write_column,
)
from pyrootfile.rntuple.schema import (
    _write_each as _write_each,
)
from pyrootfile.rntuple.schema import (
    _write_field as _write_field,
)
from pyrootfile.rntuple.schema import (
    read_description as read_description,
)
from pyrootfile.rntuple.schema import (
    read_footer as read_footer,
)
from pyrootfile.rntuple.schema import (
    read_header as read_header,
)
from pyrootfile.rntuple.schema import (
    read_page_list as read_page_list,
)
from pyrootfile.rntuple.schema import (
    write_attribute_sets as write_attribute_sets,
)
from pyrootfile.rntuple.schema import (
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
