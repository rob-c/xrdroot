"""The RNTuple, ROOT 7's columnar successor to the ``TTree``: read, and written.

Both halves of the format live in :mod:`pyrootfile.rntuple`, a standalone project that reads
and writes an RNTuple with nothing but NumPy under it; this is the door to it
from the rest of the library, where a ``ROOT::RNTuple`` key in a file hands
back an :class:`RNTuple`. What stays here is the wiring: the anchor's streamer
description goes into the registry the file writer reads, the writer's
compressor is the one this library compresses pages with, and the program its header
says wrote the file is the name this library goes by.

:meth:`~xrdroot.WritableFile.rntuple` writes one, from numbers, booleans,
strings and vectors of numbers, as a class is from a
:class:`~.writer.RecordSpec` and a set or a map from a
:class:`~.writer.CollectionSpec`; a float or a double can be asked to be stored
in fewer bits than it holds with a :class:`~.writer.LowPrecisionSpec`.
"""

from __future__ import annotations

from pyntuple.columns import encoding, stored_size
from pyntuple.reader import RField, RNTuple

from ..compression import compress
from ..winfo import INFOS, WRITER
from . import checksum, columns, envelope, fields, reader, schema, writer  # noqa: F401
from .writer import CollectionSpec, LowPrecisionSpec, RecordSpec, WritableRNTuple

# The engine writer keeps the anchor's streamer description as data and leaves
# its compressor slot and its writer name empty; all three are the host's to wire,
# here where the registry, the compression module and the release live, and the
# aliasing makes each slot the writer reads the one this sets.
INFOS.setdefault("ROOT::RNTuple", writer.ANCHOR_INFO)
writer.use_compression(compress)
writer.use_writer(WRITER)

__all__ = [
    "RNTuple",
    "RField",
    "WritableRNTuple",
    "CollectionSpec",
    "LowPrecisionSpec",
    "RecordSpec",
    "encoding",
    "stored_size",
]
