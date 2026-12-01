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
)
from pyformula.ops import (
    UNARY as UNARY,
)
from pyformula.ops import (
    _arithmetic as _arithmetic,
)
from pyformula.ops import (
    _compare as _compare,
)
from pyformula.ops import (
    _integral as _integral,
)
from pyformula.ops import (
    _logical as _logical,
)
from pyformula.ops import (
    _no_text as _no_text,
)
from pyformula.ops import (
    _shift as _shift,
)
from pyformula.ops import (
    as_index as as_index,
)
from pyformula.ops import (
    binary as binary,
)
from pyformula.ops import (
    cast as cast,
)
from pyformula.ops import (
    integer as integer,
)
from pyformula.ops import (
    is_text as is_text,
)
from pyformula.ops import (
    real as real,
)
from pyformula.ops import (
    truth as truth,
)
from pyformula.ops import (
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
