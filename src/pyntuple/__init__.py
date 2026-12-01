"""``pyntuple``: ROOT 7's RNTuple read in pure Python, with nothing else attached.

An RNTuple keeps a column of plain values for every leaf of its schema, in
compressed pages grouped into clusters of entries, and describes itself in
little-endian envelopes of its own. This package reads one from a local file
and hands its columns to NumPy - or to pandas, Awkward, Arrow, Polars or
PyTorch, each imported only when it is asked for - and needs nothing but
NumPy and the standard library to do it.

    >>> ntuple = pyntuple.open("ntpl001_staff.root")      # doctest: +SKIP
    >>> ntuple["Age"].array()[:3]                          # doctest: +SKIP
    array([49., 29., 44.], dtype=float32)

The reading half of a ROOT file's envelope comes along - the header, the top
directory's keys, the anchor - which is all finding an RNTuple costs. The
rest of the ROOT format, and every remote transport, belong to the wider
library this package was cut from.
"""

from __future__ import annotations

from typing import Any

from . import errors
from .convert import convert
from .errors import FormatError, UnsupportedFeatureError
from .file import Key, Source, locate, read
from .jagged import Jagged
from .reader import RField, RNTuple

__all__ = [
    "Jagged",
    "Key",
    "RField",
    "RNTuple",
    "Source",
    "FormatError",
    "UnsupportedFeatureError",
    "convert",
    "locate",
    "open",
    "read",
]


def _anchors(keys: Any, name: str | None) -> list[Any]:
    """The keys that anchor an RNTuple, thinned to the one asked for by name."""
    anchors = [key for key in keys if key.classname == "ROOT::RNTuple"]
    if name is not None:
        anchors = [key for key in anchors if key.name == name]
    return anchors


def open(whence: Any, name: str | None = None) -> RNTuple:
    """The RNTuple a local ROOT file holds, with its file kept open for its pages.

    ``whence`` is a path or a ``bytes`` file already in hand. With no ``name``,
    the file's only RNTuple opens; a name picks one out of several. The
    ntuple reads lazily, so the file stays open as long as the ntuple does.
    """
    source, keys = locate(whence)
    anchors = _anchors(keys, name)
    if not anchors:
        found = ", ".join(key.name for key in keys) or "nothing"
        raise errors.FormatError(
            f"{source.name} holds no RNTuple{' named ' + name if name else ''}; there is {found}"
        )
    if len(anchors) > 1:
        raise errors.FormatError(
            f"{source.name} holds {len(anchors)} RNTuples "
            f"({', '.join(key.name for key in anchors)}): name the one you want"
        )
    return read(source, anchors[0])
