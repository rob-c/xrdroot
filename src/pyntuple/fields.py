"""How each kind of field turns the columns under it into values.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrootfile.rntuple import fields as _engine
from pyrootfile.rntuple.fields import (
    CARDINALITY as CARDINALITY,
)
from pyrootfile.rntuple.fields import (
    COLLECTION as COLLECTION,
)
from pyrootfile.rntuple.fields import (
    ENCODINGS as ENCODINGS,
)
from pyrootfile.rntuple.fields import (
    FUNDAMENTALS as FUNDAMENTALS,
)
from pyrootfile.rntuple.fields import (
    MAPS as MAPS,
)
from pyrootfile.rntuple.fields import (
    OPTIONALS as OPTIONALS,
)
from pyrootfile.rntuple.fields import (
    RECORD as RECORD,
)
from pyrootfile.rntuple.fields import (
    REPETITIVE as REPETITIVE,
)
from pyrootfile.rntuple.fields import (
    STREAMER as STREAMER,
)
from pyrootfile.rntuple.fields import (
    TUPLES as TUPLES,
)
from pyrootfile.rntuple.fields import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrootfile.rntuple.fields import (
    VARIANT as VARIANT,
)
from pyrootfile.rntuple.fields import (
    Array as Array,
)
from pyrootfile.rntuple.fields import (
    Bitset as Bitset,
)
from pyrootfile.rntuple.fields import (
    Cardinality as Cardinality,
)
from pyrootfile.rntuple.fields import (
    Collection as Collection,
)
from pyrootfile.rntuple.fields import (
    Field as Field,
)
from pyrootfile.rntuple.fields import (
    Jagged as Jagged,
)
from pyrootfile.rntuple.fields import (
    Leaf as Leaf,
)
from pyrootfile.rntuple.fields import (
    Map as Map,
)
from pyrootfile.rntuple.fields import (
    Node as Node,
)
from pyrootfile.rntuple.fields import (
    Optional as Optional,
)
from pyrootfile.rntuple.fields import (
    Record as Record,
)
from pyrootfile.rntuple.fields import (
    Refused as Refused,
)
from pyrootfile.rntuple.fields import (
    Schema as Schema,
)
from pyrootfile.rntuple.fields import (
    String as String,
)
from pyrootfile.rntuple.fields import (
    Tuple as Tuple,
)
from pyrootfile.rntuple.fields import (
    Variant as Variant,
)
from pyrootfile.rntuple.fields import (
    Wrapper as Wrapper,
)
from pyrootfile.rntuple.fields import (
    _check_columns as _check_columns,
)
from pyrootfile.rntuple.fields import (
    _children as _children,
)
from pyrootfile.rntuple.fields import (
    _collection as _collection,
)
from pyrootfile.rntuple.fields import (
    _dtype as _dtype,
)
from pyrootfile.rntuple.fields import (
    _member_name as _member_name,
)
from pyrootfile.rntuple.fields import (
    _node as _node,
)
from pyrootfile.rntuple.fields import (
    _only_child as _only_child,
)
from pyrootfile.rntuple.fields import (
    _plain as _plain,
)
from pyrootfile.rntuple.fields import (
    _record as _record,
)
from pyrootfile.rntuple.fields import (
    _Refusal as _Refusal,
)
from pyrootfile.rntuple.fields import (
    _repetitive as _repetitive,
)
from pyrootfile.rntuple.fields import (
    build as build,
)
from pyrootfile.rntuple.fields import (
    join as join,
)
from pyrootfile.rntuple.fields import (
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
