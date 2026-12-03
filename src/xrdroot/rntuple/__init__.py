"""The RNTuple, ROOT 7's columnar successor to the ``TTree``: read, and written.

The reading half lives in :mod:`pyntuple`, a standalone package that reads an
RNTuple with nothing but NumPy under it; this is the door to it from the rest
of the library, where a ``ROOT::RNTuple`` key in a file hands back an
:class:`RNTuple`. The writing half stays here: writing one means writing a
ROOT file, which is the wider library's own machinery.

:meth:`~xrdroot.WritableFile.rntuple` writes one, from numbers, booleans,
strings and vectors of numbers, as a class is from a
:class:`~.writer.RecordSpec` and a set or a map from a
:class:`~.writer.CollectionSpec`; a float or a double can be asked to be stored
in fewer bits than it holds with a :class:`~.writer.LowPrecisionSpec`.
"""

from __future__ import annotations

from pyntuple.columns import encoding, stored_size
from pyntuple.reader import RField, RNTuple

from . import checksum, columns, envelope, fields, reader, schema  # noqa: F401
from .writer import CollectionSpec, LowPrecisionSpec, RecordSpec, WritableRNTuple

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
