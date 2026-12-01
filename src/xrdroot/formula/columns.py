"""Every shape a column arrives in, as one: :mod:`pyformula.columns`.

A number per row, a fixed-size array of more dimensions, variable-length rows,
strings and lists put into one layout: every value at the bottom in one flat array,
and above it one offsets array per dimension.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.columns import (  # noqa: F401 - every name the engine module has
    Jagged,
    Layout,
    SEQUENCES,
    _array,
    _fixed,
    _is_level,
    _jagged,
    _leaves,
    _objects,
    _offsets,
    layout,
)
from pyformula.columns import __all__ as _names

__all__ = list(_names)
