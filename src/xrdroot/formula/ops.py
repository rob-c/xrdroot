"""The arithmetic of an expression: :mod:`pyformula.ops`.

Each operator on whole arrays, with the typing a formula has: ``3/2`` is ``1.5``
because every value is a ``double``, a comparison gives a condition, and a cast is
the C++ pointer-sized conversion of the type named.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.ops import (  # re-exported as itself, from where it is defined
    BINARY as BINARY,
    UNARY as UNARY,
    _arithmetic as _arithmetic,
    _compare as _compare,
    _integral as _integral,
    _logical as _logical,
    _no_text as _no_text,
    _shift as _shift,
    as_index as as_index,
    binary as binary,
    cast as cast,
    integer as integer,
    is_text as is_text,
    real as real,
    truth as truth,
    unary as unary,
)

__all__ = [
    "BINARY",
    "UNARY",
    "as_index",
    "binary",
    "cast",
    "integer",
    "is_text",
    "real",
    "truth",
    "unary",
]
