"""The engine's module.

The implementation is the pyrntuple project - ROOT 7 RNTuple format, read and written, over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pyrntuple import writer as _engine
from pyrntuple.writer import (
    _BY_NAME as _BY_NAME,
)
from pyrntuple.writer import (
    ANCHOR_INFO as ANCHOR_INFO,
)
from pyrntuple.writer import (
    BITSETS as BITSETS,
)
from pyrntuple.writer import (
    CARDINALITY as CARDINALITY,
)
from pyrntuple.writer import (
    CLUSTER_BYTES as CLUSTER_BYTES,
)
from pyrntuple.writer import (
    COLLECTION as COLLECTION,
)
from pyrntuple.writer import (
    CXX as CXX,
)
from pyrntuple.writer import (
    ENCODINGS as ENCODINGS,
)
from pyrntuple.writer import (
    FOOTER as FOOTER,
)
from pyrntuple.writer import (
    FUNDAMENTALS as FUNDAMENTALS,
)
from pyrntuple.writer import (
    HEADER as HEADER,
)
from pyrntuple.writer import (
    LEAF as LEAF,
)
from pyrntuple.writer import (
    LOW_PRECISION as LOW_PRECISION,
)
from pyrntuple.writer import (
    MAX_KEY as MAX_KEY,
)
from pyrntuple.writer import (
    PAGE_BYTES as PAGE_BYTES,
)
from pyrntuple.writer import (
    PAGE_LIST as PAGE_LIST,
)
from pyrntuple.writer import (
    PLAIN as PLAIN,
)
from pyrntuple.writer import (
    PYTHON as PYTHON,
)
from pyrntuple.writer import (
    QUANTIZED_BITS as QUANTIZED_BITS,
)
from pyrntuple.writer import (
    RANGED as RANGED,
)
from pyrntuple.writer import (
    RECORD as RECORD,
)
from pyrntuple.writer import (
    REPETITIVE as REPETITIVE,
)
from pyrntuple.writer import (
    SPLIT as SPLIT,
)
from pyrntuple.writer import (
    TRUNCATED_BITS as TRUNCATED_BITS,
)
from pyrntuple.writer import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrntuple.writer import (
    VECTORS as VECTORS,
)
from pyrntuple.writer import (
    VERSION as VERSION,
)
from pyrntuple.writer import (
    WRITER as WRITER,
)
from pyrntuple.writer import (
    Anchor as Anchor,
)
from pyrntuple.writer import (
    Builder as Builder,
)
from pyrntuple.writer import (
    CollectionSpec as CollectionSpec,
)
from pyrntuple.writer import (
    Column as Column,
)
from pyrntuple.writer import (
    Encoding as Encoding,
)
from pyrntuple.writer import (
    Field as Field,
)
from pyrntuple.writer import (
    Jagged as Jagged,
)
from pyrntuple.writer import (
    Link as Link,
)
from pyrntuple.writer import (
    LowPrecisionSpec as LowPrecisionSpec,
)
from pyrntuple.writer import (
    RecordSpec as RecordSpec,
)
from pyrntuple.writer import (
    Schema as Schema,
)
from pyrntuple.writer import (
    UnsupportedFeatureError as UnsupportedFeatureError,
)
from pyrntuple.writer import (
    WritableRNTuple as WritableRNTuple,
)
from pyrntuple.writer import (
    _awkward_rows as _awkward_rows,
)
from pyrntuple.writer import (
    _awkward_spec as _awkward_spec,
)
from pyrntuple.writer import (
    _bit_row as _bit_row,
)
from pyrntuple.writer import (
    _bit_rows as _bit_rows,
)
from pyrntuple.writer import (
    _Bits as _Bits,
)
from pyrntuple.writer import (
    _bitset as _bitset,
)
from pyrntuple.writer import (
    _check_name as _check_name,
)
from pyrntuple.writer import (
    _check_record as _check_record,
)
from pyrntuple.writer import (
    _check_setup as _check_setup,
)
from pyrntuple.writer import (
    _collect as _collect,
)
from pyrntuple.writer import (
    _Collection as _Collection,
)
from pyrntuple.writer import (
    _compressor as _compressor,
)
from pyrntuple.writer import (
    _deep_rows as _deep_rows,
)
from pyrntuple.writer import (
    _descend as _descend,
)
from pyrntuple.writer import (
    _innermost as _innermost,
)
from pyrntuple.writer import (
    _is_row as _is_row,
)
from pyrntuple.writer import (
    _joined as _joined,
)
from pyrntuple.writer import (
    _listed_rows as _listed_rows,
)
from pyrntuple.writer import (
    _low_precision as _low_precision,
)
from pyrntuple.writer import (
    _member_columns as _member_columns,
)
from pyrntuple.writer import (
    _members as _members,
)
from pyrntuple.writer import (
    _module as _module,
)
from pyrntuple.writer import (
    _nested_rows as _nested_rows,
)
from pyrntuple.writer import (
    _nested_spec as _nested_spec,
)
from pyrntuple.writer import (
    _not_rows as _not_rows,
)
from pyrntuple.writer import (
    _number as _number,
)
from pyrntuple.writer import (
    _numbers as _numbers,
)
from pyrntuple.writer import (
    _object_spec as _object_spec,
)
from pyrntuple.writer import (
    _Out as _Out,
)
from pyrntuple.writer import (
    _pair_item as _pair_item,
)
from pyrntuple.writer import (
    _per_entry as _per_entry,
)
from pyrntuple.writer import (
    _Record as _Record,
)
from pyrntuple.writer import (
    _record_shape as _record_shape,
)
from pyrntuple.writer import (
    _refuse as _refuse,
)
from pyrntuple.writer import (
    _require_fits as _require_fits,
)
from pyrntuple.writer import (
    _require_in_range as _require_in_range,
)
from pyrntuple.writer import (
    _require_projected as _require_projected,
)
from pyrntuple.writer import (
    _row_items as _row_items,
)
from pyrntuple.writer import (
    _Rows as _Rows,
)
from pyrntuple.writer import (
    _Scalar as _Scalar,
)
from pyrntuple.writer import (
    _strings as _strings,
)
from pyrntuple.writer import (
    _sub_rows as _sub_rows,
)
from pyrntuple.writer import (
    _Text as _Text,
)
from pyrntuple.writer import (
    _trouble as _trouble,
)
from pyrntuple.writer import (
    _vector as _vector,
)
from pyrntuple.writer import (
    _vector_item as _vector_item,
)
from pyrntuple.writer import (
    _vector_spec as _vector_spec,
)
from pyrntuple.writer import (
    _vectors as _vectors,
)
from pyrntuple.writer import (
    _Writer as _Writer,
)
from pyrntuple.writer import (
    checksum as checksum,
)
from pyrntuple.writer import (
    element_bytes as element_bytes,
)
from pyrntuple.writer import (
    encode as encode,
)
from pyrntuple.writer import (
    envelope as envelope,
)
from pyrntuple.writer import (
    spec_of as spec_of,
)
from pyrntuple.writer import (
    use_compression as use_compression,
)
from pyrntuple.writer import (
    use_writer as use_writer,
)
from pyrntuple.writer import (
    write_description as write_description,
)
from pyrntuple.writer import (
    write_table as write_table,
)

__all__ = [
    "ANCHOR_INFO",
    "Anchor",
    "BITSETS",
    "Builder",
    "CLUSTER_BYTES",
    "COLLECTION",
    "CXX",
    "CollectionSpec",
    "Column",
    "ENCODINGS",
    "Encoding",
    "FOOTER",
    "FUNDAMENTALS",
    "Field",
    "HEADER",
    "Jagged",
    "LEAF",
    "LOW_PRECISION",
    "Link",
    "LowPrecisionSpec",
    "MAX_KEY",
    "PAGE_BYTES",
    "PAGE_LIST",
    "PLAIN",
    "PYTHON",
    "QUANTIZED_BITS",
    "RANGED",
    "RECORD",
    "REPETITIVE",
    "RecordSpec",
    "SPLIT",
    "Schema",
    "TRUNCATED_BITS",
    "TYPE_CHECKING",
    "UnsupportedFeatureError",
    "VECTORS",
    "VERSION",
    "WRITER",
    "WritableRNTuple",
    "checksum",
    "element_bytes",
    "encode",
    "envelope",
    "spec_of",
    "use_compression",
    "use_writer",
    "write_description",
    "write_table",
    "CARDINALITY",
]

import sys as _sys

_sys.modules[__name__] = _engine
