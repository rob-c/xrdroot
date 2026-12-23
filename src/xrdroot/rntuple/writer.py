"""Writing an RNTuple: fields declared once, then entries, then clusters.

The implementation is the pyrootfile.rntuple project, which knows nothing of ROOT the program;
this module re-exports it name by name and then aliases itself to it, so a caller here
and a caller there share one module object and one set of globals.
"""

from __future__ import annotations

from pyrootfile.rntuple import writer as _engine
from pyrootfile.rntuple.writer import (
    _BY_NAME as _BY_NAME,
)
from pyrootfile.rntuple.writer import (
    ANCHOR_INFO as ANCHOR_INFO,
)
from pyrootfile.rntuple.writer import (
    BITSETS as BITSETS,
)
from pyrootfile.rntuple.writer import (
    CARDINALITY as CARDINALITY,
)
from pyrootfile.rntuple.writer import (
    CLUSTER_BYTES as CLUSTER_BYTES,
)
from pyrootfile.rntuple.writer import (
    COLLECTION as COLLECTION,
)
from pyrootfile.rntuple.writer import (
    CXX as CXX,
)
from pyrootfile.rntuple.writer import (
    ENCODINGS as ENCODINGS,
)
from pyrootfile.rntuple.writer import (
    FOOTER as FOOTER,
)
from pyrootfile.rntuple.writer import (
    FUNDAMENTALS as FUNDAMENTALS,
)
from pyrootfile.rntuple.writer import (
    HEADER as HEADER,
)
from pyrootfile.rntuple.writer import (
    LEAF as LEAF,
)
from pyrootfile.rntuple.writer import (
    LOW_PRECISION as LOW_PRECISION,
)
from pyrootfile.rntuple.writer import (
    MAX_KEY as MAX_KEY,
)
from pyrootfile.rntuple.writer import (
    PAGE_BYTES as PAGE_BYTES,
)
from pyrootfile.rntuple.writer import (
    PAGE_LIST as PAGE_LIST,
)
from pyrootfile.rntuple.writer import (
    PLAIN as PLAIN,
)
from pyrootfile.rntuple.writer import (
    PYTHON as PYTHON,
)
from pyrootfile.rntuple.writer import (
    QUANTIZED_BITS as QUANTIZED_BITS,
)
from pyrootfile.rntuple.writer import (
    RANGED as RANGED,
)
from pyrootfile.rntuple.writer import (
    RECORD as RECORD,
)
from pyrootfile.rntuple.writer import (
    REPETITIVE as REPETITIVE,
)
from pyrootfile.rntuple.writer import (
    SPLIT as SPLIT,
)
from pyrootfile.rntuple.writer import (
    TRUNCATED_BITS as TRUNCATED_BITS,
)
from pyrootfile.rntuple.writer import (
    TYPE_CHECKING as TYPE_CHECKING,
)
from pyrootfile.rntuple.writer import (
    VECTORS as VECTORS,
)
from pyrootfile.rntuple.writer import (
    VERSION as VERSION,
)
from pyrootfile.rntuple.writer import (
    WRITER as WRITER,
)
from pyrootfile.rntuple.writer import (
    Anchor as Anchor,
)
from pyrootfile.rntuple.writer import (
    ArraySpec as ArraySpec,
)
from pyrootfile.rntuple.writer import (
    Builder as Builder,
)
from pyrootfile.rntuple.writer import (
    CollectionSpec as CollectionSpec,
)
from pyrootfile.rntuple.writer import (
    Column as Column,
)
from pyrootfile.rntuple.writer import (
    Encoding as Encoding,
)
from pyrootfile.rntuple.writer import (
    Field as Field,
)
from pyrootfile.rntuple.writer import (
    Jagged as Jagged,
)
from pyrootfile.rntuple.writer import (
    Link as Link,
)
from pyrootfile.rntuple.writer import (
    LowPrecisionSpec as LowPrecisionSpec,
)
from pyrootfile.rntuple.writer import (
    RecordSpec as RecordSpec,
)
from pyrootfile.rntuple.writer import (
    Schema as Schema,
)
from pyrootfile.rntuple.writer import (
    StreamerSpec as StreamerSpec,
)
from pyrootfile.rntuple.writer import (
    UnsupportedFeatureError as UnsupportedFeatureError,
)
from pyrootfile.rntuple.writer import (
    VariantSpec as VariantSpec,
)
from pyrootfile.rntuple.writer import (
    WrapperSpec as WrapperSpec,
)
from pyrootfile.rntuple.writer import (
    WritableRNTuple as WritableRNTuple,
)
from pyrootfile.rntuple.writer import (
    _awkward_rows as _awkward_rows,
)
from pyrootfile.rntuple.writer import (
    _awkward_spec as _awkward_spec,
)
from pyrootfile.rntuple.writer import (
    _bit_row as _bit_row,
)
from pyrootfile.rntuple.writer import (
    _bit_rows as _bit_rows,
)
from pyrootfile.rntuple.writer import (
    _Bits as _Bits,
)
from pyrootfile.rntuple.writer import (
    _bitset as _bitset,
)
from pyrootfile.rntuple.writer import (
    _check_name as _check_name,
)
from pyrootfile.rntuple.writer import (
    _check_record as _check_record,
)
from pyrootfile.rntuple.writer import (
    _check_setup as _check_setup,
)
from pyrootfile.rntuple.writer import (
    _collect as _collect,
)
from pyrootfile.rntuple.writer import (
    _Collection as _Collection,
)
from pyrootfile.rntuple.writer import (
    _compressor as _compressor,
)
from pyrootfile.rntuple.writer import (
    _deep_rows as _deep_rows,
)
from pyrootfile.rntuple.writer import (
    _descend as _descend,
)
from pyrootfile.rntuple.writer import (
    _innermost as _innermost,
)
from pyrootfile.rntuple.writer import (
    _is_row as _is_row,
)
from pyrootfile.rntuple.writer import (
    _joined as _joined,
)
from pyrootfile.rntuple.writer import (
    _listed_rows as _listed_rows,
)
from pyrootfile.rntuple.writer import (
    _low_precision as _low_precision,
)
from pyrootfile.rntuple.writer import (
    _member_columns as _member_columns,
)
from pyrootfile.rntuple.writer import (
    _members as _members,
)
from pyrootfile.rntuple.writer import (
    _module as _module,
)
from pyrootfile.rntuple.writer import (
    _nested_rows as _nested_rows,
)
from pyrootfile.rntuple.writer import (
    _nested_spec as _nested_spec,
)
from pyrootfile.rntuple.writer import (
    _not_rows as _not_rows,
)
from pyrootfile.rntuple.writer import (
    _number as _number,
)
from pyrootfile.rntuple.writer import (
    _numbers as _numbers,
)
from pyrootfile.rntuple.writer import (
    _object_spec as _object_spec,
)
from pyrootfile.rntuple.writer import (
    _Out as _Out,
)
from pyrootfile.rntuple.writer import (
    _pair_item as _pair_item,
)
from pyrootfile.rntuple.writer import (
    _per_entry as _per_entry,
)
from pyrootfile.rntuple.writer import (
    _Record as _Record,
)
from pyrootfile.rntuple.writer import (
    _record_shape as _record_shape,
)
from pyrootfile.rntuple.writer import (
    _refuse as _refuse,
)
from pyrootfile.rntuple.writer import (
    _require_fits as _require_fits,
)
from pyrootfile.rntuple.writer import (
    _require_in_range as _require_in_range,
)
from pyrootfile.rntuple.writer import (
    _require_projected as _require_projected,
)
from pyrootfile.rntuple.writer import (
    _row_items as _row_items,
)
from pyrootfile.rntuple.writer import (
    _Rows as _Rows,
)
from pyrootfile.rntuple.writer import (
    _Scalar as _Scalar,
)
from pyrootfile.rntuple.writer import (
    _strings as _strings,
)
from pyrootfile.rntuple.writer import (
    _sub_rows as _sub_rows,
)
from pyrootfile.rntuple.writer import (
    _Text as _Text,
)
from pyrootfile.rntuple.writer import (
    _trouble as _trouble,
)
from pyrootfile.rntuple.writer import (
    _vector as _vector,
)
from pyrootfile.rntuple.writer import (
    _vector_item as _vector_item,
)
from pyrootfile.rntuple.writer import (
    _vector_spec as _vector_spec,
)
from pyrootfile.rntuple.writer import (
    _vectors as _vectors,
)
from pyrootfile.rntuple.writer import (
    _Writer as _Writer,
)
from pyrootfile.rntuple.writer import (
    checksum as checksum,
)
from pyrootfile.rntuple.writer import (
    element_bytes as element_bytes,
)
from pyrootfile.rntuple.writer import (
    encode as encode,
)
from pyrootfile.rntuple.writer import (
    envelope as envelope,
)
from pyrootfile.rntuple.writer import (
    spec_of as spec_of,
)
from pyrootfile.rntuple.writer import (
    use_compression as use_compression,
)
from pyrootfile.rntuple.writer import (
    use_writer as use_writer,
)
from pyrootfile.rntuple.writer import (
    write_description as write_description,
)
from pyrootfile.rntuple.writer import (
    write_table as write_table,
)

__all__ = [
    "ANCHOR_INFO",
    "ArraySpec",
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
    "StreamerSpec",
    "VariantSpec",
    "WrapperSpec",
    "SPLIT",
    "Schema",
    "TRUNCATED_BITS",
    "TYPE_CHECKING",
    "UnsupportedFeatureError",
    "VECTORS",
    "VERSION",
    "WRITER",
    "WritableRNTuple",
    "WrapperSpec",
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
