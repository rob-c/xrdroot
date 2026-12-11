"""``pyntuple``: ROOT 7's RNTuple read in pure Python, with nothing else attached.

The implementation is pyrootfile.rntuple - ROOT 7 RNTuple format, read and written over NumPy
- which knows nothing of ROOT the program; this module re-exports it name by name and then aliases
itself to it, so a caller here and a caller there share one module object and one set of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

from pyrootfile import rntuple as _engine
from pyrootfile.rntuple.convert import convert as _convert_value

from . import (
    buffer,
    checksum,
    columns,
    compress,
    convert,
    envelope,
    errors,
    fields,
    file,
    jagged,
    reader,
    schema,
    writer,
)

FormatError = _engine.FormatError
Jagged = _engine.Jagged
Key = _engine.Key
RField = _engine.RField
RNTuple = _engine.RNTuple
Source = _engine.Source
UnsupportedFeatureError = _engine.UnsupportedFeatureError
_anchors = _engine._anchors
# The convert leaf's import claims `convert` on the engine package; the
# function keeps the name, as the package has always had it.
_engine.convert = _convert_value
convert = _engine.convert  # noqa: F811 - the engine's own binding
locate = _engine.locate
open = _engine.open
read = _engine.read
buffer = _import_module("pyrootfile.rntuple.buffer")  # the engine's own object  # noqa: F811 - the engine's own binding
checksum = _import_module("pyrootfile.rntuple.checksum")  # the engine's own object  # noqa: F811 - the engine's own binding
columns = _import_module("pyrootfile.rntuple.columns")  # the engine's own object  # noqa: F811 - the engine's own binding
compress = _import_module("pyrootfile.rntuple.compress")  # the engine's own object  # noqa: F811 - the engine's own binding
envelope = _import_module("pyrootfile.rntuple.envelope")  # the engine's own object  # noqa: F811 - the engine's own binding
errors = _import_module("pyrootfile.rntuple.errors")  # the engine's own object  # noqa: F811 - the engine's own binding
fields = _import_module("pyrootfile.rntuple.fields")  # the engine's own object  # noqa: F811 - the engine's own binding
file = _import_module("pyrootfile.rntuple.file")  # the engine's own object  # noqa: F811 - the engine's own binding
jagged = _import_module("pyrootfile.jagged")  # the engine's own object  # noqa: F811 - the engine's own binding
reader = _import_module("pyrootfile.rntuple.reader")  # the engine's own object  # noqa: F811 - the engine's own binding
schema = _import_module("pyrootfile.rntuple.schema")  # the engine's own object  # noqa: F811 - the engine's own binding
writer = _import_module("pyrootfile.rntuple.writer")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "FormatError",
    "Jagged",
    "Key",
    "RField",
    "RNTuple",
    "Source",
    "UnsupportedFeatureError",
    "buffer",
    "checksum",
    "columns",
    "compress",
    "convert",
    "envelope",
    "errors",
    "fields",
    "file",
    "jagged",
    "locate",
    "open",
    "read",
    "reader",
    "schema",
    "writer",
]
