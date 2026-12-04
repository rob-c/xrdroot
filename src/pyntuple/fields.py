"""How each kind of field turns the columns under it into values.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import fields as _engine
from pyrntuple.fields import (
    CARDINALITY as CARDINALITY,
)
from pyrntuple.fields import (
    COLLECTION as COLLECTION,
)
from pyrntuple.fields import (
    ENCODINGS as ENCODINGS,
)
from pyrntuple.fields import (
    FUNDAMENTALS as FUNDAMENTALS,
)
from pyrntuple.fields import (
    MAPS as MAPS,
)
from pyrntuple.fields import (
    OPTIONALS as OPTIONALS,
)
from pyrntuple.fields import (
    RECORD as RECORD,
)
from pyrntuple.fields import (
    REPETITIVE as REPETITIVE,
)
from pyrntuple.fields import (
    STREAMER as STREAMER,
)
from pyrntuple.fields import (
    TUPLES as TUPLES,
)
from pyrntuple.fields import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrntuple.fields import (
    VARIANT as VARIANT,
)
from pyrntuple.fields import (
    Array as Array,
)
from pyrntuple.fields import (
    Bitset as Bitset,
)
from pyrntuple.fields import (
    Cardinality as Cardinality,
)
from pyrntuple.fields import (
    Collection as Collection,
)
from pyrntuple.fields import (
    Field as Field,
)
from pyrntuple.fields import (
    Jagged as Jagged,
)
from pyrntuple.fields import (
    Leaf as Leaf,
)
from pyrntuple.fields import (
    Map as Map,
)
from pyrntuple.fields import (
    Node as Node,
)
from pyrntuple.fields import (
    Optional as Optional,
)
from pyrntuple.fields import (
    Record as Record,
)
from pyrntuple.fields import (
    Refused as Refused,
)
from pyrntuple.fields import (
    Schema as Schema,
)
from pyrntuple.fields import (
    String as String,
)
from pyrntuple.fields import (
    Tuple as Tuple,
)
from pyrntuple.fields import (
    Variant as Variant,
)
from pyrntuple.fields import (
    Wrapper as Wrapper,
)
from pyrntuple.fields import (
    _check_columns as _check_columns,
)
from pyrntuple.fields import (
    _children as _children,
)
from pyrntuple.fields import (
    _collection as _collection,
)
from pyrntuple.fields import (
    _dtype as _dtype,
)
from pyrntuple.fields import (
    _member_name as _member_name,
)
from pyrntuple.fields import (
    _node as _node,
)
from pyrntuple.fields import (
    _only_child as _only_child,
)
from pyrntuple.fields import (
    _plain as _plain,
)
from pyrntuple.fields import (
    _record as _record,
)
from pyrntuple.fields import (
    _Refusal as _Refusal,
)
from pyrntuple.fields import (
    _repetitive as _repetitive,
)
from pyrntuple.fields import (
    build as build,
)
from pyrntuple.fields import (
    join as join,
)
from pyrntuple.fields import (
    rows as rows,
)

__all__ = [
    "Array",
    "Bitset",
    "CARDINALITY",
    "COLLECTION",
    "Cardinality",
    "Collection",
    "ENCODINGS",
    "FUNDAMENTALS",
    "Field",
    "Jagged",
    "Leaf",
    "MAPS",
    "Map",
    "Node",
    "OPTIONALS",
    "Optional",
    "RECORD",
    "REPETITIVE",
    "Record",
    "Refused",
    "STREAMER",
    "Schema",
    "String",
    "TUPLES",
    "TYPE_CHECKING",
    "Tuple",
    "VARIANT",
    "Variant",
    "Wrapper",
    "build",
    "join",
    "rows",
]

import sys as _sys

_sys.modules[__name__] = _engine
