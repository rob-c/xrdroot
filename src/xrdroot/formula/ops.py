"""The arithmetic of an expression: :mod:`pyformula.ops`.

Each operator on whole arrays, with the typing a formula has: ``3/2`` is ``1.5``
because every value is a ``double``, a comparison gives a condition, and a cast is
the C++ pointer-sized conversion of the type named.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.ops import (  # noqa: F401 - every name the engine module has
    BINARY,
    UNARY,
    _arithmetic,
    _compare,
    _integral,
    _logical,
    _no_text,
    _shift,
    as_index,
    binary,
    cast,
    integer,
    is_text,
    real,
    truth,
    unary,
)
from pyformula.ops import __all__ as _names

__all__ = list(_names)
