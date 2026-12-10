"""FITS reader shim backed by standalone ``pyfitslite``."""

from __future__ import annotations

from pyfitslite import (
    ARRAY,
    HDU,
    NUMBER,
    STRING,
    VECTOR,
    Column,
    Opened,
    Record,
    base_path,
    image,
    open_unit,
    read_units,
    record,
)
from pyfitslite import errors as _pf_errors

from ..errors import FormatError, UnsupportedFeatureError

_pf_errors.use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "ARRAY",
    "HDU",
    "NUMBER",
    "STRING",
    "VECTOR",
    "Column",
    "Opened",
    "Record",
    "base_path",
    "image",
    "open_unit",
    "read_units",
    "record",
]
