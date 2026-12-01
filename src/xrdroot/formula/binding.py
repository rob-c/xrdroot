"""Which index each dimension of a branch takes: :mod:`pyformula.binding`.

A name says only which branch; how many dimensions it has is what turns it into a
loop or a number, and binding writes that out - one spec per dimension, an index
expression or ``None`` to loop over - and answers whether an expression loops.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.binding import (  # re-exported as itself, from where it is defined
    Specs as Specs,
)
from pyformula.binding import (
    _bind as _bind,
)
from pyformula.binding import (
    _check as _check,
)
from pyformula.binding import (
    _differs as _differs,
)
from pyformula.binding import (
    _late as _late,
)
from pyformula.binding import (
    _read_at as _read_at,
)
from pyformula.binding import (
    _ref_specs as _ref_specs,
)
from pyformula.binding import (
    _size_specs as _size_specs,
)
from pyformula.binding import (
    bind as bind,
)
from pyformula.binding import (
    column as column,
)
from pyformula.binding import (
    depth as depth,
)
from pyformula.binding import (
    explicit as explicit,
)
from pyformula.binding import (
    levels as levels,
)
from pyformula.binding import (
    loops as loops,
)
from pyformula.binding import (
    varies as varies,
)
from pyformula.errors import (  # re-exported as itself, from where it is defined
    FormulaError as FormulaError,
)
from pyformula.nodes import (  # re-exported as itself, from where it is defined
    Node as Node,
)
from pyformula.nodes import (
    Reduce as Reduce,
)
from pyformula.nodes import (
    Ref as Ref,
)
from pyformula.nodes import (
    Size as Size,
)
from pyformula.nodes import (
    Special as Special,
)
from pyformula.nodes import (
    children as children,
)

__all__ = [
    "FormulaError",
    "Node",
    "Reduce",
    "Ref",
    "Size",
    "Special",
    "Specs",
    "bind",
    "children",
    "column",
    "depth",
    "explicit",
    "levels",
    "loops",
    "varies",
]
