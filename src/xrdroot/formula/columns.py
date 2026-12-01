"""Every shape a column arrives in, as one: :mod:`pyformula.columns`.

A number per row, a fixed-size array of more dimensions, variable-length rows,
strings and lists put into one layout: every value at the bottom in one flat array,
and above it one offsets array per dimension.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.columns import (
    SEQUENCES as SEQUENCES,
)
from pyformula.columns import (  # re-exported as itself, from where it is defined
    Layout as Layout,
)
from pyformula.columns import (
    _array as _array,
)
from pyformula.columns import (
    _fixed as _fixed,
)
from pyformula.columns import (
    _is_level as _is_level,
)
from pyformula.columns import (
    _jagged as _jagged,
)
from pyformula.columns import (
    _leaves as _leaves,
)
from pyformula.columns import (
    _objects as _objects,
)
from pyformula.columns import (
    _offsets as _offsets,
)
from pyformula.columns import (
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
