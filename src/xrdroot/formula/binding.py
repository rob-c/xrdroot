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
    _bind as _bind,
    _check as _check,
    _differs as _differs,
    _late as _late,
    _read_at as _read_at,
    _ref_specs as _ref_specs,
    _size_specs as _size_specs,
    bind as bind,
    column as column,
    depth as depth,
    explicit as explicit,
    levels as levels,
    loops as loops,
    varies as varies,
)
from pyformula.errors import (  # re-exported as itself, from where it is defined
    FormulaError as FormulaError,
)
from pyformula.nodes import (  # re-exported as itself, from where it is defined
    Node as Node,
    Reduce as Reduce,
    Ref as Ref,
    Size as Size,
    Special as Special,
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
