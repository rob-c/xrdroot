"""Which branch a name means: :mod:`pyformula.names`.

The names an expression may read, resolved from what was written: a dotted name is
the longest branch it spells, a name with its array size taken off finds that branch,
and a member of an object the caller holds whole is asked of the caller's ``Whole``.

Every name the engine module has is here, the private helpers included: the split
moved the code and not the addresses.
"""

from __future__ import annotations

from pyformula.names import (  # noqa: F401 - every name the engine module has
    Names,
    Whole,
)
from pyformula.names import __all__ as _names

__all__ = list(_names)
