"""Every shape a column arrives in, as one: :mod:`pyformula.columns`.

A number per row, a fixed-size array of more dimensions, variable-length rows,
strings and lists put into one layout: every value at the bottom in one flat array,
and above it one offsets array per dimension.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
    SEQUENCES as SEQUENCES,
    _array as _array,
    _fixed as _fixed,
    _is_level as _is_level,
    _jagged as _jagged,
    _leaves as _leaves,
    _objects as _objects,
    _offsets as _offsets,
    layout as layout,
)
from pyformula.jagged import (  # re-exported as itself, from where it is defined
    Jagged as Jagged,
)

__all__ = [
    "Jagged",
    "Layout",
    "SEQUENCES",
    "layout",
]
